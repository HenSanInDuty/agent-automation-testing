STATUS: DONE

# Khảo sát BE: tab Log đọc Loki theo id phiên, rồi gỡ Grafana

Khảo sát chỉ đọc. Không sửa file sản phẩm, không rebuild/restart container, không ghi DB. Hai thao tác chạy trên stack local, đều chỉ đọc hoặc vô hại: truy vấn Loki (`docker exec auto-at-ui-loki-1 wget -qO- ...`) và 4 lần `GET http://localhost:7000/api/v1/zz-latency-probe` (404, không ghi DB) để đo độ trễ fluent-bit. Script phân tích nằm trong scratchpad, không nằm trong repo.

```
CONTEXT_CHECK
- conventions: AGENTS.md (đọc nguyên văn) và docs/code-standards.md (chỉ là mục lục trỏ về AGENTS.md).
  docs/api-conventions.md KHÔNG tồn tại trong repo -> xem CONVENTION_ISSUE bên dưới; bám AGENTS.md + 3 file cùng loại
  (api/v1/routes/vision.py, application/vision_screen.py, api/v1/dependencies/vision.py).
- graphs: vision-exploration, vision-dashboard, playwright-vision-worker, codex-bridge (frontmatter + "Chạm vào đây thì phải kiểm tra thêm"
  của vision-exploration); apps/control-plane/infrastructure/observability/ KHÔNG thuộc graph nào (brief báo "chưa thuộc graph nào").
- blast radius: sửa config.py = 195 file bị phụ thuộc (depth 2, từ `hgraph impact`); sửa api/v1/router.py = 16 file nền, 0 file bị phụ thuộc
  quan trọng ngoài import router; thêm route vào vision.py = 0 file bị phụ thuộc, 25 file nền (từ `hgraph brief`).
```

```
CONVENTION_ISSUE
- file: docs/api-conventions.md (BE agent mặc định phải đọc file này)
- vấn đề: file không tồn tại; docs/code-standards.md nói rõ nguồn convention là AGENTS.md và không có luật riêng.
- tôi cần làm gì: không bị kẹt. Tôi bám AGENTS.md và pattern của routes/vision.py. Không bịa convention về mã lỗi: đề xuất mã lỗi ở mục 3 là
  đề xuất, phiên chính/user chốt khi viết plan.
```

## Impact inventory (cho phần BE dự kiến, chưa sửa gì)

### Database
Database: không đụng. Không bảng, cột, migration, backfill, index mới. Chỉ đọc `visual_exploration_sessions` (qua `SqlAlchemyVisionRepository.get`, `repositories.py:1459`) để kiểm quyền và lấy `created_at`, `updated_at`, `state`. Nếu hỗ trợ run: đọc `test_runs.created_at` (`models.py:564`) bằng một hàm repo đọc mới (xem mục 4).

### File & contract (đề xuất; mỗi file mới có Ladder ở mục 4)
Tạo: `domain/log_lines.py`, port `LogReader` trong `domain/ports.py` (sửa), `infrastructure/observability/loki.py`, `application/session_logs.py`, `api/v1/routes/vision_logs.py`, tests tương ứng.
Sửa: `config.py` (+4 field), `api/v1/router.py` (+1 include), `api/v1/dependencies/vision.py` (+1 dependency), `docker-compose.yml` (+`LOKI_URL` cho control-plane), `.env.example`, `README.md`, `docs/adr/052-...` (mới, ghi đè quyết định "không thay Loki/Grafana" của ADR-051), `docs/graphs/*`.
Public contract mới: route `GET /api/v1/vision/explorations/{session_id}/logs`, env `LOKI_URL`, `LOKI_TIMEOUT_SECONDS`, `LOG_MAX_LINES`, `LOG_RETENTION_DAYS`. Không đổi chữ ký hàm có caller sẵn (chỉ thêm), không đổi `EventEnvelope`, `TestExecutionRequest/Result`.
Test hiện có phủ vùng: `tests/test_vision_screen.py` (mẫu route + fake service), `tests/test_agent_task_consistency.py:150-260` (mẫu ma trận tenant/project/service/unknown), `tests/test_vision_operation_transport.py` (mẫu `httpx.MockTransport`), `tests/test_observability_compose.py` (phải sửa khi gỡ Grafana). Chưa có test nào cho đọc Loki.

### Luồng dữ liệu
Dashboard -> (Next rewrite `/api/*` -> `CONTROL_PLANE_INTERNAL_URL`, `apps/dashboard/next.config.*:3-5`) -> control-plane route -> Postgres (kiểm quyền + lấy cửa sổ thời gian, đóng transaction) -> `LokiLogReader` (httpx, `http://loki:3100/loki/api/v1/query_range`) -> chuẩn hoá + allowlist field -> JSON cho dashboard. Trình duyệt không bao giờ gọi Loki, nên không cần CORS hay mở cổng Loki.

### Luồng nghiệp vụ
Người dùng mở phiên Vision -> tab Log -> thấy dòng log của đúng phiên đó (không phải mọi log), cập nhật khi phiên còn chạy. Phiên đã hết hạn log (>30 ngày) hoặc log chưa tới Loki -> tab nói rõ lý do, không báo lỗi giả.

## 1. Tenant

**Tenant của request được xác định thế nào.** `current_tenant` (`api/v1/dependencies/authorization.py:97-100`) trả `request.state.tenant_id`, do `current_principal` đặt (`:45-62`): cookie phiên `auto_at_session` -> tra `SessionModel.tenant_id` (`:65-77`); nếu không có cookie thì chỉ ở `auth_mode == "local"` mới tin header `X-Tenant-Id`/`X-Actor-Roles` (`:14-31`), còn lại 401. Tức trong chế độ local, tenant là do client tự khai (ADR-004 nói điều này chỉ là dev adapter); mọi route hiện có chịu cùng giới hạn, route log không tệ hơn.

