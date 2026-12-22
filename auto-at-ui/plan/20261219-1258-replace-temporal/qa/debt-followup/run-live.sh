#!/usr/bin/env bash
# Follow-up to the replace-temporal plan (2026-12-22): the phase 7 script, with checks for the four closed debt items
# (one Playwright execution per run_id, no retry and no warning for a run that already ended). Run ac7, ac8a, ac8c.
#
#   ./run-live.sh preflight | ac2 | ac3 | ac4 | ac5 | ac6 | ac7 | ac8 | ac8a | ac8b | ac8c | ac10 | all
#
# Run it with Git Bash on Windows; the working directory does not matter (it `cd`s to auto-at-ui/).
# Every AC writes its evidence (SELECT output, `docker compose logs` excerpts, ClickHouse rows and the
# CHECK PASS/FAIL lines) to evidence/<ac>.txt next to this file. CHECK lines are the script's own
# assertions; the QA verdict is written afterwards from the evidence files, not from this script.
#
# Scope guard: only the `auto-at-ui` compose project is touched (4 -f files + --profile claude), and
# only these services are stopped/killed/recreated: playwright-worker, job-worker (the old name of
# the job worker until phase 5). No prune, no volume removal, no `.env` access, no other project's
# containers. Data is seeded only by UPDATEs on `outbox_events` rows of runs this script created.
#
# Needs: docker (Kiri engine up), curl, sed, grep, tee; the stack already rebuilt for phase 4
# (control-plane + job-worker), the test cases `qa-p2-evidence-pass/fail` already in the DB
# (they are created through the API if missing).
#
# Knobs (env): API (default http://localhost:7000/api/v1), INSIDE_AGE (AC6 seconds, default 1198),
# OUTSIDE_AGE (AC6 seconds, default 1201), CLAUDE_BRIDGE_TOKEN_DIR.

set -uo pipefail

PLAN_QA="plan/20261219-1258-replace-temporal/qa/debt-followup"
cd "$(dirname "${BASH_SOURCE[0]}")/../../../.." || exit 2
[ -f docker-compose.yml ] || { echo "run-live.sh: cannot find auto-at-ui/docker-compose.yml" >&2; exit 2; }

# Git Bash must not rewrite /paths inside docker arguments.
export MSYS_NO_PATHCONV=1
export MSYS2_ARG_CONV_EXCL='*'
export CLAUDE_BRIDGE_TOKEN_DIR="${CLAUDE_BRIDGE_TOKEN_DIR:-C:/Users/hen/.auto-at/claude-bridge-secrets}"

EVID="$PLAN_QA/evidence"
PAYLOADS="$PLAN_QA/payloads"
OVERRIDE_CAP6="$PLAN_QA/override-cap6.yml"
TMPD="$EVID/tmp"
API="${API:-http://localhost:7000/api/v1}"
API_ROOT="${API%/api/v1}"
TENANT="demo-tenant"
INSIDE_AGE="${INSIDE_AGE:-1198}"
OUTSIDE_AGE="${OUTSIDE_AGE:-1201}"
CAP6_ACTIVE=0
PROJECT_ID=""

COMPOSE_FILES=(-f docker-compose.yml -f docker-compose.codex.yml -f docker-compose.agent-loop.yml
  -f docker-compose.spool-volume.yml --profile claude)
# `dc` never reads stdin (so a `docker compose exec` cannot swallow the script); `dci` is for heredocs.
dc() { docker compose "${COMPOSE_FILES[@]}" "$@" </dev/null; }
dci() { docker compose "${COMPOSE_FILES[@]}" "$@"; }

PSQL=(exec -T postgres psql -U auto_at -d auto_at -X -v ON_ERROR_STOP=1)
q() { dc "${PSQL[@]}" -q -At -F '|' -c "$1" 2>&1 | tr -d '\r'; }  # rows, no decoration
t() { dc "${PSQL[@]}" -q -c "$1" 2>&1 | tr -d '\r'; }              # aligned table
sqlx() { dci "${PSQL[@]}" -q 2>&1 | tr -d '\r'; }                  # SQL from stdin
dbnow() { q "SELECT now()"; }

HDR=(-H "X-Tenant-Id: $TENANT" -H "X-Actor-Id: qa-p4" -H "X-Actor-Roles: tenant_admin"
  -H "Content-Type: application/json")

# ---------------------------------------------------------------- small helpers

check() { # label expected actual
  if [ "$2" = "$3" ]; then echo "CHECK PASS  $1  [expected: $2 | actual: $3]"
  else echo "CHECK FAIL  $1  [expected: $2 | actual: $3]"; fi
}
checksql() { check "$1" "$2" "$(q "$3")"; } # label expected sql
info() { echo "INFO        $1: $2"; }
show() { echo; echo "--- $1"; t "$2"; }

header() {
  echo "=== $1  host $(date -u +%FT%TZ)  db now $(dbnow)"
  dc ps -a --format 'table {{.Service}}\t{{.State}}\t{{.Status}}'
}

idem() { echo "qa-p4-$1-$(date +%s)-$RANDOM"; }
ids_sql() { local out="" i; for i in "$@"; do out="${out:+$out,}'$i'"; done; echo "$out"; }
note_id() { echo "$1 $2" >> "$EVID/ids.txt"; } # remember run ids for later ACs

create_run() { # payload-file tag -> prints the run id; HTTP errors go to stderr
  mkdir -p "$TMPD"
  sed "s/__PROJECT_ID__/$PROJECT_ID/" "$PAYLOADS/$1" > "$TMPD/body.json"
  local code
  code=$(curl -sS -m 30 -o "$TMPD/resp.json" -w '%{http_code}' -X POST "$API/runs" "${HDR[@]}" \
    -H "Idempotency-Key: $(idem "$2")" --data-binary @"$TMPD/body.json")
  if [ "$code" != 201 ]; then
    echo "create_run FAILED http=$code body=$(cat "$TMPD/resp.json")" >&2
    return 1
  fi
  sed -n 's/.*"id":"\([0-9a-f-]\{36\}\)".*/\1/p' "$TMPD/resp.json" | head -1
}

cancel_run() { # run-id idempotency-key -> prints the HTTP code
  mkdir -p "$TMPD"
  curl -sS -m 30 -o "$TMPD/cancel.json" -w '%{http_code}' -X POST "$API/runs/$1/cancel" "${HDR[@]}" \
    -H "Idempotency-Key: $2" --data-binary ''
}

# run status and "requested event finished" in one row, e.g. `passed|t`
state() {
  q "SELECT r.status, o.published_at IS NOT NULL FROM test_runs r
     JOIN outbox_events o ON o.event_type='test.run.requested.v1' AND o.payload->>'run_id'=r.id::text
     WHERE r.id='$1'"
}
wait_done() { # run-id seconds -> 0 once the run left `queued` and its requested event is published
  local end=$((SECONDS + $2)) s
  while [ "$SECONDS" -lt "$end" ]; do
    s=$(state "$1")
    case "$s" in queued*) ;; *"|t") return 0 ;; esac
    sleep 1
  done
  echo "TIMEOUT after $2 s waiting for run $1 (state: $(state "$1"))"
  return 1
}
wait_dispatch_event() { # run-id seconds -> 0 once a dispatch/running event exists
  local end=$((SECONDS + $2))
  while [ "$SECONDS" -lt "$end" ]; do
    [ "$(q "SELECT count(*) FROM activity_events WHERE run_id='$1' AND stage='dispatch' AND status='running'")" -ge 1 ] 2>/dev/null && return 0
    sleep 1
  done
  echo "TIMEOUT waiting for the dispatch event of $1"
  return 1
}
wait_playwright() { # seconds -> 0 once playwright-worker accepts TCP connections (it has no /healthz)
  local end=$((SECONDS + $1))
  while [ "$SECONDS" -lt "$end" ]; do
    dc exec -T control-plane python -c \
      "import socket;socket.create_connection(('playwright-worker',7100),3)" >/dev/null 2>&1 && return 0
    sleep 2
  done
  return 1
}
iso() { # SQL timestamptz expression -> SQL expression giving the ISO-8601 text the event payload uses
  echo "to_char((($1) AT TIME ZONE 'UTC'),'YYYY-MM-DD\"T\"HH24:MI:SS.US\"+00:00\"')"
}

