# ADR 051: Log design: four layers, each with one job, one reader and one bound

> Note (ADR-053): Temporal was replaced by a Postgres queue; `temporal-worker` and `temporal_worker.py` below are now `job-worker` and `job_worker.py`, and the `temporal` container no longer exists.

Superseded in part by ADR-052 (the parts that name Loki and Grafana as the reader of layer 1; ClickHouse and the dashboard log tab replace them).

Status: accepted (decided with the user on 2026-12-13; built in plan `plan/20261213-1039-log-redesign`,
phases 1 to 6; the measurements after the change are in that plan's `reports/phase-07/measurements-after.md`)

## Context

A survey of the local stack on 2026-12-13 (about nine hours of uptime, `reports/survey/measurements.md`) found:

- Container stdout was mostly noise. The control-plane wrote 8,820 lines; 4,296 were `uvicorn.access` and 4,296 were
  `api.request.completed`, so every request produced two lines and neither had what an operator needs (the
  completed line had no method, path or duration; the access line had no correlation id). `GET /healthz`, called by
  the Docker healthcheck every 10 seconds, made 2,946 of the 4,322 requests. The temporal-worker wrote 726 lines,
  590 of them `httpx` info lines with a URL and a status and no duration. About 700 control-plane lines an hour with
  nobody using the stack.
- Nothing reached Loki. The last line in Loki was from 2026-11-22. The engine on this machine is Kiri; its container
  log files live elsewhere and are not JSON-per-line, while `fluent-bit` tailed `/var/lib/docker/containers/*/*-json.log`.
- `activity_events` held 31,316 rows (33 MB data, 19 MB index). A Vision session averaged 63 rows (31 over the last
  seven days) and five stages (`operation.prepared`, `operation.executing`, `edge.proposed`, `locator.verified`,
  `state.restore_started`) were about 18% of them without anything on the dashboard using them. The SSE route reread
  the whole history every five seconds.
- `audit_events` held 9,937 rows; 6,039 (61%) were `vision.operation_frame_read`, one row per frame the dashboard
  displayed, and each read first loaded the whole session snapshot.
- Passing runs kept a trace and a video by default (`playwright-4`: 183 files, 671 MB at 3.7 MB each, `playwright-5`:
  180 video files), which nobody opens for a run that passed.
- The artifact retention job (ADR-006) logged `artifact.retention.failed` every hour with no error type; 3,703 of
  9,570 `artifacts` rows were past `retention_until`, the oldest from 2026-08-22.
- There was no number for how long an API request takes, so no way to tell which of the slow steps (below) matters.

No ADR described the log design as a whole. Decisions about removing an audit row and changing the default
`ArtifactPolicy` needed one place to be recorded.

## Decision

There are four layers. Each has one job, one reader and one bound. A line belongs to the layer whose reader needs it;
it is not copied to another one.

| Layer | Job | Reader | Bound |
|---|---|---|---|
| 1. Container stdout (JSON, one line per event) | what happened and how long it took, to find a request or a session | an operator, in Grafana/Loki or `docker logs` | `json-file` with `max-size 10m`, `max-file 3` on every service of the four compose files; Loki `retention_period` 720h; info lines carry only what answers "which request, how long, did it fail" |
| 2. Activity timeline (`activity_events`) | milestones of a run or Vision session that the dashboard shows | the person watching the run in the dashboard | rows per session; SSE sends only new rows |
| 3. Audit (`audit_events`) | who changed or read protected data | a security reviewer | only actions that change data or read it deliberately; nothing per rendered thumbnail |
| 4. Artifacts (RustFS, `artifacts`) | evidence a failed run needs | a person debugging a failure | `retention_until` per row (ADR-006); the retention job deletes up to 100 expired rows an hour |

### Layer 1: stdout

- **Only project lines reach Loki.** `fluent-bit` keeps `redact.lua` and the `first_party_json` filter. Which files it
  tails and which parser it uses are the compose variables `CONTAINER_LOG_DIR`, `CONTAINER_LOG_GLOB` and
  `CONTAINER_LOG_PARSER` (defaults are Docker's; `.env.example` has the Kiri values). The `kiri_raw` parser in
  `observability/fluent-bit/parsers.conf` takes the JSON out of Kiri's binary frame (`{"timestamp":...}` to the last
  `}`). Loki itself logs at `warn`, and so does Temporal (`LOG_LEVEL: warn`).
- **Library noise is off.** `configure_logging` (`infrastructure/observability/logging.py`) sets `httpx` and `httpcore`
  to WARNING and removes the handler of `uvicorn.access` and stops its propagation. `uvicorn.error` and `fastapi`
  still go to stdout.
- **One request line.** The middleware in `main.py` writes `api.request.completed` with `method`, `route`,
  `path`, `status_code`, `duration_ms` and (added by the formatter) `correlation_id`, `trace_id`, `span_id`.
  - `route` is the full path pattern (`/api/v1/runs/{run_id}`); `path` is the real path without the query string, so
    one filters by pattern and searches by id. An unmatched request has `route = "unmatched"`.
  - `duration_ms` of a streaming response (SSE, the screen stream) is the time until the response headers are
    returned, not until the stream ends.
  - `GET /healthz` is not logged when it answers below 400.
  - A request that raises writes `api.request.failed` with `method`, `route`, `path`, `duration_ms` and `error_type`,
    never the exception text, and the client gets a 500.
- **Every error line has `error_type`.** Every JSON line with `level=error` from the control-plane and the
  temporal-worker whose `event` does not start with `uvicorn.` or `temporalio.` has `error_type` (the class name, no
  message). The only exception is the formatter's own fallback `logging.serialization_failed`.
- **Values are fields, not JSON inside a message.** The bridge processes used to put JSON in the message string; they
  now call `log_event`.

Control-plane and temporal-worker events kept (all through `log_event`, which runs `redact` on the fields):

| Event | Level | Fields beyond the standard ones |
|---|---|---|
| `api.request.completed` | info | `method`, `route`, `path`, `status_code`, `duration_ms` |
| `api.request.failed` | error | `method`, `route`, `path`, `duration_ms`, `error_type` |
| `vision.session.started` | info | `session_id`, `correlation_id`, `mode` |
| `vision.session.finished` | info | `session_id`, `correlation_id`, `state`, `duration_ms`, `operation_count`, `reason_code` (when there is one) |
| `artifact.retention.completed` | info | `deleted_count`, `failed_count`, `failed_by` (`"<ExceptionClass>/<uri scheme>"` to count) |
| `artifact.retention.failed` | error | `error_type` |
| `workflow.outbox.published` | info | `published_count` (only when something was published) |
| `workflow.outbox.publish_failed`, `artifact.promotion_failed`, `vision.debug_evidence.expiry_failed`, `checklist.analysis.batch_crashed` | error | `error_type` |
| `vision.debug_evidence.expiry_completed` | info | only when something was overdue |
| `vision.worker.rejected`, `vision.worker.transport_failed`, `vision.operation.failure_stage`, `vision.codex.stale_response`, `runner.request.timeout`, `codex.handoff.failed`, `codex.heartbeat.rejected`, `codex.spool.read_failed` | warn or error | unchanged; failure diagnostics |
| `codex.process.rejected`, `codex.process.invalid_response`, `claude.process.rejected`, `claude.process.invalid_response`, `claude.process.proposal` | warn, info for `proposal` | the bridge's old JSON-in-message fields (`job_id`, `stage`, `outcome`, `reason`, `output_bytes`, `validation_paths`, ...); no prompt text and no model answer |

`artifact.retention.completed` is written every round, also when nothing was due: it is the hourly sign that the job
is alive. `vision.session.started` and `vision.session.finished` are the two lines that tie a session id to the
temporal-worker.

Playwright worker (`workers/playwright`) stdout, same JSON envelope, `session_id` on Vision lines:

- Kept: `runner.request.accepted`, `runner.request.preflight_completed`, `runner.request.rejected`,
  `runner.request.validation_failed`, `runner.request.cancelled`, `runner.browser.started`, `runner.step.failed`
  (warn), `runner.execution.completed` (now with `duration_ms`, from receiving the request to having the result),
  `vision.request_completed`, `vision.request_rejected`, `vision.operation.failed`, `vision.operation.result_read`,
  `vision.dom.page_text`, `vision.dom.coverage_limited`, `vision.dom.motion_regrounded`, `vision.state.mismatch`,
  `vision.clock.*`, `vision.evidence.*`, `vision.checkpoint.mismatch`.
- Not on stdout any more: `runner.step.completed`, `runner.evidence.collection_started`,
  `runner.evidence.collection_completed`. They remain as records in the run's `runner-log.jsonl` artifact.
- `vision.request_rejected` for `live_screen_stream` with `session_busy` or `session_unavailable` is logged at info.
  The dashboard reconnects the stream while a session is busy or closed; that is expected, not a warning. Other
  rejections stay warnings.

### Layer 2: activity timeline

`activity_events` keeps the milestones the dashboard shows and nothing it ignores.

- **Removed stages:** `operation.prepared`, `operation.executing`, `edge.proposed`, `locator.verified`,
  `state.restore_started`. The user chose on 2026-12-13 to keep only `operation.completed` and the other terminal
  operation states. No code writes them; the dashboard model still has labels for them so that stored sessions
  render.
- **`origin.observed` is one event per capture** with `metadata.origins` (1 to 100 entries, each checked as a
  `VisualExternalOrigin`), not one per origin. `progress_key` is `origins:<sha256 of the sorted list>`.
- **`operation.*` terminal stages carry `duration_ms`** (an integer >= 0): the time of the operation as the control-plane
  saw it.
- **Stages still written** for a Vision session (`domain/activity.py`, `_VISION_PROGRESS`): `queued`, `started`,
  `completed`, `unavailable`; `origin.observed`, `origin.observations_limited`, `origin.observation_unavailable`;
  `state.captured`, `state.restored`, `state.restore_failed`, `state.branch_unreachable`;
  `candidate.requested`, `candidate.received`, `candidate.unavailable`, `candidate.revalidated`,
  `candidate.revalidation_rejected`; `viewport.scan_ready`, `inventory.completed`; `action.recorded`,
  `edge.observed`, `edge.failed`, `edge.terminal`, `limit.reached`; `operation.completed`, `operation.failed`,
  `operation.rejected`, `operation.unknown`, `locator.unresolved`; `agent.step`; `draft.handoff`, `handoff.ready`,
  `handoff.unavailable`; and `codex.queued`, `codex.started`, `codex.image_requested`, `codex.validating`,
  `codex.completed`, `codex.failed`. Run activity from the workflow (`dispatch`, `completed`) is unchanged.
- **SSE reads only new rows.** `stream_activities` (`api/v1/routes/activities.py`) and the Vision session stream
  (`api/v1/routes/vision.py`) keep a cursor (the largest `occurred_at` sent) and each beat query
  `occurred_at > cursor - 10 s` (`STREAM_CURSOR_LOOKBACK`), run in a thread, and drop ids already sent. The ten
  seconds cover a row committed late by a slower transaction; the `seen` set removes the repeats. The list route
  takes `after` with the same meaning. Authorization is still checked every beat.
- **Two lines in layer 1 stand in for the removed rows:** `vision.session.started` and `vision.session.finished`.

### Layer 3: audit

- **Reading an operation frame writes no audit row.** `VisionResults.read_frame` in `application/vision_results.py` does one
  authorized lookup of the one frame (`SqlAlchemyVisualTraceRepository.frame`: one query, tombstones included) and no
  longer loads the session snapshot; it still enforces `deleted_at`, size and checksum. The user decided that
  displaying a thumbnail is not an auditable access; actions that change data keep their audit rows (frame delete
  requested, completed and failed, run creation, exploration requested and completed, and so on).
- **Replay still audits.** `vision.replay_frame_read` (`application/vision_replay.py`) is unchanged. It was outside the
  scope of this change and it is the replay of a stored session rather than the dashboard's own rendering; if its
  volume turns out to matter, decide it with its own data.

### Layer 4: artifacts

- **Default `ArtifactPolicy`** (`packages/contracts/.../execution.py`): `trace_on_success=False` and
  `video_on_success=False`; `screenshot_on_success=True` is kept. Failing runs keep trace, video and screenshot. Field
  names and `contract_version` do not change, only the default values, so fixtures that state their policy are
  unaffected. Playwright's `retain-on-failure` modes follow the policy in `execute.ts`
  (`playwrightEvidenceModes`).
- **Exception, pending the user's confirmation:** the verification run of an approved draft
  (`application/generation.py`, `DecideGeneratedDraft`) sets `trace_on_success=True`, so a passing verification run
  keeps its trace. If the user does not want the exception, remove that argument and its test
  (`test_the_verification_run_keeps_its_trace_when_it_passes`).
- **The retention job works again.** The 12 rows that never expired were `file://` artifacts of the old local runner;
  `RustFSArtifactStore.delete` rejects every non-`s3://` URI, those rows sorted first (oldest `retention_until`) and
  failed every round. `ArtifactExpiryStore` (`infrastructure/workflows/temporal_worker.py`) now sends `file://` to
  `VerifiedLocalArtifactPort.delete` (only inside `<root>/<run_id>/`, a missing file counts as deleted) and the rest
  to RustFS. Order is unchanged: bytes first, metadata after. `retain_days` and ADR-006 are unchanged; each round
  deletes at most 100 rows.

### Correlation

A request or a Vision session can be followed through every service by its id:
`{service=~"auto-at-.+"} |= "<id>"` returns control-plane lines (with `path`), temporal-worker lines
(`vision.session.started` and `vision.session.finished`) and playwright-worker lines (`session_id`). The
`X-Correlation-Id` header is accepted from the caller and returned on every response.

## What we deliberately do not do

- **Vision frames stay.** `visual_operation_frames` (10,825 frames, 7.6 GB, most of the RustFS volume) are not touched;
  they are the evidence of vision trace v4 and the rule "a frame is durable before the session moves on" holds.
- **No cleanup job for `activity_events`, `audit_events` or `outbox_events`.** Fewer rows are written; the existing
  history is kept (ADR-006 covers artifacts, not these tables).
- **The slow spots that are not logs are not fixed here:** a new SQLAlchemy engine for every request
  (`infrastructure/persistence/session.py`), an outbox loop that builds a RustFS client every second,
  `read_snapshot` on each operation, and frames hashed and read several times. `duration_ms` now exists so that a
  later plan can pick by number.
- **No change of Loki or Grafana,** no new dependency, no database migration, no change of the `EventEnvelope` or of
  the `TestExecutionRequest` / `TestExecutionResult` fields.
- **`/vision/providers` polling** was left alone: it is 37 requests in nine hours, not the source suspected.

## Consequences

- An operator can answer "which request, how long, did it fail" from one line. Running with nobody using it, the
  control-plane is quiet (the baseline was about 700 lines an hour; the plan's target is at most 5 info lines an
  hour; the result is in the phase-7 measurements).
- A session's stored timeline is shorter, and no longer contains the prepared and executing steps. Code and scripts
  that expected those stages must not (a grep of `apps`, `scripts` and `benchmark` found only the dashboard model,
  kept for old sessions). Comparing session length before and after must use the ratio, not the absolute number.
- The time between two `operation.completed` rows of one session is still measurable (baseline p50 11.37 s, p95
  25.23 s); the old `prepared` to `executing` and `executing` to `completed` gaps are not. `duration_ms` on
  `operation.completed` replaces the second one.
- No audit trail of who looked at which operation frame. Deleting a frame, and replaying a session, still leave one.
- Passing runs no longer carry a trace or a video. A failure that only shows up on a later pass cannot be replayed
  from a passing run; rerun with an explicit `ArtifactPolicy`.
- The Kiri values are machine-local. On Docker the defaults apply and were not measured on a real Docker engine in this
  plan; the `max-size` option is configuration, and whether Kiri enforces it was checked only as far as the plan's
  phase 3 report says.
- The first start of `fluent-bit` with `Read_from_Head On` re-reads every existing project log with the time of reading
  (the `docker` and `kiri_raw` parsers do not set `Time_Format`); the `timestamp` field in the line is the true time.
- The retention job is bounded at 100 rows an hour, so the backlog (3,703 rows on 2026-12-13) drains over days, not
  in one round.

## Related

ADR-006 (artifact retention), ADR-046 and ADR-047 (agent-loop tests; ADR-046 mentions `vision.dom.page_text`), ADR-050 (live
view). Plan: `plan/20261213-1039-log-redesign/plan.md`. Graph pages touched: `playwright-vision-worker`,
`vision-exploration`, `codex-bridge`, `vision-dashboard`.
