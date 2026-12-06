#!/usr/bin/env python3
"""Append completed FotMob results to a frozen prediction slate."""

from __future__ import annotations

import argparse
import fcntl
import hashlib
import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit
from urllib.request import Request, urlopen


ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from clubalpha.contextual_backtest import (  # noqa: E402
    RESULT_VERSION,
    validate_contextual_results,
)
from clubalpha.fotmob import (  # noqa: E402
    FotMobClient,
    flatten_match_team_stats,
    league_matches,
    normalize_fixture,
)
from clubalpha.round_robin_archive import load_jsonl  # noqa: E402
from clubalpha.official_shadow import score_results  # noqa: E402


TEAM_STAT_FIELDS = (
    "expected_goals",
    "expected_goals_open_play",
    "expected_goals_set_play",
    "total_shots",
    "shots_on_target",
    "big_chances",
    "touches_opp_box",
    "possession_pct",
    "passes",
    "pass_accuracy_pct",
    "opposition_half_passes",
    "crosses_completed",
    "cross_accuracy_pct",
    "long_balls_completed",
    "long_ball_accuracy_pct",
    "tackles",
    "interceptions",
)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--archive-dir",
        type=Path,
        default=ROOT / "artifacts/contextual_interaction/2026-08-26",
    )
    parser.add_argument("--league-id", type=int, default=47)
    parser.add_argument("--season", default="2026/2027")
    parser.add_argument(
        "--cache-dir", type=Path, default=ROOT / "data/cache/fotmob"
    )
    parser.add_argument(
        "--use-cache",
        action="store_true",
        help="Do not refresh FotMob league and match-detail responses.",
    )
    parser.add_argument(
        "--public-match-page", action="append", default=[], metavar="URL",
        help="Read specific frozen matches from their public FotMob pages instead of the league API.",
    )
    parser.add_argument(
        "--verified-delay", nargs=3, metavar=("MATCH_ID", "REVISED_UTC", "OFFICIAL_URL"),
        help="Reconcile one independently verified same-day kickoff delay without rewriting the forecast.",
    )
    parser.add_argument(
        "--result-stream",
        choices=("contextual", "official"),
        default="contextual",
        help="Validate results against a contextual archive or official slate.",
    )
    return parser.parse_args()


def _lineup(payload: dict[str, Any], side: str) -> dict[str, Any]:
    lineup = ((payload.get("content") or {}).get("lineup") or {})
    team_lineup = lineup.get(f"{side}Team") or {}
    starters = [
        {
            "player_id": int(player["id"]),
            "player": player.get("name"),
            "position_id": player.get("positionId"),
        }
        for player in team_lineup.get("starters") or []
        if player.get("id") is not None
    ]
    return {
        "formation": team_lineup.get("formation"),
        "source": lineup.get("source"),
        "starter_ids": [player["player_id"] for player in starters],
        "starters": starters,
    }


def _team_stats(row: dict[str, Any]) -> dict[str, float | None]:
    return {field: row.get(f"{field}_for") for field in TEAM_STAT_FIELDS}


def _public_match_url(url: str) -> bool:
    parts = urlsplit(url)
    return (parts.scheme == "https" and parts.netloc == "www.fotmob.com"
            and parts.path.startswith("/matches/") and not parts.query and not parts.fragment)


def _public_match_page(url: str) -> dict[str, Any]:
    if not _public_match_url(url):
        raise ValueError("expected a canonical public FotMob match URL")
    request = Request(url, headers={"Accept": "text/html"})
    with urlopen(request, timeout=20) as response:
        if not _public_match_url(response.geturl()):
            raise ValueError("public FotMob page redirected outside the match pages")
        html = response.read().decode("utf-8")
    match = re.search(r'<script\b[^>]*\bid="__NEXT_DATA__"[^>]*>(.*?)</script>', html, re.S)
    if not match:
        raise ValueError("public FotMob page has no structured match data")
    return json.loads(match.group(1))["props"]["pageProps"]


