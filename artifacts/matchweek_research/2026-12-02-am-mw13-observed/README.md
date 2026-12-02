# Matchweek 13 — first observed result

[FotMob match card](https://www.fotmob.com/matches/coventry-city-vs-ipswich-town/2uof5c):
Coventry City 2–0 Ipswich Town on December 1, with 2.12–1.09 xG, 21–13 shots
and 6–1 big chances. Coventry created the stronger chances in open play
(1.86–1.05 xG); the Under result did not come from a low-chance game.
Brandon Thomas-Asante scored both goals and was one of four Coventry starters
missed by the projection (Coventry 7/11, Ipswich 10/11).

The **published calibrated** forecast narrowly leaned Ipswich (37.1% versus
35.0% Coventry) and Over 2.5 (55.8%), but passed on both. Its two leaders
missed. The uncalibrated base and contextual versions both led with Coventry.
The saved market consensus led with Coventry (42.3%) and Over (56.5%); the
historical baseline uses the 110 preceding completed forecasts' result rates
(43 home, 32 draw, 35 away; 52 Over).

| One settled fixture | 1X2 Brier | O/U 2.5 Brier |
|---|---:|---:|
| Published calibrated model | 0.6374 | 0.3111 |
| Prior-only baseline | 0.5569 | 0.2235 |
| Saved no-vig market (Polymarket) | 0.5000 | 0.3192 |

Lower is better. The market and the prior beat the calibrated side; for
totals the model beat the market narrowly but did not beat the prior. Keep
tracking close 1X2 reversals that coincide with lineup misses in the remaining
fixtures. One match does not justify a calibration or squad-policy change.
Nothing in this report is official paper or simulated bankroll performance.

The broad FotMob league endpoint returned HTTP 401. The existing result
collector used the public match card with full xG and starting XIs and kept
the match-level payload in the ignored cache for minute normalization on a
later foundation refresh. The broad foundation was not marked refreshed.
