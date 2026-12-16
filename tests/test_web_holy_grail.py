import json
from copy import deepcopy
from datetime import datetime
import subprocess
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from web.scripts.build_site_data import score_matchweek
from web.scripts.dashboard_data import archived_forecast, paper_book, paper_entry_reason, pnl_history


ROOT = Path(__file__).resolve().parents[1]
SITE_DATA = ROOT / "web/public/data/site.json"


class WebHolyGrailTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        subprocess.run(
            [sys.executable, "web/scripts/build_site_data.py"],
            cwd=ROOT,
            check=True,
            capture_output=True,
            text=True,
        )
        cls.data = json.loads(SITE_DATA.read_text(encoding="utf-8"))
        cls.dashboard = json.loads(SITE_DATA.with_name("dashboard.json").read_text())
        cls.matchups = json.loads(SITE_DATA.with_name("matchups.json").read_text())
        paper_dir = ROOT / "artifacts/paper_performance"
        cls.standardized = json.loads(max(paper_dir.glob("*/bankroll.json")).read_text())["simulation"]
        cls.official_paper = {}
        for snapshot in sorted(paper_dir.glob("*/ledger.json")):
            ledger = json.loads(snapshot.read_text())
            for row in ledger["books"]["official_paper"]:
                previous = cls.official_paper.get(row["selection_id"])
                if previous is None or row["settled"]:
                    cls.official_paper[row["selection_id"]] = row

    def test_contextual_slate_reconciles_with_locked_baseline(self):
        baseline = {row["match_id"]: row for row in self.data["predictions"]}
        contextual = self.data["holy_grail"]["predictions"]
        self.assertEqual(len(contextual), 10)
        self.assertEqual({row["match_id"] for row in contextual}, set(baseline))
        for row in contextual:
            locked = baseline[row["match_id"]]
            self.assertEqual(row["home_team"], locked["home_team"])
            self.assertEqual(row["away_team"], locked["away_team"])
            self.assertEqual(
                row["baseline"]["predicted_xg"], locked["predicted_xg"]
            )

    def test_context_probabilities_and_directional_evidence_are_complete(self):
        for row in self.data["holy_grail"]["predictions"]:
            probabilities = row["probabilities"]
            self.assertAlmostEqual(
                probabilities["home_win"]
                + probabilities["draw"]
                + probabilities["away_win"],
                1.0,
            )
            for side in ("home", "away"):
                direction = row["directions"][side]
                self.assertTrue(direction["preferred_route"])
                self.assertGreaterEqual(direction["reliability"], 0.0)
                self.assertLessEqual(direction["reliability"], 1.0)
                self.assertGreater(direction["xg_multiplier"], 0.0)

    def test_shadow_safeguards_are_visible(self):
        model = self.data["holy_grail"]
        self.assertFalse(model["archetype_labels_used_in_math"])
        self.assertFalse(model["coefficient_learned"])
        self.assertFalse(model["capital_deployment_ready"])
        self.assertEqual(model["total_simulations"], 500000)

    def test_original_ledger_observation_is_not_rewritten(self):
        pick = self.data["official_shadow_pick"]
        locked = next(
            row for row in self.data["predictions"] if row["official_pick"]
        )
        self.assertEqual(pick["match_id"], locked["match_id"])
        self.assertEqual(
            pick["model_probability"], locked["probabilities"]["over_2_5"]
        )

    def test_holy_grail_static_route_is_generated(self):
        route = ROOT / "web/public/holy-grail/index.html"
        self.assertTrue(route.is_file())
        html = route.read_text(encoding="utf-8")
        self.assertIn('id="app"', html)
        self.assertNotIn('data-route="holy-grail"', html)

    def test_latest_official_matchweek_is_a_separate_scoring_stream(self):
        slate = self.data["official_slate"]
        self.assertEqual(slate["round"], 4)
        self.assertEqual(slate["fixtures"], 10)
        self.assertEqual(len(slate["predictions"]), 10)
        self.assertEqual(slate["validation"]["model_overrides"], 1)
        self.assertNotEqual(
            {row["match_id"] for row in slate["predictions"]},
            {row["match_id"] for row in self.data["predictions"]},
        )

    def test_official_ledger_opens_paper_review_only(self):
        ledger = self.data["ledger"]
        self.assertEqual(ledger["sample_gate"], 30)
        self.assertEqual(ledger["hit_rate_gate"], 0.5)
        self.assertEqual(ledger["next_stage"], "paper_allocation_and_price_validation")
        self.assertFalse(ledger["capital_deployment_ready"])

    def test_market_focus_is_limited_without_deleting_btts_history(self):
        focus = self.data["market_focus"]
        self.assertEqual(
            [row["key"] for row in focus["active_markets"]],
            ["one_x_two", "over_under_2_5"],
        )
        self.assertEqual(
            [row["key"] for row in focus["shadow_diagnostics"]],
            ["btts"],
        )
        boundaries = focus["decision_boundaries"]
        self.assertFalse(boundaries["btts_official_recommendations"])
        self.assertFalse(boundaries["btts_allocation_eligible"])
        self.assertTrue(boundaries["btts_continue_scoring"])
        self.assertFalse(boundaries["capital_deployment_ready"])

    def test_matchweek_hit_rates_keep_markets_separate(self):
        weeks = {
            row["matchweek"]: row for row in self.data["ledger"]["matchweeks"]
        }
        self.assertEqual(set(weeks), {2, 3, 4, 5, 6, 7, 8, 9, 10, 11})
        completed = weeks[2]
        self.assertEqual(completed["settled"], 10)
        self.assertEqual(completed["markets"]["one_x_two"]["hit_rate"], 0.4)
        self.assertEqual(
            completed["markets"]["over_under_2_5"]["hit_rate"], 0.4
        )
        self.assertEqual(completed["markets"]["btts"]["hit_rate"], 0.6)
        self.assertFalse(completed["counts_toward_promotion_gate"])
        official = weeks[3]
        result_path = (
            ROOT
            / "artifacts/official_shadow/2026-08-31-mw3/results.jsonl"
        )
        result_count = sum(
            bool(line.strip())
            for line in result_path.read_text(encoding="utf-8").splitlines()
        )
        self.assertEqual(official["settled"], result_count)
        self.assertEqual(official["pending"], official["fixtures"] - result_count)
        for market in official["markets"].values():
            self.assertEqual(market["settled"], result_count)
            if result_count:
                self.assertEqual(
                    market["hit_rate"],
                    round(market["hits"] / result_count, 6),
                )
            else:
                self.assertIsNone(market["hit_rate"])
        self.assertTrue(official["counts_toward_promotion_gate"])
        current = weeks[4]
        current_result_path = (
            ROOT
            / "artifacts/official_shadow/2026-09-08-mw4/results.jsonl"
        )
        current_result_count = sum(
            bool(line.strip())
            for line in current_result_path.read_text(encoding="utf-8").splitlines()
        )
        self.assertEqual(current["settled"], current_result_count)
        self.assertEqual(current["pending"], current["fixtures"] - current_result_count)
        for market in current["markets"].values():
            self.assertEqual(market["settled"], current_result_count)
            if current_result_count:
                self.assertEqual(
                    market["hit_rate"],
                    round(market["hits"] / current_result_count, 6),
                )
            else:
                self.assertIsNone(market["hit_rate"])
        self.assertTrue(current["counts_toward_promotion_gate"])
        research = weeks[5]
        self.assertEqual(research["settled"], 10)
        self.assertEqual(research["pending"], 0)
        self.assertEqual(research["markets"]["one_x_two"]["hits"], 4)
        self.assertEqual(research["markets"]["over_under_2_5"]["hits"], 5)
        self.assertFalse(research["counts_toward_promotion_gate"])
        latest_research = weeks[6]
        self.assertEqual(latest_research["settled"], 10)
        self.assertEqual(latest_research["pending"], 0)
        self.assertEqual(latest_research["markets"]["one_x_two"]["hits"], 5)
        self.assertEqual(
            latest_research["markets"]["over_under_2_5"]["hits"], 5
        )
        self.assertFalse(latest_research["counts_toward_promotion_gate"])
        matchweek_seven = weeks[7]
        self.assertEqual(matchweek_seven["settled"], 10)
        self.assertEqual(matchweek_seven["pending"], 0)
        self.assertEqual(matchweek_seven["markets"]["one_x_two"]["hits"], 6)
        self.assertEqual(
            matchweek_seven["markets"]["over_under_2_5"]["hits"], 4
        )
        self.assertFalse(matchweek_seven["counts_toward_promotion_gate"])
        matchweek_eight = weeks[8]
        self.assertEqual(matchweek_eight["settled"], 10)
        self.assertEqual(matchweek_eight["pending"], 0)
        self.assertEqual(
            matchweek_eight["markets"]["one_x_two"]["hits"], 1
        )
        self.assertEqual(
            matchweek_eight["markets"]["one_x_two"]["settled"], 5
        )
        self.assertEqual(
            matchweek_eight["markets"]["over_under_2_5"]["hits"], 1
        )
        self.assertEqual(
            matchweek_eight["markets"]["over_under_2_5"]["settled"], 2
        )
        self.assertEqual(matchweek_eight["markets"]["btts"]["hits"], 4)
        self.assertFalse(matchweek_eight["counts_toward_promotion_gate"])
        matchweek_nine = weeks[9]
        self.assertEqual(matchweek_nine["settled"], 10)
        self.assertEqual(matchweek_nine["pending"], 0)
        self.assertEqual(matchweek_nine["markets"]["one_x_two"]["hits"], 0)
        self.assertEqual(matchweek_nine["markets"]["one_x_two"]["settled"], 0)
        self.assertEqual(
            matchweek_nine["markets"]["over_under_2_5"]["hits"], 1
        )
        self.assertEqual(
            matchweek_nine["markets"]["over_under_2_5"]["settled"], 2
        )
        self.assertFalse(matchweek_nine["counts_toward_promotion_gate"])
        matchweek_ten = weeks[10]
        self.assertEqual(matchweek_ten["status"], "settled")
        self.assertEqual(matchweek_ten["settled"], 10)
        self.assertEqual(matchweek_ten["pending"], 0)
        self.assertEqual(matchweek_ten["markets"]["one_x_two"]["hits"], 1)
        self.assertEqual(matchweek_ten["markets"]["one_x_two"]["settled"], 1)
        self.assertEqual(
            matchweek_ten["markets"]["over_under_2_5"]["hits"], 1
        )
        self.assertEqual(
            matchweek_ten["markets"]["over_under_2_5"]["settled"], 1
        )
        self.assertFalse(matchweek_ten["counts_toward_promotion_gate"])

    def test_matchweek_six_results_preserve_prematch_calls(self):
        current = self.data["current_matchweek"]
        self.assertEqual(current["status"], "settled_research_shadow")
        self.assertEqual(current["round"], 6)
        self.assertEqual(current["settled"], 10)
        self.assertFalse(current["capital_deployment_ready"])
        self.assertFalse(
            current["backtest_summary"]["sample_sufficient_to_recalibrate"]
        )
        chelsea = next(
            row
            for row in current["predictions"]
            if row["home_team"] == "Chelsea"
        )
        self.assertEqual(chelsea["away_team"], "AFC Bournemouth")
        self.assertEqual(chelsea["base_leader"], "home_win")
        self.assertEqual(chelsea["football_leader"], "away_win")
        self.assertEqual(chelsea["market_leader"], "home_win")
        self.assertEqual(
            (
                chelsea["result"]["final_home_goals"],
                chelsea["result"]["final_away_goals"],
            ),
            (5, 1),
        )
        self.assertFalse(chelsea["result"]["football_1x2_hit"])
        self.assertTrue(chelsea["result"]["base_1x2_hit"])
        self.assertTrue(chelsea["result"]["market_1x2_hit"])

    def test_matchweek_eleven_settled_and_matchweek_twelve_paper_position(self):
        provisional = self.data["provisional_matchweek"]
        settled = self.data["latest_matchweek"]
        self.assertEqual(provisional["status"], "provisional_shadow")
        self.assertEqual(provisional["round"], 12)
        self.assertEqual(provisional["fixtures"], 10)
        self.assertEqual(provisional["settled"], 0)
        self.assertEqual(provisional["pending"], 10)
        self.assertEqual(len(provisional["predictions"]), 10)
        self.assertEqual(provisional["summary"]["side_calls"], 0)
        self.assertEqual(provisional["summary"]["side_passes"], 10)
        self.assertEqual(provisional["summary"]["totals_calls"], 1)
        self.assertEqual(provisional["summary"]["totals_passes"], 9)
        self.assertEqual(provisional["summary"]["paper_positions"], 1)
        self.assertEqual(len(provisional["pending_preleague_teams"]), 9)
        self.assertFalse(
            provisional["decision_boundaries"]["final_slate_frozen"]
        )
        self.assertFalse(
            provisional["decision_boundaries"]["final_call_eligible"]
        )
        self.assertFalse(
            provisional["decision_boundaries"]["capital_deployment_ready"]
        )
        self.assertEqual(len(provisional["price_aware_shadow_shortlist"]), 1)
        self.assertIsNotNone(provisional["score"])
        paper = self.data["paper_portfolio"]
        self.assertEqual(paper["official_paper_positions"], 1)
        self.assertEqual(paper["real_capital_positions"], 0)
        position = paper["positions"][0]
        self.assertEqual(position["fixture"], "Crystal Palace vs Hull City")
        self.assertEqual(position["outcome"], "over_2_5")
        self.assertEqual(position["captured_best_ask"], 0.56)
        self.assertEqual(position["position_size_multiplier"], 0.24874)
        self.assertEqual(position["paper_risk_units"], 234.18)
        self.assertEqual(paper["pending_positions"], 1)
        self.assertEqual(position["price_captured_at_utc"], "2026-11-24T02:13:16.631997+00:00")
        palace = next(row for row in provisional["predictions"] if row["match_id"] == position["match_id"])
        self.assertEqual(palace["home_team"], "Crystal Palace")
        self.assertEqual(palace["side_call"], "pass")
        self.assertEqual(settled["round"], 11)
        self.assertEqual(settled["settled"], 10)
        self.assertEqual(settled["score"]["markets"]["one_x_two"]["hits"], 0)
        self.assertEqual(
            settled["score"]["markets"]["one_x_two"]["settled"], 0
        )
        self.assertEqual(
            settled["score"]["markets"]["over_under_2_5"]["hits"], 0
        )
        self.assertEqual(
            settled["score"]["markets"]["over_under_2_5"]["settled"], 0
        )
        self.assertEqual(settled["shortlist_score"]["hits"], 5)
        self.assertEqual(settled["shortlist_score"]["settled"], 10)
        self.assertFalse(settled["capital_deployment_ready"])

        current, previous = self.dashboard["premier_league"]
        self.assertGreater(current["round"], previous["round"])
        self.assertGreaterEqual(current["round"], 12)
        week_eleven = next(
            week for week in self.dashboard["matchweeks"] if week["matchweek"] == 11
        )
        self.assertEqual(week_eleven["settled"], 10)
        display, = self.dashboard["paper"]["positions"]
        self.assertEqual((display["outcome"], display["risk_reference"]), ("over_2_5", 234.18))
        saved = self.official_paper["5795527:over_under_2_5:over_2_5:official_paper"]
        self.assertEqual(display["settled"], saved["settled"])
        self.assertAlmostEqual(
            self.dashboard["paper"]["standardized_bankroll"], self.standardized["ending_bankroll"]
        )
        index_html = (ROOT / "web/public/index.html").read_text(encoding="utf-8")
        self.assertNotIn('data-route="methodology"', index_html)
        self.assertNotIn('data-route="holy-grail"', index_html)
        self.assertIn('/app.js?v=0.22.11-overall-record', index_html)

    def test_premier_league_nav_keeps_existing_predictions_url(self):
        expected = '<a data-route="predictions" href="/predictions/">Premier League</a>'
        for route in ("index.html", "predictions/index.html", "ucl/index.html"):
            html = (ROOT / "web/public" / route).read_text(encoding="utf-8")
            self.assertIn(expected, html)

    def test_ucl_uses_shared_alpha_with_separate_calibration(self):
        cycle = self.data["ucl_alpha_cycle"]
        self.assertEqual(cycle["completed_evidence"]["matches"], 54)
        self.assertEqual(cycle["upcoming"]["matchday"], 4)
        self.assertEqual(cycle["upcoming"]["fixtures"], 18)
        self.assertEqual(cycle["upcoming"]["simulations"], 900000)
        self.assertEqual(cycle["projected_xi_alpha"]["clubs"], 36)
        self.assertEqual(cycle["projected_xi_alpha"]["rated_clubs"], 34)
        self.assertEqual(cycle["domestic_evidence"]["completed_matches"], 286)
        self.assertEqual(cycle["domestic_evidence"]["competitions"], 15)
        current_domestic = json.loads(
            (ROOT / "data/processed/domestic_current/coverage.json").read_text(
                encoding="utf-8"
            )
        )
        self.assertEqual(
            cycle["current_domestic_evidence"]["completed_matches"],
            current_domestic["counts"]["finished_selected_fixtures"],
        )
        settled = cycle["settled_matchday"]["forecast_settlement"]
        self.assertEqual(settled["settled"], 18)
        self.assertEqual(settled["raw_probability_leader"]["hits"], 11)
        self.assertEqual(settled["raw_over_under_2_5"]["hits"], 14)
        self.assertEqual(settled["side_research_candidates"]["hits"], 2)
        self.assertEqual(settled["side_research_candidates"]["settled"], 3)
        self.assertEqual(settled["total_research_candidates"]["hits"], 12)
        self.assertEqual(settled["total_research_candidates"]["settled"], 15)
        self.assertEqual(
            set(cycle["projected_xi_alpha"]["unrated_clubs"]),
            {"Sabah FK", "Shakhtar Donetsk"},
        )
        integrity = cycle["integrity"]
        self.assertTrue(
            integrity["same_player_alpha_formulas_as_premier_league"]
        )
        self.assertTrue(integrity["same_squad_selection_policy_as_premier_league"])
        self.assertTrue(integrity["club_form_league_strength_adjusted"])
        self.assertTrue(integrity["ucl_calibration_separate"])
        self.assertFalse(integrity["ucl_specific_calibration_available"])
        self.assertFalse(integrity["research_candidates_are_promoted_calls"])
        self.assertFalse(integrity["capital_deployment_ready"])
        scoreboard = self.dashboard["ucl"]
        self.assertGreaterEqual(scoreboard["matchday"], 5)
        self.assertEqual(len(scoreboard["fixtures"]), 18)
        self.assertGreaterEqual(sum(row["status"] == "final" for row in scoreboard["fixtures"]), 9)
        self.assertEqual(scoreboard["last_forecast_review"]["matchday"], 4)
        self.assertNotIn("forecast_settlement", scoreboard)

    def test_latest_settled_research_week_is_prominent_in_ledger(self):
        current = next(week for week in self.dashboard["matchweeks"] if week["settled"])
        latest_scored = max(
            (slate for slate in self.dashboard["premier_league"] if slate["settled"]),
            key=lambda slate: slate["round"],
        )
        self.assertEqual(current["matchweek"], latest_scored["round"])
        self.assertEqual(current["settled"], sum(row["score"] is not None for row in latest_scored["fixtures"]))
        self.assertEqual(set(current["markets"]), {"one_x_two", "over_under_2_5"})

    def test_ledger_reports_hits_and_misses_without_blending_scorecards(self):
        record = self.dashboard["forecast_record"]
        self.assertEqual(record["from_matchweek"], 8)
        self.assertEqual(record["official_archive_1x2"], {
            "hits": 8, "misses": 12, "settled": 20, "hit_rate": 0.4,
        })
        weeks = {row["matchweek"]: row for row in self.dashboard["matchweeks"]}
        decisions = json.loads(
            (ROOT / "artifacts/matchweek_research/2026-11-23-mw12-provisional/decisions.json").read_text()
        )
        result_path = ROOT / "artifacts/contextual_interaction/2026-11-23-mw12-provisional/results.jsonl"
        results = {
            row["match_id"]: row
            for row in (json.loads(line) for line in result_path.read_text().splitlines() if line.strip())
        }
        calls = [
            (fixture["total_decision"]["call"], results[fixture["match_id"]])
            for fixture in decisions["fixtures"]
            if fixture["match_id"] in results and fixture["total_decision"]["call"] != "pass"
        ]
        hits = sum(
            (call == "over_2_5") == (result["final_home_goals"] + result["final_away_goals"] > 2)
            for call, result in calls
        )
        self.assertEqual(weeks[12]["settled"], len(results))
        self.assertEqual(weeks[12]["markets"]["over_under_2_5"]["settled"], len(calls))
        self.assertEqual(weeks[12]["markets"]["over_under_2_5"]["hits"], hits)
        for market in ("one_x_two", "over_under_2_5"):
            selective = [
                week["markets"][market]
                for week in weeks.values() if week["basis"] == "selective_calls"
            ]
            hits = sum(row["hits"] for row in selective)
            settled = sum(row["settled"] for row in selective)
            self.assertEqual(record["markets"][market], {
                "hits": hits, "misses": settled - hits, "settled": settled,
                "hit_rate": round(hits / settled, 6) if settled else None,
            })
        self.assertIsNone(weeks[11]["markets"]["one_x_two"]["hit_rate"])
        self.assertEqual(weeks[11]["model_directions"], {"side": 5, "total": 5})
        for week in weeks.values():
            for market in week["markets"].values():
                self.assertEqual(market["hits"] + market["misses"], market["settled"])

    def test_paper_reason_uses_entry_evidence_not_a_later_forecast(self):
        display, = self.dashboard["paper"]["positions"]
        expected = (
            "We expected more goals here than in any other match that week. "
            "The price only gave us a small advantage, so we kept the paper bet small."
        )
        self.assertEqual(display["entry_reason"], expected)

        date = "2026-11-23-mw12-provisional"
        ledger = json.loads((ROOT / "artifacts/paper_performance" / date / "ledger.json").read_text())
        position, = ledger["books"]["official_paper"]
        frozen = json.loads((ROOT / "artifacts/matchweek_research" / date / "decisions.json").read_text())
        later = deepcopy(frozen)
        later["generated_at_utc"] = "2026-11-25T12:00:00Z"
        fixture = next(row for row in later["fixtures"] if row["match_id"] == position["match_id"])
        fixture["calibrated_predicted_xg"]["total"] = 5.0
        self.assertEqual(paper_entry_reason(position, [later, frozen]), expected)
        self.assertNotIn("any other match", paper_entry_reason(position, [later]))

    def test_pnl_chart_keeps_pending_paper_positions_out_of_the_simulation(self):
        timeline = self.dashboard["paper"]["pnl"]
        self.assertEqual(timeline["moving_average_days"], 5)
        official = list(self.official_paper.values())
        settled = [row for row in official if row["settled"]]
        self.assertEqual(timeline["official"]["settled_positions"], len(settled))
        self.assertEqual(timeline["official"]["pending_positions"], len(official) - len(settled))
        self.assertAlmostEqual(timeline["official"]["current_pnl"],
                               sum(row["official_gross_pnl_units"] for row in settled))
        if not settled:
            self.assertEqual(timeline["official"]["points"], [])
        simulation = timeline["simulation"]
        self.assertEqual(simulation["starting_bankroll"], self.standardized["starting_bankroll"])
        self.assertEqual(simulation["ending_bankroll"], self.standardized["ending_bankroll"])
        self.assertAlmostEqual(simulation["starting_bankroll"] + simulation["current_pnl"],
                               simulation["ending_bankroll"], places=5)
        self.assertEqual(simulation["settled_positions"], self.standardized["settled_positions"])
        self.assertEqual(simulation["pending_positions"], self.standardized["pending_positions"])
        self.assertAlmostEqual(simulation["current_pnl"], self.standardized["gross_pnl_units"])
        self.assertAlmostEqual(simulation["points"][-1]["running_pnl"], self.standardized["gross_pnl_units"])
        self.assertIsNone(simulation["points"][3]["moving_average"])
        self.assertIsNotNone(simulation["points"][4]["moving_average"])

    def test_daily_pnl_combines_same_day_positions_and_averages_five_running_totals(self):
        rows = [
            {"kickoff_utc": f"2026-11-{day:02}T14:00:00Z", "settled": True, "pnl": 1}
            for day in range(1, 7)
        ]
        rows += [
            {"kickoff_utc": "2026-11-02T02:00:00Z", "settled": True, "pnl": -0.5},
            {"kickoff_utc": "2026-11-04T14:00:00Z", "settled": False, "pnl": None},
        ]
        result = pnl_history(rows, "pnl")
        self.assertEqual(len(result["points"]), 6)
        self.assertEqual(result["settled_positions"], 7)
        self.assertEqual(result["pending_positions"], 1)
        self.assertEqual(result["points"][0]["day_pnl"], 0.5)
        self.assertIsNone(result["points"][3]["moving_average"])
        self.assertEqual(result["points"][4]["moving_average"], 2.5)
        self.assertEqual(result["points"][5]["moving_average"], 3.5)

    def test_calibration_stays_available_in_the_research_payload(self):
        calibration = self.data["methodology"]["fixture_calibration"]
        goal_environment = calibration["goal_environment_calibration"]
        self.assertEqual(
            calibration["training_matches"],
            self.data["methodology"]["research_loop"]["completed_results"],
        )
        self.assertLess(
            goal_environment["applied_log_total_xg_correction"], 0.0
        )
        self.assertEqual(goal_environment["recency_half_life_days"], 42.0)
        chronological = calibration["chronological_audit"]
        self.assertLess(
            chronological["calibrated"]["over_2_5_brier"],
            chronological["baseline"]["over_2_5_brier"],
        )
        app_js = (ROOT / "web/public/app.js").read_text(encoding="utf-8")
        self.assertNotIn("Club Form support + Player Alpha support", app_js)
        self.assertNotIn("goal_environment_calibration", self.dashboard)

    def test_matchup_payload_distinguishes_the_current_slate_and_benchmark(self):
        self.assertEqual(len(self.matchups["round_robin"]["fixtures"]), 380)
        self.assertEqual(self.matchups["round_robin"]["meta"]["as_of"], "2026-08-25")
        self.assertGreaterEqual(self.matchups["style_matchup"]["as_of"], "2026-11-23")
        self.assertEqual(self.matchups["slate"], self.dashboard["premier_league"][0])
        home, away = (
            self.matchups["slate"]["fixtures"][0][key]
            for key in ("home_team", "away_team")
        )
        self.assertFalse(any(
            row["home_team"] == away and row["away_team"] == home
            for row in self.matchups["slate"]["fixtures"]
        ))

    def test_ipswich_liverpool_result_scores_markets_independently(self):
        predictions = [
            json.loads(line)
            for line in (
                ROOT
                / "artifacts/official_shadow/2026-08-31-mw3/predictions.jsonl"
            )
            .read_text(encoding="utf-8")
            .splitlines()
            if line.strip()
        ]
        results = [
            json.loads(line)
            for line in (
                ROOT
                / "artifacts/official_shadow/2026-08-31-mw3/results.jsonl"
            )
            .read_text(encoding="utf-8")
            .splitlines()
            if line.strip()
        ]
        prediction = next(
            row
            for row in predictions
            if row["fixture"]["match_id"] == 5795441
        )
        result = next(
            row for row in results if row["match_id"] == 5795441
        )
        score = score_matchweek([prediction], [result], official=True)
        # Liverpool was the audited 1X2 selection, while the model probabilities
        # leaned Over 2.5 and BTTS. The 0-2 result therefore grades 1X2 as a hit
        # and both goal markets as misses.
        self.assertEqual(score["settled"], 1)
        self.assertEqual(score["markets"]["one_x_two"]["hits"], 1)
        self.assertEqual(score["markets"]["over_under_2_5"]["hits"], 0)
        self.assertEqual(score["markets"]["btts"]["hits"], 0)

    def test_matchweek_history_uses_collapsible_native_controls(self):
        app = (ROOT / "web/public/app.js").read_text(encoding="utf-8")
        self.assertIn('<details class="clean-fold ledger-week"><summary>', app)
        self.assertIn('leagueForecasts(data, "premier_league", "Premier League", "Matchweek"', app)
        self.assertIn('leagueForecasts(data, "ucl", "Champions League", "Matchday"', app)

    def test_ledger_includes_passes_and_excludes_results_without_forecasts_from_accuracy(self):
        forecasts = self.dashboard["forecasts"]
        premier = {week["round"]: week for week in forecasts["premier_league"]}
        ucl = {week["round"]: week for week in forecasts["ucl"]}
        self.assertEqual(premier[2]["settled"], 10)
        self.assertEqual(premier[12]["settled"], 10)
        self.assertEqual(premier[12]["markets"]["one_x_two"]["hits"], 3)
        self.assertEqual(premier[12]["markets"]["over_under_2_5"]["hits"], 7)
        self.assertTrue(any(row["side_call"] == "pass" for row in premier[12]["fixtures"]))
        self.assertEqual(ucl[4]["settled"], 18)
        self.assertEqual(ucl[4]["markets"]["one_x_two"]["hits"], 11)
        self.assertEqual(ucl[4]["markets"]["over_under_2_5"]["hits"], 14)
        self.assertEqual((ucl[5]["final_count"], ucl[5]["forecast_count"], ucl[5]["settled"]), (18, 0, 0))
        for rounds in forecasts.values():
            fixture_ids = [row["match_id"] for slate in rounds for row in slate["fixtures"]]
            self.assertEqual(len(set(fixture_ids)), len(fixture_ids))
            for slate in rounds:
                for row in slate["fixtures"]:
                    if row.get("frozen_at"):
                        self.assertLess(
                            datetime.fromisoformat(row["frozen_at"]),
                            datetime.fromisoformat(row["kickoff_utc"].replace("Z", "+00:00")),
                        )

    def test_mw15_ledger_combines_official_finals_and_unchanged_replay_blockers(self):
        slate = next(week for week in self.dashboard["forecasts"]["premier_league"]
                     if week["round"] == 15)
        replay, = self.dashboard["premier_league_audit"]["replays"]
        self.assertEqual((slate["forecast_count"], slate["final_count"], slate["settled"]), (10, 10, 10))
        self.assertEqual((replay["official_finals"], replay["displayed_official_finals"]), (9, 10))
        self.assertEqual(replay["timestamped_decisions"], 0)
        for row in slate["fixtures"]:
            self.assertEqual(row["audit"]["result_status"], "official_final")
            self.assertIsNotNone(row["audit"]["official_result"])
        hull = next(row for row in slate["fixtures"] if row["match_id"] == 5795560)
        self.assertEqual(hull["score"], "2–0")
        flags = [call for row in slate["fixtures"] for call in row["audit"]["calls"].values()]
        self.assertEqual(len(flags), 3)
        self.assertTrue(all(call["status"] == "unverified" and not call["paper_entry"]
                            and call["decision_at_utc"] is None for call in flags))
        self.assertFalse(self.dashboard["premier_league_audit"]["prospective_locked"])

    def test_overall_record_counts_frozen_directions_not_selective_calls(self):
        record = self.dashboard["overall_forecast_record"]
        totals = {"one_x_two": 0, "over_under_2_5": 0}
        total_scored = 0
        for competition, rounds in self.dashboard["forecasts"].items():
            saved = [row for slate in rounds for row in slate["fixtures"] if row.get("frozen_at")]
            graded = [row for row in saved if row["score"] is not None]
            row = record["competitions"][competition]
            self.assertEqual(row["forecast_count"], len(saved))
            self.assertEqual(row["settled"], len(graded))
            self.assertEqual(row["rounds"], sorted(s["round"] for s in rounds if s["forecast_count"]))
            by_market = {
                "one_x_two": sum(r["side_leader"] == r["actual_side"] for r in graded),
                "over_under_2_5": sum((r["over_probability"] >= .5) == r["actual_over"] for r in graded),
            }
            for key, hits in by_market.items():
                self.assertEqual(row["markets"][key]["hits"], hits)
                self.assertEqual(row["markets"][key]["misses"], len(graded) - hits)
                totals[key] += hits
            total_scored += len(graded)
        self.assertEqual(record["overall"]["settled"], total_scored)
        for key, hits in totals.items():
            self.assertEqual(record["overall"]["markets"][key]["hits"], hits)
            self.assertAlmostEqual(record["overall"]["markets"][key]["hit_rate"], hits / total_scored, places=6)

    def test_ledger_rejects_a_forecast_frozen_at_kickoff(self):
        kickoff = "2026-11-29T16:00:00+00:00"
        self.assertIsNone(archived_forecast(
            {"kickoff_utc": kickoff}, {}, datetime.fromisoformat(kickoff), kind="test",
        ))

    def test_ucl_matchday_six_frozen_forecast_is_in_the_public_archive(self):
        source = ROOT / "reports/ucl-alpha-cycle-2026-11-29-md6-early.json"
        cycle = json.loads(source.read_text(encoding="utf-8"))
        self.assertEqual(cycle["completed_evidence"]["matchdays"], [1, 2, 3, 4, 5])
        self.assertEqual(cycle["completed_evidence"]["matches"], 90)
        self.assertFalse(cycle["integrity"]["capital_deployment_ready"])
        self.assertEqual(cycle["domestic_evidence"]["foreign_ucl_clubs"], 31)
        frozen = cycle["upcoming"]["predictions"]
        self.assertEqual(len({row["match_id"] for row in frozen}), 18)
        self.assertTrue(all(not row["final_call_eligible"] for row in frozen))
        matchday = next(row for row in self.dashboard["forecasts"]["ucl"] if row["round"] == 6)
        self.assertEqual(matchday["forecast_count"], 18)
        self.assertEqual({row["match_id"] for row in matchday["fixtures"]},
                         {row["match_id"] for row in frozen})
        bayern = next(row for row in matchday["fixtures"] if row["match_id"] == 6106241)
        self.assertEqual(bayern["score"], "3–5")
        self.assertEqual(bayern["actual_side"], "away_win")
        self.assertTrue(bayern["actual_over"])
        for row in matchday["fixtures"]:
            self.assertAlmostEqual(sum(row["probabilities"].values()), 1.0, places=4)
            self.assertGreaterEqual(row["over_probability"], 0)
            self.assertLessEqual(row["over_probability"], 1)

    def test_league_paper_view_uses_only_approved_positions_with_entry_evidence(self):
        palace = next(row for row in self.dashboard["paper"]["positions"] if row["match_id"] == 5795527)
        self.assertEqual(palace["competition"], "premier_league")
        self.assertAlmostEqual(palace["model_vs_executable_ask"], 0.027437)
        self.assertGreater(palace["entry_facts"]["projected_xg"]["total"], 3)
        self.assertEqual(
            {row["name"] for row in palace["entry_facts"]["players"]},
            {"Anan Khalaili", "Mohamed Belloumi"},
        )
        approved = {
            "selection_id": "ucl-approved", "match_id": 12, "market": "one_x_two",
            "outcome": "home_win", "kickoff_utc": "2026-12-08T20:00:00+00:00",
            "official_position": True, "official_stake_units": 0.25, "settled": False,
        }
        unapproved = {**approved, "selection_id": "pass", "official_position": False}
        shadow = {**approved, "selection_id": "shadow", "match_id": 13}
        with TemporaryDirectory() as folder:
            packet = Path(folder) / "paper_performance" / "test" / "ledger.json"
            packet.parent.mkdir(parents=True)
            packet.write_text(json.dumps({
                "competition": "Champions League",
                "books": {"official_paper": [approved, unapproved], "shadow": [shadow]},
            }))
            positions = paper_book(Path(folder), {}, {})
        self.assertEqual([(row["match_id"], row["competition"]) for row in positions], [(12, "ucl")])

    def test_methodology_exposes_the_append_only_learning_loop(self):
        learning = self.data["methodology"]["research_loop"]
        registry = json.loads((ROOT / "config/research-loop-2026-27.json").read_text())
        completed_results = sum(
            sum(
                bool(line.strip())
                for line in path.read_text(encoding="utf-8").splitlines()
            )
            for path in (
                ROOT / (cycle.get("archive") or cycle["contextual_archive"]) / "results.jsonl"
                for cycle in registry["cycles"]
            )
        )
        self.assertEqual(learning["completed_results"], completed_results)
        self.assertGreaterEqual(learning["frozen_fixtures"], completed_results)
        self.assertEqual(
            learning["pending_results"],
            learning["frozen_fixtures"] - completed_results,
        )
        self.assertGreaterEqual(learning["promotion_candidates"], 0)
        self.assertEqual(learning["automatically_applied"], 0)
        self.assertFalse(learning["capital_deployment_ready"])
        adaptive = learning["adaptive"]
        self.assertEqual(adaptive["match_learning_cards"], completed_results)
        self.assertEqual(
            set(adaptive["memory_policy"]), {"fast", "medium", "slow"}
        )
        self.assertFalse(
            adaptive["champion_challenger"]["promotion_gate"][
                "automatically_promoted"
            ]
        )
        app = (ROOT / "web/public/app.js").read_text(encoding="utf-8")
        self.assertNotIn("05 · Adaptive learning", app)
        self.assertNotIn("Diagnose every match before learning from it", app)

    def test_methodology_exposes_fixture_calibration_without_unlocking_capital(self):
        calibration = self.data["methodology"]["fixture_calibration"]
        self.assertEqual(
            calibration["training_matches"],
            self.data["methodology"]["research_loop"]["completed_results"],
        )
        self.assertLess(
            calibration["league_venue"]["applied_log_ratio_correction"], 0
        )
        self.assertGreater(
            calibration["draw_calibration"]["applied_logit_correction"], 0
        )
        saved_calibrations = (
            json.loads(path.read_text(encoding="utf-8"))
            for path in sorted(
                (ROOT / "artifacts/fixture_calibration").glob("*/calibration.json"),
                reverse=True,
            )
        )
        calibration_artifact = next(
            saved for saved in saved_calibrations
            if saved["as_of"] == calibration["as_of"]
            and saved["training_matches"] == calibration["training_matches"]
        )
        self.assertEqual(
            calibration["active_team_venue_modifiers"],
            sum(
                bool(row["eligible"])
                for row in calibration_artifact["team_venue_modifiers"]
            ),
        )
        self.assertEqual(
            calibration["probability_validated"],
            calibration_artifact["decision_boundaries"]["probability_validated"],
        )
        self.assertFalse(calibration["capital_deployment_ready"])
        chronological = calibration["chronological_audit"]
        self.assertGreaterEqual(
            chronological["calibrated"]["one_x_two_brier"], 0.0
        )
        self.assertGreaterEqual(
            chronological["baseline"]["one_x_two_brier"], 0.0
        )
        app = (ROOT / "web/public/app.js").read_text(encoding="utf-8")
        self.assertNotIn("04 · Calibrate + simulate", app)
        self.assertNotIn("draw-risk gate", app)

    def test_current_results_expose_outcomes_and_model_diagnostics(self):
        diagnostic = self.data["official_slate"]["performance_diagnostic"]
        current_week = next(
            row
            for row in self.data["ledger"]["matchweeks"]
            if row["matchweek"] == 4
        )
        self.assertEqual(diagnostic["settled"], current_week["settled"])
        self.assertEqual(
            diagnostic["official_1x2_hits"],
            current_week["markets"]["one_x_two"]["hits"],
        )
        self.assertGreaterEqual(diagnostic["raw_probability_leader_hits"], 0)
        self.assertLessEqual(
            diagnostic["raw_probability_leader_hits"], diagnostic["settled"]
        )
        self.assertGreaterEqual(diagnostic["mean_projected_xi_hits_of_11"], 0)
        self.assertLessEqual(diagnostic["mean_projected_xi_hits_of_11"], 11)
        self.assertFalse(diagnostic["sample_sufficient_to_recalibrate"])
        settled_week = next(
            row
            for row in self.data["ledger"]["matchweeks"]
            if row["matchweek"] == 3
        )
        self.assertEqual(settled_week["markets"]["one_x_two"]["hits"], 3)
        self.assertEqual(
            settled_week["markets"]["over_under_2_5"]["hits"], 4
        )
        self.assertEqual(settled_week["markets"]["btts"]["hits"], 6)

        bournemouth = next(
            row
            for row in self.data["official_slate"]["predictions"]
            if row["match_id"] == 5795445
        )
        self.assertEqual(bournemouth["status"], "settled")
        self.assertTrue(bournemouth["result"]["official_1x2_hit"])
        self.assertTrue(bournemouth["result"]["over_under_2_5_hit"])
        self.assertTrue(bournemouth["result"]["btts_hit"])

        leeds = next(
            row
            for row in self.data["official_slate"]["predictions"]
            if row["match_id"] == 5795450
        )
        result_path = ROOT / "artifacts/official_shadow/2026-09-08-mw4/results.jsonl"
        recorded_ids = {
            json.loads(line)["match_id"]
            for line in result_path.read_text(encoding="utf-8").splitlines()
            if line.strip()
        }
        if leeds["match_id"] in recorded_ids:
            self.assertEqual(leeds["status"], "settled")
            self.assertIsNotNone(leeds["result"])
        else:
            self.assertEqual(leeds["status"], "pending")
            self.assertIsNone(leeds["result"])

    def test_current_calibrated_probabilities_are_exact_simplexes(self):
        draws = 0
        for row in self.data["official_slate"]["predictions"]:
            probabilities = row["probabilities"]
            self.assertAlmostEqual(
                probabilities["home_win"]
                + probabilities["draw"]
                + probabilities["away_win"],
                1.0,
                places=12,
            )
            draws += row["official_pick"]["outcome"] == "draw"
        self.assertEqual(draws, 4)


if __name__ == "__main__":
    unittest.main()
