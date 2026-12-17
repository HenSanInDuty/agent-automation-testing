---
phase: 4
title: "Sự kiện tiến độ và audit phía server"
status: completed
priority: P1
owner: be-developer
qa: required
dependencies: []
---

## Mục tiêu

1. Vòng vision ghi ít dòng `activity_events` hơn.
2. SSE chỉ đọc dòng mới ở mỗi nhịp và không chặn event loop.
3. Đọc một frame chỉ truy vấn đúng frame đó và không ghi audit.
4. Temporal-worker phát hai dòng log vòng đời cho mỗi phiên vision, để tìm được phiên trong Loki sau khi dòng `httpx` đã tắt ở phase 1.

Số đo nền:
- Toàn bộ dữ liệu: `origin.observed` 6 510 dòng, `operation.prepared` 5 364, `operation.executing` 5 364, `edge.proposed` 2 372, `locator.verified` 1 752, `state.restore_started` 1 032 trên tổng 31 316. `vision.operation_frame_read` 6 039 / 9 937 dòng audit.
- 7 ngày gần nhất (233 phiên, chủ yếu agent loop): 31 dòng mỗi phiên; `origin.observed` 2 139, bốn stage `codex.*` 2 090, `operation.prepared` + `operation.executing` 976, `edge.proposed` + `locator.verified` 298 trên tổng khoảng 7 230. Với cách dùng hiện nay mức giảm kỳ vọng là 25% đến 40%, không phải 65% như tính trên toàn bộ dữ liệu.

## Database Impact

Không đổi schema, không migration, không xoá dòng cũ.

- `activity_events`: ít INSERT hơn. Cách chống trùng (SELECT rồi INSERT) giữ nguyên.
- `audit_events`: không còn INSERT cho `vision.operation_frame_read`.
- Người đọc khác: `activity_events` chỉ có `api/v1/routes/activities.py`, `api/v1/routes/vision.py` và dashboard; `audit_events` chỉ có bộ đếm ở `api/v1/routes/operations.py:102-106`.

## File liên quan

Sửa:
- `apps/control-plane/domain/activity.py` — danh sách `_VISION_PROGRESS` (dòng 23-160), allow-list của `operation.*` (158-162), kiểm `origin.observed` (265-268), vòng kiểm kiểu giá trị (307-310). 73 file phụ thuộc; không đổi chữ ký `ActivityEvent.create_vision_progress`.
- `apps/control-plane/infrastructure/persistence/vision_unit_of_work.py` — `_observe` (398-410), `edge.proposed` (265-268), `locator.verified` (379), nơi ghi activity `started` (137) và các activity kết thúc.
- `apps/control-plane/infrastructure/persistence/repositories.py` — thêm một truy vấn frame theo id trong `SqlAlchemyVisualTraceRepository` (cạnh `snapshot`, ~1286). Không sửa `SqlAlchemyActivityEventRepository.append`.
- `apps/control-plane/application/vision_origins.py` — `RecordVisualOrigins.capture` (12-26).
- `apps/control-plane/application/vision_trace_events.py` — `state.restore_started` (923).
- `apps/control-plane/application/vision_events.py` — `edge.proposed` của đường legacy (378).
- `apps/control-plane/application/vision_results.py` — `read_frame` (320-335).
- `apps/control-plane/api/v1/routes/activities.py` — `stream_activities` (93-122).
- `apps/control-plane/api/v1/routes/vision.py` — `_session_activities` (660-680), route danh sách (683-692), luồng `…/activities/stream` (695-730).
- Test: `tests/test_activity.py` (fake ở dòng 29-44), `tests/test_vision_progress.py`, `tests/test_vision_origins.py`, `tests/test_vision_routes.py` (fake `_session_activities` ở 25-75), `tests/test_vision_event_processor.py` (dòng 332 khẳng định `edge.proposed`), `tests/test_vision_results.py` (đường đọc frame, 61 và 127), `tests/test_vision_live_persistence.py`, `tests/test_dashboard_route_contracts.py`.

Không tạo file mới.

## Luồng dữ liệu của phase này

Ghi: vòng vision → `uow.progress(...)` hoặc `_progress(session, …)` trong transaction sẵn có → `ActivityEvent.create_vision_progress` (kiểm stage và metadata) → `append` → `activity_events`.

Đọc: dashboard mở SSE → lần đầu tải toàn bộ lịch sử → mỗi 5 giây truy vấn `occurred_at > mốc` → gửi dòng chưa gửi.

