# Premier League Matchweek 16 — provisional forecast

The locked model froze 1X2 and Over/Under 2.5 for all ten December 19–21
fixtures at **13:13:09 UTC on December 16**. Ordered team IDs and kickoff
times matched the [league's MW16 schedule](https://fantasy.premierleague.com/api/fixtures/?event=16)
(response SHA-256 `9046f77358ec30489f11f749ee7cf592ce1a5f17ecbb63b6e5bdfac679d3bbaf`).
Recheck Chelsea–Villa if the league [announces a time change](https://www.premierleague.com/en/news/4743152/fixture-amendments-for-premier-league-matches-in-december/).

Model source checkout: `fc8417983ffb712263ea607d23f0348029ebd8ca`.
The baseline manifest pins the cached Club Form, fixture, historical and
projected-XI inputs; the contextual manifest pins the frozen style snapshot.
The [decision packet](decisions.json) pins the Dec. 7 Fixture Calibration v1
and decisions config. The retained local Player Alpha grade input SHA-256 is
`9a0b62b97d80e59b240a212c08b65b5c872ae5d4bc9b9001f88051072fad7251`.
This archived slate reproduces the Dec. 15 local preview's ten forecast
rows without changes to probabilities or football calls.

**Evidence limits:** this is a cache-only freeze, not a refreshed foundation or
confirmed lineup check. The last fully integrated PL process evidence is
MW14; the official MW15 score-only stream does not supply xG, starters, or
minutes. Availability and workload are based on retained inputs and are not
validated for matchday. The old cached rest diagnostics do not imply that
an intervening match was observed or that a team is fully rested. No
network requests to FotMob, new data rights, or live odds drove the forecasts.

The provisional model calls are Arsenal win **60.0%**, Bournemouth win
**55.1%**, Brentford win **45.2%**, and Arsenal–Manchester United Over 2.5
**58.9%**. The others have their pass reasons in the packet. These are
forecast flags only: none is final-check eligible or approved for paper.
The existing Arsenal-only review remains separate; it needs the confirmed
lineups and a fresh quote at the scheduled Sunday check. The Dec. 7
calibration, Player Alpha, 60/30/10, prospective test status and risk rules
are unchanged.

The separate December 16 early price snapshots matched 9/10 Polymarket
1X2 and totals markets (Chelsea–Villa missing) and 10/10 Kalshi 1X2 markets
(no matched Kalshi totals), at 13:14:07 and 13:13:53 UTC respectively.
They are neither closing quotes nor approval prices; no price was imputed.
