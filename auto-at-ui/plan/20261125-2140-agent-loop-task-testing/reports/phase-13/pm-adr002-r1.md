STATUS: DONE

# Phase 13 — Bản nháp chữ sửa ADR-002 (tiêu chí 6), để user duyệt

Chưa sửa `docs/adr/002-generated-test-authority.md`. Ngôn ngữ giữ tiếng Anh như ADR-002 hiện tại.
Nguồn: phase-13 (tiêu chí 6, mục tiêu 4), ADR-047 (bảng "Giá trị test (Q1)" nơi 1-12, "Phần ADR-002 phải sửa", "Rủi ro"),
plan.md Q10/Q11.

## 1. Đoạn hiện tại bị ảnh hưởng (`docs/adr/002-generated-test-authority.md`)

```
16 - A generated draft contains only redacted request text, reproducibility
17   hashes, provenance, assumptions, and stop conditions. Raw requests and
18   credentials are not persisted or sent to a model. Login and supplied
19   credentials are outside v1 scope.
20 - A project execution policy owns an allowlist of canonical HTTP(S) origins.
```
Hai câu bị sửa: dòng 17-19 ("Raw requests and credentials are not persisted or sent to a model." và "Login and supplied credentials are outside v1 scope."). Dòng 16 và 20 chỉ là ranh giới bullet.

## 2. Bản đề xuất

### (i) Hai câu sau khi sửa (chỉ thêm tham chiếu, không bỏ quy tắc chung)

```
- A generated draft contains only redacted request text, reproducibility
  hashes, provenance, assumptions, and stop conditions. Raw requests and
  credentials are not persisted or sent to a model, and login and supplied
  credentials are outside v1 scope, except for the scoped exception below.
```

### (ii) Mục mới "Scoped exception: disposable test-account values" (đặt sau bullet cuối của Decision, trước Consequences)

```
## Scoped exception: disposable test-account values

ADR-047 allows a draft built from an agent task session to carry values for
a disposable test account. This exception applies only when all of these hold:

- The project has `vision_owned_test_target` enabled. The flag is checked
  when the draft is requested and again when it is approved.
- The draft is built from the trace of an agent task session
  (`provenance.agent_trace_source`) and is marked `contains_test_values`.
- The requester supplies each value in the draft request. Values are never
  extracted from the task text, and the model never receives them.

Where the values may appear verbatim. The values are literal in the generated
source and therefore travel with it:

- `generated_test_drafts` (draft source);
- `test_cases.specification` (after approval);
- `test_runs.request` (the `runner_config` of the run);
- `outbox_events.payload` (the `test.run.requested` event);
- Temporal workflow input and history;
- API and dashboard responses that return the source (run and draft);
- the worker's temporary workspace, removed after each execution;
- run artifacts: trace, DOM snapshots (including password fields),
  screenshots and video. They contain the values even when the test passes.
  `retain_days` stays at 30.

The artifact retention period is not guaranteed in practice: the job that
deletes expired artifacts currently fails for the whole batch on the local
stack (ADR-047, Risks). That defect is tracked outside this decision, so
artifacts may outlive 30 days until it is fixed.

Where the values must not appear. They are never written to raw requests
(`generation_requests`), audit events, logs, or `provenance`.

Paths to a model stay closed for a draft or test case that contains test
values:

- free-text revision of the draft through preflight is rejected with
  `credentials_in_source`;
- `POST /runs/{id}/revised-draft` is rejected with `credentials_in_source`;
- run evidence sent to a model excludes the `playwright-output` excerpt
  (a failed test prints the `fill` line), and the `worker-result` excerpt as
  decided in phase 13.
A revision therefore means generating a new draft from the session.

Approval conditions for such a draft: the approver holds `DECIDE_PROPOSAL`
(ADR-004), is not the person who requested the draft, sends
`acknowledge_disposable_credentials=true`, and the project flag is still on.
Approval remains immutable, and the only path to a test case and a run stays
the approval flow.

All other rules of this ADR are unchanged: the planner has no tools or
authority, origins are checked against the project allowlist, generated
TypeScript imports only `@playwright/test`, approval is immutable and
human-authorized, and source is executed only from an isolated temporary
workspace.
```

## 3. Diff đề xuất (áp thẳng; tiêu đề trạng thái thêm một dòng `Amended`, bỏ hunk đầu nếu user không muốn)

