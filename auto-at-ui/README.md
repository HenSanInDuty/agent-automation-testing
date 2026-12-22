# Auto-AT Platform

Production-oriented multi-agent testing platform. The platform keeps execution deterministic while agents assist with planning, generation, failure triage, and reviewable healing proposals.

## Architecture decision

- **Python + uv**: control plane, API, workflow activities, agents, evaluation, API and game adapters.
- **TypeScript**: dashboard and the Playwright browser worker.
- **Adapter model**: Web UI, API, and Game targets implement the same runner contract; Playwright is not the platform core.
- **Deterministic execution**: agents never mark a failed test as passed or mutate test suites without an approved change.

See [architecture.md](docs/architecture.md) and [ADR-001](docs/adr/001-platform-architecture.md).

## Tech stack

| Layer | Technology | Purpose |
| --- | --- | --- |
| Control plane | Python 3.12, FastAPI, Uvicorn | REST API, orchestration boundary, and platform health endpoints. |
| Python tooling | uv, Ruff, Pytest | Dependency locking, virtual environments, linting, and tests. |
| AI assistance | Local Codex / Claude CLI bridges, OpenRouter, Hugging Face, Gemini (per-project provider) | Agent-assisted planning, generation, triage and vision; deterministic execution remains outside the LLM. LangChain with Ollama backs only the demo route `POST /api/v1/demo/weather`. |
| Dashboard | Next.js 15, React 19, TypeScript | Web dashboard: runs, projects and tests, checklists, agent workspace, reviews, admin, logs. |
| Web UI runner | Playwright, TypeScript | Browser automation adapter: runs generated tests, checklist checks and vision sessions. |
| Primary database | PostgreSQL 17 | Source of truth for application, tenancy, audit, test data and run dispatch state. |
| Artifact storage | RustFS (S3-compatible) | Stores screenshots, videos, reports, and other execution artifacts in the `auto-at-artifacts` bucket. |
| Containers | Docker Compose | Runs the control plane and local backing services together. |
| Run dispatch | PostgreSQL claim/lease queue (`outbox_events`), `job-worker` | Sends each run to the Playwright worker with retry, deadline and recovery after a worker crash; no separate workflow engine (ADR-053). |

## Local development

