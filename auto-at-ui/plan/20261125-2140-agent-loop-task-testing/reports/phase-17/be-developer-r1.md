STATUS: ESCALATE

# Phase 17 r1 — F5 (cờ `derived_from_typed`) xong; F4 điều tra xong, ESCALATE (be-developer)

CONTEXT_CHECK: ok

```
CONTEXT_CHECK
- conventions: docs/code-standards.md (chỉ mục) + AGENTS.md (đọc nguyên văn); repo không có docs/api-conventions.md
- graphs: agent-task-draft, vision-agent-loop (đọc qua `hgraph brief`; vision-exploration chỉ liệt kê)
- blast radius: 23 file bị phụ thuộc (depth 2: agent_task_draft.py, vision_agent_loop.py, 9 test depth 1, ...), 3 file nền (vision_source_renderer.py, execution.py, vision_plan.py) — từ hgraph brief của verified_text.py + agent_task_renderer.py + contracts/agent_task_trace.py
```

## Kết luận

- F5: xong ở mức code + unit test. Phiên MỚI (sau khi build lại control-plane + temporal-worker) đánh cờ ứng viên chứa chữ đã gõ; renderer loại ứng viên đó và ghi `stop_conditions`. `trace_hash` của phiên cũ giữ nguyên (test ghim bằng sha256 độc lập). Phiên lưu TRƯỚC phase 17 không có cờ và không thể bổ sung (giá trị gõ không bao giờ được lưu) nên draft dựng từ phiên cũ vẫn giữ hành vi cũ (giới hạn đã ghi ADR-047).
- F4: KHÔNG sửa. Nguyên nhân có bằng chứng nằm ở worker (`vision-dom.ts`), ngoài phạm vi controller/renderer của phase này; sửa kéo theo bàn lại F5 cho riêng task tìm kiếm. ESCALATE (khối bên dưới).
- Tiêu chí 5 (stack thật) không phải việc của tôi; lệnh/bước cần chạy ở mục "Việc cho phiên chính".
- Tôi không chạy được các ca cần PostgreSQL (`disposable_database` skip: `127.0.0.1:55437` không tới từ host Windows). Trong đó có 2 test loop mới của tôi (xem "Kiểm thử"); phiên chính / container tạm cần chạy.

```
ESCALATE
- vấn đề: F4 `search-results` không assert kết quả tìm ("Balo laptop") - chỉ sửa được ở worker, không phải controller/renderer.
- bằng chứng:
  1) `workers/playwright/src/vision-dom.ts:46-48`: `collectPageText` chỉ lấy `[role="alert"]`, `[role="status"]`, `h1-h6/[role="heading"]`, `p` (kind: alert|status|heading|paragraph); chặn thêm INPUT/BUTTON/...
  2) fixture: kết quả tìm là `<li data-name=...>Tên - giá</li>` (`benchmarks/targets/task-ui/server.mjs:176`); trace r2 (`.pytest-artifacts/task-draft-e2e/r2/artifacts/pos-search-af88aea7-.../resources/aa5e4034....html`) có đúng `<li data-name="balo laptop">Balo laptop - 310.000 đ</li>` và `<p id="empty" role="status" hidden>Không tìm thấy sản phẩm</p>` (ẩn).
  3) => chữ kết quả không bao giờ vào `ObservedText` (`domain/verified_text.py::ObservedText.add` chỉ nhận `page_text` + tên control) nên mọi trích dẫn "Balo laptop" của agent bị `verify_quotes` tính vào `dropped`; chỉ còn tên control "Từ khoá", "Tìm" (đúng 2 ứng viên r2).
  4) F2 (reset `ObservedText` ở 15c) và bộ lọc `verified_text` không phải nguyên nhân: quan sát cuối chính là trang kết quả, nhưng `<li>` không được đọc ở bước trích chữ.
  5) Chưa phân biệt được offline việc agent có thật sự trích "Balo laptop" (cần `task_assessment.verified_text.dropped` của phiên `57bcf160-...` trong DB); không đổi kết luận.
- tương tác với F5: kể cả khi worker đọc được `<li>`, "Balo laptop - 310.000 đ" chứa từ khoá đã gõ ("balo") nên cờ F5 sẽ loại nó (test `test_f4_02`). Nên cần quy tắc riêng cho kết quả tìm (vd assert số lượng kết quả, hoặc phần không chứa từ khoá), không chỉ mở rộng bộ chọn.
- đề xuất: phase riêng, user quyết: (a) mở rộng bộ chọn chữ trang của worker (thêm `li`, ô bảng, có trần ngân sách `PAGE_TEXT_*` đồng bộ `codex_bridge.py`), đổi contract `page_text` nếu thêm kind, build lại worker, đo lại ngân sách chữ trang và ba task; (b) quyết quy tắc assertion cho kết quả chứa giá trị gõ; (c) hoặc chấp nhận F4 như giới hạn đã biết của `search-results` (ADR-047 đã ghi). Đổi prompt không giúp được.
- tôi cần làm gì: không bị chặn; phần F5 đã xong. Chờ user chọn (a)/(b)/(c).
```