timeline() { show "activity events of $1" "SELECT to_char(occurred_at,'HH24:MI:SS.MS') AS t, source, stage, status, metadata::text AS metadata FROM activity_events WHERE run_id='$1' ORDER BY occurred_at, id"; }
outbox_of() { show "outbox rows of $1" "SELECT event_type, attempts, claimed_by, lease_expires_at, next_attempt_at, last_error, published_at, created_at FROM outbox_events WHERE payload->>'run_id'='$1' ORDER BY created_at, event_type"; }
run_row() { show "test_runs row of $1" "SELECT status, version, created_at, result->>'status' AS result_status, result->>'summary' AS summary FROM test_runs WHERE id='$1'"; }
logs_of() { # service run-id pattern: log lines of one run (JSON log lines carry run_id)
  echo; echo "--- docker compose logs $1 | grep $2 ${3:+| grep -E '$3'}"
  if [ -n "${3:-}" ]; then dc logs --no-color --no-log-prefix --tail 6000 "$1" 2>&1 | grep "$2" | grep -E "$3" | tail -40
  else dc logs --no-color --no-log-prefix --tail 6000 "$1" 2>&1 | grep "$2" | tail -40; fi
}
count_logs() { # service run-id pattern -> number of matching lines
  dc logs --no-color --no-log-prefix --tail 6000 "$1" 2>&1 | grep "$2" | grep -c -E "$3"
}
count_events() { q "SELECT count(*) FROM activity_events WHERE run_id='$1' AND stage='$2' AND status='$3'"; }

max_overlap() { # quoted-id-list -> largest number of runs between dispatch and completed at once
  q "WITH iv AS (
       SELECT run_id,
              min(occurred_at) FILTER (WHERE stage='dispatch' AND status='running') AS s,
              max(occurred_at) FILTER (WHERE stage='completed') AS e
       FROM activity_events WHERE run_id IN ($1) GROUP BY run_id),
     pts AS (SELECT s AS t, 1 AS d FROM iv WHERE s IS NOT NULL
             UNION ALL SELECT e, -1 FROM iv WHERE e IS NOT NULL)
     SELECT coalesce(max(c),0) FROM (SELECT sum(d) OVER (ORDER BY t, d) AS c FROM pts) x"
}

ensure_case() { # id name revision
  local have
  have=$(q "SELECT 1 FROM test_cases WHERE id='$1' AND tenant_id='$TENANT'")
  [ "$have" = 1 ] && return 0
  mkdir -p "$TMPD"
  printf '{"id":"%s","name":"%s","target_type":"web_ui","revision":"%s","specification":{}}' "$1" "$2" "$3" > "$TMPD/case.json"
  local code
  code=$(curl -sS -m 30 -o "$TMPD/case-resp.json" -w '%{http_code}' -X POST "$API/projects/$PROJECT_ID/tests" \
    "${HDR[@]}" --data-binary @"$TMPD/case.json")
  echo "created missing test case $1 (HTTP $code)"
}

init_env() {
  mkdir -p "$EVID" "$TMPD"
  PROJECT_ID=$(q "SELECT project_id FROM test_cases WHERE id='qa-p2-evidence-pass' AND tenant_id='$TENANT'")
  if [ -z "$PROJECT_ID" ]; then
    PROJECT_ID=$(q "SELECT id FROM projects WHERE tenant_id='$TENANT' ORDER BY id LIMIT 1")
  fi
  case "$PROJECT_ID" in
    ????????-????-????-????-????????????) ;;
    *) echo "init: no project id for tenant $TENANT (got '$PROJECT_ID'): is the stack up?" >&2; return 1 ;;
  esac
  ensure_case qa-p2-evidence-pass "QA phase 2 - evidence default, passing run" qa2pass0123456789
  ensure_case qa-p2-evidence-fail "QA phase 2 - evidence default, failing run" qa2fail0123456789
}

cleanup() { # leaves both workers running with the default cap, whatever the AC did
  if [ "$CAP6_ACTIVE" = 1 ]; then
    echo "[cleanup] restoring the default dispatch cap"
    dc up -d --no-deps --force-recreate job-worker >/dev/null 2>&1
    CAP6_ACTIVE=0
  fi
  dc start playwright-worker job-worker >/dev/null 2>&1
}

# ---------------------------------------------------------------- preflight

preflight() {
  header preflight
  check "docker engine answers" ok "$(docker info >/dev/null 2>&1 && echo ok || echo down)"
  local s
  for s in postgres control-plane job-worker playwright-worker task-target clickhouse fluent-bit; do
    check "service $s running" running "$(dc ps --format '{{.State}}' "$s" | head -1)"
  done
  check "control-plane /healthz" 200 "$(curl -s -m 10 -o /dev/null -w '%{http_code}' "$API_ROOT/healthz")"
  check "alembic head" c7d9e1f3a5b8 "$(q "SELECT version_num FROM alembic_version")"
  check "no container named temporal*" 0 \
    "$(docker ps -a --format '{{.Names}}' | grep -ic temporal)"
  check "no undispatched run events waiting" 0 \
    "$(q "SELECT count(*) FROM outbox_events WHERE event_type='test.run.requested.v1' AND published_at IS NULL")"
  check "project id resolved" ok "$([ -n "$PROJECT_ID" ] && echo ok || echo missing)"
  info "project id" "$PROJECT_ID"
  info "RUN_DISPATCH_MAX_CONCURRENT_RUNS in job-worker (empty line = default 2)" \
    "$(dc exec -T job-worker printenv RUN_DISPATCH_MAX_CONCURRENT_RUNS 2>&1 | tr -d '\r')"
  echo "--- containers whose name contains temporal (none expected)"
  docker ps -a --format '{{.Names}}  {{.Status}}' | grep -i temporal || true
}

# ---------------------------------------------------------------- AC2 main path