**Phiên và run lưu tenant ở đâu.** `visual_exploration_sessions.tenant_id` (mixin `TenantRecord`, `models.py:28-29`; bảng `models.py:112-`), `test_runs.tenant_id` (`models.py:553-`). Hàm kiểm "phiên này thuộc tenant này": `SqlAlchemyVisionRepository.get(tenant_id, session_id)` (`repositories.py:1459-1465`, lọc cả `tenant_id` và `id`); với run: `SqlAlchemyRunRepository.get(tenant_id, run_id)` (`repositories.py:408-414`).

**Mẫu route session-scoped để tái dùng.**
- `VisionReplay._session(tenant_id, principal, session_id, Permission.READ)` (`application/vision_replay.py`, hàm `_session`): `get` theo tenant, từ chối `principal.is_service`, `require(actor_for_tenant(principal, tenant_id, session.project_id), READ)`, mọi nhánh lỗi gộp thành `VisionReplayNotFoundError` (không phân biệt "không có" và "không được xem"). Đã có tiền lệ gọi hàm này từ ngoài: `VisionScreen.identity` (`application/vision_screen.py:20-23`) và `read_consistency` (`application/agent_task_consistency.py:70-73`, kèm chú thích "reuse the replay READ check instead of a second copy of the not-found rule"). Route trả 404 `"Visual exploration not found."` (`routes/vision.py:491-492`, `:675-676`, `:1019`...).
- `_session_activities` (`routes/vision.py:660-680`) làm kiểm quyền ngay trong route (không qua application, trái AGENTS.md nhưng là hiện trạng); `get_consistency` (`routes/vision.py:934-955`) đúng kiểu mới hơn: route -> `read_consistency` ở application -> `VisionReplayNotFoundError` -> 404, header `Cache-Control: private, no-store`. Route log nên theo mẫu thứ hai.
- Run: `activities.py:59-65` (`GetRun(...).execute(tenant_id, run_id)` rồi `require(actor_for_tenant(principal, tenant_id, run.project_id), READ)`; lỗi -> 404 "Run not found.").

**Đề xuất cô lập tenant khi Loki không có label tenant.** Đúng hướng đã nêu, thêm 4 ràng buộc:
1. Kiểm quyền bằng Postgres trước (mẫu `VisionReplay._session`), từ chối service principal giống replay/screen (log là dữ liệu chẩn đoán của người, và route screen cũng chặn service: `vision_replay.py` `_session`).
2. `session_id: UUID` do FastAPI parse (422 nếu sai), chỉ ghép `str(uuid)` vào LogQL: không thể chèn ký tự điều khiển LogQL. Không nhận id tự do, không nhận LogQL từ client.
3. Truy vấn Loki chỉ bằng `{service=~"auto-at-.+"} |= "<uuid>" != "api.request.completed"` trong cửa sổ thời gian lấy từ DB (không phải từ client). Client chỉ được thu hẹp (`since`), không được nới.
4. Chỉ trả allowlist field (mục 5), nên dù dòng có field lạ cũng không ra.

**Điểm yếu còn lại (đã tìm thật).**
- Dòng của tenant khác chứa id này chỉ khi tenant khác gửi request có id này trong path. UUID v4 ngẫu nhiên nên không đoán được, nhưng người biết id (vd. nhận link) có thể `GET /api/v1/vision/explorations/<id>` bằng tenant khác -> 404, nhưng `main.py:87-97` vẫn ghi `api.request.completed` với `path` chứa id, `status_code=404`, `correlation_id`, `trace_id` của request đó. Dòng này không chứa tenant, actor, header hay body, nhưng cho chủ phiên thấy "có người dò". Bộ lọc `!= "api.request.completed"` loại luôn dòng này (và loại luôn dòng poll tự sinh, xem mục 2). `api.request.failed` (`main.py:99-109`) cũng có `path`; chấp nhận được (chỉ có `error_type`).
- Field nhạy cảm đã grep trong mọi `log_event`/`extra=`: không có email, header, token, cookie nào ở event log của control-plane/temporal-worker/playwright-worker/bridge (`redact` ở `logging.py:28-47` loại key khớp `authorization|cookie|token|secret|password|api_key|credential` và `Bearer ...`). Có `tenant_id` (của chính tenant đó) ở `codex.spool.read_failed` (`infrastructure/codex_bridge/spool.py:172`) và `codex.handoff.failed` (`infrastructure/vision/codex_batch.py:151-154`), `project_id` + `session_id` + `operation_id` ở `vision.worker.rejected`/`transport_failed` (`vision_worker.py:91-95`, `:109`, `:125`), `bridge_id` ở hai event trên. Đều là của chính tenant của phiên, không có của tenant khác, nhưng allowlist nên bỏ `tenant_id`, `project_id`, `bridge_id`, `trace_id`, `span_id`, `file_name`, `path`.
- Dòng tự do (không qua `log_event`): `run.dispatch.started run_id=... correlation_id=...` (`workflows/definitions.py:33-38`), `run.retry` (`workflows/temporal.py:49-54`), `generation planner output rejected request_id=...` (`application/generation_events.py:161-166`), `Gemini Vision retry` (`agents/shared/gemini.py:156`). Chỉ id/số, không dữ liệu. Chúng chỉ lọt vào kết quả nếu chứa đúng session/run id.
- Không có dòng nào chứa stack trace hay exception text: `JsonFormatter.format` (`logging.py:53-80`) không ghi `exc_info`.
- Quyền theo project: `require(actor_for_tenant(principal, tenant_id, record.project_id), READ)` đã gồm project role; route log kế thừa nguyên.

