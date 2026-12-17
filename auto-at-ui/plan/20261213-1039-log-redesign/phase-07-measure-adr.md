---
phase: 7
title: "Đo lại, ADR, hồi quy"
status: completed
priority: P1
owner: both
qa: required
dependencies: [1, 2, 3, 4, 5, 6]
---

## Mục tiêu

Chứng minh bằng số đo rằng thiết kế mới đạt 12 tiêu chí của plan, ghi quyết định vào ADR, đồng bộ tài liệu và graph, và chạy hồi quy.

## Database Impact

Không đụng. Chỉ chạy câu SELECT để đo.

## File liên quan

Tạo:
- `docs/adr/0NN-log-design.md` — một ADR mới, số kế tiếp số lớn nhất đang có trong `docs/adr/`. Ladder: đã xem các ADR hiện có về observability, retention (ADR-006), activity; không ADR nào ghi thiết kế log tổng thể, và quyết định bỏ audit đọc frame cùng đổi mặc định `ArtifactPolicy` cần được ghi lại ở một chỗ.
- `plan/20261213-1039-log-redesign/reports/phase-07/measurements-after.md` — bảng số đo sau, cùng cấu trúc với `reports/survey/measurements.md`.

Sửa:
- `README.md` — mục observability / chạy local (đang có thay đổi chưa commit, sửa chồng lên): event log chính, cách tìm theo id trong Grafana, biến đường dẫn log.
- `docs/graphs/*.md` liên quan (`playwright-vision-worker`, `vision-exploration`, `vision-dashboard`, `codex-bridge`) nếu mô tả của chúng nhắc tới stage hoặc event đã đổi.
- `benchmark/vision/codex/manifest.json` — chỉ đóng dấu lại nếu nguồn mà manifest theo dõi đã đổi trong các phase trước.

Không sửa code sản phẩm ở phase này. Nếu QA tìm ra lỗi, lỗi quay về phase sở hữu file đó.

## Luồng dữ liệu của phase này

Không có luồng mới. Đo lại các luồng của phase 1 đến 6 trên stack local.

## Convention áp dụng

`AGENTS.md`: "Required checks" — đọc ADR liên quan; `uv run ruff check .`, `uv run pytest`. "Assistant token budget": log và bằng chứng để trên đĩa, đọc theo khoảng. "Boundaries requiring user direction": không chạm hệ thống production khi chưa được đồng ý.

## Graph liên quan

- `hgraph check` trong `auto-at-ui/` (đọc exit code trực tiếp); nếu báo lệch do thay đổi của các phase trước thì `hgraph sync` graph tương ứng và sửa phần mô tả bằng tay cho khớp. Không dùng `--changed`.
- `main.py` và `telemetry.py` chưa thuộc graph nào; không lập graph mới ở plan này.

## Các bước thực hiện

Backend (`be-developer`):
1. Viết ADR: bối cảnh (số đo nền), bốn lớp log và việc của từng lớp, danh sách event stdout được giữ kèm trường bắt buộc, danh sách stage activity còn ghi, quyết định của user ngày 2026-12-13 (dòng thao tác, audit đọc frame, trace và video), những gì chủ động không làm (frame vision, job dọn ba bảng, các điểm chậm ngoài log), và hệ quả. ADR cũng ghi: `duration_ms` của request streaming là thời gian tới khi trả header; `route` là mẫu đầy đủ còn `path` là đường dẫn thật; đọc frame thao tác không ghi audit trong khi đọc frame replay (`vision.replay_frame_read`) vẫn ghi, kèm lý do; ngoại lệ giữ trace cho run kiểm chứng bản nháp (nếu user giữ ngoại lệ đó). Không ADR hiện có nào nhắc `frame_read` (leader đã grep `docs/adr`).
2. Cập nhật README và mô tả graph.
3. `hgraph check`; đóng dấu lại manifest benchmark nếu cần.

Frontend (`fe-developer`):
4. Rà `docs/graphs/vision-dashboard.md` và phần README về dashboard cho khớp timeline mới.

Đo lại và hồi quy thuộc phần QA bên dưới; phiên chính dựng lại toàn bộ stack trước khi QA bắt đầu.

## Unit test phải viết

Không có test mới. Chạy toàn bộ: `uv run ruff check .`, `uv run pytest`, test và lint của `workers/playwright`, test và lint của `apps/dashboard`.

