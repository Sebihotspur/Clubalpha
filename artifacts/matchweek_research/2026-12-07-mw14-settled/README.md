# Premier League Matchweek 14 — settled forecast review

Ten immutable forecasts are matched to verified full-time FotMob scores, xG
and lineups. This is model accuracy, not paper performance. Sunday’s final
scores were [Everton 2–2 Fulham](https://www.fotmob.com/matches/everton-vs-fulham/2uevfp),
[Newcastle 0–1 Sunderland](https://www.fotmob.com/matches/sunderland-vs-newcastle-united/2wh5lv)
and [Tottenham 1–1 Arsenal](https://www.fotmob.com/matches/tottenham-hotspur-vs-arsenal/2sx06r).
The unchanged archived times remain the pre-kickoff cutoff, including the
Saturday fixture with a separately verified delay.

| Forecast / comparison | 1X2 hits | 1X2 Brier | O/U 2.5 hits | O/U Brier |
|---|---:|---:|---:|---:|
| Published model, all fixtures | 2/10 | 0.7026 | 6/10 | 0.2287 |
| Prior-only frequency (120 earlier fixtures) | 3/10 | 0.6801 | 5/10 | 0.2511 |
| Published model, nine Polymarket matches | 2/9 | 0.7011 | 5/9 | 0.2313 |
| Saved Polymarket no-vig, same nine matches | 2/9 | 0.7634 | 4/9 | 0.2369 |
| Saved Kalshi no-vig, all ten matches | 2/10 | 0.7708 | — | — |

Lower Brier is better. The prior uses 49 home wins, 36 draws, 35 away wins
and 56 Overs; no result from this slate enters the prior. The market
snapshots are early, not closing. Tottenham–Arsenal had no comparable
Polymarket book; no Kalshi totals benchmark was available in this sample.
Over and Under leans count regardless of pass; the two selective Over calls
hit, and the only selective 1X2 call (Newcastle) missed. None are positions.

- Five matches drew versus 2.83 expected draws summed across predictions.
  The model never ranked draw first. This explains much of the weak 1X2 hit
  rate, but ten matches are not enough to change draw weighting. Look for a
  repeat on future slates and track calibration rather than top pick alone.
- Everton–Fulham was more open than the Under lean: 4.20 combined xG. Spurs
  also led Arsenal on chance quality (1.51–0.92 xG), so Arsenal's miss was not
  simply bad finishing. Newcastle–Sunderland was a much narrower chance
  gap (1.28–1.02 xG); do not treat every miss as a team-strength reversal.

The Premier League learning set now has 130 frozen matches, separate from
Champions League evaluation. The scheduled UCL Matchday 6 slate remains
frozen and unchanged. Carry the verified domestic minutes into the next
eligible dated forecast; compare the UCL totals with the prior-only and
matched market benchmarks after those matches settle. No champion, sizing,
or accounting rules were changed.
