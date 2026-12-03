#!/usr/bin/env python3
"""Freeze and score the separate, forward-only Favorite Conviction experiment."""

import argparse
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from hashlib import sha256
import json
from pathlib import Path
from urllib.parse import urlsplit

VERSION = "clubalpha_favorite_conviction_v1"
SIDES = ("home_win", "draw", "away_win")
VENUES = {"kalshi": ("kalshi.com",), "polymarket": ("polymarket.com",)}
RULES = {
    "contracts_per_pick": 10,
    "minimum_favorite_probability": 0.70,
    "maximum_probability_disagreement": 0.03,
    "maximum_all_in_price_premium": 0.03,
    "maximum_favorite_spread": 0.03,
    "maximum_quote_age_minutes": 15,
    "maximum_lineup_age_minutes": 120,
    "requires_positive_estimated_edge": False,
    "real_capital_authorized": False,
}


def stamp(value):
    parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if parsed.utcoffset() is None:
        raise ValueError("timestamps must include a timezone")
    return parsed


def number(value):
    value = Decimal(str(value))
    if not value.is_finite():
        raise ValueError("invalid numeric input")
    return value


def public_url(value, venue=None):
    url = urlsplit(value)
    host = url.hostname or ""
    if url.scheme != "https" or not host or url.username or url.password:
        raise ValueError("evidence must reference a public HTTPS URL")
    if venue and not any(host == base or host.endswith("." + base) for base in VENUES[venue]):
        raise ValueError(f"evidence URL does not belong to {venue}")
    return value


def frozen_fixtures(doc):
    if "upcoming" in doc:
        if doc.get("competition") != "Champions League" or doc["integrity"]["capital_deployment_ready"]:
            raise ValueError("expected a research-only UCL forecast")
        return "Champions League", doc["upcoming"]["predictions"], "probabilities"
    if doc["summary"]["capital_deployment_ready"]:
        raise ValueError("expected a research-only PL forecast")
    return "Premier League", doc["fixtures"], "calibrated_probabilities"


def quote_evidence(venue, quote, fixture, confirmed, freeze, kickoff):
    captured = stamp(quote["captured_at_utc"])
    if any(quote[key] != fixture[key] for key in ("match_id", "home_team", "away_team")):
        raise ValueError("quote does not match the fixture")
    if stamp(quote["kickoff_utc"]) != kickoff or quote["settlement_scope"] != "regulation_1x2":
        raise ValueError("quote kickoff or payout terms do not match regulation 1X2")
    public_url(quote["source_url"], venue)
    if not str(quote["market_id"]).strip():
        raise ValueError("missing venue market ID")
    if not (confirmed <= captured <= freeze < kickoff):
        raise ValueError("quotes must follow lineup confirmation and precede kickoff")
    if freeze - captured > timedelta(minutes=RULES["maximum_quote_age_minutes"]):
        raise ValueError("stale quote")
    books = quote["outcomes"]
    if set(books) != set(SIDES):
        raise ValueError("complete three-outcome books are required")
    midpoints = {}
    for side, book in books.items():
        bid, ask = number(book["bid"]), number(book["ask"])
        if not (0 < bid <= ask < 1):
            raise ValueError("missing, crossed or invalid two-sided book")
        midpoints[side] = (bid + ask) / 2
    total = sum(midpoints.values())
    return {key: value / total for key, value in midpoints.items()}


