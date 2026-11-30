# Champions League Matchday 6 — early shadow forecast

Frozen on November 29, 2026 ET (November 30 UTC), ahead of all 18 December
8–9 fixtures. Schedule checked against the [UEFA fixture list](https://www.uefa.com/uefachampionsleague/news/02a8-2174c9e9019d-f909a77bd77a-1000--2026-27-champions-league-all-the-league-phase-fixtures/).
The frozen cycle with exact timestamps, source hashes, pass reasons and
lineup coverage is in `reports/ucl-alpha-cycle-2026-11-29-md6-early.json`.
The underlying 60/30/10 and contextual runs are in `artifacts/current_ucl/`
and `artifacts/contextual_ucl/` under the same dated name.

- The shared form rebuild included 90 current UCL league-phase matches, 120
  current Premier League matches and 404 foreign domestic matches across 15
  leagues (379 with target-club player detail). Matchday 5 contributes team
  evidence, not scored forecasts.
- Projected-XI Alpha rated 34 of 36 clubs. Sabah FK and Shakhtar Donetsk
  still lack a usable projected-XI grade; their lineup contribution stays
  neutral. Lineups are projections made ahead of another domestic weekend.
- Five 1X2 and 16 totals leans pass the research screen. None are approved
  paper positions. No executable prices or market edge were assessed in
  this forecast release.

The model's most likely total is Over 2.5 in all 18 fixtures. For a comparison
at settlement, hold the pre-slate baselines fixed: unconditional Over 2.5
at 62/90 (68.9%), and 1X2 at 48/90 home, 11/90 draw and 31/90 away.
On the only previously scored UCL slate, the model's totals hit rate tied
the unconditional prior (14/18), but its Brier score was worse
(0.1852 vs. 0.1742). Do not promote the goals model on the strength of the
early forecast. The model, new baseline and any verified market snapshots
should be compared on the same fixtures after kickoff without rewriting this
record.