## 2. Id dùng để truy vấn, dòng log mang trường nào

Kết luận: **khoá là `session_id` (UUID), truy vấn bằng line filter `|= "<id>"`**. `correlation_id` KHÔNG dùng được làm khoá phiên.

| Service (label `service`) | Event | Id mang theo | Nơi phát |
|---|---|---|---|
| auto-at-control-plane | `api.request.completed` | `path` chứa session/run id; `correlation_id`/`trace_id` là của REQUEST (mỗi request một UUID mới, trừ khi client gửi `X-Correlation-Id`) | `main.py:87-97` |
| auto-at-control-plane / temporal-worker | `vision.session.started`/`finished` | `session_id` + `correlation_id` của phiên | `infrastructure/persistence/vision_unit_of_work.py:142-146`, `:243-248` |
| temporal-worker (và control-plane) | `vision.worker.rejected`, `vision.worker.transport_failed` | `session_id`, `project_id`, `operation_id` (khi có) | `infrastructure/vision_worker.py:91-95`, `:109`, `:125` |
| control-plane | `vision.codex.stale_response` | `session_id`, `correlation_id` | `application/codex_candidates.py:245-250` |
| control-plane | `codex.handoff.failed` | `job_id`, `session_id`, `correlation_id`, `tenant_id`, `bridge_id` | `infrastructure/vision/codex_batch.py:151-155` |
| control-plane | `vision.operation.failure_stage` | `operation_id` (KHÔNG có session_id) | `application/vision_operations.py:171-174` |
| control-plane | `runner.request.timeout`, `artifact.promotion_failed` | `run_id`, `correlation_id` (của run) | `infrastructure/runners.py:48-55`; `infrastructure/workflows/temporal.py:89-96` |
| auto-at-playwright-worker | `vision.request_completed/_rejected`, `vision.operation.failed/result_read` | `session_id` (từ path hoặc payload), `operation_id`; `correlation_id` chỉ khi request mang header `X-Correlation-Id` hợp lệ | `workers/playwright/src/vision-http.ts:24-52` |
| playwright-worker | `vision.dom.page_text`, `vision.dom.motion_regrounded`, `vision.dom.coverage_limited` | `session_id`, `snapshot_id` (chỉ số đếm, không có chữ trang) | `workers/playwright/src/vision-dom.ts:486-494` |
| playwright-worker | `runner.request.accepted`, `runner.browser.started`, `runner.step.failed`, `runner.execution.completed` | `run_id`, `correlation_id` (của run) | `workers/playwright/src/execute.ts:499`, `:527`; `src/server.ts:55-81`; `src/observability.ts:25-30` |
| auto-at-codex-bridge (cả claude-bridge) | `claude.process.proposal/rejected/invalid_response`, `codex.process.*` | CHỈ `job_id` (không có session_id) | `infrastructure/codex_bridge/claude_process.py:328-352`; `process.py:238-250` |

**Đo thật trên stack local** (Loki local, 30 ngày: 106.600 dòng = control-plane 38.119, playwright 7.857, temporal-worker 6.035, codex-bridge 309):

| Phiên | Dài | Số dòng khớp `\|= id` | Theo service/event | Dung lượng |
|---|---|---|---|---|
| `765423d4-...` (agent_loop, 5 thao tác, completed) | 20,5 s dòng chạy, 49 s tính cả poll | 45 | playwright `vision.request_completed` 35, `vision.dom.page_text` 2; control-plane `api.request.completed` 6 (tất cả `GET /vision/explorations/{id}`); temporal-worker started+finished 2 | 13,7 KB, dòng dài nhất 391 B |
| `631fe564-...` (unavailable, provider_timeout) | 244 s | 63 | control-plane `api.request.completed` 49 (đều `GET /explorations/{id}`), playwright 10+2, temporal-worker 2 | 22,2 KB |

Hệ quả:
- Phần lớn dòng khớp theo id ở control-plane là **dòng poll của chính dashboard** (6/45 và 49/63). Nếu tab Log không lọc chúng, tab sẽ hiển thị đúng việc nó đang làm, và mỗi lần tab gọi `/logs` lại sinh thêm một `api.request.completed` có id trong path (vòng phản hồi). Bắt buộc loại bằng LogQL `!= "api.request.completed"`; hệ quả phụ: mất dòng 4xx của route HTTP (mất dòng 404/409 của chính control-plane; mất mát chấp nhận được vì `api.request.failed` vẫn còn và worker rejection vẫn có `vision.request_rejected`). Phương án thay thế nếu muốn giữ 4xx: `| json | event != "api.request.completed" or status_code >= 400` (tốn parse JSON, và dòng completed của chính route `/logs` vẫn bị bắt khi 4xx).
- Sau khi loại: phiên A còn 39 dòng (~8 dòng mỗi thao tác), phiên B còn 14 dòng.
- Dòng KHÔNG khớp nếu chỉ `|= id`: (1) dòng của bridge `claude.process.proposal`/`rejected` (chỉ có `job_id`; trong cửa sổ phiên A thấy 7 dòng, phiên B 3 dòng; một phần có thể của phiên song song), (2) `vision.operation.failure_stage` (chỉ `operation_id`), (3) dòng của run dẫn tới phiên (run dùng `run_id`/`correlation_id` khác id phiên), (4) `workflow.outbox.published` (không thuộc phiên nào). Mapping job -> session có trong Postgres: `codex_bridge_jobs(job_id, session_id)` (`models.py:195-235`), tối đa 20 job/phiên (`ck_codex_job_sequence`); chưa có hàm repo liệt kê job theo session (`codex_bridge_repository.py` chỉ có `add/get/transition/pending/interrupt_pending`).
- Lệch hoa/thường: các dòng đều chứa UUID chữ thường (control-plane tạo bằng `str(UUID)`); không dùng `(?i)`.

