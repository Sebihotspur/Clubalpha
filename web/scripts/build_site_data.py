#!/usr/bin/env python3
"""Build the static Clubalpha website payload from frozen model artifacts."""

from __future__ import annotations

import json
import math
import shutil
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from clubalpha.official_shadow import score_results, validate_predictions  # noqa: E402
from clubalpha.round_robin_archive import validate_results  # noqa: E402
from clubalpha.forecast_boundary import require_operational_artifact  # noqa: E402
from web.scripts.dashboard_data import build_dashboard  # noqa: E402


ARTIFACT_DIR = ROOT / "artifacts/prediction_lab/2026-08-24"
STYLE_MATCHUP_ARTIFACT = ROOT / "artifacts/style_matchup/2026-08-25/style-matchups.json"
ROUND_ROBIN_DIR = ROOT / "artifacts/round_robin/2026-08-25"
CONTEXTUAL_DIR = ROOT / "artifacts/contextual_interaction/2026-08-26"
OFFICIAL_ROOT = ROOT / "artifacts/official_shadow"
RESEARCH_LOOP_DIR = ROOT / "artifacts/research_loop"
FIXTURE_CALIBRATION_DIR = ROOT / "artifacts/fixture_calibration"
BACKTEST_REPORT_PATTERN = "contextual-interaction-v1-backtest-*.json"
UCL_MATCHDAY_REVIEW = ROOT / "reports/ucl-matchday-4-review.json"
UCL_ALPHA_CYCLE = (
    ROOT / "reports/ucl-alpha-cycle-2026-10-27-league-adjusted.json"
)
UCL_CURRENT_DOMESTIC_COVERAGE = ROOT / "reports/domestic-current-coverage.json"
PL_MIDWEEK_REVIEW = ROOT / "reports/pl-midweek-review-2026-09-17.json"
CURRENT_MARKET_SNAPSHOT = (
    ROOT / "artifacts/market_snapshots/2026-10-06-mw6-polymarket.json"
)
CURRENT_MATCHWEEK_CONTEXTUAL_DIR = (
    ROOT / "artifacts/contextual_interaction/2026-10-06-mw6"
)
CURRENT_MATCHWEEK_BACKTEST = (
    ROOT / "reports/contextual-interaction-v1-backtest-2026-10-15.json"
)
CURRENT_MATCHWEEK_SETTLEMENT = (
    ROOT / "artifacts/matchweek_research/2026-10-06-mw6/settlement.json"
)
MATCHWEEK_SEVEN_CONTEXTUAL_DIR = (
    ROOT / "artifacts/contextual_interaction/2026-10-15-mw7"
)
PROVISIONAL_MATCHWEEK_PICKS = (
    ROOT / "artifacts/matchweek_research/2026-10-21-mw8-provisional/picks.json"
)
PROVISIONAL_MATCHWEEK_CONTEXTUAL = (
    ROOT / "artifacts/contextual_interaction/2026-10-21-mw8/predictions.jsonl"
)
MATCHWEEK_EIGHT_RESULTS = (
    ROOT / "artifacts/contextual_interaction/2026-10-21-mw8/results.jsonl"
)
MATCHWEEK_EIGHT_BACKTEST = (
    ROOT / "reports/contextual-interaction-v1-backtest-2026-10-26-mw8.json"
)
MATCHWEEK_NINE_DECISIONS = (
    ROOT
    / "artifacts/matchweek_research/2026-10-26-mw9-provisional/decisions.json"
)
MATCHWEEK_NINE_LOAD = (
    ROOT / "artifacts/prematch_load/2026-10-26-mw9.json"
)
MATCHWEEK_NINE_RESULTS = (
    ROOT / "artifacts/contextual_interaction/2026-10-26-mw9/results.jsonl"
)
MATCHWEEK_NINE_BACKTEST = (
    ROOT / "reports/contextual-interaction-v1-backtest-2026-11-02.json"
)
MATCHWEEK_NINE_SETTLEMENT = (
    ROOT
    / "artifacts/matchweek_research/2026-10-26-mw9-provisional/settlement.json"
)
UPCOMING_MATCHWEEK_DECISIONS = (
    ROOT
    / "artifacts/matchweek_research/2026-11-02-mw10-provisional/decisions.json"
)
UPCOMING_MATCHWEEK_LOAD = (
    ROOT / "artifacts/prematch_load/2026-11-02-mw10.json"
)
UPCOMING_MATCHWEEK_MARKET = (
    ROOT
    / "artifacts/market_snapshots/2026-11-02-mw10-provisional-polymarket.json"
)
UPCOMING_MATCHWEEK_RESULTS = (
    ROOT
    / "artifacts/contextual_interaction/2026-11-02-mw10-provisional/results.jsonl"
)
UPCOMING_MATCHWEEK_BACKTEST = (
    ROOT / "reports/contextual-interaction-v1-backtest-2026-11-08.json"
)
LATEST_MATCHWEEK_DECISIONS = (
    ROOT
    / "artifacts/matchweek_research/2026-11-09-mw11-provisional/decisions.json"
)
LATEST_MATCHWEEK_LOAD = (
    ROOT / "artifacts/prematch_load/2026-11-09-mw11/prematch-load.json"
)
LATEST_MATCHWEEK_RESULTS = (
    ROOT
    / "artifacts/contextual_interaction/2026-11-09-mw11-provisional/results.jsonl"
)
LATEST_MATCHWEEK_BACKTEST = (
    ROOT / "reports/contextual-interaction-v1-backtest-2026-11-23-mw11.json"
)
PROVISIONAL_MATCHWEEK_DECISIONS = (
    ROOT
    / "artifacts/matchweek_research/2026-11-23-mw12-provisional/decisions.json"
)
PROVISIONAL_MATCHWEEK_LOAD = (
    ROOT / "artifacts/prematch_load/2026-11-23-mw12/prematch-load.json"
)
PROVISIONAL_MATCHWEEK_GATE = (
    ROOT / "artifacts/market_gates/2026-11-23-mw12-provisional/gate.json"
)
PROVISIONAL_MATCHWEEK_RESULTS = (
    ROOT
    / "artifacts/contextual_interaction/2026-11-23-mw12-provisional/results.jsonl"
)
PROVISIONAL_PAPER_LEDGER = (
    ROOT / "artifacts/paper_performance/2026-11-23-mw12-provisional/ledger.json"
)
HISTORICAL_BANKROLL = (
    ROOT / "artifacts/paper_performance/2026-11-23-historical-bankroll-v1/bankroll.json"
)
MARKET_FOCUS_CONFIG = ROOT / "config/market-focus-v1.json"
PUBLIC_DIR = ROOT / "web/public"


def load_json(path: Path):
    return require_operational_artifact(path, json.loads(path.read_text(encoding="utf-8")), boundary="site source")