## Mục "Bước 0" / ladder

- Convention đọc: `docs/code-standards.md` -> `AGENTS.md` (code organization: `domain/` thuần, không import FastAPI/persistence; contract chung ở `packages/contracts/`; thay đổi hành vi kèm test; không đổi prompt; chỉ `uv`). Khớp.
- Ladder (tìm để tái dùng, không thêm file/dependency):
  - `apps/control-plane/domain/verified_text.py:21` `FRAGMENT_MIN_CHARS` (quy tắc "đoạn < 2 ký tự chỉ khớp cả mục" tái dùng cho `_overlaps`) và `:31` `squash` (gộp khoảng trắng); không viết lại chuẩn hoá.
  - Cờ boolean trên `VerifiedTextItem` (`packages/contracts/src/auto_at/contracts/agent_task_trace.py:95`) thay vì cấu trúc mới; tái dùng cách phase 10 giữ hash cũ (key vắng thì hash như cũ) nhưng làm bằng `pydantic.Field(exclude_if=...)` (pydantic 2.13.4 đã cài, không dependency mới) thay vì sửa `compute_hash`: dump không có key khi false nên các test hash độc lập (`test_qa_p10_verified_text.py::...hash_follows_each_item`, `test_agent_task_trace.py::test_what_verify_quotes_produces_is_accepted_by_the_contract`) giữ nguyên, không phải đổi file ngoài phạm vi.
  - Danh sách chữ gõ: gom ở `_loop` (`application/vision_agent_loop.py:665-667`, `:759`) cùng đời với `ObservedText` (`:662`); không thêm cột, không đổi `_action_entry` (step log vẫn chỉ `text_chars`).
  - Renderer: sửa `_candidate_lines` / `_stop_conditions` hiện có, không hàm mới ngoài trả thêm một số đếm.
  - Test: tái dùng helper `trace_of`/`typed`/`clicked`/`assessment` của `tests/test_agent_task_renderer.py` (mở rộng `assessment` nhận phần tử thứ ba = cờ), `one_step`/`stored_assessment`/`verified` của `tests/test_agent_task_trace.py`, `loop_run`/`step`/`typed` của loop test.

## Impact inventory

### Database
**Database: không đụng.** Không migration, không cột/bảng/index mới. `visual_exploration_sessions.task_assessment` (JSONB) nhận thêm khoá tuỳ chọn `verified_text.items[].derived_from_typed` (chỉ khi true; additive trên schema `v1`, không backfill, phiên cũ không có khoá và đọc ra false). Consumer của JSONB đó: `domain/agent_task_trace.py` (sao chép sang `AgentTaskAssessmentCopy`, model đóng chấp nhận khoá mới), `scripts/run_agent_task_draft_e2e.py:399` (chỉ đếm `items`), `application/vision_agent_loop.py` (ghi). Dashboard (`apps/dashboard`) không tham chiếu `verified_text` (grep rỗng).

### File & contract