**Substring hay JSON field?** Loki chỉ index label `service`, `environment`, `level` (`fluent-bit.conf` mục `[OUTPUT]` dòng `Labels`), `service_name`/`detected_level` do Loki tự thêm. Id nằm trong thân JSON. Chọn **line filter `|= "<uuid>"`**: chi phí = quét chunk của các stream khớp trong cửa sổ thời gian rồi so chuỗi, không parse JSON, rẻ khi cửa sổ ngắn. `| json | session_id="..."` chính xác hơn (tránh khớp nhầm id nằm trong field khác) nhưng tốn parse từng dòng trong cửa sổ. UUID v4 đủ dài nên khớp nhầm không đáng kể; phía Python parse JSON từng dòng trả về rồi mới chuẩn hoá. Không dùng label cho id (sẽ nổ cardinality, và non-goal cấm đổi fluent-bit).

Đo chi phí (`docker exec` wall time, stack gần rảnh): `|= id` trên 1 ngày 0,97 s (25 split), 3 ngày 0,51 s (73 split), 7 ngày 0,51 s (169 split), cửa sổ vài phút: 0,006-0,014 s thực thi, 0 split. Tổng "queueTime" của 7 ngày 8,4 s (cộng dồn qua split), `limits_config.split_queries_by_interval=1h`, `querier.max_concurrent: 4` (đọc từ `/config` của Loki đang chạy): truy vấn 30 ngày = 720 split dễ làm nghẽn hàng đợi 4 slot. Vì thế **bắt buộc** cửa sổ ngắn lấy từ DB.

## 3. Loki

`observability/loki/loki-config.yaml`: `auth_enabled: false` (không multi-tenant Loki; không thể tách tenant ở Loki), `limits_config`: `retention_period: 720h`, `max_query_length: 721h`, `max_entries_limit_per_query: 5000`; compactor bật retention. Giá trị mặc định đang chạy (từ `GET /config` trong container): `max_query_lookback: 0s`, `max_query_parallelism: 32`, `split_queries_by_interval: 1h`, `query_timeout: 1m`, `querier.max_concurrent: 4`, `max_query_series: 500`, `max_chunks_per_query: 2000000`, `reject_old_samples_max_age: 1w`. Loki không có `ports:` trong compose (`docker-compose.yml:289-301`), cổng 3100 trên host là lore-admin.

**Mạng.** Không có `networks:` ở `docker-compose.yml`; chỉ `docker-compose.codex.yml:57,100,124` định nghĩa mạng `codex-egress` cho hai bridge. Control-plane (mạng default) tới Loki bằng `http://loki:3100` (đã xác nhận cùng mạng với `grafana`, `fluent-bit` dùng chính hostname này: `observability/grafana/provisioning/datasources/loki.yaml`, `fluent-bit.conf [OUTPUT] Host loki`). Hiện control-plane KHÔNG `depends_on` loki (`docker-compose.yml:43-53`: artifact-init, postgres, redis, rustfs-init, temporal). **Đề xuất không thêm `depends_on`**: Loki chết không được kéo control-plane theo; Loki có healthcheck (`:296-300`) nếu sau này cần.

**Khi Loki chết hoặc chậm.** Adapter dùng `httpx.AsyncClient(timeout=httpx.Timeout(connect=2, read=LOKI_TIMEOUT_SECONDS (mặc định 5), write=2, pool=2))`, bắt `httpx.HTTPError` và HTTP status >= 400 từ Loki (kể cả 429 queue đầy) rồi raise `LogStoreUnavailable`. Route trả **503** `{"detail": "log_store_unavailable"}` kèm `Retry-After: 5` và `Cache-Control: private, no-store` (tiền lệ: route screen trả 503 + `Retry-After`, `routes/vision.py:97-98`). `LOKI_URL` chưa cấu hình -> cùng 503 với `detail: "log_store_unconfigured"` (mặc định `None`; để mặc định `http://loki:3100` là sai ngoài compose, còn `127.0.0.1:3100` là lore-admin trên máy này). Không dùng 500 (middleware `main.py:98-110` đếm lỗi và ghi `api.request.failed`). Phía dashboard: 503 -> hiển thị "không đọc được log, thử lại", không retry vòng lặp ngắn.

**Giới hạn đề xuất (có căn cứ).**
- Cửa sổ thời gian: `start = session.created_at - 30 s`; `end = now` nếu `state in ("queued","running")`, ngược lại `session.updated_at + 120 s`; `end - start <= 6 h` (phiên dài nhất theo `vision_max_session_seconds` là 3.600 s, `config.py:95`, phiên local đo được 20 s - 247 s). Cắt thêm `start >= now - LOG_RETENTION_DAYS` (mặc định 30, phải khớp `retention_period: 720h`; nếu hết hạn: trả 200 `{"lines": [], "retention_exceeded": true}` thay vì 404 để tab nói đúng lý do).
- Số dòng: mặc định 500, tối đa `LOG_MAX_LINES` = 2.000 (Loki cho 5.000). Căn cứ: sau khi loại dòng poll thì ~8 dòng/thao tác (39 dòng/5 thao tác); một phiên giả định 160 thao tác (chưa đo, ngoại suy từ tỷ lệ trên) ~1.300 dòng; 2.000 dòng x ~0,4 KB ~0,8 MB. Trả `truncated: true` khi chạm trần. Lần đầu lấy `direction=backward` (dòng mới nhất) rồi đảo thứ tự; poll tiếp bằng `since` (ns của dòng cuối, `direction=forward`, `start = since + 1 ns`) nên mỗi lần poll chỉ vài dòng.
- Giới hạn đọc phản hồi Loki: cắt ở 2 MB, bỏ qua dòng không phải JSON object.
- `since` do client gửi chỉ được dùng để THU HẸP (`start = max(since+1ns, window_start)`).

