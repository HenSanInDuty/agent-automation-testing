STATUS: DONE

CONTEXT_CHECK
- conventions: AGENTS.md (Code organization rules, Required checks); không có docs/api-conventions.md riêng đọc thêm, bám pattern file cùng loại
- graphs: vision-exploration, vision-agent-loop, vision-dashboard (không thêm/xoá file, không đổi import giữa các file)
- blast radius: domain/activity.py 73 file phụ thuộc (theo phase file); chữ ký create_vision_progress không đổi

## Impact
Database: không đụng (không schema/migration). Ít INSERT activity_events hơn; không còn INSERT audit_events cho vision.operation_frame_read. Không tạo/xoá file.

## Diff theo file (r1 đã làm 1-6, r2 xác minh và làm tiếp 7-8 + test)
- domain/activity.py: gỡ operation.prepared/executing, edge.proposed, locator.verified, state.restore_started khỏi _VISION_PROGRESS; origin.observed nhận `origins` (1..100 phần tử, mỗi phần tử kiểm bằng VisualExternalOrigin, hằng _MAX_ORIGINS_PER_EVENT); allow-list operation.* thêm `duration_ms` (int >= 0); vòng kiểm kiểu giá trị cho phép riêng khoá `origins`.
- infrastructure/persistence/vision_unit_of_work.py: _observe return sớm với prepared/executing; terminal thêm duration_ms; bỏ edge.proposed và locator.verified (locator.unresolved giữ); log_event `vision.session.started` (tại running, cùng chỗ ghi activity started) và `vision.session.finished` (tại finish: session_id, correlation_id, state, reason_code nếu có, duration_ms, operation_count). Chỉ ở infrastructure, import observability.logging.
- application/vision_origins.py: capture gom origin mới thành một lời gọi progress `origin.observed` với `{"origins":[...]}`, progress_key `origins:<sha256 sorted>`; dùng self.seen.
- application/vision_trace_events.py: bỏ state.restore_started. application/vision_events.py: bỏ edge.proposed legacy.
- api/v1/routes/activities.py: hằng STREAM_CURSOR_LOOKBACK (10s); stream_activities dùng cursor = max occurred_at, mỗi nhịp `after = cursor - 10s`, gọi qua asyncio.to_thread, lọc bằng seen.
- api/v1/routes/vision.py: _session_activities nhận `after` và chuyển xuống repository.list; route danh sách nhận query `after`; luồng dùng cursor + to_thread (giữ kiểm quyền mỗi nhịp, đóng luồng khi lỗi, keepalive, Last-Event-ID).
- infrastructure/persistence/repositories.py: thêm SqlAlchemyVisualTraceRepository.frame(scope, frame_id) (một truy vấn, trả cả tombstone).
- application/vision_results.py: read_frame kiểm quyền qua VisionReplay(...)._session, gọi trace.frame, giữ kiểm deleted_at/kích thước/checksum, bỏ audit vision.operation_frame_read. vision.replay_frame_read không đụng.
- tests: test_vision_origins (batch, từ chối khoá lạ/quá giới hạn/dạng cũ/stage đã gỡ), test_vision_progress (bỏ 3 stage đã gỡ, thêm origin.observed, duration_ms), test_vision_routes (SSE cursor + lookback + gửi đúng một lần, list route `after` + dòng stage cũ, _session_activities chuyển `after`), test_activity (cursor + to_thread), test_vision_event_processor (không còn 5 stage), test_vision_live_persistence (origin.observed dạng mới), test_vision_results (không prepared/executing trên timeline + completed có duration_ms; log vòng đời đúng 1 started + 1 finished; read_frame không gọi snapshot/không audit, checksum sai -> 404).
  Phần unauthorized/deleted của read_frame đã có test sẵn (test_all_read_routes_hide_unauthorized_session, test_frame_delete_keeps_tombstone...) và vẫn pass.

## Kết quả kiểm
- Grep 5 stage trong apps/scripts/benchmark: chỉ còn apps/dashboard/app/components/vision-progress-timeline-model.ts (phase 5, không sửa).
- ruff: `ruff check apps tests` -> All checks passed. `ruff check .` còn 1 E501 sẵn có ở benchmark/vision/accuracy/run.py:292 (file thay đổi từ phase trước, ngoài phạm vi phase 4, không đụng).
- Postgres: dùng container tạm p4-fixture-postgres trên 127.0.0.1:55437 (cổng không bị chặn lần này), đã dừng và xác nhận không còn. Mọi lệnh có CODEX_BRIDGE_ENABLED=false --basetemp=.pytest-artifacts/tmp-p4.
- pytest (output thật):
  - test_vision_results + test_vision_live_persistence: 49 passed (151s)
  - test_activity, vision_progress, vision_origins, vision_routes, vision_event_processor, dashboard_route_contracts: 125 passed (lần đầu 3 failed do `AuditEvent` không có `.stage` trong test của tôi; đã sửa getattr, chạy lại 88 passed cho 3 file đó)
  - test_codex_exploration_integration, codex_generation, qa_p15c_fixes, telemetry, vision_provider_integration, vision_handoff_repository: 105 passed (262s)
  - Chưa chạy toàn bộ suite (hơn 40 phút trên máy này); đã chạy mọi file test chạm activity/vision/stage đã gỡ.
  - 7 test hỏng ở lần chạy đầu đều do phase (3 stage trong parametrize, 1 test origins, 3 test event_processor); đã sửa từng cái, không có test hỏng không liên quan.

## Ladder
Giữ thay đổi nhỏ nhất: không file mới, không abstraction; hằng STREAM_CURSOR_LOOKBACK dùng chung từ activities.py; repo.frame là truy vấn duy nhất thêm.

GRAPH_UPDATE
- graph đã cập nhật: không cần — không thêm/xoá file, không đổi quan hệ import giữa file
- file mới đã đưa vào graph: không có
- hgraph check (không --changed): "✔ Không có vấn đề." exit=0

## Việc cho phiên chính
- Rebuild control-plane + temporal-worker rồi chạy QA phase file (SSE hai người xem, đếm audit frame, docker logs temporal-worker, huỷ giữa chừng).
- Dashboard timeline model còn tham chiếu 5 stage đã gỡ (phase 5).
- Phiên đang chạy lúc rebuild có thể trộn origin.observed cũ và mới (chấp nhận).