| File | Việc | Lý do |
|---|---|---|
| `apps/control-plane/domain/verified_text.py` (sửa) | thêm `_overlaps`, `derived_from_typed`; `verify_quotes(checks, observed, typed=())` đánh cờ `derived_from_typed: True` (khoá vắng khi false) | F5: nơi dựng ứng viên |
| `apps/control-plane/application/vision_agent_loop.py` (sửa) | `typed: list[str]` trong `_loop` (bộ nhớ), `typed.extend(...)` trước `_run_batch`, truyền vào `verify_quotes` | nguồn chữ gõ; không lưu |
| `packages/contracts/src/auto_at/contracts/agent_task_trace.py` (sửa) | `VerifiedTextItem.derived_from_typed: bool = Field(default=False, exclude_if=lambda f: not f)` | contract đóng, tuỳ chọn, hash cũ giữ |
| `apps/control-plane/application/agent_task_renderer.py` (sửa) | `_candidate_lines` trả thêm số ứng viên bị loại vì cờ, bỏ qua chúng; `_stop_conditions` ghi một dòng (không kèm chữ nào) | F5: renderer loại + ghi chú |
| `tests/test_vision_verified_text.py`, `tests/test_agent_task_renderer.py`, `tests/test_agent_task_trace.py`, `tests/test_qa_p16_e2e.py` (sửa) | test mới / cập nhật kỳ vọng `test_f5_01`, `test_f4_01` | tiêu chí 1-3 |
| `docs/adr/047-assessment-to-playwright-draft.md` (sửa) | mục Rủi ro: thêm bullet F5 (đã sửa) và F4 (chưa sửa, nguyên nhân) | mục tiêu 3 |
| `docs/graphs/agent-task-draft.md`, `docs/graphs/vision-agent-loop.md` (sửa) | thêm đoạn văn phase 17 | graph khớp code |

Không đổi: prompt `agent-loop-v4`, chính sách redaction, `scripts/run_agent_task_draft_e2e.py` (bước marker chạy được như hiện có), dashboard, worker.

Caller: `verify_quotes` chỉ gọi ở `vision_agent_loop.py:738` (và test); tham số thứ ba có mặc định nên các test cũ đúng nguyên. `_candidate_lines` đổi từ 2 sang 3 giá trị trả về: caller duy nhất `agent_task_renderer.py:~176` (`grep` toàn repo xác nhận). `_stop_conditions` thêm tham số có mặc định.
Public contract đụng: `VerifiedTextItem` (thêm trường tuỳ chọn). Không file sinh tự động nào tham chiếu contract này (`grep` `agent_task_trace|VerifiedText|derived_from` trong `workers/`, `apps/dashboard`, `packages/` chỉ ra chính file contract) nên không có gì để regenerate. `benchmark/vision/codex/manifest.json`: file của tôi không nằm trong danh sách `sources` của manifest; `tests/test_codex_bridge_benchmark.py` (kiểm hash) PASS, không cần refresh.

### Quy tắc đánh cờ (`domain/verified_text.py:83-105`)
Ứng viên (đã gộp khoảng trắng, không phân biệt hoa thường) bị đánh cờ khi bằng, chứa, hoặc nằm trong MỘT giá trị agent đã gõ ở phiên. Đoạn ngắn hơn `FRAGMENT_MIN_CHARS` (2) chỉ tính khi trùng cả mục (một ký tự "a" không đánh cờ mọi câu có chữ a). "Đã gõ" = mọi text của action `type` agent đề xuất, kể cả action bị bỏ qua/lỗi (an toàn hơn: có thể loại thừa, không bao giờ để sót). Hai sai số đã ghi ở ADR-047: loại thừa (test yếu hơn, hướng an toàn) và chữ trang biến đổi giá trị gõ (không bắt được).

