import unittest

from research.freeze_venue_agreement_shadow import screen, stamp


class VenueAgreementShadowTests(unittest.TestCase):
    def test_disagreement_or_thin_edge_blocks_even_if_current_model_qualifies(self):
        full = {"home_win": 0.52, "draw": 0.19, "away_win": 0.29}
        reference = {"outcome": "home_win", "best_ask": 0.43}
        self.assertEqual(screen(full, {"home_win": 0.37, "draw": 0.22, "away_win": 0.41},
                                reference, 0.05)["shadow_status"], "blocked_leader_disagreement")
        self.assertEqual(screen(full, {"home_win": 0.47, "draw": 0.24, "away_win": 0.29},
                                reference, 0.05)["shadow_status"], "blocked_conservative_edge")
        retained = screen(full, {"home_win": 0.49, "draw": 0.22, "away_win": 0.29}, reference, 0.05)
        self.assertEqual(retained["shadow_status"], "retained")
        self.assertAlmostEqual(retained["conservative_raw_edge"], 0.06)

    def test_agreement_alone_is_not_a_position(self):
        probabilities = {"home_win": 0.52, "draw": 0.19, "away_win": 0.29}
        self.assertEqual(screen(probabilities, probabilities, None, 0.05)["shadow_status"],
                         "not_a_reference_candidate")
        with self.assertRaises(ValueError):
            stamp("2026-12-03T20:00:00")