def assess(fixture, probabilities, review, freeze):
    kickoff = stamp(fixture["kickoff_utc"])
    if kickoff <= freeze:
        raise ValueError("refusing to backfill after kickoff")
    decision = review["decision"]
    reason = review["reason"].strip()
    if decision not in ("pick", "pass") or not reason:
        raise ValueError("record a pre-kickoff pick or pass with a reason")
    if decision == "pick" and not review.get("pass_if", "").strip():
        raise ValueError("a pick needs an explicit reason to pass if conditions change")
    output = {
        **{key: fixture[key] for key in ("match_id", "kickoff_utc", "home_team", "away_team")},
        "decision": decision, "reason": reason, "pass_if": review.get("pass_if"),
        "evidence": {"lineup": review.get("lineup"), "quotes": review.get("quotes")},
        "favorite": None, "execution": None, "status": "not_comparable",
    }

    def ineligible(reason):
        if decision == "pick":
            raise ValueError(f"paper pick refused: {reason}")
        return {**output, "ineligible_reason": reason}

    lineup = review.get("lineup")
    quotes = review.get("quotes") or {}
    if not lineup or set(quotes) != set(VENUES):
        return ineligible("missing confirmed lineups or one of the two venues")
    public_url(lineup["source_url"])
    if any(lineup[key] != fixture[key] for key in ("match_id", "home_team", "away_team")):
        raise ValueError("lineups do not match the fixture")
    confirmed = stamp(lineup["confirmed_at_utc"])
    if not (timedelta(0) <= freeze - confirmed
            <= timedelta(minutes=RULES["maximum_lineup_age_minutes"])):
        raise ValueError("lineup confirmation is stale or in the future")
    home, away = (lineup[key] for key in ("home_starter_ids", "away_starter_ids"))
    if not (len(home) == len(away) == len(set(home)) == len(set(away)) == 11
            and not set(home) & set(away)):
        raise ValueError("both confirmed starting elevens are required")

    model = {side: number(probabilities[side]) for side in SIDES}
    if any(not 0 < value < 1 for value in model.values()) or abs(sum(model.values()) - 1) > Decimal("0.0001"):
        raise ValueError("invalid frozen model probabilities")
    market = {v: quote_evidence(v, q, fixture, confirmed, freeze, kickoff) for v, q in quotes.items()}
    favorite = max(SIDES, key=model.get)
    values = [model[favorite], *(p[favorite] for p in market.values())]
    output.update({
        "favorite": favorite, "model_probability": float(values[0]),
        "no_vig_probability": {v: float(p[favorite]) for v, p in market.items()},
    })
    if favorite == "draw" or min(values) < number(RULES["minimum_favorite_probability"]):
        return ineligible("not a heavy team favorite on the model and both venues")
    if max(values) - min(values) > number(RULES["maximum_probability_disagreement"]):
        return ineligible("model and market probabilities disagree")

    offers = []
    contracts = RULES["contracts_per_pick"]
    for venue, quote in quotes.items():
        book = quote["outcomes"][favorite]
        ask, bid = (number(book[key]) for key in ("ask", "bid"))
        if (ask - bid > number(RULES["maximum_favorite_spread"])
                or number(book["ask_contracts"]) < contracts
                or number(quote["minimum_order_contracts"]) > contracts):
            continue
        fees = quote.get("favorite_taker_fee")
        if fees is None:
            continue
        public_url(fees["source_url"], venue)
        fee = number(fees["usd"])
        if fees["outcome"] != favorite or fees["contracts"] != contracts or number(fees["ask"]) != ask or fee < 0:
            raise ValueError("fee evidence must match the exact entry and contract count")
        all_in = contracts * ask + fee
        if all_in < contracts and all_in / contracts <= min(values) + number(RULES["maximum_all_in_price_premium"]):
            offers.append((all_in, venue, ask, fee))
    if not offers:
        return ineligible("no executable, fee-verified offer inside the fair-price band")
    cost, venue, ask, fee = min(offers)
    return {**output, "status": "eligible", "execution": {
        "venue": venue, "contracts": contracts, "ask": float(ask),
        "fees_usd": float(fee), "all_in_cost_usd": float(cost),
        "all_in_cost_per_contract": float(cost / contracts),
        "price_band": f"{int(cost / contracts * 10) * 10}–{int(cost / contracts * 10) * 10 + 9}¢",
    }}


def freeze_packet(forecast, reviews, frozen_at):
    competition, fixtures, key = frozen_fixtures(forecast)
    issued = stamp(forecast["generated_at_utc"])
    if issued > frozen_at:
        raise ValueError("forecast timestamp is in the future")
    indexed = {row["match_id"]: row for row in fixtures}
    visited = set()
    output = []
    for review in reviews:
        mid = review["match_id"]
        if mid not in indexed or mid in visited:
            raise ValueError("review must match one unique frozen fixture")
        visited.add(mid)
        fixture = indexed[mid]
        output.append(assess(fixture, fixture[key], review, frozen_at))
    if not output:
        raise ValueError("no reviewed fixtures")
    return {"version": VERSION, "competition": competition, "frozen_at_utc": frozen_at.isoformat(),
            "rules": RULES, "fixtures": output}


