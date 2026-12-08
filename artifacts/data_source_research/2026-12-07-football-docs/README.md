# Weekly football evidence review — 2026-12-07

[football-docs](https://docs.football/) remains an index (v0.17.12 as
displayed at review), not live data access or permission to use a provider.
No software, credentials, or new dependency was installed.

## Candidate: shots created on fast breaks

[Opta’s primary event definitions](https://www.statsperform.com/opta-event-definitions/)
describe a fast-break shot as an attempt after a quick counterattack after
winning possession in the defensive half. The cached FotMob shot map uses
`FastBreak` as one `situation` label. A local coverage check of the ten
already-verified Premier League MW14 cards found a situation label on
283/283 shot rows and xG on 26/26 fast-break shots, across eight matches
with at least one tagged shot. Those tagged chances accounted for about
4.38 of 30.00 total shot xG in the ten-card sample. No raw rows were exported.
The label does not capture every regain, unsuccessful transitions, or high
turnovers. Do not substitute it for a press or possession-chain metric.

Do not add it to the engine now. If there is a permitted live source with
timestamped prior-match coverage, first freeze availability and assess one
opponent-archetype hypothesis: whether prior fast-break xG allowed in level,
11-v-11 play helps forecast side xG relative to the unchanged champion.
Measure side xG MAE and check 1X2 and totals Brier on held-out, time-ordered
fixtures; compare matches with the same provider coverage and shrink small
opponent buckets. This audit measures coverage only, not predictive value.

## Source permissions and coverage

- [FotMob terms, dated Oct. 22, 2026](https://www.fotmob.com/tos.txt) restrict
  automated/systematic retrieval and data reuse. Both scheduled workflows
  now hold network-enabled FotMob collection pending documented permission.
  Public viewing or cached availability does not grant redistribution or
  live collection rights.
- [StatsBomb Open Data](https://github.com/hudl/open-data) provides selected
  historical event and lineup data, not a free live PL/UCL feed. It asks for
  StatsBomb attribution and logo when sharing research based on its data.
  Useful for a separate historical check of turnover-to-shot sequences,
  not for filling gaps in the frozen live series.
- [football-data.org pricing](https://www.football-data.org/pricing) and
  [competition coverage](https://www.football-data.org/coverage) identify a
  free schedule and delayed-score option for PL/UCL. It requires
  [registration for match-data access](https://www.football-data.org/documentation/api)
  and is not a replacement for the shot-event or xG layer. No account was
  created. Individually verified official scores can be used only when the
  source and use are permitted; unverified inputs remain pending.
