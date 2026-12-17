STATUS: DONE
CONTEXT_CHECK: ok

# Phase 14 (B1) - be-developer r1: API tao ban nhap Playwright tu phien agent-loop

## CONTEXT_CHECK
- conventions: `docs/code-standards.md` (chi la chi muc tro toi `AGENTS.md`), `AGENTS.md` (doc nguyen van: `api/` chi HTTP, logic o `application/`, agents tra proposal, test route + don vi, `ruff check`). Repo khong co `docs/api-conventions.md`; bam mau `POST /runs/{id}/revised-draft` (`routes/runs.py:294-330`) va `routes/generation.py`.
- graphs: `agent-task-draft`, `vision-exploration`, `vision-agent-loop` (chi doc, khong sua file thuoc graph nay).
- blast radius (hgraph brief): file bi phu thuoc cua 5 file muc tieu = 5 test (consistency, renderer, qa p09/p11, qa p10); phu thuoc vao: 24 file (repositories, vision_replay, vision_results, config, ...). Tat ca nhom do da chay lai (muc Test).
- ADR-047 "Business flow", "Data flow", AC1-AC7 va ADR-002 (da sua o phase 13) da doc.

## Impact inventory
### Database
Database: khong dung. Khong migration, khong bang/cot moi. Chi ghi vao bang co san: `generation_requests` (1 hang, `state='completed'`, `redacted_request` la cau co dinh, `vision_handoff_id` NULL, `idempotency_key` = sha256(session_id, trace_hash)), `generated_test_drafts` (1 hang `pending_review`, `provenance` JSONB), `audit_events` (2 hang). Khong ghi `test_cases`, `test_runs`, `outbox_events`. Doc: `visual_exploration_sessions`, `visual_agent_steps`, `visual_operations`, `visual_locator_evidence`, `visual_operation_frames`, `project_execution_policies`. Consumer khac cua `generated_test_drafts.provenance`: `DraftResponse.provenance` (dict), dashboard; chi them khoa `consistency` (xem Van de).

### File & contract
Tao:
- `apps/control-plane/application/agent_task_draft.py` - use case `CreateAgentTaskDraft` (+ `AgentTaskDraftNotFound`, `AgentTaskDraftRefused`, `AgentTaskDraftResult`, `agent_task_draft_key`, `NEUTRAL_REQUEST`).
- `tests/test_agent_task_draft.py` - 47 test use case (khong DB).
- `tests/test_agent_task_draft_routes.py` - 37 test HTTP tren PostgreSQL that + phien agent-loop that.
Sua:
- `apps/control-plane/api/v1/routes/vision.py` - them route `POST /explorations/{session_id}/test-draft`, `AgentTaskDraftRequest`, `AgentTaskDraftResponse`, anh xa loi; import them (`Any`, `Body`, `ValidationError`, `SqlAlchemyGenerationRepository`, use case, `GenerationStateError`). Khong doi route cu.
- `docs/graphs/agent-task-draft.md`, `docs/graphs/vision-exploration.md` - graph + doan mo ta.
Khong sua: `generation.py`, renderer, trace, consistency, contracts, `dependencies/vision.py`, `repositories.py` (route tu dung ham co san `get_policy`, `add_request`, `add_draft`, `get_request_by_key`, `get_draft_for_request`).
Caller cua ham doi chu ky: khong (chi them moi).
Public contract moi: route (request `{"values": [str]}`, response `AgentTaskDraftResponse` chi co `request_id, draft_id, correlation_id, state, title, source_hash, contains_test_values, owned_test_target, created`; 201 tao moi, 200 replay), khoa `provenance.consistency` (them vao dict luu, khong vao contract). Khong doi env var/config (dung `agent_task_consistency_threshold` co san).

### Ma loi (detail = `{"code": ..., [step_index, operation_id, consistency]}`)
- 404 (khong phan biet): thieu phien, khac tenant/project, khong co `SUBMIT_GENERATION` (viewer, reviewer, service).
- 409: `session_not_completed`, `assessment_unavailable` (khong phai agent_loop / khong co assessment / schema la), `assessment_not_achieved` (not_achieved|blocked|inconclusive, Q9), `assessment_inconsistent` (kem bao cao), `origin_not_allowed`, `input_value_not_allowed` (cap tat), `evidence_expired` (builder bao `evidence_unavailable`), ma cua builder (`operation_failed`, `action_outcome_unknown`, `locator_unavailable`, `ephemeral_locator`, `action_unsupported`, kem step), `source_policy_rejected`, `target_url_invalid`, `rendered_source_limit`, `idempotency_key_conflict`.
- 422: `input_value_missing`, `input_value_mismatch`, `input_value_rejected_by_source_policy` (kem step), `request_invalid` (body sai hinh, noi dung co dinh).
- 403: CSRF (dependency co san). 422 thieu header `Idempotency-Key`.

