import unittest

from scripts.pull_ucl_market_observation import (
    executable, kalshi_markets, parse_time, poly_markets,
)


class UclMarketObservationTests(unittest.TestCase):
    def setUp(self):
        self.fixture = {
            "home_team": "Bayern München", "away_team": "Slavia Prague",
            "kickoff_utc": "2026-12-08T20:00:00Z",
        }
        self.regulation = (
            "Champions League: 90 minutes plus stoppage time, excluding extra time."
        )

    def test_poly_only_accepts_exact_kickoff_including_short_utc_offset(self):
        self.assertEqual(
            parse_time("2026-12-08 20:00:00+00"), parse_time(self.fixture["kickoff_utc"]),
        )
        with self.assertRaises(ValueError):
            parse_time("2026-12-08T20:00:00")
        home = {
            "question": "Will FC Bayern München win on 2026-12-08?",
            "slug": "moneyline", "sportsMarketType": "moneyline",
            "description": self.regulation, "gameStartTime": "2026-12-08 20:00:00+00",
            "active": True, "closed": False, "acceptingOrders": True,
            "outcomes": ["Yes", "No"], "clobTokenIds": ["1", "2"],
        }
        total = {
            **home, "sportsMarketType": "totals", "slug": "ou25", "line": 2.5,
            "outcomes": ["Over", "Under"], "clobTokenIds": ["3", "4"],
        }
        original = {
            "startTime": self.fixture["kickoff_utc"], "title": "FC Bayern München vs. SK Slavia Praha",
            "slug": "game", "markets": [home, {**home, "gameStartTime": "2026-12-08T16:00:00Z"}],
        }
        more = {"slug": "game-more-markets", "markets": [total, {**total, "line": 3.5}]}
        self.assertEqual(poly_markets([original, more], self.fixture), {
            "home_win": ("moneyline", "1"), "over_2_5": ("ou25", "3"), "under_2_5": ("ou25", "4"),
        })

    def test_kalshi_matches_win_and_draw_regulation_rules_and_date(self):
        def market(title, rule_head, ticker="KXUCLGAME-26DEC08BMUSLA", day=8):
            return {
                "title": title, "event_ticker": ticker, "status": "active",
                "rules_primary": f"If {rule_head} Bayern Munich vs Slavia Prague professional "
                                 f"Champions League soccer game originally scheduled for Dec {day}, 2026 "
                                 "after 90 minutes plus stoppage time, then it resolves to Yes.",
            }
        home = market("Bayern Munich wins", "Bayern Munich wins the")
        away = market("Slavia Prague wins", "Slavia Prague wins the")
        draw = market("Tie is the result", "Tie is the result of the")
        wrong = market("Bayern Munich wins", "Bayern Munich wins the", "KXUCLGAME-26DEC09BMUSLA", day=9)
        self.assertEqual(kalshi_markets([home, away, draw, wrong], self.fixture), {
            "home_win": home, "away_win": away, "draw": draw,
        })

    def test_a_displayed_price_is_not_a_quote_without_executable_depth(self):
        book = {"best_bid": 0.52, "best_ask": 0.53, "top_ask_shares": 25}
        self.assertTrue(executable(book, "top_ask_shares"))
        self.assertFalse(executable({**book, "top_ask_shares": 0}, "top_ask_shares"))
        self.assertFalse(executable({**book, "best_bid": None}, "top_ask_shares"))
        self.assertFalse(executable({**book, "best_bid": 0.54}, "top_ask_shares"))
