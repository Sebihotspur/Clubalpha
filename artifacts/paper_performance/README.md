# Clubalpha paper-performance ledger

This directory preserves dated, reproducible snapshots of Clubalpha's paper
record. Each snapshot keeps four books separate:

1. `official_paper`: selections that cleared every football, refresh, price,
   spread and depth gate before kickoff. Only this book represents deployed
   paper capital.
2. `raw_price_diagnostics`: pre-match model/price discrepancies that did not
   clear the complete decision gate. Their equal-stake returns are
   counterfactual research only.
3. `discretionary_review_candidates`: structurally reviewable pre-match ideas.
   Unapproved candidates never count as official positions.
4. `model_accuracy_diagnostics`: the frozen 1X2 leader and O/U direction for
   every fixture, tracked without capital.

Gross paper return assumes equal capital staked at the captured executable ask.
Fees and subsequent slippage are excluded and remain explicit in every ledger.
Predictions are never backfilled after kickoff, shadow candidates never become
official retroactively, and this record never authorizes real capital.

## Market-consensus diagnostic

Each priced selection reports the model probability, market no-vig
probability, executable ask, model-minus-no-vig difference and
model-minus-ask difference. No-vig removes the market's embedded margin so the
model can be compared with consensus without confusing bookmaker vig for
football edge. It is a reporting benchmark only: it adds no model weight and
does not change selection, sizing or promotion gates.

The settled Matchweek 11 ledger is stored at
`2026-11-23-mw11-partial/ledger.json`; the directory name is retained for
automation compatibility. The round opened no official paper positions. Its
two raw-price diagnostics finished 1–1 for +0.2727 equal-stake units, while
three unapproved discretionary candidates finished 2–1 for +0.5793
counterfactual units. Neither shadow book is official P&L.

## $100,000 reconstructed bankroll

`2026-11-23-historical-bankroll-v1/bankroll.json` applies one locked strategy
to every Premier League round with a timestamped pre-match price snapshot:

- start with $100,000;
- evaluate the frozen 1X2 leader and O/U 2.5 direction;
- require at least five percentage points of raw model edge;
- require a spread no wider than three cents and at least $100 at the top ask;
- choose the cheapest executable ask saved from Polymarket or Kalshi;
- risk at most 1% of the current bankroll per position; and
- reduce the stake when the top ask cannot fill the full 1% allocation.

Coverage currently spans Matchweeks 5, 6, 7, 8, 10 and 11: 60 fixtures, 60
completed results and 120 forecast directions. Matchweeks 2–4 and 9 are
excluded because no timestamped pre-match exchange price was saved. Missing
prices are never reconstructed from closing or post-match markets.

The reconstructed strategy produced 17 positions, five wins, 12 losses and a
gross ending bankroll of $94,147.21. Gross P&L is -$5,852.79 (-5.85% of the
starting bankroll), ROI on $14,880.31 staked is -39.33%, and maximum drawdown
is 8.42%. Fees would make the result slightly worse.

This is a retrospective reconstruction: the standardized bankroll rule was
defined after some early results were known, even though every probability and
price used was genuinely captured before kickoff. It is useful diagnostic
evidence, not a valid out-of-sample profitability claim. The rule is now frozen
for forward paper tracking. Real capital remains unauthorized.

## Matchweek 12 forward tracking

The November 27 snapshots append the first covered forward result without
changing the historical reconstruction. Nottingham Forest beat Chelsea 3–2.
The official ledger still has no settled paper position; Palace–Hull Over 2.5
remains pending. Forest was a raw-price counterfactual winner at 37¢
(+1.702703 equal-stake units), not an official position.

Under the separately locked simulation rules, Forest qualified at the same
37¢ ask. Both venues showed 37¢; Kalshi had more size available at that price.
The simulated $941.47 stake generated $1,603.05 gross profit, bringing the
standardized balance to $95,750.25 before fees. The one other Matchweek 12
simulation candidate is still pending and does not affect that balance.

## Matchweek 13 — Coventry 2–0 Ipswich

The December 2 morning snapshots add the first covered Matchweek 13 result.
Both venues' quotes and the provisional forecast were saved on November 29,
before kickoff. No Matchweek 13 paper position was approved; the official
record remains +0.195439u gross from prior rounds.

The separately locked simulation used Kalshi's 31¢ executable Ipswich ask.
The available depth capped the stake at $878.974 (below the 1% cap); the loss
reduced the simulated balance to $93,913.78 gross before fees and slippage.
The standardized track's early history remains a reconstruction.

Counterfactual only: the raw-price Ipswich direction lost 1 equal-stake unit.
The unapproved discretionary Over 2.5 review direction also lost 1 unit.
The post-result ledger replays structural reviewability solely from the
saved pre-match decisions; it does not record a discretionary approval or
an official position.

## Matchweek 13 — final reconciliation

The December 4 snapshots close the round after Tottenham 1–1 Fulham. A
pre-kickoff Kalshi 1X2 book was saved, but the frozen Spurs win direction
did not clear the standardized strategy's edge gate. No qualifying totals
quote was saved. No official or standardized position settled; the season's
official paper P&L remains **+0.195439u gross**, and the separate $100,000
simulation remains **$92,974.64 gross** before fees and slippage. Its
early history remains a reconstruction.