ac2() {
  header ac2
  local fast pass fail
  # The fast run goes alone so nothing else competes for the two Playwright slots and the CPU.
  fast=$(create_run fast-pass.json ac2-fast) || return 1
  note_id ac2-fast "$fast"
  echo "fast run: $fast"
  wait_done "$fast" 90
  pass=$(create_run pass-baseline.json ac2-pass) || return 1
  fail=$(create_run fail-baseline.json ac2-fail) || return 1
  echo "baseline-pass run: $pass  baseline-fail run: $fail"
  wait_done "$pass" 90; wait_done "$fail" 90

  for r in "$fast" "$pass" "$fail"; do run_row "$r"; timeline "$r"; outbox_of "$r"; done
  show "elapsed seconds, run created -> completed event" \
    "SELECT r.id, round(extract(epoch FROM (SELECT max(occurred_at) FROM activity_events a WHERE a.run_id=r.id AND a.stage='completed') - r.created_at)::numeric,2) AS secs FROM test_runs r WHERE r.id IN ('$fast','$pass','$fail')"

  echo; echo "### fast run (threshold: terminal in under 10 s)"
  checksql "AC2 fast run status" passed "SELECT status FROM test_runs WHERE id='$fast'"
  checksql "AC2 fast run created -> completed under 10 s" t \
    "SELECT extract(epoch FROM (SELECT max(occurred_at) FROM activity_events WHERE run_id='$fast' AND stage='completed') - (SELECT created_at FROM test_runs WHERE id='$fast')) < 10"
  checksql "AC2 fast run outbox attempts" 1 "SELECT attempts FROM outbox_events WHERE event_type='test.run.requested.v1' AND payload->>'run_id'='$fast'"
  checksql "AC2 fast run published_at set" t "SELECT published_at IS NOT NULL FROM outbox_events WHERE event_type='test.run.requested.v1' AND payload->>'run_id'='$fast'"
  checksql "AC2 fast run no lease left" "|" "SELECT coalesce(claimed_by,'')||'|'||coalesce(lease_expires_at::text,'') FROM outbox_events WHERE event_type='test.run.requested.v1' AND payload->>'run_id'='$fast'"
  checksql "AC2 fast run one dispatch/running event with attempt 1" "1|1" \
    "SELECT count(*)||'|'||coalesce(min(metadata->>'attempt'),'-') FROM activity_events WHERE run_id='$fast' AND stage='dispatch' AND status='running'"
  checksql "AC2 fast run one completed event (source workflow)" "1|workflow" \
    "SELECT count(*)||'|'||coalesce(min(source),'-') FROM activity_events WHERE run_id='$fast' AND stage='completed'"

  echo; echo "### same verdict and workflow event sequence as the Temporal baseline (reports/phase-01/verdict-baseline.md)"
  local seq_sql
  seq_sql="SELECT string_agg(source||':'||stage||':'||status, ',' ORDER BY occurred_at, id) FROM activity_events WHERE source='workflow' AND run_id="
  checksql "AC2 baseline-pass status" passed "SELECT status FROM test_runs WHERE id='$pass'"
  checksql "AC2 baseline-pass summary" "All configured browser steps passed." "SELECT result->>'summary' FROM test_runs WHERE id='$pass'"
  checksql "AC2 baseline-pass workflow events" "workflow:dispatch:running,workflow:completed:passed" "$seq_sql'$pass'"
  checksql "AC2 baseline-fail status" failed "SELECT status FROM test_runs WHERE id='$fail'"
  checksql "AC2 baseline-fail summary" "Browser step failed: expect_text." "SELECT result->>'summary' FROM test_runs WHERE id='$fail'"
  checksql "AC2 baseline-fail workflow events" "workflow:dispatch:running,workflow:completed:failed" "$seq_sql'$fail'"
  checksql "AC2 baseline runs outbox attempts" "1,1" \
    "SELECT string_agg(attempts::text, ',' ORDER BY payload->>'run_id') FROM outbox_events WHERE event_type='test.run.requested.v1' AND payload->>'run_id' IN ('$pass','$fail')"
  info "baseline runtimes" "pass 06:36:55 -> 06:37:08 (~13.4 s runner, cold start), fail ~5.1 s; the new stack numbers are in the elapsed table above"
  info "summary text of the dispatch event changed on purpose" "baseline: 'Durable workflow dispatched the browser run.'; now: 'The run dispatcher sent the browser run.' (source/stage/status are what must match)"
}

# ---------------------------------------------------------------- AC3 concurrency

