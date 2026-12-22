# ADR 053: Run dispatch is a claim/lease queue in Postgres; Temporal goes away

Status: accepted (2026-12-19, plan `plan/20261219-1258-replace-temporal`, phase 6; the user chose this option over
Celery and approved K1 to K5 below). It supersedes ADR-002-local-temporal-workflow-backend. Temporal Server, its UI,
`temporal-postgres` and the `temporalio` SDK are gone from compose, `pyproject.toml` and `uv.lock`.

## Context

ADR-002-local-temporal-workflow-backend put a Temporal Server, a UI and a second Postgres in the local stack for one
job: send a `test.run.requested.v1` event to the Playwright worker. The survey
(`reports/survey/be-developer.md`) found what Temporal really did for this code:

- Every other background job (triage, generation, report, vision, checklist analysis, retention) already ran on
  "Postgres outbox + an asyncio loop" in the same process. Run dispatch was the only lane on Temporal.
- Temporal gave four things: a durable queue with a concurrency cap, retry with backoff, a server-side timeout that
  also fires when the worker is dead, and a history UI on port 8080. The activity had no heartbeat, so recovery from a
  dead worker waited the whole `start_to_close_timeout` (600 s).
- It also hid two gaps: when retries ran out or the deadline passed, nobody wrote `errored` and the run stayed `queued`
  for ever; and `non_retryable_error_types=["ValueError"]` matched the exact class name, so `RunStateError`,
  `RunNotFoundError` or a pydantic `ValidationError` were retried three times.
- Dedup and cancel were never Temporal's job: they are the unique `idempotency_key`, the terminal-state check in
  `DispatchRun` and `RecordDeterministicResult`, and the HTTP `/cancel` to Playwright.

The user asked on 2026-12-19 to replace Temporal with a queue kept in Postgres.

## Decision

1. **A lease on the outbox row.** `outbox_events` gets `created_at`, `attempts`, `claimed_by`, `lease_expires_at`,
   `next_attempt_at` and `last_error` (migration `c7d9e1f3a5b8`, `down_revision e2a4c6d8f0b1`) and the partial index
   `ix_outbox_events_dispatchable` (`created_at` where `published_at IS NULL` and `event_type = 'test.run.requested.v1'`).
   `claim_next_run_event` (`infrastructure/persistence/repositories.py:593`) is one
   `UPDATE ... WHERE id = (SELECT ... ORDER BY created_at, id LIMIT 1 FOR UPDATE SKIP LOCKED) RETURNING`: it takes the
   oldest event that is unpublished, has no live lease and is due (`next_attempt_at` empty or past), sets `claimed_by`,
   `lease_expires_at = now + lease` and `attempts + 1`. The row lock lives only for that statement; from then on the
   owner is the lease. `renew_lease`, `complete` and `release_for_retry` (`:635`, `:646`, `:655`) only act when
   `claimed_by` is the caller and `published_at IS NULL` (`:673`), and return `False` otherwise.
2. **New meaning of `published_at` for `test.run.requested.v1`.** It used to mean "handed to Temporal"
   (`PublishOutbox` set it). It now means **"the dispatch of this run is finished"**: the runner answered and the
   result is written, or the run ended `errored` before any verdict, or the run was already terminal. A row with
   `published_at IS NULL` is work still owed, whether it is waiting, leased or waiting for a retry. The meaning of every
   other event type is unchanged, so the dashboard's "report pending" check (`published_at IS NULL` on
   `run-report:*`) still holds. `list_unpublished` now excludes `test.run.requested.v1` (`repositories.py:571`), so
   `PublishOutbox` never locks or takes a run request; it still publishes `test.run.cancelled.v1` and the other types.
3. **Lease 60 s, renewed every 20 s.** `run_dispatch_lease_seconds=60`, `run_dispatch_lease_renew_seconds=20`
   (`config.py:182-183`); `Settings` rejects a renewal at or above half the lease (`config.py:198`). A renewer task runs
   next to each attempt (`run_dispatch.py:326`, `:394`). A worker that dies stops renewing, the lease runs out and the
   next `claim` takes the row again; there is no reaper. Against Temporal's 600 s this is a ten-fold faster recovery;
   the price is a possible duplicate send to Playwright (see Known debt). A worker whose lease was taken still finishes
   the HTTP call it was in (a thread cannot be stopped), but `lease_fence` (`run_dispatch.py:184`) checks the lease in
   the same transaction that writes the result, right after the runner answers, and writes nothing if it is gone.
