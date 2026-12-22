STATUS: FAIL

# Phase 3 — review r1 (leader)

VERDICT: FAIL (bốn mục `delete:` của vòng ponytail; không có lỗi đúng đắn hay lệch acceptance)
CONVENTION: `AGENTS.md` (Code organization rules, Required checks 5) và `docs/code-standards.md` (chỉ là mục lục trỏ về AGENTS.md; không có `docs/api-conventions.md`) — khớp. `config.py` là nơi duy nhất đọc env (grep os.environ/getenv ở file phase 3: rỗng); route chỉ gọi use case; prompt chỉ ở `agents/prompts/checklist_analysis.py` kèm hàng README và `PROMPT_VERSION`; tám điểm Required checks 5 có đủ trong báo cáo r1.
GRAPH: `hgraph check` → "Không có vấn đề" (8 graph, 595 file). `hgraph check --changed` → chỉ `uncovered-changed`: file checklist chưa có graph (chấp nhận, phase 11) và file đã track chưa commit (false positive đã biết). 5 file bridge đã nằm trong `codex-bridge`. File mới đã vào graph: có cho 5 file bridge/prompt; phần checklist còn lại chờ phase 11.

## BLOCKING

Bốn mục ponytail `delete:` (mã chết, không ai gọi; luật lượt review: `delete:` → FAIL). Sửa nhỏ, không đổi hành vi:
- `packages/contracts/src/auto_at/contracts/checklist_analysis.py:63`: delete: `_Text = Annotated[...]` không được dùng ở đâu (grep chỉ thấy dòng định nghĩa). Xoá dòng (giữ import `Annotated`, còn dùng ở `RowPlan.params`).
- `packages/contracts/src/auto_at/contracts/checklist_analysis.py:50`: delete: `ANALYSIS_STAGE = "analysis"` không ai đọc (job dùng `Literal["analysis"]` ở `:241`). Xoá hằng.
- `apps/control-plane/infrastructure/persistence/checklist_repository.py:265`: delete: `get_analysis` không có caller trong `apps/`, `tests/`. Xoá phương thức.
- `apps/control-plane/infrastructure/persistence/checklist_repository.py:338,342`: delete: tham số `keep_hash` của `set_checklist_state` luôn là mặc định False ở mọi caller. Xoá tham số và nhánh `if not keep_hash`.

Kịch bản hỏng cụ thể: không có (không sai kết quả); chặn vì luật "delete: → FAIL" của lượt review này.

## Đối chiếu acceptance 2 và các yêu cầu khác (đã đọc code, đã chạy test)