## 4. Mẫu mã trong repo và danh sách file

- **HTTP client ra ngoài ở infrastructure.** `infrastructure/vision_worker.py` (`HttpVisualWorker(client: httpx.AsyncClient, base_url, secret)`, `:60-`; client do dependency tạo ở `api/v1/dependencies/vision.py:63-76`); timeout kiểu `httpx.Timeout(4, read=...)` (`vision_worker.py:212`). Test dùng `httpx.MockTransport` (`tests/test_vision_operation_transport.py`, `test_gemini_vision_model.py`). httpx đã là dependency (không thêm dependency mới).
- **Port ở domain, adapter ở infrastructure.** `domain/ports.py` định nghĩa `Protocol` (`VisualWorkerTransport` `:248`, `RunnerTransport` `:280`); application dùng kiểu duck-typed (`VisionScreen.__init__(self, sessions, worker)`, `vision_screen.py:14-16`). Adapter lắp trong `api/v1/dependencies/vision.py`.
- **Settings đọc URL dịch vụ.** `config.py` là nơi duy nhất đọc env (`config.py:168` `playwright_worker_url: str = "http://127.0.0.1:7100"`, `:139` `rustfs_endpoint`); compose đặt giá trị cho container (`docker-compose.yml:32`). Pydantic `Field(default=..., ge=, le=)` cho số (vd. `:24`, `:95`).
- **Route + schema + dependency.** `routes/vision.py` (prefix `/vision`, `:83`), `Depends(current_tenant)`, `Depends(current_principal)`, `Depends(get_settings)`, response_model pydantic; router đăng ký ở `api/v1/router.py`.
- **Test route.** `tests/test_vision_screen.py:49-76` (`app.dependency_overrides` cho `current_tenant`, `current_principal`, dependency service giả `Mock`), `tests/test_agent_task_consistency.py:150-260` (DB thật dùng `disposable_database`, ma trận foreign_project/foreign_tenant/service/unknown), `tests/test_vision_operation_transport.py` (MockTransport).

**Danh sách file theo layer** (mỗi file mới kèm Ladder):

| Layer | File | Việc | Ladder (đã tìm tái dùng ở đâu, vì sao không đủ) |
|---|---|---|---|
| config | `apps/control-plane/config.py` | +`loki_url: str \| None = None`, `loki_timeout_seconds: float = Field(5, gt=0, le=30)`, `log_max_lines: int = Field(2000, ge=1, le=5000)`, `log_retention_days: int = Field(30, ge=1, le=3650)` | Có sẵn mẫu `playwright_worker_url` (`:168`). Không đủ: chưa có field nào cho Loki. |
| domain | `domain/log_lines.py` (mới) | `@dataclass(frozen=True) LogLine(ts, service, level, event, message, fields)` và lỗi `LogStoreUnavailable` | Thử tái dùng: không có model log nào trong domain (grep `LogLine\|log_line` rỗng); dataclass thuần (stdlib), không phải dependency. Cần vì application/infrastructure phải chung kiểu. Có thể nhét vào `domain/ports.py` nếu muốn ít file. |
| domain | `domain/ports.py` | +`class LogReader(Protocol): async def read(self, *, needles: tuple[str,...], start: datetime, end: datetime, limit: int, newest_first: bool) -> list[LogLine]` | Theo `VisualWorkerTransport` (`:248`). |
| infrastructure | `infrastructure/observability/loki.py` (mới) | `LokiLogReader(client, base_url, ...)`: dựng LogQL, gọi `/loki/api/v1/query_range`, parse `data.result[].values` (ns, line) + label `service`, `level`, allowlist field, cắt message | Tái dùng `httpx.AsyncClient` (đã cài) và mẫu `HttpVisualWorker` (`vision_worker.py:60-`). Không đủ: không adapter nào nói chuyện Loki. Đặt cạnh `logging.py` vì cùng chủ đề; thư mục này chưa thuộc graph nào (xem GRAPH_UPDATE). |
| application | `application/session_logs.py` (mới) | `SessionLogs(sessions, reader, settings...)`: gọi `VisionReplay(sessions,None,None)._session(...)` (kiểm quyền), tính cửa sổ, gọi `reader.read`, trả kết quả có `truncated`, `retention_exceeded`, `cursor` | Tái dùng đúng `VisionReplay._session` như `VisionScreen.identity` (`vision_screen.py:20-23`) và `read_consistency` (`:70-73`). Không đủ: chưa có use case đọc log. Giữ nghiệp vụ ra khỏi route theo AGENTS.md. |
| api | `api/v1/routes/vision_logs.py` (mới) | `GET /vision/explorations/{session_id}/logs?since=&limit=` -> `LogsResponse`; map `VisionReplayNotFoundError` -> 404, `LogStoreUnavailable` -> 503; header `Cache-Control: private, no-store` | `routes/vision.py` đã 1.176 dòng; thêm file router riêng cùng `prefix="/vision"` (như `checklist_*` đã tách). Mẫu `get_consistency` (`:934-955`). |
| api | `api/v1/router.py` | +`include_router(vision_logs_router)` | Mẫu sẵn có (`router.py` các dòng include). |
| api | `api/v1/dependencies/vision.py` | +`vision_logs(settings, tenant_id) -> AsyncIterator[SessionLogs]` (mở `AsyncClient`, dùng `transactional_session` NGẮN để kiểm quyền rồi đóng TRƯỚC khi gọi Loki) | Mẫu `vision_screen_stream` (`:79-100`: "no database session is held while frames are relayed"). `vision_screen` (`:63-76`) giữ session suốt request nên KHÔNG dùng cho Loki chậm 5 s. |
| ops | `docker-compose.yml` | control-plane: `LOKI_URL: http://loki:3100` (và temporal-worker không cần) | |
| tests | `tests/test_loki_log_reader.py`, `tests/test_session_logs.py`, `tests/test_vision_logs_routes.py` (mới) | MockTransport (200, 429, timeout, 500, body hỏng, quá 2 MB); ma trận tenant (đúng tenant, tenant khác, project khác, service principal, id lạ); lọc `api.request.completed`; allowlist field; cửa sổ thời gian theo state; `truncated`; `since` không nới được cửa sổ; hết retention | Mẫu như đã nêu ở trên. |
| docs | `docs/adr/052-...`, `docs/graphs/*`, `README.md`, `docs/operations.md`, `docs/vision-agent-operations.md` | xem mục 6 | |