4. **K3: only infrastructure errors are retried.** The classification is explicit (`run_dispatch.py:61-85`), not by
   class name as Temporal did:

   | Error | Class | Why |
   |---|---|---|
   | `RunnerUnavailableError` (timeout, connection refused, bad runner answer) | retry | the runner may come back |
   | `ConcurrentRunUpdateError` | retry | another transaction changed the run; read again |
   | SQLAlchemy `OperationalError`, `InterfaceError`, pool `TimeoutError`; `OSError` | retry | database or network |
   | `ValueError` and its family (`RunStateError`, pydantic `ValidationError`, request not matching the run) | no retry | another attempt cannot fix the request |
   | `LookupError` and its family (`RunNotFoundError`) | no retry | the run is gone |
   | any error nobody listed | no retry | never retry what is not understood |
   | the runner returned a verdict `failed`, `errored` or `skipped` | not an error | a normal result, recorded once, `attempts = 1` |

   Backoff is `min(initial * 2^(attempt-1), maximum)`: 1 s, then 2 s, capped at 30 s, at most 3 attempts
   (`run_dispatch_retry_*`, `config.py:187-189`). The next attempt is `next_attempt_at`, so a waiting retry holds no
   slot and no lease. Every attempt writes one activity event `dispatch/running` with `metadata.attempt`, committed
   before the send, so it stays when the attempt fails (`run_dispatch.py:157-174`).
5. **K1: `errored` with a safe reason code.** A run that never got a runner verdict ends `errored` through its own path,
   `TestRun.fail_dispatch` (`domain/runs.py:113`) and `SqlAlchemyRunRepository.fail_dispatch` (`repositories.py:470`),
   with no invented `TestExecutionResult` (`result` stays empty). A `test_runs` row has no reason column, so the code is
   the `metadata.reason_code` of one activity event `source="workflow", stage="dispatch", status="errored"` written in
   the same transaction (`:493-504`). The codes are constants in `domain/runs.py:36-38`:

   | Code | When |
   |---|---|
   | `runner_unavailable` | retries ran out (3 attempts), or the next backoff would pass the deadline |
   | `dispatch_rejected` | a non-retryable error (the table above): request not matching the run, `RunStateError`, an unlisted error |
   | `dispatch_deadline_exceeded` | the deadline had passed when the event was claimed |

   The outcome is decided by the **run state read again from the database**, not by the error message
   (`_finish_failed`, `run_dispatch.py:456`): the event is completed first (only the owner may), then if the run is
   already terminal (`passed`, `failed`, `errored`, `skipped`, `cancelled`) nothing else is written, otherwise the run
   becomes `errored`; both in one transaction. So a run cancelled while it waited, or whose result was written just before
   a crash, is never overwritten and never gets a second `completed` event.
6. **K2: cut over at once.** No flag and no period with two dispatchers. Phase 4 rebuilt the stack and removed the
   Temporal containers in one step.
7. **Deadline from `requested_at`, waiting for a slot included.** `run_dispatch_deadline_seconds = 1200`
   (`config.py:186`) counts from `payload.requested_at` (written by `CreateRun`, `application/runs.py:168`), or from the
   outbox row's `created_at` when the payload has none (`run_dispatch.py:417`). It therefore covers the wait for a free
   slot, every retry and every worker crash, as Temporal's `schedule_to_close` did. It is checked when an event is
   claimed (a run older than 1,200 s is not sent: 1,199 s is sent, 1,201 s is not) and again before each retry. Both
   `dispatch_deadline_exceeded` and `runner_unavailable` end the run `errored`; Temporal left it `queued`.
8. **Concurrency.** `run_dispatch_max_concurrent_runs` (default 2, 1 to 10) is the number of claim loops of
   `DispatchLane` (`run_dispatch.py:271`), each with its own `worker_id`, each handling one event at a time. Waiting runs
   stay as rows. The cap of 2 slots in the Playwright worker remains a second gate; keep the two equal. The same key
   sizes the checklist wait (`Settings.checklist_deadline_seconds`).
9. **Cancel is unchanged in effect.** `CancelRun` still writes `cancelled` and a `test.run.cancelled.v1` event; the
   publisher calls `HttpRunCanceller` (`run_dispatch.py:238`), which posts `/cancel` to Playwright for that `run_id`. A run
   cancelled before it was claimed is never sent; one cancelled while running keeps `cancelled` and the late result is
   refused (`RecordDeterministicResult`).