## Quyet dinh thiet ke (de leader soat)
1. Dedupe chi theo (session_id, trace_hash); header `Idempotency-Key` bat buoc (mau revised-draft) nhung KHONG luu va khong anh huong khoa. Gui lai voi key/values khac van ra draft cu (200, `created=false`), khong bam/so gia tri. "Cung key khac body 409" (mau `generation.py:87-95`) chi xay ra khi hang request co cung khoa nhung khac project/target/request_hash hoac mat draft: 409 `idempotency_key_conflict`.
2. Replay kiem quyen + tinh trang phien + dung trace truoc, roi tra draft cu TRUOC khi kiem consistency/co/gia tri (gui lai khong can gui lai gia tri).
3. Body parse bang tay (`Annotated[Any, Body()]` + `AgentTaskDraftRequest.model_validate` trong try, `from None`) de loi validation cua FastAPI khong phan chieu gia tri (422 mac dinh co truong `input`). Co test.
4. Response cua route tao KHONG tra source (AC3: gia tri khong o response ngoai source cua draft); nguoi duyet doc source qua `GET /test-generations/drafts/{id}`.
5. Transaction: route mo `transactional_session`, use case khong commit; test loi o audit thu 2 -> 500 va `generation_requests/drafts/audit` khong doi.
6. Khong dung `complete_generation` (no hardcode actor `test-generation-planner`, doi state queued) va khong dung `SubmitGeneration` (outbox, actor `system`).

## Ladder (cho file/helper moi)
- `application/agent_task_draft.py`: Delete? khong, phase bat buoc use case rieng. Reuse? da dung `read_agent_task_trace`, `read_consistency` (cung kiem READ + not-found), `render_agent_task_source`, `has_test_values`, `add_request/add_draft/get_request_by_key`; khong co cho nao co san chua duoc orchestration nay (`generation.py` thuoc "doc/dung lai, khong sua"). Stdlib/native: `dataclass`, `uuid`. Khong abstraction/config moi; 1 lop + 1 ham khoa + 2 exception + 1 dataclass ket qua; helper rieng la phuong thuc private cua lop (`_check_assessment`, `_read_trace`, `_consistency`, `_origin_allowed`, `_replay`) de moi buoc la mot dong trong `execute`.
- Test: 2 file theo yeu cau phase (don vi khong DB, route co DB). Helper test: `where_is` (quet moi cot moi bang qua `Base.metadata.sorted_tables`, tu dong thay bang/cot moi), `counts`, `decide`; `Rows` tai dung tu `test_agent_task_trace`, phien that tu `test_vision_agent_loop.run_agent`.
- `ponytail:` co 1 comment trong `agent_task_draft.py` (khoa `consistency` gop vao dict provenance vi contract nam ngoai pham vi phase).

## Van de / CONVENTION_ISSUE nhe (khong chan)
- `PlanningProvenance` (`contracts/generation.py`, `extra="forbid"`) chua co truong `consistency` ma tieu chi 2 doi `provenance.consistency`. File contract nam ngoai pham vi phase ("doc/dung lai, khong sua"), nen khoa duoc gop thang vao dict luu (cot JSONB tu do). He qua: `PlanningProvenance.model_validate(<provenance cua draft nay>)` se loi tren khoa thua; hien khong ai validate lai (chi `DraftResponse.provenance: dict`), test bo khoa nay truoc khi validate. Neu muon chuan hoa: them `consistency: dict | None = None` (additive) vao contract o phase khac. Khong tu quyet.
- Race 2 request dong thoi cung (session, trace): unique `(tenant_id, idempotency_key)` lam request sau `IntegrityError` -> 500 (rollback sach), goi lai nhan draft cu. Suy tu code, chua co test. Ghi vao graph.
- `evidence_expired` duoc ap cho moi `evidence_unavailable` cua builder (builder khong phan biet het han voi chuoi dut); ghi trong graph.

## Moi truong test (lech khuyen nghi)
Cong 55437 cua recipe nam trong dai Windows bi reserve (`netsh interface ipv4 show excludedportrange protocol=tcp`: 55434-55533) nen Docker khong bind duoc (host khong ket noi duoc du `docker ps` bao mapping). Da chay postgres:17-alpine o `127.0.0.1:57555` (container `agent-task-fixture-postgres`, da dung) va doi `TEST_DATABASE_URL` bang plugin pytest tam o scratchpad (`-p p14_port`, khong sua file nao trong repo, ke ca `tests/vision_trace_fixtures.py`). Moi test DB: skipped = 0 (`-rs` khong liet ke skip nao).

