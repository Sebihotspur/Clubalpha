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

VERSION = "clubalpha_favorite_conviction_v2_football_first"
SIDES = ("home_win", "draw", "away_win")
VENUES = {"kalshi": ("kalshi.com",), "polymarket": ("polymarket.com",)}
FOOTBALL_FACTORS = {"form", "matchup", "lineup", "availability", "rest"}
RULES = {
    "contracts_per_pick": 10,
    "minimum_favorite_probability": 0.70,
    "maximum_all_in_price_premium": 0.03,
    "maximum_favorite_spread": 0.03,
    "maximum_quote_age_minutes": 15,
    "maximum_lineup_age_minutes": 120,
    "requires_positive_estimated_edge": False,
    "market_agreement_required": False,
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


def quote_evidence(venue, quote, fixture, thesis_at, freeze, kickoff):
    captured = stamp(quote["captured_at_utc"])
    if any(quote[key] != fixture[key] for key in ("match_id", "home_team", "away_team")):
        raise ValueError("quote does not match the fixture")
    if stamp(quote["kickoff_utc"]) != kickoff or quote["settlement_scope"] != "regulation_1x2":
        raise ValueError("quote kickoff or payout terms do not match regulation 1X2")
    public_url(quote["source_url"], venue)
    if not str(quote["market_id"]).strip():
        raise ValueError("missing venue market ID")
    if not (thesis_at < captured <= freeze < kickoff):
        raise ValueError("quotes must follow the frozen football thesis and precede kickoff")
    if freeze - captured > timedelta(minutes=RULES["maximum_quote_age_minutes"]):
        raise ValueError("stale quote")
    books = quote["outcomes"]
    if fixture["favorite"] not in books or not set(books) <= set(SIDES):
        raise ValueError("missing favorite book or unknown outcome")
    midpoints = {}
    for side, book in books.items():
        bid, ask = number(book["bid"]), number(book["ask"])
        if not (0 < bid <= ask < 1):
            raise ValueError("missing, crossed or invalid two-sided book")
        midpoints[side] = (bid + ask) / 2
    # Incomplete books can still show an executable ask, but not a no-vig probability.
    if set(midpoints) == set(SIDES):
        return float(midpoints[fixture["favorite"]] / sum(midpoints.values()))
    return None


def football_case(fixture, probabilities, review, freeze):
    kickoff = stamp(fixture["kickoff_utc"])
    if kickoff <= freeze:
        raise ValueError("refusing to backfill after kickoff")
    decision = review["decision"]
    reason = review["reason"].strip()
    if decision not in ("pick", "pass") or not reason:
        raise ValueError("record a pre-kickoff pick or pass with a reason")
    if decision == "pick" and not review.get("pass_if", "").strip():
        raise ValueError("a pick needs an explicit reason to pass if conditions change")
    if set(review) - {"match_id", "decision", "reason", "pass_if", "football_evidence", "lineup"}:
        raise ValueError("the football thesis must not include quote inputs")
    model = {side: number(probabilities[side]) for side in SIDES}
    if any(not 0 < value < 1 for value in model.values()) or abs(sum(model.values()) - 1) > Decimal("0.0001"):
        raise ValueError("invalid frozen model probabilities")
    favorite = max(SIDES, key=model.get)
    evidence = review.get("football_evidence") or []
    factors = set()
    for item in evidence:
        url = public_url(item["source_url"])
        host = urlsplit(url).hostname
        if (item["factor"] not in FOOTBALL_FACTORS or not item["observation"].strip()
                or any(host == base or host.endswith("." + base) for bases in VENUES.values() for base in bases)):
            raise ValueError("the thesis needs verifiable football observations, not market signals")
        factors.add(item["factor"])
    output = {
        **{key: fixture[key] for key in ("match_id", "kickoff_utc", "home_team", "away_team")},
        "decision": decision, "reason": reason, "pass_if": review.get("pass_if"),
        "football_evidence": evidence, "lineup": review.get("lineup"),
        "favorite": favorite, "model_probability": float(model[favorite]),
    }

    def ineligible(reason):
        if decision == "pick":
            raise ValueError(f"paper pick refused: {reason}")
        return {**output, "football_eligible": False, "ineligible_reason": reason}

    if favorite == "draw" or model[favorite] < number(RULES["minimum_favorite_probability"]):
        return ineligible("not a heavy team favorite in the frozen model")
    if decision == "pick" and len(factors) < 2:
        raise ValueError("a pick needs at least two different football factors")
    lineup = review.get("lineup")
    if not lineup:
        return ineligible("missing confirmed lineups")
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
    return {**output, "football_eligible": True}


def price_case(case, quotes, thesis_at, freeze):
    kickoff = stamp(case["kickoff_utc"])
    if not thesis_at <= freeze < kickoff:
        raise ValueError("refusing to price outside the pre-kickoff window")
    if not set(quotes) <= set(VENUES):
        raise ValueError("unrecognized quote venue")
    output = {**case, "quotes": quotes, "execution": None, "status": "not_comparable",
              "no_vig_probability": {}, "quote_rejections": {}}
    if not case["football_eligible"]:
        return output
    if freeze - stamp(case["lineup"]["confirmed_at_utc"]) > timedelta(minutes=RULES["maximum_lineup_age_minutes"]):
        return {**output, "ineligible_reason": "confirmed lineups too old"}
    offers = []
    contracts = RULES["contracts_per_pick"]
    favorite = case["favorite"]
    for venue, quote in quotes.items():
        try:
            output["no_vig_probability"][venue] = quote_evidence(venue, quote, case, thesis_at, freeze, kickoff)
            book = quote["outcomes"][favorite]
            ask, bid = (number(book[key]) for key in ("ask", "bid"))
            if (ask - bid > number(RULES["maximum_favorite_spread"])
                    or number(book["ask_contracts"]) < contracts
                    or not 0 < number(quote["minimum_order_contracts"]) <= contracts):
                raise ValueError("spread, available size or minimum order does not qualify")
            fees = quote["favorite_taker_fee"]
            public_url(fees["source_url"], venue)
            fee = number(fees["usd"])
            if fees["outcome"] != favorite or fees["contracts"] != contracts or number(fees["ask"]) != ask or fee < 0:
                raise ValueError("fee evidence must match the exact entry and contract count")
            all_in = contracts * ask + fee
            ceiling = number(case["model_probability"]) + number(RULES["maximum_all_in_price_premium"])
            if all_in >= contracts or all_in / contracts > ceiling:
                raise ValueError("all-in price exceeds our football-based limit")
            offers.append((all_in, venue, ask, fee))
        except (ValueError, KeyError, TypeError, ArithmeticError) as exc:
            output["quote_rejections"][venue] = str(exc)
    if not offers:
        return {**output, "ineligible_reason": "no executable, fee-verified offer inside our price limit"}
    cost, venue, ask, fee = min(offers)
    return {**output, "status": "eligible", "execution": {
        "venue": venue, "contracts": contracts, "ask": float(ask),
        "fees_usd": float(fee), "all_in_cost_usd": float(cost),
        "all_in_cost_per_contract": float(cost / contracts),
        "price_band": f"{int(cost / contracts * 10) * 10}–{int(cost / contracts * 10) * 10 + 9}¢",
    }}


def freeze_thesis(forecast, reviews, frozen_at):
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
        output.append(football_case(fixture, fixture[key], review, frozen_at))
    if not output:
        raise ValueError("no reviewed fixtures")
    return {"version": VERSION, "kind": "football_thesis", "competition": competition, "frozen_at_utc": frozen_at.isoformat(),
            "rules": RULES, "fixtures": output}


def freeze_entry(thesis, quote_rows, frozen_at):
    if thesis["kind"] != "football_thesis" or thesis["version"] != VERSION or thesis["rules"] != RULES:
        raise ValueError("expected a frozen football thesis under the current protocol")
    fixtures = {row["match_id"]: row for row in thesis["fixtures"]}
    seen = set()
    rows = []
    for record in quote_rows:
        mid = record["match_id"]
        if mid not in fixtures or mid in seen or set(record) != {"match_id", "quotes"}:
            raise ValueError("quote input may not add fixtures or change a frozen decision")
        seen.add(mid)
        rows.append(price_case(fixtures[mid], record["quotes"], stamp(thesis["frozen_at_utc"]), frozen_at))
    if not rows:
        raise ValueError("no fixtures to price")
    return {"version": VERSION, "kind": "priced_review", "competition": thesis["competition"],
            "frozen_at_utc": frozen_at.isoformat(), "thesis_frozen_at_utc": thesis["frozen_at_utc"],
            "rules": RULES, "fixtures": rows}


def settle_packets(packets, results):
    cohorts = defaultdict(lambda: {"pick": [], "pass": []})
    rows, seen = [], set()
    for packet in packets:
        if packet["version"] != VERSION or packet["rules"] != RULES or packet["kind"] != "priced_review":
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
    thesis = commands.add_parser("thesis")
    thesis.add_argument("--forecast", type=Path, required=True)
    thesis.add_argument("--reviews", type=Path, required=True)
    freeze = commands.add_parser("freeze")
    freeze.add_argument("--thesis", type=Path, required=True)
    freeze.add_argument("--quotes", type=Path, required=True)
    settle = commands.add_parser("settle")
    settle.add_argument("--packet", type=Path, action="append", required=True)
    settle.add_argument("--results", type=Path, action="append", required=True)
    for sub in (thesis, freeze, settle):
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
    if args.command == "thesis":
        forecast_raw = args.forecast.read_bytes()
        reviews_raw = args.reviews.read_bytes()
        as_of = datetime.now(timezone.utc)
        payload = freeze_thesis(json.loads(forecast_raw), json.loads(reviews_raw), as_of)
        payload["forecast_sha256"] = sha256(forecast_raw).hexdigest()
        payload["reviews_sha256"] = sha256(reviews_raw).hexdigest()
    elif args.command == "freeze":
        thesis_raw = args.thesis.read_bytes()
        quotes_raw = args.quotes.read_bytes()
        payload = freeze_entry(json.loads(thesis_raw), json.loads(quotes_raw), datetime.now(timezone.utc))
        payload["thesis_sha256"] = sha256(thesis_raw).hexdigest()
        payload["quotes_sha256"] = sha256(quotes_raw).hexdigest()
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
    if args.command in ("thesis", "freeze") and any(
        stamp(row["kickoff_utc"]) <= datetime.now(timezone.utc) for row in payload["fixtures"]
    ):
        raise ValueError("kickoff passed before the packet could be written")
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open("x", encoding="utf-8") as out:
        out.write(json.dumps(payload, indent=2, ensure_ascii=False) + "\n")
    print(f"{args.command}: {len(payload['fixtures'])} experiment rows saved")


if __name__ == "__main__":
    main()
