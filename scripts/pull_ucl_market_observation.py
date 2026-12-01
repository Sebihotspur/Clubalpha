#!/usr/bin/env python3
"""Capture comparable public UCL quotes, separate from the paper books."""

from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from hashlib import sha256
import json
from pathlib import Path
import re
import sys
from urllib.parse import urlencode

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from clubalpha.kalshi_readonly import summarize_market
from clubalpha.polymarket_readonly import (
    market_tokens, no_vig_probabilities, normalized_team, summarize_book,
)
from scripts.pull_kalshi_snapshot import get_json as kalshi_get
from scripts.pull_polymarket_snapshot import CLOB, GAMMA, get_json as poly_get


# Exact provider names seen on the UCL schedules. Never substring/date-only match.
ALIASES = {
    "AEK Athens": ("AEK",), "Atlético Madrid": ("Atlético", "Club Atlético de Madrid"),
    "Bayern München": ("Bayern Munich",), "Bodø/Glimt": ("FK Bodø/Glimt", "Bodoe/Glimt"),
    "Borussia Dortmund": ("Dortmund", "BV Borussia 09 Dortmund"),
    "Club Brugge": ("Club Brugge KV",), "Como": ("Como 1907",),
    "Fenerbahçe": ("Fenerbahçe SK",), "Feyenoord": ("Feyenoord Rotterdam",),
    "Galatasaray": ("Galatasaray SK",), "Inter": ("FC Internazionale Milano",),
    "LASK": ("LASK Linz",), "Lens": ("Racing Club de Lens",), "Lille": ("Lille OSC",),
    "Napoli": ("SSC Napoli",), "Paris Saint-Germain": ("PSG",),
    "PSV Eindhoven": ("Eindhoven", "PSV"), "RB Leipzig": ("Leipzig",),
    "Real Betis": ("Real Betis Balompié",), "Real Madrid": ("Real Madrid CF",),
    "Roma": ("AS Roma",), "Sabah FK": ("Sabah Masazir",),
    "Shakhtar Donetsk": ("Shakhtar", "FK Shakhtar Donetsk"),
    "Slavia Prague": ("SK Slavia Praha",), "Slovan Bratislava": ("ŠK Slovan Bratislava",),
    "VfB Stuttgart": ("Stuttgart",), "Viking": ("Viking FK",), "Villarreal": ("Villarreal CF",),
}


def parse_time(value):
    if re.search(r"[T ].*[+-]\d\d$", value):
        value += ":00"
    stamp = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if stamp.utcoffset() is None:
        raise ValueError("market and fixture timestamps must be timezone-aware")
    return stamp


def now():
    return datetime.now(timezone.utc)


def names(team):
    return {normalized_team(name) for name in (team, *ALIASES.get(team, ()))}


def pair_matches(title, fixture):
    pair = re.split(r"\s+vs\.?\s+", title, flags=re.I)
    return len(pair) == 2 and all(
        normalized_team(name) in names(fixture[key])
        for key, name in zip(("home_team", "away_team"), pair)
    )


def regular_time(rules):
    return all(term in rules.lower() for term in ("champions league", "90 minutes", "stoppage time"))


def winner(question, fixture):
    if "end in a draw" in question.lower() or question == "Tie is the result":
        return "draw"
    match = re.fullmatch(r"Will (.+) win on \d{4}-\d\d-\d\d\?", question)
    team = match[1] if match else question.removesuffix(" wins")
    return next((outcome for outcome, key in (("home_win", "home_team"), ("away_win", "away_team"))
                 if normalized_team(team) in names(fixture[key])), None)


def poly_markets(events, fixture):
    kickoff = parse_time(fixture["kickoff_utc"])
    base = [event for event in events if event.get("startTime") and
            parse_time(event["startTime"]) == kickoff and pair_matches(event["title"], fixture)]
    if len(base) != 1:
        return {}
    event = base[0]
    extra = [row for row in events if row["slug"] == event["slug"] + "-more-markets"]
    if not extra:
        extra = poly_get(f"{GAMMA}/events?" + urlencode({"slug": event["slug"] + "-more-markets"}))
    found = {}
    for market in [*event["markets"], *(extra[0]["markets"] if len(extra) == 1 else [])]:
        if not (market.get("active") and not market.get("closed") and market.get("acceptingOrders")
                and market.get("gameStartTime") and parse_time(market["gameStartTime"]) == kickoff
                and regular_time(market.get("description", ""))):
            continue
        tokens = market_tokens(market)
        if market.get("sportsMarketType") == "moneyline":
            outcome = winner(market["question"], fixture)
            outcomes = {outcome: tokens["Yes"]} if outcome and "Yes" in tokens else {}
        elif market.get("sportsMarketType") == "totals" and market.get("line") == 2.5:
            outcomes = {f"{key.lower()}_2_5": token for key, token in tokens.items() if key in {"Over", "Under"}}
        else:
            continue
        for outcome, token in outcomes.items():
            if outcome not in found:
                found[outcome] = (market["slug"], token)
            else:
                found[outcome] = None  # ambiguous, not comparable
    return {outcome: match for outcome, match in found.items() if match}


def kalshi_markets(markets, fixture):
    kickoff = parse_time(fixture["kickoff_utc"])
    scheduled_date = f"{kickoff.strftime('%b')} {kickoff.day}, {kickoff.year}"
    found = {}
    for market in markets:
        rules = market.get("rules_primary", "")
        pair = re.search(r"(?:result of the|wins the) (.+) professional Champions League soccer game", rules)
        if not (pair and pair_matches(pair[1], fixture) and regular_time(rules)
                and f"scheduled for {scheduled_date} after " in rules
                and market.get("event_ticker", "").startswith("KXUCLGAME-" + kickoff.strftime("%y%b%d").upper())
                and market.get("status") in ("active", "open")):
            continue
        outcome = winner(market.get("title", ""), fixture)
        if outcome:
            found[outcome] = market if outcome not in found else None
    return {outcome: market for outcome, market in found.items() if market}


