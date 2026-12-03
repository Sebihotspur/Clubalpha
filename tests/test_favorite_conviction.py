import unittest
from copy import deepcopy

from research.favorite_conviction import assess, freeze_packet, settle_packets, stamp


class FavoriteConvictionTests(unittest.TestCase):
    def setUp(self):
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
            "lineup": {
                **self.fixture, "confirmed_at_utc": "2026-12-05T19:00:00Z",
                "source_url": "https://www.fotmob.com/matches/test",
                "home_starter_ids": list(range(1, 12)), "away_starter_ids": list(range(12, 23)),
            },
            "quotes": {"kalshi": quote, "polymarket": poly},
        }

    def test_market_agreement_can_qualify_without_positive_price_edge(self):
        pick = freeze_packet(self.forecast, [self.review], self.freeze)["fixtures"][0]
        self.assertEqual(pick["status"], "eligible")
        self.assertEqual(pick["execution"]["venue"], "kalshi")
        self.assertEqual(pick["execution"]["all_in_cost_usd"], 8.60)
        self.assertLess(pick["model_probability"], pick["execution"]["ask"])

    def test_missing_stale_or_mismatched_evidence_fails_closed(self):
        review = deepcopy(self.review)
        review["quotes"].pop("polymarket")
        with self.assertRaisesRegex(ValueError, "paper pick refused"):
            assess(self.fixture, self.probs, review, self.freeze)
        review["decision"] = "pass"
        self.assertEqual(assess(self.fixture, self.probs, review, self.freeze)["status"], "not_comparable")
        review = deepcopy(self.review)
        review["quotes"]["kalshi"]["captured_at_utc"] = "2026-12-05T19:10:00Z"
        with self.assertRaisesRegex(ValueError, "stale quote"):
            assess(self.fixture, self.probs, review, self.freeze)
        review = deepcopy(self.review)
        review["quotes"]["kalshi"]["away_team"] = "Wrong"
        with self.assertRaisesRegex(ValueError, "quote does not match"):
            assess(self.fixture, self.probs, review, self.freeze)
        with self.assertRaisesRegex(ValueError, "backfill"):
            assess(self.fixture, self.probs, self.review, stamp(self.fixture["kickoff_utc"]))
        with self.assertRaisesRegex(ValueError, "not a heavy team favorite"):
            assess(self.fixture, {"home_win": 0.69, "draw": 0.2, "away_win": 0.11},
                   self.review, self.freeze)

    def test_no_imputed_fees_or_inadequate_fill(self):
        review = deepcopy(self.review)
        review["quotes"]["polymarket"].pop("favorite_taker_fee")
        review["quotes"]["kalshi"]["outcomes"]["home_win"]["ask_contracts"] = 9
        with self.assertRaisesRegex(ValueError, "no executable, fee-verified offer"):
            assess(self.fixture, self.probs, review, self.freeze)

    def test_settlement_keeps_picks_and_similar_priced_passes_separate(self):
        packet = freeze_packet(self.forecast, [self.review], self.freeze)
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
