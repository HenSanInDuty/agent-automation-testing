STATUS: PASS

# Leader review phase 10 (r1)

CONVENTION: AGENTS.md, docs/code-standards.md — khớp. `domain/verified_text.py` thuần (chỉ import `re`), không I/O, không import ngược; model không tự đặt chữ kỳ vọng.
GRAPH: `hgraph check` = "8 graph, 540 file source — Không có vấn đề." `hgraph check --changed` exit 1 chỉ do dương tính giả đã biết (file tracked chưa commit tiền tố `auto-at-ui/`: workers/playwright/...). `hgraph which` xác nhận: `verified_text.py` và `test_vision_verified_text.py` → agent-task-draft + vision-agent-loop; `vision_agent_loop.py` → vision-agent-loop, vision-exploration; 3 file r2 → agent-task-draft. File mới đã vào graph: có (tiêu chí 8 đạt).

## BLOCKING
Không có.

## Đối chiếu trọng tâm
(a) Controller quyết định: `verify_quotes` (`verified_text.py` `_kind_of`) chỉ trả `kind` khi đoạn trích bằng đúng một mục đã quan sát (page_text/tên control) hoặc nằm trong một mục `page_text` (không phải control_name). Text của ứng viên là chính đoạn trích đã chuẩn hoá, mà đoạn đó hoặc bằng mục quan sát hoặc là chuỗi con của nó, nên không có đường cho chữ bịa lọt (test b, c). Giới hạn 160 ký tự.
(b) Chỉ `met`: `if check.status != "met": continue`. Bare stop / step limit: hunk `vision_agent_loop.py` chỉ gắn khoá ở nhánh `task_result` (`from_task_result(...)`); các nhánh CodexStop/step limit không đổi.
(c) `ObservedText` bị chặn 200 mục, chỉ trong bộ nhớ (biến cục bộ `seen`), chỉ thêm `page_text` và `element.name`, không giữ giá trị field.
(d) Không lưu `page_text` thô: chỉ items khớp, tối đa 100.
(e) Hành vi vòng agent không đổi: hunk phase 10 chỉ `seen = ObservedText()`, `seen.add(bound.observation)` (không gọi model/IO) và gắn khoá vào dict trả về; không đổi số lượt, retry, ngân sách, prompt, định dạng `task_result`. `verify_quotes` không ném ngoại lệ với dữ liệu hợp lệ. Các hunk khác trong file (page_text capability, render_page_text, frozen_clock) thuộc phase khác, không review.
(f) Thuần: đạt.
(g) Luật khớp: whole-item match cho mọi độ dài; fragment chỉ từ 2 ký tự và chỉ với mục page_text, phân biệt hoa/thường. `"1"` chỉ khớp khi cả mục page_text là "1"; `"OK"` (2 ký tự) khớp mọi đoạn page_text chứa "OK" — ứng viên là chữ có thật trên trang nên không phải bịa, rủi ro là ứng viên vô nghĩa/lỏng (assertion `toContainText("OK")` luôn đúng). Không chặn vì: ứng viên chỉ là gợi ý, phase 11 vẫn là renderer/bản nháp, và ponytail comment đã ghi ngưỡng để nâng theo số liệu thực. Gợi ý nếu phiên thật cho nhiều rác: nâng `FRAGMENT_MIN_CHARS` lên 3-4 hoặc chỉ cho fragment khi trích có độ dài >= 4 hoặc có ký tự chữ.

## Phần r2
- `compute_hash`: bỏ khoá khi `None` trên dict đã dump. Hai gói khác nội dung không thể cùng hash: gói không có `verified_text` ≡ gói có `None` (cùng ngữ nghĩa, cùng payload cũ); gói có `verified_text` (kể cả `items=[]`, vì khi đó giá trị là object không phải None) vẫn băm khoá nên khác. Test đối chiếu hash cũ độc lập bằng sha256. Đúng và an toàn. Lưu ý nhỏ: `model_dump_json()` vẫn ra `"verified_text":null`, chỉ hash bỏ.
- Không qua luật che ref: lập luận đúng — mục chỉ tồn tại khi bằng/nằm trong chữ trang hay tên control đã quan sát, ref là bookkeeping của controller. Che sẽ làm hỏng `12:30`. Còn lại: nếu một trang thật hiện chữ dạng `1:7`, mục đó là chữ trang (ghi trong docstring). Chấp nhận.
- Trần: `VERIFIED_ITEMS_MAX=100` (domain) = `VERIFIED_TEXT_ITEMS_MAX=100` (contract); quá trần tính vào `dropped`; text <=160 khớp `PAGE_TEXT_MAX_CHARS`; `check_index < AGENT_TASK_CHECKS_MAX`. Có test 300 → 100/200 và test 101 → refusal.
- Test `surprise`: dòng `test_agent_task_trace.py:392` còn nguyên và vẫn đúng nghĩa (model đóng, khoá lạ ở mức assessment bị từ chối); thêm biến thể `surprise` trong `verified_text`.
- Dashboard (tiêu chí 6): `vision-task-assessment-model.ts` không có parse chặt/`surprise` nào với khoá mới (grep rỗng); phase không đổi kiểu TS.

## Phạm vi
Mtime `test_qa_p08_*`, `test_qa_p09_*`: p08 07:28, p09 07:49 ngày 27 (không có diff git vì untracked); `domain/vision_task_assessment.py` (11-25) và `codex_bridge.py` (11-26) không bị sửa trong phase này; prompt không đổi trong hunk phase 10. Không thấy dấu hiệu sửa ngoài phạm vi. (Không so được nội dung p08/p09 với bản gốc vì untracked; developer r2 khai không đụng — chấp nhận.)

## OPTIONAL / ponytail
- `verified_text.py:L26`: shrink: `getattr(observation, "page_text", ()) or ()` phòng thủ cho observation cũ; hợp lệ vì tiêu chí 4(f), giữ.
- `verified_text.py:L16`: shrink: `VERIFIED_ITEMS_MAX` lặp hằng của contract (có comment trỏ nhau); có thể import từ contract nếu domain được phép, không bắt buộc.
- `verified_text.py:L33`: shrink: tham số `limit` của `ObservedText` chỉ để test trần; chấp nhận.
- Không có `delete/yagni/stdlib/native`, không có dependency mới.
- Dashboard TS test (tiêu chí 6) không được chạy lại trong review này (không đổi TS); QA/phase 16 chạy tiêu chí 7 thật.

## EVIDENCE
- `uv run ruff check .` → `All checks passed!`
- `CODEX_BRIDGE_ENABLED=false uv run pytest tests/test_vision_verified_text.py tests/test_agent_task_trace.py tests/test_vision_agent_loop.py tests/test_vision_agent_task_assessment.py -q -rs --basetemp=.pytest-artifacts/tmp-p10-leader -p no:cacheprovider` → `180 passed, 1 warning in 171.05s`, 0 skip (warning: pytest plugin rewrite không liên quan).
- `hgraph check` sạch; `hgraph check --changed` chỉ dương tính giả đã biết (xem trên).
