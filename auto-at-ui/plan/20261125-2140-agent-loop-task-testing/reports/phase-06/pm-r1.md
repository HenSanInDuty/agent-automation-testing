STATUS: ESCALATE

# Phase 06 — PM r1: thiết kế assessment -> bản nháp Playwright

Đầu ra chính: `docs/adr/047-assessment-to-playwright-draft.md` (trạng thái `proposed`, tiếng Việt). Tiêu chí xong 4
(user duyệt) chưa đạt: cần user trả lời các câu hỏi dưới đây trước. Không sửa source/test/migration/contract, không
đọc/ghi `.env*`/token, không commit, không mở tiến trình hay stack nào (không cần dọn).

## CONTEXT_CHECK
- Convention đã đọc: `AGENTS.md` (mục `agents/`, Required checks 4-5, Boundaries), `docs/code-standards.md` (chỉ mục
  trỏ về AGENTS.md), ADR-001, ADR-002, ADR-004, ADR-046, `docs/architecture.md`,
  `docs/architecture-implementation.md`.
- Graph đã đọc: `docs/graphs/vision-agent-loop.md`, `docs/graphs/vision-exploration.md` (phần mô tả),
  `docs/graphs/task-ui-stability.md`. `hgraph brief` (chạy trong auto-at-ui) cho `domain/proposals.py`,
  `runners/ports.py`, `application/proposals.py`, `application/generation.py`, `application/vision_source_renderer.py`,
  `application/vision_handoff.py`, `api/v1/routes/generation.py`: các file proposals/generation/renderer/handoff
  "chưa thuộc graph nào"; chỉ `routes/generation.py` thuộc `vision-exploration`.
- Số liệu nhất quán nhiều phiên: `reports/phase-04/runner-r1.md`, `leader-r1.md`, plan.md bảng r1-r4,
  `benchmark/task_ui/stability.py:23,138-146`.

## Tiêu chí xong đối chiếu

| Tiêu chí | Kết quả | Chỗ trong ADR-047 |
| --- | --- | --- |
| 1. Contract 4 trường | đạt | mục "Contract 4 trường" |
| 1. Business flow (actor, tiền điều kiện, bước, rẽ nhánh, lỗi, hậu điều kiện) | đạt | "Business flow" |
| 1. Data flow (side effect, transaction, redaction giá trị gõ) | đạt | "Data flow" |
| 1. Dùng lại / mới so với proposals, approval, runners | đạt | "Cái gì đã có, cái gì thiếu", "Dùng lại và làm mới" |
| 1. Nhiều phiên nhất quán, xử lý mâu thuẫn | đạt | "Dùng nhiều phiên nhất quán làm bằng chứng" |
| 1. Ranh giới duyệt (RBAC, audit, không tự chạy/thay suite) | đạt | "Ranh giới duyệt" |
| 1. Chia phase code (outcome/owner/qa) + graph | đạt (B0-B8) | "Chia phase đề xuất" |
| 2. Câu hỏi không trả lời được từ source | đạt (9 câu, có phương án + khuyến nghị) | "Câu hỏi mở" + khối dưới |
| 3. file:line cho khẳng định về hệ thống hiện tại | đạt, đã soát lại các dòng không chắc (xem dưới) | toàn văn |
| 4. User duyệt | chưa (chờ user) | — |

Phương án theo từng kết quả redaction (Password, `password=...`) và theo audit route policy: có ba bảng riêng trong
ADR, mỗi kết quả quyết định một dòng thiết kế.

## Phát hiện quan trọng từ source (đã ghi trong ADR, file:line)

1. `application/vision_agent_loop.py:475` — phiên agent chỉ `finish(..., task_assessment=...)`, không sinh handoff;
   handoff chỉ do planner v4 (`infrastructure/persistence/vision_unit_of_work.py:162-170`).