### Hệ quả `trace_hash` (đã đo bằng test)
- Phiên cũ (không có khoá): đọc ra `derived_from_typed=False`, dump không có khoá, hash = hash phase 16. Test: `test_a_session_stored_before_phase_17_reads_with_the_flag_false_and_keeps_its_hash` tính lại sha256 độc lập trên payload dump.
- Phiên mới không có ứng viên nào bị đánh cờ: hash giống phase 16 (vì khoá vắng).
- Phiên mới có ít nhất một ứng viên bị đánh cờ: hash đổi (nội dung khác); `test_the_typed_flag_is_kept_hashed_and_round_trips`: cờ đổi chỗ đổi hash, round trip JSON giữ nguyên.
- Draft đã tạo giữ `trace_hash` cũ trong `provenance`; replay theo `session_id` + `trace_hash` không bị ảnh hưởng. Không cần ESCALATE vì hash phiên cũ giữ được.

## Kiểm thử (output thật)

```
$ uv run ruff check <8 file code + test đụng>
All checks passed!

$ uv run ruff check .
Found 1 error.          # E501 benchmark/vision/accuracy/run.py:292 — ngoài phạm vi (ADR-043), như phase 16; không sửa theo yêu cầu

# nhóm trực tiếp (host Windows, CODEX_BRIDGE_ENABLED=false)
$ pytest tests/test_vision_verified_text.py tests/test_agent_task_renderer.py tests/test_agent_task_trace.py tests/test_qa_p16_e2e.py tests/test_qa_p10_verified_text.py tests/test_qa_p11_agent_task_renderer.py -q
317 passed, 19 skipped, 1 xfailed, 2 warnings in 49.85s

# phase 08-16 + QA liên quan (17 file)
400 passed, 191 skipped, 20 warnings in 444.51s (0:07:24)
# loop vision + prompt + manifest codex (10 file)
380 passed, 102 skipped, 2 warnings in 210.16s (0:03:30)
```
Skip = ca cần PostgreSQL cô lập (`disposable_database`, `127.0.0.1:55437` không tới được từ host) và ca cần `node`/worker; cùng lý do như be-developer-r2 phase 16. 20 warnings `PydanticSerializationUnexpectedValue` giống số trước phase 17 (r2 ghi 20).

Test mới/đổi (tên):
- `tests/test_vision_verified_text.py`: `test_a_candidate_holding_a_typed_value_is_marked_and_the_others_are_not`, `test_without_typed_values_the_result_is_exactly_what_it_was_before`, `test_derived_from_typed_overlap_rule` (10 ca: hoa/thường, khoảng trắng, chứa/nằm trong, 1 ký tự, rỗng); **2 test loop cần DB, chưa chạy được ở host**: `test_a_candidate_holding_a_value_the_agent_typed_is_marked_in_the_stored_assessment` (agent gõ "Viết báo cáo" -> khoá `derived_from_typed` có trong `task_assessment`, step log chỉ độ dài), `test_nothing_typed_in_the_session_leaves_the_stored_shape_unchanged`. Chúng bám khuôn của `test_the_stored_assessment_carries_only_verified_quotes...` và `test_two_typed_values_on_the_same_form_both_run`; **chưa có bằng chứng chạy** — cần chạy trong container postgres tạm như r2 phase 16.
- `tests/test_agent_task_trace.py`: `test_a_session_stored_before_phase_17_reads_with_the_flag_false_and_keeps_its_hash`, `test_the_typed_flag_is_kept_hashed_and_round_trips` (gồm khoá lạ trên item bị từ chối `assessment_unavailable`).
- `tests/test_agent_task_renderer.py`: `test_a_candidate_holding_a_typed_value_is_not_asserted_and_the_note_says_why` (không có assertion cũ, ghi chú không chứa chữ nào kể cả giá trị requester), `test_when_every_candidate_holds_a_typed_value...`, `test_a_clean_candidate_is_still_asserted_whatever_value_the_requester_types`, `test_the_typed_note_is_not_mixed_up_with_the_source_policy_note`.
- `tests/test_qa_p16_e2e.py`: `test_f5_01` đổi trạng thái (trace có cờ: marker khác giá trị -> không có assertion cũ + ghi chú); thêm `test_f5_04` (phiên cũ không cờ vẫn assert chữ cũ — giới hạn đã biết, ghim để lộ khi đổi); `test_f4_01` giữ kỳ vọng, docstring ghi nguyên nhân; thêm `test_f4_02` (kể cả khi kết quả được quan sát, chữ chứa từ khoá gõ bị loại).
- Fail trên code cũ / pass trên code mới: các test mới dùng tham số/trường chưa có ở code cũ (`verify_quotes(..., typed)`, `derived_from_typed` ở contract đóng `extra="forbid"`, ghi chú `stop_conditions`) nên fail ở code cũ theo cấu trúc; không chạy lại trên bản cũ (không dùng git stash/revert theo luật phạm vi).