burst() { # tag payload-file n -> BURST_IDS, PEAK; waits for all n events to finish
  local tag=$1 file=$2 n=$3 i id row cur done_n list end
  BURST_IDS=(); PEAK=0
  for ((i = 1; i <= n; i++)); do
    id=$(create_run "$file" "$tag-$i") || return 1
    BURST_IDS+=("$id")
  done
  echo "burst $tag: ${BURST_IDS[*]}"
  list=$(ids_sql "${BURST_IDS[@]}")
  end=$((SECONDS + 300))
  while [ "$SECONDS" -lt "$end" ]; do
    row=$(q "SELECT count(*) FILTER (WHERE claimed_by IS NOT NULL AND published_at IS NULL), count(*) FILTER (WHERE published_at IS NOT NULL) FROM outbox_events WHERE event_type='test.run.requested.v1' AND payload->>'run_id' IN ($list)")
    cur=${row%%|*}; done_n=${row##*|}
    if [ "$cur" -gt "$PEAK" ] 2>/dev/null; then PEAK=$cur; fi
    [ "$done_n" = "$n" ] && return 0
    sleep 1
  done
  echo "TIMEOUT: not every event finished"
  return 1
}

ac3_report() { # label cap expectation
  local label=$1 list; list=$(ids_sql "${BURST_IDS[@]}")
  show "$label per-run interval (first dispatch -> completed)" \
    "SELECT run_id, to_char(min(occurred_at) FILTER (WHERE stage='dispatch' AND status='running'),'HH24:MI:SS.MS') AS dispatch, to_char(max(occurred_at) FILTER (WHERE stage='completed'),'HH24:MI:SS.MS') AS completed, round(extract(epoch FROM max(occurred_at) FILTER (WHERE stage='completed') - min(occurred_at) FILTER (WHERE stage='dispatch' AND status='running'))::numeric,1) AS secs FROM activity_events WHERE run_id IN ($list) GROUP BY run_id ORDER BY 2"
  show "$label runs and outbox" \
    "SELECT r.id, r.status, o.attempts, o.last_error, o.published_at IS NOT NULL AS published FROM test_runs r JOIN outbox_events o ON o.event_type='test.run.requested.v1' AND o.payload->>'run_id'=r.id::text WHERE r.id IN ($list) ORDER BY o.created_at"
  info "$label peak of rows held (claimed, unpublished) sampled once a second" "$PEAK"
}

ac3() {
  header ac3
  local list ov
  echo "### cap 2 (default): 6 runs, each >= 5 s (checklist page, wait for the third carousel slide)"
  info "job-worker RUN_DISPATCH_MAX_CONCURRENT_RUNS (empty = default 2)" \
    "$(dc exec -T job-worker printenv RUN_DISPATCH_MAX_CONCURRENT_RUNS 2>&1 | tr -d '\r')"
  burst ac3-cap2 slow-6s.json 6 || return 1
  list=$(ids_sql "${BURST_IDS[@]}")
  ov=$(max_overlap "$list")
  ac3_report "cap2"
  checksql "AC3 all 6 runs terminal" 6 "SELECT count(*) FROM test_runs WHERE id IN ($list) AND status<>'queued'"
  check "AC3 max_overlap == 2 exactly (cap 2)" 2 "$ov"
  checksql "AC3 every run lasted at least 5 s (dispatch -> completed)" t \
    "SELECT min(s) >= 5 FROM (SELECT extract(epoch FROM max(occurred_at) FILTER (WHERE stage='completed') - min(occurred_at) FILTER (WHERE stage='dispatch' AND status='running')) AS s FROM activity_events WHERE run_id IN ($list) GROUP BY run_id) x"
  checksql "AC3 no retry happened (max attempts = 1)" 1 \
    "SELECT max(attempts) FROM outbox_events WHERE event_type='test.run.requested.v1' AND payload->>'run_id' IN ($list)"
  check "AC3 held rows never above the cap (sampled peak <= 2)" t "$([ "$PEAK" -le 2 ] && echo t || echo f)"
  info "verdicts" "$(q "SELECT string_agg(status, ',') FROM test_runs WHERE id IN ($list)")"

  echo; echo "### control: cap 6 through a fifth compose file (override-cap6.yml), recreated only for this part"
  CAP6_ACTIVE=1
  dc -f "$OVERRIDE_CAP6" up -d --no-deps --force-recreate job-worker 2>&1 | tail -5
  sleep 8
  check "control: job-worker sees cap 6" 6 "$(dc exec -T job-worker printenv RUN_DISPATCH_MAX_CONCURRENT_RUNS 2>&1 | tr -d '\r')"
  wait_playwright 30
  burst ac3-cap6 slow-6s.json 6 || return 1
  list=$(ids_sql "${BURST_IDS[@]}")
  ov=$(max_overlap "$list")
  ac3_report "cap6"
  checksql "AC3 control: all 6 runs terminal" 6 "SELECT count(*) FROM test_runs WHERE id IN ($list) AND status<>'queued'"
  check "AC3 control: max_overlap > 2 (cap 6)" t "$([ "$ov" -gt 2 ] 2>/dev/null && echo t || echo f)"
  info "control max_overlap" "$ov"
  info "control note" "the Playwright worker gate only runs 2 at once, so with cap 6 some runs wait in its queue (and may retry on worker_busy); the overlap is measured from the dispatch and completed activity events"

  echo; echo "### restore the default cap"
  dc up -d --no-deps --force-recreate job-worker 2>&1 | tail -5
  CAP6_ACTIVE=0
  sleep 6
  check "default cap restored (variable unset in the container)" "" "$(dc exec -T job-worker printenv RUN_DISPATCH_MAX_CONCURRENT_RUNS 2>&1 | tr -d '\r')"
  check "job-worker running again" running "$(dc ps --format '{{.State}}' job-worker | head -1)"
}

# ---------------------------------------------------------------- AC4 infrastructure retry

ac4() {
  header ac4
  echo "### stop playwright-worker, create a run: 3 attempts, backoff 1 s then 2 s"
  dc stop playwright-worker 2>&1 | tail -2
  local run d1 d2 fail
  run=$(create_run fast-pass.json ac4-retry) || { dc start playwright-worker; return 1; }
  note_id ac4 "$run"
  echo "run: $run (created at db now $(dbnow))"
  wait_done "$run" 120
  run_row "$run"; timeline "$run"; outbox_of "$run"
  show "gaps between the dispatch/running events (seconds)" \
    "SELECT metadata->>'attempt' AS attempt, to_char(occurred_at,'HH24:MI:SS.MS') AS at, round(extract(epoch FROM occurred_at - lag(occurred_at) OVER (ORDER BY occurred_at))::numeric,2) AS gap FROM activity_events WHERE run_id='$run' AND stage='dispatch' AND status='running' ORDER BY occurred_at"
  logs_of job-worker "$run" 'run.retry|run.dispatch'

  checksql "AC4 exactly 3 dispatch/running events" 3 "SELECT count(*) FROM activity_events WHERE run_id='$run' AND stage='dispatch' AND status='running'"
  checksql "AC4 each carries metadata.attempt 1,2,3 (each committed on its own, kept after the failure)" "1,2,3" \
    "SELECT string_agg(metadata->>'attempt', ',' ORDER BY occurred_at) FROM activity_events WHERE run_id='$run' AND stage='dispatch' AND status='running'"
  d1=$(q "WITH e AS (SELECT occurred_at, (metadata->>'attempt')::int AS a FROM activity_events WHERE run_id='$run' AND stage='dispatch' AND status='running') SELECT round(extract(epoch FROM (SELECT occurred_at FROM e WHERE a=2) - (SELECT occurred_at FROM e WHERE a=1))::numeric,2)")
  d2=$(q "WITH e AS (SELECT occurred_at, (metadata->>'attempt')::int AS a FROM activity_events WHERE run_id='$run' AND stage='dispatch' AND status='running') SELECT round(extract(epoch FROM (SELECT occurred_at FROM e WHERE a=3) - (SELECT occurred_at FROM e WHERE a=2))::numeric,2)")
  info "gap attempt1 -> attempt2 (backoff 1 s + poll up to 1 s + attempt time)" "$d1 s"
  info "gap attempt2 -> attempt3 (backoff 2 s + poll up to 1 s + attempt time)" "$d2 s"
  # each attempt against a stopped runner lasts its HTTP failure time T (measured on attempt 3: errored event - attempt 3 event)
  T=$(q "SELECT round(extract(epoch FROM (SELECT occurred_at FROM activity_events WHERE run_id='$run' AND stage='dispatch' AND status='errored') - (SELECT occurred_at FROM activity_events WHERE run_id='$run' AND stage='dispatch' AND status='running' AND (metadata->>'attempt')::int=3))::numeric,2)")
  info "attempt time T of a stopped runner (attempt 3 start -> gave up)" "$T s"
  # The HTTP failure time of a stopped runner varies by run (5 s, sometimes 10 s), so the upper bound of a gap is not
  # deterministic. What the dispatcher controls is checked instead: (1) each gap is at least T + backoff (no early retry),
  # (2) attempt 3 is claimed within 1.5 s after the stored next_attempt_at (= failure + 2 s backoff; poll lag only).
  checksql "AC4 gap 1 >= T + backoff 1 s - 0.5 s (no early retry)" t "SELECT $d1 >= $T + 1.0 - 0.5"
  checksql "AC4 gap 2 >= T + backoff 2 s - 0.5 s (no early retry)" t "SELECT $d2 >= $T + 2.0 - 0.5"
  lag=$(q "SELECT round(extract(epoch FROM (SELECT occurred_at FROM activity_events WHERE run_id='$run' AND stage='dispatch' AND status='running' AND (metadata->>'attempt')::int=3) - (SELECT next_attempt_at FROM outbox_events WHERE event_type='test.run.requested.v1' AND payload->>'run_id'='$run'))::numeric,2)")
  info "attempt 3 start minus next_attempt_at (poll lag)" "$lag s"
  checksql "AC4 attempt 3 claimed within 1.5 s after next_attempt_at" t "SELECT $lag >= -0.1 AND $lag <= 1.5"
  checksql "AC4 outbox attempts = 3" 3 "SELECT attempts FROM outbox_events WHERE event_type='test.run.requested.v1' AND payload->>'run_id'='$run'"
  checksql "AC4 outbox last_error = RunnerUnavailableError" RunnerUnavailableError "SELECT last_error FROM outbox_events WHERE event_type='test.run.requested.v1' AND payload->>'run_id'='$run'"
  checksql "AC4 outbox published_at set, no lease left" "true||" "SELECT (published_at IS NOT NULL)||'|'||coalesce(claimed_by,'')||'|'||coalesce(lease_expires_at::text,'') FROM outbox_events WHERE event_type='test.run.requested.v1' AND payload->>'run_id'='$run'"
  checksql "AC4 run errored, no invented result" "errored|true" "SELECT status||'|'||(result IS NULL OR result::text='null') FROM test_runs WHERE id='$run'"
  checksql "AC4 dispatch/errored event with reason runner_unavailable (exactly one)" "1|runner_unavailable" \
    "SELECT count(*)||'|'||coalesce(min(metadata->>'reason_code'),'-') FROM activity_events WHERE run_id='$run' AND stage='dispatch' AND status='errored'"
  checksql "AC4 no completed event" 0 "SELECT count(*) FROM activity_events WHERE run_id='$run' AND stage='completed'"

  echo; echo "### start playwright-worker again and prove a runner verdict of 'failed' is never retried"
  dc start playwright-worker 2>&1 | tail -2
  check "playwright-worker reachable again" ok "$(wait_playwright 120 && echo ok || echo down)"
  fail=$(create_run fail-baseline.json ac4-failed) || return 1
  note_id ac4-failed "$fail"
  wait_done "$fail" 90
  run_row "$fail"; timeline "$fail"; outbox_of "$fail"
  checksql "AC4 runner failed verdict: run status failed" failed "SELECT status FROM test_runs WHERE id='$fail'"
  checksql "AC4 runner failed verdict: attempts = 1, no last_error" "1|" "SELECT attempts||'|'||coalesce(last_error,'') FROM outbox_events WHERE event_type='test.run.requested.v1' AND payload->>'run_id'='$fail'"
  checksql "AC4 runner failed verdict: one dispatch/running event" 1 "SELECT count(*) FROM activity_events WHERE run_id='$fail' AND stage='dispatch' AND status='running'"
  check "playwright-worker left running" running "$(dc ps --format '{{.State}}' playwright-worker | head -1)"
}

# ---------------------------------------------------------------- AC5 no retry for terminal errors

ac5() {
  header ac5
  echo "### stop the worker, create a run, make its request not match the run, start the worker"
  dc stop job-worker 2>&1 | tail -2
  local run
  run=$(create_run fast-pass.json ac5-mismatch) || { dc start job-worker; return 1; }
  note_id ac5 "$run"
  echo "run: $run"
  echo "seed command (only this run's event):"
  echo "  UPDATE outbox_events SET payload = jsonb_set(payload,'{request,run_id}', to_jsonb(gen_random_uuid()::text)) WHERE event_type='test.run.requested.v1' AND payload->>'run_id'='$run';"
  t "UPDATE outbox_events SET payload = jsonb_set(payload,'{request,run_id}', to_jsonb(gen_random_uuid()::text)) WHERE event_type='test.run.requested.v1' AND payload->>'run_id'='$run'"
  show "event after seeding" "SELECT payload->>'run_id' AS event_run_id, payload->'request'->>'run_id' AS request_run_id, attempts, published_at FROM outbox_events WHERE event_type='test.run.requested.v1' AND payload->>'run_id'='$run'"
  dc start job-worker 2>&1 | tail -2
  wait_done "$run" 90
  run_row "$run"; timeline "$run"; outbox_of "$run"
  logs_of job-worker "$run" 'run.dispatch|run.retry'

  checksql "AC5 run errored" "errored|true" "SELECT status||'|'||(result IS NULL OR result::text='null') FROM test_runs WHERE id='$run'"
  checksql "AC5 attempts = 1 (zero retries), published_at set" "1|true" "SELECT attempts||'|'||(published_at IS NOT NULL) FROM outbox_events WHERE event_type='test.run.requested.v1' AND payload->>'run_id'='$run'"
  checksql "AC5 no lease left on the row" "|" "SELECT coalesce(claimed_by,'')||'|'||coalesce(lease_expires_at::text,'') FROM outbox_events WHERE event_type='test.run.requested.v1' AND payload->>'run_id'='$run'"
  checksql "AC5 reason code dispatch_rejected (exactly one dispatch/errored event)" "1|dispatch_rejected" \
    "SELECT count(*)||'|'||coalesce(min(metadata->>'reason_code'),'-') FROM activity_events WHERE run_id='$run' AND stage='dispatch' AND status='errored'"
  checksql "AC5 nothing was sent: no dispatch/running, no completed" "0|0" \
    "SELECT (SELECT count(*) FROM activity_events WHERE run_id='$run' AND stage='dispatch' AND status='running')||'|'||(SELECT count(*) FROM activity_events WHERE run_id='$run' AND stage='completed')"
  check "AC5 playwright never saw the run" 0 "$(count_logs playwright-worker "$run" 'runner.request.accepted')"
  checksql "AC5 no row held by anyone (claimed and unpublished run events)" 0 \
    "SELECT count(*) FROM outbox_events WHERE event_type='test.run.requested.v1' AND claimed_by IS NOT NULL AND published_at IS NULL"
  info "RunStateError" "unit level only (tests/test_run_dispatch.py: test_a_terminal_error_ends_the_run_errored_without_any_retry[RunStateError], test_a_terminal_error_for_a_run_that_already_ended_only_completes_the_event)"
}

# ---------------------------------------------------------------- AC6 deadline

ac6() {
  header ac6
  echo "### four runs created with the worker stopped; two with an old requested_at, two without one"
  dc stop job-worker 2>&1 | tail -2
  local A B C D list
  A=$(create_run fast-pass.json ac6-out) || { dc start job-worker; return 1; }
  B=$(create_run fast-pass.json ac6-in) || { dc start job-worker; return 1; }
  C=$(create_run fast-pass.json ac6-noreq-out) || { dc start job-worker; return 1; }
  D=$(create_run fast-pass.json ac6-noreq-in) || { dc start job-worker; return 1; }
  note_id ac6-A "$A"; note_id ac6-B "$B"; note_id ac6-C "$C"; note_id ac6-D "$D"
  list=$(ids_sql "$A" "$B" "$C" "$D")
  echo "A (requested_at $OUTSIDE_AGE s old at claim) = $A"
  echo "B (requested_at $INSIDE_AGE s old at claim)  = $B"
  echo "C (no requested_at, created_at $OUTSIDE_AGE s old) = $C"
  echo "D (no requested_at, created_at $INSIDE_AGE s old)  = $D"
  echo "hold all four far in the future so the worker cannot take them before they are aged"
  t "UPDATE outbox_events SET next_attempt_at = now() + interval '1 hour' WHERE event_type='test.run.requested.v1' AND payload->>'run_id' IN ($list)"
  dc start job-worker 2>&1 | tail -2
  echo "waiting for the worker to be polling..."; sleep 12
  check "worker running" running "$(dc ps --format '{{.State}}' job-worker | head -1)"

  echo "age them relative to the moment they become due (now + 4 s), in one transaction"
  sqlx <<SQL
BEGIN;
UPDATE outbox_events SET next_attempt_at = now() + interval '4 seconds',
  payload = jsonb_set(payload,'{requested_at}', to_jsonb($(iso "now() + interval '4 seconds' - interval '$OUTSIDE_AGE seconds'")))
  WHERE event_type='test.run.requested.v1' AND payload->>'run_id'='$A';
UPDATE outbox_events SET next_attempt_at = now() + interval '4 seconds',
  payload = jsonb_set(payload,'{requested_at}', to_jsonb($(iso "now() + interval '4 seconds' - interval '$INSIDE_AGE seconds'")))
  WHERE event_type='test.run.requested.v1' AND payload->>'run_id'='$B';
UPDATE outbox_events SET next_attempt_at = now() + interval '4 seconds',
  payload = payload - 'requested_at',
  created_at = now() + interval '4 seconds' - interval '$OUTSIDE_AGE seconds'
  WHERE event_type='test.run.requested.v1' AND payload->>'run_id'='$C';
UPDATE outbox_events SET next_attempt_at = now() + interval '4 seconds',
  payload = payload - 'requested_at',
  created_at = now() + interval '4 seconds' - interval '$INSIDE_AGE seconds'
  WHERE event_type='test.run.requested.v1' AND payload->>'run_id'='$D';
COMMIT;
SQL
  local r
  for r in "$A" "$B" "$C" "$D"; do wait_done "$r" 120; done
  for r in "$A" "$B" "$C" "$D"; do run_row "$r"; timeline "$r"; outbox_of "$r"; done
  show "age of the run at the moment it was taken (outbox published_at - mark) and at dispatch" \
    "SELECT o.payload->>'run_id' AS run, o.payload ? 'requested_at' AS has_requested_at, round(extract(epoch FROM o.published_at - coalesce((o.payload->>'requested_at')::timestamptz, o.created_at))::numeric,1) AS age_at_publish, (SELECT round(extract(epoch FROM min(a.occurred_at) - coalesce((o.payload->>'requested_at')::timestamptz, o.created_at))::numeric,1) FROM activity_events a WHERE a.run_id=(o.payload->>'run_id')::uuid AND a.stage='dispatch' AND a.status='running') AS age_at_dispatch FROM outbox_events o WHERE o.event_type='test.run.requested.v1' AND o.payload->>'run_id' IN ($list) ORDER BY 1"

  local X
  for X in "$A" "$C"; do
    checksql "AC6 past deadline ($X): run errored, no result" "errored|true" "SELECT status||'|'||(result IS NULL OR result::text='null') FROM test_runs WHERE id='$X'"
    checksql "AC6 past deadline ($X): reason dispatch_deadline_exceeded (one event)" "1|dispatch_deadline_exceeded" \
      "SELECT count(*)||'|'||coalesce(min(metadata->>'reason_code'),'-') FROM activity_events WHERE run_id='$X' AND stage='dispatch' AND status='errored'"
    checksql "AC6 past deadline ($X): never sent (no dispatch/running, no completed)" "0|0" \
      "SELECT (SELECT count(*) FROM activity_events WHERE run_id='$X' AND stage='dispatch' AND status='running')||'|'||(SELECT count(*) FROM activity_events WHERE run_id='$X' AND stage='completed')"
    checksql "AC6 past deadline ($X): outbox finished (published_at set, attempts 1)" "true|1" \
      "SELECT (published_at IS NOT NULL)||'|'||attempts FROM outbox_events WHERE event_type='test.run.requested.v1' AND payload->>'run_id'='$X'"
    check "AC6 past deadline ($X): Playwright never saw it" 0 "$(count_logs playwright-worker "$X" 'runner.request.accepted')"
  done
  for X in "$B" "$D"; do
    checksql "AC6 just inside the deadline ($X): still sent and finished" "passed" "SELECT status FROM test_runs WHERE id='$X'"
    checksql "AC6 just inside the deadline ($X): dispatch/running + completed present" "1|1" \
      "SELECT (SELECT count(*) FROM activity_events WHERE run_id='$X' AND stage='dispatch' AND status='running')||'|'||(SELECT count(*) FROM activity_events WHERE run_id='$X' AND stage='completed')"
    checksql "AC6 just inside the deadline ($X): age at dispatch under 1200 s" t \
      "SELECT (SELECT min(a.occurred_at) FROM activity_events a WHERE a.run_id='$X' AND a.stage='dispatch' AND a.status='running') - coalesce((o.payload->>'requested_at')::timestamptz, o.created_at) < interval '1200 seconds' FROM outbox_events o WHERE o.event_type='test.run.requested.v1' AND o.payload->>'run_id'='$X'"
  done
  info "boundary" "AC says 1199 s still sent and 1201 s not; the inside run is aged to $INSIDE_AGE s at the moment it becomes due so the 1 s poll cannot push it over 1200 s (override with INSIDE_AGE=1199 and read age_at_dispatch)"
}

# ---------------------------------------------------------------- AC7 cancel

ac7() {
  header ac7
  local run key code code2 code3 end run2 key2
  echo "### (a) cancel a queued run nobody has taken: worker stopped, create, cancel, start the worker"
  dc stop job-worker 2>&1 | tail -2
  run=$(create_run fast-pass.json ac7a) || { dc start job-worker; return 1; }
  note_id ac7a "$run"
  key=$(idem ac7a-cancel)
  code=$(cancel_run "$run" "$key")
  echo "run $run cancel -> HTTP $code"
  check "AC7a cancel HTTP" 200 "$code"
  checksql "AC7a run cancelled right away" cancelled "SELECT status FROM test_runs WHERE id='$run'"
  dc start job-worker 2>&1 | tail -2
  end=$((SECONDS + 90))
  while [ "$SECONDS" -lt "$end" ]; do
    [ "$(q "SELECT count(*) FROM outbox_events WHERE payload->>'run_id'='$run' AND published_at IS NULL")" = 0 ] && break
    sleep 1
  done
  sleep 2
  run_row "$run"; timeline "$run"; outbox_of "$run"
  logs_of job-worker "$run" 'run.cancellation|run.dispatch'
  logs_of playwright-worker "$run"
  checksql "AC7a both outbox events finished (requested and cancelled)" "2|2" \
    "SELECT count(*)||'|'||count(*) FILTER (WHERE published_at IS NOT NULL) FROM outbox_events WHERE payload->>'run_id'='$run' AND event_type IN ('test.run.requested.v1','test.run.cancelled.v1')"
  checksql "AC7a run still cancelled (not errored)" cancelled "SELECT status FROM test_runs WHERE id='$run'"
  checksql "AC7a never sent: no dispatch event of any kind, no completed" 0 \
    "SELECT count(*) FROM activity_events WHERE run_id='$run' AND stage IN ('dispatch','completed')"
  check "AC7a Playwright never accepted an /execute for it" 0 "$(count_logs playwright-worker "$run" 'runner.request.accepted')"
  check "AC7a Playwright got /cancel with this run_id (>= 1 line)" t "$([ "$(count_logs playwright-worker "$run" 'runner.request.cancelled')" -ge 1 ] && echo t || echo f)"
  check "AC7a worker logged the cancellation of this run_id" t "$([ "$(count_logs job-worker "$run" 'run.cancellation.requested')" -ge 1 ] && echo t || echo f)"

  echo; echo "### (c) cancelling twice"
  code2=$(cancel_run "$run" "$key")
  check "AC7c second cancel, same Idempotency-Key: HTTP" 200 "$code2"
  key2=$(idem ac7c-other)
  code3=$(cancel_run "$run" "$key2")
  info "second cancel with a different key on an already cancelled run (existing behaviour, run.cancel() raises RunStateError)" "HTTP $code3 $(cat "$TMPD/cancel.json")"
  checksql "AC7c still exactly one cancelled outbox event" 1 "SELECT count(*) FROM outbox_events WHERE payload->>'run_id'='$run' AND event_type='test.run.cancelled.v1'"

  echo; echo "### (b) cancel while the run is being executed (24 s run, cancelled ~3 s after dispatch)"
  run2=$(create_run slow-24s.json ac7b) || return 1
  note_id ac7b "$run2"
  wait_dispatch_event "$run2" 60 || return 1
  sleep 3
  code=$(cancel_run "$run2" "$(idem ac7b-cancel)")
  echo "run $run2 cancel -> HTTP $code at db now $(dbnow)"
  check "AC7b cancel HTTP" 200 "$code"
  checksql "AC7b run cancelled right away" cancelled "SELECT status FROM test_runs WHERE id='$run2'"
  wait_done "$run2" 150
  sleep 3
  run_row "$run2"; timeline "$run2"; outbox_of "$run2"
  logs_of job-worker "$run2" 'run.cancellation|run.dispatch|run.retry'
  logs_of playwright-worker "$run2" 'runner.request|runner.execution'
  checksql "AC7b run is still cancelled, the late result did not overwrite it" "cancelled|true" "SELECT status||'|'||(result IS NULL OR result::text='null') FROM test_runs WHERE id='$run2'"
  checksql "AC7b no completed event was written" 0 "SELECT count(*) FROM activity_events WHERE run_id='$run2' AND stage='completed'"
  checksql "AC7b both outbox events finished" "true|true" \
    "SELECT bool_and(published_at IS NOT NULL) FILTER (WHERE event_type='test.run.requested.v1')||'|'||bool_and(published_at IS NOT NULL) FILTER (WHERE event_type='test.run.cancelled.v1') FROM outbox_events WHERE payload->>'run_id'='$run2'"
  check "AC7b Playwright got /cancel with this run_id" t "$([ "$(count_logs playwright-worker "$run2" 'runner.request.cancelled')" -ge 1 ] && echo t || echo f)"
  checksql "AC7b the cancelled run cost no retry (attempts = 1, no next attempt)" "1|" \
    "SELECT attempts||'|'||coalesce(next_attempt_at::text,'') FROM outbox_events WHERE event_type='test.run.requested.v1' AND payload->>'run_id'='$run2'"
  check "AC7b no run.retry line" 0 "$(count_logs job-worker "$run2" 'run.retry')"
  check "AC7b no run.dispatch.rejected warning" 0 "$(count_logs job-worker "$run2" 'run.dispatch.rejected')"
  check "AC7b one run.dispatch.run_already_ended line" 1 "$(count_logs job-worker "$run2" 'run.dispatch.run_already_ended')"
  check "AC7b Playwright accepted exactly one /execute" 1 "$(count_logs playwright-worker "$run2" 'runner.request.accepted')"
}

# ---------------------------------------------------------------- AC8 recovery

ac8a() {
  header ac8a
  echo "### kill the worker process in the middle of a 24 s run"
  local run kill_at cid st dur elapsed
  run=$(create_run slow-24s.json ac8a) || return 1
  note_id ac8a "$run"
  echo "run: $run"
  wait_dispatch_event "$run" 60 || return 1
  sleep 5
  kill_at=$(dbnow)
  echo "KILL MARK (db now, taken right before the command): $kill_at"
  cid=$(dc ps -q job-worker | head -1)
  echo "docker kill $cid  (the job-worker container of this compose project)"
  docker kill "$cid"
  sleep 3
  st=$(dc ps --format '{{.State}}' job-worker | head -1)
  echo "state 3 s after the kill: $st (the restart policy may already have started it)"
  if [ "$st" != running ]; then dc start job-worker 2>&1 | tail -2; fi
  wait_done "$run" 300
  sleep 2
  run_row "$run"; timeline "$run"; outbox_of "$run"
  logs_of job-worker "$run" 'run.retry|run.dispatch'
  logs_of playwright-worker "$run" 'runner.request.accepted|runner.request.joined|runner.execution.completed'

  dur=$(q "SELECT round(extract(epoch FROM (SELECT max(occurred_at) FROM activity_events WHERE run_id='$run' AND stage='completed') - (SELECT occurred_at FROM activity_events WHERE run_id='$run' AND stage='dispatch' AND status='running' AND metadata->>'attempt'='2'))::numeric,1)")
  elapsed=$(q "SELECT round(extract(epoch FROM published_at - '$kill_at'::timestamptz)::numeric,1) FROM outbox_events WHERE event_type='test.run.requested.v1' AND payload->>'run_id'='$run'")
  info "published_at - kill mark" "$elapsed s"
  info "duration of the second attempt (dispatch attempt 2 -> completed)" "$dur s"
  info "bound = 60 (lease) + 30 + duration" "$(q "SELECT 90 + $dur") s"
  checksql "AC8a run reached a terminal state" t "SELECT status<>'queued' FROM test_runs WHERE id='$run'"
  checksql "AC8a exactly one completed event" 1 "SELECT count(*) FROM activity_events WHERE run_id='$run' AND stage='completed'"
  checksql "AC8a exactly one result written (result present, version 2)" "true|2" "SELECT (result IS NOT NULL)||'|'||version FROM test_runs WHERE id='$run'"
  checksql "AC8a outbox attempts = 2, published, no lease left" "2|true|" \
    "SELECT attempts||'|'||(published_at IS NOT NULL)||'|'||coalesce(claimed_by,'') FROM outbox_events WHERE event_type='test.run.requested.v1' AND payload->>'run_id'='$run'"
  checksql "AC8a dispatch/running events carry attempt 1 then 2" "1,2" \
    "SELECT string_agg(metadata->>'attempt', ',' ORDER BY occurred_at) FROM activity_events WHERE run_id='$run' AND stage='dispatch' AND status='running'"
  checksql "AC8a published_at - kill mark within 60 + 30 + run duration" t "SELECT $elapsed >= 0 AND $elapsed <= 90 + $dur"
  check "AC8a Playwright ran the browser once (accepted lines = 1)" 1 "$(count_logs playwright-worker "$run" 'runner.request.accepted')"
  check "AC8a the re-send was answered from the known run (joined lines = 1)" 1 "$(count_logs playwright-worker "$run" 'runner.request.joined')"
  check "AC8a one execution completed in Playwright" 1 "$(count_logs playwright-worker "$run" 'runner.execution.completed')"
}

ac8b() {
  header ac8b
  echo "### a row claimed by 'dead' with a short lease is taken over after the lease ends"
  local run lease_end held
  dc stop job-worker 2>&1 | tail -2
  run=$(create_run fast-pass.json ac8b) || { dc start job-worker; return 1; }
  note_id ac8b "$run"
  lease_end=$(q "UPDATE outbox_events SET claimed_by='dead', lease_expires_at = now() + interval '25 seconds', attempts = 1 WHERE event_type='test.run.requested.v1' AND payload->>'run_id'='$run' RETURNING lease_expires_at" | head -1)
  echo "run: $run  seeded claimed_by='dead' lease_expires_at=$lease_end (db now $(dbnow))"
  outbox_of "$run"
  dc start job-worker 2>&1 | tail -2
  held=$(q "SELECT claimed_by||'|'||(now() < '$lease_end'::timestamptz) FROM outbox_events WHERE event_type='test.run.requested.v1' AND payload->>'run_id'='$run'")
  info "right after the worker started" "$held"
  case "$held" in
    dead\|true) check "AC8b not taken while the lease is alive" "dead|true" "$held" ;;
    *) info "AC8b sample missed the window (lease already over or taken); read the timeline" "$held" ;;
  esac
  wait_done "$run" 120
  run_row "$run"; timeline "$run"; outbox_of "$run"
  checksql "AC8b run finished passed" passed "SELECT status FROM test_runs WHERE id='$run'"
  checksql "AC8b outbox attempts = 2, no lease left, published" "2||true" \
    "SELECT attempts||'|'||coalesce(claimed_by,'')||'|'||(published_at IS NOT NULL) FROM outbox_events WHERE event_type='test.run.requested.v1' AND payload->>'run_id'='$run'"
  checksql "AC8b taken only after the lease expired (published_at > lease end)" t \
    "SELECT published_at > '$lease_end'::timestamptz FROM outbox_events WHERE event_type='test.run.requested.v1' AND payload->>'run_id'='$run'"
  checksql "AC8b one dispatch/running event, attempt 2" "1|2" \
    "SELECT count(*)||'|'||coalesce(min(metadata->>'attempt'),'-') FROM activity_events WHERE run_id='$run' AND stage='dispatch' AND status='running'"
}