def settle_packets(packets, results):
    cohorts = defaultdict(lambda: {"pick": [], "pass": []})
    rows, seen = [], set()
    for packet in packets:
        if packet["version"] != VERSION or packet["rules"] != RULES:
            raise ValueError("incompatible experiment protocol")
        for row in packet["fixtures"]:
            mid = row["match_id"]
            kickoff = stamp(row["kickoff_utc"])
            if mid in seen or stamp(packet["frozen_at_utc"]) >= kickoff:
                raise ValueError("duplicate or post-kickoff review in experiment archive")
            seen.add(mid)
            if row["status"] != "eligible":
                continue
            result = results.get(mid)
            execution = row["execution"]
            settled = {**row, "competition": packet["competition"], "won": None, "net_pnl_usd": None}
            if result:
                if (stamp(result["kickoff_utc"]) != kickoff or stamp(result["recorded_at_utc"]) <= kickoff
                        or any(result[key] != row[key] for key in ("home_team", "away_team"))):
                    raise ValueError("result does not match the frozen fixture")
                home, away = result["final_home_goals"], result["final_away_goals"]
                if any(type(value) is not int or value < 0 for value in (home, away)):
                    raise ValueError("expected a verified final score")
                outcome = "home_win" if home > away else "away_win" if away > home else "draw"
                if result["outcome"] != outcome:
                    raise ValueError("result outcome and score disagree")
                won = outcome == row["favorite"]
                settled.update({"won": won, "score": [home, away],
                                "net_pnl_usd": float(execution["contracts"] * won - number(execution["all_in_cost_usd"]))})
                cohorts[(packet["competition"], execution["price_band"])][row["decision"]].append(settled)
            rows.append(settled)

    def summarize(items):
        pnl = sum(number(item["net_pnl_usd"]) for item in items)
        cost = sum(number(item["execution"]["all_in_cost_usd"]) for item in items)
        return {"settled": len(items), "wins": sum(item["won"] for item in items),
                "all_in_staked_usd": float(cost), "net_pnl_usd": float(pnl),
                "net_roi": float(pnl / cost) if cost else None}

    comparison = [{"competition": key[0], "price_band": key[1],
                   "picks": summarize(group["pick"]), "passed_favorites": summarize(group["pass"]),
                   "blind_back_all": summarize(group["pick"] + group["pass"])}
                  for key, group in sorted(cohorts.items())]
    return {"version": VERSION, "fixtures": rows, "comparison": comparison,
            "experiment_picks": summarize([r for r in rows if r["decision"] == "pick" and r["won"] is not None]),
            "pending_picks": sum(r["decision"] == "pick" and r["won"] is None for r in rows)}


def read(path):
    return json.loads(path.read_bytes())


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    screen = commands.add_parser("screen")
    screen.add_argument("--forecast", type=Path, required=True)
    freeze = commands.add_parser("freeze")
    freeze.add_argument("--forecast", type=Path, required=True)
    freeze.add_argument("--reviews", type=Path, required=True)
    settle = commands.add_parser("settle")
    settle.add_argument("--packet", type=Path, action="append", required=True)
    settle.add_argument("--results", type=Path, action="append", required=True)
    for sub in (freeze, settle):
        sub.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.command == "screen":
        doc = read(args.forecast)
        now = datetime.now(timezone.utc)
        if stamp(doc["generated_at_utc"]) > now:
            raise ValueError("forecast timestamp is in the future")
        competition, fixtures, key = frozen_fixtures(doc)
        rows = [
            {"match_id": row["match_id"], "fixture": f"{row['home_team']} vs {row['away_team']}",
             "kickoff_utc": row["kickoff_utc"], "model_probability": max(row[key][s] for s in ("home_win", "away_win"))}
            for row in fixtures if stamp(row["kickoff_utc"]) > now
            and max(row[key][s] for s in ("home_win", "away_win")) >= RULES["minimum_favorite_probability"]
        ]
        print(json.dumps({"status": "model_screen_only_no_positions", "competition": competition,
                          "candidates": rows}, indent=2))
        return
    if args.command == "freeze":
        forecast_raw = args.forecast.read_bytes()
        reviews_raw = args.reviews.read_bytes()
        as_of = datetime.now(timezone.utc)
        payload = freeze_packet(json.loads(forecast_raw), json.loads(reviews_raw), as_of)
        payload["forecast_sha256"] = sha256(forecast_raw).hexdigest()
        payload["reviews_sha256"] = sha256(reviews_raw).hexdigest()
    else:
        results = {}
        hashes = {}
        for path in args.results:
            raw = path.read_bytes()
            hashes[str(path)] = sha256(raw).hexdigest()
            for row in (json.loads(line) for line in raw.splitlines() if line.strip()):
                if row["match_id"] in results:
                    raise ValueError("supply one verified result per fixture")
                results[row["match_id"]] = row
        frozen = [path.read_bytes() for path in args.packet]
        payload = settle_packets([json.loads(raw) for raw in frozen], results)
        payload["input_sha256"] = {**hashes, **{
            str(path): sha256(raw).hexdigest() for path, raw in zip(args.packet, frozen)
        }}
    if args.output.suffix != ".json" or "favorite_conviction" not in args.output.resolve().parts:
        raise ValueError("use a new JSON output under the separate favorite_conviction directory")
    if args.command == "freeze" and any(
        stamp(row["kickoff_utc"]) <= datetime.now(timezone.utc) for row in payload["fixtures"]
    ):
        raise ValueError("kickoff passed before the packet could be written")
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open("x", encoding="utf-8") as out:
        out.write(json.dumps(payload, indent=2, ensure_ascii=False) + "\n")
    print(f"{args.command}: {len(payload['fixtures'])} experiment rows saved")


if __name__ == "__main__":
    main()
