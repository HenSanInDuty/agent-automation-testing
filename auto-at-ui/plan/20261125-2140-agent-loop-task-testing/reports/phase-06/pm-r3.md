STATUS: ESCALATE

# Phase 06 — PM r3: sửa BLOCKING của leader-r1 (danh sách nơi lưu giá trị test) trong ADR-047

Chỉ sửa `docs/adr/047-assessment-to-playwright-draft.md` và ghi báo cáo này. Không sửa ADR-002/ADR khác, plan.md,
source/test/migration/contract; không commit; không mở tiến trình. Trạng thái ADR giữ `proposed`.

## 1. BLOCKING: nơi lưu giá trị test literal (đã tự kiểm lại source, leader đúng)
Xác nhận: `application/generation.py:328-340` đưa `runner_config` (source) vào `CreateRun`; `application/runs.py:86-97`
dựng `TestExecutionRequest` và `run.request = request`; `application/runs.py:140-152` ghi `request.model_dump(mode="json")`
vào payload outbox. Lần tiếp đường đi, ADR nay có bảng 12 dòng ("Giá trị test (Q1)"), mỗi dòng có file:line và trạng thái:

| # | Nơi | Dẫn chứng | Trạng thái |
| --- | --- | --- | --- |
| 1 | `generated_test_drafts.playwright_test_source` | `models.py:524-539`, `generation.py:168-182` | đã đọc |
| 2 | `test_cases.specification` | `generation.py:313-327` | đã đọc |
| 3 | `test_runs.request` | `runs.py:86-97`, `models.py:560`, `repositories.py:401` | đã đọc (phát hiện thêm so với leader) |
| 4 | `outbox_events.payload.request` | `generation.py:328-340`, `runs.py:140-152`, `models.py:671-681`; chỉ `published_at` được đặt (`repositories.py:541-546`), không thấy mã xoá | đã đọc; retention DB thực: chưa kiểm chứng |
| 5 | Input/history workflow Temporal | `temporal.py:129-141`, `definitions.py:12-20`, `temporal.py:42-45` | đã đọc code; retention history: chưa kiểm chứng, B0 |
| 6 | Thân HTTP tới worker | `runners.py:38,65`; `server.ts:40-84` không log thân | đã đọc |
| 7 | Workspace tạm của worker, xoá ở `finally` | `execute.ts:195-236`, `:239-314` | đã đọc |
| 8 | Phản hồi API trả source (`RunResponse`, `DraftResponse`) | `routes/runs.py:77,215-219`, `routes/generation.py:63,137` | đã đọc (phát hiện thêm) |
| 9 | Artifact: `playwright-output`, trace, video, screenshot | `execute.ts:300-304`, `contracts/execution.py:53-62` | chưa kiểm chứng nội dung, B0 đo |
| 10 | Excerpt `playwright-output` tới model báo cáo/triage (qua `redact_value` theo mẫu) | `agents/shared/evidence.py:24,70-90` | phụ thuộc dòng 9, B0 |
| 11 | Sửa preflight tự do nhúng nguyên source vào request sinh + model | `generation.py:289-312` (chỉ chặn handoff ở `:290-294`) | đã đọc; phải chặn cho draft agent |
| 12 | `POST /runs/{id}/revised-draft` nhúng "Approved source" | `routes/runs.py:306-345` (`:340`) | đã đọc; phải chặn cho test case có giá trị |

Phát hiện ngoài mong đợi của leader: nơi 3, 8 và hai đường tới model (11, 12), cái sau làm vỡ cam kết "không gửi tới
model" của ADR-002 nếu không có guard. Đã thiết kế guard `credentials_in_source` (không cần user quyết, cùng cách handoff).

Đã cập nhật trong ADR: bảng ở "Giá trị test (Q1)"; đoạn "Phần ADR-002 phải sửa" liệt kê đủ nơi (và nêu nó đổi theo Q10);
AC3 (quét từng bảng và nguồn log, tập nơi cho phép khai báo, thêm nơi lưu mới làm test fail); data flow (sơ đồ có outbox,
workflow, workspace; đoạn "Source lặp lại ở"); Constraints; Redaction; B0 (đo retention outbox/Temporal, artifact, excerpt),
B6 (guard 11-12 và quyết định Q10); Rủi ro; Hệ quả; "Câu hỏi mở" (Q10 mới).

## 2. Ba trích dẫn lệch dòng (tự kiểm lại bằng grep)
- `contracts/execution.py:14` -> **15** (đúng, đã sửa tại ADR :85).
- `application/vision.py:93`: grep trong working tree cho `intent_hash = hashlib...` ở dòng **93**; giữ nguyên 93, không sửa.
- `vision_handoff.py:67-68`: grep cho `if any(step.input_reference...` ở 67 và `reason = "input_binding_required"` ở 68;
  giữ nguyên 67-68, không sửa. (Leader có thể đã đọc bản khác; nếu lệch thì do file đã đổi giữa hai lượt đọc.)

## 3. Ba mục `shrink:` của leader
- Bảng `agent_task_traces` + migration + cột `agent_trace_id`: **đồng ý, đã thu gọn.** Gói vết dựng theo yêu cầu từ
  `visual_agent_steps` (bất biến khi phiên đã `completed`), hash + `session_id` vào `provenance`; idempotency theo
  (`session_id`, hash gói); không bảng, không cột, không migration trong B1/B7; chỉ thêm bảng nếu B0 chứng minh cần.
- Chỉ số "mức giống nhau của vết": **đồng ý, đã bỏ**; bản đầu chỉ có tỉ lệ đồng thuận.
- Gộp B2 vào B7: **không gộp, giữ B2 riêng.** Lý do: B2 là endpoint chỉ đọc, nhỏ, kiểm độc lập, chạy song song với B3
  sau B1; gộp làm B7 phình và không rút ngắn đường găng. Số phase giữ nguyên B0-B9.

