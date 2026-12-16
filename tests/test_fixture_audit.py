import copy
from pathlib import Path
import shutil
from tempfile import TemporaryDirectory
import unittest

from clubalpha.audit_workflow import approved_gate, record_gate
from clubalpha.fixture_audit import (LOCKED_CALIBRATION, alert_batches, append, digest, index_journals,
                                     metrics, review_binding, summary, utc)
from web.scripts.fixture_audit_data import load_public_audit


ROOT = Path(__file__).resolve().parents[1]
SCHEDULE = "https://www.premierleague.com/en/matches"
KICKOFF = "2026-12-19T15:00:00Z"
SOURCE = "https://www.premierleague.com/en/news/lineups"
MODEL = {"commit": "a" * 40, "code_sha256": "b" * 64, "settings_sha256": "c" * 64,
         "calibration_sha256": LOCKED_CALIBRATION}
FORECAST = {
    "stage": "provisional", "model": MODEL, "grade_version": "v2",
    "probabilities": {"home_win": .5, "draw": .25, "away_win": .25, "over_2_5": .65},
    "calls": {"one_x_two": "pass", "over_under_2_5": "over_2_5"},
    "sources": [{"name": "club form", "source_url": SCHEDULE,
                 "source_at_utc": "2026-12-18T18:00:00Z", "sha256": "b" * 64}],
    "teams": {side: {"lineup_kind": "projected", "availability": {}, "alpha_minutes_coverage": .91,
                     "players": [{"player_id": i, "projected_minutes": 90,
                                  "populated_metrics": ["shots"] if i != 2 else None}
                                 for i in range(1, 12)]} for side in ("home", "away")},
}


class FixtureAuditTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.fixture = {
            "match_id": 1, "round": 16, "season": "2026/2027", "kickoff_utc": KICKOFF,
            "home_team": "A", "away_team": "B", "competition": "Premier League", "source_url": SCHEDULE,
        }
        self.log("fixture", self.fixture, "2026-12-18T19:00:00Z")

    def log(self, kind, value, time):
        return append(self.root, 1, kind, copy.deepcopy(value), now=utc(time))

    def view(self, time="2026-12-19T16:00:00Z", lock=None):
        return summary(index_journals(self.root)[1], utc(time), lock)

    def freeze(self):
        return self.log("forecast", FORECAST, "2026-12-18T20:00:00Z")

    def test_duplicates_and_late_forecast_refused(self):
        with self.assertRaisesRegex(ValueError, "pre-kickoff"):
            self.log("forecast", FORECAST, KICKOFF)
        self.freeze()
        with self.assertRaisesRegex(ValueError, "duplicate original"):
            self.log("forecast", FORECAST, "2026-12-19T14:00:00Z")
        self.assertEqual(len(index_journals(self.root)[1]), 2)

    def test_missing_and_not_run_remain_unverified(self):
        self.freeze()
        self.log("job", {"step": "decision", "status": "not_run"}, "2026-12-19T14:59:00Z")
        item = self.view()["calls"]["over_under_2_5"]
        self.assertEqual(item["status"], "unverified")
        self.assertIn("decision_not_run", item["blockers"])
        self.assertIn("missing_lineups", item["blockers"])
        self.assertIn("missing_market_price", item["blockers"])
        self.assertIsNone(item["decision_at_utc"])

    def test_dot_group_includes_missing_lineups_and_passes(self):
        self.freeze()
        row = self.view("2026-12-19T13:45:00Z")
        other = {**row, "match_id": 2, "calls": {}}
        batch, = alert_batches([row, other], utc("2026-12-19T13:45:00Z"))
        self.assertEqual([x["match_id"] for x in batch["fixtures"]], [1, 2])
        self.assertEqual(batch["fixtures"][0]["lineup"], "missing_lineups")
        self.assertEqual(row["notification"], "no_delivery_record")

    def test_stale_news_and_late_lineup_are_distinct(self):
        self.freeze()
        self.log("team_news", {"lineup_kind": "projected", "source_url": SOURCE,
                               "source_at_utc": "2026-12-18T10:00:00Z"}, "2026-12-18T21:00:00Z")
        self.log("lineup", {"status": "confirmed", "kind": "official", "source_url": SOURCE,
                           "source_at_utc": "2026-12-19T14:00:00Z", "home_starters": list(range(1, 12)),
                           "away_starters": list(range(12, 23))}, "2026-12-19T15:01:00Z")
        row = self.view()
        self.assertEqual(row["team_news"], "stale_inputs")
        self.assertEqual(row["lineup"], "late_lineup_check")

    def test_final_correction_changes_read_view_not_original(self):
        self.freeze()
        result = {**{k: self.fixture[k] for k in ("kickoff_utc", "home_team", "away_team")},
                  "source_url": SOURCE, "status": "final", "final_home_goals": 1,
                  "final_away_goals": 1, "final_observed_at_utc": "2026-12-19T16:45:00Z"}
        first = self.log("final", result, "2026-12-19T17:00:00Z")
        with self.assertRaisesRegex(ValueError, "duplicate result"):
            self.log("final", result, "2026-12-19T17:01:00Z")
        correction = {**result, "supersedes": first["event_id"], "reason": "corrected league report",
                      "final_home_goals": 2, "final_observed_at_utc": "2026-12-19T17:05:00Z"}
        self.log("correction", correction, "2026-12-19T17:06:00Z")
        looked_up = self.view("2026-12-19T17:09:00Z")
        self.assertEqual(looked_up["result_recording_lag_seconds"], 60)
        self.assertIsNone(looked_up["settlement_lag_seconds"])
        self.assertEqual(index_journals(self.root)[1][2], first)

    def test_mismatch_and_no_retroactive_test_enrollment(self):
        self.freeze()
        lock = {**MODEL, "code_sha256": "f" * 64, "locked_at_utc": "2026-12-18T19:00:00Z",
                "starts_at_utc": "2026-12-19T00:00:00Z"}
        self.assertEqual(self.view(lock=lock)["test_status"], "version_mismatch")
        lock.update(locked_at_utc="2026-12-19T00:00:00Z")
        self.assertEqual(metrics([self.view(lock=lock)])["prospective"]["enrolled"], 0)

    def test_unapproved_or_changed_quote_never_books(self):
        original = self.freeze()
        lineup = self.log("lineup", {"status": "confirmed", "kind": "official", "source_url": SOURCE,
                           "source_at_utc": "2026-12-19T14:00:00Z", "home_starters": list(range(1, 12)),
                           "away_starters": list(range(12, 23))}, "2026-12-19T14:05:00Z")
        price = {"source_url": "https://kalshi.com/markets/example", "source_at_utc": "2026-12-19T14:40:00Z",
                 "bid": .49, "ask": .50, "ask_notional": 120, "settlement_scope": "regulation",
                 "market": "over_under_2_5", "outcome": "over_2_5", "venue": "kalshi", "market_id": "test"}
        quote = self.log("price", price, "2026-12-19T14:40:00Z")
        market, outcome = price["market"], price["outcome"]
        gate = {"round": 16, "fixtures": [{"match_id": 1, "side": {"market": "one_x_two",
            "football_call": "pass", "paper_eligible": False}, "total": {"market": market,
            "football_call": outcome, "paper_eligible": True}}]}
        binding = review_binding(original, lineup, quote, market, outcome)
        decision = self.log("decision", {"market": market, "outcome": outcome, "status": "eligible",
                            "binding": binding, "reason": "verified gate", "gate_sha256": digest(gate)},
                            "2026-12-19T14:41:00Z")
        payload = {"market": market, "outcome": outcome, "binding": binding,
                   "decision_id": decision["event_id"], "approval_id": "", "paper_only": True,
                   "final_gate_passed": True, "gate_sha256": digest(gate)}
        self.assertFalse(approved_gate(self.root, copy.deepcopy(gate))["fixtures"][0]["total"]["paper_eligible"])
        with self.assertRaisesRegex(ValueError, "no valid paper approval"):
            self.log("entry", payload, "2026-12-19T14:42:00Z")
        approval = self.log("approval", {"market": market, "decision_id": decision["event_id"],
             "binding": binding, "channel": "private_dot", "approval_reference": "a" * 64,
             "approved_at_utc": "2026-12-19T14:43:00Z"}, "2026-12-19T14:44:00Z")
        payload["approval_id"] = approval["event_id"]
        # A separate branch of this synthetic test exercises a valid approval,
        # without obscuring the re-quote path on the original journal.
        with TemporaryDirectory() as sibling:
            copy_root = Path(sibling)
            shutil.copyfile(self.root / "1.jsonl", copy_root / "1.jsonl")
            append(copy_root, 1, "entry", payload, now=utc("2026-12-19T14:46:00Z"))
            self.assertTrue(approved_gate(copy_root, copy.deepcopy(gate))["fixtures"][0]["total"]["paper_eligible"])
        self.log("price", {**price, "ask": .52, "source_at_utc": "2026-12-19T14:48:00Z"},
                 "2026-12-19T14:48:00Z")
        with self.assertRaisesRegex(ValueError, "current evidence"):
            self.log("entry", payload, "2026-12-19T14:49:00Z")

    def test_model_call_needs_one_approval_not_price_edge_or_two_book_agreement(self):
        frozen_at = "2026-12-18T20:00:00Z"
        self.freeze()
        self.log("lineup", {"status": "confirmed", "kind": "official", "source_url": SOURCE,
                           "source_at_utc": "2026-12-19T14:00:00Z",
                           "home_starters": list(range(1, 12)), "away_starters": list(range(12, 23))},
                 "2026-12-19T14:05:00Z")
        quote_at, market, call = "2026-12-19T14:40:00Z", "over_under_2_5", "over_2_5"
        self.log("price", {"source_url": "https://kalshi.com/markets/example", "source_at_utc": quote_at,
                           "bid": .71, "ask": .73, "ask_notional": 120, "settlement_scope": "regulation",
                           "market": market, "outcome": call, "venue": "kalshi", "market_id": "test"}, quote_at)
        packet = {"round": 16, "generated_at_utc": frozen_at,
                  "refresh_gate": {"final_call_eligible": True}, "fixtures": [{
                      **self.fixture, "calibrated_probabilities": FORECAST["probabilities"],
                      "side_decision": {"call": "pass"},
                      "total_decision": {"call": call, "over_probability": .65}}]}
        item = {"market": market, "football_call": call, "evaluated_outcome": call, "model_probability": .65,
                "price_captured_at_utc": quote_at, "paper_eligible": False, "reason": "raw_edge_below_gate",
                "position_size_multiplier": 0.0, "best_execution": {"source": "kalshi", "best_bid": .71,
                                                                    "best_ask": .73, "top_ask_notional": 120},
                "gates": {"football_call": True, "final_refresh": True, "price_available": True, "spread": True,
                          "top_ask_depth": True, "minimum_raw_edge": False, "minimum_edge_after_reserves": False,
                          "cross_book_consensus": False}}
        gate = {"round": 16, "stage": "final",
                "audit_capture": {"decision_sha256": digest(packet), "at_utc": "2026-12-19T14:41:00Z"},
                "fixtures": [{"match_id": 1, "decision_frozen_at_utc": frozen_at, "kickoff_utc": KICKOFF,
                              "side": {"market": "one_x_two", "football_call": "pass", "paper_eligible": False},
                              "total": item}]}
        report = record_gate(self.root, packet, gate, utc("2026-12-19T14:41:00Z"))
        row, = report["rows"]
        self.assertEqual((row["status"], row["reason"]), ("eligible", "model_cleared_for_approval"))
        self.assertIn("cross_book_consensus", row["failed_checks"])
        early = alert_batches([self.view("2026-12-19T14:41:00Z")], utc("2026-12-19T14:41:00Z"))
        request, = early[0]["fixtures"][0]["approval_requests"]
        self.assertEqual((request["model_probability"], request["price"]["ask"]), (.65, .73))
        self.assertFalse(approved_gate(self.root, copy.deepcopy(gate))["fixtures"][0]["total"]["paper_eligible"])

        updated_gate = {**gate, "audit_capture": {**gate["audit_capture"], "at_utc": "2026-12-19T14:42:00Z"}}
        again, = record_gate(self.root, packet, updated_gate, utc("2026-12-19T14:42:00Z"))["rows"]
        self.assertEqual(again["decision_id"], request["decision_id"])
        approval = self.log("approval", {"market": market, "decision_id": request["decision_id"],
              "binding": request["binding"], "channel": "private_dot", "approval_reference": "a" * 64,
              "approved_at_utc": "2026-12-19T14:43:00Z"}, "2026-12-19T14:44:00Z")
        self.assertEqual(self.view("2026-12-19T14:44:00Z")["approval_requests"], [])
        self.log("entry", {"market": market, "outcome": call, "binding": request["binding"],
                           "decision_id": request["decision_id"], "approval_id": approval["event_id"],
                           "paper_only": True, "final_gate_passed": True, "gate_sha256": digest(gate)},
                 "2026-12-19T14:45:00Z")
        official = approved_gate(self.root, copy.deepcopy(gate))["fixtures"][0]["total"]
        self.assertTrue(official["paper_eligible"])
        self.assertEqual((official["paper_tier"], official["position_size_multiplier"]), ("model_approved", 1.0))
        self.assertFalse(item["paper_eligible"])  # Original value gate was not promoted.

    def test_rolling_is_on_the_same_games_and_missing_remain_in_denominator(self):
        rows = [{
            **self.fixture, "match_id": i, "forecast_at_utc": "2026-12-18T20:00:00Z",
            "test_status": "eligible", "notification": "no_delivery_record", "calls": {},
            "probabilities": {"over_2_5": .8}, "official_result": {"final_home_goals": 2, "final_away_goals": 1},
            "closing_over_probability": .6 if i > 1 else None,
        } for i in range(1, 32)]
        result = metrics(rows)["prospective"]
        self.assertEqual((result["enrolled"], result["paired"], result["unpaired"]), (31, 30, 1))
        window, = result["rolling_30_game_brier"]
        self.assertAlmostEqual(window["model_brier"], .04)
        self.assertAlmostEqual(window["market_brier"], .16)

    def test_mw15_full_replay_no_historical_approval(self):
        rows, audit = load_public_audit(ROOT)
        week, = audit["replays"]
        self.assertEqual((week["official_fixtures"], week["official_finals"], week["flagged_calls"]), (10, 9, 3))
        self.assertEqual(sum(call["status"] == "unverified" for row in rows.values()
                             for call in row["calls"].values()), 3)
        self.assertFalse(any(call["paper_entry"] for row in rows.values() for call in row["calls"].values()))
