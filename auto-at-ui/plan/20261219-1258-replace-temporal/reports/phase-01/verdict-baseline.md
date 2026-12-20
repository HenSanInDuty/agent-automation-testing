# Baseline hành vi trên stack Temporal (trước khi cook)

Chạy 2026-12-19 06:36–06:37 UTC bằng phiên chính, qua API `POST /api/v1/runs` (header auth local, tenant demo-tenant), test case `qa-p2-evidence-pass` / `qa-p2-evidence-fail`, target `http://task-target:7300/todos`. Build container cũ (có Temporal).

## run 6a8aaf9f-2fe7-4ea3-bf1d-731d75ca2f53
```
status | created_at | result_status | result
passed | 2026-12-19 06:36:53.932228+00 | passed | {"run_id": "6a8aaf9f-2fe7-4ea3-bf1d-731d75ca2f53", "status": "passed", "summary": "All configured browser steps passed.", "artifacts": [{"uri": "file:///artifacts/6a8aaf9f-2fe7-4ea3-bf1d-731d75ca2f53/step-history.json", "kind": "step-history", "content_type": "application/json"}, {"uri": "file:///ar
(1 row)
ERROR:  column "created_at" does not exist
LINE 1: select event_type, created_at, published_at, published_at-cr...
                           ^
occurred_at | source | stage | status | summary | metadata
2026-12-19 06:36:53.975677+00 | control_plane | run.created | queued | Run queued for durable dispatch. | {}
2026-12-19 06:36:54.00779+00 | control_plane | browser.todo.1 | queued | Browser todo step 1 queued. | {"step_index": 1}
2026-12-19 06:36:54.013338+00 | control_plane | browser.todo.2 | queued | Browser todo step 2 queued. | {"step_index": 2}
2026-12-19 06:36:55.086857+00 | workflow | dispatch | running | Durable workflow dispatched the browser run. | {"attempt": 1}
2026-12-19 06:37:08.520724+00 | workflow | completed | passed | Runner returned its deterministic result. | {}
2026-12-19 06:37:08.542168+00 | reporting | requested | queued | AI post-run review queued. | {}
2026-12-19 06:37:08.635044+00 | reporting | requested | running | AI post-run review started. | {}
2026-12-19 06:37:09.222249+00 | reporting | unavailable | unavailable | AI post-run review is unavailable. | {}
(8 rows)
```
## run d2d55b1e-d092-4dfa-ade6-02f84e08c323
```
status | created_at | result_status | result
failed | 2026-12-19 06:37:09.499341+00 | failed | {"run_id": "d2d55b1e-d092-4dfa-ade6-02f84e08c323", "status": "failed", "summary": "Browser step failed: expect_text.", "artifacts": [{"uri": "file:///artifacts/d2d55b1e-d092-4dfa-ade6-02f84e08c323/step-history.json", "kind": "step-history", "content_type": "application/json"}, {"uri": "file:///artif
(1 row)
ERROR:  column "created_at" does not exist
LINE 1: select event_type, created_at, published_at, published_at-cr...
                           ^
occurred_at | source | stage | status | summary | metadata
2026-12-19 06:37:09.511425+00 | control_plane | run.created | queued | Run queued for durable dispatch. | {}
2026-12-19 06:37:09.518346+00 | control_plane | browser.todo.1 | queued | Browser todo step 1 queued. | {"step_index": 1}
2026-12-19 06:37:09.520691+00 | control_plane | browser.todo.2 | queued | Browser todo step 2 queued. | {"step_index": 2}
2026-12-19 06:37:10.367287+00 | workflow | dispatch | running | Durable workflow dispatched the browser run. | {"attempt": 1}
2026-12-19 06:37:15.426437+00 | workflow | completed | failed | Runner returned its deterministic result. | {}
2026-12-19 06:37:15.444585+00 | triage | requested | queued | Failure triage was queued. | {}
2026-12-19 06:37:15.455231+00 | reporting | requested | queued | AI post-run review queued. | {}
2026-12-19 06:37:15.57842+00 | reporting | requested | running | AI post-run review started. | {}
2026-12-19 06:37:17.303033+00 | reporting | unavailable | unavailable | AI post-run review is unavailable. | {}
2026-12-19 06:37:17.310415+00 | triage | requested | running | Failure triage started. | {}
2026-12-19 06:37:17.773706+00 | triage | unavailable | unavailable | Triage provider is unavailable. | {}
(11 rows)
```

## Dòng outbox của hai run (bảng chưa có `created_at`/`attempts`; phase 1 thêm)
```
run_id | event_type | published_at
6a8aaf9f-2fe7-4ea3-bf1d-731d75ca2f53 | test.run.requested.v1 | 2026-12-19 06:36:54.826647+00
6a8aaf9f-2fe7-4ea3-bf1d-731d75ca2f53 | agent.run_report.requested.v1 | 2026-12-19 06:37:09.226222+00
d2d55b1e-d092-4dfa-ade6-02f84e08c323 | test.run.requested.v1 | 2026-12-19 06:37:10.296232+00
d2d55b1e-d092-4dfa-ade6-02f84e08c323 | agent.run_report.requested.v1 | 2026-12-19 06:37:17.306053+00
d2d55b1e-d092-4dfa-ade6-02f84e08c323 | agent.triage.requested.v1 | 2026-12-19 06:37:17.776835+00
(5 rows)
```

## Tóm tắt
- passed: `dispatch/running` lúc 06:36:55.09 → `completed/passed` 06:37:08.52 (≈13,4 s trong runner, run tạo → trạng thái cuối ≈15 s). failed: dispatch 06:37:10.37 → completed 06:37:15.43 (≈5,1 s; ≈6,5 s tổng).
- Mỗi run: đúng 1 event `dispatch` (`metadata.attempt=1`) và 1 event `completed` (`source=workflow`), rồi `reporting`/`triage` do lane khác.
- **Lưu ý cho AC 2:** ngưỡng "dưới 10 giây" không đạt ở baseline với run passed này vì runner mất ≈13 s (khởi động trình duyệt). Khi so sánh sau cut, so **verdict và dãy event**, còn thời gian so với baseline cùng test case; dùng test case nhanh hơn nếu muốn kiểm ngưỡng 10 s.
