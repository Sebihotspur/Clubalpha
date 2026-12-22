"""Offline PL Club Form refresh boundary. No collection or inference here.

The season's canonical IDs are retained. FPL Core match rows are evidence,
not fixture authority; the league schedule and corroborated finals decide
which matches are due. Existing observations are immutable.
"""
from __future__ import annotations

import hashlib
import math
from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any


VERSION = "pl_club_form_refresh_v1"
METRICS = {
    "goals": "score",
    "expected_goals": "expected_goals_xg",  # total xG, not npxG or xGOT
    "shots_on_target": "shots_on_target",
    "big_chances": "big_chances",
}
# Reviewed 2026/27 FPL ID -> Club Alpha ID. Never match by display name.
TEAM_IDS = dict(zip(range(1, 21), (
    9825, 10252, 8678, 9937, 10204, 8455, 8669, 9826, 8668, 9879,
    8667, 9902, 8463, 8650, 8456, 10260, 10261, 10203, 8586, 8472,
)))
MAX_SCHEDULE_AGE = timedelta(hours=24)
MAX_UNRESOLVED_DURATION = timedelta(hours=4)


def utc(value: Any, *, candidate_naive: bool = False) -> datetime:
    """Only candidate CSV kickoff is naive UTC, checked against league UTC."""
    parsed = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    if parsed.utcoffset() is None:
        if not candidate_naive:
            raise ValueError("timestamp requires timezone")
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc)


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def check_capture(record: dict, cutoff: datetime, *, fresh: bool = False) -> Path:
    """Verify retained bytes and actual observation time, not git author date."""
    observed = utc(record["observed_at_utc"])
    if observed > cutoff:
        raise ValueError("input_observed_after_cutoff")
    for field in ("published_at_utc", "commit_timestamp_utc"):
        if record.get(field) and utc(record[field]) > observed:
            raise ValueError("source_timestamp_after_observation")
    if fresh and cutoff - observed > MAX_SCHEDULE_AGE:
        raise ValueError("stale_league_schedule")
    if not record.get("source"):
        raise ValueError("missing_source")
    path = Path(record["path"])
    if sha256(path) != record["sha256"]:
        raise ValueError("input_hash_mismatch")
    return path


def integer(value: Any) -> int:
    number = float(value)
    if not math.isfinite(number) or not number.is_integer() or number < 0:
        raise ValueError("invalid_integer")
    return int(number)


def metric_value(value: Any, metric: str) -> float:
    if value is None or str(value).strip() == "":
        raise ValueError("missing_metric")
    number = float(value)
    if not math.isfinite(number) or number < 0:
        raise ValueError("invalid_metric")
    if metric != "expected_goals":
        integer(number)
    return number


def fixture_pair(row: dict) -> tuple[int, int]:
    return int(row["home_team_id"]), int(row["away_team_id"])


