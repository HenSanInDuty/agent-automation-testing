---
phase: 10
title: "Check động: carousel, giả lập mạng"
status: completed
priority: P3
owner: be-developer
qa: required
dependencies: [5, 6]
---
## Mục tiêu
Thêm renderer cho hai loại check còn lại của catalog: `carousel_autoplay` (slide tự chuyển sau N giây, hover thì dừng)
và `network_state` (trang hiển thị gì khi API đang tải, trả `[]`, hoặc lỗi). Phủ khoảng 18 dòng của sheet Home. Trước
phase này các dòng đó đã chạy được hết luồng dưới dạng `manual` (`kind_not_supported`), nên phase này cắt được.

## Database Impact
Không đụng. `checklist_rows.resolve` có thêm khoá `requests` (danh sách URL API quan sát được) cho dòng `network_state`.

## File liên quan
Tạo:
- `apps/control-plane/application/checklist_checks_dynamic.py`
- `tests/test_checklist_checks_dynamic.py`
Sửa (chỉ thêm, theo ngoại lệ trong `plan.md`):
- `apps/control-plane/application/checklist_renderer.py` — đúng một dòng đăng ký hai loại vào `CHECK_RENDERERS`.
- `benchmarks/targets/task-ui/` — thêm vùng mới vào `/checklist` (carousel tự chuyển 3 giây; một danh sách tải từ API
  giả) và vào `/checklist-broken` (carousel đứng yên; danh sách rỗng không có thông báo); thêm dòng mới vào
  `checklist-oracle.json`. Không sửa vùng và dòng oracle do phase 5 tạo.
- `packages/contracts/fixtures/checklist-specs/` — thêm mẫu của hai loại mới (bằng lệnh cập nhật kho của phase 5).

Mở rộng phạm vi (user duyệt 2026-11-30, xem `plan.md` dòng "Hook renderer cho check động"):
- `apps/control-plane/application/checklist_renderer.py` — thêm hook tuỳ chọn `resolve` / `pre_assert` / `timeout_extra_ms` cho `CheckRenderer` và nhánh tương ứng trong `render_test` (mặc định None), cộng dòng đăng ký.
- `apps/control-plane/application/checklist_resolve.py` — `_entry` pass-through khoá `requests`.
- `packages/contracts/src/auto_at/contracts/checklist_analysis.py` — thêm `network_state` vào `PAGE_LEVEL_KINDS` (F1 của QA, user duyệt 2026-11-30).
- `tests/test_checklist_renderer.py`, `tests/test_checklist_resolve.py`, `tests/test_checklist_execution.py`, `tests/test_checklist_runs_routes.py`, `tests/test_checklist_phase5_qa.py` — chỉ đổi giả định "carousel chưa có renderer".

## Luồng dữ liệu của phase này
`network_state`:
- Resolve: đoạn mã ghi lại URL (bỏ query) của các request `xhr` / `fetch` cùng origin khi tải trang, đính kèm → control
  plane ghi `resolve.requests` và `count = 1` khi có ít nhất một request (không thì `count = 0`). Người lập kế hoạch
  chọn một URL làm `params.url_pattern`, chọn `params.state` ∈ `loading` / `empty` / `error`, và `params.expect_text`.
- Chấm điểm: `page.route(pattern, …)`: `empty` → `fulfill` JSON `[]`; `error` → `fulfill` status 500; `loading` → giữ
  request, assert, rồi `fulfill`; request khác → `route.fallback()`. Sau khi tải, nếu mẫu không khớp request nào →
  `AUTOAT_TARGET_UNRESOLVED` (`error`). Assert chữ mong đợi hiện ra.
- Dòng thiếu `url_pattern`: resolve trả `count = 0` nên cổng duyệt của phase 6 chặn cho tới khi điền hoặc chuyển `manual`.

`carousel_autoplay`:
- Resolve: tìm vùng carousel theo `TargetRef`, ghi số slide và chỉ số slide đang hiện.
- Chấm điểm: đọc slide đang hiện sau khi phần tử ổn định → `page.waitForTimeout(params.interval_ms + 1500)` → assert
  slide đã đổi; khi `params.pause_on_hover` là true: `hover()` → chờ cùng khoảng → assert slide không đổi. Dùng thời
  gian thật; không cài `page.clock` vì thư viện carousel có thể dùng animation CSS.
- Trọng số thời gian khai báo cho hàm chia lô: `2 × (interval_ms + 1500)`.

## Convention áp dụng
Như phase 5: spec xác định, giá trị chỉ qua `literal`, không `route.continue`, có `AUTOAT_ASSERT` và `AUTOAT_ASSERTED`.
Giả lập mạng không gửi gì tới server (`fulfill` trả tại trình duyệt), nhưng trang vẫn được tải thật.

## Graph liên quan
Đọc trước: `hgraph brief apps/control-plane/application/checklist_renderer.py`. Sau phase: `hgraph check --changed`.

## Các bước thực hiện
1. Mở rộng fixture và oracle; build lại image `task-target`.
2. Hai renderer (đoạn resolve và đoạn chấm điểm), trọng số thời gian; dòng đăng ký; cập nhật kho spec mẫu.
3. Trên stack: chạy lại **toàn bộ** oracle (dòng của phase 5 và dòng mới), hai trang, hai viewport.
4. Test, `ruff`.

Nếu contract phase 3 chưa nhận khoá `params` của hai loại này, hoặc hàm chia lô phase 5 không nhận trọng số: trả
`ESCALATE`, không sửa file của phase đó ngoài dòng đăng ký.

## Unit test phải viết
- Spec của hai loại qua `validate_playwright_test_source`; có trong kho mẫu và qua `checklist-spec-corpus.spec.ts`;
  `url_pattern` chứa `.net` được thoát đúng.
- Lô chứa test carousel: tổng trọng số không vượt ngưỡng của phase 5.
- Đầu ra của tám loại check cũ không đổi (test so kho mẫu vẫn xanh).
- Trên stack, theo oracle: carousel đúng → `pass`, đứng yên → `fail`; danh sách rỗng có thông báo → `pass`, không thông
  báo → `fail`; mẫu URL không khớp request nào → `error`; mọi dòng oracle của phase 5 giữ nguyên kết quả.

## Tiêu chí xong (checklist)
- [ ] Hai loại check khớp oracle trên fixture ở cả hai viewport.
- [ ] Mọi dòng oracle của phase 5 giữ nguyên kết quả sau khi sửa fixture.
- [ ] Lô có test carousel dưới 60 giây trong trường hợp xấu nhất.
- [ ] `ruff` không thêm lỗi; test của phase xanh.

## Rủi ro & tín hiệu nhận biết hỏng
- Trang gọi API khác origin (origin guard chặn sẵn): kết quả `error`; ghi lại origin để user quyết có đưa vào allowlist.
- Trang render phía server (không có request API khi tải): `resolve.requests` rỗng → dòng phải là `manual`.
- Test carousel chập chờn: kết quả `fail` dao động giữa hai lần chạy là tín hiệu; không thêm retry (flaky bị coi là `error`).