2. `application/vision_handoff.py:16-37` + `workers/playwright/src/vision-operations.ts:586-588,759,909-914` +
   `vision_agent_loop.py:311-315` — bộ dựng handoff là cây theo `parent_operation_id`; ở agent mode operation `explore`
   không vào `ancestry`, nên (SUY TỪ ĐỌC CODE, chưa chạy) mỗi action thành một nhánh rời `navigate -> action`, mất
   các bước trước đó. Cần kiểm chứng ở B0 trên phiên thật (tôi không truy vấn DB vì không cần ghi và để giữ phạm vi
   đọc source).
3. `packages/contracts/src/auto_at/contracts/vision.py:494-496`, `vision_handoff.py:67-68`,
   `vision_source_renderer.py:66-67` — mọi nhánh có `type` bị chặn `input_binding_required`; đăng nhập/tìm kiếm/thêm
   việc không đi qua handoff hiện tại.
4. `packages/contracts/src/auto_at/contracts/generation.py:128-134`, `vision_source_renderer.py:88-93,129-132` —
   assertion hiện chỉ `visible/enabled` của control sắp bấm; chữ kỳ vọng của task (thông báo, tiêu đề, bộ đếm) không có
   chỗ biểu diễn; chữ trang không được lưu (ADR-046 mục 9); `VisualOperation` chỉ có enum `url_change`
   (`contracts/vision.py:370-394`).
5. `application/vision_agent_loop.py:216-223,813` — giá trị gõ chỉ còn độ dài (`text_chars`); tài khoản test nằm trong
   `encrypted_task_intent` có hạn lưu tối đa 60 ngày (`models.py:128-129`, `config.py:98`).
6. `application/generation.py:68-70`, `models.py:507-522`, `docs/adr/002-generated-test-authority.md:17-20` — draft
   mang tài khoản test mâu thuẫn với ADR-002 ("Login and supplied credentials are outside v1 scope"); cần sửa ADR-002
   cho phạm vi dự án FE-của-tôi (quyết định của user, Q1).
7. `contracts/execution.py:14,78-86` + `workers/playwright/src/execute.ts:269-282` — runner không có kênh nhận dữ liệu
   test ngoài source (`extra="forbid"`, env tối thiểu, source cấm `process`): giá trị test hoặc literal trong source,
   hoặc cần đổi contract + worker.
8. `domain/authorization.py:35-55` vs `docs/adr/004-proposed-identity-rbac.md:41-43` — `DECIDE_GENERATION` thuộc
   `contributor` và không có kiểm người gửi khác người duyệt (`application/generation.py:242-364`), ADR-004 nói ngược
   (author không được tự duyệt). Lệch có sẵn, ngoài phạm vi sửa ở đây (Q7).
9. `application/generation.py:115` — `generation.requested` ghi `actor="system"`; `models.py:622-629` — `audit_events`
   không có hash trước/sau như `docs/architecture-implementation.md:203` mô tả. Đường mới phải ghi actor thật, và
   hash gói vết đặt vào `provenance` của draft.
10. `api/v1/routes/generation.py:154-177` — route policy không ghi audit; draft dựa vào cờ `vision_owned_test_target`
    nên audit trail của draft bị khuyết nếu không đổi (Q6).
11. `application/proposals.py`/`models.py:580-584` — `agent_proposals.run_id` là FK bắt buộc; không dùng cho phiên
    Vision chưa có run. Cơ chế duyệt đúng là `generated_test_drafts`/`generated_test_decisions`
    (`models.py:524-549`, `application/generation.py:230-364`); tiền lệ route
    `POST /runs/{id}/revised-draft` (`routes/runs.py:294-330`).
12. Số đo nhiều phiên (r4: 98% nhất quán, phiên bất đồng là phiên sai; r1: sai do thiếu chữ) cho thấy "đa số thắng"
    không an toàn và đồng thuận không chứng minh đúng; ADR đặt quy tắc từ chối thay vì tự giải mâu thuẫn.