def reconcile(
    baseline: list[dict], registry: list[dict], league: list[dict],
    league_teams: list[dict], candidates: list[tuple[dict, dict]],
    corroborated: dict[int, dict], cutoff: datetime,
) -> tuple[list[dict], dict]:
    """Append validated two-sided observations; report every exclusion.

    Existing non-PL rows are retained (this is a PL-only refresh). Old PL rows
    are not replaced by revised third-party snapshots. A gap in a due final
    blocks a fresh build, even if both clubs have older usable form.
    """
    issues: list[dict] = []
    fixture_audit: list[dict] = []
    counts: Counter = Counter()

    def issue(reason: str, match_id: Any = None, *, blocking: bool = True, **extra: Any) -> None:
        issues.append({"reason": reason, "match_id": match_id, "blocking": blocking, **extra})

    codes: dict[int, int] = {}
    official_ids: set[int] = set()
    for team in league_teams:
        team_id, code = integer(team["id"]), integer(team["code"])
        if team_id in official_ids or code in codes or team_id not in TEAM_IDS:
            raise ValueError("duplicate_or_unknown_official_team")
        official_ids.add(team_id)
        codes[code] = TEAM_IDS[team_id]
    if official_ids != set(TEAM_IDS):
        raise ValueError("incomplete_official_team_registry")

    pl_registry = [r for r in registry if r.get("source_scope") == "premier_league_current"
                   and r.get("competition_id") == 47 and r.get("season") == "2026/2027"]
    by_pair, by_id = {}, {}
    for row in pl_registry:
        pair, mid = fixture_pair(row), integer(row["match_id"])
        if pair in by_pair or mid in by_id:
            raise ValueError("duplicate_canonical_fixture")
        by_pair[pair], by_id[mid] = row, row

    existing: dict[int, list[dict]] = defaultdict(list)
    seen = set()
    for row in baseline:
        mid, tid = integer(row["match_id"]), integer(row["team_id"])
        if (mid, tid) in seen:
            raise ValueError("duplicate_retained_observation")
        seen.add((mid, tid))
        if utc(row["kickoff_utc"]) >= cutoff:
            raise ValueError("retained_match_not_before_cutoff")
        evidence = row.get("source_evidence") or {}
        for field in ("observed_at_utc", "published_at_utc"):
            if evidence.get(field) and utc(evidence[field]) > cutoff:
                raise ValueError("retained_match_evidence_after_cutoff")
        if mid in by_id and row.get("source_scope") != "premier_league_current":
            raise ValueError("canonical_pl_observation_has_wrong_scope")
        if row.get("source_scope") == "premier_league_current":
            if mid not in by_id:
                raise ValueError("unregistered_retained_pl_match")
            existing[mid].append(row)

    source_rows: dict[int, list[tuple[dict, dict]]] = defaultdict(list)
    source_ids: Counter = Counter()
    for row, evidence in candidates:
        counts["candidate_rows"] += 1
        if row.get("tournament") != "prem":
            counts["non_pl_excluded"] += 1
            continue
        counts["candidate_pl_rows"] += 1
        try:
            mid = integer(row["fotmob_id"])
            if mid not in by_id or not row.get("match_id"):
                raise ValueError("unknown_canonical_id")
            source_ids[row["match_id"]] += 1
            source_rows[mid].append((row, evidence))
        except (KeyError, TypeError, ValueError, OverflowError) as exc:
            issue("invalid_candidate_identity", row.get("fotmob_id"), detail=str(exc))

    duplicate_candidates = {mid for mid, rows in source_rows.items()
                            if len(rows) != 1 or source_ids[rows[0][0]["match_id"]] != 1}
    for mid in sorted(duplicate_candidates):
        issue("duplicate_candidate_fixture", mid)

    official_seen, official_pairs, used = set(), set(), set()
    additions: list[dict] = []
    for official in league:
        league_id = integer(official["id"])
        pair = (TEAM_IDS[integer(official["team_h"])], TEAM_IDS[integer(official["team_a"])])
        if league_id in official_seen or pair in official_pairs:
            raise ValueError("duplicate_official_fixture")
        official_seen.add(league_id)
        official_pairs.add(pair)
        fixture = by_pair.get(pair)
        if fixture is None:
            issue("unmapped_official_fixture", league_fixture_id=league_id)
            continue
        mid = int(fixture["match_id"])
        used.add(mid)
        audit = {"match_id": mid, "league_fixture_id": league_id, "round": official.get("event"),
                 "home_team_id": pair[0], "away_team_id": pair[1],
                 "kickoff_utc": official.get("kickoff_time"), "status": "unverified"}
        fixture_audit.append(audit)
        if not official.get("kickoff_time"):
            audit["status"] = "postponed_or_unscheduled"
            if mid in existing or any(r.get("finished") == "True" for r, _ in source_rows[mid]):
                issue("postponed_fixture_with_final_evidence", mid)
            continue
        kickoff = utc(official["kickoff_time"])
        if not fixture.get("kickoff_utc") or kickoff != utc(fixture["kickoff_utc"]):
            audit["canonical_kickoff_revised"] = True
        if kickoff >= cutoff:
            audit["status"] = "future"
            if mid in existing or any(r.get("finished") == "True" for r, _ in source_rows[mid]):
                issue("future_fixture_with_final_evidence", mid)
            continue
        final = official.get("finished") is True
        try:
            score = [integer(official["team_h_score"]), integer(official["team_a_score"])]
        except (KeyError, TypeError, ValueError, OverflowError):
            score = None
        confirmation = corroborated.get(mid)
        if official.get("finished_provisional") is True and not final:
            final = bool(confirmation and confirmation.get("score") == score
                         and utc(confirmation["kickoff_utc"]) == kickoff
                         and utc(confirmation["observed_at_utc"]) <= cutoff
                         and confirmation.get("home_team") == fixture["home_team"]
                         and confirmation.get("away_team") == fixture["away_team"])
            if not final:
                issue("provisional_final_not_corroborated", mid)
        if not final:
            audit["status"] = "not_final"
            if mid in existing or any(r.get("finished") == "True" for r, _ in source_rows[mid]):
                issue("conflicting_final_status", mid)
            elif cutoff - kickoff > MAX_UNRESOLVED_DURATION:
                issue("past_kickoff_final_unverified", mid)
            continue
        counts["eligible_finals"] += 1
        audit["score"] = score
        audit["final_evidence"] = "league_finished" if official.get("finished") is True else "league_provisional_plus_verified_club_final"
        if score is None:
            issue("invalid_official_final_score", mid)
            continue
        retained = existing.get(mid, [])
        if retained:
            sides = {row["venue"]: row for row in retained}
            try:
                if (len(retained) != 2 or set(sides) != {"home", "away"}
                        or (int(sides["home"]["team_id"]), int(sides["away"]["team_id"])) != pair
                        or any(utc(r["kickoff_utc"]) != kickoff for r in retained)
                        or [r["goals_for"] for r in (sides["home"], sides["away"])] != score):
                    raise ValueError("identity_or_score")
                for metric in METRICS:
                    for side, other in (("home", "away"), ("away", "home")):
                        if metric_value(sides[side][metric + "_for"], metric) != metric_value(sides[other][metric + "_against"], metric):
                            raise ValueError("nonreciprocal_metric")
            except (KeyError, TypeError, ValueError) as exc:
                issue("retained_pl_observation_incomplete_or_conflicting", mid, detail=str(exc))
                continue
            counts["retained_finals"] += 1
            audit["status"] = "retained"

        rows = source_rows.get(mid, [])
        if not rows:
            if not retained:
                issue("missing_candidate_for_final", mid)
            continue
        if mid in duplicate_candidates:
            continue
        row, evidence = rows[0]
        try:
            observed = utc(evidence["observed_at_utc"])
            if not kickoff < observed <= cutoff:
                raise ValueError("candidate_not_observed_between_kickoff_and_cutoff")
            if evidence.get("published_at_utc") and utc(evidence["published_at_utc"]) > cutoff:
                raise ValueError("candidate_published_after_cutoff")
            if (codes[integer(row["home_team"])], codes[integer(row["away_team"])]) != pair:
                raise ValueError("ordered_team_codes_mismatch")
            if integer(row["gameweek"]) != integer(official["event"]):
                raise ValueError("gameweek_mismatch")
            if utc(row["kickoff_time"], candidate_naive=True) != kickoff:
                raise ValueError("kickoff_mismatch")
            if str(row["match_url"]).rsplit("#", 1)[-1] != str(mid):
                raise ValueError("source_url_id_mismatch")
            if row.get("finished") != "True" or row.get("stats_processed") != "True":
                raise ValueError("candidate_not_final_or_not_processed")
            values = {side: {m: metric_value(row.get(side + "_" + col), m) for m, col in METRICS.items()}
                      for side in ("home", "away")}
            if [values[s]["goals"] for s in ("home", "away")] != score:
                raise ValueError("official_score_mismatch")
        except (KeyError, TypeError, ValueError, OverflowError) as exc:
            issue("candidate_rejected", mid, detail=str(exc))
            continue
        counts["valid_candidate_finals"] += 1
        if retained:
            differences = [{"side": side, "metric": m, "retained": sides[side][m + "_for"], "candidate": v}
                           for side in values for m, v in values[side].items() if sides[side][m + "_for"] != v]
            if differences:
                issue("overlap_revision_retained", mid, blocking=False, differences=differences)
                counts["overlap_conflicts"] += 1
            else:
                counts["overlap_exact"] += 1
            continue
        for side, other in (("home", "away"), ("away", "home")):
            addition = {
                "match_id": mid, "source": "fpl_core_insights_fotmob_derived",
                "source_scope": "premier_league_current", "competition_id": 47,
                "competition": "Premier League", "season": "2026/2027",
                "kickoff_utc": official["kickoff_time"], "venue": side,
                "team_id": fixture[side + "_team_id"], "team": fixture[side + "_team"],
                "opponent_id": fixture[other + "_team_id"], "opponent": fixture[other + "_team"],
                "source_evidence": {**evidence, "source_match_id": row["match_id"],
                                    "league_fixture_id": league_id, "final_evidence": audit["final_evidence"]},
            }
            for metric, value in values[side].items():
                addition[metric + "_for"] = value
                addition[metric + "_against"] = values[other][metric]
            additions.append(addition)
        audit["status"] = "appended"
        counts["appended_finals"] += 1

    for mid in sorted(set(by_id) - used):
        issue("canonical_fixture_missing_from_league_schedule", mid)
    counts["official_fixtures"] = len(official_seen)
    counts.update({"schedule_" + status: n for status, n in Counter(r["status"] for r in fixture_audit).items()})
    counts["blocking_issues"] = sum(i["blocking"] for i in issues)
    counts["missing_eligible_finals"] = counts["eligible_finals"] - counts["retained_finals"] - counts["appended_finals"]
    return [*baseline, *additions], {"counts": dict(counts), "issues": issues, "fixtures": fixture_audit}


