# Work package be-viewer

Agent: be-developer. Depends on: nothing. Runs in parallel with fe-model.

Read first: `AGENTS.md` (layer rules, `uv` only), `spec.md` section "4.1 Backend JSON (be-viewer)". Paths are relative to `auto-at-ui/`.

## Goal

The Checklists page offers "Approve plan" to the person who uploaded the checklist and the server refuses after the dialog (`apps/control-plane/application/checklist_execution.py:305-306`). The exact author rule lives on the server, so the server tells the page who is looking. Add two read-only things to the checklist responses:

1. `viewer`: `{ is_author, can_edit, can_decide, can_run }` on the detail response (`GET /api/v1/checklists/{id}` and the `POST /api/v1/checklists` answer).
2. `filename` on the detail response and on every item of the list (`GET /api/v1/checklists?project_id=`). Today every checklist is named only by its sheet ("Home").

Additive, read-only, no migration, no new endpoint, no behaviour change of any existing rule.

## Owned files (exclusive)

- `apps/control-plane/api/v1/routes/checklists.py`
- `apps/control-plane/application/checklist_upload.py`
- `apps/control-plane/application/checklist_execution.py` (only the author rule, lines 677-686 and its call at 305-306)
- `apps/control-plane/infrastructure/persistence/checklist_repository.py` (one added read method)
- `tests/test_checklist_routes.py`, `tests/test_checklist_runs_routes.py`, `tests/test_checklist_upload.py`

Do not touch: anything under `apps/dashboard/`, `workers/`, `packages/contracts/`, `domain/`, any migration, any other route or use case. Do not start the local stack's analysis, resolve, runs or approvals; do not call a production site.

Shared working tree: nothing of this feature is committed (the checklist sources are untracked files) and fe-model edits other files in the same tree at the same time. Run no git command that changes files (`stash`, `checkout`, `restore`, `reset`, `clean`, `commit`). A problem in a file you do not own goes into your report; you do not fix it.

## Changes

### 1. One author rule, used twice

Today `ChecklistExecutions._authors` (`application/checklist_execution.py:677-686`) builds the set: `checklist.created_by`, `upload.created_by` (when the upload exists), the `created_by` of every row of `list_analyses`, every non-empty `row.edited_by`.

Move that body to a module-level function in `application/checklist_upload.py`:

```python
def checklist_authors(repository, tenant_id: str, checklist, rows) -> set[str]:
    """Everyone who uploaded, created, asked for an analysis of, or edited a row of this checklist."""
```

`ChecklistExecutions.decide` calls it (keep `_authors` as a one-line delegate or replace the call; either way there is exactly one implementation). `application/checklist_upload.py` imports nothing from `checklist_execution.py`, and `checklist_execution.py` may import from `checklist_upload.py` without a cycle (checked: `checklist_execution.py:46-54` imports `checklist_analysis`, `checklist_renderer`, `runs`).

### 2. The viewer block

In `application/checklist_upload.py`:

```python
@dataclass(frozen=True)
class Viewer:
    is_author: bool
    can_edit: bool
    can_decide: bool
    can_run: bool
```

- `ChecklistDetail` (lines 61-67) gains `filename: str | None = None` and `viewer: Viewer | None = None`, after the existing fields (they have defaults; `created` already has one).
- `_readable` (lines 207-216) already authorises with `Permission.READ` through `_authorize`, which returns the `Actor`. Return the actor too.
- `get` (line 196) and `create` (lines 153-184, it already has `actor`) pass the actor to `_detail`, which fills `viewer`:
  - `is_author`: `actor.subject in checklist_authors(self._repository, tenant_id, checklist, self._repository.list_rows(tenant_id, checklist.id))`
  - `can_edit`: `actor.allows(Permission.SUBMIT_GENERATION)`
  - `can_decide`: `actor.allows(Permission.DECIDE_PROPOSAL) and not actor.is_service` (mirror of `domain/authorization.py:107-115`)
  - `can_run`: `actor.allows(Permission.CREATE_RUN) and (classes.get("agent", 0) == 0 or actor.allows(Permission.SUBMIT_GENERATION))` (mirror of `application/checklist_execution.py:387, 393-394`; `classes` is the `class_counts` map `_detail` already reads)
- `can_decide` does NOT look at `is_author`; the dashboard combines them.
- Nothing here raises a new refusal: a role that only reads still gets 200 with `can_*` false.

### 3. The file name