The unapproved Spurs–Fulham Under review was correct but unpriced, so it
adds no counterfactual return. Matchweek 13 raw-price diagnostics finished
0/2 for **−2.000000u**; the discretionary queue finished 4/6 overall and
**−0.595035u** on the five entries with saved prices. Neither is official P&L.

## Matchweek 14 — Saturday reconciliation

Seven of ten results are in the December 5 ledger. Both exchange snapshots
and the model were saved before kickoff, including before the original
scheduled kickoff for Manchester United–Coventry. No official paper
positions or raw-price candidates qualified. The official season P&L is
unchanged at **+0.195439u gross**.

The separately locked simulation found no entry for the round at the
saved executable asks; its balance remains **$92,974.64 gross** (−7.03%
from $100,000) before fees and slippage. Its early history remains a
retrospective reconstruction.

The unapproved discretionary queue went 4/4 on the Saturday fixtures,
**+2.470654u** counterfactual before fees and slippage, with one review still
pending. That is a replay of structural reviewability at saved asks, not
four approvals or deployed paper capital. The model's 2/7 side and 4/7
totals hits remain unweighted accuracy diagnostics.

The December 7 snapshots close all ten results. Neither the official book
nor the standardized simulation had an entry, so both balances are unchanged.
The final discretionary review was Newcastle at a 55¢ saved ask; Sunderland
won 1–0. The shadow queue finished **4/5, +1.470654u** gross counterfactual,
and the raw-price book remained empty.

## Matchweek 15 — Saturday reconciliation

Four verified regulation scores join forecasts and exchange snapshots saved
December 10, before kickoff. The separate score-only results stream cites
the individual club reports and is not an xG or lineup calibration input.
No Matchweek 15 position was approved; season official paper P&L stays at
**+0.195439u gross**.

The locked $100,000 simulation lost the Fulham win at 31¢ and won
Liverpool–Leeds Under 2.5 at 45¢, both using the lowest saved executable
ask (Polymarket). The Saturday change was **+$206.61 gross**, leaving
**$93,181.25** before fees and slippage, with one candidate pending. The
early portion of this track is still a historical reconstruction.

Unapproved counterfactuals: raw-price diagnostics settled 1–1 for
**+0.222222u**, and the discretionary review queue settled 1–0 for
**+0.470588u**. The forecast-only record was 1/4 on 1X2 and 4/4 on totals.
None of these results authorizes an entry or a change to the sizing rules.

## Matchweek 16 — December 21 weekend reconciliation

The nine individually verified club finals match the league fixture list and
provisional scores. All nine join the Dec. 16 immutable forecast and both
saved early exchange snapshots. Chelsea–Villa remains pending in this
capture. The new score stream is separate from model training.

There is no recorded MW16 official paper entry: season official P&L remains
**+0.195439u gross**. The market gate and blank discretionary queue were
replayed after the results solely from frozen inputs, not recorded as
prematch review or approval evidence. Neither qualified an official entry;
in particular, Arsenal's expired review was not reconstructed.

The separately locked bankroll simulation appended three exposures at the
cheapest saved executable asks, all Polymarket: Liverpool–Spurs Under 2.5
at 42¢ lost $954.63; Sunderland win at 41¢ lost $445.67; Sunderland–Palace
Over 2.5 at 48¢ won $574.95. The two Sunderland stakes were limited by
saved depth, below the frozen 1% cap. MW16 change **−$825.35 gross**,
bringing the balance to **$94,637.24** before fees and slippage. The earlier
reconstructed simulation remains disclosed and unchanged; no position
awaits settlement in this simulation capture.

Unapproved counterfactuals only: the raw-price book settled 1/3 for
**−0.916667u**, and the structural discretionary queue settled 4/6 for
**−0.062435u**, with one candidate pending. The model-only record is
6/9 sides and 5/9 totals. No actual entry or change in model/sizing follows.

## Matchweek 16 — final reconciliation, December 22

Chelsea 0–2 Aston Villa closes all ten fixtures. The final was verified
against the [Chelsea report](https://www.chelseafc.com/en/news/article/match-report-chelsea-0-2-aston-villa)
and [Aston Villa report](https://www.avfc.co.uk/news/2026/december/21/report-chelsea-0-2-aston-villa),
with identity and kickoff matched to the previously captured official
league schedule (league fixture 155; canonical fixture 5795569).
The score-only stream is appended separately; no xG, minutes or lineup
facts were inferred. The frozen decision is dated December 16 13:13 UTC
and the saved Kalshi 1X2 snapshot predates kickoff at 13:13 UTC that day.
There is no saved executable totals quote for this match.

The archived partial ledger was reproduced exactly except its generation
timestamp using the previous gate and unapproved review replay. The final
ledger still records zero official MW16 entries and season official P&L
**+0.195439u gross**. The entire standardized bankroll simulation
(positions and financial results) is unchanged at **$94,637.24 gross**
(−5.36% from $100,000); coverage is now 110/110 priced fixtures with
results. The historical reconstruction disclosure and the locked sizing,
execution and risk rules remain unchanged.

The unpriced Over 2.5 discretionary direction lost, affecting only its
hit count: the structural queue finishes 4/7, **−0.062435u** gross
counterfactual across six priced directions. The raw-price book remains
1/3 for **−0.916667u**. Model-only hits are **6/10 1X2, 5/10 O/U 2.5**.
No approval or missed entry was reconstructed; no trade was placed.