Suy luận chưa kiểm chứng (đã gắn nhãn trong ADR): (a) giả định 2 ở mục 2; (b) trace/video Playwright có chứa giá trị gõ
nên `ArtifactPolicy` mặc định (`contracts/execution.py:53-62`) có thể làm lộ giá trị: kiểm ở B0/B5.

## Soát file:line
Đã mở lại dòng thật cho các trích dẫn không chắc và sửa: `vision_agent_loop.py:813` (action lưu `{kind,x,y}`),
`vision_agent_loop.py:432-434` (giải mã intent), `application/vision.py:93` + `models.py:127` (intent_hash),
`routes/runs.py:307` (docstring revised-draft), `agents/prompts/agent_loop.py:69-70` (ref `version:n`),
`execute.ts:239-282`.

## Chỉ mục ADR
`docs/adr/` không có file index (chỉ các file `NNN-*.md`; README.md gốc chỉ nhắc ADR rải rác trong văn bản). Không thêm
dòng chỉ mục nào. Lưu ý đánh số: có hai file `002-*` và không có `043-*` từ trước; 047 là số kế tiếp sau 046.
ADR hiện có viết tiếng Anh; ADR-047 viết tiếng Việt theo yêu cầu của prompt, nếu muốn đồng nhất tiếng Anh thì dịch.

## Graph
- Không tạo hay sửa graph trong phase này (phase chỉ tài liệu). Đề xuất cho giai đoạn code: lập mới
  `docs/graphs/agent-task-draft.md` (gồm file mới + `application/generation.py`, `vision_handoff.py`,
  `vision_source_renderer.py`, `domain/proposals.py`, `application/proposals.py`, `runners/ports.py` vốn chưa thuộc
  graph nào); cập nhật `vision-exploration`, `vision-agent-loop`; đọc thêm `playwright-vision-worker`,
  `vision-dashboard`, `task-ui-stability` theo phase (bảng ở ADR).
- `hgraph check --changed` không chạy (không đổi code).

## Việc cho phiên chính
1. Hỏi user các câu dưới, rồi ghi quyết định vào ADR-047 (mục "Câu hỏi mở") và chuyển trạng thái.
2. Nếu user duyệt: cập nhật plan.md thêm phase B0-B8 (PM lập; bảng ở ADR) và hàng phase 06 trong plan.md (hiện vẫn
   `pending`; file phase vẫn `in_progress`). Tôi không sửa plan.md vì ngoài phạm vi ghi của lượt này.
3. Nếu user chọn giữ nguyên rule redaction hiện tại và Q1-A, nhắc rằng ADR-002 phải được sửa trước B5.