- `ChecklistSummary` (lines 70-73) gains `filename: str | None = None`.
- Detail: `self._repository.get_upload(tenant_id, checklist.upload_id)` and its `filename` (None when the upload row is missing).
- List (`list_checklists`, lines 186-194): do not call `get_upload` once per checklist. Add ONE read method to `infrastructure/persistence/checklist_repository.py`, modelled on `row_counts` (lines 185-194):

```python
def upload_filenames(self, tenant_id: str, upload_ids: Sequence[UUID]) -> dict[UUID, str]:
```

  one `SELECT id, filename FROM checklist_uploads WHERE tenant_id = :t AND id IN (...)`. No other change in that file.

### 4. The route

`api/v1/routes/checklists.py`:

```python
class ViewerResponse(BaseModel):
    is_author: bool
    can_edit: bool
    can_decide: bool
    can_run: bool
```

- `ChecklistSummaryResponse` (lines 63-71) gains `filename: str | None = None`.
- `ChecklistResponse` (lines 74-80) gains `viewer: ViewerResponse | None = None`.
- `_summary` (lines 119-125) passes `filename`; `_detail` (lines 128-135) passes `filename` and `viewer`.
- The route stays a thin caller: no database access (the test `test_the_route_module_never_touches_the_database_layer`, `tests/test_checklist_routes.py:334`, must keep passing).

Exact JSON: see spec.md "4.1 Backend JSON (be-viewer)". Field names are `filename`, `viewer`, `is_author`, `can_edit`, `can_decide`, `can_run`.

## Tests

Existing tests that compare single keys keep passing (`tests/test_checklist_routes.py:115-150` reads keys one by one). Check and adapt any assertion that compares a whole `ChecklistDetail` or `ChecklistSummary` object (`tests/test_checklist_upload.py:391-400` reads `detail.row_count` only).

Add:

1. `tests/test_checklist_routes.py`
   - In `test_upload_create_list_get_and_rows`: the created checklist, the detail and the listed item carry `filename == "list.xlsx"`; the created checklist and the detail carry `viewer == {"is_author": True, "can_edit": True, "can_decide": False, "can_run": True}` for `uploader-1` (role contributor); the listed item has no `viewer` key.
   - In `test_a_reviewer_reads_what_a_contributor_uploaded_but_cannot_upload` (line 153): as `reviewer-1` the detail carries `viewer == {"is_author": False, "can_edit": False, "can_decide": True, "can_run": False}`.
   - A new test: as `viewer-1` (role viewer) all four are false and the answer is still 200.
2. `tests/test_checklist_runs_routes.py`
   - In `test_nobody_who_made_the_plan_may_approve_it` (line 263): for each of `UP, CR, AN, ED`, `GET /checklists/{id}` as that account has `viewer.is_author` true, and for the account that finally approves it is false with `can_decide` true. This pins "the flag agrees with the refusal".
   - In `test_without_decide_permission_or_as_a_service_or_outsider_the_answer_is_404` (line 274): for `RUNNER` and `VIEWER` the detail has `viewer.can_decide` false.
   - A plan with an agent row: an account with `CREATE_RUN` but without `SUBMIT_GENERATION` (role service, or build one in the test) gets `can_run` false; without agent rows it gets true.
3. `tests/test_checklist_upload.py`: a unit test of `checklist_authors` through the use case (`world.use(...)`): creator, uploader, analysis requester and row editor are in the set; a reader is not.

## Done criteria

From `auto-at-ui/`:

```bash
uv run ruff check .
CODEX_BRIDGE_ENABLED=false uv run pytest tests/test_checklist_routes.py tests/test_checklist_runs_routes.py tests/test_checklist_upload.py tests/test_checklist_execution.py --basetemp=.pytest-artifacts/tmp-checklist-ux -p no:cacheprovider
```

- ruff exits 0; pytest has 0 failures AND 0 skipped in these four files. These tests use the disposable PostgreSQL fixture and skip silently without it. Start it first: `docker run --rm -d --name agent-task-fixture-postgres -e POSTGRES_PASSWORD=vision-fixture-only -p 127.0.0.1:55437:5432 postgres:17-alpine`. If the host port is not reachable on this machine (it has happened), run pytest in a container that shares the database container's network, and say in the report how it was run.
- `reviewer_is_author` is still raised for the same accounts as before (no existing assertion weakened).
- No file outside the owned list changed. No migration. Report the final JSON of one detail response and one list item.
