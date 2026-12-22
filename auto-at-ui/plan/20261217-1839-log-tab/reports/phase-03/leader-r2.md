STATUS: PASS

# Leader r2, phase 3 log-tab: kiem ban sua QA F-1

BLOCKING: khong co.

1. F-1 da sua dung (clickhouse.py:68-83, :217). `_HEAD` them `match(event, '^[a-z0-9_.]{1,80}$')`; `_TAIL` thanh `session_id = sid OR (session_id = '' AND (operation_id IN ops OR job_id IN jobs))`; `truncated=len(kept) > limit` tinh SAU loc Python (khong con dem hang tho).
2. Ngu nghia SQL so voi `_line` (:241-268). Cot `session_id/operation_id/job_id/event` la MATERIALIZED `JSONExtractString(body, ...)` (observability/clickhouse/init.sql:16-21): khong phai chuoi hoac thieu thi ra ''. Doi chieu tung ca:
   - owner = phien khac, operation_id thuoc phien nay: Python bo; SQL: nhanh 1 sai, nhanh 2 can session_id='' nen sai -> bo. Khop, khong lo.
   - khong co session_id, job_id la: ca hai bo. Co job_id/operation_id thuoc scope: ca hai giu.
   - owner khong phai chuoi hoac "": Python khong bo, xet op/job; SQL coi la '' roi xet op/job. Khop.
   - operation_id khong phai chuoi: Python doi isinstance str, SQL ra '' va scope khong co '' (id la UUID, repositories.py:1469-1492). Khop.
   - `$` trong RE2 khong bat multiline chi khop cuoi chuoi, giong `fullmatch`.
   Khong mat dong hop le so voi ban truoc: SQL chi loai dung tap Python van loai. Python filter con nguyen lam lop phong thu cuoi, nen lech parser JSON (hiem) chi gay hut vai dong, khong lo dong phien khac. Dev da ghi rui ro nay.
3. Tham so hoa: moi gia tri van di bang truong `param_*` cua multipart (clickhouse.py:140-146); chuoi truy van la hang. `{1,80}` nam trong literal chuoi nen khong bi coi la tham so; dev da chay SQL that duoi user log_reader (be-developer-r2.md bang live); toi khong chay lai vi chi doc stack. Test `test_values_never_reach_the_query_text` van xanh.
4. Thu tu / moi nhat: SQL `ORDER BY ts DESC LIMIT limit+1`, Python sort tang dan roi lay `kept[-limit:]` = limit dong moi nhat, tra theo thu tu cu -> moi. Hoa ts o bien: khong doi so voi truoc.
5. Test hoi quy that su do khi mat dieu kien. Toi dot bien trong bo nho (plugin o scratchpad, khong sua repo):
   - bo nhanh `session_id = ''` khoi `_TAIL`: 7 failed, 66 passed.
   - bo `match(event ...)` khoi `_HEAD`: 8 failed, 65 passed.
   `fake_store` chi loc khi van ban truy van mang dieu kien. Cac ca cua QA (574 hop le, limit 500/573/574/575; limit 4 + 1 dong rac; 1000/1001 xen rac) co du. Han che: fake store mo phong ngu nghia ClickHouse bang Python; tinh khop that dua vao kiem song cua dev va QA rerun T10/T13/T14/T34 sau khi rebuild.
6. Graph: `hgraph check` -> "11 graph, 762 file source / Khong co van de.", exit 0. Diff `docs/graphs/vision-agent-loop.md` (15+/9-): them `tests/test_vision_logs_routes.py` (role test) vao frontmatter va bang, doi ngay, cap nhat canh (config.py bi import boi test moi, dem "ngoai graph" 176->212 va 23->24), them nut n33 trong mermaid va danh so lai. Khong co file that bi xoa khoi graph; `vision_coverage.py`, `vision.py` chi bi danh so lai (n33,n34 -> n34,n35). Hop ly.
7. Pham vi: ban sua chi cham clickhouse.py, log_lines.py (bo `LOG_MIN_LEVELS`, grep apps/tests khong con cho dung), 2 file test, graph. Chu ky `read()` va `LogPage` khong doi, public contract khong doi, DB khong dung. Test `LOG_MAX_SCOPE_IDS >= worker_operation_budget()` (test_vision_logs_routes.py:437-439) la khoa bat bien that.
8. Ponytail-review: khong co delete/yagni/stdlib/native can chan. Sua bang 2 dieu kien SQL va 1 dong tinh `truncated`, khong them vong doc lai hay lop moi; xoa hang chet la phu hop. Ghi chu quy trinh: dev sua clickhouse.py mot lan bang script python thay vi Edit, da doc lai ket qua; ket qua dung, khong chan.

OPTIONAL (khong chan)
- Chay lai QA T10, T13, T14, T34 qua API sau khi control-plane duoc rebuild (chua test qua HTTP).

EVIDENCE
- pytest (lenh theo yeu cau, Postgres 55900): `194 passed, 2 warnings in 75.71s`; `-rs` khong in skip nao -> skipped = 0.
- `uv run ruff check .`: `Found 1 error.` chi `benchmark\vision\accuracy\run.py:292:101 E501` (loi cu).
- `hgraph check`: "11 graph, 762 file source / Khong co van de.", exit=0 (chay tu auto-at-ui).
- Dot bien SQL: 7 failed / 66 passed (bo nhanh owner), 8 failed / 65 passed (bo match event).
- Khong docker stop/restart/compose; plugin dot bien nam o scratchpad, khong ghi vao repo.
