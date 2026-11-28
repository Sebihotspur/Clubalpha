import unittest
from datetime import datetime, timezone

from research.build_ucl_alpha_cycle_v1 import raw_ucl_forecast, validate_freeze


class UclAlphaCycleTests(unittest.TestCase):
    def test_cycle_only_freezes_with_prior_reviews_and_future_fixtures(self):
        cutoff = datetime(2026, 12, 8, 17, 44, tzinfo=timezone.utc)
        predictions = [{"match_id": 42, "kickoff_utc": "2026-12-08T17:45:00Z"}]
        prior = [{"matchday": 5, "generated_at_utc": "2026-11-27T15:00:00Z"}]
        validate_freeze(6, predictions, prior, cutoff)
        with self.assertRaisesRegex(ValueError, "post-kickoff forecast"):
            validate_freeze(6, predictions, prior, cutoff.replace(minute=45))
        with self.assertRaisesRegex(ValueError, "reviews must precede"):
            validate_freeze(5, predictions, prior, cutoff)
        with self.assertRaisesRegex(ValueError, "reviews must precede"):
            validate_freeze(
                6, predictions,
                [{"matchday": 5, "generated_at_utc": "2026-12-09T00:00:00Z"}],
                cutoff,
            )

    def test_raw_forecast_is_explicitly_uncalibrated(self):
        contextual = {
            "fixture": {"match_id": 1},
            "contextual": {
                "predicted_xg": {"home": 1.4, "away": 1.2, "total": 2.6},
                "probabilities": {
                    "home_win": 0.39,
                    "draw": 0.36,
                    "away_win": 0.25,
                    "over": {"2.5": 0.51},
                    "under": {"2.5": 0.49},
                },
            },
        }
        config = {
            "draw": {
                "draw_zone_max_probability_gap": 0.04,
                "draw_zone_max_side_probability": 0.5,
            }
        }
        result = raw_ucl_forecast(contextual, config)
        self.assertTrue(result["calibration_read"]["draw_zone"])
        self.assertFalse(
            result["calibration_read"]["ucl_specific_calibration_applied"]
        )
        self.assertEqual(
            result["probabilities"], contextual["contextual"]["probabilities"]
        )


if __name__ == "__main__":
    unittest.main()
