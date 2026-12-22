STATUS: PASS

QA VERDICT: PASS
GRAPH: `hgraph check` -> `8 graph, 560 file source / Không có vấn đề.` (exit 0). `hgraph check --changed` -> `File vừa đổi: 74`, `[uncovered-changed]` chỉ đường dẫn tiền tố `auto-at-ui/` (false positive đã biết, git root ở thư mục cha); `hgraph which` từng file untracked: đều thuộc graph, trừ `tests/test_qa_p15c_fixes.py` (file test QA, như mọi file test QA trước; ghi nhận thấp).
Đã test: 8 ca QA mới + ma trận AC1–AC7 / tiêu chí 1–8 (xem test-cases.md) — pass 8 / fail 0; hồi quy: container 72 + 845 passed (26 skipped, 2 xfailed), host 281 passed; dashboard 80/80; typecheck dashboard và worker sạch.
FAIL: không có.

Chi tiết đầy đủ: `qa/phase-16/test-report.md` (kiểm chứng DB, output test, graph, F4/F5, chưa test được) và `qa/phase-16/test-cases.md` (ma trận truy vết).

## Điểm chính

1. Dữ liệu r2 khớp DB thật: 22/22 run trong `state.json` khớp `test_runs.status`; 15 rerun (5 login, 5 todo, 5 search) toàn `passed`, cùng `test_case_id` với draft; 6 draft `approved`, requester `task-e2e-requester` khác reviewer `task-e2e-reviewer`.
2. Quét độc lập 30 bảng + log 4 container (12 giờ): giá trị mẫu chỉ ở bốn nơi khai báo (`generated_test_drafts.playwright_test_source`, `test_cases.specification`, `test_runs.request`, `outbox_events.payload`) và các cột chữ tự do đã chấp nhận ở phase 15c (khi câu task chứa giá trị); marker `ZQ4471-todo1` chỉ ở bốn nơi khai báo; `audit_events`, `generation_requests` sạch; log 0 lần. Lưu ý: source lưu tiếng Việt dạng thoát `\uXXXX`, quét phải dùng cả dạng thoát.
3. F5: tái hiện bằng `tests/test_qa_p16_e2e.py::test_f5_01...`. Chỉ gây false `failed` (an toàn), không tiêu chí nào đòi nên KHÔNG là FAIL phase 16; làm yếu thiết kế "người A nhập giá trị riêng" (mức trung bình). Phiên chính cần hỏi user: tham số hoá assertion theo giá trị hay loại ứng viên chứa giá trị gõ (trace không giữ giá trị gõ nên cần thêm dữ liệu từ phiên).
4. F4: tái hiện (`test_f4_01`): `search-results` chỉ assert hai điều khiển (`getByText/getByLabel`), không assert kết quả; `passed` không chứng minh kết quả tìm. Không vi phạm chữ AC; là nợ chất lượng, chờ user quyết.
5. Ngoài phạm vi, không chặn: `uv run ruff check .` 1 lỗi E501 `benchmark/vision/accuracy/run.py:292`.

## Chưa test được

- Chạy lại thật qua API (tuỳ chọn): không làm, đã có 15/15 từ r2 đối chiếu DB.
- Ca âm a–j không chạy lại độc lập (tốn phiên model/ghi DB); dựa events r2 + 29 ca e2e DB tự động pass.
- Artifact trace zip không quét lại; screenshot không xem; log ngoài 12 giờ, Loki/fluent-bit, Temporal history không quét.
- Dashboard image trên stack là bản cũ; 4b chỉ kiểm qua API/test.
- Stress test: không cần — không đụng vòng lặp lớn, truy vấn không index, job hàng loạt, transaction/lock.

## Môi trường và dọn dẹp

Container tạm `qa16-pg`, `qa16-pytest` (cách của `be-developer-r1.md`, thêm sao chép `plan/` vì `test_qa_p15c_fixes.py` đọc phase-16 doc): đã `docker rm -f`, `docker ps -a | grep qa16` = 0. Không đụng stack, `makemoney-*`, DB (chỉ `SELECT`).

## Tài liệu

- `plan/20261125-2140-agent-loop-task-testing/qa/phase-16/test-cases.md`
- `plan/20261125-2140-agent-loop-task-testing/qa/phase-16/test-report.md`
- `tests/test_qa_p16_e2e.py` (mới)