- Đúng một `row_class` mỗi dòng: `RowPlan` + `ChecklistAnalysis.require_rows` (`contracts/checklist_analysis.py:122-162`); `analyze_batch` chỉ nhận khi phủ đúng tập `row_no` (`agents/checklist/analyzer.py:124`). Đạt.
- Sai schema / thiếu / trùng `row_no` → thử lại một lần → `manual`/`analysis_failed` cả lô: `analyzer.py:103-142` (`bridge_malformed_output` và độ phủ sai được thử lại với job id `uuid5(job_id,"retry")`; trùng bị validator `unique_rows` chặn → `bridge_malformed_output`). Quá hạn và output vượt cỡ không thử lại (tránh nhân đôi 120 giây) → lô `manual`; khớp plan vì plan chỉ đòi thử lại cho sai schema/thiếu/trùng. Test `test_checklist_analyzer.py:93-131`. Đạt.
- `confidence` < 0,6 và từ khoá đổi dữ liệu → `manual`: `plan_problem`/`harden` (`contracts/checklist_analysis.py:175-227`), chỉ hạ, không nâng; thêm `literal_id` lạ, `params` ngoài whitelist, `target_missing`. Đạt.
- Bytes gửi model: `build_payload` chỉ `row_no` + năm cột, qua `redact_value`, cắt ô, đặt trong khối untrusted có `<`/`>` thoát (`analyzer.py:61-77`, `prompts/checklist_analysis.py:57-64`); test `test_checklist_analysis_routes.py:524`, `test_checklist_analyzer.py:160-190`. Đạt.
- Consent: mỗi điều kiện một mã (`consent_failure`, `application/checklist_analysis.py:105-128`; route 409 kèm code, 422 `transfer_not_acknowledged`), transaction rollback nên 0 hàng `checklist_analyses` và 0 outbox (test `:298`). Đạt.
- `PUT /rows` + `plan_hash`: khoá hàng checklist, toàn bộ-hoặc-không (422 `plan_rejected`), `running` → 409 `checklist_running`, `parsed/analyzing` → 409 `not_analyzed`, `resolved/approved/done` → `analyzed`, audit chỉ có `row_no` + hash 16 ký tự (không chữ của dòng). Đạt.
- Máy trạng thái: `analyzing → parsed` khi bridge hỏng (kèm `failure_reason`, xoá kế hoạch model dở), `analyzing → analyzed` ở lô cuối. Khớp plan.
- Idempotency: `Idempotency-Key` → `input_hash` + `uq_checklist_analyses_batch`; replay trả trạng thái cũ; request song song khác khoá → 409 `invalid_transition` nhờ khoá hàng. Đạt.
- Test ghim bridge Vision: `test_claude_bridge`, `test_codex_bridge_contracts`, `test_agent_loop_prompt`, `test_outbox_publishing`, `test_agent_boundaries` xanh. Không file tracked nào trong `packages/contracts` bị sửa; các file "Không đụng" không có trong `git status`. `claude_process.py` chỉ đổi dòng log sang `getattr(output,"outcome",None)` (cần để không AttributeError với `ChecklistAnalysis`), argv/prompt Vision nguyên.
- Engine `codex` không tạo dịch vụ checklist: `codex_bridge_cli.build_engine` trả `checklist=None`; test `test_checklist_bridge.py:235`.
- Điều kiện engine: `bridge_engine_not_claude` đã gỡ (grep rỗng, junior r1); thay bằng readiness `provider == "claude_cli"` → `bridge_offline` (`checklist_analysis.py:126`), có test route và test `consent_failure`. Khớp dòng "Điều kiện engine" của plan.
- Ngoại lệ "một file một phase": `router.py` (+2 dòng đăng ký), `dependencies/checklists.py`, `checklist_repository.py`, `runs.py` (+7, một nhánh `elif`, sáu loại cũ không đổi), `temporal_worker.py` (+30) — chỉ thêm. `config.py` có ba khoá `checklist_*` do phase 1 thêm sẵn; phase 3 không sửa. `benchmark/vision/accuracy/run.py`, `offline-result.json` không bị phase 3 đụng.
- Số đo thật (`measure-r2.json`): 35 dòng tổng hợp, 16,5 giây, 5 296/1 829 token, 1 lần thử, check 7 / agent 8 / manual 20, không lệch; file chỉ có số đếm, không có chữ của dòng. Phép thử publish (`publish-check-r2.json`): run thường được publish ngay sau lô đang chạy (~1 giây sau khi lô xong). Đạt tiêu chí phase.

## Quyết định thực hiện "plan chưa chốt" (r1 mục 1-11)

Không lệch plan; không chặn:
1. 409 cho sáu điều kiện môi trường, 422 cho `transfer_not_acknowledged`: plan chỉ đòi "4xx, mã riêng"; bảng mã lỗi của plan dành 409 cho xung đột trạng thái nên dùng 409 kèm `code` là hợp lý. Replay Idempotency-Key trước consent chỉ trả trạng thái cũ, không gọi model, không ghi mới → an toàn.
2. `dom_transfer_not_accepted` khó chạm qua API (validator `VisionPolicy` ra `vision_policy_disabled` trước): phòng thủ chồng lớp, chấp nhận.
3-4. Quy tắc cho người sửa: xem NEEDS_USER_INPUT.
5-8, 10-11: chấp nhận (`target_missing` là mã thêm hợp lý; `đăng kí`, `xóa` bổ sung chính tả; so khớp chuỗi con thiên về an toàn; bridge so schema trong spool với bản của chính nó là phòng thủ nhỏ, có test; status trả token theo lô chỉ là số đếm).
9. Redaction + cắt ô: đúng tinh thần "bytes gửi model chỉ năm cột".

## Rủi ro dev nêu: ghi nợ, không chặn

- Không có trần chi phí theo ngày: chi phí bị chặn gián tiếp — mỗi request cần `SUBMIT_GENERATION` + `accept_text_transfer`, chỉ chạy từ state `parsed`, tối đa 15 lô/checklist, bridge chạy một job một lúc, user đã chốt dùng Claude subscription. Trần số lô/giờ/tenant là quyết định riêng (AGENTS.md "Boundaries"), không thuộc acceptance phase này.
- Lô rollback gọi model lần hai: cả vòng `PublishOutbox` nằm trong một transaction (`temporal_worker.py:77`). Nếu event khác cùng lượt ném lỗi sau khi lô phân tích xong thì rollback; lần sau spool còn thư mục job → `bridge_interrupted` → lô thành `manual` (không gọi lần hai khi spool chưa hết hạn; hết hạn thì có thể gọi lại). Kết quả vẫn đúng nhưng mất bản phân tích tốt; xác suất thấp (event run được sắp trước, ghi cùng transaction). Ghi nợ: cân nhắc commit từng event ở phase sau.