Frame: `GET /api/v1/vision/explorations/{session_id}/operation-frames/{frame_id}` → kiểm quyền trên phiên (`VisionReplay(...)._session(...)`) → một dòng `visual_operation_frames` theo id → đọc RustFS → kiểm kích thước và checksum → trả ảnh.

Log vòng đời: nơi vòng vision chuyển phiên sang đang chạy và sang trạng thái kết thúc → `log_event` → stdout của temporal-worker → Loki.

## Convention áp dụng

`AGENTS.md`, "Code organization rules": `domain/` thuần (không import FastAPI, persistence); route chỉ gọi use case; `infrastructure/` hiện thực repository; mỗi thay đổi hành vi kèm test. "Required checks", điểm 6: giữ audit trail cho thao tác thay đổi dữ liệu — phase này chỉ bỏ audit của thao tác **đọc** frame thao tác theo quyết định của user.

## Graph liên quan

- Đọc trước: `docs/graphs/vision-exploration.md`, `docs/graphs/vision-agent-loop.md`, `docs/graphs/vision-dashboard.md`.
- Không thêm hay xoá file. Sau khi xong chạy `hgraph check` trong `auto-at-ui/`, đọc exit code trực tiếp. Không dùng `--changed`.

## Các bước thực hiện

0. **Số đo nền (phiên chính làm trước khi giao developer).**
   - Chọn một task trong `benchmarks/task-ui/tasks.v1.json`; chạy `uv run python scripts/run_task_stability.py prepare --project <dự án> --origin http://task-target:7300` rồi `… run --project <dự án> --base-url http://task-target:7300 --repeat 3 --out .pytest-artifacts/task-stability/log-redesign-before` (giới hạn ở task đã chọn bằng tham số của script; xem `--help`).
   - Với từng phiên: `select stage, count(*) from activity_events where visual_exploration_session_id = '<id>' group by 1`, và số dòng `audit_events` phát sinh.
   - Ghi vào `reports/phase-04/baseline.md`: lệnh đã chạy, tên task, ba id phiên, bảng theo stage, trung vị dòng mỗi phiên, và **mức giảm kỳ vọng** = phần của các stage sẽ bỏ cộng phần `origin.observed` sẽ gộp.
   - **Cổng:** nếu mức giảm kỳ vọng dưới 25% thì dừng, báo user trước khi giao developer (tiêu chí 5 của plan sẽ không đạt với tập stage đã quyết).
1. `_observe`: không ghi activity khi `operation.status` là `prepared` hoặc `executing` (hiện hàm ghi trước rồi mới `return`; đảo thứ tự). Các trạng thái kết thúc (`completed`, `rejected`, `failed`) vẫn ghi, thêm `duration_ms` (tham số đã có của `_observe`) vào metadata.
2. Bỏ ghi `edge.proposed` ở `vision_unit_of_work.py:265-268` và `vision_events.py:378`. Bỏ ghi `locator.verified` (`vision_unit_of_work.py:379`); nhánh `locator.*` không phải verified giữ nguyên.
3. Bỏ ghi `state.restore_started` (`vision_trace_events.py:923`). Đường khôi phục đã có `state.restored` và `state.restore_failed` (1421, 1429). Lưu ý: các `raise VisualOperationStopped("state_restore_failed")` ở 863, 904, 913, 984 nằm ngoài khối đó; lỗi ở các chỗ này chỉ hiện qua `reason_code` của phiên, như hiện nay.
4. `RecordVisualOrigins.capture`: gom các origin mới của một lần `capture()` thành **một** lời gọi `uow.progress` với stage `origin.observed`, metadata `{"origins": [{"origin": …, "request_kind": …}, …]}`, `progress_key` = `origins:` + SHA-256 của danh sách khoá mới đã sắp xếp. Vẫn dùng `self.seen`. Lần `capture()` không có origin mới thì không ghi. `origin.observation_unavailable` và `origin.observations_limited` giữ nguyên.
5. `domain/activity.py`:
   - `origin.observed`: hiện dòng 265-266 gọi `VisualExternalOrigin.model_validate({**safe_metadata, "observed_at": …})`, đòi `origin` và `request_kind` ở cấp một. Đổi sang kiểm từng phần tử của `origins` bằng chính model đó; giới hạn độ dài danh sách theo giới hạn sẵn có của worker.
   - vòng kiểm cuối (307-310) loại mọi giá trị không phải `str/int/float/bool`: cho phép riêng khoá `origins` của stage này (`validate_safe_metadata` ở 190-193 đã chấp nhận danh sách dict).
   - allow-list của `operation.*` (158-162): thêm `duration_ms` (số nguyên ≥ 0).
   - gỡ khỏi `_VISION_PROGRESS`: `operation.prepared`, `operation.executing`, `edge.proposed`, `locator.verified`, `state.restore_started`. Leader đã grep `apps`, `scripts`, `benchmark`, `benchmarks`, `docs`: không còn nơi phát hay chờ các stage này ngoài các file ở trên; `scripts/watch_vision_session.py` không chờ stage nào trong số đó. Grep lại một lần trước khi gỡ.
