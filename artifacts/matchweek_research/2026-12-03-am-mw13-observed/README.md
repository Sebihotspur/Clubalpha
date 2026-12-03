# Matchweek 13 — nine verified results

Eight December 2 results were appended from their public FotMob match cards to
the immutable pre-kickoff slate, bringing the round to nine of ten settled
and the Premier League research sample to 119. Both XIs, team chance creation
and 276 player-minute observations across the nine cards are available.
The broad FotMob league endpoint still returned HTTP 401; this is verified
match-level collection, not a certification that the full league foundation
was refreshed. The current local match cache retains the cards for the next
slate's normalization and rest/load joins. UCL Matchday 6 is still pending.

| Same nine fixtures | 1X2 hits | 1X2 Brier | 1X2 log loss | O/U hits | O/U Brier |
|---|---:|---:|---:|---:|---:|
| Published calibrated forecast | 5/9 | 0.5787 | 0.9747 | 5/9 | 0.2426 |
| Prior-only frequency (110 earlier settled forecasts) | 6/9 | 0.6235 | 1.0378 | 5/9 | 0.2477 |
| Saved Polymarket no-vig probabilities | 6/9 | 0.4975 | 0.8580 | 5/9 | 0.2378 |

Lower Brier and log loss are better. The model scored better than the prior's
probabilities, not the market's. The shared totals hit rate masks differences
in probability quality. Arsenal's 1–1 at Brentford came with a 2.90–1.41 xG
advantage in the captured match card; scoreline alone would overstate the
case for an even attacking performance. Recheck the pattern after the tenth
fixture and use identical covered fixtures in each benchmark. This is neither
paper P&L nor the standardized bankroll.

The venue-agreement shadow was frozen separately before the only remaining
kickoff, Tottenham–Fulham, and excluded the nine already started fixtures.
Both versions led with Spurs; the saved prices produced no eligible 1X2
reference candidate. This fixture can inform the forecast comparison, not
the filtered-position win/loss sample. The official gate, sizing, 60/30/10
weights and bankroll rules are unchanged.
