#!/usr/bin/env python3
"""Build a dated projected-XI Player Alpha table for one competition.

The module name is retained for backward compatibility, but the implementation
is shared by Premier League and Champions League runs.  Player formulas and XI
selection are therefore identical; only the target schedule changes.
"""

from __future__ import annotations

import argparse
import json
import statistics
import sys
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from clubalpha.fotmob import (  # noqa: E402
    FotMobClient,
    flatten_match_player_stats,
    league_matches,
    normalize_fixture,
    team_fixtures,
    team_squad,
)
from clubalpha.role_aware_alpha import attach_role_aware_alpha  # noqa: E402
from clubalpha.squad_selection_v2 import project_team_selection  # noqa: E402


def load_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def load_jsonl(path: Path) -> list[dict[str, Any]]:
    return [
        json.loads(line)
        for line in path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]


def merge_current_selection_rows(
    cached_rows: list[dict[str, Any]],
    fresh_competition_rows: list[dict[str, Any]],
    team_ids: set[int],
    as_of: str,
) -> list[dict[str, Any]]:
    """Reuse current cross-competition appearances without duplicates.

    Competition identity is retained so the locked selection policy still
    discounts cross-competition evidence and suppresses latest-XI persistence
    on a competition switch. Fresh target rows take precedence over cached copies.
    """

    indexed = {}
    for row in [*cached_rows, *fresh_competition_rows]:
        team_id = int(row.get("team_id") or -1)
        kickoff = str(row.get("kickoff_utc") or "")
        if team_id not in team_ids or not kickoff or kickoff[:10] > as_of:
            continue
        key = (team_id, int(row["match_id"]), int(row["player_id"]))
        indexed[key] = {**row, "selection_source": "current_season"}
    return [indexed[key] for key in sorted(indexed)]


def collect_shared_selection_rows(
    client: FotMobClient,
    team_ids: set[int],
    as_of: str,
    season_start: str,
) -> list[dict[str, Any]]:
    """Use completed cup/other-European lineups for selection only.

    These appearances do not enter Player Alpha, PL calibration or a PL
    results ledger. PL/UCL rows already exist in the foundation and are reused
    separately; friendlies remain in the explicit preseason input.
    """

    fixtures = {}
    for team_id in sorted(team_ids):
        for source in team_fixtures(client.team(team_id)):
            fixture = normalize_fixture(source, source_scope="shared_current_selection")
            kickoff = str(fixture.get("kickoff_utc") or "")
            if (
                fixture.get("finished")
                and not fixture.get("cancelled")
                and season_start <= kickoff[:10] <= as_of
                and fixture.get("competition_id") not in (47, 42, 489)
            ):
                fixtures[int(fixture["match_id"])] = fixture
    rows = []
    for match_id, fixture in sorted(fixtures.items()):
        rows.extend(flatten_match_player_stats(client.match(match_id), fixture))
    return rows


def display_grade(score: float) -> str:
    """A display label only; never an input to another model."""

    if score >= 75:
        return "S"
    if score >= 65:
        return "A+"
    if score >= 58:
        return "A"
    if score >= 52:
        return "B+"
    if score >= 46:
        return "B"
    if score >= 40:
        return "C+"
    if score >= 30:
        return "C"
    return "D"


def coverage_confidence(coverage: float) -> str:
    if coverage >= 0.95:
        return "high"
    if coverage >= 0.85:
        return "medium"
    return "low"