10. **Names.** The process is `job-worker` (module `infrastructure/workflows/job_worker.py`, log service
    `auto-at-job-worker`); it runs the dispatch lane, the outbox publisher and both retention sweeps. The directory
    `infrastructure/workflows/` keeps its name. The activity event keeps `source="workflow"` so the dashboard contract
    does not change. The settings are `RUN_DISPATCH_*` (in `.env.example`; a test checks they equal the `Settings`
    defaults). `TEMPORAL_*` keys left in a `.env` are ignored without a message (`Settings` has `extra="ignore"`); anyone
    who tuned `TEMPORAL_MAX_CONCURRENT_RUNS` sets `RUN_DISPATCH_MAX_CONCURRENT_RUNS` instead.
11. **No new state.** A run is `queued` until its end state; there is no `running` in the database. Where a run is:
    `SELECT attempts, claimed_by, lease_expires_at, next_attempt_at, last_error FROM outbox_events WHERE event_type =
    'test.run.requested.v1'`, and the activity events of the run (one `dispatch` per attempt).

### Considered and rejected: Celery

The user asked about Celery. It was compared and rejected (the question is not reopened):

- It needs two new things in the stack: the `celery` package and a broker. Redis is the obvious one, which is already
  running but unused by the code, so the run state would then live in two places and Postgres would no longer be the
  single source of truth the outcome requires. A broker restart without persistence loses messages; reconciling the
  outbox with the queue is code we would write anyway.
- Recovery from a dead worker depends on `visibility_timeout` (default one hour for Redis) or on `acks_late` plus
  re-delivery tuning, slower than a 60 s lease unless tuned, and tuned it then needs the same care about duplicate sends.
- Cancel of a running task is weak (revoke does not stop a running call without termination), so the repository's own
  HTTP `/cancel` would remain the real mechanism.
- The retry, backoff, deadline and error-classification rules (K3, K1) are ours either way; Celery would only replace
  the claim/lease, which is one SQL statement here.

### One-time step for an environment that already has `queued` runs

A run that was `queued` when Temporal was cut away has an event whose `published_at` was set by the old publisher
("handed to Temporal"); the new lane takes only rows with `published_at IS NULL`, so such a run would stay `queued`
for ever. Once, after the migration and before the new `job-worker` starts:

```sql
UPDATE outbox_events SET published_at = NULL
WHERE event_type = 'test.run.requested.v1' AND published_at IS NOT NULL
  AND payload->>'run_id' IN (SELECT id::text FROM test_runs WHERE status = 'queued');
```

Count the rows before and after. Runs older than the deadline then end `errored` with `dispatch_deadline_exceeded`
(on the local database, 7 rows; all 7 runs ended `errored` within about 10 seconds), younger ones are sent. This is not
automatic. An environment with no `queued` run does not need it. `alembic upgrade head` is required first: code from
this change on a database without the six columns fails on the first read of `outbox_events`.

## Consequences

- Temporal Server, Temporal UI and `temporal-postgres` are no longer started, ports 7233 and 8080 are free, and the
  volume `temporal-postgres-data` and the `temporalio/*` images were removed by hand after the user's separate answer
  (`reports/phase-04/ops.md`). Redis, which no code used, left the stack on 2026-12-22 (see below).
- The Temporal UI is gone. Where Temporal showed attempts and errors, the outbox row and the activity events now do
  (point 11); there is no dashboard screen for the queue.
- A run that the system could not dispatch now ends `errored` with a code instead of staying `queued`. The count of
  `errored` runs can rise on a day the runner is down; this is the point.
- `last_error` is the class name of the last **released** attempt. The final attempt (retries ran out) and a rejected
  event go through `complete`, which takes no error, so they do not overwrite it (phase 2 report, point 6).
- A crash consumes an attempt (`attempts` grows on every claim). The attempt limit is checked only after a failure, so a
  worker that dies on every try is bounded by the deadline, not by 3 attempts.
- The `list_unpublished` filter and the index make the claim query use `ix_outbox_events_dispatchable` (EXPLAIN in the
  phase 1 report, 12,000 rows). Rows of finished runs leave the index (`published_at` set). The table has no clean-up
  (ADR-047) and only grows; that is unchanged.
- `PublishOutbox` is a sequential loop that awaits each event, a vision session for minutes. The dispatch lane is its own
  set of tasks so one long session does not hold up runs; keep it that way.
