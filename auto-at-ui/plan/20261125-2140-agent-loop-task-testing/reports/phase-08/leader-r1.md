STATUS: PASS

# Leader review phase 08 (r1)

VERDICT: PASS
CONVENTION: AGENTS.md + docs/code-standards.md (khong co docs/api-conventions.md) - khop. domain/ thuan (chi import contracts + pydantic), application/ nhan repository qua tham so, contract chung o packages/contracts, khong env var moi.
GRAPH: `hgraph check` = "Khong co van de", exit 0. `hgraph check --changed` exit 1, 16 file uncovered-changed. Ca 16 file (agent_loop.py, vision_agent_loop.py, codex_bridge.py, vision_worker.py, 6 test, 6 file worker TS) deu nam trong `git status` dau phien o dang " M" (phase 02-07/h-fix), khong co file nao cua phase 08; 4 file moi cua phase 08 khong nam trong danh sach, thuoc graph agent-task-draft. Duong tinh gia da biet (tien to `auto-at-ui/`). README graph: dong agent-task-draft do hgraph them; 3 dong dem file cua graph khac do hgraph sync cac phase khac. File moi da vao graph: co.

## Tieu chi 1-8
1. Dat. contracts/agent_task_trace.py:132-166: schema v1, `_Closed` extra=forbid+frozen, `compute_hash` sha256 canonical (cung mau vision.py:500-518), validator kiem hash (:155), `seal` dung hash. Khong sua vision.py/vision_worker.py (git: khong doi).
2. Dat. domain/agent_task_trace.py:116-169, sort theo step_index roi zip operation_ids; test thu tu/nhieu action/skip (test:248-285).
3. Dat. 6 ma + ca (a) :146 (setup bo), (b) :52-54,132 (skip khong phai loi), (c) giu wait (contract docstring :15-18, test:322), (d) :127-129 + explore mo coi :155-158 -> evidence_unavailable; failed/rejected/unknown -> :27-33. Moi ca co test rieng.
4. Dat. Contract chi co text_chars/delta_y/duration_ms; khong co ref/toa do; test:447 quet chuoi mau + ten khoa, ke ca khi step log bi nhet text/x/y/ref.
5. Dat. test:474 (hai lan bang nhau; doi thu tu/locator/text_chars/assessment/intent_hash doi hash).
6. Dat. application/agent_task_trace.py:23-25 kiem tenant (qua get) + project, `snapshot(scope)`/`agent_steps(scope)` theo scope; test:561 (tenant/project/session khac -> NotFound), 2 test Postgres that.
7. Dat: `hgraph check` sach; `--changed` chi con 16 file ngoai phase (xac minh o tren), file phase 08 deu duoc graph phu.
8. Dat (output o EVIDENCE).

## Hai cho di ngoai danh sach
(i) `action_unsupported` (back/close_popup): hop ly, dung tinh than ADR (tu choi thay vi bo lang le, cung nguyen tac "khong dung tu bang chung thieu"); them additive vao Literal, khong doi ma co san, khong ai tieu thu. Phase cho phep "hoac ma moi do phase quyet" cho ca (d) nen them ma la trong tinh than; khong can user quyet. Ghi nhan trong bao cao PM (da co).
(ii) `target_url`: hop ly. ADR-047 :142,:276,:314 xac dinh nhom phien theo target_url; ca (a) bo setup navigate nen renderer can diem bat dau cho `goto`. Lay nguyen tu cot da luu, khong them du lieu moi, nam trong hash. Khong lech pham vi.
(iii) summary/checks[].evidence chep vao goi vet: khong vi pham "task_assessment (da redact)": day chinh la ban luu da qua redact_value; phase khong yeu cau redact them. Rui ro con lai (redact theo mau khong biet gia tri tai khoan test) la co that nhung la dac tinh cua du lieu da luu, goi vet chi doc trong bo nho; viec cam day vao provenance/audit/log la cua phase 11/14. Goi y (khong chan): phase 11/14 chi lay trace_hash+session_id cho provenance.

## Ponytail (file:L<dong>)
- apps/control-plane/domain/agent_task_trace.py:26: shrink: `_SUPPORTED_KINDS` lap lai Literal `AgentTaskActionKind`. Dung `typing.get_args(AgentTaskActionKind)`; hien tai hai noi phai sua cung luc. Khong chan.
- apps/control-plane/domain/agent_task_trace.py:92-94 va contracts/agent_task_trace.py:110-111: shrink: kiem dom_path hai noi (domain de co ma ephemeral_locator, contract la hang rao). Co chu dich, giu.
- contracts/agent_task_trace.py:127: shrink: `_hash_of` mot cho goi (compute_hash), co the inline. Khong chan.
- Khong co delete/yagni/stdlib/native; khong dependency moi. Khong abstraction thua: 1 exception, 1 ham dung, 1 ham doc.

## Test co can that khong
40 test, khong rong; ca (a)-(d) co test rieng, tham so hoa trang thai/ma, 3 test DB that. Developer bao da lam mutation (bo loc setup, explore mo coi, stop_reason) lam test do; chap nhan, khong chay lai.

## Pham vi
Cac file untracked cua phase 08 dung 5 file khai bao (+README graph do hgraph). Khong file hien co nao bi sua boi phase (vision.py mtime 22/11, vision_handoff.py 22/11, repositories.py 25/11, domain khong co diff). Cac file untracked khac (ADR-047/048, plan, qa, fixtures page-text) thuoc phase khac.

## BLOCKING
Khong co.

## OPTIONAL
- Cac muc shrink o tren.
- Graph agent-task-draft: cot Import trong (3 file trung ten); da ghi trong bao cao developer, khong chan.

## EVIDENCE
- `uv run ruff check .` -> All checks passed!
- `CODEX_BRIDGE_ENABLED=false uv run pytest tests/test_agent_task_trace.py tests/test_vision_handoff.py tests/test_vision_agent_task_assessment.py tests/test_vision_results.py -q -rs --basetemp=.pytest-artifacts/tmp-p08-leader -p no:cacheprovider` -> 101 passed, 2 warnings in 48.88s (khong dong skip nao trong output)
- `hgraph check` -> "8 graph, 534 file source / Khong co van de", exit 0
- `hgraph check --changed` -> exit 1, 16 file uncovered-changed, deu ngoai phase 08 (xem GRAPH)