6. Log vòng đời phiên ở temporal-worker: tại nơi vòng vision ghi activity `started` và tại nơi ghi activity kết thúc (`completed`, `unavailable`, `cancelled`), phát thêm `log_event` mức info: `vision.session.started` (`session_id`, `mode`) và `vision.session.finished` (`session_id`, `state`, `reason_code` nếu có, `duration_ms`, `operation_count`). `correlation_id` đi theo context sẵn có của `JsonFormatter`; nếu context không có ở chỗ đó thì truyền rõ thành trường. Mỗi phiên đúng hai dòng. `infrastructure/` không được import `application/`; đặt lời gọi ở tầng đang biết trạng thái phiên và đã có logger.
7. SSE (`stream_activities` và luồng trong `vision.py`):
   - `_session_activities` thêm tham số `after: datetime | None = None` và truyền xuống `repository.list(..., after=after)`; cập nhật các fake trong `tests/test_vision_routes.py:25-75` và `tests/test_activity.py:29-44` theo chữ ký mới.
   - route danh sách `GET …/explorations/{session_id}/activities` nhận query `after` tuỳ chọn (cùng kiểu với route `/api/v1/activities` đã có) để chế độ dự phòng của dashboard dùng được ở phase 5.
   - trong luồng: lần đầu tải toàn bộ và ghi nhớ `cursor` = `occurred_at` lớn nhất đã gửi; mỗi nhịp gọi với `after = cursor - 10 giây` (hằng số có tên), lọc bằng tập `seen` như hiện nay, cập nhật `cursor`. Ở `activities.py`, `list_activities` đang được gọi theo vị trí với `None` ở chỗ `after`; thay `None` bằng mốc.
   - gọi hàm truy vấn đồng bộ qua `asyncio.to_thread`.
   - giữ nguyên kiểm quyền ở mỗi nhịp, định dạng SSE, `Last-Event-ID`, keepalive.
8. `read_frame`: giữ lời gọi kiểm quyền `VisionReplay(self.sessions, self.store, self.audits)._session(tenant_id, principal, session_id, permission)` đang nằm trong `_load`; thay `self.trace.snapshot(scope)` bằng một truy vấn frame theo `(tenant, project, session, frame_id)` trong `SqlAlchemyVisualTraceRepository`. Giữ kiểm `deleted_at`, kích thước, checksum. Xoá lời gọi `self._audit(record, principal, "vision.operation_frame_read", frame_id)`. Không đụng `vision.replay_frame_read` (`application/vision_replay.py:39`) và audit của thao tác xoá frame.
9. `uv run ruff check .`, `uv run pytest` (cần Postgres của stack đang chạy; test repository dùng `create_engine(Settings())`).

## Unit test phải viết

- `_observe` với operation `prepared` và `executing` không tạo activity; với `completed` tạo một dòng có `duration_ms`.
- Sau một thao tác đầy đủ không còn activity `edge.proposed`, `locator.verified`, `state.restore_started` (sửa khẳng định ở `tests/test_vision_event_processor.py:332` và các test vòng vision sẵn có).
- `RecordVisualOrigins.capture`: ba origin mới → một lời gọi `progress` với ba phần tử; gọi lại với cùng origin → không gọi; thêm một origin mới → một lời gọi với một phần tử.
- `create_vision_progress`: chấp nhận `origin.observed` với `origins` hợp lệ; từ chối phần tử có khoá lạ, danh sách vượt giới hạn, và stage đã gỡ.
- Đọc dòng cũ: route danh sách trả được dòng có stage đã gỡ (`ActivityResponse` không kiểm stage) — một test với dòng `operation.prepared` chèn thẳng vào repository giả.
- SSE: nhịp thứ hai gọi danh sách với `after` khác `None`; dòng mới giữa hai nhịp được gửi đúng một lần; dòng có `occurred_at` nằm trong khoảng lùi 10 giây nhưng xuất hiện muộn vẫn được gửi; dòng đã gửi không gửi lại. Cách viết: fake `_session_activities` nhận `after` và ghi lại giá trị, chạy `events()` thủ công với `asyncio.sleep` đã patch như hai test sẵn có ở `tests/test_vision_routes.py:37`.
- Route danh sách của vision với `after` chỉ trả dòng mới hơn mốc.
- `read_frame`: không gọi `trace.snapshot`; không gọi `audits.append`; frame đã xoá hoặc sai checksum vẫn trả không tìm thấy; người không có quyền trên phiên vẫn bị từ chối.
- Log vòng đời: một phiên chạy tới kết thúc phát đúng một `vision.session.started` và một `vision.session.finished` có `session_id`, `state`, `duration_ms`.

