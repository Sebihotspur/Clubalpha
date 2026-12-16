# Premier League forecast audit

## What actually serves production

Verified December 14, 2026. Vercel deployment `dpl_Ge3D4DsNod1VTeKs71gusnQAvcym`
was READY, target production, created December 13 at 08:36:58 ET, with the
`clubalpha-club-form-v1.vercel.app` alias and `web/public` output directory.
The **Clubalpha research and forecasts** scheduled job
(`clubalpha-research-and-forecasts`, regular runs at 08:15 and 17:15 ET) ran
`web/scripts/publish_if_changed.py` from `codex/squad-selection-v2`. It builds
the public directory, tests it, and uploads a staged copy with the linked
Vercel CLI. It does not publish on every GitHub push. GitHub reported zero
Actions workflows at inspection. The separate paper-performance task does
accounting; it does not deploy.

Vercel's CLI metadata didn't supply a Git commit for this staged upload.
Independently, HTTP response bodies for all three public JSON assets matched
`git show 4b4560edc83963bb12249338ea47db701118cb91:web/public/data/<asset>.json`
byte for byte. That was the deployed content's source commit, not a Git
deployment identity asserted by Vercel. The GitHub default branch `main`
pointed to `2e79b500` at inspection; the source branch has since received
the next dated accounting snapshot. The audit PR itself is **not deployed**.

| Published asset | SHA-256 |
|---|---|
| dashboard | `8344b51abc724671548591439477c1d9e6a5da32cd66e1e836526e6640f85b42` |
| matchups | `31a0d7c78a0d33e5297225ac70f8e145e7cdd20289fa5ddf61d49cce66b947e6` |
| site | `adff1016973d4c8e8a095bf8fafeeb7859f3a954854fd5e9519547e2a64fb7a7` |

## Real trace: Manchester City–Chelsea, fixture 5795563

Times are ET. Dates named in snapshots are not substitutes for source pull
timestamps. The match kicked off December 12 at 12:30 p.m.