## Test / lint / graph (output that)
```
uv run pytest tests/test_agent_task_draft.py                      -> 47 passed in 1.18s
PYTHONPATH=<scratch> CODEX_BRIDGE_ENABLED=false uv run pytest -p p14_port tests/test_agent_task_draft_routes.py -q --basetemp=.pytest-artifacts/tmp-p14 -p no:cacheprovider
                                                                  -> 37 passed, 4 warnings in 76.55s
4 nhom tieu chi 8 (test_generation_provider_routes, test_generation_event_processor, test_vision_routes, test_run_routes)
                                                                  -> 18 passed, 1 warning in 14.91s
blast radius (agent_task_consistency/renderer/review_guards/trace, generation_contracts, qa_p08/p09/p11/p13, vision_verified_text,
vision_handoff, vision_source_renderer, generation_policy_audit)  -> 564 passed, 2 xfailed, 12 warnings in 95.64s  (xfail co san)
uv run ruff check .                                               -> All checks passed!
hgraph check                                                      -> 8 graph, 551 file source / Khong co van de. (exit 0)
```
Mutation kiem chung: tam chen `logger.warning("body %s", body.values)` vao route -> `test_no_log_record_and_no_output_holds_a_value` FAIL (bat duoc), da hoan nguyen file (`grep mut` = 0). Test `test_a_new_place_that_stores_the_value_makes_the_scan_fail` chung minh quet bat duoc noi luu moi.
Test `test_agent_task_review_guards.py`, qa p13 van xanh (khong sua DecideGeneratedDraft).
Test do co san khong thuoc phase: `test_qa_r8_agent_evidence.py::test_worker_dom_skips_private_inputs_and_redacts_sensitive_names` - khong chay lai.

## Phu tieu chi
1. Dieu kien (404/409/422 co ma, khong tao hang): test don vi + route (not_completed, unavailable, not_achieved x3, inconsistent kem bao cao, origin, flag, missing, mismatch x4, evidence_expired, locator, service/viewer/reviewer, tenant/project khac).
2. Mot transaction + audit actor la nguoi yeu cau + provenance day du: `test_a_failure_after_...`, `test_the_request_row_and_both_audit_events_name_the_requester`, `test_provenance_names_...`.
3. Idempotency theo (session, trace_hash): `test_asking_again_...`, `test_a_key_that_belongs_to_another_request_is_409...`, `test_the_client_key_is_required_but_never_stored`; `redacted_request` co dinh.
4. Gia tri chi o noi cho phep: `where_is` quet MOI cot MOI bang; sau tao chi `generated_test_drafts.playwright_test_source`; sau duyet them `test_cases.specification`, `test_runs.request`, `outbox_events.payload` (danh sach khai bao `ALLOWED_AFTER_CREATE/APPROVAL`); response tao + loi + bad body + log (`caplog` DEBUG, `capfd`) + 500 deu sach; GET draft/run chua gia tri. Log cua middleware (`main.py`) chi ghi status; httpx log chi ghi URL.
5. `test_cases`/`test_runs`/`outbox_events` khong doi sau tao: `test_the_draft_is_pending_review_with_no_test_case_...`.
6. Khong migration/bang/cot; response khong chua gia tri.
7. Test route + don vi: du cac ca (khong quyen 404, tenant/project khac, CSRF 403, phien chua xong, khong nhat quan, thieu gia tri, flag tat).
8. 4 nhom + ruff + hgraph check xanh; graph `agent-task-draft`, `vision-exploration` cap nhat.

## GRAPH_UPDATE
- graph da cap nhat: `agent-task-draft` (them `application/agent_task_draft.py`, `tests/test_agent_task_draft.py`, `tests/test_agent_task_draft_routes.py`, `api/v1/routes/vision.py` role entry; them doan "Tao draft (phase 14)"), `vision-exploration` (them `application/agent_task_draft.py`; ghi chu phase 14). Da chay `hgraph sync <slug> --apply` cho ca hai (chi lam moi bang tu sinh; frontmatter giu nguyen cac file khai tay).
- file moi da dua vao graph: `apps/control-plane/application/agent_task_draft.py`, `tests/test_agent_task_draft.py`, `tests/test_agent_task_draft_routes.py`.
- `hgraph check`: "8 graph, 551 file source - Khong co van de." (exit 0).
- `hgraph check --changed`: exit 1, nhung chi do false positive da biet (memory `hgraph-run-from-auto-at-ui`): liet ke file TRACKED chua commit voi tien to `auto-at-ui/` la "chua thuoc graph nao" (vd `api/v1/routes/vision.py`, `generation.py`, `runs.py`), trong khi `hgraph which` bao `vision.py -> agent-task-draft, vision-exploration` va ba file moi cua toi deu thuoc graph. `hgraph check` (khong `--changed`) exit 0 la bang chung. File untracked cua phase nay khong nam trong danh sach uncovered.

## Don dep
Container `agent-task-fixture-postgres` da dung (`docker ps | grep fixture-postgres` = 0). Khong tien trinh nen nao. Khong commit. File ghi bang LF (da kiem: 0 ky tu CR). Plugin tam `p14_port.py` nam o scratchpad, ngoai repo.