- A `LISTEN/NOTIFY` wake-up would cut the delay of up to the poll interval (1 s) to nothing; it was not added.
- `docker-compose.yml` and the three overlays name the service `job-worker`; the old container
  `auto-at-ui-temporal-worker-1` is an orphan to remove with `--remove-orphans`. ClickHouse keeps lines with
  `service = 'auto-at-temporal-worker'` for 30 days (ADR-052); queries over that period use both names.

## Known debt

- **No `running` state.** A run being sent and a run waiting are both `queued`. `cancel_queued` of a checklist therefore
  still cancels a run that is already running, as before.
- **A run whose runner is down takes about 18 s to end `errored`**: each of the three attempts waits for the client
  timeout of the HTTP call (about 5 s in the local test), plus 1 s and 2 s of backoff.
- The activity event of a `skipped` verdict is written with status `info`, because `domain/activity.py` accepts no
  `skipped` activity status (a `ponytail:` note in `run_dispatch.py`). The run itself is `skipped`. Temporal's activity died
  on this case and left the run `queued`.

## Resolved after the change (2026-12-22)

Four items of the debt list above were closed after the change shipped.

- **A re-sent run no longer runs twice in Playwright.** After a dispatcher crash the old attempt kept running in the
  Playwright worker while the re-claimed event sent the same `run_id` again; the phase 4 kill test logged two `accepted`
  for one run. The worker now keeps one execution per `run_id` (`workers/playwright/src/run-ledger.ts`): a second
  `/execute` joins the execution still in flight, or gets the result of the one that finished, and logs
  `runner.request.joined`. The same covers a send the control-plane gave up on after its 90 s client timeout. Limits: the
  ledger is in memory (a restarted worker runs a re-send again); a finished result answers for 20 minutes, the dispatch
  deadline, and at most 64 are kept; a failed or cancelled execution and a result with `infra_error` are not kept. If
  the dispatcher died after it promoted the staging files and before it committed, the re-sent result is recorded without
  artifacts (promotion fails on the missing files and is only logged).
- **Redis is gone.** No code used it. The service, its volume, `REDIS_URL`, `REDIS_PORT` and `Settings.redis_url` were
  removed. A local `.env` may still name the two keys; they are ignored.
- **A cancelled run no longer costs a retry.** After a failed attempt the lane first reads the run. If it has already
  ended (cancelled, or its result was written before a crash), the event is completed at once with the INFO event
  `run.dispatch.run_already_ended`: no backoff, no `run.dispatch.rejected` warning.
- **`run.retry` is logged only for a run that is really sent again.** The line moved below the check that refuses a
  run that already ended, so re-claiming a `passed` run after a crash logs no retry.

## Measurements (local stack, 2026-12-19, QA phase 4: 115 assertions, 0 failed)

| What | Result | Source |
|---|---|---|
| A fast run through the API | final in 1.58 s; `attempts = 1`, `published_at` set, one `dispatch` and one `completed` event; same verdict and event sequence as the two baseline runs recorded on Temporal before the change | `qa/phase-04/evidence/ac2.txt` |
| 6 runs of 5 s or more, cap 2 | `max_overlap = 2` (both slots seen), all 6 final in 7.3 to 8.0 s; with cap 6, `max_overlap = 6` | `ac3.txt` |
| Playwright stopped, one run | 3 attempts, gaps of 6.05 s and 7.04 s (5 s send + 1 s and 2 s backoff + poll), `attempts = 3`, `last_error = RunnerUnavailableError`, run `errored` / `runner_unavailable`; runner answering `failed`: `attempts = 1` | `ac4.txt` |
| Request not matching its run | 0 retry, `dispatch_rejected`, `published_at` set | `ac5.txt` |
| Age past the deadline | not sent, `dispatch_deadline_exceeded` (age 1,201 s or more, with or without `requested_at`); 1,198 s is still sent | `ac6.txt`; the 1,199 s / 1,201 s edge is in `tests/test_run_dispatch.py:614,626` |
| Worker killed (`docker kill`) in a slow run | final once, one `completed` event, `attempts = 2`; `published_at` 81.3 s after the kill, bound 116.6 s (60 + 30 + run length) | `ac8a.txt` |
| A row `claimed_by = 'dead'` | taken again 0.4 s after its lease ended | `ac8b.txt` |
| A run already `passed`, event unpublished | only `complete`; one `completed` event; Playwright called once | `ac8c.txt` |
| Two claim loops at once on a real Postgres | each event taken exactly once (60 rounds; 4 claimers on 3 events, 25 rounds) | `tests/test_outbox_claim.py` |