Hỗ trợ run (tuỳ chọn): `TestRun` (`domain/runs.py:36-48`) không có `created_at`, nên cần một hàm repo đọc `TestRunModel.created_at` (hoặc `RunListItem`, `repositories.py:417-425`) và truy vấn `|~ "<run_id>|<correlation_id>"` (dòng run mang cả hai: `runner.*` ở `execute.ts`/`server.ts`, `runner.request.timeout`/`artifact.promotion_failed`). Một run chỉ có ~4-6 dòng (`runner.request.accepted`, `runner.browser.started`, `runner.step.failed`?, `runner.execution.completed`) nên giá trị thấp hơn nhiều so với phiên Vision. Đề xuất: làm phiên Vision trước, run để phase sau nếu user muốn.

## 5. Redact và hình dạng phản hồi

`observability/fluent-bit/redact.lua`: (a) bỏ dòng không phải envelope first-party (thiếu `service`/`environment`/`level` kiểu string -> `return -1`); (b) với key cấp 1: key trùng `authorization|cookie|token|secret|password|api_key` hoặc chứa `token`/`secret`/`password` -> `"[REDACTED]"`; (c) giá trị string cấp 1: `Bearer xxx` -> `Bearer [REDACTED]`. Nó KHÔNG đệ quy vào object/array lồng nhau, KHÔNG che `?token=` trong URL, không che email. Lớp chính là `redact` ở nguồn: Python `logging.py:28-47` (đệ quy, cả `?token=...`, `api_key`, `credential`) và TypeScript `observability.ts:6-16` (cùng quy tắc, đệ quy). Nên "an toàn để hiện cho người dùng tenant" ở mức field vốn đã ràng buộc bởi ADR-051 (không prompt, không body, không exception text), nhưng **vẫn nên lọc thêm khi trả qua API**:
- Allowlist field (scalar, tối đa 20 key, string cắt 200 ký tự): `stage`, `method`, `status_code`, `duration_ms`, `operation_id`, `operation_sequence`, `operation_status`, `outcome_code`, `purpose`, `action_kind`, `code`, `error_type`, `state`, `reason_code`, `operation_count`, `mode`, `snapshot_id`, `page_text_*`, `motion_*`, `skipped_count`, `observed_count`, `candidates`, `schema_rejections`, `job_id`, `call_sequence`, `failure_code`, `status`. Bỏ `tenant_id`, `project_id`, `bridge_id`, `trace_id`, `span_id`, `correlation_id`, `file_name`, `path`, `session_id` (đã biết), và mọi key không có trong allowlist (key mới thêm sau này không vô tình lộ).
- `message` cắt 300 ký tự; `event` chỉ nhận `^[a-z0-9_.]{1,80}$`.
- Dòng JSON thô: KHÔNG trả. Trả đã chuẩn hoá `{ts (ISO UTC, từ ns của Loki), service (bỏ tiền tố `auto-at-`), level, event, message, fields}`. Lưu ý: Loki đã tách `timestamp`, `service`, `environment`, `level` ra khỏi thân (`remove_keys` ở `fluent-bit.conf`), và `ts` của Loki là thời điểm fluent-bit đọc (ADR-051 mục Consequences), lệch vài giây so với thời điểm phát.

## 6. Dấu vết Grafana cần gỡ (phase CUỐI, sau khi tab Log đã được user thử)

