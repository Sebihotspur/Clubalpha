#!/usr/bin/env python3
"""Controlled form-only sensitivity replay, not a live slate or paper decision.

Hold the last frozen XI Alpha and contextual/calibration artifacts fixed, even
though the XI was projected for MW16, not the target match. Reuse the frozen
historical rows to construct the target's historical context once. Compare the
actual stale Club Form, an age-only control and the refreshed Club Form.
"""
from __future__ import annotations

import argparse
import json
import sys
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from clubalpha.club_form import build_club_forms, score_match_observations
from clubalpha.club_form_refresh import METRICS, check_capture, sha256, utc, verify_form_manifest
from clubalpha.contextual_interaction import contextualize_prediction
from clubalpha.fixture_calibration import calibrate_fixture_forecast
from clubalpha.historical_fixtures import build_fixture_history
from clubalpha.prediction_lab import simulate_fixture
from research.build_current_matchweek_v1 import build_state, lineup_inputs
from scripts.build_club_form import load_json, load_jsonl


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--reference-root", type=Path, required=True)
    parser.add_argument("--refresh-dir", type=Path, required=True)
    parser.add_argument("--match-id", type=int, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    root = args.reference_root
    if args.output.exists():
        raise FileExistsError(args.output)
    refresh = load_json(args.refresh_dir / "refresh-manifest.json")
    cutoff = utc(refresh["cutoff_utc"])
    verify_form_manifest(args.refresh_dir / "club_form.jsonl", refresh, cutoff, research_only=True)
    if sha256(args.refresh_dir / "team_match_observations.jsonl") != refresh["observations_sha256"]:
        raise ValueError("refreshed_observations_hash_mismatch")
    capture = refresh["inputs"]

    def retained(key):
        return check_capture(capture[key], cutoff)

    frozen = load_json(root / "artifacts/current_matchweek/2026-12-16-mw16-provisional/manifest.json")
    contextual = load_json(root / "artifacts/contextual_interaction/2026-12-16-mw16-provisional/manifest.json")
    decisions = load_json(root / "artifacts/matchweek_research/2026-12-16-mw16-provisional/decisions.json")
    hashes = {}

    def pinned(record):
        path = root / record["path"]
        if sha256(path) != record["sha256"]:
            raise ValueError(f"pinned hash mismatch: {record['path']}")
        hashes[record["path"]] = record["sha256"]
        return path

    original_path = pinned(frozen["inputs"]["club_form"])
    if sha256(original_path) != sha256(retained("base_forms")):
        raise ValueError("refresh baseline does not equal frozen MW16 Club Form")
    original = load_jsonl(original_path)
    old_obs = load_jsonl(retained("base_observations"))
    new_obs = load_jsonl(args.refresh_dir / "team_match_observations.jsonl")
    config = load_json(ROOT / "config/club-form-v1.json")
    league = config["league_strength"]
    league_policy = load_json(ROOT / league["config_path"])[league["policy_key"]]
    teams = load_json(retained("base_teams"))
    squads = load_jsonl(retained("base_squads"))
    grades = load_jsonl(retained("base_grades"))

    def rescore(day):
        scored, _ = score_match_observations(old_obs, day, config, league_policy=league_policy)
        return build_club_forms(scored, teams, squads, grades, day, config)[0]

    # Verify the old scoring path independently, not merely the old file hash.
    old_day = date.fromisoformat(capture["base_as_of"])
    recomputed = rescore(old_day)
    if {r["team_id"]: (r["attack_z"], r["defense_z"], r["overall_form_z"]) for r in recomputed} != {
        r["team_id"]: (r["attack_z"], r["defense_z"], r["overall_form_z"]) for r in original
    }:
        raise ValueError("Dec 10 form scores did not reproduce")
    fixture = next(r for r in load_jsonl(pinned(frozen["inputs"]["fixtures"])) if r["match_id"] == args.match_id)
    if utc(fixture["kickoff_utc"]) <= cutoff:
        raise ValueError("replay target already kicked off at cutoff")
    league_row = next(r for r in refresh["fixtures"] if r["match_id"] == args.match_id)
    if league_row["status"] != "future" or utc(league_row["kickoff_utc"]) != utc(fixture["kickoff_utc"]):
        raise ValueError("target fixture schedule was not verified")
    history_config = load_json(pinned(frozen["inputs"]["historical_config"]))
    history_rows = load_jsonl(pinned(frozen["inputs"]["scored_history"]))
    history = build_fixture_history(fixture, history_rows, old_day, history_config)
    alpha_report = load_json(pinned(frozen["inputs"]["projected_xi_alpha"]))
    alpha = {r["team"]: r for r in alpha_report["clubs"]}
    scale = load_json(pinned(frozen["inputs"]["component_scales"]))
    goal = load_json(pinned(frozen["inputs"]["goal_model"]))
    prediction_config = load_json(pinned(frozen["inputs"]["prediction_config"]))
    fixture_config = load_json(pinned(frozen["inputs"]["fixture_config"]))
    style = load_json(pinned(contextual["inputs"]["style_matchup"]))
    styles = {r["team"]: r for r in style["teams"]}
    context_config = load_json(pinned(contextual["inputs"]["contextual_config"]))
    provenance = decisions["provenance"]
    cal_path = "artifacts/fixture_calibration/2026-12-07-mw14-settled/calibration.json"
    cal_config_path = "config/fixture-calibration-v1.json"
    cal = load_json(pinned({"path": cal_path, "sha256": provenance[cal_path]}))
    cal_config = load_json(pinned({"path": cal_config_path, "sha256": provenance[cal_config_path]}))
    home, away = fixture["home_team"], fixture["away_team"]

    def summary(prediction):
        p = prediction["probabilities"]
        return {"xg": prediction["predicted_xg"], "home_win": p["home_win"], "draw": p["draw"],
                "away_win": p["away_win"], "over_2_5": p["over"]["2.5"]}

    arms = {}
    for name, rows in (("stale_dec10", original), ("age_only", rescore(cutoff.date())),
                       ("refreshed", load_jsonl(args.refresh_dir / "club_form.jsonl"))):
        forms = {r["team"]: r for r in rows}
        state = build_state(fixture, forms[home], forms[away], alpha[home], alpha[away], history,
                            history_rows, cutoff.date(), fixture_config, history_config, "premier_league")
        prediction = simulate_fixture(state, scale, goal, prediction_config)
        context = contextualize_prediction(prediction, styles[home], styles[away], context_config)["contextual"]
        calibrated = calibrate_fixture_forecast({"fixture": fixture, "predicted_xg": context["predicted_xg"],
                                                 "probabilities": context["probabilities"]}, cal, cal_config)
        arms[name] = {"forms": {team: {k: forms[team][k] for k in ("as_of", "attack_z", "defense_z", "overall_form_z",
                      "attack_confidence", "defense_confidence", "evidence")} for team in (home, away)},
                      "state": {side: state[side]["components"] for side in ("home", "away")},
                      "weighted": prediction["fixture_intelligence"], "baseline": summary(prediction),
                      "contextual": summary(context), "calibrated": summary(calibrated)}

    def trace(row):
        return {k: row.get(k) for k in ("match_id", "team", "opponent", "kickoff_utc", "source", "source_evidence",
                *[m + "_" + s for m in METRICS for s in ("for", "against")], "metric_z", "recency_weight",
                "base_match_weight", "attack_match_z_raw", "defense_match_z_raw", "attack_match_z_adjusted",
                "defense_match_z_adjusted", "attack_metric_coverage", "defense_metric_coverage")}

    matches = {}
    for team in (home, away):
        matches[team] = {}
        for name, rows in (("old", old_obs), ("refreshed", new_obs)):
            pl = sorted((r for r in rows if r.get("source_scope") == "premier_league_current" and r["team"] == team),
                        key=lambda r: r["kickoff_utc"])
            matches[team][name] = [trace(r) for r in pl[-3:]]
    payload = {"status": "research_sensitivity_only_not_a_frozen_forecast_or_entry", "cutoff_utc": cutoff.isoformat(),
               "fixture": fixture, "league_fixture_id": league_row["league_fixture_id"], "held_fixed": hashes,
               "old_form_scores_reproduced_teams": len(original), "refresh_manifest_sha256": sha256(args.refresh_dir / "refresh-manifest.json"),
               "fixed_alpha": {t: {"original_target": alpha[t]["next_fixture"], "quality_and_effective_confidence": lineup_inputs(alpha[t])} for t in (home, away)},
               "fixed_history_as_of": old_day.isoformat(), "arms": arms, "club_rows": matches}
    with args.output.open("x", encoding="utf-8") as fp:
        json.dump(payload, fp, indent=2)
        fp.write("\n")
    print(json.dumps({"fixture": fixture["match_id"], "arms": {k: v["calibrated"] for k, v in arms.items()}}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
