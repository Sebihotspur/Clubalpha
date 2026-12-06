from copy import deepcopy
import unittest

from scripts.collect_contextual_results import _public_match_url, _verified_public_fixture


class PublicFotMobMatchTests(unittest.TestCase):
    def setUp(self):
        self.predictions = {123: {"fixture": {
            "match_id": 123, "kickoff_utc": "2026-12-01T20:00:00Z",
            "home_team_id": 11, "away_team_id": 22,
        }}}
        self.page = {
            "general": {"matchId": "123", "leagueId": 47, "finished": True,
                        "homeTeam": {"id": 11}, "awayTeam": {"id": 22}},
            "header": {"status": {"utcTime": "2026-12-01T20:00:00.000Z", "finished": True}},
        }

    def test_public_fallback_requires_exact_frozen_fixture(self):
        self.assertTrue(_verified_public_fixture(self.page, self.predictions, 47)["finished"])
        swapped = deepcopy(self.page)
        swapped["general"]["awayTeam"]["id"] = 11
        for mismatched in (swapped, {**self.page, "general": {**self.page["general"], "leagueId": 42}}):
            with self.subTest(page=mismatched), self.assertRaises(ValueError):
                _verified_public_fixture(mismatched, self.predictions, 47)
        with self.assertRaisesRegex(ValueError, "not in the frozen slate"):
            _verified_public_fixture(self.page, {}, 47)

    def test_awarded_game_is_not_a_completed_match_in_this_fallback(self):
        self.page["header"]["status"]["awarded"] = True
        self.assertFalse(_verified_public_fixture(self.page, self.predictions, 47)["finished"])

    def test_verified_delay_keeps_the_frozen_kickoff(self):
        self.page["header"]["status"]["utcTime"] = "2026-12-01T21:35:00Z"
        delay = (123, "2026-12-01T21:35:00Z", "https://www.premierleague.com/en/news/example")
        with self.assertRaisesRegex(ValueError, "does not match the frozen fixture"):
            _verified_public_fixture(self.page, self.predictions, 47)
        fixture = _verified_public_fixture(
            self.page, self.predictions, 47, verified_delay=delay,
            frozen_at_utc="2026-11-29T17:00:00Z",
        )
        self.assertTrue(fixture["finished"])
        self.assertEqual(fixture["kickoff_utc"], "2026-12-01T20:00:00Z")
        self.assertEqual(fixture["actual_kickoff_utc"], "2026-12-01T21:35:00+00:00")
        self.assertEqual(fixture["kickoff_change_source_url"], delay[2])

    def test_verified_delay_does_not_relax_identity_or_chronology(self):
        self.page["header"]["status"]["utcTime"] = "2026-12-01T21:35:00Z"
        url = "https://www.premierleague.com/en/news/example"
        for revised, frozen_at in (
            ("2026-12-01T21:36:00Z", "2026-11-29T17:00:00Z"),
            ("2026-12-01T21:35:00Z", "2026-12-01T20:05:00Z"),
        ):
            with self.subTest(revised=revised, frozen_at=frozen_at), self.assertRaises(ValueError):
                _verified_public_fixture(
                    self.page, self.predictions, 47, verified_delay=(123, revised, url),
                    frozen_at_utc=frozen_at,
                )
        with self.assertRaisesRegex(ValueError, "does not match the frozen fixture"):
            _verified_public_fixture(
                self.page, self.predictions, 42,
                verified_delay=(123, "2026-12-01T21:35:00Z", url),
                frozen_at_utc="2026-11-29T17:00:00Z",
            )

    def test_public_fallback_restricts_urls_to_fotmob_match_pages(self):
        self.assertTrue(_public_match_url("https://www.fotmob.com/matches/coventry-vs-ipswich/2uof5c"))
        self.assertFalse(_public_match_url("https://www.fotmob.com.evil.example/matches/a"))
        self.assertFalse(_public_match_url("https://www.fotmob.com/api/data/leagues"))