| File:dòng | Nội dung | Việc |
|---|---|---|
| `docker-compose.yml:320-335` | service `grafana` (build `./observability/grafana`, image `auto-at-grafana:local`, `GF_*` env, cổng `${GRAFANA_PORT:-3001}:3000`, `depends_on loki`, volume `grafana-data`) | xoá cả khối |
| `docker-compose.yml:345` | volume `grafana-data:` | xoá |
| `docker-compose.codex.yml`, `docker-compose.agent-loop.yml`, `docker-compose.dev.yml`, `docker-compose.spool-volume.yml` | grep không có tham chiếu grafana/3001 | không đụng |
| `.env.example:145-148` | comment "Local Grafana administrator only..." + `GRAFANA_PORT`, `GRAFANA_ADMIN_USER`, `GRAFANA_ADMIN_PASSWORD` | xoá 4 dòng + dòng trống thừa |
| `README.md:307` | "Project logs also go to Loki (Grafana, `GRAFANA_PORT`, dashboard "run investigation"):" | sửa: trỏ sang tab Log; `README.md:313-314` (hướng dẫn `docker exec loki wget`) sửa/giữ như cách kiểm ingest thô |
| `observability/grafana/Dockerfile` (3 dòng grafana) | | xoá file |
| `observability/grafana/provisioning/dashboards/dashboard.yaml`, `.../datasources/loki.yaml` | | xoá |
| `observability/grafana/dashboards/run-investigation.json` | dashboard duy nhất (không có alert rule, không datasource ngoài Loki; đã kiểm) | xoá |
| `observability/loki/Dockerfile:1` | `FROM grafana/loki:3.5.3` | GIỮ (đây là image Loki, không phải Grafana UI) |
| `tests/test_observability_compose.py:30-35`, `:57-62` | đọc `run-investigation.json`, `observability/grafana/Dockerfile`, `dashboard.yaml`; assert `"grafana:" in compose`, `build: ./observability/grafana`, panel `search_id`... | viết lại test đầu: giữ các assert fluent-bit/Loki/redact/`until nc -z rustfs`, bỏ mọi assert grafana, thêm assert "compose không còn service grafana" |
| `docs/operations.md:3,7` (+`:19,:27` nhắc Grafana trong quy tắc không đưa secret/ID vào Grafana) | "Grafana is local-only at http://localhost:3001...", "choose Grafana authentication/RBAC..." | sửa mô tả: log đọc qua tab Log; dòng 27 "Never build a log query... from IDs" MÂU THUẪN với tính năng mới (tab tạo truy vấn theo id phiên) -> sửa thành "không dựng label/panel/alert từ id; truy vấn id phiên chỉ qua route có kiểm quyền" |
| `docs/vision-agent-operations.md:272, 298, 362, 420, 433` | mục "Investigate worker failures in Grafana", "Open Grafana's Auto-AT Run Investigation dashboard", "provisioned Grafana dashboard", "Grafana, tickets, or activity events", "no payload appears in logs or Grafana" | viết lại mục 272-310 theo tab Log; sửa 4 câu còn lại |
| `docs/adr/051-log-design.md:40,178` | "Grafana/Loki or docker logs", "No change of Loki or Grafana" | không sửa lịch sử; thêm ADR mới (052) ghi "supersedes mục 'No change of Loki or Grafana' của ADR-051 cho phần Grafana", và thêm một dòng "Superseded in part by ADR-052" ở đầu ADR-051 |
| `docs/codex-local-bridge.md:223` | "query Loki by the exploration session ID" | sửa sang tab Log (nếu tab bao gồm bridge) |
| `docs/graphs/*.md` | grep `grafana` rỗng | không cần; nhưng `hgraph sync` sau khi thêm file mới |
| `.github/workflows/quality.yml:34-36` | chỉ `docker compose config` + `up control-plane playwright-worker` | không có grafana; không đụng |
| `scripts/` | grep rỗng | không đụng |
| `benchmark/vision/accuracy/...` (4 file json) | ghi lịch sử | không đụng |
| `plan/**` | tài liệu cũ | không đụng; plan mới ghi đè quyết định |

Việc vận hành (KHÔNG làm trong khảo sát, cần lệnh của user/phiên chính): `docker compose rm -sf grafana`, `docker volume rm auto-at-ui_grafana-data` (tên volume theo project compose), `docker image rm auto-at-grafana:local grafana/grafana:12.1.0`, `docker compose up -d --remove-orphans`. Grafana đang chạy local (`auto-at-ui-grafana-1`), nên có hiệu lực ngay trên máy này khi gỡ. Không có gì khác phụ thuộc Grafana: không alert, không datasource dùng chung ngoài `loki.yaml`, không service nào `depends_on grafana` (chỉ `grafana` phụ thuộc `loki`).

## 7. Rủi ro

1. **Truy vấn Loki nặng làm treo control-plane.** Loki `querier.max_concurrent: 4`, `query_timeout: 1m`, split 1h. Chặn bằng: cửa sổ lấy từ DB, tối đa 6 h; `read` timeout 5 s; không giữ DB session khi chờ Loki (route là `async`, client `httpx.AsyncClient`); mỗi request một truy vấn; semaphore trong adapter (vd. 4 truy vấn đồng thời mỗi process) để một dashboard mở nhiều tab không chiếm hết 4 slot.
2. **Vòng lặp poll từ dashboard.** (a) Tự phản hồi: mỗi `GET /logs` sinh `api.request.completed` chứa id; đã loại bằng `!= "api.request.completed"`. (b) Nhịp: dùng `since` + chu kỳ >= 3 s (SSE hiện tại 5 s, `routes/vision.py:723`) chỉ khi phiên `queued/running` và tab đang hiển thị; sau khi phiên kết thúc: một lần đọc cuối sau ~5 s rồi dừng; 503 thì lùi nhịp (không retry dồn). (c) Tổng stdout: mỗi poll thêm 1 dòng info vào log control-plane (ADR-051 muốn giảm ồn); cân nhắc bỏ qua ghi `api.request.completed` cho route `/logs` khi < 400 trong `main.py` (một thay đổi nhỏ, cần test, nhưng đụng file graph `vision-exploration`/`main.py` có 0 phụ thuộc ngược).
3. **Log chưa tới Loki.** Đo thật 4 lần (gửi `GET /api/v1/zz-latency-probe` có `X-Correlation-Id` riêng rồi poll Loki 1 s/lần): xuất hiện sau 3,0 s, 1,2 s, 0,7 s, 0,6 s (đã gồm ~0,5 s overhead mỗi `docker exec`). `fluent-bit.conf`: `Flush 1`; theo dõi file đang mở nên không phải chờ `Refresh_Interval 5`. Vậy tab trống tối đa ~3-5 s ngay sau khi phiên bắt đầu; UI nên hiển thị "đang chờ log" thay vì lỗi, và phiên mới tạo có `created_at - 30 s` làm mốc nên không mất dòng sớm. Đợt backlog lớn (fluent-bit khởi động lại hoặc `Mem_Buf_Limit 5MB` đầy) có thể trễ lâu hơn: chưa đo.
4. **Phiên cũ hơn retention.** Loki giữ 30 ngày (`720h`), DB giữ phiên lâu hơn. Phiên >30 ngày -> `retention_exceeded: true`, không báo lỗi. Ngoài ra `reject_old_samples_max_age: 1w` nghĩa là sau khi xoá `fluent-bit-buffer` (README dòng 311-312 yêu cầu làm khi đổi `CONTAINER_LOG_*`), `Read_from_Head On` đọc lại toàn bộ file log và gán thời điểm ĐỌC làm ts (ADR-051 Consequences): dòng của phiên cũ sẽ nằm ngoài cửa sổ `[created_at, updated_at]` của phiên đó (mất khỏi tab) và dòng trùng bản sao. Ghi vào docs vận hành; không sửa fluent-bit (non-goal).
5. **Engine Kiri khác Docker.** Máy này dùng Kiri: fluent-bit đọc `container.log` bằng parser `kiri_raw` (`.env.example`, README 308-312). Với Docker mặc định dùng `docker` parser; đầu ra tới Loki cùng dạng, nên adapter không đổi. Chưa đo trên Docker thật (ADR-051 cũng nói chưa đo). Hostname `loki` giải được trên Kiri (fluent-bit và Grafana đang dùng).
6. Khác: (a) dòng của bridge (`job_id`) và `vision.operation.failure_stage` (`operation_id`) không khớp id phiên (mục 2); (b) `LOKI_URL` mặc định `None` để tránh vô tình gọi lore-admin ở `127.0.0.1:3100`; (c) trong `auth_mode=local` header tenant do client khai, kiểm quyền Postgres dựa vào giá trị đó như mọi route; (d) `api.request.completed` bị loại nên người dùng không thấy lỗi 4xx của control-plane trong tab (chấp nhận).

