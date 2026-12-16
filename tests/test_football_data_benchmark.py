import csv
from contextlib import redirect_stderr
from copy import deepcopy
from hashlib import sha256
import io
import json
from pathlib import Path
import unittest

from evaluation.football_data_benchmark import (
    ODDS_COLUMNS, evaluate, frozen_decision_rows, normalize_odds, reconcile, uk_kickoff,
)
from evaluation.evaluate_football_data_closes import main


ROOT = Path(__file__).resolve().parents[1]
FIELDS = ("Div", "Date", "Time", "HomeTeam", "AwayTeam", "FTHG", "FTAG", *ODDS_COLUMNS)
TEAMS = {"Home": {"canonical_team_id": 110, "league_team_id": 10},
         "Away": {"canonical_team_id": 111, "league_team_id": 11}}
KICKOFF = "2026-08-21T19:00:00Z"
OBSERVED = "2026-08-22T00:00:00Z"


def original_row():
    return dict(zip(FIELDS, ("E0", "21/08/2026", "20:00", "Home", "Away", "2", "1", "1.80", "2.10")))


def make_csv(*rows, fields=FIELDS):
    dest = io.StringIO(newline="")
    writer = csv.DictWriter(dest, fieldnames=fields, extrasaction="ignore")
    writer.writeheader()
    writer.writerows(rows)
    return dest.getvalue()


def forecast(match_id=701, **updates):
    return {"match_id": match_id, "round": 1, "kickoff_utc": KICKOFF,
            "home_team": "Home Club", "away_team": "Away Club",
            "frozen_at_utc": "2026-08-21T14:00:00Z", "p_over": 0.6, **updates}


