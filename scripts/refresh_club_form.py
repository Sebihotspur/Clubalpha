#!/usr/bin/env python3
"""Build a dated PL Club Form refresh from *retained* input snapshots.

No network, no lineup/Player Quality refresh, no tactics, no paper decisions.
The capture manifest records source, observed UTC, path and SHA-256 for each
input; see docs/club-form-freshness.md. Never overwrite an earlier run.
"""
from __future__ import annotations

import argparse
import csv
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from clubalpha.club_form import build_club_forms, score_match_observations
from clubalpha.club_form_refresh import TEAM_IDS, VERSION, check_capture, reconcile, sha256, utc
from scripts.build_club_form import load_json, load_jsonl, write_json, write_jsonl


def run(captures: dict, cutoff_text: str, output: Path, *, research_only: bool,
        permission_reference: str | None = None) -> dict:
    cutoff = utc(cutoff_text)
    if not research_only:
        raise ValueError("fpl_core_source_permission_unverified: research-only required; a free-text reference cannot clear the hold")
    if output.exists() and any(output.iterdir()):
        raise FileExistsError(f"refusing to overwrite {output}")
    output.mkdir(parents=True, exist_ok=True)
    audit = {"version": VERSION, "cutoff_utc": cutoff.isoformat(), "research_only": research_only,
             "permission_reference": permission_reference, "complete": False,
             "inputs": captures, "non_pl_evidence": "retained_only_not_refreshed"}
    try:
        def path(key: str, *, fresh: bool = False) -> Path:
            try:
                return check_capture(captures[key], cutoff, fresh=fresh)
            except (KeyError, OSError, TypeError, ValueError) as exc:
                raise ValueError(f"{key}: {exc}") from exc

        old_rows = load_jsonl(path("base_observations"))
        old_forms = load_jsonl(path("base_forms"))
        registry = load_jsonl(path("canonical_fixtures"))
        league = load_json(path("league_fixtures", fresh=True))
        league_teams = load_json(path("league_teams"))["teams"]
        expected_pairs = {(h, a) for h in TEAM_IDS for a in TEAM_IDS if h != a}
        if len(league) != len(expected_pairs) or {(r["team_h"], r["team_a"]) for r in league} != expected_pairs:
            raise ValueError("incomplete_official_PL_season_schedule")
        teams = load_json(path("base_teams"))
        squads = load_jsonl(path("base_squads"))
        grades = load_jsonl(path("base_grades"))
        baseline_day = captures["base_as_of"]
        if any(r["as_of"] != baseline_day for r in old_forms):
            raise ValueError("baseline_form_date_mismatch")
        if any(utc(r["kickoff_utc"]).date().isoformat() > baseline_day for r in old_rows):
            raise ValueError("baseline_observations_after_snapshot_date")
        if baseline_day > cutoff.date().isoformat():
            raise ValueError("baseline_snapshot_after_cutoff")

        confirmations = {}
        for record in captures.get("corroborated_results", []):
            packet = load_json(check_capture(record, cutoff))
            if packet.get("competition") != "Premier League":
                raise ValueError("corroboration_not_premier_league")
            observed = utc(packet["observed_at_utc"])
            if observed > cutoff or observed > utc(record["observed_at_utc"]):
                raise ValueError("corroboration_observed_after_cutoff_or_capture")
            for fixture in packet["fixtures"]:
                if fixture.get("status") != "final":
                    continue
                mid = int(fixture["match_id"])
                if mid in confirmations:
                    raise ValueError("duplicate_corroborated_final")
                # Only independently verified club finals can corroborate a
                # provisional league score. Historical scores alone cannot.
                if not fixture.get("result_source_url"):
                    continue
                confirmations[mid] = {**fixture, "observed_at_utc": packet["observed_at_utc"]}

        candidates = []
        for record in captures["candidate_matches"]:
            candidate = check_capture(record, cutoff)
            if not record.get("source_commit"):
                raise ValueError("candidate_commit_missing")
            with candidate.open(encoding="utf-8", newline="") as fp:
                candidates.extend((row, record) for row in csv.DictReader(fp))

        rows, result = reconcile(old_rows, registry, league, league_teams, candidates, confirmations, cutoff)
        audit.update(result)
        if result["counts"]["blocking_issues"] or result["counts"]["missing_eligible_finals"]:
            write_json(output / "refresh-manifest.json", audit)
            return audit

        config_path = ROOT / "config/club-form-v1.json"
        config = load_json(config_path)
        policy = config["league_strength"]
        policy_path = ROOT / policy["config_path"]
        league_policy = load_json(policy_path)[policy["policy_key"]]
        # Refit the existing peer scales and recency across the same universe;
        # never score only newly added clubs or modify any form weights.
        scored, scales = score_match_observations(rows, cutoff.date(), config, league_policy=league_policy)
        forms, reference = build_club_forms(scored, teams, squads, grades, cutoff.date(), config)
        # Persist the restriction at the row level, not just in a removable
        # sidecar. This adapter cannot issue operational inputs while on hold.
        for row in [*scored, *forms]:
            row["research_only"] = True
        write_jsonl(output / "team_match_observations.jsonl", scored)
        write_jsonl(output / "club_form.jsonl", forms)
        audit.update({"complete": True, "form_version": config["version"],
                      "form_sha256": sha256(output / "club_form.jsonl"),
                      "observations_sha256": sha256(output / "team_match_observations.jsonl"),
                      "config_sha256": sha256(config_path), "league_policy_sha256": sha256(policy_path),
                      "reference": reference,
                      "pl_scales": scales.get("competition:47"),
                      "latest_retained_non_pl_kickoff_utc": max((r["kickoff_utc"] for r in old_rows
                          if r.get("source_scope") != "premier_league_current"), default=None)})
    except (KeyError, TypeError, ValueError, OSError) as exc:
        audit["error"] = str(exc)
        write_json(output / "refresh-manifest.json", audit)
        return audit
    write_json(output / "refresh-manifest.json", audit)
    return audit


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--captures", type=Path, required=True)
    parser.add_argument("--cutoff-utc", required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--research-only", action="store_true")
    parser.add_argument("--permission-reference", help="Optional receipt for review only; does not clear the source hold")
    args = parser.parse_args()
    result = run(load_json(args.captures), args.cutoff_utc, args.output_dir,
                 research_only=args.research_only, permission_reference=args.permission_reference)
    print(json.dumps({"complete": result["complete"], "counts": result.get("counts"), "error": result.get("error")}, indent=2))
    return 0 if result["complete"] else 2


if __name__ == "__main__":
    raise SystemExit(main())