def _verified_public_fixture(
    payload: dict[str, Any], predictions: dict[int, dict[str, Any]], league_id: int,
    *, verified_delay: tuple[int, str, str] | None = None,
    frozen_at_utc: str | None = None,
) -> dict[str, Any]:
    general = payload["general"]
    match_id = int(general["matchId"])
    if match_id not in predictions:
        raise ValueError(f"public FotMob match {match_id} is not in the frozen slate")
    fixture = predictions[match_id]["fixture"]
    status = payload["header"]["status"]
    kickoff = datetime.fromisoformat(status["utcTime"].replace("Z", "+00:00"))
    frozen = datetime.fromisoformat(fixture["kickoff_utc"].replace("Z", "+00:00"))
    if not (int(general["leagueId"]) == league_id
            and int(general["homeTeam"]["id"]) == int(fixture["home_team_id"])
            and int(general["awayTeam"]["id"]) == int(fixture["away_team_id"])):
        raise ValueError(f"public FotMob match {match_id} does not match the frozen fixture")
    delay_evidence = {}
    if verified_delay is not None and verified_delay[0] == match_id:
        _, revised_utc, source_url = verified_delay
        revised = datetime.fromisoformat(revised_utc.replace("Z", "+00:00"))
        frozen_at = datetime.fromisoformat((frozen_at_utc or "").replace("Z", "+00:00"))
        source = urlsplit(source_url)
        if not (
            revised.utcoffset() == frozen.utcoffset() == frozen_at.utcoffset()
            == timezone.utc.utcoffset(None)
            and source.scheme == "https" and source.hostname
            and not (source.username or source.password)
            and revised == kickoff and frozen_at < frozen < revised
            and frozen.date() == revised.date()
        ):
            raise ValueError(f"verified delay does not reconcile match {match_id}")
        delay_evidence = {
            "actual_kickoff_utc": revised.isoformat(),
            "kickoff_change_source_url": source_url,
        }
    elif kickoff != frozen:
        raise ValueError(f"public FotMob match {match_id} does not match the frozen fixture")
    finished = (general.get("finished") and status.get("finished")
                and not status.get("cancelled") and not status.get("awarded")
                and kickoff < datetime.now(timezone.utc))
    return {**fixture, **delay_evidence, "finished": bool(finished)}


def _result(
    prediction: dict[str, Any],
    fixture: dict[str, Any],
    payload: dict[str, Any],
    *,
    season: str,
    recorded_at_utc: str,
) -> dict[str, Any]:
    fixture = {**fixture, "season": season}
    rows = flatten_match_team_stats(payload, fixture)
    by_team = {int(row["team_id"]): row for row in rows}
    home_id = int(fixture["home_team_id"])
    away_id = int(fixture["away_team_id"])
    if home_id not in by_team or away_id not in by_team:
        raise ValueError(f"FotMob match {fixture['match_id']} has no team-stat pair")
    home = by_team[home_id]
    away = by_team[away_id]
    home_goals = int(home["goals_for"])
    away_goals = int(away["goals_for"])
    home_xg = home.get("expected_goals_for")
    away_xg = away.get("expected_goals_for")
    if home_xg is None or away_xg is None:
        raise ValueError(f"FotMob match {fixture['match_id']} has no complete xG pair")
    outcome = (
        "home_win"
        if home_goals > away_goals
        else "away_win" if away_goals > home_goals else "draw"
    )
    frozen = prediction["fixture"]
    return {
        "result_version": RESULT_VERSION,
        "recorded_at_utc": recorded_at_utc,
        "match_id": int(fixture["match_id"]),
        "season": season,
        "kickoff_utc": frozen["kickoff_utc"],
        "home_team_id": int(frozen["home_team_id"]),
        "home_team": frozen["home_team"],
        "away_team_id": int(frozen["away_team_id"]),
        "away_team": frozen["away_team"],
        "final_home_goals": home_goals,
        "final_away_goals": away_goals,
        "outcome": outcome,
        "actual_xg": {
            "home": float(home_xg),
            "away": float(away_xg),
            "total": float(home_xg) + float(away_xg),
        },
        "home_stats": _team_stats(home),
        "away_stats": _team_stats(away),
        "home_lineup": _lineup(payload, "home"),
        "away_lineup": _lineup(payload, "away"),
        "source": "FotMob",
        "source_match_id": str(fixture["match_id"]),
        "source_url": f"https://www.fotmob.com/matches/-/-#{fixture['match_id']}",
        "source_coverage_level": (payload.get("general") or {}).get(
            "coverageLevel"
        ),
    }