class FootballDataIdentityTests(unittest.TestCase):
    def setUp(self):
        self.league = [{"id": 41, "event": 1, "team_h": 10, "team_a": 11,
                        "kickoff_time": KICKOFF, "provisional_start_time": False,
                        "finished": True, "team_h_score": 2, "team_a_score": 1}]
        self.canonical = [{"match_id": 701, "round": 1, "kickoff_utc": KICKOFF,
                           "competition": "Premier League", "season": "2026/2027",
                           "home_team_id": 110, "away_team_id": 111,
                           "home_team": "Home Club", "away_team": "Away Club",
                           "score": "0 - 0"}]  # The league score is authoritative.

    def reconcile(self, *rows, **kwargs):
        return reconcile(make_csv(*rows), self.league, self.canonical, TEAMS, season="2026/2027",
                         rounds=[1], league_observed_at_utc=kwargs.get("league_at", OBSERVED),
                         odds_observed_at_utc=kwargs.get("odds_at", OBSERVED))

    def test_normalization_uses_exactly_two_reciprocal_odds(self):
        over, under = normalize_odds("1.94", "1.79")
        self.assertAlmostEqual(over, (1 / 1.94) / ((1 / 1.94) + (1 / 1.79)))
        self.assertAlmostEqual(over + under, 1)
        for bad in ("NaN", "inf", "0", "1.0", "-2", "x", None):
            with self.subTest(bad=bad), self.assertRaisesRegex(ValueError, "invalid_closing_odds"):
                normalize_odds("2", bad)

    def test_match_identity_is_season_round_ordered_ids_and_uk_kickoff(self):
        result = self.reconcile(original_row())
        fixture, = result["fixtures"]
        self.assertEqual((fixture["match_id"], fixture["league_fixture_id"]), (701, 41))
        self.assertEqual(fixture["official_score"], [2, 1])
        self.assertEqual(result["coverage"]["league_round_count_discrepancies"], {1: 1})
        self.assertEqual((result["coverage"]["verified_finals"],
                          result["coverage"]["valid_paired_closes"]), (1, 1))
        self.assertEqual(result["closes"][701]["odds"], {"AvgC>2.5": "1.80", "AvgC<2.5": "2.10"})

    def test_uk_time_handles_winter_and_rejects_dst_gaps_and_folds(self):
        self.assertEqual(uk_kickoff("19/12/2026", "15:00").hour, 15)
        self.assertEqual(uk_kickoff("21/08/2026", "20:00").hour, 19)
        for day in ("25/10/2026", "29/03/2026"):
            with self.subTest(day=day), self.assertRaises(ValueError):
                uk_kickoff(day, "01:30")

    def test_rejects_swapped_sides_moved_kickoff_and_unmapped_alias(self):
        for changes, reason in [
            ({"HomeTeam": "Away", "AwayTeam": "Home"}, "no_exact_league_fixture"),
            ({"Time": "20:01"}, "no_exact_league_fixture"),
            ({"HomeTeam": "home"}, "unmapped_csv_team"),
            ({"Time": ""}, "invalid_csv_kickoff"),
            ({"Div": "E1"}, "not_e0"),
        ]:
            with self.subTest(changes=changes):
                result = self.reconcile({**original_row(), **changes})
                self.assertEqual(result["row_exclusions"][0]["reason"], reason)
                self.assertEqual(result["fixture_exclusions"][0]["reason"], "missing_benchmark_row")
                self.assertEqual(result["coverage"]["valid_paired_closes"], 0)

    def test_absent_or_mismatched_canonical_match_is_not_inferred(self):
        self.canonical[0]["round"] = 2
        result = self.reconcile(original_row())
        self.assertEqual(result["fixture_exclusions"][0]["reason"], "missing_canonical_match")
        self.assertEqual(result["row_exclusions"][0]["reason"], "no_unique_verified_fixture")
        self.assertFalse(result["closes"])

    def test_ambiguous_canonical_rows_and_duplicate_ids_reject_every_candidate(self):
        row = dict(self.canonical[0], match_id=702)
        self.canonical.append(row)
        result = self.reconcile(original_row())
        self.assertEqual(result["fixture_exclusions"][0]["reason"], "ambiguous_canonical_fixture")
        self.assertFalse(result["closes"])
        row.update(match_id=701, round=2)  # Same ID, including outside the selected round.
        result = self.reconcile(original_row())
        self.assertEqual(result["fixture_exclusions"][0]["reason"], "duplicate_canonical_id")
        self.assertFalse(result["closes"])

    def test_duplicate_and_ambiguous_league_rows_cannot_supply_a_score(self):
        row = dict(self.league[0])
        self.league.append(row)
        self.assertEqual(self.reconcile(original_row())["coverage"]["fixture_exclusion_counts"],
                         {"duplicate_league_id": 2})
        row["id"] = 42
        self.assertEqual(self.reconcile(original_row())["coverage"]["fixture_exclusion_counts"],
                         {"ambiguous_league_fixture": 2})

    def test_duplicate_csv_rows_are_rejected_even_with_one_valid_price_pair(self):
        first, second = original_row(), {**original_row(), ODDS_COLUMNS[0]: ""}
        result = self.reconcile(first, second)
        self.assertEqual(result["coverage"]["rejected_csv_rows"], 2)
        self.assertEqual({row["reason"] for row in result["row_exclusions"]}, {"duplicate_benchmark_rows"})
        self.assertFalse(result["closes"])

    def test_missing_invalid_or_inconsistent_rows_remain_in_coverage(self):
        for changes, reason in [
            ({ODDS_COLUMNS[0]: ""}, "missing_closing_leg"),
            ({ODDS_COLUMNS[1]: "NaN"}, "invalid_closing_odds"),
            ({"FTAG": "0"}, "csv_final_disagrees_with_league"),
            ({"FTAG": "?"}, "invalid_csv_final"),
        ]:
            with self.subTest(reason=reason):
                result = self.reconcile({**original_row(), **changes})
                self.assertEqual(result["coverage"]["verified_finals"], 1)
                self.assertEqual(result["coverage"]["fixture_exclusion_counts"], {reason: 1})
                self.assertFalse(result["closes"])

    def test_probable_or_future_kickoff_and_unverified_finals_cannot_settle(self):
        result = self.reconcile(original_row(), odds_at=KICKOFF)
        self.assertEqual(result["row_exclusions"][0]["reason"], "odds_snapshot_not_post_kickoff")
        result = self.reconcile(original_row(), league_at=KICKOFF)
        self.assertEqual(result["row_exclusions"][0]["reason"], "invalid_official_final")
        self.league[0]["finished"] = False
        result = self.reconcile(original_row())
        self.assertEqual(result["row_exclusions"][0]["reason"], "official_final_missing")
        self.league[0]["provisional_start_time"] = True
        result = self.reconcile(original_row())
        self.assertEqual(result["fixture_exclusions"][0]["reason"], "invalid_league_identity")

    def test_missing_closing_headers_do_not_fall_back_to_open_or_exchange_odds(self):
        with self.assertRaisesRegex(ValueError, "missing required or duplicate"):
            reconcile(make_csv(original_row(), fields=FIELDS[:-2] + ("Avg>2.5", "Avg<2.5")),
                      self.league, self.canonical, TEAMS, season="2026/2027", rounds=[1],
                      league_observed_at_utc=OBSERVED, odds_observed_at_utc=OBSERVED)

    def test_coverage_precedes_evaluation_and_missing_forecasts_are_not_losses(self):
        result = self.reconcile(original_row())
        report = evaluate(result, [])
        self.assertEqual(report["paired_metrics"]["n"], 0)
        self.assertIsNone(report["paired_metrics"]["model_brier"])
        self.assertEqual(report["exclusion_counts"], {"missing_frozen_forecast": 1})
        self.assertEqual(result["coverage"]["valid_paired_closes"], 1)

    def test_exact_paired_denominator_and_brier(self):
        result = self.reconcile(original_row())
        report = evaluate(result, [forecast(), forecast(999)])
        self.assertEqual(report["exclusion_counts"], {"no_verified_fixture_for_forecast": 1})
        self.assertEqual(report["paired_metrics"]["n"], 1)
        self.assertAlmostEqual(report["paired_metrics"]["model_brier"], (0.6 - 1) ** 2)
        self.assertAlmostEqual(report["paired_metrics"]["benchmark_brier"],
                               (result["closes"][701]["p_over"] - 1) ** 2)
        self.assertEqual(report["rolling_30_paired"], [])

    def test_late_invalid_wrong_fixture_or_duplicate_forecasts_are_never_paired(self):
        result = self.reconcile(original_row())
        for forecasts, reason in [
            ([forecast(frozen_at_utc=KICKOFF)], "forecast_not_pre_kickoff"),
            ([forecast(frozen_at_utc=None)], "unverified_forecast_chronology"),
            ([forecast(home_team="Wrong")], "forecast_fixture_mismatch"),
            ([forecast(p_over=float("nan"))], "invalid_model_probability"),
            ([forecast(), forecast()], "duplicate_frozen_forecasts"),
        ]:
            with self.subTest(reason=reason):
                report = evaluate(result, forecasts)
                self.assertEqual(report["exclusion_counts"], {reason: 1})
                self.assertEqual(report["paired_metrics"]["n"], 0)

    def test_closing_prices_cannot_mutate_frozen_model_decisions(self):
        source = ROOT / "artifacts/matchweek_research/2026-12-10-mw15-prekickoff/decisions.json"
        original = source.read_bytes()
        packet = json.loads(original)
        projected = frozen_decision_rows(packet)
        self.assertEqual(len(projected), 10)
        for row, frozen in zip(packet["fixtures"], projected):
            self.assertEqual(frozen["p_over"], row["calibrated_probabilities"]["over"]["2.5"])
        fixture_forecast = forecast()
        inputs = [fixture_forecast]
        before = deepcopy(inputs)
        first = evaluate(self.reconcile(original_row()), inputs)
        second = evaluate(self.reconcile({**original_row(), ODDS_COLUMNS[0]: "1.2"}), inputs)
        self.assertEqual(first["paired_metrics"]["model_brier"], second["paired_metrics"]["model_brier"])
        self.assertNotEqual(first["paired_metrics"]["benchmark_brier"],
                            second["paired_metrics"]["benchmark_brier"])
        self.assertEqual(inputs, before)
        self.assertEqual(packet, json.loads(original))
        self.assertEqual(sha256(source.read_bytes()).digest(), sha256(original).digest())

    def test_forecast_pin_is_verified_before_opening_any_odds(self):
        args = ["--csv", "/does-not-exist.csv", "--league-fixtures", "not-read.json",
                "--canonical-fixtures", "not-read.jsonl", "--team-map", "not-read.json",
                "--first-round", "15", "--last-round", "15",
                "--league-observed-at", OBSERVED, "--odds-observed-at", OBSERVED,
                "--forecast", f'{"0" * 64}={ROOT}/artifacts/matchweek_research/2026-12-10-mw15-prekickoff/decisions.json']
        stderr = io.StringIO()
        with redirect_stderr(stderr), self.assertRaises(SystemExit):
            main(args)
        self.assertIn("frozen forecast checksum mismatch", stderr.getvalue())
        self.assertNotIn("does-not-exist.csv", stderr.getvalue())

    def test_rolling_window_counts_30_paired_games_not_30_schedule_rows(self):
        result = self.reconcile(original_row())
        row = result["fixtures"][0]
        result["fixtures"] = [dict(row, match_id=i) for i in range(1, 33)]
        result["closes"] = {i: {"p_over": .55} for i in range(2, 33)}
        result["fixtures"][0]["benchmark_status"] = "missing_benchmark_row"
        result["fixtures"].reverse()
        report = evaluate(result, [forecast(i) for i in range(1, 33)])
        self.assertEqual(report["paired_metrics"]["n"], 31)
        self.assertEqual([(w["first_match_id"], w["last_match_id"], w["n"])
                          for w in report["rolling_30_paired"]], [(2, 31, 30), (3, 32, 30)])
