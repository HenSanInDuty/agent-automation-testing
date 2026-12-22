STATUS: PASS

VERDICT: PASS
CONVENTION: AGENTS.md (docs/code-standards.md chi tro AGENTS.md; repo khong co docs/api-conventions.md) - khop. Route chi HTTP (vision.py), logic o application/agent_task_consistency.py, nguong qua config.py Settings (Field gt=0, le=1, mac dinh 0.9), khong import benchmark/.
GRAPH: `hgraph check` sach (8 graph, 537 file). `hgraph check --changed` exit 1 chi vi duong tinh gia da biet (tien to auto-at-ui/, file tracked chua commit). `hgraph which`: agent_task_consistency.py -> agent-task-draft + vision-exploration; test -> agent-task-draft; vision.py, repositories.py -> vision-exploration; config.py -> codex-bridge, vision-agent-loop, vision-exploration. File moi khong bi bao. File moi da vao graph: co.

Tieu chi 1-7: dat ca.
1. Route GET .../explorations/{id}/consistency, VisionReplay._session(READ) -> 404 chung (thieu/tenant khac/project khac/service principal); Cache-Control no-store; test_http_hides_the_session...
2. Mau so: state==completed va task_assessment.status thuoc ASSESSMENT_STATUSES (agent_task_consistency.py:76-81).
3. Nguong o config.py; test doi nguong doi eligible; test mac dinh == stability.STABLE_THRESHOLD.
4. reasons modal_not_achieved / source_not_modal / assessment_inconsistent, test tung ca va ca 1 phien (small_sample).
5. status_counts luon du 4 trang thai; test 4 achieved + 1 not_achieved.
6. Khong migration; list_same_task loc cot san co.
7. Test route + don vi; ruff sach; test vision hien co khong hoi quy; graph cap nhat (agent-task-draft, vision-exploration co nhac consistency).

Kiem cu the:
- list_same_task loc tenant_id + project_id + target_url + intent_hash + exploration_engine; test_db_scope... kiem khong ro cheo tenant/project.
- Cong thuc: modal = min(-count, ten) khop stability.py:138; agreement round 4 chu so; co test doi chieu voi stability._task_stats (viet lai, khong import o app).
- notice noi dong thuan chi giam nhieu, khong phai bang chung dung; test chan tu "verified/xac minh".
- Pham vi: config.py va repositories.py chi 1 hunk phase 09 (1 truong, 1 ham); vision.py them import + model + route. Khong thay file ngoai pham vi bi sua boi phase nay.

Danh gia lua chon tu quyet (khong muc nao can user quyet):
(i) Phien nguon khong completed/khong assessment -> 200 voi source_not_modal thay vi 404/409: chap nhan. 404 chi danh cho quyen/ton tai; bao cao van eligible=false. Lech nhe chu "completed" cua phase nhung an toan hon.
(ii) Nhom rong -> agreement null + assessment_inconsistent (kem modal_not_achieved, source_not_modal): chap nhan, fail-closed, khong crash.
(iii) Loc exploration_engine=agent_loop: hop ly (assessment chi co o agent_loop), thu hep "cung nhom" ngoai chu phase; chap nhan.
(iv) group_sessions dem ca phien bi loai: chap nhan, minh bach; co assessed_sessions ben canh.
(v) small_sample khi < 3: tham so tu chon, chi la co thong tin, khong anh huong eligible; chap nhan. Luu y 1-2 phien 100% van eligible=true (phase 09 chi yeu cau "neu ro"); phase sau phai doc small_sample.
(vi) Goi VisionReplay._session (private) tu module khac voi VisionReplay(sessions, None, None): chap nhan (shrink, khong chan). Co comment ponytail, tranh sao chep luat 404; rui ro: doi chu ky VisionReplay se vo day (test HTTP se bat). Goi y sau: lo ra ham cong khai khi co nguoi dung thu ba.
(vii) Khong them port: khop pattern san co (agent_task_trace.py nhan repository duck-typed). Chap nhan.

Ponytail:
- agent_task_consistency.py:L71: shrink: dung VisionReplay(sessions, None, None) chi de goi _session. Khong chan.
- agent_task_consistency.py:L65: shrink: docstring ghi kieu bang chu thay vi annotation. Khong chan.
- Khong co delete/yagni/stdlib/native, khong dependency moi.

BLOCKING: khong co.
OPTIONAL:
- docs/graphs/vision-exploration.md diff 382 dong (197+/185-) phan lon do doi cuoi dong/sap xep khi sync; ngoai hunk phase, chi goi y.

EVIDENCE:
- `uv run ruff check .` -> All checks passed!
- `CODEX_BRIDGE_ENABLED=false uv run pytest tests/test_agent_task_consistency.py tests/test_vision_routes.py tests/test_vision_results.py tests/test_agent_task_trace.py -q -rs --basetemp=.pytest-artifacts/tmp-p09-leader -p no:cacheprovider` -> 88 passed, 2 warnings in 43.50s; 0 skipped.
- `hgraph check` -> 8 graph, 537 file source, khong co van de.
- `hgraph check --changed` -> exit 1, uncovered-changed 19 file tien to auto-at-ui/ (gom vision.py, config.py, repositories.py cua phase 09, deu duoc `hgraph which` xac nhan co graph phu) = duong tinh gia da biet; tieu chi 7 dat.
