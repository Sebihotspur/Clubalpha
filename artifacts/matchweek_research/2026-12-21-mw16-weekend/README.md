# MW16 weekend review — December 21, before Chelsea–Villa

Nine regulation finals independently corroborate the league's provisional
scores. All ten fixture identities match the Dec. 16 frozen decision
packet; the last fixture remains pending in this observation. See the
[score-only provenance packet](../../pl_website_scores/2026-12-21-mw16-weekend.json).
No forecast, market snapshot, training stream, or paper account is rewritten.

| Same nine settled fixtures | 1X2 hits | 1X2 Brier | O/U 2.5 hits | O/U Brier |
|---|---:|---:|---:|---:|
| Frozen calibrated model | 6/9 | 0.553527 | 5/9 | 0.237198 |
| MW2–14 historical frequency (130 matches) | 6/9 | 0.603721 | 1/9 | 0.274878 |
| Saved Polymarket no-vig (Dec. 16) | 6/9 | 0.468656 | 5/9 | 0.212356 |
| Saved Kalshi no-vig (Dec. 16) | 6/9 | 0.468941 | unavailable | unavailable |

Binary totals Brier uses (pOver − actualOver)²; 1X2 is the sum over three
outcomes. Lower is better. The same-game market benchmarks are the
timestamped *early* snapshots, not closing lines. Polymarket totals
normalize the two saved midpoints; Kalshi totals are not matched. The
historical baseline is 52 home wins, 41 draws, 37 away wins, 61 Overs.
The model and Polymarket both hit five totals, but the market's
probabilities scored better. Both markets also beat the model on 1X2
Brier despite the same number of correct leaders. This is only nine
games, not a durable signal or evidence of profitability. Both drafts
and the proposed 100-game experiment remain inactive.

## Research observations

- Eight of nine games exceeded 2.5 goals, against 4.74 expected from the
  model's summed probabilities (the individual calls favored five Overs).
  Review the goals environment across subsequent slates before suggesting
  a change.
- [Brentford–Newcastle](https://www.brentfordfc.com/en/news/match-reports-brentford-1-newcastle-united-4-premier-league-19-12-2026):
  a missed Brentford side call, but the home goalkeeper's dismissal
  changed the match before the equalizer. Do not use this as clean
  11-v-11 evidence for either team's archetype.
- [Bournemouth–Coventry](https://www.ccfc.co.uk/news/2026/december/19/afc-bournemouth-1-1-coventry-city-/):
  the home call missed after Coventry's late corner equalizer.
  The result alone cannot settle whether the attack/finishing prior was wrong.
- [City–Hull](https://www.wearehullcity.co.uk/news/2026/december/19/manchester-city-2-1-hull-city/):
  City won narrowly. Hull's late goal followed a goalkeeper giveaway,
  a concrete transition event, not proof of persistent counterattacking
  superiority. Both teams' repeatable process evidence remains incomplete.
- [Arsenal–United](https://www.manutd.com/en/matches/mens-team/arsenal-fc-v-manchester-united-premier-league-20261220):
  both model flags hit, but the requested final approval review had no
  contemporaneous receipt in the available log. It is not a paper entry.

Do not treat these score-only observations as xG, player-minute or completed
process-training cards. Retain the champion, Dec. 7 calibration and risk
boundaries; continue matched evidence collection after the last fixture.