## Tiêu chí xong (checklist)

- [ ] `reports/phase-04/baseline.md` có số nền, lệnh, mức giảm kỳ vọng; cổng 25% đã qua.
- [ ] Năm stage đã nêu không còn được ghi; danh sách stage trong `domain/activity.py` khớp với nơi phát.
- [ ] `operation.completed` có `duration_ms`.
- [ ] `origin.observed` ghi theo lần quan sát.
- [ ] SSE truyền `after`, chạy truy vấn ngoài event loop; route danh sách của vision nhận `after`.
- [ ] Đọc frame không nạp snapshot, không ghi audit.
- [ ] Mỗi phiên vision có hai dòng log vòng đời ở temporal-worker.
- [ ] Phiên cũ trong database vẫn đọc được qua API.
- [ ] `uv run ruff check .` và `uv run pytest` qua (không có test hỏng mới so với mốc).

QA (bắt buộc), sau khi phiên chính rebuild `control-plane` và `temporal-worker`:
- Chạy lại đúng lệnh của bước 0 với `--out …/log-redesign-after`; đếm dòng theo stage cho ba phiên. Đạt khi không còn dòng nào thuộc năm stage đã bỏ và trung vị dòng mỗi phiên giảm ít nhất 25% (tiêu chí 5 của plan).
- Trong lúc một phiên chạy, mở **hai** luồng SSE cùng lúc bằng `curl -N` (hai người xem): mỗi dòng trong database của phiên xuất hiện đúng một lần trong từng luồng (so id).
- Tải 5 frame của phiên qua API; `select count(*) from audit_events where action='vision.operation_frame_read'` không đổi (tiêu chí 8).
- Gọi API activities của một phiên cũ (trước khi sửa) → 200, đủ dòng.
- `docker logs auto-at-ui-temporal-worker-1` có `vision.session.started` và `vision.session.finished` mang id của phiên vừa chạy.
- Huỷ một phiên giữa lúc đang thao tác: ghi lại timeline và bảng thao tác hiển thị gì (thao tác dở không còn dòng `prepared` / `executing` trên timeline; trạng thái của nó phải còn thấy ở bảng thao tác). Kết quả chuyển cho phase 5.

## Rủi ro & tín hiệu nhận biết hỏng

- Gỡ stage khỏi danh sách cho phép trong khi còn một nơi phát → `create_vision_progress` ném lỗi giữa phiên vision. Tín hiệu: phiên kết thúc `unavailable` ngay sau thao tác đầu.
- Phiên đang chạy dở lúc dựng lại container: cùng một phiên có cả dòng `origin.observed` kiểu cũ và kiểu mới. Chấp nhận; phase 5 có test cho trường hợp trộn.
- Con trỏ SSE theo `occurred_at`: dòng xuất hiện muộn hơn 10 giây so với `occurred_at` của nó sẽ bị sót. Tín hiệu: timeline thiếu dòng so với database.
- Benchmark vision (`benchmark/vision/**`) có thể đếm hoặc đọc activity: grep trước khi sửa. Nếu nguồn của `benchmark/vision/codex/manifest.json` đổi thì đóng dấu lại manifest ở phase 7.
- Sau thay đổi, đọc frame thao tác không ghi audit còn đọc frame replay (`vision.replay_frame_read`) vẫn ghi: hai đường đọc cùng loại dữ liệu có chuẩn khác nhau. Đây là phạm vi user đã quyết; ADR ở phase 7 ghi lại lý do.
- Hai dòng log vòng đời làm temporal-worker có thêm dòng info: mỗi phiên hai dòng, không theo thao tác. Không đặt trong vòng lặp thao tác.
