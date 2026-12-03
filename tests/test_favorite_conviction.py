import unittest
from copy import deepcopy

from research.favorite_conviction import football_case, freeze_entry, freeze_thesis, settle_packets, stamp


class FavoriteConvictionTests(unittest.TestCase):
    def setUp(self):
        self.thesis_at = stamp("2026-12-05T19:40:00Z")
        self.freeze = stamp("2026-12-05T19:55:00Z")
        self.fixture = {
            "match_id": 100, "home_team": "Home", "away_team": "Away",
            "kickoff_utc": "2026-12-05T20:00:00Z",
        }
        self.probs = {"home_win": 0.845, "draw": 0.105, "away_win": 0.05}
        self.forecast = {
            "generated_at_utc": "2026-12-04T20:00:00Z",
            "summary": {"capital_deployment_ready": False},
            "fixtures": [{**self.fixture, "calibrated_probabilities": self.probs}],
        }
        quote = {
            **self.fixture, "settlement_scope": "regulation_1x2",
            "captured_at_utc": "2026-12-05T19:54:00Z",
            "market_id": "synthetic-test",
            "source_url": "https://kalshi.com/markets/test",
            "minimum_order_contracts": 5,
            "outcomes": {
                "home_win": {"bid": 0.84, "ask": 0.85, "ask_contracts": 100},
                "draw": {"bid": 0.10, "ask": 0.11, "ask_contracts": 50},
                "away_win": {"bid": 0.04, "ask": 0.06, "ask_contracts": 50},
            },
            "favorite_taker_fee": {"outcome": "home_win", "contracts": 10,
                                    "ask": 0.85, "usd": 0.10,
                                    "source_url": "https://kalshi.com/fee-schedule"},
        }
        poly = deepcopy(quote)
        poly["source_url"] = "https://polymarket.com/event/test"
        poly["favorite_taker_fee"].update({
            "usd": 0.15, "source_url": "https://docs.polymarket.com/trading/fees",
        })
        self.review = {
            "match_id": 100, "decision": "pick",
            "reason": "Top striker and midfield available against a rotated away defense",
            "pass_if": "Starting striker missing or fee-inclusive price outside the band",
            "football_evidence": [
                {"factor": "lineup", "observation": "First-choice striker is in the actual XI",
                 "source_url": "https://www.fotmob.com/matches/test"},
                {"factor": "matchup", "observation": "Home wide players face a rotated away defense",
                 "source_url": "https://www.premierleague.com/fixtures"},
            ],
            "lineup": {
                **self.fixture, "confirmed_at_utc": "2026-12-05T19:00:00Z",
                "source_url": "https://www.fotmob.com/matches/test",
                "home_starter_ids": list(range(1, 12)), "away_starter_ids": list(range(12, 23)),
            },
        }
        self.quotes = {"kalshi": quote, "polymarket": poly}
        self.thesis = freeze_thesis(self.forecast, [self.review], self.thesis_at)

    def priced(self, quotes):
        return freeze_entry(self.thesis, [{"match_id": 100, "quotes": quotes}], self.freeze)

    def test_paper_case_can_qualify_without_positive_price_edge_or_two_venues(self):
        pick = self.priced({"kalshi": self.quotes["kalshi"]})["fixtures"][0]
        self.assertEqual(pick["status"], "eligible")
        self.assertEqual(pick["execution"]["venue"], "kalshi")
        self.assertEqual(pick["execution"]["all_in_cost_usd"], 8.60)
        self.assertLess(pick["model_probability"], pick["execution"]["ask"])

    def test_market_disagreement_is_logged_but_does_not_veto_the_case(self):
        quotes = deepcopy(self.quotes)
        quotes["polymarket"]["outcomes"]["draw"] = {"bid": 0.24, "ask": 0.25, "ask_contracts": 50}
        priced = self.priced(quotes)["fixtures"][0]
        self.assertLess(priced["no_vig_probability"]["polymarket"], 0.78)
        self.assertEqual(priced["status"], "eligible")
        self.assertEqual(priced["model_probability"], self.probs["home_win"])
        self.assertEqual(priced["decision"], "pick")

    def test_thesis_cannot_receive_prices_or_skip_football_proof(self):
        review = deepcopy(self.review)
        with self.assertRaisesRegex(ValueError, "must not include quote inputs"):
            football_case(self.fixture, self.probs, {**review, "quotes": self.quotes}, self.thesis_at)
        review["football_evidence"].pop()
        with self.assertRaisesRegex(ValueError, "two different football factors"):
            football_case(self.fixture, self.probs, review, self.thesis_at)
        review = deepcopy(self.review)
        with self.assertRaisesRegex(ValueError, "backfill"):
            football_case(self.fixture, self.probs, review, stamp(self.fixture["kickoff_utc"]))
        with self.assertRaisesRegex(ValueError, "not a heavy team favorite"):
            football_case(self.fixture, {"home_win": 0.69, "draw": 0.2, "away_win": 0.11},
                          review, self.thesis_at)

    def test_quote_before_thesis_or_wrong_fixture_cannot_be_used(self):
        quotes = deepcopy(self.quotes)
        quotes["kalshi"]["captured_at_utc"] = "2026-12-05T19:39:59Z"
        quotes["polymarket"]["away_team"] = "Wrong"
        priced = self.priced(quotes)["fixtures"][0]
        self.assertEqual(priced["status"], "not_comparable")
        self.assertIn("must follow the frozen football thesis", priced["quote_rejections"]["kalshi"])
        self.assertIn("does not match the fixture", priced["quote_rejections"]["polymarket"])

    def test_disagreeing_price_can_fail_execution_but_does_not_change_thesis(self):
        quote = deepcopy(self.quotes["kalshi"])
        quote["outcomes"]["home_win"].update({"bid": 0.90, "ask": 0.91})
        quote["favorite_taker_fee"]["ask"] = 0.91
        priced = self.priced({"kalshi": quote})["fixtures"][0]
        self.assertEqual(priced["status"], "not_comparable")
        self.assertEqual(priced["model_probability"], self.probs["home_win"])
        self.assertIn("price exceeds our football-based limit", priced["quote_rejections"]["kalshi"])

    def test_no_imputed_fees_or_inadequate_fill(self):
        quotes = deepcopy(self.quotes)
        quotes["polymarket"].pop("favorite_taker_fee")
        quotes["kalshi"]["outcomes"]["home_win"]["ask_contracts"] = 9
        priced = self.priced(quotes)["fixtures"][0]
        self.assertIn("no executable, fee-verified offer", priced["ineligible_reason"])

    def test_settlement_keeps_picks_and_similar_priced_passes_separate(self):
        packet = self.priced(self.quotes)
        pick = packet["fixtures"][0]
        packet["fixtures"].append({**pick, "match_id": 101, "decision": "pass"})
        result = {
            **self.fixture, "recorded_at_utc": "2026-12-05T22:00:00Z",
            "final_home_goals": 1, "final_away_goals": 0, "outcome": "home_win",
        }
        unsettled = settle_packets([packet], {})
        self.assertEqual(unsettled["pending_picks"], 1)
        score = settle_packets([packet], {
            100: result, 101: {**result, "match_id": 101, "final_home_goals": 0, "outcome": "draw"},
        })
        group, = score["comparison"]
        self.assertEqual(group["picks"]["net_pnl_usd"], 1.40)
        self.assertEqual(group["passed_favorites"]["net_pnl_usd"], -8.60)
        self.assertEqual(group["blind_back_all"]["net_pnl_usd"], -7.20)
        self.assertEqual(score["experiment_picks"]["wins"], 1)
        with self.assertRaisesRegex(ValueError, "duplicate"):
            settle_packets([packet, packet], {})
