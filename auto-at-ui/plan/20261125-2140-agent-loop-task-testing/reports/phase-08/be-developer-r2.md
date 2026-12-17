STATUS: DONE

CONTEXT_CHECK
- conventions: docs/code-standards.md, AGENTS.md
- graphs: agent-task-draft
- blast radius: 0 file phụ thuộc (hgraph brief)

## Sửa
1. AC4 (blocking). `apps/control-plane/domain/agent_task_trace.py` `_without_refs` (gọi cuối `_assessment`): thay mọi token `digits:digits` trong `summary`, `checks[].expectation`, `checks[].evidence` bằng `…` (1 ký tự nên không vượt max_length). Các trường vẫn giữ.
   - Ladder: mẫu ref sẵn có chỉ là `AGENT_REF_PATTERN = ^[0-9]+:[0-9]+$` (`codex_bridge.py:421`, fullmatch, không quét được văn xuôi) nên không tái dùng; viết regex quét `(?<!\d)\d+:\d+(?!\d)`.
   - Luật + trần (comment `ponytail:` trong code): giờ `12:30` và tỉ số `3:1` cũng bị che (dương tính giả, chấp nhận vì văn bản advisory); `12:30:45` thành `…:…`. Không che ref viết dạng khác (vd "version 1 node 7").
   - Đề nghị cho user: ADR-047 không thấy hạ nguồn nào cần văn bản tự do của assessment để dựng test; cân nhắc bỏ `summary`/`evidence` khỏi gói vết. Tôi KHÔNG bỏ.
2. `domain/agent_task_trace.py` (parse UUID) và `seal(...)`: `ValueError` thô và `ValidationError` (target_url > 2000) giờ là `AgentTaskTraceRefused("evidence_unavailable")` (không có mã hợp hơn; UUID lỗi kèm `step_index`).
3. Docstring contract `packages/contracts/.../agent_task_trace.py` ghi giới hạn: giá trị đã gõ mà model trích trong free text không thể loại ở đây; phase 11/14 không được render/hiển thị như bản ghi tin cậy khi chưa quyết định.

## Contract / hash
- Hình dạng contract không đổi (không thêm/bớt trường). Chỉ docstring.
- `trace_hash`: assessment không chứa ref/dạng d:d thì chuỗi không đổi, hash không đổi. Gói có ref trong text thì hash đổi. Gói vết không lưu ở đâu (dựng theo yêu cầu) nên không có hash cũ cần migrate.

## Test mới (tests/test_agent_task_trace.py)
- ref trong summary/expectation/evidence bị che, trường giữ, assessment sạch không đổi
- che không làm vượt giới hạn độ dài, xác định (cùng hash)
- operation_id không phải UUID thành refusal; target_url quá dài thành refusal

## Output thật
- `uv run ruff check .`: All checks passed!
- pytest (5 file, CODEX_BRIDGE_ENABLED=false): `2 failed, 152 passed, 3 warnings in 50.13s`, 0 skip. 2 failed = đúng kỳ vọng, XPASS(strict) của QA:
  - test_p08_non_uuid_operation_id_in_step_log_is_a_refusal_not_a_crash
  - test_p08_agent_ref_written_in_the_assessment_summary_does_not_reach_the_trace
  QA r2 gỡ nhãn xfail. (Lần chạy đầu có 1 error do Postgres 55437 đóng kết nối giữa chừng; chạy lại sạch.)
- `hgraph check`: Không có vấn đề.

GRAPH_UPDATE
- graph đã cập nhật: không cần — không thêm/xoá file, không đổi import trong graph (chỉ thêm `re` stdlib)
- file mới: không
- hgraph check: ✔ Không có vấn đề.