Install [uv](https://docs.astral.sh/uv/) and Node.js 22+, then:

```bash
uv sync --all-groups
uv run uvicorn main:app --reload --app-dir apps/control-plane
```

Open `http://127.0.0.1:7000/docs`. Run checks with:

```bash
uv run ruff check .
uv run pytest
```

Start the complete local stack (control plane, dashboard, job-worker, Playwright worker, PostgreSQL, RustFS,
ClickHouse and Fluent Bit for logs, and the local benchmark target):

```bash
docker compose up --build
```

The control-plane API is available at `http://localhost:7000/docs`, the dashboard at
`http://localhost:3000`, PostgreSQL at `localhost:5432`,
and the RustFS console at `http://localhost:9001`. The `auto-at-artifacts` bucket is created
on first use. Copy `.env.example` to
`.env` to override local credentials, ports, or the Ollama endpoint.

Docker Compose also starts `job-worker`, which sends queued runs to the Playwright worker, publishes the
other outbox events and runs the retention sweeps. The queue lives in PostgreSQL (table `outbox_events`,
ADR-053); there is no separate workflow server or UI. To see where a run is:
`docker compose exec -T postgres psql -U auto_at -d auto_at -c "SELECT attempts, claimed_by, lease_expires_at, next_attempt_at, last_error FROM outbox_events WHERE event_type = 'test.run.requested.v1' AND published_at IS NULL"`
(a finished run has `published_at` set). A run the system could not dispatch ends `errored`, with its reason
code (`runner_unavailable`, `dispatch_rejected` or `dispatch_deadline_exceeded`) on the run's
`dispatch/errored` activity event.

## Rebuild and restart the local application

From this directory, with Docker Desktop running Linux containers:

```powershell
docker compose config --quiet
docker compose build control-plane job-worker playwright-worker dashboard benchmark-target
docker compose up -d --wait --wait-timeout 180
docker compose ps
curl.exe --noproxy "*" --fail http://127.0.0.1:7000/healthz
```

Open [the dashboard](http://127.0.0.1:3000). If `localhost` requests time out on
Windows, use `127.0.0.1` or `curl.exe -4` to check the published IPv4 ports.
Dashboard API requests use the dashboard's own origin and are proxied to the
control plane, so login and CSRF cookies work with either local hostname. In
Docker, `CONTROL_PLANE_INTERNAL_URL=http://control-plane:7000` is baked into the
dashboard rewrite configuration; native development defaults to
`http://127.0.0.1:7000`. Rebuild the dashboard after changing that upstream.
Leave `NEXT_PUBLIC_CONTROL_PLANE_URL` empty for this setup. A separate browser API
origin is an explicit deployment choice and must preserve cookie/CSRF behavior.
If login returns success but the next session check returns 401, check that the
browser is not mixing `127.0.0.1` and `localhost` for dashboard/API requests. The
default [Next.js rewrite](https://nextjs.org/docs/15/app/api-reference/config/next-config-js/rewrites)
keeps requests on the dashboard origin without relaxing HttpOnly, SameSite or CSRF
checks. Reload the login page after rebuilding; existing accounts need no reset.
The control-plane entrypoint applies
pending database migrations before serving requests. Keep a database backup before
updating an existing installation. These commands retain the named data volumes;
`docker compose restart` alone does not load rebuilt images or changed settings.
Finish or cancel active explorations before replacing the browser worker.
The benchmark target is copied into its image, so startup does not depend on
Docker Desktop mounting this checkout's drive. Rebuild it after editing its files.

For an active v4 exploration, select **Follow live** to see browser screenshots.
New explorations allow 120 seconds per browser step or planning batch by default,
with no total session time limit. Existing model-call, rate, state and depth caps
still apply. Historical sessions retain their recorded timing policy; Reload
creates a session using the new policy. See [ADR-013](docs/adr/013-vision-step-timeouts.md).
The dashboard requests the next image one second after the previous request
finishes; capture and network time add to the refresh interval. Preview images
are served through the authenticated application and do not trigger model calls.
Live preview works with Codex image transfer unchecked; optional live screenshot
validation remains disabled. Polling stops when the session finishes or access is
revoked. Select a recorded operation to inspect its saved before/after evidence.

The default stack does not start the opt-in Codex bridge. For its private spool,
existing-login mount, qualification and tenant setup, follow the
[Codex runbook](docs/codex-local-bridge.md). An installation already using that
overlay must include both Compose files and `--profile codex` when rebuilding or
starting it, as shown there.

## Move local run data to another machine

To retain dashboard history and the evidence linked from it, export both the
PostgreSQL database and the RustFS durable-data volume. The staging
`execution-artifacts` volume is not durable evidence. The backup directory is
ignored by Git and may be copied to the destination machine by any secure transfer
method.

On the source machine:

```bash
mkdir -p auto-at-backup

docker run --rm \
  -v auto-at-ui_postgres-data:/source:ro \
  -v "$PWD/auto-at-backup":/backup \
  alpine tar czf /backup/postgres-data.tar.gz -C /source .

docker run --rm \
  -v auto-at-ui_rustfs-data:/source:ro \
  -v "$PWD/auto-at-backup":/backup \
  alpine tar czf /backup/rustfs-data.tar.gz -C /source .
```

On the destination machine, first clone the same repository revision and run
`docker compose up -d` once to create its volumes. Copy `auto-at-backup/` beside
the Compose file, then restore it while the application services are stopped:

```bash
docker compose stop control-plane dashboard job-worker

docker run --rm \
  -v auto-at-ui_postgres-data:/target \
  -v "$PWD/auto-at-backup":/backup:ro \
  alpine sh -c 'cd /target && tar xzf /backup/postgres-data.tar.gz'

docker run --rm \
  -v auto-at-ui_rustfs-data:/target \
  -v "$PWD/auto-at-backup":/backup:ro \
  alpine sh -c 'cd /target && tar xzf /backup/rustfs-data.tar.gz'

docker compose up -d
docker compose exec -T control-plane uv run --no-sync alembic upgrade head
```

These two volumes are needed for the dashboard's run history and linked artifacts.
Run dispatch state is in PostgreSQL, which is already in the backup.

## Create a demo admin account

Use this after starting the local stack. It creates the first administrator for
the `demo-tenant` tenant, which can create projects, set the allowed-origin
policy, approve generated tests, and provision other users.

```bash
docker compose up -d --build

docker compose exec -T control-plane uv run --no-sync python apps/control-plane/cli.py bootstrap-admin \
  --tenant demo-tenant \
  --email admin@example.test \
  --temporary-password 'DemoAdminPass123'
```

Then open [the local login page](http://localhost:3000/login) and sign in with:

| Field | Value |
| --- | --- |
| Email | `admin@example.test` |
| Temporary password | `DemoAdminPass123` |

The sign-in form asks only for email and password. An account that belongs to
several tenants chooses one right after signing in (`/select-tenant`) and can
switch later from the user menu or the tenant card in the sidebar; an account
with a single tenant goes straight to the dashboard.

The first login forces a password replacement. New passwords must have at least
12 characters and include uppercase, lowercase, and a digit. After changing it,
open **Admin → Users** to create collaborators.

The bootstrap command is safe to re-run only when the same email already has a
`tenant_admin` membership in that tenant; it does **not** reset that account's
password. To use different demo credentials, choose a new email or remove the
local Docker volumes and start the stack again. For a control plane running
outside Docker, use the equivalent local command:

```bash
uv run python apps/control-plane/cli.py bootstrap-admin \
  --tenant demo-tenant \
  --email admin@example.test
```

Dashboard requests use an HttpOnly session cookie and CSRF token; the legacy
development identity headers remain only for local API compatibility. See
[session API examples](docs/api-examples.md) for cookie-based calls without
identity headers.

## Dashboard troubleshooting and security boundaries

- If the dashboard returns to sign-in, check that the control-plane and
  dashboard origins match the local Compose defaults, then sign in again; do
  not work around it by entering development identity headers in the browser.
- The pipeline timeline reconnects through polling when SSE is unavailable.
  It shows only server-redacted activity summaries and cannot affect a run
  verdict.
- Evidence links are authorized, run-scoped downloads. Generated drafts and
  healing proposals remain advisory until the relevant human decision is
  accepted by the control plane; neither agents nor the dashboard can change a
  deterministic result.

## Run a basic pipeline

This local path creates one deterministic run, records a passed result, and
inspects its correlated evidence. It uses the self-hosted stack and local RBAC
adapter only; do not use the development actor headers outside local mode.

1. Start services and apply migrations:

   ```bash
   docker compose up -d --build
   docker compose exec -T control-plane uv run --no-sync alembic upgrade head
   ```

2. Seed the project and test case expected by the collection. The commands are
   idempotent and use the default local credentials from `docker-compose.yml`:

   ```bash
   docker compose exec -T postgres psql -U auto_at -d auto_at -c "INSERT INTO projects (id, tenant_id, name, default_target) VALUES ('11111111-1111-4111-8111-111111111111', 'demo-tenant', 'Postman demo', 'web_ui') ON CONFLICT (id) DO UPDATE SET tenant_id = EXCLUDED.tenant_id, name = EXCLUDED.name, default_target = EXCLUDED.default_target;"
   docker compose exec -T postgres psql -U auto_at -d auto_at -c "INSERT INTO test_cases (id, tenant_id, project_id, target_type, revision, specification) VALUES ('demo-healthz', 'demo-tenant', '11111111-1111-4111-8111-111111111111', 'web_ui', 'aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa', '{}'::jsonb) ON CONFLICT (id) DO UPDATE SET tenant_id = EXCLUDED.tenant_id, project_id = EXCLUDED.project_id, target_type = EXCLUDED.target_type, revision = EXCLUDED.revision, specification = EXCLUDED.specification;"
   ```

3. Import [the Phase 6 Postman collection](docs/hoppscotch/auto-at-phase-1.postman_collection.json).
   Keep its default local variables, then send these requests in order:

   - `Health and operations / Health check`
   - `Basic deterministic pipeline / Create run` — this saves `run_id` and
     `correlation_id` as collection variables.
   - `Get correlated run`, then `List run artifacts`.
   - `Operations summary` confirms the audited tenant-visible totals.

Use `Proposal review` only with an existing proposal ID. Its reviewer header is
intentional: a service identity cannot approve or reject a proposal.

## Generate, review, and run a Playwright test

The generated-test flow is advisory until a human approves the draft. It never
changes a source repository and the Playwright worker remains the sole authority
for the test verdict.

1. Configure a Hugging Face access token in `HUGGINGFACE_API_KEY` (with
   **Inference Providers** permission), choose `AGENT_MODEL`, start Compose,
   and apply migrations as described above. Use
   only a public target that is permitted by the project origin policy.

2. In the imported Postman/Hoppscotch collection, open `Governed test
   generation` and send `Set generation origin policy (administrator only)`.
   This normalizes and stores the target origin allowlist for the project.

3. Send `Submit generation request`. The response is accepted with a
   `generation_request_id`; it does not yet run a test. Send `Poll generation
   request` until its `state` is terminal:

   - `queued`: waiting for the generation worker.
   - `generating`: planner is producing a bounded draft.
   - `completed`: a `generated_draft_id` is available.
   - `failed`: inspect the safe `failure_reason`; it intentionally excludes
     provider diagnostics and secrets.

4. Send `Inspect generated draft`. Review `playwright_test_source`,
   `source_hash`, `assumptions`, `stop_conditions`, and `provenance`. Do not
   approve a draft whose assumptions or source do not meet the intended test.

5. For an acceptable draft, send `Approve draft and dispatch one v1 run`.
   The response is immutable and the collection stores `generated_test_case_id`
   and `generated_run_id`. To decline a different pending draft, use `Reject
   draft (immutable final decision)` instead. Contributors, project
   administrators, and tenant administrators can decide drafts; reviewer-only
   and service identities cannot.

6. Send `Get approved generated run` until the deterministic status is
   terminal, then send `List approved generated run evidence`. The artifacts
   contain the runner evidence (for example trace, screenshot, video, console,
   and network output) needed to inspect a failure. A passing run keeps its
   screenshot and no video; the verification run of an approved draft also keeps
   its trace (ADR-051). The same flow is available
   in the dashboard, which polls only `queued` and `generating` requests.

For live local diagnostics, follow the generation worker log:

```bash
docker compose logs -f job-worker
```

Project logs go to ClickHouse (table `logs.app_logs`, kept 30 days; ADR-052). A Vision session shows its own
lines in the **Log** tab of its page in the dashboard. `fluent-bit` tails the engine's container log files; they
are in another place and format on
Kiri, so there set `CONTAINER_LOG_DIR`, `CONTAINER_LOG_GLOB` and `CONTAINER_LOG_PARSER` in
`.env` (values in `.env.example`; find the directory with
`docker inspect <container> -f '{{.LogPath}}'`). After changing them, remove the
`fluent-bit-buffer` volume and recreate `fluent-bit`. To check by hand, send a request with your own
`X-Correlation-Id` and query it in ClickHouse:
`docker compose exec -T clickhouse clickhouse-client -q "SELECT ts, service, event, message FROM logs.app_logs WHERE correlation_id = '<id>' ORDER BY ts"`.
The same query on `session_id` finds a Vision session in every service (control-plane
`path`, job-worker `vision.session.started` / `vision.session.finished`, playwright-worker
`session_id`). If ClickHouse is down, `docker logs <container>` still has every line.

What the container logs hold (ADR-051): one `api.request.completed` line per API request, with
`method`, `route` (the path pattern), `path` (the real path), `status_code`, `duration_ms` and
`correlation_id`; `GET /healthz` is not logged unless it fails. For a streaming endpoint
`duration_ms` is the time until the response headers. Errors carry `error_type`, never the
exception text. Quiet is normal: an idle control-plane writes almost nothing, and the job-worker writes
one `artifact.retention.completed` line an hour. The old `uvicorn.access` and `httpx` info lines are gone.

Run evidence follows the run: a passing run keeps the final screenshot but no trace and no
video; a failing run keeps all three. Reading a Vision operation frame writes no audit row.

## Run tests from a checklist

A QA checklist (xlsx or csv, up to 5 MB and 500 rows by default) can be turned into
a reviewed, executable plan. The flow is in the dashboard page `/checklists`; the
API lives under `/api/v1/checklists` (ADR-049, `docs/graphs/checklist-upload.md`).

1. **Upload.** `POST /checklists/uploads`, then create the checklist from the upload.
   Macro, zip-bomb, `<!DOCTYPE>`, oversize and non-zip/csv files are rejected with a
   fixed reason and nothing is stored.
2. **Analyse.** `POST /checklists/{id}/analysis` classifies each row as `check`,
   `agent` or `manual` with Claude. It needs an `Idempotency-Key` header and
   `accept_text_transfer: true` in the body, and the tenant must already satisfy the
   `claude_cli` consent: the Claude bridge enabled for that tenant, a Vision policy
   with provider `claude_cli`, the DOM-transfer acceptance for `claude_cli`, and the
   bridge online. Each missing condition returns its own code (for example
   `bridge_disabled`, `dom_transfer_not_accepted`, `transfer_not_acknowledged`) and
   no job is written. Only the page, area, item, content and label columns are sent.
   Rows below the minimum confidence, or whose agent task would change data, stay
   `manual`. A person can correct rows with `PUT /checklists/{id}/rows`.
3. **Review.** `POST /checklists/{id}/resolve` runs a non-scoring resolve run, then
   `POST /checklists/{id}/decision` approves or rejects the plan by `plan_hash`.
   The reviewer must hold the decide permission. One person may approve their own
   plan (decision D16); set `CHECKLIST_REQUIRE_SECOND_APPROVER=true` to require an
   account different from the uploader, the creator, the requester of the analysis
   and everyone who edited rows (`reviewer_is_author`). Editing a row or the target URL changes
   `plan_hash` and requires resolve and approval again.
4. **Run.** `POST /checklists/{id}/runs` is refused until the current plan is
   approved. `check` rows run as generated Playwright specs; the worker is the only
   authority for their verdict. `agent` rows are only suggestions from an agent
   session and never replace a deterministic verdict. Read progress and per-row,
   per-viewport results with `GET /checklists/{id}/results`.
5. **Export.** `GET /checklists/{id}/export.xlsx` writes the results back as xlsx.

Concurrency is bounded: the Playwright worker accepts `WORKER_MAX_CONCURRENT_RUNS`
runs at once (default 2, a run waits 20 s then fails as `worker_busy`) and the
job-worker sends at most `RUN_DISPATCH_MAX_CONCURRENT_RUNS` runs at once (default 2, see
`.env.example`). Keep the two aligned with the worker's memory limit.

## Repository layout

```text
apps/control-plane/       FastAPI API, use cases, agents, job-worker (run dispatch)
apps/dashboard/           Next.js dashboard for governed test review
workers/playwright/       TypeScript Playwright execution adapter
packages/contracts/       Target-neutral Python runner contracts
migrations/               Alembic migrations
tests/                    Python tests (pytest)
docker/                   Images of the local Codex and Claude bridges
observability/            ClickHouse schema and Fluent Bit pipeline for logs
scripts/                  Operator scripts (bridge token, benchmark, vision watcher)
benchmarks/               Local benchmark target site, manifest and exports
benchmark/                Vision and task-UI evaluation code and recorded evidence
docs/                     Architecture, ADRs, graphs of file relations
plan/                     Plans, reports and QA evidence of each change
```

## Vision results and grounded drafts

An optional **Codex (existing account)** provider supports DOM-first exploration
through a local Linux bridge container using user-authorized `exec --yolo`.
CLI 0.164.0 passes tool-isolation qualification
with a fixed model catalogue; the synthetic live DOM canary passes with prompt v6.
It uses the selected Luna model,
separate OpenAI DOM/image permissions, and the same verified Playwright actions and
human draft approval. It is disabled by default. See [local setup and rollback](docs/codex-local-bridge.md)
and [offline evaluation](benchmark/vision/codex/README.md); offline tests do not prove
live model access. The override never mounts Codex credentials into application services.

Tenant administrators can choose **Gehihi (Google Gemini)** with
`gemini-3.8-flash` in `/agent` → Vision settings. Configure the optional
`GEMINI_API_KEY` only on the server, deploy both API and worker, then explicitly
accept Google screenshot transfer and save the tenant policy. The catalogue
reports key presence only. Gemini sends images inline and needs no Drive OAuth;
Hugging Face retains its existing image-delivery path. Defaults stay HF/disabled.
**Claude (claude -p, local bridge)** with `claude-opus-5-5` uses the same
DOM-first bridge protocol as Codex, run by the `claude-bridge` container and the
existing Claude Code login (no Anthropic API key). See
[Claude local bridge](docs/claude-local-bridge.md).

Only approved synthetic data is permitted for this local evaluation. Screenshots
are raw, and free-tier terms/quota must be checked before a live demo. Saved
settings determine the run confirmation; unsaved edits block submission. The
session keeps its original provider/model. Draft generation uses its separate
provider and may fail independently. In `/agent` → **Test generation provider**,
tenant administrators can switch between **Codex** and **Hugging Face**, accept
text/evidence transfer, and save. Both text drafts and drafts from Vision evidence
use this saved setting; generated drafts still require human approval.
See [Codex generation setup](docs/codex-local-bridge.md) and
[Gehihi setup and rollback](docs/vision-agent-operations.md#gehihi-google-gemini-local-setup)
and [offline evaluation evidence](benchmark/vision/gehihi/README.md). A live
provider canary has not been run.

Open `/agent?vision=<session_id>` for a saved exploration result, operation trace,
branch paths and locator catalog. The draft link opens review; approval creates
one deterministic Playwright run, whose page shows the verdict and report.
Exploration can succeed while generation or reporting is unavailable; its evidence
remains readable and exportable. Legacy sessions keep their original evidence view.

The v4 writer is gated by `VISION_TRACE_V4_ENABLED=false` by default. It requires
the additive schema and a v4-capable worker before enabling new sessions; existing
consent and provider settings still apply. Typed inputs and unsupported locators
remain explicit limitations. See the [Vision runbook](docs/vision-agent-operations.md)
and [synthetic v2 manifest](benchmark/vision/v2/manifest.json) for validation and
rollback. This change does not enable a tenant, alter image retention or certify a
real-provider canary.

The separately authorized Mongchiton continuation is recorded in
[the November 8 validation report](benchmark/vision/sequential/RESUME-20261108.md).
Its controller-owned viewport scanning is specified in
[ADR-020](docs/adr/020-deterministic-viewport-discovery.md).

The [November 9 continuation](benchmark/vision/sequential/COMPLETION-20261109.md)
records the recovered live outcome, popup restoration fix and current validation.
