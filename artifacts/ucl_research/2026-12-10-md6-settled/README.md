# Champions League Matchday 6 — all 18 forecasts settled

Regulation scores and match identities were individually checked against
[UEFA’s official results](https://www.uefa.com/uefachampionsleague/news/02a8-2174c9e9019d-f909a77bd77a-1000--2026-27-champions-league-all-the-league-phase-fixtures/).
The new scoreboard extends the Tuesday snapshot without touching the
November 29 forecasts or December 7 ET exchange snapshot. This is
score-only coverage: no new xG, lineups, minutes or tactical observations
were inferred, and there was no position settlement.

| Same 18 fixtures | 1X2 hits | 1X2 Brier | 1X2 log loss | O/U hits | O/U Brier | O/U log loss |
|---|---:|---:|---:|---:|---:|---:|
| Frozen UCL forecast | 7/18 | 0.7279 | 1.2023 | 12/18 | 0.2187 | 0.6300 |
| Pre-slate frequency (90 earlier games) | 6/18 | 0.7760 | 1.3230 | 12/18 | 0.2227 | 0.6377 |
| Saved Polymarket no-vig | 7/18 | 0.7474 | 1.2488 | 12/18 | 0.2193 | 0.6272 |
| Saved Kalshi no-vig | 7/18 | 0.7465 | 1.2494 | — | — | — |

Lower Brier and log loss are better. The model beat both saved markets on
1X2 probability scoring without improving the hit rate. Totals beat the
historical baseline on both scores; compared with Polymarket, the model was
ahead just 0.00055 on Brier and behind on log loss. That is mixed evidence,
not a proven edge. The benchmark is a pre-kickoff snapshot, not closing
prices. Kalshi totals were unavailable. The pre-slate prior stayed fixed
at 48/90 home, 11/90 draw, 31/90 away and 62/90 Over 2.5.

- Seven matches drew versus 3.92 expected by the model. This merits tracking
  in the UCL bucket, not importing a Premier League draw correction.
- The selective research calls hit 3/5 on sides and 12/16 on totals. On
  Wednesday, Lens won 4–0 and both Lens calls hit; Liverpool’s Over hit but
  the win call missed in Porto’s 2–1 victory. These calls were not positions.
- Carry forward the five Premier League clubs’ verified UCL kickoff dates
  in rest calculations where appropriate. Do not give score-only matches
  the same chance-quality or lineup weight as complete observations. Keep
  the champion and promotion rules unchanged; score the next true
  pre-kickoff UCL slate separately before reviewing any change.
