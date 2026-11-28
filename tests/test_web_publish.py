import unittest

from web.scripts.publish_if_changed import material_data


class WebPublishTests(unittest.TestCase):
    def test_new_capture_without_new_results_does_not_trigger_a_deploy(self):
        before = {"ucl": {"captured_at_utc": "first", "fixtures": [{"score": None}]}}
        later = {"ucl": {**before["ucl"], "captured_at_utc": "second"}}
        self.assertEqual(material_data("dashboard", before), material_data("dashboard", later))
        self.assertEqual(before["ucl"]["captured_at_utc"], "first")

    def test_settled_score_or_market_record_changes_are_material(self):
        self.assertNotEqual(
            material_data("dashboard", {"ucl": {"fixtures": [{"score": None}]}}),
            material_data("dashboard", {"ucl": {"fixtures": [{"score": "3–2"}]}}),
        )
        self.assertNotEqual(
            material_data("dashboard", {"ucl": {}, "paper": {"standardized_bankroll": 94000}}),
            material_data("dashboard", {"ucl": {}, "paper": {"standardized_bankroll": 95000}}),
        )
