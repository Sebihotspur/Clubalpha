# Premier League closing-odds benchmark

**Draft, offline evaluation only. The prospective test is inactive (0/100).**
This adapter is isolated in `evaluation/` and not used by inference, the paper ledger, the website, or a
scheduled job. It accepts local files and writes a review report to stdout.
It does not enroll fixtures, capture prices automatically, or record entries.

## Benchmark and reproducibility

Use Football-Data's [Premier League E0 CSV](https://football-data.co.uk/mmz4281/2627/E0.csv)
and exactly `AvgC>2.5` and `AvgC<2.5`. The [provider notes](https://football-data.co.uk/notes.txt)
distinguish closing from earlier columns. Both prices must be finite decimal
odds above 1. Invert each and divide by the sum of the two reciprocals.
This is a provider-reported average closing line, not a confirmed executable
quote or a timestamped T−15 order book. Same-time Polymarket/Kalshi quotes
remain a separate diagnostic and do not enter this evaluator.

The official Premier League schedule and regulation-time finals come from
the [league fixture snapshot](https://fantasy.premierleague.com/api/fixtures/),
not from Football-Data or the saved model result stream. Reconcile the
league fixture to Club Alpha's canonical match ID on season, round, ordered
team IDs and exact UTC kickoff. For E0's name fields use only the reviewed
[2026/27 team crosswalk](../evaluation/football_data_e0_2026_27_teams.json),
checked against the [league team list](https://fantasy.premierleague.com/api/bootstrap-static/).
Then match both ordered sides and the exact E0 kickoff, interpreting its
clock as Europe/London. The E0 full-time score must agree with the official
final. Keep source hashes, UTC observation times, official and canonical IDs,
and row-level reasons. A missing row or leg, a non-final, contradictory
identity/score, a duplicate, or an ambiguous join is not a forecast miss.
Reject all rows for a duplicate match; do not choose the most convenient one.

Example using retained local inputs only (replace the paths and use their
actual observation times). Add independently pre-pinned decision packet
hashes with repeatable `--forecast SHA256=PATH`; without them this is just a
coverage audit. A hash binds exact packet bytes, but does not independently
prove that a timestamp inside that packet is truthful.

```sh
python3 evaluation/evaluate_football_data_closes.py \
  --csv /local/E0.csv --odds-observed-at 2026-12-16T20:40:47Z \
  --league-fixtures /local/official-fixtures.json --league-observed-at 2026-12-16T20:54:53Z \
  --canonical-fixtures /local/fixtures.jsonl \
  --team-map evaluation/football_data_e0_2026_27_teams.json \
  --first-round 1 --last-round 15 \
  --forecast 05932b540e3e195c40ba3a3738871263f7d232bfa57a311f316c324cf53bb807=artifacts/matchweek_research/2026-12-10-mw15-prekickoff/decisions.json
```

In the Dec. 16 archival check, the adapter verified **150/150** official
fixtures and finals, with **150/150** valid paired closing quotes and **zero**
CSV row rejections or fixture exclusions. MW2–14: **130/130**; MW15:
**10/10**. Only the pinned MW15 packet was offered for retrospective scoring,
so those are the only ten Brier pairs (model **0.220158**, closing line
**0.230447**); the 140 other fixtures have no submitted calibrated packet
in that scoring run, not 140 missing odds. This small retrospective sample
does not validate profitability or count toward the prospective cohort.

| Retained input | SHA-256 |
|---|---|
| E0 CSV, through Dec. 14 | `945f5a52692e63ecbb6eb228ef0678b9302571b8328674b7c0d56b4be224a610` |
| Official fixtures snapshot | `77098d09cc2884d3f81ad8bd6c1ae0af8624f92206bb2426ddbefd8856a9128d` |
| Official team list snapshot | `a6fda4f1aa50b66ed8ecc0222f62e507caab15a8dcc73e912db08f8ba70f17f3` |
| Retained canonical fixture file already pinned by the MW16 manifest | `6df92a58b8d41475ab9285041bc26f91b7136353bccef609520b831b4d591d75` |

No raw odds or output reports are checked in. Football-Data describes its
data as intended for private individuals, not commercial or automated
training products. Confirm the use and storage rights for Club Alpha before
an operational test, automated collection or redistribution. The documented
FotMob collection hold still applies; this PR does not add provider access.

## Proposed 100-match lock — for approval, not enabled

**Proposed start:** January 1, 2027, **00:00 ET / 05:00 UTC**, conditional on
approval and verified access *before* that time. If either is missing, choose
a new future date for review. A fixture and its first frozen eligible
forecast must both be on or after the approved start. Never count MW16, a
pre-lock freeze, or any of the archival coverage above.

**Verified read-only:** The deployed dashboard bytes matched commit
`a22728162d8125fc24173854f53ee81895f0298f`. Its ten published MW16 calibrated
Over 2.5 probabilities, kickoffs and freeze timestamp
`2026-12-16T13:13:09.140461Z` matched the [decision packet](../artifacts/matchweek_research/2026-12-16-mw16-provisional/decisions.json)
(SHA-256 `d40285b287e0de4d9bec39223a0b90fa2bf2544cccbd898de45f37ee75c2a2f2`).
The [contextual manifest](../artifacts/contextual_interaction/2026-12-16-mw16-provisional/manifest.json)
names inference source commit `fc8417983ffb712263ea607d23f0348029ebd8ca`.
That commit's `clubalpha/`, `research/`, `scripts/` and `config/` trees match
the published-output commit. Offline CPython 3.9.6 replay with the pinned
inputs reproduced all ten baseline/context forecasts byte-for-byte and all
ten calibrated decision records after removing only the replay timestamp.
The deployment/output checks do **not** attest the original launch receipt,
dirty state, runtime, or source-level first-pull times independently.

**Inference to approve:** Commit `fc8417983ffb712263ea607d23f0348029ebd8ca`
and its exact tracked configuration; reproduce the verified runtime. Keep
`clubalpha_fixture_state_v1` (60/30/10), `clubalpha_squad_selection_v2_locked`,
`clubalpha_player_quality_v2`, `clubalpha_prediction_lab_v0` with
`clubalpha_goal_model_2026-08-24_v0`, `clubalpha_contextual_interaction_v1_shadow`,
and `clubalpha_decision_policy_v1` unchanged. The calibration is
`clubalpha_fixture_calibration_v1` dated Dec. 7, trained on 130 MW2–14
matches, **calibration SHA-256**
`3f0582bb038db6936ba17ce4dd2a0db7f05fde0bf2bc9b3f67c41eec614a8c5c`.
The output to score is the first verified frozen provisional packet's
`calibrated_probabilities.over["2.5"]`, including model passes. A final
lineup update or new price does not replace that probability.

**Cutoff and input rules:** For each slate pin official fixture IDs,
ordered teams and kickoff; the fixture list, cached Club Form, historical
fixtures/residuals, component scales and goal model in the
[baseline manifest](../artifacts/current_matchweek/2026-12-16-mw16-provisional/manifest.json);
officially observed availability or explicitly projected squad/Player Alpha
grade and projected-minute evidence; the contextual style snapshot, supported
prematch load, both prediction manifests, settings, and calibration above.
Pin the actual inference command/runtime, source/version, retrievable file
hashes, source event and observation UTC, and the original archived forecast
hash and receipt. Require every source observation and event used to be
available by that slate's actual recorded UTC freeze. The provisional
forecast must be frozen before the earliest original or verified revised
kickoff for the fixture; record later reschedules separately and hold schedule
mismatches for review, not for backdating. No model or input-policy tuning
during the test. Mark missing/stale context, lineup or player metrics
explicitly. Do not treat unknown as zero, fill with post-freeze evidence, or
quietly substitute a different definition. Existing model fallbacks stay
unchanged and must be declared in the manifest; unverifiable identity,
training/calibration version, timing or required input provenance is an
eligibility exclusion. The MW16 replay used only retained bytes; it does not
verify a fresh provider pull or guarantee future coverage.

**Scoring and denominators:** Take the first 100 distinct eligible fixtures
in kickoff UTC / canonical ID order, decided without using result or market
coverage. Record every eligibility exclusion. Score the model and the fixed
E0 market-average series only on the exact same paired official finals.
Primary score is binary Brier, mean of `(p_over − actual_over)^2`, over 2.5
meaning at least three regulation goals. Show the rolling 30 **paired** games,
full paired Brier, hit rates, sample sizes, registered/enrolled fixtures,
verified finals, missing prices and exclusions separately. Keep the first
verified post-match E0 pair with its dated snapshot and never replace it with a
different series or reconstruct a missing close from later quotes. Corrections
require explicit, independently verified audit history; they do not silently
alter the original snapshot. No exchange fallback or substitution.

**Unverified / approval pending:** Actual unattended freeze invocation and
per-source availability provenance, continuing provider permission/coverage
and snapshot retention, and the future effective date. The adapter verifies
archived inputs for evaluation; it does not activate or own a lock, collect
odds, change an alert, or create a forecast. The user must approve a reviewed
lock and date before any enrollment. **Current count: 0/100.**
