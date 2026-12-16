# Weekly football evidence review — 2026-12-16

[football-docs](https://docs.football/) displays v0.17.16 (last review
v0.17.12). The December 15 pipeline audit already checked its metric cards
against the provider references; the remaining source gap has not changed.
No live data capability or permission was added.

- [Opta's pass-model xA explanation](https://theanalyst.com/articles/what-are-expected-assists-xa)
  is distinct from [Wyscout's shot-linked xA](https://dataglossary.wyscout.com/xa/).
  Retain provider and definition with a value; neither reference establishes
  the model version of the saved FotMob field. These are public definitions,
  not free PL/UCL event feeds.
- [Sportmonks' lineup confirmation field](https://docs.sportmonks.com/v3/tutorials-and-guides/tutorials/lineups-and-formations)
  and [API-Football's lineup timing](https://www.api-football.com/documentation_v3#tag/Fixtures/operation/get-fixtures-lineups)
  document different confirmation and delivery behaviors. Both feeds
  require credentials; no live feed was measured. Verified official club
  and league observations are the next shadow test, not a new input.
- [Reep's CC0 identity download](https://reep.football/data/) provides exact
  ID bridges, not match data; the audited MW15 sample had six schedule-date
  discrepancies despite unique fixture IDs. Official schedule remains the
  authority. No provider IDs were replaced.

The Dec. 7 fast-break evidence remains a historical coverage check. No
permitted, timestamped new turnover-to-chance feed was established for both
PL and UCL, so no additional input or challenger is promoted. Keep the
source-permissions hold and assess the same hypothesis once enough
comparable pre-match evidence is available.