## 4. Câu hỏi mở mới (thật sự chặn nội dung ngoại lệ ADR-002 và phạm vi B6)

```
NEEDS_USER_INPUT
- question: Q10. Giá trị test literal nằm trong source, và source đi vào test_runs.request, outbox_events.payload và input/history workflow Temporal (cùng draft, test case, phản hồi API). Che source ở outbox/test_runs/workflow, hay chấp nhận lưu nguyên văn ở đó?
  why_blocking: quyết định nội dung đoạn ngoại lệ ADR-002 mà user sẽ duyệt ở phase 13 (B6) và có thêm phase che source ở dispatch hay không; retention của outbox (không thấy mã xoá) và history Temporal chưa rõ
  options:
    - A. Chấp nhận lưu nguyên văn ở draft, test case, test_runs.request, outbox, workflow, phản hồi API; chặn đường sửa bằng model; ghi đủ danh sách vào ngoại lệ ADR-002 — rẻ nhất, không đổi dispatch, tài khoản dùng một lần nằm ở nhiều nơi hơn
    - B. Che source ở payload outbox, test_runs.request và input workflow bằng tham chiếu (test case id + source_hash), nạp source từ test_cases.specification lúc gửi cho worker — ít nơi lưu hơn, đổi runs.py, temporal.py, runners.py, thêm một phase, nặng
    - C. Placeholder trong source, giải mã chỉ lúc gửi cho worker bằng khoá quản lý — nặng nhất, người duyệt không đọc được nguyên văn
  my_recommendation: A cho bản đầu (Q1 đã chấp nhận tài khoản dùng một lần; B chỉ đáng làm cùng phương án B của Q1 là bộ dữ liệu test đã hoãn)
```

## 5. Bảng phase code đề xuất, bản cuối (CHƯA ghi vào plan.md, CHƯA tạo file phase)
Chỉ thêm nếu user duyệt ADR-047. Số phase của plan.md = 07-16 ứng với B0-B9. Theo mặc định Q10 = A; nếu chọn B hoặc C
thì thêm phase 17 (xem cuối bảng).

| Phase | Tên | Owner | QA | Phụ thuộc | Ghi chú (ADR) |
| --- | --- | --- | --- | --- | --- |
| 07 | Kiểm chứng giả định (spike, không đổi code): handoff cây so với chuỗi agent; locator cho `type`; trace/video/`playwright-output` có chứa giá trị gõ, excerpt tới model; retention outbox và history Temporal | none | skip | 06 | B0 |
| 08 | Gói vết task `AgentTaskTrace` v1: contract + hàm dựng tuyến tính thuần (không bảng, không migration); lập graph `agent-task-draft` | be-developer | required | 07 | B1 |
| 09 | Báo cáo nhất quán giữa các phiên (nhóm `project`, `target_url`, `intent_hash`; chỉ tỉ lệ đồng thuận; ngưỡng cấu hình khởi điểm 90%), endpoint đọc | be-developer | required | 08 | B2 |
| 10 | Ứng viên assertion do controller kiểm chứng (trích dẫn check `met` khớp chữ trang/tên control) | be-developer | required | 08 | B3 |
| 11 | Renderer tuyến tính + provenance additive (`agent_trace_source{session_id, trace_hash}`, `contains_test_values`, `owned_test_target`, `requested_by`) | be-developer | required | 08, 10 | B4 |
| 12 | Audit event cho route policy (`PUT .../policy`), độc lập | be-developer | required | 06 | B5 (Q6) |
| 13 | Ranh giới duyệt (`DECIDE_PROPOSAL`, khác người yêu cầu, xác nhận tài khoản dùng một lần) + guard `credentials_in_source` (sửa preflight, revised-draft) + sửa ADR-002 với danh sách đủ nơi lưu (user duyệt chữ) | be-developer | required | 11, 12 | B6 (Q1, Q7, Q10) |
| 14 | API tạo draft (CSRF, `SUBMIT_GENERATION`, idempotency theo `session_id` + hash gói, nhập giá trị test, một transaction, không migration) + test quét nơi lưu | be-developer | required | 09, 11, 13 | B7 |
| 15 | Dashboard: panel duyệt, form nhập giá trị theo bước `type`, hộp xác nhận | fe-developer | required | 14 | B8 |
| 16 | End-to-end trên fixture `task-ui` với hai actor + ca âm + đo độ ổn định của test | both | required | 15 | B9 |
| 17 (chỉ nếu Q10 = B hoặc C) | Che source ở dispatch (payload outbox, `test_runs.request`, input workflow): tham chiếu hoặc mã hoá, nạp lúc gửi cho worker | be-developer | required | 13 | thay đổi `application/runs.py`, `infrastructure/workflows/temporal.py`, `infrastructure/runners.py`; phải xong trước 14 nếu chọn |

Gợi ý chạy: 07 -> 08 -> (09, 10 song song; 12 song song từ khi duyệt) -> 11 -> 13 -> [17] -> 14 -> 15 -> 16.

## Graph
Không tạo/sửa graph (chỉ tài liệu). `hgraph check --changed` không chạy.

## Việc cho phiên chính
1. Hỏi user Q10 (và xin duyệt toàn bộ ADR-047, nêu riêng điểm "người yêu cầu nhập giá trị" theo gợi ý của leader).
2. Ghi quyết định vào ADR-047 (mục "Câu hỏi mở") rồi gọi lại PM nếu chọn B/C để cập nhật B6 và phase 17.
