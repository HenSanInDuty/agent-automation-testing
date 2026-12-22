STATUS: PASS

QA VERDICT: PASS
GRAPH: `hgraph check` -> `8 graph, 560 file source / ✔ Không có vấn đề.`; `hgraph check --changed` -> `File vừa đổi: 73`, `[uncovered-changed]` chỉ gồm đường dẫn tiền tố `auto-at-ui/` (false positive đã biết, git root ở thư mục cha), không có drift/stale-file.
Đã test: 41 ca (29 hàm) trong `tests/test_qa_p15c_fixes.py` - pass 41 / fail 0 (host 33 passed 8 skipped DB; container 18 passed 23 skipped node)
FAIL: không
Chưa test được:
- Run/phiên thật trên stack (worker image mới, model thật) - việc của phase 16 r2.
- Spec TS riêng không viết (probe pytest chạy `contract.ts` thật + `contract.spec.ts` của developer).

Bằng chứng chính
- F1 (route -> worker contract thật qua tsx): `POST /runs` dựng 5 khoá kèm traceparent, worker chấp nhận; từ chối 13 dạng traceparent sai và 5 khoá lạ. Trên `contract.ts` của HEAD: `3 failed, 21 passed` (F1-01/02/08); code mới 24 passed.
- F2 (trong container có DB): quan sát trước không thành ứng viên (2-obs, 3-obs, quan sát cuối trống), chữ cuối/đầu+cuối vẫn thành, phiên 1 lượt, login-success "Xin chào, demo" và search-results vẫn đúng. Bỏ dòng reset -> `4 failed, 5 passed`; code thật 9 passed.
- F3/(i): ADR-047 nơi 9, Q11, Rủi ro khớp `ARTIFACT_PLACES_EXPECTED`, `FREE_TEXT_PLACES`, `VALUE_IN_TASK_TEXT` (đối chiếu `tasks.v1.json`), `case_i` và phase-16 3(i)/4, khớp `user-answers-r1.md`.
- Hồi quy: container 368 passed 1 skipped (verified_text, agent_task_draft_e2e/routes, renderer, vision_agent_loop*, assessment); host 37 passed 25 skipped; worker typecheck sạch, `contract.spec.ts`+`observability.spec.ts` 20 passed 1 skipped; `ruff check .` sạch.
- Stress test: không cần - không đụng vòng lặp tập lớn, query, job hàng loạt, transaction/lock.

Nhận xét không chặn: `.dat`/`.html` khớp chuỗi con; regex worker có cờ `i` (hex hoa); test route dùng DB giả.

Dọn dẹp: `qa15c-pg`, `qa15c-pytest` đã `docker rm -f` (0 container còn lại); file tạm `workers/playwright/src/qa-old-contract.ts` đã xoá; không còn tiến trình.
Tài liệu: `plan/20261125-2140-agent-loop-task-testing/qa/phase-15c/test-cases.md`, `.../test-report.md`; automation `tests/test_qa_p15c_fixes.py`.
