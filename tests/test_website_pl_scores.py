import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from web.scripts.dashboard_data import append_website_scores, fixture_slates, timestamp


ROOT = Path(__file__).resolve().parents[1]


class WebsiteScoreTests(unittest.TestCase):
    def test_nine_finals_score_the_existing_mw15_forecasts(self):
        slate = next(s for s in fixture_slates(ROOT / "artifacts") if s["round"] == 15)
        self.assertEqual(len(slate["fixtures"]), 10)
        weekend = [row for row in slate["fixtures"] if row["match_id"] != 5795560]
        self.assertTrue(all(row["score"] is not None for row in weekend))
        self.assertEqual(sum(row["side_leader"] == row["actual_side"] for row in weekend), 5)
        self.assertEqual(sum((row["over_probability"] >= .5) == row["actual_over"] for row in weekend), 8)

    def test_duplicate_identity_and_conflicting_result_fail_closed(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            folder = root / "pl_website_scores"
            folder.mkdir()
            row = {
                "match_id": 1, "home_team": "A", "away_team": "B",
                "kickoff_utc": "2026-12-14T20:00:00Z", "status": "final", "score": [2, 1],
            }
            packet = {
                "version": "clubalpha_pl_website_scores_v1", "competition": "Premier League",
                "source_url": "https://www.premierleague.com/en/matches", "round": 15,
                "observed_at_utc": "2026-12-14T22:00:00Z", "fixtures": [row, row],
            }
            path = folder / "test.json"
            slates = {15: {1: (timestamp("2026-12-14T19:00:00Z"), row.copy(), False)}}
            path.write_text(json.dumps(packet), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "duplicate or unmatched"):
                append_website_scores(root, slates, {})
            packet["fixtures"] = [row]
            path.write_text(json.dumps(packet), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "conflicting official scores"):
                append_website_scores(root, slates, {1: {"final_home_goals": 1, "final_away_goals": 1}})
            row["away_team"] = "C"
            path.write_text(json.dumps(packet), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "does not join"):
                append_website_scores(root, slates, {})