ac8c() {
  header ac8c
  echo "### a run that already passed but whose outbox event is unpublished (death between the result and complete)"
  local run version_before
  run=$(create_run fast-pass.json ac8c) || return 1
  note_id ac8c "$run"
  wait_done "$run" 90
  version_before=$(q "SELECT version FROM test_runs WHERE id='$run'")
  info "before seeding" "$(q "SELECT status||' version='||version FROM test_runs WHERE id='$run'"); completed events=$(count_events "$run" completed passed); playwright accepted=$(count_logs playwright-worker "$run" 'runner.request.accepted')"
  echo "seed: simulate the worker dying after the result commit and before complete"
  echo "  UPDATE outbox_events SET published_at=NULL, claimed_by=NULL, lease_expires_at=NULL, next_attempt_at=NULL WHERE event_type='test.run.requested.v1' AND payload->>'run_id'='$run';"
  t "UPDATE outbox_events SET published_at=NULL, claimed_by=NULL, lease_expires_at=NULL, next_attempt_at=NULL WHERE event_type='test.run.requested.v1' AND payload->>'run_id'='$run'"
  local end=$((SECONDS + 60)) back=""
  sleep 1
  while [ "$SECONDS" -lt "$end" ]; do
    back=$(q "SELECT published_at IS NOT NULL FROM outbox_events WHERE event_type='test.run.requested.v1' AND payload->>'run_id'='$run'")
    [ "$back" = t ] && break
    sleep 1
  done
  sleep 2
  run_row "$run"; timeline "$run"; outbox_of "$run"
  logs_of job-worker "$run" 'run.dispatch|run.retry'
  checksql "AC8c event published again" t "SELECT published_at IS NOT NULL FROM outbox_events WHERE event_type='test.run.requested.v1' AND payload->>'run_id'='$run'"
  checksql "AC8c re-claim counted (attempts = 2)" 2 "SELECT attempts FROM outbox_events WHERE event_type='test.run.requested.v1' AND payload->>'run_id'='$run'"
  checksql "AC8c run still passed, result untouched (version unchanged)" "passed|$version_before" "SELECT status||'|'||version FROM test_runs WHERE id='$run'"
  checksql "AC8c still exactly one completed event" 1 "SELECT count(*) FROM activity_events WHERE run_id='$run' AND stage='completed'"
  checksql "AC8c no second dispatch event and no dispatch/errored event" "1|0" \
    "SELECT (SELECT count(*) FROM activity_events WHERE run_id='$run' AND stage='dispatch' AND status='running')||'|'||(SELECT count(*) FROM activity_events WHERE run_id='$run' AND stage='dispatch' AND status='errored')"
  check "AC8c the runner was not called again (accepted lines = 1)" 1 "$(count_logs playwright-worker "$run" 'runner.request.accepted')"
  check "AC8c no run.retry line for a run that was not sent again" 0 "$(count_logs job-worker "$run" 'run.retry')"
  check "AC8c no run.dispatch.rejected warning" 0 "$(count_logs job-worker "$run" 'run.dispatch.rejected')"
  check "AC8c one run.dispatch.run_already_ended line" 1 "$(count_logs job-worker "$run" 'run.dispatch.run_already_ended')"
}