def normalized_squad(
    client: FotMobClient, team_id: int, team: str
) -> list[dict[str, Any]]:
    return [
        {
            "team_id": team_id,
            "team": team,
            "player_id": int(member["id"]),
            "player": member.get("name"),
            "squad_group": member.get("squadGroup"),
            "position": member.get("positionIdsDesc"),
            "injury": member.get("injury"),
        }
        for member in team_squad(client.team(team_id))
    ]


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--as-of", required=True)
    parser.add_argument("--season", default="2026/2027")
    parser.add_argument("--league-id", type=int, default=47)
    parser.add_argument("--competition-name", default="Premier League")
    parser.add_argument("--source-scope", default=None)
    parser.add_argument("--foundation-dir", type=Path, required=True)
    parser.add_argument("--grades", type=Path, required=True)
    parser.add_argument(
        "--config", type=Path, default=ROOT / "config/squad-selection-v2.json"
    )
    parser.add_argument(
        "--cache-dir", type=Path, default=Path("/private/tmp/clubalpha-fotmob-current")
    )
    parser.add_argument("--refresh", action="store_true")
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--audit-projection", type=Path,
                        help="Save full projected squad minutes and per-player populated grade metrics")
    args = parser.parse_args()

    source_scope = args.source_scope or (
        "premier_league_current"
        if args.league_id == 47
        else "champions_league_current"
        if args.league_id == 42
        else "competition_current"
    )

    client = FotMobClient(
        args.cache_dir,
        refresh=args.refresh,
        request_interval=0.12,
    )
    league = client.league(args.league_id, args.season)
    fixtures = []
    team_names: dict[int, str] = {}
    for source in league_matches(league):
        fixture = normalize_fixture(source, source_scope=source_scope)
        fixture["competition_id"] = args.league_id
        fixture["competition"] = args.competition_name
        fixtures.append(fixture)
        team_names[int(fixture["home_team_id"])] = fixture["home_team"]
        team_names[int(fixture["away_team_id"])] = fixture["away_team"]
    team_ids = set(team_names)

    current_rows = []
    for fixture in fixtures:
        if not fixture["finished"] or str(fixture["kickoff_utc"])[:10] > args.as_of:
            continue
        for row in flatten_match_player_stats(client.match(int(fixture["match_id"]))):
            if int(row.get("team_id") or -1) not in team_ids:
                continue
            current_rows.append(
                {
                    **row,
                    "kickoff_utc": fixture["kickoff_utc"],
                    "competition_id": args.league_id,
                    "competition": args.competition_name,
                    "selection_source": "current_season",
                }
            )

    current_rows = merge_current_selection_rows(
        [
            *load_jsonl(args.foundation_dir / "current_match_player_stats.jsonl"),
            *collect_shared_selection_rows(
                client, team_ids, args.as_of, f"{args.season.split('/')[0]}-07-01"
            ),
        ],
        current_rows,
        team_ids,
        args.as_of,
    )

    squads: dict[int, list[dict[str, Any]]] = defaultdict(list)
    for team_id in sorted(team_ids):
        squads[team_id] = normalized_squad(client, team_id, team_names[team_id])

    history: dict[int, list[dict[str, Any]]] = defaultdict(list)
    for row in load_jsonl(args.foundation_dir / "historical_match_player_stats.jsonl"):
        team_id = int(row.get("team_id") or -1)
        if team_id in team_ids:
            history[team_id].append({**row, "selection_source": "previous_season"})
    for row in load_jsonl(args.foundation_dir / "preseason_match_player_stats.jsonl"):
        team_id = int(row.get("team_id") or -1)
        if team_id in team_ids:
            history[team_id].append({**row, "selection_source": "preseason"})
    for row in current_rows:
        history[int(row["team_id"])].append(row)

    next_fixture = {}
    for team_id in team_ids:
        candidates = [
            fixture
            for fixture in fixtures
            if not fixture["finished"]
            and str(fixture["kickoff_utc"])[:10] >= args.as_of
            and team_id
            in {int(fixture["home_team_id"]), int(fixture["away_team_id"])}
        ]
        if candidates:
            next_fixture[team_id] = min(
                candidates, key=lambda fixture: fixture["kickoff_utc"]
            )

    grades = load_jsonl(args.grades)
    audit_lineups = {}
    if args.audit_projection:
        from clubalpha.fixture_audit import unique
        grade_by_id = unique(grades, lambda row: int(row["player_id"]))
    config = load_json(args.config)
    clubs = []
    for team_id in sorted(next_fixture, key=lambda item: team_names[item]):
        fixture = next_fixture[team_id]
        side = "home" if int(fixture["home_team_id"]) == team_id else "away"
        opponent = fixture["away_team"] if side == "home" else fixture["home_team"]
        projection = project_team_selection(
            history[team_id],
            squads[team_id],
            fixture["kickoff_utc"],
            args.league_id,
            config,
            team_id=team_id,
            team=team_names[team_id],
        )
        projection = attach_role_aware_alpha(projection, grades)
        aggregates = projection["role_aware_alpha"]["team_aggregates"]
        xi_ids = {
            int(row["player_id"]) for row in projection["predicted_starting_xi"]
        }
        expected_xi = []
        for row in projection["players"]:
            if int(row["player_id"]) not in xi_ids:
                continue
            pillars = row.get("alpha_pillars") or {}
            expected_xi.append(
                {
                    "player_id": row["player_id"],
                    "player": row["player"],
                    "role": row["selection_role"],
                    "expected_minutes": row["expected_minutes"],
                    "start_frequency": row["start_probability"],
                    "alpha_ability_z": row.get("alpha_ability_z"),
                    "scoring_threat_z": (pillars.get("scoring_threat") or {}).get("z"),
                    "chance_creation_z": (pillars.get("chance_creation") or {}).get("z"),
                    "defensive_prevention_z": (
                        pillars.get("defensive_prevention") or {}
                    ).get("z"),
                }
            )
        role_order = {"GK": 0, "DEF": 1, "MID": 2, "FWD": 3}
        expected_xi.sort(
            key=lambda row: (role_order[row["role"]], -row["expected_minutes"])
        )
        statuses: dict[str, list[str]] = defaultdict(list)
        for row in projection["players"]:
            if row["availability_status"] != "available":
                statuses[row["availability_status"]].append(row["player"])
        if args.audit_projection:
            players = []
            for row in projection["players"]:
                grade = grade_by_id.get(int(row["player_id"]))
                players.append({
                    "player_id": int(row["player_id"]),
                    "projected_minutes": row["expected_minutes"],
                    "availability_status": row["availability_status"],
                    "populated_metrics": sorted(grade["metrics"]) if grade else None,
                    "grade_version": grade["formula_version"] if grade else None,
                })
            audit_lineups.setdefault(int(fixture["match_id"]), {})[side] = {
                "lineup_kind": "projected", "players": players, "availability": dict(statuses),
                "alpha_minutes_coverage": aggregates["overall_alpha_ability"]["coverage"],
                "formation": projection["shape_projection"]["formation"],
                "selection_evidence": projection["evidence"],
            }
        clubs.append(
            {
                "team_id": team_id,
                "team": team_names[team_id],
                "next_fixture": {
                    "match_id": fixture["match_id"],
                    "kickoff_utc": fixture["kickoff_utc"],
                    "venue": side,
                    "opponent": opponent,
                },
                "formation": projection["shape_projection"]["formation"],
                "alpha": {
                    key: {"z": value["z"], "coverage": value["coverage"]}
                    for key, value in aggregates.items()
                },
                "expected_xi": expected_xi,
                "availability": dict(statuses),
                "evidence": projection["evidence"],
                "quality_flags": projection["quality_flags"],
                "projection_ready": projection["decision_boundaries"][
                    "projection_ready"
                ],
            }
        )

    alpha_values = [
        float(club["alpha"]["overall_alpha_ability"]["z"])
        for club in clubs
        if club["alpha"]["overall_alpha_ability"]["z"] is not None
    ]
    if len(alpha_values) < 2:
        raise ValueError("projected-XI Alpha requires at least two rated clubs")
    league_mean = statistics.mean(alpha_values)
    league_sd = statistics.stdev(alpha_values)
    for club in clubs:
        alpha_value = club["alpha"]["overall_alpha_ability"]["z"]
        coverage = float(club["alpha"]["overall_alpha_ability"]["coverage"])
        if alpha_value is None:
            club["league_relative_strength_index"] = None
            club["display_grade"] = "UNRATED"
            club["grade_confidence"] = "low"
            club["grade_provisional"] = True
            continue
        relative_z = (
            float(alpha_value) - league_mean
        ) / league_sd
        score = max(0.0, min(100.0, 50.0 + 15.0 * relative_z))
        club["league_relative_strength_index"] = round(score, 1)
        club["display_grade"] = display_grade(score)
        club["grade_confidence"] = coverage_confidence(coverage)
        club["grade_provisional"] = coverage < 0.95
    clubs.sort(
        key=lambda club: (
            club["alpha"]["overall_alpha_ability"]["z"] is None,
            -float(club["alpha"]["overall_alpha_ability"]["z"] or 0.0),
            club["team"],
        )
    )
    for rank, club in enumerate(clubs, 1):
        club["rank"] = rank

    competition_slug = (
        args.competition_name.lower().replace("&", "and").replace(" ", "_")
    )
    report = {
        "snapshot_version": (
            f"clubalpha_{competition_slug}_projected_xi_alpha_"
            f"{args.as_of.replace('-', '_')}"
        ),
        "as_of": args.as_of,
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "competition": {
            "id": args.league_id,
            "name": args.competition_name,
            "source_scope": source_scope,
            "season": args.season,
        },
        "source": (
            "FotMob current squads, injuries, current-season declared lineups, "
            "shared cup/European appearances, preseason detail, and 2025/26 match history"
        ),
        "selection_version": config["version"],
        "player_quality_version": "clubalpha_player_quality_v2",
        "method": {
            "current_selection_competition_ids": sorted(
                {int(row["competition_id"]) for row in current_rows}
            ),
            "current_selection_matches": len(
                {int(row["match_id"]) for row in current_rows}
            ),
            "supplementary_appearances_are_selection_only": True,
            "primary_grade": (
                "990-minute projected-squad weighted locked Alpha Ability z"
            ),
            "transition_source_weights": config["recent_evidence"][
                "source_weights"
            ],
            "strength_index": (
                "50 + 15 * within-snapshot z-score of team Alpha, capped 0-100; "
                "display only"
            ),
            "grade_confidence": (
                "high at 95% expected-minute Alpha coverage, medium at 85%, "
                "low below 85%"
            ),
            "not_in_grade": [
                "club_form",
                "historical_fixture_matchup",
                "opponent",
                "market_price",
            ],
        },
        "league_distribution": {
            "mean_team_alpha_z": round(league_mean, 6),
            "sample_sd": round(league_sd, 6),
            "rated_clubs": len(alpha_values),
            "unrated_clubs": len(clubs) - len(alpha_values),
        },
        "clubs": clubs,
        "decision_boundaries": {
            "full_fixture_prediction": False,
            "market_probability": False,
            "capital_ready": False,
            "selection_frequencies_calibrated": False,
        },
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    if args.audit_projection:
        from clubalpha.audit_workflow import write_new
        from clubalpha.fixture_audit import file_hash
        write_new(args.audit_projection, {
            "grade_version": report["player_quality_version"],
            "generated_at_utc": report["generated_at_utc"],
            "grading_input_sha256": file_hash(args.grades),
            "projection_sha256": file_hash(args.output),
            "selection_config_sha256": file_hash(args.config),
            "lineups": [{"match_id": key, "teams": teams}
                        for key, teams in sorted(audit_lineups.items())],
        })
    for club in clubs:
        alpha = club["alpha"]
        print(
            club["rank"],
            club["team"],
            club["display_grade"],
            club["league_relative_strength_index"],
            alpha["overall_alpha_ability"]["z"],
            alpha["attacking_unit_alpha_ability"]["z"],
            alpha["defensive_unit_alpha_ability"]["z"],
            alpha["scoring_threat"]["z"],
            alpha["chance_creation"]["z"],
            alpha["defensive_prevention"]["z"],
            alpha["overall_alpha_ability"]["coverage"],
        )


if __name__ == "__main__":
    main()