def executable(book, depth_key):
    bid, ask = book["best_bid"], book["best_ask"]
    return bool(bid is not None and ask is not None and 0 <= bid <= ask < 1
                and ask > 0 and (book[depth_key] or 0) > 0)


def collect(cycle):
    freeze = parse_time(cycle["generated_at_utc"])
    fixtures = [row for row in cycle["upcoming"]["predictions"]
                if freeze < now() < parse_time(row["kickoff_utc"])]
    if not fixtures:
        raise ValueError("no frozen pre-kickoff UCL fixtures available for observation")
    errors = []
    all_poly = {}
    for day in sorted({r["kickoff_utc"][:10] for r in fixtures}):
        try:
            all_poly[day] = poly_get(f"{GAMMA}/events?" + urlencode({
                "series_id": 10204, "active": "true", "closed": "false", "limit": 50,
                "end_date_min": f"{day}T00:00:00Z", "end_date_max": f"{day}T23:59:59Z",
            }))
        except OSError as exc:
            errors.append(f"Polymarket catalog {day}: {exc}")
    try:
        kalshi_games = kalshi_get("/markets", {"series_ticker": "KXUCLGAME", "status": "open", "limit": 200})["markets"]
        kalshi_time = now()
    except OSError as exc:
        errors.append(f"Kalshi 1X2: {exc}")
        kalshi_games = []

    def poly_quote(match):
        outcome, (slug, token) = match
        try:
            raw = poly_get(f"{CLOB}/book?" + urlencode({"token_id": token}))
            captured = now()
            stamp = datetime.fromtimestamp(int(raw["timestamp"]) / 1000, timezone.utc)
            book = summarize_book(raw)
            if not (book["token_id"] == token and stamp <= captured and executable(book, "top_ask_shares")):
                return outcome, None
            return outcome, {**book, "market_slug": slug, "captured_at_utc": captured.isoformat(),
                             "book_timestamp_utc": stamp.isoformat()}
        except (OSError, KeyError, ValueError, TypeError):
            return outcome, None

    rows = []
    with ThreadPoolExecutor(max_workers=5) as pool:
        for fixture in fixtures:
            kickoff = parse_time(fixture["kickoff_utc"])
            day = fixture["kickoff_utc"][:10]
            try:
                matched = poly_markets(all_poly.get(day, []), fixture)
            except (OSError, KeyError, ValueError) as exc:
                errors.append(f"Polymarket fixture {fixture['match_id']}: {exc}")
                matched = {}
            poly = {key: book for key, book in pool.map(poly_quote, matched.items())
                    if book and freeze <= parse_time(book["captured_at_utc"]) < kickoff}
            kalshi = {}
            for key, raw in kalshi_markets(kalshi_games, fixture).items():
                book = summarize_market(raw)
                if freeze <= kalshi_time < kickoff and executable(book, "top_ask_contracts"):
                    kalshi[key] = {**book, "event_ticker": raw["event_ticker"],
                                   "captured_at_utc": kalshi_time.isoformat()}
            result = {key: fixture[key] for key in ("match_id", "home_team", "away_team", "kickoff_utc")}
            for venue, books in (("polymarket", poly), ("kalshi", kalshi)):
                sides = ("home_win", "draw", "away_win")
                totals = ("over_2_5", "under_2_5")
                result[venue] = {
                    "quotes": books,
                    "market_no_vig_1x2": no_vig_probabilities({k: books[k]["midpoint"] for k in sides})
                    if all(k in books for k in sides) else None,
                    "market_no_vig_ou25": no_vig_probabilities({k: books[k]["midpoint"] for k in totals})
                    if all(k in books for k in totals) else None,
                }
            rows.append(result)
    return rows, errors


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--forecast", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    source = args.forecast.read_bytes()
    cycle = json.loads(source)
    if cycle["competition"] != "Champions League" or cycle["integrity"]["capital_deployment_ready"]:
        raise ValueError("expected a research-only Champions League forecast")
    rows, errors = collect(cycle)
    summary = {venue: {market: sum(row[venue][market] is not None for row in rows)
                       for market in ("market_no_vig_1x2", "market_no_vig_ou25")}
               for venue in ("polymarket", "kalshi")}
    packet = {
        "version": "clubalpha_ucl_market_observation_v1", "competition": cycle["competition"],
        "matchday": cycle["upcoming"]["matchday"], "status": "research_only",
        "captured_at_utc": now().isoformat(), "forecast": str(args.forecast),
        "forecast_sha256": sha256(source).hexdigest(), "forecast_frozen_at_utc": cycle["generated_at_utc"],
        "summary": summary, "fixtures": rows, "source_errors": errors,
        "notes": ["Not closing prices or paper approvals. Empty quotes were not imputed.",
                  "Kalshi timestamps reflect public response collection; Polymarket includes book time.",
                  "A complete consensus requires every leg to have a two-sided book and nonzero ask depth.",
                  "Kalshi totals are not parsed here; an independent verification is needed before use."],
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open("x", encoding="utf-8") as out:
        json.dump(packet, out, ensure_ascii=False, indent=2)
        out.write("\n")
    print(json.dumps({"fixtures": len(rows), "coverage": summary, "source_errors": errors}, indent=2))


if __name__ == "__main__":
    main()