## OPTIONAL (không chặn)

- `application/checklist_analysis_events.py:66` (kèm `temporal_worker.py:77`): `lock_checklist` giữ FOR UPDATE suốt vòng publish; `PUT /rows` hoặc replay `POST /analysis` trong lúc đang phân tích bị treo tới khi vòng commit (tối đa vài phút) rồi mới nhận 409 `not_analyzed`. Nợ UX.
- shrink: `checklist_repository.py:253` `analysis_by_hash(..., batch_no)`: `batch_no` thừa vì `input_hash` đã mã hoá lô.
- shrink: `routes/checklist_analysis.py:39-47` + `application/checklist_analysis.py:67-75`: `attempts`/token/`classes` theo lô trong `GET /analysis` phục vụ bước đo; giữ được, bỏ nếu phase 4 không dùng.
- Ruff toàn repo còn 11 lỗi: 1 ở `benchmark/vision/accuracy/run.py:292` (plan đã liệt kê) và 10 ở `plan/20261129-0856-checklist-upload/reports/survey/input/dump_xlsx.py` (file khảo sát untracked, không thuộc phase 3); xoá hoặc noqa trước phase 11.
- Checklist đo và run `135d4f86-...` còn trong DB stack local (r2 đã ghi); dọn tay.

## NEEDS_USER_INPUT

```
NEEDS_USER_INPUT
- câu hỏi: Dòng do NGƯỜI sửa qua PUT /rows có được miễn luật confidence < 0,6 và được nâng manual lên check/agent không?
- bối cảnh: acceptance 2 viết "confidence dưới 0,6 ... là manual, không bao giờ check hay agent" nhưng phase doc chỉ ghi PUT "kiểm bằng cùng contract và hậu kiểm". Dev chọn: kế hoạch của người không bị luật confidence (người tự đặt trường này nên luật vô nghĩa), vẫn bị mọi luật còn lại (từ khoá đổi dữ liệu, whitelist params, literal_id, target), vi phạm thì 422 chứ không tự hạ; người được nâng manual lên check. Pin bằng test test_a_persons_edit_may_have_low_confidence_and_may_promote_a_manual_row.
- khuyến nghị của leader: giữ lựa chọn của dev (không chặn phase); cổng thật là người duyệt khác người sửa (phase 6).
- nếu user muốn đọc acceptance theo nghĩa đen: thêm kiểm confidence vào PUT /rows và đổi test đó.
```

## EVIDENCE

```
CODEX_BRIDGE_ENABLED=false uv run pytest tests/test_checklist_analyzer.py tests/test_checklist_analysis_contract.py tests/test_checklist_bridge.py tests/test_claude_bridge.py tests/test_outbox_publishing.py tests/test_agent_boundaries.py tests/test_codex_bridge_contracts.py tests/test_agent_loop_prompt.py --basetemp=.pytest-artifacts/tmp-ld3 -p no:cacheprovider -q
253 passed, 1 skipped in 3.88s     (skip: claude -p chỉ chạy ở Linux)

uv run ruff check .
Found 11 errors.   (1 ở benchmark/vision/accuracy/run.py:292 + 10 ở plan/.../survey/input/dump_xlsx.py; 0 ở file phase 3)

hgraph check              -> Không có vấn đề (8 graph, 595 file)
hgraph check --changed    -> uncovered-changed cho file checklist chưa có graph + false positive file tracked chưa commit (chấp nhận)

grep get_analysis|keep_hash|ANALYSIS_STAGE|_Text trong apps, packages, tests -> chỉ dòng định nghĩa
```
Test route DB-backed (test_checklist_analysis_routes.py, 35 test) không chạy lại (cần PostgreSQL); dùng kết quả dev: 34 passed bốn lần liên tiếp, và 129 passed ở lần chạy của junior sau khi gỡ điều kiện engine.

Để PASS ở r2: xoá bốn mục delete ở trên, chạy lại `uv run ruff check` và các file test contract/analyzer/route.