## Tiêu chí xong (checklist)

- [ ] `reports/phase-07/measurements-after.md` có đủ các mục tương ứng với số đo nền, mỗi số kèm lệnh đã chạy.
- [ ] Cả 12 tiêu chí của plan có kết quả ĐẠT / KHÔNG ĐẠT kèm bằng chứng.
- [ ] ADR mới đã viết; README và graph khớp.
- [ ] `hgraph check` sạch.
- [ ] Toàn bộ test và lint qua.
- [ ] Hồi quy trên fixture task-ui qua.

QA (bắt buộc), trên stack local đã dựng lại toàn bộ:
- **Tiêu chí 1:** để stack yên 60 phút, đếm dòng mức info của control-plane trong khoảng đó (`docker logs --since`). Đạt khi ≤ 5.
- **Tiêu chí 2, 3:** như QA của phase 1, chạy lại. Với tiêu chí 3: lọc dòng JSON `level=error` của control-plane và temporal-worker có `event` không bắt đầu bằng `uvicorn.` hay `temporalio.` và khác `logging.serialization_failed`; không dòng nào thiếu `error_type`.
- **Tiêu chí 4:** sau một phiên agent loop trên task-ui, `{service=~"auto-at-.+"} |= "<id phiên>"` ra ít nhất một dòng ở mỗi service: control-plane (`path`), temporal-worker (`vision.session.started` / `vision.session.finished`), playwright-worker (`session_id`).
- **Tiêu chí 10:** như QA của phase 3.
- **Tiêu chí 5, 7, 8:** như QA của phase 4, chạy lại.
- **Tiêu chí 6:** như QA của phase 5, chạy lại.
- **Tiêu chí 9:** như QA của phase 6 (chỉ khi user đã đồng ý cho xoá; nếu user hoãn thì ghi KHÔNG ĐO và lý do).
- **Tiêu chí 11:** như QA của phase 2, chạy lại.
- **Tiêu chí 12:** toàn bộ test và lint.
- **Hồi quy:** bộ agent loop trên fixture task-ui: `uv run python scripts/run_task_stability.py run --project <dự án> --base-url http://task-target:7300 --repeat 3 --out .pytest-artifacts/task-stability/log-redesign-final` rồi `… report --out <cùng thư mục>`. So `summary.md` với lần chạy gần nhất trước plan này (đường dẫn kết quả ghi trong `plan/20261125-2140-agent-loop-task-testing/README.md`; nếu không còn file kết quả thì dùng ba phiên nền của phase 4 làm mốc và ghi rõ). Tỉ lệ đạt thấp hơn thì chạy lại một lần rồi mới điều tra.
- **Đo lại thời gian một bước vision.** Các mốc `operation.prepared` / `operation.executing` không còn sau phase 4, nên dùng ba số còn so được, ghi cạnh số nền ở mục 4e của `reports/survey/measurements.md`: chu kỳ `operation.completed` → `operation.completed` kế tiếp trong cùng phiên (nền p50 11,37 s, p95 25,23 s); `codex.queued` → `codex.completed` (nền p50 6,55 s, p95 10,36 s); `duration_ms` mới của `operation.completed` so với `operation_execute` ở log worker (nền p50 5,8 s). Kỳ vọng: chu kỳ không dài hơn; plan không hứa nhanh hơn.
- **mongchiton.vn:** chỉ chạy khi phiên chính đã hỏi và user đồng ý (production, chỉ đọc, cờ tắt). Không chạy gì trên `localhost:1000`.

## Rủi ro & tín hiệu nhận biết hỏng

- Đo "1 giờ yên" cần không ai mở dashboard; một tab vision mở sẵn sẽ sinh request. Đóng tab hoặc ghi rõ điều kiện đo.
- Số đo nền lấy trong 9 giờ có nhiều phiên; số đo sau phải ghi rõ khoảng thời gian và số phiên để so theo tỉ lệ, không so số tuyệt đối.
- Hồi quy agent loop dao động theo model; một lần chạy thấp hơn chưa đủ kết luận. Chạy lại một lần trước khi quy cho thay đổi của plan.
- Thay đổi chưa commit có sẵn trên nhánh có thể tự gây lỗi test không liên quan tới plan: so với mốc `reports/phase-01/test-baseline.md` lấy ở bước 0 của phase 1.