```diff
--- a/docs/adr/002-generated-test-authority.md
+++ b/docs/adr/002-generated-test-authority.md
@@ -1,4 +1,5 @@
 # ADR-002: Governed generated-test authority
 
 - Status: Accepted
 - Date: 2026-07-27
+- Amended: 2026-11-27 (scoped exception for disposable test-account values, ADR-047)
@@ -14,9 +15,10 @@
 - The planner is advisory only. It has no browser, shell, database,
   repository, dispatch, or approval tools.
 - A generated draft contains only redacted request text, reproducibility
-  hashes, provenance, assumptions, and stop conditions. Raw requests and
-  credentials are not persisted or sent to a model. Login and supplied
-  credentials are outside v1 scope.
+  hashes, provenance, assumptions, and stop conditions. Raw requests and
+  credentials are not persisted or sent to a model, and login and supplied
+  credentials are outside v1 scope, except for the scoped exception below.
 - A project execution policy owns an allowlist of canonical HTTP(S) origins.
@@ -28,6 +30,58 @@
 - Generated source is executed only from an isolated temporary workspace. It
   is never written to a source repository or review branch by this feature.
 
+## Scoped exception: disposable test-account values
+
+ADR-047 allows a draft built from an agent task session to carry values for
+a disposable test account. This exception applies only when all of these hold:
+
+- The project has `vision_owned_test_target` enabled. The flag is checked
+  when the draft is requested and again when it is approved.
+- The draft is built from the trace of an agent task session
+  (`provenance.agent_trace_source`) and is marked `contains_test_values`.
+- The requester supplies each value in the draft request. Values are never
+  extracted from the task text, and the model never receives them.
+
+Where the values may appear verbatim. The values are literal in the generated
+source and therefore travel with it:
+
+- `generated_test_drafts` (draft source);
+- `test_cases.specification` (after approval);
+- `test_runs.request` (the `runner_config` of the run);
+- `outbox_events.payload` (the `test.run.requested` event);
+- Temporal workflow input and history;
+- API and dashboard responses that return the source (run and draft);
+- the worker's temporary workspace, removed after each execution;
+- run artifacts: trace, DOM snapshots (including password fields),
+  screenshots and video. They contain the values even when the test passes.
+  `retain_days` stays at 30.
+
+The artifact retention period is not guaranteed in practice: the job that
+deletes expired artifacts currently fails for the whole batch on the local
+stack (ADR-047, Risks). That defect is tracked outside this decision, so
+artifacts may outlive 30 days until it is fixed.
+
+Where the values must not appear. They are never written to raw requests
+(`generation_requests`), audit events, logs, or `provenance`.
+
+Paths to a model stay closed for a draft or test case that contains test
+values:
+
+- free-text revision of the draft through preflight is rejected with
+  `credentials_in_source`;
+- `POST /runs/{id}/revised-draft` is rejected with `credentials_in_source`;
+- run evidence sent to a model excludes the `playwright-output` excerpt
+  (a failed test prints the `fill` line), and the `worker-result` excerpt as
+  decided in phase 13.
+A revision therefore means generating a new draft from the session.
+
+Approval conditions for such a draft: the approver holds `DECIDE_PROPOSAL`
+(ADR-004), is not the person who requested the draft, sends
+`acknowledge_disposable_credentials=true`, and the project flag is still on.
+Approval remains immutable, and the only path to a test case and a run stays
+the approval flow.
+
+All other rules of this ADR are unchanged: the planner has no tools or
+authority, origins are checked against the project allowlist, generated
+TypeScript imports only `@playwright/test`, approval is immutable and
+human-authorized, and source is executed only from an isolated temporary
+workspace.
+
 ## Consequences
```

Lưu ý khi áp: hunk 3 chèn trước `## Consequences` (dòng 31); số dòng hunk tính sau khi hunk đầu thêm 1 dòng. Nếu `git apply` lệch dòng, áp bằng Edit theo ngữ cảnh.
Dòng "worker-result as decided in phase 13": developer đang quyết song song; sau khi có quyết định, sửa cụm này thành "and the `worker-result` excerpt" (nếu loại) hoặc bỏ cụm (nếu đo xong và không chứa giá trị) TRƯỚC khi user chốt chữ.

## 4. Đối chiếu tiêu chí 6

- (a) phạm vi: bullet 1-2 của mục ngoại lệ. Đạt.
- (b) đủ nơi: 8 mục liệt kê = nơi 1-5, 8, 7, 9 của ADR-047 (nơi 6, thân HTTP tới worker, là tạm thời trong đường dispatch và được gộp ngầm vào "workspace/dispatch"; xem điểm 3 dưới). Ghi chú retention có.
- (c) giữ cấm `generation_requests`, audit, log, `provenance`: đạt.
- (d) đường tới model + điều kiện duyệt: đạt (cờ kiểm lại lúc duyệt có).
- (e) các câu còn lại giữ nguyên: câu cuối liệt kê planner, allowlist, import, duyệt bất biến, workspace tạm. Hai bullet nguyên văn (dòng 14-15, 20-29) không bị sửa.

## 5. Điểm user cần để ý khi duyệt

1. Dòng `Amended` ở đầu file là thêm ngoài yêu cầu (theo thông lệ ADR); bỏ hunk đầu nếu không muốn.
2. Nơi 6 ADR-047 (thân HTTP tới worker `/execute`, `/preflight`, tạm thời, worker không log) chưa liệt kê riêng vì không lưu; muốn liệt kê đủ 12 nơi thì thêm một dòng "request bodies in transit to the worker".
3. Cụm `worker-result` phụ thuộc quyết định developer phase 13; sửa chữ trước khi chốt.
4. "API responses ... (run and draft)": ADR-047 nơi 8 nói mọi người có `READ` trên project xem được source; chữ đã nêu "return the source" nhưng không nêu rõ ai đọc được. Nếu muốn ghi rõ thì thêm "readable by anyone with READ on the project".
5. Câu về retention là sự thật hiện tại (lỗi job), nên đoạn ADR sẽ lỗi thời khi `/h-fix` xong; có thể muốn đánh dấu "until fixed" (đã có) và xoá khi sửa.

Không có câu hỏi chặn nào cần quyết thêm.
