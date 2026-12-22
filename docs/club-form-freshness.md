# Phase 1 — Premier League Club Form freshness (review only)

## Failure reproduced

The actual published MW16 pipeline was `research/current_premier_league_alpha.py`
→ `research/build_current_matchweek_v1.py` →
`research/run_contextual_next_round_v1.py` →
`research/build_matchweek_decisions_v1.py`. The Dec 16 baseline manifest pins
the Dec 10 Club Form file (`1e9c7b510191e3e9d8c4afed32232fcf6e0b6516f20a3020822476a723650318`),
identical to MW15. Its retained observations contain 140 current PL matches,
latest kickoff Dec 6 at 16:30 UTC. The new projected-XI file had a Dec 16
date, but the original baseline builder validated only that date, not form
freshness. The MW16 README explicitly describes the upstream cache-only
freeze. MW15 scores went into the separate score-only stream; no current
process-stat refresh occurred. The old date-only `scripts/build_club_form.py`
cannot establish intraday knowledge or repair absent inputs on its own.

Thus there were two connected failures: missing upstream eligible process
evidence, followed by an explicit stale-artifact selection that the forecast
reader did not reject. The scoring code was not the cause. All 51 old Club
Form attack/defence/overall scores reproduced; all ten frozen MW16 baseline
predictions and the baseline report reproduced byte for byte.

## Refresh contract

Use `scripts/refresh_club_form.py` with **retained, permitted** snapshots only.
It has no networking or Player Alpha ingestion. Supply:

* `base_as_of`, `base_observations`, `base_forms`, `base_teams`, `base_squads`,
  `base_grades`: the last dated Form evidence and its unchanged universe. The
  old scored rows are reused as raw evidence; the old form itself is not used
  as the new score. Existing non-PL rows are carried unchanged as observations
  (the audit explicitly labels this PL-only refresh). Cross-competition
  gaps stay visible; this adapter does not refresh UCL.
* `canonical_fixtures`: canonical Club Alpha fixture registry; identity uses
  ordered IDs, not name matching. `league_fixtures`: fresh official FPL
  schedule covering all 380 ordered fixtures; `league_teams`: official FPL
  bootstrap snapshot with team IDs and codes. For final status, the league
  finished flag is authoritative; a provisional flag alone needs an
  existing independently verified club final with matching teams, score and
  time. `corroborated_results`: optional list of dated Club Alpha score
  packets with club final source URLs.
