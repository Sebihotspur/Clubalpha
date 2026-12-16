#!/usr/bin/env python3
"""Reconcile local, review-approved E0 snapshots; emit an offline evaluation to stdout."""

import argparse
import csv
from hashlib import sha256
import json
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from evaluation.football_data_benchmark import evaluate, frozen_decision_rows, reconcile  # noqa: E402


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--csv", type=Path, required=True, help="Local Football-Data E0 season CSV")
    parser.add_argument("--league-fixtures", type=Path, required=True, help="Saved official FPL fixtures JSON")
    parser.add_argument("--canonical-fixtures", type=Path, required=True, help="Club Alpha fixture JSONL")
    parser.add_argument("--team-map", type=Path, required=True, help="Reviewed season-specific ID crosswalk")
    parser.add_argument("--first-round", type=int, required=True)
    parser.add_argument("--last-round", type=int, required=True)
    parser.add_argument("--league-observed-at", required=True, help="Actual official snapshot observation (ISO UTC)")
    parser.add_argument("--odds-observed-at", required=True, help="Actual CSV observation (ISO UTC), not quote time")
    parser.add_argument("--forecast", action="append", default=[], metavar="SHA256=PATH",
                        help="Independently pinned, already frozen decision packet; omit for coverage only")
    args = parser.parse_args(argv)
    if not 1 <= args.first_round <= args.last_round <= 38:
        parser.error("round range must be within 1–38")

    def fingerprint(path, blob):
        return {"name": path.name, "sha256": sha256(blob).hexdigest()}

    try:
        forecasts = []
        forecast_refs = []
        # Verify the decision inputs before reading any closing odds.
        for ref in args.forecast:
            checksum, _, name = ref.partition("=")
            if not name or not re.fullmatch(r"[a-f0-9]{64}", checksum):
                raise ValueError("--forecast must be SHA256=PATH")
            source = Path(name)
            frozen = source.read_bytes()
            doc = fingerprint(source, frozen)
            if doc["sha256"] != checksum:
                raise ValueError(f"frozen forecast checksum mismatch: {source.name}")
            forecasts.extend(frozen_decision_rows(json.loads(frozen)))
            forecast_refs.append(doc)

        league = args.league_fixtures.read_bytes()
        canonical = args.canonical_fixtures.read_bytes()
        team_map = args.team_map.read_bytes()
        mapping = json.loads(team_map)
        season = mapping["season"]
        if not re.fullmatch(r"20\d{2}/20\d{2}", season) or int(season[:4]) + 1 != int(season[5:]):
            raise ValueError("invalid crosswalk season")
        closes = args.csv.read_bytes()
        result = reconcile(
            closes.decode("utf-8-sig"), json.loads(league),
            [json.loads(row) for row in canonical.splitlines() if row.strip()],
            mapping["teams"], season=season, rounds=range(args.first_round, args.last_round + 1),
            league_observed_at_utc=args.league_observed_at, odds_observed_at_utc=args.odds_observed_at,
        )
        report = {
            "mode": "offline_evaluation" if args.forecast else "coverage_only",
            "prospective_enrollment_enabled": False,
            "provenance": {
                "league": {**fingerprint(args.league_fixtures, league),
                           "source_url": "https://fantasy.premierleague.com/api/fixtures/",
                           "observed_at_utc": args.league_observed_at},
                "benchmark": {**fingerprint(args.csv, closes),
                              "source_url": f"https://football-data.co.uk/mmz4281/{season[2:4]}{season[-2:]}/E0.csv",
                              "observed_at_utc": args.odds_observed_at},
                "canonical": fingerprint(args.canonical_fixtures, canonical),
                "team_map": fingerprint(args.team_map, team_map),
                "frozen_forecasts": forecast_refs,
            },
            **result,
            "comparison": evaluate(result, forecasts) if args.forecast else None,
        }
    except (OSError, ValueError, KeyError, csv.Error) as exc:
        parser.error(str(exc))
    print(json.dumps(report, ensure_ascii=False, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
