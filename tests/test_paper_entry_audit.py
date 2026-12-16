import copy
import unittest

from clubalpha.paper_entry_audit import audit_flags


class EntryAuditTests(unittest.TestCase):
    def setUp(self):
        self.frozen = "2026-12-19T10:00:00Z"
        self.kickoff = "2026-12-19T12:30:00Z"
        self.observed = "2026-12-19T12:20:00Z"
        self.snapshot = {"round": 16, "captured_at_utc": "2026-12-19T12:19:00Z",
                         "fixtures": [{"match_id": 10, "home_team": "A", "away_team": "B",
                                       "frozen_at": self.frozen, "kickoff_utc": self.kickoff,
                                       "probabilities": {"home_win": .52}, "side_call": "pass",
                                       "total_call": "under_2_5", "over_probability": .40}]}
        self.gate = {"round": 16, "fixtures": [{
            "match_id": 10, "kickoff_utc": self.kickoff,
            "decision_frozen_at_utc": self.frozen,
            "total": {"football_call": "under_2_5", "evaluated_outcome": "under_2_5",
                      "model_probability": .60, "paper_eligible": False,
                      "reason": "final_refresh_incomplete", "gates": {"final_refresh": False},
                      "best_execution": {"source": "saved_source", "best_ask": .53},
                      "price_captured_at_utc": "2026-12-19T12:10:00Z"},
        }]}

    def audit(self, gate, observed=None):
        return audit_flags(self.snapshot, gate, observed_at=observed or self.observed)

    def test_missing_gate_is_not_a_rejection_or_an_entry(self):
        result = self.audit(None)
        self.assertEqual(result["summary"], {"paper_eligible": 0, "pass": 0, "unverified": 1})
        self.assertEqual(result["rows"][0]["reason"], "gate_report_missing")

    def test_pass_exposes_timestamped_price_and_specific_reason(self):
        row, = self.audit(self.gate)["rows"]
        self.assertEqual((row["status"], row["reason"], row["best_ask"]),
                         ("pass", "final_refresh_incomplete", .53))
        self.assertEqual(row["failed_checks"], ["final_refresh"])

    def test_eligible_is_not_a_recorded_entry(self):
        self.gate["fixtures"][0]["total"].update(
            paper_eligible=True, reason="paper_gate_passed", gates={"final_refresh": True})
        report = self.audit(self.gate)
        self.assertTrue(report["audit_only"])
        self.assertEqual(report["rows"][0]["status"], "paper_eligible")

    def test_stale_gate_cannot_be_attached_even_if_price_and_call_match(self):
        del self.gate["fixtures"][0]["decision_frozen_at_utc"]
        self.assertEqual(self.audit(self.gate)["rows"][0]["reason"], "gate_forecast_mismatch")

    def test_after_kickoff_cannot_certify_a_historical_gate(self):
        self.assertEqual(self.audit(self.gate, self.kickoff)["rows"][0]["reason"],
                         "gate_not_observed_before_kickoff")

    def test_future_price_not_reported(self):
        self.gate["fixtures"][0]["total"]["price_captured_at_utc"] = self.kickoff
        self.assertIsNone(self.audit(self.gate)["rows"][0]["best_ask"])
        self.assertEqual(self.audit(self.gate)["rows"][0]["reason"], "price_timestamp_unverified")

    def test_duplicate_fixture_is_not_counted_twice(self):
        self.snapshot["fixtures"].append(copy.deepcopy(self.snapshot["fixtures"][0]))
        with self.assertRaisesRegex(ValueError, "duplicate"):
            self.audit(self.gate)

    def test_verified_gate_without_a_quote_preserves_real_reason(self):
        self.gate["fixtures"][0]["total"].update(
            best_execution=None, price_captured_at_utc=None, reason="no_executable_price",
            gates={"price_available": False, "final_refresh": False})
        row, = self.audit(self.gate)["rows"]
        self.assertEqual((row["status"], row["reason"]), ("pass", "no_executable_price"))

    def test_football_first_never_substitutes_for_final_check_or_executable_quote(self):
        self.gate["stage"] = "final"
        item = self.gate["fixtures"][0]["total"]
        item["gates"].update(football_call=True, price_available=True, spread=True, top_ask_depth=True)
        def reason():
            return audit_flags(self.snapshot, self.gate, observed_at=self.observed,
                               football_first=True)["rows"][0]["reason"]
        self.assertEqual(reason(), "final_refresh_incomplete")
        item["gates"]["final_refresh"] = True
        self.assertEqual(reason(), "model_cleared_for_approval")
        item["gates"]["top_ask_depth"] = False
        self.assertEqual(reason(), "top_ask_depth_below_gate")
        item["gates"]["price_available"] = False
        self.assertEqual(reason(), "no_executable_price")
