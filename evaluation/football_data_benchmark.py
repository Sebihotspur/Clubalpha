"""Offline Football-Data E0 closing benchmark. Not an inference or entry input."""

import csv
import io
import math
import re
from collections import Counter, defaultdict
from datetime import datetime, timezone
from zoneinfo import ZoneInfo


SERIES = "football-data-e0-avgc-ou25"
ODDS_COLUMNS = ("AvgC>2.5", "AvgC<2.5")
CSV_FIELDS = {"Div", "Date", "Time", "HomeTeam", "AwayTeam", "FTHG", "FTAG", *ODDS_COLUMNS}
UK = ZoneInfo("Europe/London")


def utc(value):
    if not isinstance(value, str):
        raise ValueError("missing timestamp")
    parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if parsed.utcoffset() is None:
        raise ValueError("timestamp needs an offset")
    return parsed.astimezone(timezone.utc)


def uk_kickoff(date, time):
    if not isinstance(date, str) or not re.fullmatch(r"\d{2}/\d{2}/\d{4}", date):
        raise ValueError("invalid Football-Data date")
    if not isinstance(time, str) or not re.fullmatch(r"\d{2}:\d{2}", time):
        raise ValueError("invalid Football-Data time")
    wall = datetime.strptime(f"{date} {time}", "%d/%m/%Y %H:%M")
    choices = {wall.replace(tzinfo=UK, fold=fold).astimezone(timezone.utc) for fold in (0, 1)}
    valid = [item for item in choices if item.astimezone(UK).replace(tzinfo=None) == wall]
    if len(valid) != 1:
        raise ValueError("ambiguous or nonexistent UK clock time")
    return valid[0]


def normalize_odds(over, under):
    """Convert both decimal prices to two probabilities totaling one."""
    try:
        prices = (float(over), float(under))
    except (ValueError, TypeError, OverflowError) as exc:
        raise ValueError("invalid_closing_odds") from exc
    if not all(math.isfinite(odd) and odd > 1 for odd in prices):
        raise ValueError("invalid_closing_odds")
    inverse = [1 / odd for odd in prices]
    return tuple(value / sum(inverse) for value in inverse)


def _id(value):
    return type(value) is int and value > 0


def _score(home, away):
    if not all(type(goals) is int and goals >= 0 for goals in (home, away)):
        raise ValueError("invalid final score")
    return [home, away]


def _team_indexes(team_map):
    league_ids, canonical_to_league = {}, {}
    seen_league_ids = set()
    for label, team in team_map.items():
        club_id, league_id = team.get("canonical_team_id"), team.get("league_team_id")
        if (not label or not _id(club_id) or not _id(league_id)
                or club_id in canonical_to_league or league_id in seen_league_ids):
            raise ValueError("team crosswalk must be explicit and one-to-one")
        league_ids[label] = league_id
        canonical_to_league[club_id] = league_id
        seen_league_ids.add(league_id)
    if not league_ids:
        raise ValueError("missing team crosswalk")
    return league_ids, canonical_to_league


def _csv_rows(content):
    reader = csv.DictReader(io.StringIO(content, newline=""), strict=True)
    fields = reader.fieldnames or []
    if not CSV_FIELDS.issubset(fields) or len(set(fields)) != len(fields):
        raise ValueError("missing required or duplicate E0 CSV headers")
    for row in reader:
        yield reader.line_num, row