## Việc cho phiên chính (tiêu chí 5, tôi không chạy)

File đổi ảnh hưởng image: `apps/control-plane/domain/verified_text.py`, `apps/control-plane/application/vision_agent_loop.py` (chạy trong temporal-worker), `apps/control-plane/application/agent_task_renderer.py` + `packages/contracts/src/auto_at/contracts/agent_task_trace.py` (control-plane, API tạo draft). Build lại **control-plane + temporal-worker** (worker playwright và dashboard không đổi; không cần build lại).
Bước marker (script không đổi): phiên cũ không có cờ nên PHẢI tạo phiên mới sau khi build, rồi chạy lại ca marker với giá trị khác giá trị task:
```
uv run python scripts/run_agent_task_draft_e2e.py --out <dir> --project-suffix <r3> setup
... sessions --name marker-todo [--again]     # phiên mới, control plane mới
... case def                                  # d/e/f + duyệt marker (12 ký tự khác "Viết báo cáo") -> mong đợi run `passed`
... sessions --name pos-login --name pos-todo --name pos-search ; positive --name <từng tên> ; reruns --name <từng tên> --count 5   # ba test chính vẫn passed
... scan --name marker-todo ; teardown
```
Mong đợi: ứng viên `hoàn thành: <tên việc>` có cờ nên test marker không assert nó (chỉ `visible/enabled`; `stop_conditions` có dòng "left out ... typed in the session"); login mất assertion "Xin chào, demo" (chứa "demo"), search vẫn chỉ control. Đây là đánh đổi cố ý (ADR-047). Chạy thêm 2 test loop DB và nhóm DB trên container postgres tạm: `tests/test_vision_verified_text.py tests/test_agent_task_trace.py tests/test_vision_agent_loop.py tests/test_vision_agent_task_assessment.py`.

## GRAPH_UPDATE
- graph đã cập nhật: `agent-task-draft` (đoạn "Chữ đã gõ trong ứng viên assertion (phase 17, F5/F4)"), `vision-agent-loop` (bullet phase 17). Không tạo/xoá file, không đổi quan hệ import (test mới chỉ dùng import đã có) nên không `sync --apply`; `hgraph sync <slug>` (dry-run) chỉ liệt kê chênh lệch cũ của phase 08-16 (13 file/graph `agent-task-draft`, 2 file `vision-agent-loop`), tôi không áp.
- file mới đã đưa vào graph: không có
- `hgraph check`: `hgraph check — 8 graph, 561 file source` / `✔ Không có vấn đề.` (exit 0)
- `hgraph check --changed`: exit 1 (`File vừa đổi: 75`, `✖ [uncovered-changed]`), toàn đường dẫn tiền tố `auto-at-ui/` của file tracked chưa commit (false positive đã biết, memory `hgraph-run-from-auto-at-ui`); `grep` các file phase 17 (`verified_text`, `agent_task_renderer`, `agent_task_trace`, `test_vision_verified`, `test_agent_task`, `test_qa_p16`, `047`) trong output = 0. Đối chiếu bằng `hgraph check` đầy đủ (exit 0).

## Dọn dẹp
Không mở docker/stack/server; không còn tiến trình. Một lệnh pytest dài tự chuyển nền (đã kết thúc, exit 0). File tạm trong scratchpad (`g1.txt`, `g2.txt`, `bt*`), không ở repo.