def load_jsonl(path: Path):
    rows = [
        json.loads(line)
        for line in path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    return require_operational_artifact(path, rows, boundary="site source")


def load_latest_research_state():
    """Load the most complete append-only checkpoint without a dated pointer."""

    candidates = []
    for path in RESEARCH_LOOP_DIR.glob("*/state.json"):
        state = load_json(path)
        if state.get("research_state_version") != "clubalpha_research_state_v1":
            continue
        coverage = state.get("coverage") or {}
        candidates.append(
            (
                int(coverage.get("completed_results") or 0),
                str(state.get("learned_through_kickoff_utc") or ""),
                str(state.get("as_of") or ""),
                str(path),
                state,
            )
        )
    if not candidates:
        raise ValueError("website requires at least one research-loop checkpoint")
    return max(candidates, key=lambda row: row[:4])[4]


def load_official_archives():
    """Load every immutable official slate in chronological order."""

    candidates = []
    for report_path in OFFICIAL_ROOT.glob("*/report.json"):
        directory = report_path.parent
        predictions_path = directory / "predictions.jsonl"
        results_path = directory / "results.jsonl"
        if not predictions_path.exists() or not results_path.exists():
            continue
        report = load_json(report_path)
        candidates.append(
            {
                "directory": directory,
                "report": report,
                "predictions": load_jsonl(predictions_path),
                "results": load_jsonl(results_path),
            }
        )
    if not candidates:
        raise ValueError("website requires at least one official shadow slate")
    return sorted(
        candidates,
        key=lambda row: (
            int(row["report"]["round"]),
            str(row["report"]["as_of_utc"]),
        ),
    )


def load_latest_backtest():
    """Load the newest completed official-slate diagnostic."""

    candidates = []
    for path in (ROOT / "reports").glob(BACKTEST_REPORT_PATTERN):
        report = load_json(path)
        if report.get("backtest_version") != "clubalpha_contextual_interaction_v1_backtest":
            continue
        prediction_source = str((report.get("sources") or {}).get("predictions") or "")
        if not prediction_source.startswith("artifacts/official_shadow/"):
            continue
        validation = report.get("validation") or {}
        candidates.append(
            (
                str(report.get("generated_at_utc") or ""),
                int(validation.get("completed_results") or 0),
                str(path),
                report,
            )
        )
    if not candidates:
        raise ValueError("website requires at least one contextual backtest")
    return max(candidates, key=lambda row: row[:3])[3]


def load_latest_fixture_calibration():
    """Load the most recent immutable venue/draw calibration artifact."""

    candidates = []
    for path in FIXTURE_CALIBRATION_DIR.glob("*/calibration.json"):
        artifact = load_json(path)
        if artifact.get("version") != "clubalpha_fixture_calibration_v1":
            continue
        audit_path = path.with_name("audit.json")
        if not audit_path.exists():
            continue
        candidates.append(
            (
                str(artifact.get("as_of") or ""),
                int(artifact.get("training_matches") or 0),
                "goal_environment_calibration" in artifact,
                str(path),
                artifact,
                load_json(audit_path),
            )
        )
    if not candidates:
        raise ValueError("website requires a fixture-calibration artifact")
    selected = max(candidates, key=lambda row: row[:4])
    return selected[4], selected[5]


def _hit_rate(hits: int, settled: int):
    return round(hits / settled, 6) if settled else None


def score_matchweek(predictions, results, *, official: bool):
    """Score 1X2, O/U 2.5, and BTTS without blending the markets."""

    result_by_id = {int(row["match_id"]): row for row in results}
    if len(result_by_id) != len(results):
        raise ValueError("matchweek history contains duplicate result ids")
    hits = {"one_x_two": 0, "over_under_2_5": 0, "btts": 0}
    settled = 0
    for row in predictions:
        match_id = int(row["fixture"]["match_id"])
        result = result_by_id.get(match_id)
        if result is None:
            continue
        settled += 1
        home_goals = int(result["final_home_goals"])
        away_goals = int(result["final_away_goals"])
        actual_outcome = (
            "home_win"
            if home_goals > away_goals
            else "away_win" if away_goals > home_goals else "draw"
        )
        if official:
            predicted_outcome = row["official_pick"]["outcome"]
            probabilities = row["model"]["probabilities"]
            over_probability = float(probabilities["over_2_5"])
        else:
            probabilities = row["contextual"]["probabilities"]
            predicted_outcome = max(
                ("home_win", "draw", "away_win"),
                key=lambda key: float(probabilities[key]),
            )
            over_probability = float(probabilities["over"]["2.5"])
        predicted_over = over_probability >= 0.5
        predicted_btts = float(probabilities["btts_yes"]) >= 0.5
        actual_over = home_goals + away_goals > 2
        actual_btts = home_goals > 0 and away_goals > 0
        hits["one_x_two"] += predicted_outcome == actual_outcome
        hits["over_under_2_5"] += predicted_over == actual_over
        hits["btts"] += predicted_btts == actual_btts

    kickoffs = sorted(row["fixture"]["kickoff_utc"] for row in predictions)
    return {
        "fixtures": len(predictions),
        "first_kickoff_utc": kickoffs[0] if kickoffs else None,
        "last_kickoff_utc": kickoffs[-1] if kickoffs else None,
        "settled": settled,
        "pending": len(predictions) - settled,
        "markets": {
            "one_x_two": {
                "label": "1X2",
                "hits": hits["one_x_two"],
                "settled": settled,
                "hit_rate": _hit_rate(hits["one_x_two"], settled),
            },
            "over_under_2_5": {
                "label": "O/U 2.5",
                "hits": hits["over_under_2_5"],
                "settled": settled,
                "hit_rate": _hit_rate(hits["over_under_2_5"], settled),
            },
            "btts": {
                "label": "BTTS",
                "hits": hits["btts"],
                "settled": settled,
                "hit_rate": _hit_rate(hits["btts"], settled),
            },
        },
    }


def score_market_snapshot(snapshot, results, *, btts_diagnostic):
    """Score the exact downstream probabilities shown to the user pre-match."""

    result_by_id = {int(row["match_id"]): row for row in results}
    hits = {"one_x_two": 0, "over_under_2_5": 0}
    settled = 0
    kickoffs = []
    for row in snapshot["fixtures"]:
        fixture = row["fixture"]
        kickoffs.append(fixture["kickoff_utc"])
        result = result_by_id.get(int(fixture["match_id"]))
        if result is None:
            continue
        settled += 1
        model = row["model"]
        leader = max(
            ("home_win", "draw", "away_win"),
            key=lambda key: float(model[key]),
        )
        actual_over = (
            int(result["final_home_goals"]) + int(result["final_away_goals"])
        ) > 2
        hits["one_x_two"] += leader == result["outcome"]
        hits["over_under_2_5"] += (float(model["over_2_5"]) >= 0.5) == actual_over
    kickoffs.sort()
    return {
        "fixtures": len(snapshot["fixtures"]),
        "first_kickoff_utc": kickoffs[0] if kickoffs else None,
        "last_kickoff_utc": kickoffs[-1] if kickoffs else None,
        "settled": settled,
        "pending": len(snapshot["fixtures"]) - settled,
        "markets": {
            "one_x_two": {
                "label": "1X2",
                "hits": hits["one_x_two"],
                "settled": settled,
                "hit_rate": _hit_rate(hits["one_x_two"], settled),
            },
            "over_under_2_5": {
                "label": "O/U 2.5",
                "hits": hits["over_under_2_5"],
                "settled": settled,
                "hit_rate": _hit_rate(hits["over_under_2_5"], settled),
            },
            "btts": btts_diagnostic,
        },
    }


def score_research_picks(picks, contextual_predictions, results):
    """Score only promoted calls while retaining BTTS as a full-slate diagnostic."""

    result_by_id = {int(row["match_id"]): row for row in results}
    context_by_id = {
        int(row["fixture"]["match_id"]): row for row in contextual_predictions
    }
    side_hits = side_calls = total_hits = total_calls = 0
    btts_hits = settled = 0
    for pick in picks["fixtures"]:
        match_id = int(pick["match_id"])
        result = result_by_id.get(match_id)
        if result is None:
            continue
        settled += 1
        if pick["side_call"] != "pass":
            side_calls += 1
            side_hits += pick["side_call"] == result["outcome"]
        goals = int(result["final_home_goals"]) + int(result["final_away_goals"])
        actual_total = "over_2_5" if goals > 2 else "under_2_5"
        if pick["total_call"] != "pass":
            total_calls += 1
            total_hits += pick["total_call"] == actual_total
        probabilities = context_by_id[match_id]["contextual"]["probabilities"]
        predicted_btts = float(probabilities["btts_yes"]) >= 0.5
        actual_btts = (
            int(result["final_home_goals"]) > 0
            and int(result["final_away_goals"]) > 0
        )
        btts_hits += predicted_btts == actual_btts
    kickoffs = sorted(
        context_by_id[int(row["match_id"])]["fixture"]["kickoff_utc"]
        for row in picks["fixtures"]
    )
    return {
        "fixtures": len(picks["fixtures"]),
        "first_kickoff_utc": kickoffs[0],
        "last_kickoff_utc": kickoffs[-1],
        "settled": settled,
        "pending": len(picks["fixtures"]) - settled,
        "markets": {
            "one_x_two": {
                "label": "1X2 promoted calls",
                "hits": side_hits,
                "settled": side_calls,
                "hit_rate": _hit_rate(side_hits, side_calls),
            },
            "over_under_2_5": {
                "label": "O/U 2.5 promoted calls",
                "hits": total_hits,
                "settled": total_calls,
                "hit_rate": _hit_rate(total_hits, total_calls),
            },
            "btts": {
                "label": "BTTS diagnostic",
                "hits": btts_hits,
                "settled": settled,
                "hit_rate": _hit_rate(btts_hits, settled),
            },
        },
    }


def score_matchweek_decisions(decisions, results):
    """Score promoted decisions while keeping probability leaders diagnostic."""

    result_by_id = {int(row["match_id"]): row for row in results}
    side_hits = side_calls = total_hits = total_calls = 0
    btts_hits = settled = 0
    for pick in decisions["fixtures"]:
        result = result_by_id.get(int(pick["match_id"]))
        if result is None:
            continue
        settled += 1
        side_call = pick["side_decision"]["call"]
        if side_call != "pass":
            side_calls += 1
            side_hits += side_call == result["outcome"]
        goals = int(result["final_home_goals"]) + int(
            result["final_away_goals"]
        )
        actual_total = "over_2_5" if goals > 2 else "under_2_5"
        total_call = pick["total_decision"]["call"]
        if total_call != "pass":
            total_calls += 1
            total_hits += total_call == actual_total
        predicted_btts = (
            float(pick["calibrated_probabilities"]["btts_yes"]) >= 0.5
        )
        actual_btts = (
            int(result["final_home_goals"]) > 0
            and int(result["final_away_goals"]) > 0
        )
        btts_hits += predicted_btts == actual_btts
    kickoffs = sorted(row["kickoff_utc"] for row in decisions["fixtures"])
    return {
        "fixtures": len(decisions["fixtures"]),
        "first_kickoff_utc": kickoffs[0],
        "last_kickoff_utc": kickoffs[-1],
        "settled": settled,
        "pending": len(decisions["fixtures"]) - settled,
        "markets": {
            "one_x_two": {
                "label": "1X2 promoted calls",
                "hits": side_hits,
                "settled": side_calls,
                "hit_rate": _hit_rate(side_hits, side_calls),
            },
            "over_under_2_5": {
                "label": "O/U 2.5 promoted calls",
                "hits": total_hits,
                "settled": total_calls,
                "hit_rate": _hit_rate(total_hits, total_calls),
            },
            "btts": {
                "label": "BTTS diagnostic",
                "hits": btts_hits,
                "settled": settled,
                "hit_rate": _hit_rate(btts_hits, settled),
            },
        },
    }


def build():
    report = load_json(ARTIFACT_DIR / "report.json")
    predictions = load_jsonl(ARTIFACT_DIR / "predictions.jsonl")
    style_matchup = load_json(STYLE_MATCHUP_ARTIFACT)
    round_robin_summary = load_json(ROUND_ROBIN_DIR / "summary.json")
    round_robin_predictions = load_jsonl(ROUND_ROBIN_DIR / "predictions.jsonl")
    round_robin_results = load_jsonl(ROUND_ROBIN_DIR / "results.jsonl")
    contextual_report = load_json(CONTEXTUAL_DIR / "report.json")
    contextual_predictions = load_jsonl(CONTEXTUAL_DIR / "predictions.jsonl")
    contextual_results = load_jsonl(CONTEXTUAL_DIR / "results.jsonl")
    official_archives = load_official_archives()
    current_official = official_archives[-1]
    official_report = current_official["report"]
    official_predictions = current_official["predictions"]
    official_results = current_official["results"]
    research_state = load_latest_research_state()
    latest_backtest = load_latest_backtest()
    fixture_calibration, fixture_calibration_audit = (
        load_latest_fixture_calibration()
    )
    ucl_matchday = load_json(UCL_MATCHDAY_REVIEW)
    ucl_alpha_cycle = load_json(UCL_ALPHA_CYCLE)
    ucl_current_domestic = load_json(UCL_CURRENT_DOMESTIC_COVERAGE)
    if not ucl_alpha_cycle["integrity"][
        "same_player_alpha_formulas_as_premier_league"
    ]:
        raise ValueError("UCL website requires the shared Player Alpha formulas")
    if not ucl_alpha_cycle["integrity"]["ucl_calibration_separate"]:
        raise ValueError("UCL and Premier League calibration must remain separate")
    if not ucl_alpha_cycle["integrity"][
        "club_form_league_strength_adjusted"
    ]:
        raise ValueError("UCL website requires league-strength-adjusted Club Form")
    if ucl_alpha_cycle["integrity"]["capital_deployment_ready"]:
        raise ValueError("UCL website refuses capital-ready research")
    if ucl_alpha_cycle["completed_evidence"]["matches"] != 54:
        raise ValueError("UCL pre-Matchday 4 cycle requires 54 completed observations")
    if ucl_alpha_cycle["upcoming"]["fixtures"] != 18:
        raise ValueError("UCL Matchday 4 requires 18 upcoming fixtures")
    if ucl_alpha_cycle["domestic_evidence"]["completed_matches"] < 286:
        raise ValueError("UCL website requires the October 27 domestic refresh")
    if ucl_matchday["scope"]["completed_matches"] != 18:
        raise ValueError("UCL Matchday 4 settlement requires 18 completed fixtures")
    if not ucl_matchday["integrity"]["predictions_frozen_before_kickoff"]:
        raise ValueError("UCL Matchday 4 settlement requires a frozen forecast")
    if not ucl_matchday.get("forecast_settlement"):
        raise ValueError("UCL Matchday 4 forecast settlement is missing")
    ucl_alpha_cycle["settled_matchday"] = ucl_matchday
    ucl_alpha_cycle["current_domestic_evidence"] = {
        "as_of": ucl_current_domestic["as_of"],
        "competitions": ucl_current_domestic["counts"]["competitions"],
        "foreign_ucl_clubs": ucl_current_domestic["counts"]["target_teams"],
        "completed_matches": ucl_current_domestic["counts"][
            "finished_selected_fixtures"
        ],
        "matches_with_player_detail": ucl_current_domestic["counts"][
            "matches_with_target_player_stats"
        ],
        "player_detail_coverage_pct": ucl_current_domestic["counts"][
            "target_player_detail_coverage_pct"
        ],
    }
    pl_midweek_review = {"matches": []}
    current_market_snapshot = load_json(CURRENT_MARKET_SNAPSHOT)
    current_matchweek_settlement = load_json(CURRENT_MATCHWEEK_SETTLEMENT)
    current_matchweek_contextual_predictions = load_jsonl(
        CURRENT_MATCHWEEK_CONTEXTUAL_DIR / "predictions.jsonl"
    )
    current_matchweek_results = load_jsonl(
        CURRENT_MATCHWEEK_CONTEXTUAL_DIR / "results.jsonl"
    )
    current_matchweek_backtest = load_json(CURRENT_MATCHWEEK_BACKTEST)
    matchweek_seven_predictions = load_jsonl(
        MATCHWEEK_SEVEN_CONTEXTUAL_DIR / "predictions.jsonl"
    )
    matchweek_seven_results = load_jsonl(
        MATCHWEEK_SEVEN_CONTEXTUAL_DIR / "results.jsonl"
    )
    provisional_picks = load_json(PROVISIONAL_MATCHWEEK_PICKS)
    provisional_contextual = load_jsonl(PROVISIONAL_MATCHWEEK_CONTEXTUAL)
    matchweek_eight_results = load_jsonl(MATCHWEEK_EIGHT_RESULTS)
    matchweek_eight_backtest = load_json(MATCHWEEK_EIGHT_BACKTEST)
    matchweek_nine_decisions = load_json(MATCHWEEK_NINE_DECISIONS)
    matchweek_nine_load = load_json(MATCHWEEK_NINE_LOAD)
    matchweek_nine_results = load_jsonl(MATCHWEEK_NINE_RESULTS)
    matchweek_nine_backtest = load_json(MATCHWEEK_NINE_BACKTEST)
    matchweek_nine_settlement = load_json(MATCHWEEK_NINE_SETTLEMENT)
    upcoming_decisions = load_json(UPCOMING_MATCHWEEK_DECISIONS)
    upcoming_load = load_json(UPCOMING_MATCHWEEK_LOAD)
    upcoming_market = load_json(UPCOMING_MATCHWEEK_MARKET)
    upcoming_results = load_jsonl(UPCOMING_MATCHWEEK_RESULTS)
    upcoming_backtest = load_json(UPCOMING_MATCHWEEK_BACKTEST)
    latest_decisions = load_json(LATEST_MATCHWEEK_DECISIONS)
    latest_load = load_json(LATEST_MATCHWEEK_LOAD)
    latest_results = load_jsonl(LATEST_MATCHWEEK_RESULTS)
    latest_backtest = load_json(LATEST_MATCHWEEK_BACKTEST)
    provisional_decisions = load_json(PROVISIONAL_MATCHWEEK_DECISIONS)
    provisional_load = load_json(PROVISIONAL_MATCHWEEK_LOAD)
    provisional_gate = load_json(PROVISIONAL_MATCHWEEK_GATE)
    provisional_results = load_jsonl(PROVISIONAL_MATCHWEEK_RESULTS)
    provisional_paper_ledger = load_json(PROVISIONAL_PAPER_LEDGER)
    historical_bankroll = load_json(HISTORICAL_BANKROLL)
    market_focus = load_json(MARKET_FOCUS_CONFIG)
    if market_focus.get("version") != "clubalpha_market_focus_v1":
        raise ValueError("website requires the locked market-focus contract")
    if [row["key"] for row in market_focus["active_markets"]] != [
        "one_x_two",
        "over_under_2_5",
    ]:
        raise ValueError("active market focus must remain 1X2 plus O/U 2.5")
    if market_focus["decision_boundaries"]["capital_deployment_ready"]:
        raise ValueError("website refuses capital-ready market focus")
    if contextual_report["decision_boundaries"]["capital_deployment_ready"]:
        raise ValueError("website refuses capital-ready contextual shadow data")
    if contextual_report["method"]["archetype_labels_used_in_math"]:
        raise ValueError("website refuses context that uses archetype labels in math")
    if fixture_calibration["decision_boundaries"]["capital_deployment_ready"]:
        raise ValueError("website refuses capital-ready fixture calibration")
    official_validation = validate_predictions(
        official_predictions,
        expected_round=int(official_report["round"]),
        expected_fixtures=10,
        as_of_utc=official_report["as_of_utc"],
    )
    official_score = score_results(official_predictions, official_results)
    matchweek_two_score = score_matchweek(
        contextual_predictions, contextual_results, official=False
    )
    current_contextual_score = score_matchweek(
        current_matchweek_contextual_predictions,
        current_matchweek_results,
        official=False,
    )
    current_matchweek_score = score_market_snapshot(
        current_market_snapshot,
        current_matchweek_results,
        btts_diagnostic=current_contextual_score["markets"]["btts"],
    )
    matchweek_seven_score = score_matchweek(
        matchweek_seven_predictions,
        matchweek_seven_results,
        official=False,
    )
    matchweek_eight_score = score_research_picks(
        provisional_picks,
        provisional_contextual,
        matchweek_eight_results,
    )
    matchweek_nine_score = score_matchweek_decisions(
        matchweek_nine_decisions,
        matchweek_nine_results,
    )
    upcoming_score = score_matchweek_decisions(
        upcoming_decisions,
        upcoming_results,
    )
    if upcoming_decisions["summary"]["capital_deployment_ready"]:
        raise ValueError("website refuses capital-ready matchweek decisions")
    if upcoming_decisions["refresh_gate"]["final_call_eligible"]:
        raise ValueError("provisional website slate cannot be final-call eligible")
    if len(upcoming_decisions["fixtures"]) != 10:
        raise ValueError("website requires ten upcoming Premier League fixtures")
    if {
        int(row["match_id"]) for row in upcoming_decisions["fixtures"]
    } != {
        int(row["fixture"]["match_id"]) for row in upcoming_market["fixtures"]
    }:
        raise ValueError("upcoming decisions and market snapshot do not reconcile")
    result_validation = validate_results(
        round_robin_predictions, round_robin_results
    )

    official_matchweeks = []
    cumulative_official = {
        "fixtures": 0,
        "settled": 0,
        "pending": 0,
        "hits": 0,
        "misses": 0,
        "raw_probability_leader_hits": 0,
    }
    for archive in official_archives:
        archive_report = archive["report"]
        archive_predictions = archive["predictions"]
        archive_results = archive["results"]
        week_score = score_matchweek(
            archive_predictions,
            archive_results,
            official=True,
        )
        result_by_id = {int(row["match_id"]): row for row in archive_results}
        raw_hits = 0
        for prediction in archive_predictions:
            result = result_by_id.get(int(prediction["fixture"]["match_id"]))
            if result is None:
                continue
            probabilities = prediction["model"]["probabilities"]
            leader = max(
                ("home_win", "draw", "away_win"),
                key=lambda key: float(probabilities[key]),
            )
            raw_hits += leader == result["outcome"]
        archive_score = score_results(archive_predictions, archive_results)
        cumulative_official["fixtures"] += archive_score["fixtures"]
        cumulative_official["settled"] += archive_score["settled"]
        cumulative_official["pending"] += archive_score["pending"]
        cumulative_official["hits"] += archive_score["hits"]
        cumulative_official["misses"] += archive_score["misses"]
        cumulative_official["raw_probability_leader_hits"] += raw_hits
        official_matchweeks.append(
            {
                "matchweek": int(archive_report["round"]),
                "name": f"Official Matchweek {archive_report['round']}",
                "source": "Official shadow slate",
                "status": "settled" if week_score["pending"] == 0 else "collecting",
                "counts_toward_promotion_gate": True,
                **week_score,
            }
        )
    official_matchweeks.sort(key=lambda row: int(row["matchweek"]), reverse=True)

    official_result_by_id = {
        int(row["match_id"]): row for row in official_results
    }
    raw_probability_hits = 0
    official_web_predictions = []
    for row in official_predictions:
        fixture = row["fixture"]
        match_id = int(fixture["match_id"])
        model = row["model"]
        probabilities = model["probabilities"]
        home_direction = model["context"]["home_attack"]
        away_direction = model["context"]["away_attack"]
        result = official_result_by_id.get(match_id)
        result_summary = None
        if result is not None:
            home_goals = int(result["final_home_goals"])
            away_goals = int(result["final_away_goals"])
            actual_outcome = str(result["outcome"])
            probability_leader = max(
                ("home_win", "draw", "away_win"),
                key=lambda key: float(probabilities[key]),
            )
            raw_probability_hits += probability_leader == actual_outcome
            predicted_over = float(probabilities["over_2_5"]) >= 0.5
            actual_over = home_goals + away_goals > 2
            predicted_btts = float(probabilities["btts_yes"]) >= 0.5
            actual_btts = home_goals > 0 and away_goals > 0
            result_summary = {
                "final_home_goals": home_goals,
                "final_away_goals": away_goals,
                "outcome": actual_outcome,
                "actual_xg": result["actual_xg"],
                "official_1x2_hit": row["official_pick"]["outcome"]
                == actual_outcome,
                "raw_probability_leader": probability_leader,
                "raw_1x2_hit": probability_leader == actual_outcome,
                "over_under_2_5_hit": predicted_over == actual_over,
                "btts_hit": predicted_btts == actual_btts,
            }
        official_web_predictions.append(
            {
                "match_id": match_id,
                "kickoff_utc": fixture["kickoff_utc"],
                "home_team": fixture["home_team"],
                "away_team": fixture["away_team"],
                "baseline": {"predicted_xg": model["base_predicted_xg"]},
                "predicted_xg": model["predicted_xg"],
                "probabilities": probabilities,
                "top_scoreline": model["most_likely_scorelines"][0]["score"],
                "official_pick": row["official_pick"],
                "translation_audit": row["translation_audit"],
                "research_lens": row["research_lens"],
                "verdict": model["context"]["verdict"],
                "goal_environment": model["context"]["goal_environment"],
                "directions": {
                    "home": {
                        "archetype": home_direction["attacker_archetype"],
                        "preferred_route": home_direction["preferred_route"]["label"],
                        "signal": home_direction["continuous_signal"],
                        "reliability": home_direction["combined_reliability"],
                        "xg_multiplier": home_direction["xg_multiplier"],
                    },
                    "away": {
                        "archetype": away_direction["attacker_archetype"],
                        "preferred_route": away_direction["preferred_route"]["label"],
                        "signal": away_direction["continuous_signal"],
                        "reliability": away_direction["combined_reliability"],
                        "xg_multiplier": away_direction["xg_multiplier"],
                    },
                },
                "status": "settled" if result_summary else "pending",
                "result": result_summary,
                "quality_flags": row["quality_flags"],
            }
        )
    official_web_predictions.sort(
        key=lambda row: (row["kickoff_utc"], row["match_id"])
    )
    featured_match_id = int(official_report["featured_match_id"])
    featured = next(
        row
        for row in official_web_predictions
        if row["match_id"] == featured_match_id
    )
    featured_pick = featured["official_pick"]
    promotion_gate = official_report["promotion_gate"]
    hit_rate = _hit_rate(
        cumulative_official["hits"], cumulative_official["settled"]
    )
    review_ready = (
        cumulative_official["settled"]
        >= promotion_gate["minimum_settled_fixtures"]
        and hit_rate is not None
        and hit_rate > promotion_gate["threshold_exclusive"]
    )

    # Preserve the original Prediction Lab and Holy Grail records exactly as
    # published. Official matchweek slates are a separate scoring stream, not
    # a rewrite of either earlier experiment.
    by_match = {int(row["match_id"]): row for row in report["next_round"]}
    original_pick_match_id = 5795429
    legacy_predictions = []
    for row in predictions:
        fixture = row["fixture"]
        match_id = int(fixture["match_id"])
        context = by_match[match_id]
        probabilities = row["probabilities"]
        legacy_predictions.append(
            {
                "match_id": match_id,
                "kickoff_utc": fixture["kickoff_utc"],
                "home_team": fixture["home_team"],
                "away_team": fixture["away_team"],
                "predicted_xg": row["predicted_xg"],
                "probabilities": {
                    "home_win": probabilities["home_win"],
                    "draw": probabilities["draw"],
                    "away_win": probabilities["away_win"],
                    "over_2_5": probabilities["over"]["2.5"],
                    "under_2_5": probabilities["under"]["2.5"],
                    "over_3_5": probabilities["over"]["3.5"],
                    "under_3_5": probabilities["under"]["3.5"],
                    "btts_yes": probabilities["btts_yes"],
                },
                "lean": context["lean"],
                "support": context["support"],
                "component_votes": context["component_votes"],
                "top_scoreline": row["most_likely_scorelines"][0]["score"],
                "official_pick": match_id == original_pick_match_id,
                "status": "pending",
            }
        )

    baseline_match_ids = {row["match_id"] for row in legacy_predictions}
    contextual_match_ids = {
        int(row["fixture"]["match_id"]) for row in contextual_predictions
    }
    if contextual_match_ids != baseline_match_ids:
        raise ValueError("contextual and baseline website slates do not reconcile")

    holy_grail_predictions = []
    for row in contextual_predictions:
        fixture = row["fixture"]
        match_id = int(fixture["match_id"])
        base = row["baseline"]
        context = row["contextual"]
        probabilities = context["probabilities"]
        home_direction = row["directional_context"]["home_attack"]
        away_direction = row["directional_context"]["away_attack"]
        holy_grail_predictions.append(
            {
                "match_id": match_id,
                "kickoff_utc": fixture["kickoff_utc"],
                "home_team": fixture["home_team"],
                "away_team": fixture["away_team"],
                "baseline": {
                    "predicted_xg": base["predicted_xg"],
                    "probabilities": {
                        "home_win": base["probabilities"]["home_win"],
                        "draw": base["probabilities"]["draw"],
                        "away_win": base["probabilities"]["away_win"],
                        "over_2_5": base["probabilities"]["over"]["2.5"],
                        "btts_yes": base["probabilities"]["btts_yes"],
                    },
                },
                "predicted_xg": context["predicted_xg"],
                "probabilities": {
                    "home_win": probabilities["home_win"],
                    "draw": probabilities["draw"],
                    "away_win": probabilities["away_win"],
                    "over_2_5": probabilities["over"]["2.5"],
                    "under_2_5": probabilities["under"]["2.5"],
                    "over_3_5": probabilities["over"]["3.5"],
                    "under_3_5": probabilities["under"]["3.5"],
                    "btts_yes": probabilities["btts_yes"],
                },
                "probability_change": row["change"]["probabilities"],
                "xg_change": row["change"]["predicted_xg"],
                "favorite": row["context_read"]["base_favorite"],
                "favorite_probability_delta": row["context_read"][
                    "favorite_probability_delta"
                ],
                "verdict": row["context_read"]["verdict"],
                "goal_environment": row["context_read"]["goal_environment"],
                "top_scoreline": context["most_likely_scorelines"][0]["score"],
                "directions": {
                    "home": {
                        "archetype": home_direction["attacker_archetype"],
                        "preferred_route": home_direction["preferred_route"]["label"],
                        "signal": home_direction["continuous_signal"],
                        "reliability": home_direction["combined_reliability"],
                        "xg_multiplier": home_direction["xg_multiplier"],
                    },
                    "away": {
                        "archetype": away_direction["attacker_archetype"],
                        "preferred_route": away_direction["preferred_route"]["label"],
                        "signal": away_direction["continuous_signal"],
                        "reliability": away_direction["combined_reliability"],
                        "xg_multiplier": away_direction["xg_multiplier"],
                    },
                },
                "quality_flags": row["quality_flags"],
            }
        )
    holy_grail_predictions.sort(
        key=lambda row: (row["kickoff_utc"], row["match_id"])
    )
    original_pick = next(
        row for row in legacy_predictions if row["official_pick"]
    )
    original_fair_decimal = 1.0 / original_pick["probabilities"]["over_2_5"]

    current_context_by_id = {
        int(row["fixture"]["match_id"]): row
        for row in current_matchweek_contextual_predictions
    }
    current_result_by_id = {
        int(row["match_id"]): row for row in current_matchweek_results
    }
    current_backtest_by_id = {
        int(row["match_id"]): row for row in current_matchweek_backtest["fixtures"]
    }
    market_match_ids = {
        int(row["fixture"]["match_id"])
        for row in current_market_snapshot["fixtures"]
    }
    settlement_by_id = {
        int(row["match_id"]): row for row in current_matchweek_settlement["fixtures"]
    }
    if market_match_ids != set(current_context_by_id):
        raise ValueError("current market and contextual slates do not reconcile")
    if set(current_result_by_id) != market_match_ids:
        raise ValueError("current website requires all ten settled results")
    if set(settlement_by_id) != market_match_ids:
        raise ValueError("current settlement and market slates do not reconcile")

    current_matchweek_predictions = []
    for row in current_market_snapshot["fixtures"]:
        fixture = row["fixture"]
        football = row["football_baseline"]
        decision = row["model"]
        match_id = int(fixture["match_id"])
        backtest = current_backtest_by_id[match_id]
        market_outcomes = row["one_x_two"]["outcomes"]
        football_leader = max(
            ("home_win", "draw", "away_win"),
            key=lambda key: float(decision[key]),
        )
        # Keep the three model stages explicit. ``football_baseline`` in the
        # frozen market snapshot is the contextual model, while the immutable
        # backtest retains the true pre-context baseline leader.
        base_leader = str(backtest["baseline_top_pick"])
        contextual_leader = str(backtest["contextual_top_pick"])
        market_leader = max(
            ("home_win", "draw", "away_win"),
            key=lambda key: float(
                market_outcomes[key]["market_no_vig_probability"]
            ),
        )
        result = current_result_by_id[match_id]
        actual_outcome = str(result["outcome"])
        actual_over = (
            int(result["final_home_goals"]) + int(result["final_away_goals"])
        ) > 2
        football_over = float(decision["over_2_5"]) >= 0.5
        market_over = float(
            row["over_under_2_5"]["over"]["book"]["midpoint"]
        ) >= 0.5
        current_matchweek_predictions.append(
            {
                "match_id": match_id,
                "kickoff_utc": fixture["kickoff_utc"],
                "home_team": fixture["home_team"],
                "away_team": fixture["away_team"],
                "predicted_xg": football["predicted_xg"],
                "probabilities": {
                    key: decision[key]
                    for key in ("home_win", "draw", "away_win")
                },
                "over_2_5": decision["over_2_5"],
                "football_leader": football_leader,
                "base_leader": base_leader,
                "contextual_leader": contextual_leader,
                "market_leader": market_leader,
                "market_no_vig": {
                    key: market_outcomes[key]["market_no_vig_probability"]
                    for key in ("home_win", "draw", "away_win")
                },
                "market_over_midpoint": row["over_under_2_5"]["over"]["book"][
                    "midpoint"
                ],
                "load_risk": row["prematch_load"],
                "status": "settled",
                "result": {
                    "final_home_goals": int(result["final_home_goals"]),
                    "final_away_goals": int(result["final_away_goals"]),
                    "actual_xg": result["actual_xg"],
                    "outcome": actual_outcome,
                    "football_1x2_hit": football_leader == actual_outcome,
                    "base_1x2_hit": base_leader == actual_outcome,
                    "contextual_1x2_hit": contextual_leader == actual_outcome,
                    "market_1x2_hit": market_leader == actual_outcome,
                    "over_under_2_5_hit": football_over == actual_over,
                    "market_over_under_2_5_hit": market_over == actual_over,
                    "review_class": backtest["review_class"],
                    "xg_process_outcome": backtest["xg_process_outcome"],
                },
                "shortlist": {
                    "side": bool(settlement_by_id[match_id]["side_shortlist"]),
                    "totals": bool(settlement_by_id[match_id]["totals_shortlist"]),
                },
            }
        )
    current_matchweek_predictions.sort(
        key=lambda row: (row["kickoff_utc"], row["match_id"])
    )

    def build_decision_predictions(decisions, load, market=None, market_gate=None):
        load_by_team = {row["team"]: row for row in load["teams"]}
        market_by_id = (
            {
                int(row["fixture"]["match_id"]): row
                for row in market["fixtures"]
            }
            if market
            else {}
        )
        gate_by_id = (
            {int(row["match_id"]): row for row in market_gate["fixtures"]}
            if market_gate
            else {}
        )
        predictions = []
        for row in decisions["fixtures"]:
            match_id = int(row["match_id"])
            side = row["side_decision"]
            total = row["total_decision"]
            price = market_by_id.get(match_id)
            gate = gate_by_id.get(match_id)
            side_price = None
            total_price = None
            if price:
                side_price = price["one_x_two"]["outcomes"][side["leader"]]
                if total["call"] == "over_2_5":
                    total_price = price["over_under_2_5"]["over"]
                elif total["call"] == "under_2_5":
                    total_price = price["over_under_2_5"]["under"]
            side_execution = (gate or {}).get("side", {}).get("best_execution")
            total_execution = (gate or {}).get("total", {}).get("best_execution")
            predictions.append(
                {
                    "match_id": match_id,
                    "kickoff_utc": row["kickoff_utc"],
                    "home_team": row["home_team"],
                    "away_team": row["away_team"],
                    "probabilities": row["calibrated_probabilities"],
                    "predicted_xg": row["calibrated_predicted_xg"],
                    "side_call": side["call"],
                    "side_leader": side["leader"],
                    "side_probability": side["leader_probability"],
                    "side_gap": side["leader_gap"],
                    "side_tier": side["tier"],
                    "side_reason": side["reason"],
                    "side_evidence": side["evidence"],
                    "side_best_ask": (
                        side_execution["best_ask"]
                        if side_execution
                        else side_price["book"]["best_ask"] if side_price else None
                    ),
                    "side_edge": (
                        side_execution["raw_edge"]
                        if side_execution
                        else side_price["edge_vs_best_ask"] if side_price else None
                    ),
                    "total_call": total["call"],
                    "over_2_5_probability": total["over_probability"],
                    "total_reason": total["reason"],
                    "total_best_ask": (
                        total_execution["best_ask"]
                        if total_execution
                        else total_price["book"]["best_ask"] if total_price else None
                    ),
                    "total_edge": (
                        total_execution["raw_edge"]
                        if total_execution
                        else total_price["edge_vs_best_ask"] if total_price else None
                    ),
                    "total_price_outcome": (
                        gate["total"]["evaluated_outcome"]
                        if total_execution else total["call"] if total_price else None
                    ),
                    "paper_positions": (gate or {}).get("paper_positions", []),
                    "context_verdict": side["evidence"]["context_verdict"],
                    "load": (
                        f"{load_by_team[row['home_team']]['risk']} / "
                        f"{load_by_team[row['away_team']]['risk']}"
                    ),
                    "final_call_eligible": row["final_call_eligible"],
                }
            )
        return sorted(
            predictions,
            key=lambda prediction: (
                prediction["kickoff_utc"], prediction["match_id"]
            ),
        )

    matchweek_nine_predictions = build_decision_predictions(
        matchweek_nine_decisions,
        matchweek_nine_load,
    )
    upcoming_predictions = build_decision_predictions(
        upcoming_decisions,
        upcoming_load,
        upcoming_market,
    )
    latest_predictions = build_decision_predictions(
        latest_decisions,
        latest_load,
    )
    provisional_predictions = build_decision_predictions(
        provisional_decisions,
        provisional_load,
        market_gate=provisional_gate,
    )
    upcoming_result_by_id = {
        int(row["match_id"]): row for row in upcoming_results
    }
    upcoming_backtest_by_id = {
        int(row["match_id"]): row for row in upcoming_backtest["fixtures"]
    }
    for row in upcoming_predictions:
        result = upcoming_result_by_id.get(int(row["match_id"]))
        row["status"] = "settled" if result else "pending"
        row["result"] = None
        if result is None:
            continue
        actual_over = (
            int(result["final_home_goals"])
            + int(result["final_away_goals"])
        ) > 2
        total_hit = None
        if row["total_call"] != "pass":
            total_hit = (row["total_call"] == "over_2_5") == actual_over
        leader_hit = row["side_leader"] == result["outcome"]
        review = upcoming_backtest_by_id[int(row["match_id"])]
        row["result"] = {
            "final_home_goals": int(result["final_home_goals"]),
            "final_away_goals": int(result["final_away_goals"]),
            "outcome": result["outcome"],
            "actual_xg": result["actual_xg"],
            "leader_hit": leader_hit,
            "side_hit": (
                None
                if row["side_call"] == "pass"
                else row["side_call"] == result["outcome"]
            ),
            "total_hit": total_hit,
            "review_class": review["review_class"],
            "xg_process_outcome": review["xg_process_outcome"],
        }

    def attach_decision_results(predictions, results, backtest):
        result_by_id = {int(row["match_id"]): row for row in results}
        backtest_by_id = {
            int(row["match_id"]): row for row in backtest["fixtures"]
        }
        for row in predictions:
            result = result_by_id.get(int(row["match_id"]))
            row["status"] = "settled" if result else "pending"
            row["result"] = None
            if result is None:
                continue
            actual_over = (
                int(result["final_home_goals"])
                + int(result["final_away_goals"])
            ) > 2
            total_hit = None
            if row["total_call"] != "pass":
                total_hit = (row["total_call"] == "over_2_5") == actual_over
            review = backtest_by_id[int(row["match_id"])]
            row["result"] = {
                "final_home_goals": int(result["final_home_goals"]),
                "final_away_goals": int(result["final_away_goals"]),
                "outcome": result["outcome"],
                "actual_xg": result["actual_xg"],
                "leader_hit": row["side_leader"] == result["outcome"],
                "side_hit": (
                    None
                    if row["side_call"] == "pass"
                    else row["side_call"] == result["outcome"]
                ),
                "total_hit": total_hit,
                "review_class": review["review_class"],
                "xg_process_outcome": review["xg_process_outcome"],
            }

    attach_decision_results(latest_predictions, latest_results, latest_backtest)
    latest_score = score_matchweek_decisions(latest_decisions, latest_results)
    provisional_score = score_matchweek_decisions(
        provisional_decisions,
        provisional_results,
    )
    latest_leader_hits = sum(
        bool(row["result"] and row["result"]["leader_hit"])
        for row in latest_predictions
    )
    settled_latest_shortlist_score = {
        "hits": latest_leader_hits,
        "settled": len(latest_results),
        "hit_rate": _hit_rate(latest_leader_hits, len(latest_results)),
    }
    latest_mean_predicted_xg = round(
        sum(float(row["predicted_xg"]["total"]) for row in latest_predictions)
        / len(latest_predictions),
        3,
    )
    latest_mean_total_goals = round(
        sum(
            int(row["final_home_goals"]) + int(row["final_away_goals"])
            for row in latest_results
        )
        / len(latest_results),
        3,
    )

    settled_upcoming = [row for row in upcoming_predictions if row["result"]]
    upcoming_calibrated_leader_hits = sum(
        bool(row["result"]["leader_hit"]) for row in settled_upcoming
    )
    upcoming_calibrated_leader_score = {
        "hits": upcoming_calibrated_leader_hits,
        "settled": len(settled_upcoming),
        "hit_rate": _hit_rate(
            upcoming_calibrated_leader_hits,
            len(settled_upcoming),
        ),
    }
    upcoming_mean_predicted_xg = round(
        sum(float(row["predicted_xg"]["total"]) for row in settled_upcoming)
        / len(settled_upcoming),
        3,
    )
    upcoming_mean_total_goals = round(
        sum(
            int(row["result"]["final_home_goals"])
            + int(row["result"]["final_away_goals"])
            for row in settled_upcoming
        )
        / len(settled_upcoming),
        3,
    )

    matchweek_nine_result_by_id = {
        int(row["match_id"]): row for row in matchweek_nine_results
    }
    matchweek_nine_backtest_by_id = {
        int(row["match_id"]): row
        for row in matchweek_nine_backtest["fixtures"]
    }
    latest_matchweek_predictions = []
    for row in matchweek_nine_predictions:
        match_id = int(row["match_id"])
        result = matchweek_nine_result_by_id[match_id]
        backtest = matchweek_nine_backtest_by_id[match_id]
        actual_over = (
            int(result["final_home_goals"])
            + int(result["final_away_goals"])
        ) > 2
        total_hit = None
        if row["total_call"] != "pass":
            total_hit = (row["total_call"] == "over_2_5") == actual_over
        latest_matchweek_predictions.append(
            {
                **row,
                "status": "settled",
                "result": {
                    "final_home_goals": int(result["final_home_goals"]),
                    "final_away_goals": int(result["final_away_goals"]),
                    "outcome": result["outcome"],
                    "actual_xg": result["actual_xg"],
                    "side_hit": (
                        None
                        if row["side_call"] == "pass"
                        else row["side_call"] == result["outcome"]
                    ),
                    "total_hit": total_hit,
                    "review_class": backtest["review_class"],
                    "xg_process_outcome": backtest["xg_process_outcome"],
                },
            }
        )

    latest_shortlist_score = matchweek_nine_settlement["summary"][
        "calibrated_probability_leader_one_x_two"
    ]
    upcoming_accuracy_shortlist = []
    upcoming_price_shortlist = []
    for row in upcoming_predictions:
        if row["side_call"] != "pass":
            candidate = {
                "match_id": row["match_id"],
                "fixture": f"{row['home_team']} vs {row['away_team']}",
                "market": "one_x_two",
                "call": row["side_call"],
                "probability": row["side_probability"],
                "best_ask": row["side_best_ask"],
                "edge": row["side_edge"],
            }
            upcoming_accuracy_shortlist.append(candidate)
            if row["side_edge"] is not None and row["side_edge"] >= 0.05:
                upcoming_price_shortlist.append(candidate)
        if row["total_call"] != "pass":
            probability = (
                row["over_2_5_probability"]
                if row["total_call"] == "over_2_5"
                else 1.0 - row["over_2_5_probability"]
            )
            candidate = {
                "match_id": row["match_id"],
                "fixture": f"{row['home_team']} vs {row['away_team']}",
                "market": "over_under_2_5",
                "call": row["total_call"],
                "probability": round(probability, 6),
                "best_ask": row["total_best_ask"],
                "edge": row["total_edge"],
            }
            upcoming_accuracy_shortlist.append(candidate)
            if row["total_edge"] is not None and row["total_edge"] >= 0.05:
                upcoming_price_shortlist.append(candidate)
    pending_preleague_kickoffs = [
        row["pending_preleague_fixture"]["kickoff_utc"]
        for row in upcoming_load["teams"]
        if row.get("pending_preleague_fixture")
    ]

    provisional_accuracy_shortlist = []
    for row in provisional_predictions:
        if row["side_call"] != "pass":
            provisional_accuracy_shortlist.append(
                {
                    "match_id": row["match_id"],
                    "fixture": f"{row['home_team']} vs {row['away_team']}",
                    "market": "one_x_two",
                    "call": row["side_call"],
                    "probability": row["side_probability"],
                    "best_ask": row["side_best_ask"],
                    "edge": row["side_edge"],
                }
            )
        if row["total_call"] != "pass":
            probability = (
                row["over_2_5_probability"]
                if row["total_call"] == "over_2_5"
                else 1.0 - row["over_2_5_probability"]
            )
            provisional_accuracy_shortlist.append(
                {
                    "match_id": row["match_id"],
                    "fixture": f"{row['home_team']} vs {row['away_team']}",
                    "market": "over_under_2_5",
                    "call": row["total_call"],
                    "probability": round(probability, 6),
                    "best_ask": row["total_best_ask"],
                    "edge": row["total_edge"],
                }
            )
    gate_by_id = {
        int(row["match_id"]): row for row in provisional_gate["fixtures"]
    }
    bankroll_reference = float(
        historical_bankroll["simulation"]["ending_bankroll"]
    )
    paper_positions = []
    for row in provisional_paper_ledger["books"]["official_paper"]:
        gate_key = "side" if row["market"] == "one_x_two" else "total"
        gate = gate_by_id[int(row["match_id"])][gate_key]
        bankroll_fraction = float(gate["paper_bankroll_fraction"])
        paper_positions.append(
            {
                **row,
                "paper_bankroll_fraction": bankroll_fraction,
                "bankroll_reference": round(bankroll_reference, 2),
                "paper_risk_units": round(
                    min(
                        bankroll_reference * bankroll_fraction,
                        float(gate["best_execution"]["top_ask_notional"]),
                    ),
                    2,
                ),
                "maximum_full_risk_units": round(
                    bankroll_reference * 0.01,
                    2,
                ),
                "real_capital_units": 0.0,
            }
        )
    paper_price_shortlist = [
        {
            "match_id": row["match_id"],
            "fixture": row["fixture"],
            "market": row["market"],
            "call": row["outcome"],
            "probability": row["model_probability"],
            "best_ask": row["captured_best_ask"],
            "edge": row["model_vs_executable_ask"],
            "position_size_multiplier": row["position_size_multiplier"],
        }
        for row in paper_positions
    ]

    site = {
        "meta": {
            "site_version": "clubalpha_web_v0_21_1_mw12_paper_position",
            "prediction_version": official_report["report_version"],
            "as_of": official_report["as_of_utc"],
            "generated_at_utc": provisional_paper_ledger["generated_at_utc"],
            "context_as_of": "2026-08-26",
            "context_version": contextual_report["report_version"],
            "simulations": 50000,
            "fixture_count": len(official_web_predictions),
            "scale_training_sides": report["counts"]["scale_training_fixture_sides"],
            "scale_validation_sides": 200,
            "goal_training_matches": report["counts"]["goal_training_matches"],
            "goal_validation_matches": 100,
        },
        "latest_matchweek": {
            "status": "settled_published_provisional_shadow",
            "round": latest_decisions["round"],
            "as_of": latest_backtest["generated_at_utc"],
            "fixtures": len(latest_predictions),
            "settled": latest_score["settled"],
            "score": latest_score,
            "backtest_summary": {
                "contextual_outcome_hits": latest_backtest["diagnostics"][
                    "outcome_hits"
                ],
                "base_outcome_hits": round(
                    latest_backtest["metrics"]["baseline"][
                        "one_x_two_top_pick_accuracy"
                    ]
                    * latest_backtest["sample"]["matches"]
                ),
                "calibrated_outcome_hits": settled_latest_shortlist_score[
                    "hits"
                ],
                "process_supported_outcome_variance": latest_backtest[
                    "diagnostics"
                ]["process_supported_outcome_variance"],
                "structural_misses": latest_backtest["diagnostics"][
                    "structural_misses"
                ],
                "mean_projected_xi_hits_of_11": latest_backtest[
                    "lineup_projection"
                ]["mean_xi_hits_of_11"],
                "formation_accuracy": latest_backtest[
                    "lineup_projection"
                ]["formation_accuracy"],
                "predicted_mean_total_xg": latest_mean_predicted_xg,
                "observed_mean_total_xg": latest_backtest[
                    "diagnostics"
                ]["goal_environment_dispersion"]["observed_xg_total"]["mean"],
                "observed_mean_total_goals": latest_mean_total_goals,
            },
            "shortlist_score": settled_latest_shortlist_score,
            "audit_caveat": (
                "The published pre-match slate was provisional; the planned "
                "post-Europe final refresh was not completed."
            ),
            "capital_deployment_ready": False,
            "predictions": latest_predictions,
        },
        "current_matchweek": {
            "status": "settled_research_shadow",
            "round": 6,
            "as_of": current_matchweek_backtest["generated_at_utc"],
            "fixtures": len(current_matchweek_predictions),
            "settled": current_matchweek_score["settled"],
            "score": current_matchweek_score,
            "backtest_summary": {
                "outcome_hits": current_matchweek_backtest["diagnostics"][
                    "outcome_hits"
                ],
                "base_outcome_hits": round(
                    current_matchweek_backtest["metrics"]["baseline"][
                        "one_x_two_top_pick_accuracy"
                    ]
                    * current_matchweek_backtest["sample"]["matches"]
                ),
                "final_call_hits": current_matchweek_score["markets"][
                    "one_x_two"
                ]["hits"],
                "process_supported_outcome_variance": current_matchweek_backtest[
                    "diagnostics"
                ]["process_supported_outcome_variance"],
                "structural_misses": current_matchweek_backtest["diagnostics"][
                    "structural_misses"
                ],
                "mean_projected_xi_hits_of_11": current_matchweek_backtest[
                    "lineup_projection"
                ]["mean_xi_hits_of_11"],
                "sample_sufficient_to_recalibrate": current_matchweek_backtest[
                    "sample"
                ]["sufficient_to_recalibrate"],
            },
            "shortlist_score": current_matchweek_settlement["summary"],
            "active_markets": ["1X2", "Over/Under 2.5"],
            "fixture_calibration_status": "shadow_learning_only",
            "capital_deployment_ready": False,
            "predictions": current_matchweek_predictions,
            "midweek_review": pl_midweek_review,
        },
        "provisional_matchweek": {
            "status": "provisional_shadow",
            "round": provisional_decisions["round"],
            "as_of": provisional_decisions["as_of"],
            "generated_at_utc": provisional_decisions["generated_at_utc"],
            "market_captured_at_utc": max(
                provisional_gate["source_captures"].values()
            ),
            "final_refresh_required_after_utc": "2026-11-26T23:59:59Z",
            "fixtures": len(provisional_predictions),
            "settled": 0,
            "pending": len(provisional_predictions),
            "score": provisional_score,
            "predictions": provisional_predictions,
            "summary": {
                **provisional_decisions["summary"],
                "paper_positions": len(paper_positions),
                "capital_deployment_ready": False,
            },
            "accuracy_shortlist": provisional_accuracy_shortlist,
            "price_aware_shadow_shortlist": paper_price_shortlist,
            "pending_preleague_teams": provisional_decisions["refresh_gate"][
                "pending_preleague_teams"
            ],
            "decision_boundaries": {
                "final_slate_frozen": False,
                "final_call_eligible": provisional_decisions["refresh_gate"][
                    "final_call_eligible"
                ],
                "paper_positions_active": len(paper_positions),
                "capital_deployment_ready": False,
                "wallet_used": False,
                "orders_placed": False,
            },
        },
        "paper_portfolio": {
            "status": "paper_only",
            "as_of": provisional_paper_ledger["generated_at_utc"],
            "starting_reference_bankroll": 100000.0,
            "current_reference_bankroll": round(bankroll_reference, 2),
            "full_position_bankroll_fraction": 0.01,
            "positions": paper_positions,
            "official_paper_positions": len(paper_positions),
            "pending_positions": sum(not row["settled"] for row in paper_positions),
            "real_capital_positions": 0,
            "sizing_rule": (
                "Eligible small-edge paper entries scale below the 1% maximum. "
                "Before the final refresh, only explicitly approved entries qualify."
            ),
        },
        "official_shadow_pick": {
            "match_id": original_pick_match_id,
            "fixture": f"{original_pick['home_team']} vs {original_pick['away_team']}",
            "kickoff_utc": original_pick["kickoff_utc"],
            "market": "Over 2.5 total goals",
            "model_probability": original_pick["probabilities"]["over_2_5"],
            "fair_decimal": round(original_fair_decimal, 3),
            "minimum_price": 1.80,
            "shadow_units": 0.25,
            "real_units": 0.0,
            "reasons": [
                {"value": "3 / 3", "label": "Intelligence layers favor City"},
                {
                    "value": f"{original_pick['predicted_xg']['total']:.2f}",
                    "label": "Projected total xG",
                },
                {
                    "value": f"{original_pick['probabilities']['btts_yes'] * 100:.1f}%",
                    "label": "Both teams to score",
                },
            ],
        },
        "ucl_matchday": ucl_matchday,
        "ucl_alpha_cycle": ucl_alpha_cycle,
        "featured_official_pick": {
            "match_id": featured_match_id,
            "fixture": f"{featured['home_team']} vs {featured['away_team']}",
            "home_team": featured["home_team"],
            "away_team": featured["away_team"],
            "kickoff_utc": featured["kickoff_utc"],
            "market": featured_pick["primary_read"],
            "model_probability": featured_pick["model_probability"],
            "confidence": featured_pick["confidence"],
            "secondary_read": featured_pick["secondary_read"],
            "projected_xg": featured["predicted_xg"],
            "real_units": 0.0,
            "reasons": [
                {
                    "value": featured_pick["confidence"].upper(),
                    "label": "Official conviction",
                },
                {
                    "value": f"{featured['predicted_xg']['home']:.2f}",
                    "label": "Projected home xG",
                },
                {"value": "10 / 10", "label": "Fixtures frozen"},
            ],
        },
        "predictions": legacy_predictions,
        "market_focus": market_focus,
        "official_slate": {
            "report_version": official_report["report_version"],
            "status": official_report["status"],
            "round": official_report["round"],
            "as_of": official_report["as_of_utc"],
            "fixtures": len(official_web_predictions),
            "validation": official_validation,
            "performance_diagnostic": {
                "settled": official_score["settled"],
                "official_1x2_hits": official_score["hits"],
                "raw_probability_leader_hits": raw_probability_hits,
                "reference": "Latest completed official matchweek",
                "contextual_xg_total_mae": latest_backtest["metrics"][
                    "contextual"
                ]["xg_total_mae"],
                "mean_projected_xi_hits_of_11": latest_backtest[
                    "lineup_projection"
                ]["mean_xi_hits_of_11"],
                "projected_xg_total_range": latest_backtest["diagnostics"][
                    "goal_environment_dispersion"
                ]["contextual_predicted_xg_total"],
                "observed_xg_total_range": latest_backtest["diagnostics"][
                    "goal_environment_dispersion"
                ]["observed_xg_total"],
                "structural_misses": latest_backtest["diagnostics"][
                    "structural_misses"
                ],
                "process_supported_outcome_variance": latest_backtest[
                    "diagnostics"
                ]["process_supported_outcome_variance"],
                "sample_sufficient_to_recalibrate": latest_backtest["sample"][
                    "sufficient_to_recalibrate"
                ],
            },
            "predictions": official_web_predictions,
        },
        "holy_grail": {
            "name": "Holy Grail v1",
            "status": contextual_report["status"],
            "as_of": "2026-08-26",
            "fixtures": contextual_report["fixtures"],
            "simulations_per_fixture": contextual_report["method"][
                "simulations_per_fixture"
            ],
            "total_simulations": contextual_report["fixtures"]
            * contextual_report["method"]["simulations_per_fixture"],
            "base_weights": {
                "club_form": 60,
                "projected_xi_player_quality": 30,
                "historical_fixture_residual": 10,
            },
            "context_formula": (
                "contextual xG = base xG × exp(max sensitivity × "
                "directional signal × reliability)"
            ),
            "maximum_absolute_log_xg_adjustment": contextual_report["method"][
                "maximum_absolute_log_xg_adjustment"
            ],
            "archetype_labels_used_in_math": contextual_report["method"][
                "archetype_labels_used_in_math"
            ],
            "coefficient_learned": contextual_report["decision_boundaries"][
                "coefficient_learned_from_residuals"
            ],
            "capital_deployment_ready": contextual_report["decision_boundaries"][
                "capital_deployment_ready"
            ],
            "predictions": holy_grail_predictions,
        },
        "style_matchup": style_matchup,
        "round_robin": {
            "meta": {
                key: round_robin_summary[key]
                for key in (
                    "round_robin_version",
                    "as_of",
                    "format",
                    "teams",
                    "fixtures",
                    "matches_per_team",
                    "simulations_per_fixture",
                    "total_match_simulations",
                    "decision_boundaries",
                    "quality_flags",
                )
            },
            "league_table": round_robin_summary["league_table"],
            "fixtures": [
                {
                    "match_id": row["fixture"]["match_id"],
                    "home_team": row["fixture"]["home_team"],
                    "away_team": row["fixture"]["away_team"],
                    "predicted_xg": row["predicted_xg"],
                    "probabilities": {
                        key: row["probabilities"][key]
                        for key in ("home_win", "draw", "away_win")
                    },
                    "style_matchup": row["style_matchup"],
                }
                for row in round_robin_predictions
            ],
        },
        "ledger": {
            "status": "official_shadow_collection",
            "matches_logged": cumulative_official["settled"],
            "sample_gate": promotion_gate["minimum_settled_fixtures"],
            "hits": cumulative_official["hits"],
            "misses": cumulative_official["misses"],
            "pending": cumulative_official["pending"],
            "raw_probability_leader_hits": cumulative_official[
                "raw_probability_leader_hits"
            ],
            "hit_rate": hit_rate,
            "hit_rate_gate": promotion_gate["threshold_exclusive"],
            "review_ready": review_ready,
            "next_stage": promotion_gate["next_stage"],
            "capital_deployment_ready": False,
            "scorecards": [
                "Official 1X2 hit rate above 50%",
                "Minimum 30 settled official fixtures",
                "1X2 Brier + log loss",
                "Expected-goals MAE",
                "Totals calibration",
                "Closing-line value",
                "Lineup evidence coverage",
            ],
            "matchweeks": [
                {
                    "matchweek": 11,
                    "name": "Research Matchweek 11",
                    "source": "Published provisional calibrated decision slate",
                    "status": "settled",
                    "counts_toward_promotion_gate": False,
                    **latest_score,
                },
                {
                    "matchweek": 10,
                    "name": "Research Matchweek 10",
                    "source": "Published provisional calibrated decision slate",
                    "status": "settled",
                    "counts_toward_promotion_gate": False,
                    **upcoming_score,
                },
                {
                    "matchweek": 9,
                    "name": "Research Matchweek 9",
                    "source": "Published provisional calibrated decision slate",
                    "status": "settled",
                    "counts_toward_promotion_gate": False,
                    **matchweek_nine_score,
                },
                {
                    "matchweek": 8,
                    "name": "Research Matchweek 8",
                    "source": "Published provisional contextual slate",
                    "status": "settled",
                    "counts_toward_promotion_gate": False,
                    **matchweek_eight_score,
                },
                {
                    "matchweek": 7,
                    "name": "Research Matchweek 7",
                    "source": "Pre-match contextual research slate",
                    "status": "settled",
                    "counts_toward_promotion_gate": False,
                    **matchweek_seven_score,
                },
                {
                    "matchweek": 6,
                    "name": "Research Matchweek 6",
                    "source": "Pre-match calibrated research slate",
                    "status": "settled",
                    "counts_toward_promotion_gate": False,
                    **current_matchweek_score,
                },
                {
                    "matchweek": 5,
                    "name": "Research Matchweek 5",
                    "source": "Pre-match contextual research slate",
                    "status": "settled",
                    "counts_toward_promotion_gate": False,
                    **score_matchweek(
                        load_jsonl(
                            ROOT
                            / "artifacts/contextual_interaction/2026-09-17-mw5/predictions.jsonl"
                        ),
                        load_jsonl(
                            ROOT
                            / "artifacts/contextual_interaction/2026-09-17-mw5/results.jsonl"
                        ),
                        official=False,
                    ),
                },
                *official_matchweeks,
                {
                    "matchweek": 2,
                    "name": "Matchweek 2",
                    "source": "Frozen contextual model backtest",
                    "status": "settled",
                    "counts_toward_promotion_gate": False,
                    **matchweek_two_score,
                },
            ],
        },
        "historical_ledger": {
            "status": "shadow_collection",
            "matches_logged": result_validation["results"],
            "sample_gate": 100,
            "capital_deployment_ready": False,
        },
        "methodology": {
            "fixture_calibration": {
                "version": fixture_calibration["version"],
                "status": fixture_calibration["status"],
                "as_of": fixture_calibration["as_of"],
                "training_matches": fixture_calibration["training_matches"],
                "league_venue": fixture_calibration["league_venue"],
                "adjusted_home_away_xg_ratio": round(
                    fixture_calibration["league_venue"][
                        "predicted_home_away_xg_ratio"
                    ]
                    * math.exp(
                        fixture_calibration["league_venue"][
                            "applied_log_ratio_correction"
                        ]
                    ),
                    6,
                ),
                "draw_calibration": fixture_calibration["draw_calibration"],
                "goal_environment_calibration": fixture_calibration[
                    "goal_environment_calibration"
                ],
                "active_team_venue_modifiers": sum(
                    bool(row["eligible"])
                    for row in fixture_calibration["team_venue_modifiers"]
                ),
                "chronological_audit": fixture_calibration_audit[
                    "chronological_audit"
                ],
                "probability_validated": fixture_calibration[
                    "decision_boundaries"
                ]["probability_validated"],
                "capital_deployment_ready": fixture_calibration[
                    "decision_boundaries"
                ]["capital_deployment_ready"],
            },
            "research_loop": {
                "as_of": research_state["as_of"],
                "learned_through_kickoff_utc": research_state[
                    "learned_through_kickoff_utc"
                ],
                "completed_results": research_state["coverage"][
                    "completed_results"
                ],
                "frozen_fixtures": research_state["coverage"][
                    "frozen_fixtures"
                ],
                "pending_results": research_state["coverage"][
                    "pending_results"
                ],
                "promotion_candidates": len(
                    research_state["promotion_candidates"]
                ),
                "automatically_applied": research_state["forecast_handoff"][
                    "automatically_applied"
                ],
                "capital_deployment_ready": research_state[
                    "decision_boundaries"
                ]["capital_deployment_ready"],
                "adaptive": {
                    "version": research_state["adaptive_learning"][
                        "adaptive_learning_version"
                    ],
                    "status": research_state["adaptive_learning"]["status"],
                    "match_learning_cards": research_state[
                        "adaptive_learning"
                    ]["completed_match_cards"],
                    "error_attribution": research_state[
                        "adaptive_learning"
                    ]["error_attribution_summary"],
                    "memory_policy": research_state["adaptive_learning"][
                        "memory"
                    ]["policy"],
                    "champion_challenger": {
                        "champion": research_state["adaptive_learning"][
                            "champion_challenger"
                        ]["champion"],
                        "challenger": research_state["adaptive_learning"][
                            "champion_challenger"
                        ]["challenger"],
                        "improvement_positive_is_better": research_state[
                            "adaptive_learning"
                        ]["champion_challenger"]["improvement_positive_is_better"],
                        "promotion_gate": research_state["adaptive_learning"][
                            "champion_challenger"
                        ]["promotion_gate"],
                    },
                },
            },
            "components": [
                {
                    "name": "Club Form",
                    "weight": 60,
                    "description": "Current attack and defence, prior season plus preseason and competitive evidence, released with confidence already applied.",
                },
                {
                    "name": "Player Quality",
                    "weight": 30,
                    "description": "Expected-minute projected XI built from the locked positional Alpha Ability grades and explicit coverage.",
                },
                {
                    "name": "Historical Fixtures",
                    "weight": 10,
                    "description": "Five-season venue context and a tightly capped direct-matchup residual around the competition baseline.",
                },
            ],
            "caveats": [
                "34 of 200 component-scale sides collected",
                (
                    f"{research_state['coverage']['completed_results']} completed "
                    "fixtures are tentative research evidence"
                ),
                (
                    f"Official MW{official_report['round']} probabilities remain "
                    "shadow-only"
                ),
                "Projected lineups are not confirmed starting XIs",
                "Market prices are not yet an automated model input",
                "Historical August 11 roster is reconstructed and flagged",
                "Player scorer and assist heads remain deferred",
                "Style Matchup v0 is a zero-weight research challenger",
                "Holy Grail context sensitivity is not yet learned from residuals",
                "Fixture Calibration v1 remains shadow-only until 100 matches",
            ],
        },
    }

    data_dir = PUBLIC_DIR / "data"
    data_dir.mkdir(parents=True, exist_ok=True)
    (data_dir / "site.json").write_text(
        json.dumps(site, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    dashboard = build_dashboard(ROOT, site)
    (data_dir / "dashboard.json").write_text(
        json.dumps(dashboard, ensure_ascii=False, separators=(",", ":")) + "\n",
        encoding="utf-8",
    )
    club_names = {team["team"] for team in site["style_matchup"]["teams"]}
    styles = [
        load_json(path)
        for path in (ROOT / "artifacts/style_matchup").glob("*/style-matchups.json")
    ]
    current_style = max(
        (snapshot for snapshot in styles if {team["team"] for team in snapshot["teams"]} == club_names),
        key=lambda snapshot: snapshot["as_of"],
        default=site["style_matchup"],
    )
    (data_dir / "matchups.json").write_text(
        json.dumps(
            {
                "style_matchup": current_style,
                "round_robin": site["round_robin"],
                "slate": dashboard["premier_league"][0] if dashboard["premier_league"] else None,
            },
            ensure_ascii=False,
            separators=(",", ":"),
        ) + "\n",
        encoding="utf-8",
    )
    for route in (
        "predictions",
        "ucl",
        "holy-grail",
        "matchups",
        "ledger",
        "methodology",
    ):
        route_dir = PUBLIC_DIR / route
        route_dir.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(PUBLIC_DIR / "index.html", route_dir / "index.html")
    return site


if __name__ == "__main__":
    payload = build()
    print(
        json.dumps(
            {
                "site_version": payload["meta"]["site_version"],
                "fixtures": payload["official_slate"]["fixtures"],
                "featured_prediction": payload["featured_official_pick"]["fixture"],
            },
            indent=2,
        )
    )