# ---------------------------------------------------------------- AC10 other lanes

ac10() {
  header ac10
  local fail end n ab ts
  echo "### a failing run produces triage + report events; PublishOutbox must finish both"
  fail=$(create_run fail-baseline.json ac10-triage) || return 1
  note_id ac10 "$fail"
  wait_done "$fail" 90
  end=$((SECONDS + 90))
  while [ "$SECONDS" -lt "$end" ]; do
    n=$(q "SELECT count(*) FROM outbox_events WHERE payload->>'run_id'='$fail' AND event_type IN ('agent.triage.requested.v1','agent.run_report.requested.v1') AND published_at IS NOT NULL")
    [ "$n" = 2 ] && break
    sleep 2
  done
  run_row "$fail"; timeline "$fail"; outbox_of "$fail"
  checksql "AC10 triage and run-report events both published by PublishOutbox" "2|2" \
    "SELECT count(*)||'|'||count(*) FILTER (WHERE published_at IS NOT NULL) FROM outbox_events WHERE payload->>'run_id'='$fail' AND event_type IN ('agent.triage.requested.v1','agent.run_report.requested.v1')"
  checksql "AC10 triage and reporting activity events exist" t \
    "SELECT count(*) FILTER (WHERE source='triage') >= 1 AND count(*) FILTER (WHERE source='reporting') >= 1 FROM activity_events WHERE run_id='$fail'"
  checksql "AC10 these events are not claimed through the dispatch columns" "0" \
    "SELECT count(*) FROM outbox_events WHERE payload->>'run_id'='$fail' AND event_type IN ('agent.triage.requested.v1','agent.run_report.requested.v1') AND (claimed_by IS NOT NULL OR attempts<>0)"

  echo; echo "### worker logs reach ClickHouse (logs.app_logs), service auto-at-job-worker (renamed in phase 5)"
  echo "waiting 20 s for fluent-bit to flush..."; sleep 20
  CH=(exec -T clickhouse clickhouse-client)
  echo "--- services seen in the last 6 h"
  dc "${CH[@]}" -q "SELECT service, count() AS lines, min(ts) AS first, max(ts) AS last FROM logs.app_logs WHERE ts > now() - INTERVAL 6 HOUR GROUP BY service ORDER BY lines DESC FORMAT PrettyCompact" 2>&1 | tr -d '\r'
  echo "--- events of the worker in the last 30 minutes"
  dc "${CH[@]}" -q "SELECT event, level, count() AS lines, max(ts) AS last FROM logs.app_logs WHERE service='auto-at-job-worker' AND ts > now() - INTERVAL 30 MINUTE GROUP BY event, level ORDER BY lines DESC LIMIT 40 FORMAT PrettyCompact" 2>&1 | tr -d '\r'
  ts=$(dc "${CH[@]}" -q "SELECT count() FROM logs.app_logs WHERE service='auto-at-job-worker' AND ts > now() - INTERVAL 10 MINUTE" 2>&1 | tr -d '\r')
  check "AC10 worker log lines of the last 10 minutes are in ClickHouse (> 0)" t "$([ "${ts:-0}" -gt 0 ] 2>/dev/null && echo t || echo f)"
  info "worker lines in the last 10 min" "$ts"
  ab=$(grep '^ac4 ' "$EVID/ids.txt" 2>/dev/null | tail -1 | cut -d' ' -f2)
  if [ -n "$ab" ]; then
    echo "--- the AC4 retry run in ClickHouse: $ab"
    dc "${CH[@]}" -q "SELECT ts, level, event, message FROM logs.app_logs WHERE run_id='$ab' ORDER BY ts FORMAT PrettyCompact" 2>&1 | tr -d '\r'
    check "AC10 run.retry lines of the AC4 run (attempts 2 and 3) are in ClickHouse" 2 \
      "$(dc "${CH[@]}" -q "SELECT count() FROM logs.app_logs WHERE run_id='$ab' AND event='run.retry'" 2>&1 | tr -d '\r')"
  else
    info "AC10 run.retry in ClickHouse" "skipped: run ./run-live.sh ac4 first (evidence/ids.txt has no ac4 run id)"
  fi

  echo; echo "### live vision v4 session: preconditions only (this script does not drive an interactive session)"
  local bridge target pw v4
  bridge=$(dc ps --format '{{.State}}' claude-bridge 2>&1 | head -1)
  target=$(dc ps --format '{{.State}}' task-target 2>&1 | head -1)
  pw=$(dc ps --format '{{.State}}' playwright-worker 2>&1 | head -1)
  v4=$(dc exec -T job-worker printenv VISION_TRACE_V4_ENABLED 2>&1 | tr -d '\r')
  info "claude-bridge / task-target / playwright-worker" "$bridge / $target / $pw"
  info "VISION_TRACE_V4_ENABLED / VISION_AGENT_LOOP_ENABLED in the worker" "$v4 / $(dc exec -T job-worker printenv VISION_AGENT_LOOP_ENABLED 2>&1 | tr -d '\r')"
  show "vision events seen by the lane since the rebuild (informational)" \
    "SELECT event_type, count(*) AS total, count(*) FILTER (WHERE published_at IS NULL) AS unpublished FROM outbox_events WHERE event_type IN ('agent.visual_exploration.requested.v1','agent.checklist_analysis.requested.v1','agent.test_generation.requested.v1') GROUP BY 1"
  if [ "$bridge" = running ] && [ "$target" = running ] && [ "$pw" = running ] && [ "$v4" = true ]; then
    info "VISION v4" "PRECONDITIONS MET - drive one session by hand (dashboard Vision) and send the session id; the ClickHouse query for it: SELECT ts,event FROM logs.app_logs WHERE session_id='<id>' ORDER BY ts"
  else
    info "VISION v4" "NOT RUN - preconditions not met (bridge=$bridge target=$target worker=$pw v4=$v4); not counted as FAIL (AC10 rule)"
  fi
}