def reconcile(content, league_rows, canonical_rows, team_map, *, season, rounds,
              league_observed_at_utc, odds_observed_at_utc):
    """Join independently observed league finals and E0 rows via verified schedule.

    The denominator is all official fixtures in the requested rounds, plus a
    separate expected-count check. Missing odds never remove a fixture from it.
    """
    rounds = set(rounds)
    if not rounds or not all(type(r) is int and 1 <= r <= 38 for r in rounds):
        raise ValueError("expected Premier League rounds in 1–38")
    league_at, odds_at = utc(league_observed_at_utc), utc(odds_observed_at_utc)
    csv_teams, canonical_teams = _team_indexes(team_map)
    league = [row for row in league_rows if row.get("event") in rounds]
    canonical_season = [row for row in canonical_rows if row.get("season") == season
                        and row.get("competition") == "Premier League"]
    canonical = [row for row in canonical_season if row.get("round") in rounds]
    league_ids = Counter(row["id"] for row in league_rows if _id(row.get("id")))
    canonical_ids = Counter(row["match_id"] for row in canonical_season if _id(row.get("match_id")))
    canonical_by_key, league_by_key = defaultdict(list), defaultdict(list)
    fixture_exclusions, canonical_exclusions, row_exclusions = [], [], []

    for row in canonical:
        ident = row.get("match_id")
        try:
            if not _id(ident):
                raise ValueError("invalid match ID")
            home = canonical_teams[row["home_team_id"]]
            away = canonical_teams[row["away_team_id"]]
            when = utc(row["kickoff_utc"])
            if home == away:
                raise ValueError("identical sides")
        except (KeyError, ValueError, TypeError):
            canonical_exclusions.append({"match_id": ident, "reason": "invalid_canonical_identity"})
            continue
        canonical_by_key[(row["round"], home, away, when)].append(row)

    for row in league:
        ident, home, away = row.get("id"), row.get("team_h"), row.get("team_a")
        try:
            if (not all(_id(item) for item in (ident, home, away))
                    or home == away or row.get("provisional_start_time") is not False):
                raise ValueError("invalid or provisional official identity")
            when = utc(row["kickoff_time"])
        except (KeyError, ValueError):
            fixture_exclusions.append({"league_fixture_id": ident, "reason": "invalid_league_identity"})
            continue
        league_by_key[(home, away, when)].append(row)

    by_csv_key = {}
    evaluation_fixtures = []
    used_canonical_ids = set()
    for key, candidates in league_by_key.items():
        for official in candidates:
            ident, number = official["id"], official["event"]
            detail = {"league_fixture_id": ident, "round": number}
            mapped = canonical_by_key[(number, *key)]
            reason = None
            if league_ids[ident] != 1:
                reason = "duplicate_league_id"
            elif len(candidates) != 1:
                reason = "ambiguous_league_fixture"
            elif not mapped:
                reason = "missing_canonical_match"
            elif len(mapped) != 1:
                reason = "ambiguous_canonical_fixture"
            elif canonical_ids[mapped[0]["match_id"]] != 1:
                reason = "duplicate_canonical_id"
            if reason:
                fixture_exclusions.append({**detail, "reason": reason})
                continue
            club = mapped[0]
            kickoff = key[2]
            fixture = {**detail, "match_id": club["match_id"], "kickoff_utc": kickoff.isoformat(),
                       "home_team": club.get("home_team"), "away_team": club.get("away_team"),
                       "official_score": None, "final_status": "official_final_missing"}
            used_canonical_ids.add(club["match_id"])
            if official.get("finished") is True:
                try:
                    if league_at <= kickoff:
                        raise ValueError("final observed before kickoff")
                    fixture["official_score"] = _score(official.get("team_h_score"),
                                                        official.get("team_a_score"))
                    fixture["final_status"] = "verified_final"
                except ValueError:
                    fixture["final_status"] = "invalid_official_final"
            evaluation_fixtures.append(fixture)
            by_csv_key[key] = fixture

    for key, candidates in canonical_by_key.items():
        for row in candidates:
            ident = row["match_id"]
            if ident not in used_canonical_ids:
                reason = "duplicate_canonical_id" if canonical_ids[ident] != 1 else (
                    "ambiguous_canonical_fixture" if len(candidates) != 1 else "no_unique_verified_league_fixture")
                canonical_exclusions.append({"match_id": ident, "reason": reason})

    csv_count = 0
    by_match = defaultdict(list)
    for line, row in _csv_rows(content):
        csv_count += 1
        detail = {"csv_line": line, "home": row["HomeTeam"], "away": row["AwayTeam"],
                  "date": row["Date"], "time": row["Time"]}
        reason = None
        if row["Div"] != "E0":
            reason = "not_e0"
        elif row["HomeTeam"] not in csv_teams or row["AwayTeam"] not in csv_teams:
            reason = "unmapped_csv_team"
        else:
            try:
                when = uk_kickoff(row["Date"], row["Time"])
            except ValueError:
                reason = "invalid_csv_kickoff"
            else:
                key = (csv_teams[row["HomeTeam"]], csv_teams[row["AwayTeam"]], when)
                fixture = by_csv_key.get(key)
                if fixture:
                    by_match[fixture["match_id"]].append((detail, row))
                else:
                    reason = ("no_unique_verified_fixture" if key in league_by_key
                              else "no_exact_league_fixture")
        if reason:
            row_exclusions.append({**detail, "reason": reason})

    closes = {}
    for fixture in evaluation_fixtures:
        ident = fixture["match_id"]
        rows = by_match[ident]
        reason = None
        if not rows:
            reason = "missing_benchmark_row"
        elif len(rows) != 1:
            reason = "duplicate_benchmark_rows"
        elif fixture["final_status"] != "verified_final":
            reason = fixture["final_status"]
        elif odds_at <= utc(fixture["kickoff_utc"]):
            reason = "odds_snapshot_not_post_kickoff"
        else:
            _, row = rows[0]
            try:
                if None in row:
                    raise ValueError("unexpected CSV columns")
                csv_score = _score(int(row["FTHG"]), int(row["FTAG"]))
            except (TypeError, ValueError):
                reason = "invalid_csv_final"
            else:
                if csv_score != fixture["official_score"]:
                    reason = "csv_final_disagrees_with_league"
                else:
                    raw = [row[column] for column in ODDS_COLUMNS]
                    if any(value is None or not value.strip() for value in raw):
                        reason = "missing_closing_leg"
                    else:
                        try:
                            over, under = normalize_odds(*raw)
                        except ValueError as exc:
                            reason = str(exc)
                        else:
                            closes[ident] = {
                                "csv_line": rows[0][0]["csv_line"], "odds": dict(zip(ODDS_COLUMNS, raw)),
                                "p_over": over, "p_under": under,
                            }
        fixture["benchmark_status"] = reason or "paired_close_available"
        if reason:
            row_exclusions.extend({**detail, "match_id": ident, "reason": reason} for detail, _ in rows)
            fixture_exclusions.append({"league_fixture_id": fixture["league_fixture_id"],
                                       "match_id": ident, "round": fixture["round"], "reason": reason})

    evaluation_fixtures.sort(key=lambda f: (f["kickoff_utc"], f["match_id"]))
    league_counts = Counter(row["event"] for row in league)
    return {
        "series": SERIES,
        "coverage": {
            "expected_league_fixtures": len(rounds) * 10, "official_fixture_rows": len(league),
            "league_rows_by_round": {r: league_counts[r] for r in sorted(rounds)},
            "league_round_count_discrepancies": {r: league_counts[r] for r in sorted(rounds)
                                                if league_counts[r] != 10},
            "verified_canonical_fixtures": len(evaluation_fixtures),
            "verified_finals": sum(f["final_status"] == "verified_final" for f in evaluation_fixtures),
            "valid_paired_closes": len(closes), "csv_rows": csv_count,
            "rejected_csv_rows": len(row_exclusions),
            "fixture_exclusion_counts": dict(Counter(item["reason"] for item in fixture_exclusions)),
        },
        "fixtures": evaluation_fixtures,
        "closes": closes,
        "fixture_exclusions": fixture_exclusions,
        "canonical_exclusions": canonical_exclusions,
        "row_exclusions": sorted(row_exclusions, key=lambda row: row["csv_line"]),
    }


