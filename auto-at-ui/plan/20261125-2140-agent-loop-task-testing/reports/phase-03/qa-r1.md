STATUS: PASS

QA VERDICT: PASS
GRAPH: `hgraph check` -> "7 graph, 530 file source / Không có vấn đề." (đã `hgraph add vision-agent-loop tests/test_qa_p3_page_text_snapshot.py`). `hgraph check --changed` vẫn `[uncovered-changed]` 15 file dev (false positive đã biết khi chạy từ auto-at-ui/, `hgraph which` xác nhận thuộc graph); file QA mới không nằm trong danh sách.
Đã test: 26 case tự động mới + nhóm dev + 5 phiên thật — pass 26 / fail 0 (4 skip: payload bị contract từ chối trước renderer)
FAIL: không có thuộc phase 03. Ngoài phạm vi, có sẵn từ HEAD: `tests/test_qa_r8_agent_evidence.py:370` (HEAD `vision-dom.ts` dòng 110 đã dùng `type === "hidden" || (type === "password" && !credentials)`; grep chuỗi cũ ở HEAD = 0; file test không đổi so với HEAD) -> do phase 01, không sửa.

## Output thật
```
tests/test_qa_p3_page_text_snapshot.py: 26 passed, 4 skipped in 1.79s
nhóm tiêu chí 4 (6 file): 293 passed, 10 skipped in 153.38s  (10 skip = bridge process chỉ chạy trong container Linux)
benchmark + qa_p2 + contracts + boundaries + Q: 257 passed, 7 skipped in 2.61s
uv run ruff check .: All checks passed!
tests/test_qa_r8_agent_evidence.py: 1 failed, 48 passed (test_worker_dom_skips_private_inputs_and_redacts_sensitive_names, có từ HEAD)

run_task_stability.py report (p3qa): Verdict STABLE; Runs: 5, completed 100%, agreement 100%, expected match 100%
login-failure achieved (25.5s, 2 dom) | broken-save not_achieved (25.4s, 2 dom) | broken-counter not_achieved (20.3s, 2 dom)
search-results achieved (35.5s, dom dom image) | modal-open-close achieved (35.5s, dom x3)
```
Lượt model lấy từ `codex_bridge_jobs` theo session id trong `.pytest-artifacts/task-stability/p3qa/runs.jsonl`. 3 task phụ thuộc chữ: 2 lượt/phiên, không xin ảnh (r3 ~3; 1 mẫu/task nên chỉ là chỉ báo). 25 sự kiện `vision.dom.page_text` ở worker Playwright.

## Tiêu chí
1 PASS (Q01, Q02). 2 PASS: byte-for-byte với `render_snapshot` của HEAD trên 300 ca ngẫu nhiên (Q03), section sau control (Q05), 12 payload hostile giữ nguyên một dòng nháy JSON và round-trip (Q07), prompt dựng thật giữ một dòng `Target mode: read-only`, sentinel bị vô hiệu (Q14). 3 PASS (Q12, Q13). 4 PASS. 5 PASS (Q09-Q11). 6 PASS. 7 PASS.

## Phát hiện không chặn
- N1: U+2028/U+0085 trong chữ trang vẫn nằm nguyên trong dòng quote (`ensure_ascii=False`; contract nhận `a\u2028b\x85c`, Q08). Không tạo dòng control giả khi tách theo `\n`; chỉ `str.splitlines()` thấy dòng mới. Giống tên control từ trước. Gợi ý: loại các ký tự này ở contract hoặc escape.
- N2: `page_text_truncated=True` không kèm mục và không `skipped` thì không in gì (worker không phát tổ hợp này).
- `render_snapshot` vẫn cắt cứng `[:max_chars]` như HEAD; URL trang quá dài có thể cắt giữa mục chữ (hành vi cũ).

## Chưa test được
- Prompt-injection thật: fixture `task-ui` chỉ có chữ alert/status/heading là hằng (input chỉ vào value/aria-label/li), không có đường chữ giả vào alert nếu không sửa fixture -> chỉ kiểm mức unit (Q07, Q14 + test dev). Không phát hiện đường nào chữ trang đổi hành vi agent ngoài task.
- Nội dung prompt thật gửi bridge (bảng chỉ lưu hash; bằng chứng gián tiếp).
- `refresh_manifest.py` không chạy lại (dev báo 0 refreshed; test benchmark qua). `tests/test_vision_page_batch.py` không chạy (dao động sẵn, ngoài blast radius).
- Stress test: không cần, render chạy trên <= 124 mục.

Tài liệu: `D:\Person\CaoHoc\KhoaLuanTotNghiep\agent-at\auto-at-ui\plan\20261125-2140-agent-loop-task-testing\qa\phase-03\test-cases.md`, `...\qa\phase-03\test-report.md`; automation `D:\Person\CaoHoc\KhoaLuanTotNghiep\agent-at\auto-at-ui\tests\test_qa_p3_page_text_snapshot.py`.
Dọn dẹp: không mở tiến trình nào; stack compose và postgres fixture giữ nguyên. Không commit.