# ---------------------------------------------------------------- driver

run_ac() { # evidence-name function
  mkdir -p "$EVID" "$TMPD"
  : > "$EVID/$1.txt"
  ( trap cleanup EXIT; "$2" ) 2>&1 | tee -a "$EVID/$1.txt"
  local f p
  f=$(grep -c '^CHECK FAIL' "$EVID/$1.txt"); p=$(grep -c '^CHECK PASS' "$EVID/$1.txt")
  echo "RESULT $1: pass=$p fail=$f  ($EVID/$1.txt)" | tee -a "$EVID/summary.txt"
  [ "$f" = 0 ]
}

usage() { sed -n '2,6p' "$0"; exit 2; }

main() {
  local what="${1:-}" rc=0
  [ -n "$what" ] || usage
  mkdir -p "$EVID" "$TMPD"
  init_env || exit 2
  case "$what" in
    preflight) run_ac preflight preflight || rc=1 ;;
    ac2) run_ac ac2 ac2 || rc=1 ;;
    ac3) run_ac ac3 ac3 || rc=1 ;;
    ac4) run_ac ac4 ac4 || rc=1 ;;
    ac5) run_ac ac5 ac5 || rc=1 ;;
    ac6) run_ac ac6 ac6 || rc=1 ;;
    ac7) run_ac ac7 ac7 || rc=1 ;;
    ac8a) run_ac ac8a ac8a || rc=1 ;;
    ac8b) run_ac ac8b ac8b || rc=1 ;;
    ac8c) run_ac ac8c ac8c || rc=1 ;;
    ac8) run_ac ac8a ac8a || rc=1; run_ac ac8b ac8b || rc=1; run_ac ac8c ac8c || rc=1 ;;
    ac10) run_ac ac10 ac10 || rc=1 ;;
    all)
      run_ac preflight preflight || { echo "preflight failed: stopping"; exit 1; }
      for a in ac2 ac3 ac4 ac5 ac6 ac7 ac8a ac8b ac8c ac10; do run_ac "$a" "$a" || rc=1; done ;;
    *) usage ;;
  esac
  echo "--- summary so far"; cat "$EVID/summary.txt" 2>/dev/null
  exit "$rc"
}

main "$@"
