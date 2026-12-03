#!/usr/bin/env python3
"""Freeze a 1X2 agreement challenger without modifying the paper rules."""

import argparse
from datetime import datetime, timezone
from hashlib import sha256
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from clubalpha.bankroll_simulation import build_candidates, source_name
from clubalpha.fixture_calibration import calibrate_fixture_forecast
from clubalpha.research_cycle import load_json, load_jsonl

SIDES = ("home_win", "draw", "away_win")


def stamp(value):
    date = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if date.utcoffset() is None:
        raise ValueError("freeze timestamps must be timezone-aware")
    return date


def screen(full, league, candidate, minimum):
    leaders = [max(SIDES, key=forecast.get) for forecast in (full, league)]
    agreement = leaders[0] == leaders[1]
    conservative = min(full[leaders[0]], league[leaders[0]]) if agreement else None
    edge = conservative - candidate["best_ask"] if candidate and agreement else None
    if candidate and candidate["outcome"] != leaders[0]:
        raise ValueError("reference candidate doesn't match the published direction")
    if not candidate:
        status = "not_a_reference_candidate"
    elif not agreement:
        status = "blocked_leader_disagreement"
    elif edge + 1e-9 < minimum:
        status = "blocked_conservative_edge"
    else:
        status = "retained"
    return {
        "current_leader": leaders[0], "league_only_leader": leaders[1],
        "conservative_probability": conservative, "conservative_raw_edge": edge,
        "shadow_status": status,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--decisions", type=Path, required=True)
    parser.add_argument("--snapshot", type=Path, action="append", required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    decisions = load_json(args.decisions)
    provenance = decisions["provenance"]
    context_path = next(p for p in provenance if p.startswith("artifacts/contextual_interaction/")
                        and p.endswith("/predictions.jsonl"))
    calibration_path = next(p for p in provenance if p.startswith("artifacts/fixture_calibration/")
                            and p.endswith("/calibration.json"))
    config_path = "config/fixture-calibration-v1.json"
    for path in (context_path, calibration_path, config_path):
        if sha256((ROOT / path).read_bytes()).hexdigest() != provenance[path]:
            raise ValueError(f"frozen source hash mismatch: {path}")
    context = {int(r["fixture"]["match_id"]): r for r in load_jsonl(ROOT / context_path)}
    calibration = load_json(ROOT / calibration_path)
    config = load_json(ROOT / config_path)
    locked = ROOT / "config/bankroll-simulation-v1.json"
    execution = load_json(locked)
    snapshots = [load_json(path) for path in args.snapshot]
    decision_by_id = {int(row["match_id"]): row for row in decisions["fixtures"]}
    published_at = stamp(decisions["generated_at_utc"])
    for snapshot in snapshots:
        capture = stamp(snapshot["captured_at_utc"])
        for row in snapshot["fixtures"]:
            fixture = row["fixture"]
            published = decision_by_id[int(fixture["match_id"])]
            kickoff = stamp(fixture["kickoff_utc"])
            if not (published_at <= capture < kickoff and kickoff == stamp(published["kickoff_utc"])
                    and all(fixture[key] == published[key] for key in ("home_team", "away_team"))
                    and all(row["model"][key] == published["calibrated_probabilities"][key] for key in SIDES)):
                raise ValueError("market snapshot does not match the frozen pre-kickoff forecast")
    candidates, _ = build_candidates(snapshots, [], execution)
    source_times = {source_name(doc): doc["captured_at_utc"] for doc in snapshots}
    if any(stamp(value) > datetime.now(timezone.utc) for value in source_times.values()):
        raise ValueError("market snapshot timestamp is in the future")
    side_candidates = {row["match_id"]: row for row in candidates if row["market"] == "one_x_two"}
    rows = []
    for match_id, published in decision_by_id.items():
        if stamp(published["kickoff_utc"]) <= datetime.now(timezone.utc):
            continue
        base = context[match_id]
        if match_id in calibration["training_match_ids"]:
            raise ValueError("look-ahead: target fixture is in calibration training")
        model = {"fixture": base["fixture"], **base["contextual"]}
        full = calibrate_fixture_forecast(model, calibration, config)
        league = calibrate_fixture_forecast(model, {**calibration, "team_venue_modifiers": []}, config)
        if full["probabilities"] != published["calibrated_probabilities"]:
            raise ValueError("current model does not reconcile to the published forecast")
        market = side_candidates.get(match_id)
        saved_quote = {key: market[key] for key in (
            "outcome", "source", "best_ask", "spread", "top_ask_notional", "raw_model_edge",
        )} if market else None
        if saved_quote:
            saved_quote["captured_at_utc"] = source_times[saved_quote["source"]]
        rows.append({
            **{key: published[key] for key in ("match_id", "fixture", "kickoff_utc")},
            "published_side_call": published["side_decision"]["call"],
            "prematch_lineup_reliability": published["side_decision"]["evidence"]["lineup_reliability"],
            "current_probabilities": {key: full["probabilities"][key] for key in SIDES},
            "league_only_probabilities": {key: league["probabilities"][key] for key in SIDES},
            "reference_quote": saved_quote,
            **screen(full["probabilities"], league["probabilities"], market,
                     execution["selection"]["minimum_model_edge"]),
        })
    frozen = datetime.now(timezone.utc)
    rows = [row for row in rows if frozen < stamp(row["kickoff_utc"])]
    if not rows:
        raise ValueError("no unstarted fixtures; no shadow packet written")
    if stamp(calibration["learned_through_kickoff_utc"]) >= published_at:
        raise ValueError("calibration training must predate the published forecast")
    payload = {
        "version": "clubalpha_venue_agreement_shadow_v1", "competition": "Premier League",
        "matchweek": decisions["round"], "frozen_at_utc": frozen.isoformat(),
        "status": "research_only_no_rule_change", "already_started_excluded": len(decision_by_id) - len(rows),
        "reference": "locked standardized bankroll candidate screen, before fees; no staking",
        "inputs_sha256": {str(path.relative_to(ROOT)): sha256(path.read_bytes()).hexdigest()
                          for path in [args.decisions.resolve(), *(p.resolve() for p in args.snapshot), locked]},
        "forecasts": rows,
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open("x", encoding="utf-8") as out:
        out.write(json.dumps(payload, ensure_ascii=False, indent=2) + "\n")
    print(f"Frozen {len(rows)} 1X2 shadow comparisons: {args.output}")


if __name__ == "__main__":
    main()
