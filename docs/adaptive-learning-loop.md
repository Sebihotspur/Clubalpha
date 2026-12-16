# Adaptive learning loop

Status: research-only challenger layer

The adaptive loop improves Clubalpha's memory without allowing a completed
match to rewrite the Holy Grail architecture. Every completed frozen fixture
produces one append-only Match Learning Card. The cards are then folded into
three memory horizons and a chronological challenger replay.

## Immutable boundaries

- Player Alpha formulas do not update automatically.
- The 60% Club Form / 30% projected-XI Player Alpha / 10% historical residual
  base does not update automatically.
- Frozen predictions and results are never rewritten.
- A challenger cannot promote itself.
- Research evidence cannot authorize capital.

## Scheduled research passes

The recurring research pass is separate from the paper settlement job. Reuse
the existing collectors and forecast builders, and skip rebuilds if their
inputs and the fixtures in scope have not changed.

**Source permissions hold (2026-12-07).** [FotMob's published terms](https://www.fotmob.com/tos.txt)
restrict automated and systematic collection and data reuse. Do not run
network-enabled FotMob paths below, including cache misses and public-page
fallbacks, until written permission and its scope are documented. Keep
frozen archives intact. Use allowed, individually verified official sources
for new facts where possible; missing xG, lineups, and minutes stay missing.
Do not add unlicensed data to the public site.

If the collection is authorized, the command for a narrow FotMob refresh is:

```bash
python3 scripts/pull_fotmob_foundation.py --refresh-current-leagues \
  --as-of YYYY-MM-DD --audit /path/to/a/new/dated/foundation-coverage.json
```

The refresh reuses older match, preseason and leaderboard data. Refresh team
availability and current foreign-league evidence separately when needed for a
forecast. Use completed UCL matches as tagged, competition- and opponent-
adjusted Club Form evidence. Lineups and minutes can inform selection and
short-rest context, but UCL outcomes never enter the Premier League
calibration or accuracy ledger. Fixtures without an archived pre-kickoff
forecast are observational only.

If the FotMob league endpoint is unavailable but a specific finished match is
accessible on FotMob, pass its canonical public match URL to
`scripts/collect_contextual_results.py --public-match-page URL`. The collector
still requires the league, teams, kickoff and match ID to match the frozen
fixture, and requires final status and both xG values. A targeted result
fallback does not certify a full foundation refresh.

For a same-day delay, use `--verified-delay MATCH_ID REVISED_UTC OFFICIAL_URL`
with the public match card only after checking a dated announcement from the
league or club against FotMob. The forecast hash and original time must remain
intact, and the freeze must precede the original kickoff. Keep both kickoff
times and the announcement URL in the result. Do not use a delay to admit a
new price captured after the original kickoff or to settle across dates.

Freeze the next PL and UCL forecast before kickoff in a dated archive. Capture
timestamped public price snapshots separately, without inferring missing
quotes. Score 1X2 and O/U 2.5 by competition against historical or naive
baselines and the saved market consensus where available. Use probability
scores and calibration as well as hit rate. Track closing-price comparisons
only when comparable closing quotes exist. Leave paper accounting to its
existing settlement task. Do not merge, promote the champion or place trades
as part of the research pass. After committing verified public data, use the
publisher documented in `web/README.md` to update the existing Vercel site.

For Premier League forecasting, follow [the fixture audit runbook](pl-fixture-audit.md)
before freezing a slate. The audit reads the exact decision packet and does not
make or promote an entry. Use the existing Dot job, not a second notifier.

For UCL market benchmarks, capture the public order books after a slate is
frozen and before kickoff:

```bash
python3 scripts/pull_ucl_market_observation.py \
  --forecast reports/ucl-alpha-cycle-DATE.json \
  --output artifacts/market_observations/DATE-ucl-mdN/quotes.json
```

These timestamped observations are not closing prices or paper positions.
At settlement, compare the frozen model, historical baseline and each venue
on identical covered fixtures. Never fill a missing leg with a displayed
price or an after-kickoff quote.

## Match Learning Card

Each card stores:

1. The exact pre-match xG, probabilities and contextual route evidence.
2. The score, observed xG, process winner and actual lineup.
3. Separate 1X2, total-goals, xG and lineup diagnostics.
4. A primary error attribution plus secondary review flags.
5. Evidence-quality weights for process and outcome learning.
6. Per-team signals for fast, medium and slow memory.

The primary attribution can be lineup projection, match-state disruption,
outcome variance, draw calibration, archetype context, club form/team strength,
or model supported. A scoreline can therefore be wrong without teaching the
strength model the wrong lesson.

## Memory horizons

- **Fast — seven-day half-life:** projected-XI reliability and formation
  persistence. This layer reacts quickly and expires quickly.
- **Medium — 28-day half-life:** attack creation, defensive exposure and goal
  environment relative to the frozen forecast.
- **Slow — 120-day half-life:** structural team-quality review. It requires at
  least eight matches and cannot rewrite Player Alpha.

All residuals are shrunk toward neutral. Reliability, recency, rotation and
available match-state evidence control how much a fixture is allowed to teach.

## Champion versus challenger

The current Holy Grail contextual forecast remains the champion. The first
challenger applies bounded, evidence-shrunk medium-memory residuals to future
xG only after both teams have sufficient prior matches. Evaluation is strictly
chronological: a match never helps predict itself.

Promotion requires the configured validation sample, improvements in side-xG
MAE and 1X2 Brier score, no material totals regression, and explicit human
review. Until every gate passes, the champion remains untouched.

## Current checkpoint

The separate 1X2 venue-agreement shadow uses
`research/freeze_venue_agreement_shadow.py` with dated `--decisions`,
one `--snapshot` per saved venue, and a new `--output` path. It hashes
the frozen inputs, skips any already started fixture, and retains a
reference candidate only when both versions agree and the lower
probability clears the same raw edge threshold at the saved ask.
At settlement, log wins and losses prevented separately on the reference
candidates it blocks. A fixture with no reference candidate is still a
forecast comparison, not a filtered position. This is not a promotion or
a change to the official or standardized paper tracks.

Run:

```bash
python3 research/run_research_loop_v1.py --as-of YYYY-MM-DD
```

The checkpoint writes `state.json`, `report.md`, and
`match-learning-cards.jsonl` beneath `artifacts/research_loop/`. Existing
checkpoint files are immutable: rerunning the same path must reproduce the
same bytes or fail.

## Favorite Conviction experiment

This is a separate forward-only, paper experiment. Clubalpha's football
case comes first. Market probabilities are comparison data, not a vote on
the pick. A fair price can qualify without a positive model-minus-price
edge. Do not copy entries to the official paper ledger, $100k simulation
or public dashboard.

1. Run `python3 research/favorite_conviction.py screen --forecast PATH` to
   shortlist from a frozen PL decisions packet or UCL cycle. A shortlist is
   not an entry.
2. Before looking at fresh prices, record every reviewed candidate in a JSON
   array: `match_id`, `decision` (`pick` or `pass`), a football `reason`,
   and for a pick a specific `pass_if` condition. A pick needs at least two
   different `football_evidence` factors: form, matchup, lineup, availability
   or rest. Each item has a `factor`, an `observation` and a public
   `source_url`. Add `lineup` evidence with the fixture ID, both team names,
   `confirmed_at_utc`, public `source_url`, and both sets of confirmed
   starter IDs (`home_starter_ids`, `away_starter_ids`).
   Freeze the football case with
   `python3 research/favorite_conviction.py thesis --forecast PATH --reviews PATH --output artifacts/favorite_conviction/DATE-thesis.json`.
   Keep eligible passes as controls.
3. Then record a separate JSON array of `match_id` and `quotes`, keyed by
   `kalshi` and/or `polymarket`. For each saved venue use the same fixture ID,
   team names and `kickoff_utc`, plus public `source_url`, `market_id`,
   `settlement_scope: regulation_1x2`, `captured_at_utc`, and
   `minimum_order_contracts`. Save `bid`, `ask`, and `ask_contracts` for
   the team we favor. Include the other two outcomes when available, to
   compute no-vig consensus without guessing. Use a `favorite_taker_fee`
   record with `outcome`, the quoted
   `ask`, `contracts: 10`, `usd` and a public fee `source_url`. Check the
   applicable [Kalshi](https://kalshi.com/fee-schedule) or
   [Polymarket](https://docs.polymarket.com/trading/fees) fee for the exact
   market and size; never assume zero without evidence. This is a manual
   proof capture, not an account connection or order path.
4. Run `python3 research/favorite_conviction.py freeze --thesis PATH --quotes PATH --output artifacts/favorite_conviction/DATE-entry.json`
   before kickoff. The 70% minimum is **our** frozen probability. Quotes
   must follow the thesis and be no older than 15 minutes at entry; one
   verified executable offer is enough. Simulate 10 contracts at the
   cheapest eligible all-in offer, at less than $10 risk and no more than
   3¢ per contract above our probability. Disagreement is logged, not a veto;
   missing proof or too high a price means no simulated position.
5. Run `python3 research/favorite_conviction.py settle --packet PATH --results VERIFIED_JSONL --output artifacts/favorite_conviction/DATE-score.json`.
   Inputs may be repeated; each match must be unique. Compare net P&L and ROI
   against the passed favorites and the blind-all baseline within competition
   and all-in price band. Use verified regulation-time scores from the existing
   collectors. Missing results stay pending. Do not backfill entries or select
   the controls after results.

## Archetype matchup memory

Run:

```bash
python3 research/build_archetype_memory_v1.py \
  --as-of YYYY-MM-DD \
  --cards artifacts/research_loop/CHECKPOINT/match-learning-cards.jsonl \
  --output-dir artifacts/archetype_memory/YYYY-MM-DD
```

The archetype memory derives two team-perspective observations from every
completed Match Learning Card and keeps three ledgers separate:

1. Direct opponent history.
2. Team versus opponent-archetype history.
3. League-wide archetype versus archetype history.

xG process, forecast residual, lineup accuracy, preferred route and W-D-L are
retained together so a finishing outlier does not become a false tactical
lesson. Fewer than three comparable matches are descriptive, three to four
are tentative, five to seven are challenger-eligible, and eight or more may
enter human promotion review. The ledger has zero live weight and cannot
rewrite Player Alpha, Club Form, probabilities or capital authorization.