* `candidate_matches`: list of pinned [FPL Core Insights match CSVs](https://github.com/olbauday/FPL-Core-Insights/tree/main/data/2026-2027/By%20Gameweek).
  The adapter uses `tournament=prem`, `fotmob_id`, `match_id`, match URL ID,
  gameweek, ordered **team codes** (not FPL team IDs), actual UTC kickoff,
  `finished`, `stats_processed`, and both sides of the four existing metrics.
  Its `home/away_expected_goals_xg` is total xG, not non-penalty xG or xGOT.
  Source column definitions are in the [publisher's README](https://github.com/olbauday/FPL-Core-Insights/blob/main/README.md).
  All four paired numerical inputs must be populated, finite and
  nonnegative; counts must be integers. A true numeric zero is valid.
* Every file record has `path`, `sha256`, `source`, `observed_at_utc`
  (timezone required). Candidate files also require `source_commit`. When
  verified, include `published_at_utc`; a git commit timestamp does not prove
  upstream publication or local observation. Do not rewrite capture times
  for historical replays. The official schedule must be at most 24h old
  relative to the cutoff; dates alone are insufficient. A played or
  published-after-cutoff input is not eligible.

Example (local only; paths are supplied by the operator's capture manifest):

```sh
python3 scripts/refresh_club_form.py \
  --captures /local/captures.json --cutoff-utc 2026-12-21T20:08:27Z \
  --output-dir /local/new-dated-refresh --research-only
```

Always build in a new directory. A missing final/metric, conflicting
identity, duplicate, unresolved old kickoff, stale schedule or late capture
blocks the refresh and writes a named failure in `refresh-manifest.json`;
no new `club_form.jsonl` is produced. Postponed/unscheduled and unfinished
fixtures are excluded, not converted to 0–0. A revised official kickoff
must match the candidate; preserve the canonical match ID. Valid overlapping
rows do not duplicate evidence; a later revision to an already retained
metric is logged and the original stays intact pending explicit review.
This is not a historical correction mechanism. The manifest binds the new
scores, raw/scored observations, config, league policy, inputs and cutoff
with hashes.

The code then calls the existing `score_match_observations` and
`build_club_forms` across the original 51-team universe. No form weights,
60-day half-life, peer normalization, opponent adjustment, league offsets,
confidence, availability rule, Player Quality, History, or fixture-state
60/30/10 settings changed.

For a **new** PL baseline, the actual `research/build_current_matchweek_v1.py`
now requires `--club-form /local/new-dated-refresh/club_form.jsonl`,
`--form-refresh-manifest /local/new-dated-refresh/refresh-manifest.json` and
`--cutoff-utc` matching the refresh exactly, in addition to the usual
fixture/Alpha/History/config inputs. A missing or mismatched manifest, cutoff,
hash, config, score coverage or official target schedule blocks the run.
`--research-form-refresh` explicitly labels a local research-only output.
The restriction is now also carried by the form rows, baseline predictions,
contextual transform (including nested outputs), calibration and manifests.
The decision CLI and policy, official freeze, market gate, registered
forecast archive, public source readers and publisher reject research-only
forecast artifacts before decision creation or publication. Adjacent
manifest/report restrictions are checked even if individual rows were compacted.
Ordinary legacy calibrated shadow forecasts remain valid. The current
FPL Core adapter is hard-held in research mode: even a nonempty
`--permission-reference` is only evidence for review, not clearance. Once
appropriate permission or a separate authorized source is reviewed, a
reviewed implementation change must explicitly clear the hold, rather than
editing a JSON flag. An operational run must still precede target kickoff.
The old PL replay path is intentionally explicit:
`--replay-manifest <original frozen baseline manifest>` requires every
input hash and the original prediction/report hashes to match. UCL callers
are unchanged.

The operator must supply a refreshed, captured league schedule and candidate
files for each cycle. No network collector, scheduler or alert was enabled;
no paper decision criteria changed or production publisher invoked. Do not turn an old file into
"fresh" by copying it or changing its timestamps. A failed refresh is a
data blocker, not a football pass.

### Dec 22 follow-up: fail closed on missing provenance

The independent review of `b615caa` (`forecast_boundary.py` blob
`912926e9d3d7df1321fefdc2bda9160d1c721f55`) reproduced a synthetic packet
with a nonexistent linked contextual forecast and a non-SHA `test` receipt.
The marker guard skipped unavailable sources. No production incident was
observed. This follow-up closes the evidence hole without changing football
probabilities, the paper gate criteria, or historical packets.

New decision packets keep the existing flat six-source `provenance` map
(baseline, contextual, prematch load, calibration and two locked configs).
They additionally carry `decision_provenance_version` v2, explicit required
`provenance_roles`, and `forecast_receipts` pinning both manifest/report
pairs plus the dated Form refresh receipt. The actual contextual writer
now emits its input/output manifest before decisions are built. The writer
validates the source and receipt bytes, canonical repository-relative paths,
all required baseline/context input links, the contextual-to-baseline link,
Form file/hash/cutoff and the existing reuse-clearance verifier. It consumes
the verified primary inputs, checks that the receipts have not changed
before writing, and rejects inconsistent fixture IDs/identity. New
operational packets require a complete permitted Form receipt; current
FPL Core and unknown source versions are blocked by the existing verifier.
Keep FotMob preferred if an appropriate reuse grant is documented; no
outreach, paid subscription or automated collection is performed here.

The public site readers and market gate's saved-packet loader verify source
files and all SHA-256 receipts before use, and reject missing or mismatched
bytes or any restricted source/sidecar. Site build failure prevents the
publisher from contacting Vercel. A SHA-256 establishes byte integrity,
not licensing, author identity, or football evidence quality. For new runs,
retain the exact local manifest/report and receipt files with the forecast
and do not rewrite them after the decision packet is sealed. Later
publication metadata belongs in a separate dated receipt; do not amend a
hash-pinned pre-decision manifest. No raw caches are added to the site.

The eight existing MW9–16 decision artifacts have an explicit path-and-byte
SHA-256 legacy list. All eight have their six original sources present and
matching plus valid forecast manifests/reports and contextual baseline
links. They remain readable without fabricating a new v2 receipt or
requiring newly captured raw legacy inputs. A copied/mutated packet, a
missing source even for a listed historical control, or a future unversioned
packet fails closed. Historical forecast-only replays retain their existing
manifest/hash verification. No historical decision or forecast bytes were
changed. This is a draft review fix only; no deployment or paper entry.

## Candidate evaluation, local Dec 21 cutoff

Pinned revision: [d05b3f144e4739258af1fc03829895ba8ba208a3](https://github.com/olbauday/FPL-Core-Insights/tree/d05b3f144e4739258af1fc03829895ba8ba208a3/data/2026-2027).
Downloaded Dec 21, 20:03:24 UTC; league schedule/team snapshot observed
20:03:31 UTC; cutoff 20:08:27 UTC. Commit metadata is 17:03:32 UTC; exact
original upstream publication time is unverified. These captures cannot
establish what would have been known on Dec 16. The pinned 44 match rows
from GW14–16 include 30 PL rows and 14 excluded other-competition rows. Of
29 candidate PL finals, 19 were new and complete, seven matched retained
observations exactly, and three had metric revisions (retained unchanged).
One in-progress fixture stayed unscored. The 380-fixture reconciliation
found 159 eligible official finals, 140 retained and 19 appended, zero
missing finals. GW16 player match sample: 492 rows, 356 joined to nine PL
matches by source match ID; populated fields vary, and no player rows are
used in the refresh or Player Quality.

**Rights and provenance (rechecked Dec 22):** FPL Core is FotMob-derived, not independent
validation. GitHub repository metadata returned `license: null` and the
root file listing contains no LICENSE file. The publisher describes its
data schema but no upstream redistribution grant was verified. The
[FotMob terms dated October 22](https://www.fotmob.com/tos.txt) require express
written consent for data reuse; the [Fantasy Premier League terms](https://fantasy.premierleague.com/help/terms)
also restrict automated extraction and commercial use. The [league's data
permissions guidance](https://www.premierleague.com/en/news/102426) directs
match-data permission inquiries to Football DataCo. Public access and
schema compatibility do not establish rights. The
[existing source permissions hold](adaptive-learning-loop.md) still applies;
public availability is not permission for ongoing collection or reuse in
Club Alpha. The study is local research only. No raw feed, player records
or output forecast is committed or redistributed. We need documented
appropriate upstream/reuse permission or a permissible equivalent feed
before activating this path. UCL/foreign form, confirmed availability and
MW17 projected minutes require separate verified evidence.

For the fixed-input sensitivity check, run
`research/replay_club_form_refresh.py --reference-root <original archive checkout> --refresh-dir <local refresh> --match-id 5795584 --output <new local json>`.
It uses the actual baseline simulator, old contextual overlay and Dec 7
calibration, without running decision logic. It holds the Dec 16 *MW16*
projection and Dec 10 history fixed; it is not an authentic newly
projected MW17 slate and cannot be used as a frozen forecast or entry.
Detailed raw traces, hashes and audit output are retained in the local
research folder, not the PR.

## Phase 2 handoff — no implementation in Phase 1

Keep Form at 60% of the fixture, Player Quality at 30%, History at 10%.
Test the refreshed form-only baseline, the current locked external overlay,
and integrated opponent-specific tactics at 20%, 30%, and 40% **of Form**
(respectively 12%, 18%, and 24% of the total fixture signal). Disable the
external overlay in all integrated variants. Keep the same team universe,
player/history inputs, chronology and fixtures; normalize tactical features
on training matches only. Use dated team style profiles, shrink sparse or
stale and opposition-mismatched evidence toward neutral, and update only from
earlier matches. Fit on earlier slates, freeze rules before later unseen
slates. Compare paired log loss, Brier and calibration/reliability with
coverage and uncertainty; no promotion based on one weekend or P&L.

Source jobs are deliberately separate:

| Source | Use | Status |
|---|---|---|
| FPL Core Insights | PL match-level Form candidate | Locally tested; permissions and retrospective availability before Dec 16 unverified. Player schema only inspected. |
| [Pitch Replay](https://github.com/Sujar-Henry/pitch-replay) | Offline visualization and measurement | Docs examined; not installed or executed. Not a footage provider. |
| [SkillCorner open tracking](https://github.com/SkillCorner/opendata) | Continuous tracking smoke test | Docs examined; use an open match, not current EPL. Distinguish detected vs extrapolated positions. |
| [StatsBomb open data](https://github.com/hudl/open-data/tree/master) | Events, lineups, selected 360 snapshots for definitions and labels | Docs examined; no continuous tracking inference or cross-match ground truth. Follow source terms and attribution. |
| [DataHub EPL](https://datahub.io/football/english-premier-league), [Kaggle results archive](https://www.kaggle.com/datasets/marcohuiii/english-premier-league-epl-match-data-2000-2025) | Historical results and box-score baselines | Deferred; identify shared upstream before claiming independence. Not xG/big-chance data. |
| [Kaggle player stats](https://www.kaggle.com/datasets/sananmuzaffarov/epl-202526-player-stats-gw131), [Kaggle FPL snapshots](https://www.kaggle.com/datasets/calvinrostanto/fantasy-premier-league-2025-2026) | Player reference snapshots only | Deferred; not inference and no retrospective form from season sums. |

First offline pilot: select a 60-second continuous interval from SkillCorner
open match `1925299` in an opponent buildup phase. Its documented 10 Hz
sampling implies up to 600 frames (count actual frames, do not assume).
Use the Pitch Replay importer/renderer and retain game, period, pitch
dimensions, direction, frame timestamps, 11v11 eligibility and score state.
Predefine a defensive-line height measurement: median distance in metres
from own goal line of the identified deepest outfield defensive line, only
in opponent buildup with the entire identified line and ball detected and
valid coordinates. Distinguish visible shape from estimated shape; record
eligible frames, measured frames, excluded frames by cause, median/IQR of
line height, and estimated-position counts separately. Never treat an
off-camera player as observed. If no complete line is measurable, report
unknown rather than force a statistic. Use StatsBomb snapshots/events only
for definition/label cross-check on the same match if available. No pilot
results or measurements yet: Phase 2 remains scoped, not built.

For a real Spurs match, we need the exact fixture's dated, legally usable
broadcast footage (with visible players, time and calibration landmarks) or
appropriately licensed continuous tracking, synchronized game clock, score
state and substitutions/red cards plus direction/roster identity. A public
replay tool and unrelated open tracking do not provide this. No player-grade
changes, weight changes, benchmark enrollment, live paper calls or deployment.
