STATUS: PASS
QA VERDICT: PASS

## Kết quả vòng 2 (stack thật, worker r2, bridge thật)
1. Trang hỏng `/checklist-broken` (checklist f0c37a0f-...): analyse qua bridge thật completed (22 manual, 1 lô), PUT plan theo oracle, resolve completed 112,2 s, duyệt bằng actor thứ hai (cần accept_unresolved cho dòng 5,12,13,22,23), run 22/22 xong ~2,5 phút. `p.py compare broken`: **MISMATCHES 0** trên 40 ô oracle; không ô `worker_busy`. Tổng: pass 14, fail 16, error 12, na 2 (dòng thừa 21 = target_unresolved, 22 = source_rejected, đúng thiết kế).
2. Gói 3 trên stack: checklist b4f2e6b1-... (dòng 23 agent, trước đó `not_run/bridge_offline`). `POST /runs {only_failed_batches:true}` -> **202**, batches_created 2, phiên agent mới af4170e3-..., `agent_queued` -> `agent_advisory` (ô cũ bị thay, có summary tiếng Việt từ bridge thật). Không có phiên `unavailable/error` tự nhiên; không kiểm trực tiếp khoá `:a{n}` qua API (dựa test DB vòng 1: 201 pass).
3. Vision v4 qua control-plane cùng 2 run check: phiên agent trên chạy cùng 2 run lô (run_ids 2) -> kết thúc `agent_advisory`, không `unavailable`. Ghi chú: không đo riêng từng cgroup như vòng 1.
4. Preflight (delta r2): 3 preflight đồng thời + 2 `/execute` giữ slot: 200 ở cả 3 (accepted:true ~5,4 s; bad source -> accepted:false 78 ms), 2 run passed; **không có 503**. Idle: accepted ~2,3 s.
   Quan sát (không phải FAIL): trong lúc cả checklist đang chạy + 9 preflight cùng lúc, 6/6 preflight hợp lệ trả `accepted:false "generated source preflight timed out"` (10 s) — vẫn 200 không 503, nhưng control-plane đọc là "source broken". Rủi ro tải rất cao, nên cân nhắc.
5. Spec QA-R03: `reports/fix-spec-junior-r1.md` có nhãn BLOCKED nhưng việc đã xong (theo điều phối). Chạy trong image worker `npx playwright test src/execute-results.qa.spec.ts --reporter=list`: **11 passed, 0 fail, 0 skip** (QA-R03 pass, 65 s; QA-R02 là `test.fail()` có chủ ý, ghi nhận lỗi cũ).
6. `qa/test-report.md` đã thêm mục r2.

## Gộp vòng 1 + 2
Hai case FAIL vòng 1 (S-1/B-6 cổng 503 preflight) đã hết vì gate bỏ khỏi `/preflight`; QA-R03 hết fail; 3 case BLOCKED (C-3, C-4, R-4) đã chạy xong.

GRAPH: `hgraph check --changed` chỉ `uncovered-changed` (162 file của nhiều phase chưa commit, như vòng 1; không drift/stale-file). Không phải do bản fix này.

Dọn dẹp: container `fw1-*` đã `--rm` (0 còn lại); không rebuild/restart stack. Dữ liệu QA còn trong DB: checklist b4f2e6b1-..., f0c37a0f-.... File mới `.pytest-artifacts/fw1/pre.mjs`.