def verify_form_manifest(form_path: Path, manifest: dict, cutoff: datetime, *, research_only: bool) -> None:
    if manifest.get("version") != VERSION:
        raise ValueError("missing_PL_form_refresh_manifest")
    if utc(manifest["cutoff_utc"]) != cutoff:
        raise ValueError("stale_form_cutoff")
    if not manifest.get("complete") or manifest.get("counts", {}).get("blocking_issues") != 0 or manifest.get("counts", {}).get("missing_eligible_finals") != 0:
        raise ValueError("incomplete_PL_form_refresh")
    if not isinstance(manifest.get("research_only"), bool):
        raise ValueError("missing_source_clearance_status")
    if manifest.get("research_only") and not research_only:
        raise ValueError("research_source_not_cleared_for_forecast")
    if not manifest.get("research_only") and not manifest.get("permission_reference"):
        raise ValueError("source_permission_unverified")
    if manifest.get("form_sha256") != sha256(form_path):
        raise ValueError("form_manifest_hash_mismatch")


def verify_forecast_fixtures(fixtures: list[dict], manifest: dict, cutoff: datetime) -> None:
    """A stale or revised forecast schedule cannot undo the refresh boundary."""
    verified = {int(row["match_id"]): row for row in manifest["fixtures"]}
    if len(verified) != len(manifest["fixtures"]):
        raise ValueError("duplicate_refresh_fixture")
    if len({int(row["match_id"]) for row in fixtures}) != len(fixtures):
        raise ValueError("duplicate_slate_fixture")
    for row in fixtures:
        kickoff = utc(row["kickoff_utc"])
        match = verified.get(int(row["match_id"]))
        if (kickoff <= cutoff or not match or match["status"] != "future"
                or not match.get("kickoff_utc") or utc(match["kickoff_utc"]) != kickoff
                or match.get("round") != row.get("round") or fixture_pair(match) != fixture_pair(row)):
            raise ValueError("forecast_fixture_not_verified_for_cutoff")