def frozen_decision_rows(packet):
    """Read the actual calibrated probability, never a flag, price or later pick."""
    # The current PL builder's version is league-specific but omits the
    # competition field. An explicit incompatible competition is rejected.
    if (packet.get("version") != "clubalpha_matchweek_decisions_v1"
            or packet.get("competition", "Premier League") != "Premier League"):
        raise ValueError("expected a frozen Premier League decision packet")
    return [
        {"match_id": row["match_id"], "kickoff_utc": row.get("kickoff_utc"),
         "frozen_at_utc": packet.get("generated_at_utc"), "round": packet.get("round"),
         "home_team": row.get("home_team"), "away_team": row.get("away_team"),
         "p_over": ((row.get("calibrated_probabilities") or {}).get("over") or {}).get("2.5")}
        for row in packet["fixtures"]
    ]


def evaluate(reconciliation, forecasts):
    """Score only the intersection of valid freezes, verified finals and E0 closes."""
    index = defaultdict(list)
    excluded = []
    for row in forecasts:
        if _id(row.get("match_id")):
            index[row["match_id"]].append(row)
        else:
            excluded.append({"match_id": row.get("match_id"), "reason": "invalid_forecast_id"})
    paired = []
    known = {f["match_id"] for f in reconciliation["fixtures"]}
    excluded.extend({"match_id": ident, "reason": "no_verified_fixture_for_forecast"}
                    for ident in sorted(index.keys() - known))
    for fixture in sorted(reconciliation["fixtures"], key=lambda f: (f["kickoff_utc"], f["match_id"])):
        ident = fixture["match_id"]
        saved = index[ident]
        close = reconciliation["closes"].get(ident)
        reason = None
        if not saved:
            reason = "missing_frozen_forecast"
        elif len(saved) != 1:
            reason = "duplicate_frozen_forecasts"
        else:
            forecast = saved[0]
            kickoff = utc(fixture["kickoff_utc"])
            p = forecast.get("p_over")
            try:
                if (utc(forecast.get("kickoff_utc")) != kickoff
                        or any(forecast.get(key) != fixture[key]
                               for key in ("round", "home_team", "away_team"))):
                    reason = "forecast_fixture_mismatch"
                elif utc(forecast.get("frozen_at_utc")) >= kickoff:
                    reason = "forecast_not_pre_kickoff"
            except ValueError:
                reason = "unverified_forecast_chronology"
            if not reason and not (type(p) in (float, int) and 0 <= p <= 1):
                reason = "invalid_model_probability"
            if not reason and not close:
                reason = fixture["benchmark_status"]
        if reason:
            excluded.append({"match_id": ident, "reason": reason})
            continue
        paired.append({"match_id": ident, "kickoff_utc": fixture["kickoff_utc"],
                       "actual_over": int(sum(fixture["official_score"]) > 2),
                       "model_p_over": p, "benchmark_p_over": close["p_over"]})

    def metrics(rows):
        out = {"n": len(rows)}
        for stream in ("model", "benchmark"):
            field = f"{stream}_p_over"
            out[f"{stream}_brier"] = (
                math.fsum((row[field] - row["actual_over"]) ** 2 for row in rows) / len(rows)
                if rows else None
            )
            out[f"{stream}_hit_rate"] = (
                sum((row[field] >= 0.5) == row["actual_over"] for row in rows) / len(rows)
                if rows else None
            )
        return out

    rolling = []
    for end in range(30, len(paired) + 1):
        window = paired[end - 30:end]
        rolling.append({"first_match_id": window[0]["match_id"], "last_match_id": window[-1]["match_id"],
                        **metrics(window)})
    return {"paired": paired, "paired_metrics": metrics(paired), "rolling_30_paired": rolling,
            "exclusions": excluded, "exclusion_counts": dict(Counter(row["reason"] for row in excluded))}