## 8. Chia phase BE (ngắn)

| # | Mục tiêu | File sở hữu | Phụ thuộc | QA |
|---|---|---|---|---|
| B1 | Port + adapter Loki + settings + use case + route + test (MockTransport, ma trận tenant, DB thật cho kiểm quyền) + `LOKI_URL` trong compose + ADR-052 (draft: ghi đè "không thay Loki/Grafana") | `config.py`, `domain/log_lines.py`, `domain/ports.py`, `infrastructure/observability/loki.py`, `application/session_logs.py`, `api/v1/routes/vision_logs.py`, `api/v1/router.py`, `api/v1/dependencies/vision.py`, `docker-compose.yml` (chỉ env), tests mới, ADR-052 | không | Có: chạy với phiên thật trên stack local sau khi user duyệt rebuild control-plane (kiểm: tenant khác 404, Loki dừng -> 503, ví dụ phiên 45 dòng/39 dòng sau lọc) |
| B2 (tuỳ chọn) | Thêm job_id bridge theo phiên (hàm repo liệt kê job theo session, `\|~ "id\|job1\|job2"`) và/hoặc hỗ trợ run | `codex_bridge_repository.py`, `repositories.py`, `session_logs.py` | B1 | Có |
| FE | Tab Log trong dashboard | thuộc fe-developer | B1 | Có |
| Gate | User thử tab Log trên stack local | | B1 + FE | user |
| B-last | Gỡ Grafana: compose, `observability/grafana/`, `.env.example`, README, docs (mục 6), viết lại `tests/test_observability_compose.py`, ADR-052 chuyển sang accepted, `hgraph` cập nhật | các file ở mục 6 | Gate đã qua | Có (compose config hợp lệ; `uv run pytest tests/test_observability_compose.py`; xác nhận Loki/fluent-bit vẫn chạy) |

Phase gỡ Grafana nằm SAU gate user thử, không gộp chung với B1.

## ASK_PM

```
ASK_PM
- question: Service principal có được đọc log phiên không? (đề xuất: không, giống route screen/replay)
  context: application/vision_replay.py `_session` từ chối is_service; VisionScreen/read_consistency kế thừa
  blocked_on: B1 (quy tắc quyền của route)
- question: Chấp nhận loại mọi dòng `api.request.completed` (mất dòng 4xx của control-plane) để tránh vòng tự phản hồi, hay muốn giữ dòng 4xx?
  context: mục 2: 49/63 dòng khớp id của phiên 631fe564 là dòng poll; giữ 4xx cần `| json` đắt hơn
  blocked_on: B1 (câu LogQL)
- question: Có làm tab Log cho run trong cùng đợt này không? (mỗi run chỉ ~4-6 dòng; cần thêm hàm đọc created_at của run)
  context: domain/runs.py:36-48 không có created_at
  blocked_on: phạm vi B1/B2
- question: Có cần thấy dòng của bridge Codex/Claude (chỉ có job_id) trong tab không? (cần B2)
  context: mục 2, dòng 7/3 `claude.process.*` trong cửa sổ phiên mẫu không khớp theo session_id
  blocked_on: B2
```

```
GRAPH_UPDATE
- graph đã cập nhật: không cần — đây là khảo sát, không thêm/xoá file, không đổi quan hệ import
- file mới đã đưa vào graph: (không có). Khi build: thêm file mới vào `vision-exploration` (route/use case/dependency) và cân nhắc lập graph mới tên `observability-logs`
  cho `infrastructure/observability/*` (thư mục này hiện chưa thuộc graph nào); cập nhật mục "Log và timeline (ADR-051)" của `vision-exploration` và `vision-dashboard`.
- hgraph check --changed: không chạy (khảo sát không sửa file; prompt cấm dùng --changed). Đã dùng `hgraph brief`, `hgraph impact`, `hgraph which`.
```

Dọn dẹp: không mở tiến trình/stack nào; các `docker exec ... wget` và `curl` đã kết thúc. File tạm duy nhất ngoài repo: scratchpad (`be_analyze.py`, các `*.json` kết quả Loki), không nằm trong repo.