```
NEEDS_USER_INPUT
- question: Q1. Giá trị test (tài khoản đăng nhập) lưu ở đâu để test lặp lại được, khi phiên chỉ giữ độ dài giá trị?
  why_blocking: quyết định có nằm trong source draft hay trong runner/contract hay không; mỗi lựa chọn đổi contract, worker, DB và buộc sửa ADR-002 ("Login and supplied credentials are outside v1 scope")
  options:
    - A. Literal trong playwright_test_source, chỉ cho dự án "FE test của tôi", người duyệt xác nhận tài khoản dùng một lần — đơn giản, lộ giá trị trong DB draft/test case và có thể trong trace/video; cần sửa ADR-002
    - B. Bộ dữ liệu test theo dự án (mã hoá), runner tiêm lúc chạy, source chỉ có tên tham số — an toàn hơn nhưng đổi PlaywrightTestSourceMode (extra=forbid), worker, TS generated; nặng nhất
    - C. Draft để trống chỗ giá trị, người duyệt điền khi duyệt rồi lưu như A — người duyệt thấy rõ giá trị nhưng thêm thao tác sửa draft
  my_recommendation: A cho bản đầu (ADR-046 đã chấp nhận tài khoản dùng một lần nằm trong task), chuyển B sau; vì đã nằm sẵn trong quyết định ADR-046 và chi phí thấp nhất

- question: Q2. Selector của bản nháp lấy từ ref phần tử của agent hay từ locator đã bind/xác minh của worker?
  why_blocking: ref `version:n` chỉ hợp lệ trong một snapshot (prompts/agent_loop.py:69-70) nên không lưu bền; locator của worker bền hơn nhưng bị lọc từ nhạy cảm, nên quyết định này đổi số bước bị chặn
  options:
    - A. Locator đã bind của worker (role/label/test_id/css xác minh) do renderer xác định dựng — bền, an toàn, nhưng ô có nhãn nhạy cảm bị chặn
    - B. Ref của agent ánh xạ sang tên/role tại thời điểm chạy — không bền, mâu thuẫn với nguyên tắc "model không viết selector"
  my_recommendation: A, vì khớp cách renderer hiện có và nguyên tắc selector không do model viết

- question: Q3. Bản nháp dựng từ một phiên hay từ nhiều phiên nhất quán?
  why_blocking: nhiều phiên tăng độ tin cậy nhưng tăng chi phí (25-61 giây, ~2,3 lượt model mỗi phiên) và cần luật khi mâu thuẫn; r4 cho thấy đồng thuận 98% nhưng phiên bất đồng là phiên sai, và đồng thuận 100% vẫn có thể cùng sai
  options:
    - A. Một phiên nguồn + báo cáo nhất quán của các phiên cùng (project, target_url, intent_hash) làm bằng chứng; từ chối nếu đồng thuận dưới ngưỡng cấu hình — rẻ, người duyệt thấy bằng chứng
    - B. Bắt buộc tối thiểu N phiên nhất quán trước khi cho tạo draft — tin cậy hơn, chi phí N lần
    - C. Hợp nhất vết nhiều phiên thành một test — phức tạp, dễ trộn bước khác nhau
  my_recommendation: A với N và ngưỡng là tham số (điểm xuất phát 90% theo stability.py:23), vì người duyệt vẫn là cổng cuối

- question: Q4. Có bỏ/nới quy tắc nhãn nhạy cảm (nhãn tiếng Anh "Password" bị validate_locator_value từ chối ở Python và TS) không?
  why_blocking: giữ thì mọi bước có ô mật khẩu nhãn "Password" bị chặn locator_unavailable; bỏ cho mọi phiên đổi chính sách redaction toàn hệ thống; chỉ nới cho owned test target thì phải đưa ngữ cảnh dự án vào hàm lọc thuần hai phía
  options:
    - A. Giữ — đơn giản, an toàn, test đăng nhập chỉ sinh được với nhãn không nhạy cảm (ví dụ "Mật khẩu")
    - B. Bỏ từ `password` khỏi danh sách *tên* cho mọi phiên, giữ chặn *giá trị* — thông suốt, đổi redaction toàn hệ thống, phải đổi Python + TS + regenerate contract
    - C. Chỉ nới cho owned test target — giữ rule nghiêm nơi khác, phức tạp nhất
  my_recommendation: A cho tới khi có FE thật cần nhãn "Password" (phase 05), vì chưa có bằng chứng cần thiết và đổi policy là việc của user

- question: Q5. Có nới việc từ chối task chứa `password=...` cho dự án owned test target không?
  why_blocking: nếu nới, task mang giá trị có cấu trúc nhưng draft phải đọc nó qua nhánh riêng (SubmitGeneration từ chối chữ bị redact thay đổi) và giá trị chỉ còn tối đa 60 ngày trong encrypted_task_intent; nếu giữ, giá trị phải đến từ Q1
  options:
    - A. Giữ từ chối — viết tài khoản thành câu; không trích giá trị tự động từ chữ tự do
    - B. Nới cho owned test target — giá trị có cấu trúc nhưng thêm đường đọc task và hạn 60 ngày
  my_recommendation: A, vì giữ một luật từ chối duy nhất và Q1 đã cho nguồn giá trị tường minh

- question: Q6. Route policy (PUT /test-generations/projects/{id}/policy) có ghi audit event không?
  why_blocking: draft dựa vào cờ vision_owned_test_target; không có audit thì không chứng minh được ai bật cờ và khi nào, chỉ chụp được giá trị cờ lúc tạo draft
  options:
    - A. Thêm audit event cho route policy (cả trường mới lẫn cũ) — một phase nhỏ cộng thêm, audit trail đầy đủ từ cờ tới verdict
    - B. Không thêm — ADR ghi giới hạn; có thể bù bằng chỉ cho project_admin/tenant_admin yêu cầu draft có submit/type
  my_recommendation: A, vì cờ cho phép đổi dữ liệu trên FE và là điều kiện của cả tính năng

- question: Q7. Ai được duyệt draft có submit form/tài khoản test?
  why_blocking: code hiện cho contributor có cả SUBMIT_GENERATION và DECIDE_GENERATION và không kiểm người gửi khác người duyệt, ADR-004 nói author không được tự duyệt; chọn khác nhau thì đổi RBAC hoặc use case
  options:
    - A. Giữ DECIDE_GENERATION hiện có (contributor tự duyệt được) — không đổi code, mâu thuẫn tinh thần ADR-004
    - B. Bắt người duyệt khác người yêu cầu và có reviewer/project_admin/tenant_admin cho loại draft này — theo ADR-004, thêm một kiểm tra
    - C. Yêu cầu MANAGE_PROJECT — chặt nhất, ít người duyệt được
  my_recommendation: B, vì draft này đổi dữ liệu trên FE và ADR-004 đã chốt "author can never approve"

- question: Q8. Chữ kỳ vọng trong assertion (thông báo, tiêu đề, bộ đếm) lấy từ đâu và rộng đến đâu?
  why_blocking: không có nguồn chữ đã kiểm chứng thì test chỉ kiểm visible/enabled và có thể pass dù tính năng hỏng; chữ model viết chưa kiểm chứng bằng máy
  options:
    - A. Controller đối chiếu trích dẫn trong check `met` với chữ trang/tên control đã thấy trong phiên, chỉ giữ cái khớp — kiểm chứng được, cần đổi vision_agent_loop.py
    - B. Chỉ visible/enabled ở bản đầu — không đổi agent loop, test yếu, không đạt mục tiêu "verdict thật cho task"
    - C. Model đề xuất chữ, người duyệt kiểm — chạm nguyên tắc selector/giá trị không do model viết
  my_recommendation: A, vì là cách duy nhất cho kết quả task kiểm được bằng máy mà vẫn không để model tự đặt chữ

- question: Q9. Phiên `not_achieved` có sinh draft "kỳ vọng fail" để ghim lỗi sản phẩm không (ví dụ /broken)?
  why_blocking: nếu có, cần ngữ nghĩa test expected-fail và verdict đảo chiều; nếu không, not_achieved chỉ hiển thị để điều tra
  options:
    - A. Không sinh draft ở bản đầu — đơn giản, giữ verdict nguyên nghĩa
    - B. Sinh draft kiểm hành vi đúng và kỳ vọng fail cho tới khi sửa lỗi — cần quy ước xử lý fail đã biết
  my_recommendation: A, vì mục tiêu hiện tại là test task thành công ổn định và B cần quy ước mới ngoài phạm vi
```

## Cách đã làm (tóm tắt)
Đọc nguyên văn các ADR/convention, đọc source cho từng khẳng định, dùng `hgraph brief` cho vùng proposals/generation/
runners, đối chiếu số đo phase 04. Viết ADR-047 một lần, rồi soát lại các dòng trích dẫn không chắc bằng grep. Không
mở stack, không truy vấn DB.