def main() -> int:
    args = parse_args()
    predictions_path = args.archive_dir / "predictions.jsonl"
    results_path = args.archive_dir / "results.jsonl"
    manifest_path = args.archive_dir / "manifest.json"
    if not manifest_path.is_file():
        raise FileNotFoundError("prediction slate must be frozen before collection")
    delay = None
    frozen_at = None
    if args.verified_delay:
        if not args.public_match_page or args.result_stream != "contextual":
            raise ValueError("verified delay requires a contextual public match page")
        match_id, revised_utc, source_url = args.verified_delay
        delay = (int(match_id), revised_utc, source_url)
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        if hashlib.sha256(predictions_path.read_bytes()).hexdigest() != (
            (manifest.get("outputs") or {}).get("predictions")
        ):
            raise ValueError("verified delay requires a matching frozen prediction hash")
        frozen_at = manifest.get("frozen_at_utc")
    predictions = load_jsonl(predictions_path)
    prediction_by_id = {
        int(row["fixture"]["match_id"]): row for row in predictions
    }
    client = FotMobClient(
        args.cache_dir,
        refresh=not args.use_cache,
        request_interval=0.25,
    )
    public_pages = {}
    if args.public_match_page:
        fixtures = {}
        for url in args.public_match_page:
            payload = _public_match_page(url)
            fixture = _verified_public_fixture(
                payload, prediction_by_id, args.league_id,
                verified_delay=delay, frozen_at_utc=frozen_at,
            )
            match_id = int(fixture["match_id"])
            fixtures[match_id] = fixture
            public_pages[match_id] = (url, payload)
        if delay is not None and delay[0] not in fixtures:
            raise ValueError("no supplied public match card matches the verified delay")
    else:
        league = client.league(args.league_id, args.season)
        fixtures = {
            int(fixture["match_id"]): {**fixture, "season": args.season}
            for fixture in (
                normalize_fixture(row, source_scope="premier_league_current")
                for row in league_matches(league)
            )
            if int(fixture["match_id"]) in prediction_by_id
        }
        missing = sorted(set(prediction_by_id) - set(fixtures))
        if missing:
            raise ValueError(f"FotMob league feed is missing frozen matches: {missing}")

    recorded_at = datetime.now(timezone.utc).isoformat()
    with results_path.open("a+", encoding="utf-8") as handle:
        fcntl.flock(handle.fileno(), fcntl.LOCK_EX)
        handle.seek(0)
        existing = [json.loads(line) for line in handle if line.strip()]
        validator = (
            score_results
            if args.result_stream == "official"
            else validate_contextual_results
        )
        validator(predictions, existing)
        existing_ids = {int(row["match_id"]) for row in existing}
        additions = []
        for match_id, fixture in fixtures.items():
            if match_id in existing_ids or not fixture["finished"]:
                continue
            public = public_pages.get(match_id)
            payload = public[1] if public else client.match(match_id)
            result = _result(
                prediction_by_id[match_id],
                fixture,
                payload,
                season=args.season,
                recorded_at_utc=recorded_at,
            )
            if args.result_stream == "official":
                result["result_version"] = "official_shadow_result_v1"
            if fixture.get("actual_kickoff_utc"):
                result["actual_kickoff_utc"] = fixture["actual_kickoff_utc"]
                result["kickoff_change_source_url"] = fixture["kickoff_change_source_url"]
            if public:
                result["source_url"] = public[0]
                cache = args.cache_dir / f"match_{match_id}.json"
                # Do not replace an existing API response.
                if not cache.exists():
                    with cache.open("x", encoding="utf-8") as out:
                        json.dump(payload, out, ensure_ascii=False, separators=(",", ":"))
            additions.append(result)
        additions.sort(key=lambda row: (row["kickoff_utc"], row["match_id"]))
        validator(predictions, [*existing, *additions])
        handle.seek(0, 2)
        for row in additions:
            handle.write(
                json.dumps(row, ensure_ascii=False, separators=(",", ":")) + "\n"
            )
        handle.flush()
        fcntl.flock(handle.fileno(), fcntl.LOCK_UN)

    pending = len(predictions) - len(existing) - len(additions)
    print(
        f"Appended {len(additions)} completed results; "
        f"ledger now has {len(existing) + len(additions)}/"
        f"{len(predictions)} fixtures ({pending} not yet recorded)."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