| Link | Timestamp and evidence |
|---|---|
| Fixture and source data | [League schedule](https://www.premierleague.com/en/news/4743152/fixture-amendments-for-premier-league-matches-in-december/). The saved baseline manifest hashes the cached fixture list, club form, historical data, exact configs and Alpha snapshot. The original source-by-source pull times, collection environment, and definitive grade file used for the projection are not pinned in this historical manifest. |
| Player grades and projected XI | December 10, 08:19:50, `reports/premier-league-alpha-snapshot-2026-12-10.json`: `clubalpha_player_quality_v2` and the saved selection version. Haaland: 90 projected minutes and Alpha z 0.623; Chavarría: 85.033, no saved Alpha or pillar grades. Overall Alpha covered 99.03% of City's projected squad minutes versus 81.97% for Chelsea. The printed XI rows add to 798.937 and 793.182 minutes; the coverage denominator is the full 990-minute squad. No per-player **raw metric** population can be inferred from those display rows. |
| Baseline and context | The committed prediction bytes reproduce from the archived local inputs; all 10 baseline and contextual forecasts match their SHA-256s. For this fixture baseline P(Over) was 61.186%, contextual 61.534%. The style packet and locked context configuration reproduce that change. |
| Calibration and freeze | Decision packet December 10, 08:21:07; contextual manifest freeze 08:21:17. Dec 7 Fixture Calibration v1 trained on 130 games, SHA-256 `3f0582bb038db6936ba17ce4dd2a0db7f05fde0bf2bc9b3f67c41eec614a8c5c`. Calibrated H/D/A 50.9971/27.3282/21.6747%; Over 58.2418%. Replayed all ten decisions identically except the deliberately new replay timestamp. Code at archive commit `becda0f` reproduces these layers (the latest prior inference code commit was `b9f03c2`); the original launch receipt/dirty-state and runtime weren't archived. |
| Prices | Polymarket December 10, 08:21:59 and Kalshi 08:21:54 saved. Polymarket Over ask 68¢, 1¢ spread, $2,734.688 top-ask notional. Early executable capture, **not closing** and not evidence of a matchday gate or approval. |
| Confirmed XI and Dot | The [club team sheet](https://www.mancity.com/news/mens/manchester-city-v-chelsea-team-news-and-tactics-63932686) on December 12 confirms Semenyo started despite the earlier availability flag. The target Dot alert was 11:15 a.m. We have no Clubalpha fetch/check timestamp, pre-kickoff final refresh, or Dot delivery receipt. The club article is evidence about the team sheet, not evidence that Clubalpha checked it. |
| Paper decision | The provisional forecast flagged the Over. No contemporaneous paper-gate observation/decision trail or specific approved entry was found. Status **unverified**, not a retrospective price rejection, pass or entry. |
| Result and website | [League's official fixtures/results](https://fantasy.premierleague.com/en/fixtures/manageCookies) and [club full-time report](https://www.mancity.com/matchday/fixtures/mens/2026/premier-league/man-city-v-chelsea-12-dec-2026): 3–3. The current public ledger showed no result. Its decision-slate join only consumed the contextual stream, which requires complete process data, not official score evidence. The PR adds the separate score join without feeding those scores into model training. |

Reproduce on the host retaining the hashed local inputs (no collection and
no writes to the original archive):

```sh
python3 research/replay_pl_forecast.py --source-root /path/to/clubalpha-squad-selection-v2
```

In the in-repo MW15 replay, the official list has 10 fixtures: 10 frozen
forecasts, nine confirmed finals at the December 14 12:57 ET check, one
then scheduled (Hull–Spurs). Five of nine model 1X2 leaders and eight of
nine totals directions were right; all three selective calls happened to hit.
The Arsenal win and the two Overs have named missing final-check/gate evidence
and no decision timestamps. No verified close or Dot delivery is claimed.
The replay is explicitly not in the prospective test or the entry journal.
The review build also reads the base branch's later official league score
packet for Hull–Spurs. The Ledger shows all ten official finals while
preserving the original nine-final replay and its three unverified calls.

## Next live slate, after review

The commands below are file adapters for the existing jobs, not replacement
schedules. Use one journal directory (`artifacts/fixture_audit/premier-league`).
Never put private messages, user identities, tokens, cookies, or raw restricted
feeds in it. Apply the existing provider-permissions hold. The packed source
references must contain permitted artifact locations, SHA-256s and true
observation/pull times; archive input files in access-controlled storage if
they can't be redistributed. A path/hash without retrievable inputs is not
reproducibility. The exact previously used projection script requires
authorized source access or verified cache-only inputs.

1. Register the official schedule before the first alert via
   `python3 scripts/fixture_audit.py register-schedule --input schedule.json`.
   The input contains `round`, `season`, league `source_url`,
   `observed_at_utc`, and all ten fixtures with stable integer `match_id`,
   `kickoff_utc`, `home_team`, `away_team`. A missing forecast still has a
   schedule row and counts against completeness.
2. Obtain team news 12–24 hours before kickoff. Submit the individually
   verified evidence via `record --match-id ID --kind team_news --input FILE`.
   Both squad statuses belong in the evidence where available, with a
   `source_at_utc`, `source_url` and `lineup_kind: projected`. A stale
   report or a missed window is not a pass. Use `--audit-projection` on
   `research/current_premier_league_alpha.py` to capture complete projected
   minutes and metric keys from the **actual** grade rows. A null means the
   player was ungraded. The main Alpha output and model remain unchanged.
3. Use the existing baseline/contextual builders (pass `--audit-manifest`
   to `research/run_contextual_next_round_v1.py`) and
   `research/build_matchweek_decisions_v1.py --audit-inputs INPUT.json`
   for the original PL slate. The input bundle has `schedule`, `sources`
   (each `name`, repo-relative `path`, `sha256`, `source_url`, `source_at_utc`),
   `manifests` (paths and hashes for baseline and contextual manifests with
   their input files), and `projection_audit` (the hashed sidecar path).
   Include the grading input, run configs, prediction configuration, style
   snapshot and goal model in the source closure. The builder checks source
   hashes and fixture counts without changing inference. Persist the bytes,
   snapshot commit, inference fingerprint, interpreter and invocation.
4. At T−75 the **existing private Dot scheduler** should read
   `python3 scripts/fixture_audit.py dot` and send each due batch once,
   deduplicated by `batch_id`. It includes all registered simultaneous
   fixtures even if they have no forecasts or all calls pass. It must not
   wait for lineups. After sending, record a `notification` event per fixture
   with batch ID, `channel: private_dot`, `scheduled_for_utc`, delivery timestamp
   and a hashed opaque receipt. On failure record failure; a scheduler
   run log can distinguish `not_run`, `failed`, `late` and no observed job.
   The current Dot job's configuration/connector and delivery state were
   not accessible, so it is **not yet verified to read this payload or
   return receipts**. Do not start a parallel notifier. Test one batch on
   the existing job after review, including the no-lineup/no-call path.
5. Clubalpha picks; the market does not vote. The existing job reports the
   frozen model flags at T−75 even if the official XIs are pending. Once both
   XIs and **one** executable pre-kickoff quote are verified, run
   `scripts/build_market_gate.py --fixture-audit <journal-dir> --audit-report <new-file>`
   on the final model check. Either venue alone is enough. An unchanged
   model-cleared call can be offered for approval even if the raw edge is
   negative or the books disagree. Spread, depth and timestamps still verify
   that the quote is executable; the old edge and agreement checks remain
   separate diagnostics. A missing check is not a pass, and a changed call
   cannot silently replace the immutable forecast.
6. Ask once per call, with the pick, model probability and venue/ask. The
   existing Dot flow can read `approval_requests` from the status command
   when the final evidence is ready, including after the T−75 update;
   deduplicate by `decision_id`. Record the timely private approval with its
   `decision_id`, `binding`, timestamp and hashed receipt. No reply, no
   entry. The journal only books the approved call with the same checked
   lineup/quote evidence before kickoff; a replaced lineup or quote requires
   a new review. The clocks remain 15 minutes for a quote and 90 for an XI.
   The official ledger uses the existing suggested paper stake when available
   and the configured standard paper unit for other model-approved calls.
   The old ledger, value thresholds, standardized bankroll, and live risk
   rules are unchanged. No order is placed.
7. Record league-verified regulation finals separately from closing prices
   and append corrections with the preceding result event ID and a reason.
   Do not add a late forecast or infer a missing closing leg. The dashboard
   shows replay and append-only scores independently of the detailed xG
   stream. The existing publisher's production comparison must verify
   the live build before calling a final publicly posted. To count the
   posted results and name missing/mismatched IDs, pass independently
   retrieved production JSON to `fixture_audit.py status --production-dashboard FILE`.
   The publisher emits the source commit and hashes of its staged public
   assets on a verified deployment; save that output in the job log.

The historical 130 (MW2–14) is a reference, never a forward profitability
sample. The 100-game prospective test is **not started**. After review
of the input rights, production invocation and exact code/settings pin,
use `lock-test` with the reviewed lock and Dec 7 calibration file. It
requires the known calibration digest, an exact checkout pin, explicit
review reference, a future start and a single preselected closing venue.
Fixtures frozen prior to the lock can't enroll. Compare model and normalized
two-leg closing probabilities on identical games. The rolling Brier window
is 30 paired, chronologically ordered games; separately report both hit
rates, paired sample sizes, and the total enrolled, unsettled and unpaired
counts. Missing matches and odds are not ranked as misses or filled.
No tuning inside the test. The neutral-Player-Quality challenger remains a
separate later, preregistered experiment; it is not implemented here.
