# Phase 5 — test cases (QA r1)

Môi trường: dashboard container 3000 (đã rebuild 21:04 local), control-plane 7000, fixture `Task UI fixture`. Trình duyệt: agent-browser, header `X-Tenant-Id: demo-tenant`, `/auth/me` được mock trong trình duyệt (dashboard đòi session đăng nhập, local chỉ có header auth). Harness 3108 là của plan checklist (mock API checklist), không dùng được cho trang vision, nên mọi ảnh lấy từ stack thật. Trang: `/agent?vision=<id>`, mục "Technical details".

| ID | Nhóm | Bước | Mong đợi | Thực tế | KQ |
|---|---|---|---|---|---|
| TC-01 | Happy | Phiên thành công `6c4de8bb…` | Không có dòng lý do hỏng; `Agent step` có nhãn; `operation.completed` có "Took 1.4s" | Đúng: không dòng đỏ; "Agent step"; "Took 1.4s" x2 (`timeline-success.png`) | PASS |
| TC-02 | Happy | Phiên lỗi `cd3fde4a…` (unavailable, `exploration_coverage_incomplete`) | Dòng lý do ở đầu timeline | Notice đỏ "Partial exploration: …" trên cùng, trước vùng log (`timeline-failed.png`) | PASS |
| TC-03 | Hồi quy | Phiên cũ `0013dff4…` (có `operation.prepared/executing`, `locator.verified`) | Dựng được, nhãn stage cũ còn, không lỗi | Đủ dòng "Browser action prepared", "Performing browser action", "Locator verified", "Agent step"; không thời lượng ở dòng cũ (`timeline-old-session.png`) | PASS |
| TC-04 | Đang chạy | Phiên mới `88433c62…` đang chạy | Timeline cập nhật, không dòng lý do hỏng | "Live updates connected", dòng tăng dần, không Notice đỏ (`timeline-running.png`) | PASS |
| TC-05 | Đường lỗi | Phiên huỷ `653fdb83…` (DB mô phỏng, từ QA phase 4) | Dòng lý do ở đầu; thao tác không biến mất | Notice đỏ "Exploration stopped because its policy…"; bảng thao tác 1 thao tác "Open page Performed" (`timeline-cancelled.png`) | PASS (mô phỏng) |
| TC-06 | Biên | Chiều rộng 400 px, phiên lỗi và huỷ | Dòng lý do không tràn | scrollWidth trang 400 = innerWidth 400; Notice 271/271 px, right=338 (`m400-failed.png`, `m400-cancelled.png`). Chưa xem ảnh bằng mắt, chỉ đo | PASS |
| TC-07 | Gom làm mới | Phiên đang chạy, đếm request 59 s | Tối đa 1 lượt làm mới/giây, lượt cuối có mặt | 21 sự kiện (DB) → 8-9 lượt result/trace/locators; cuối phiên có lượt actions/trajectory/consistency, phiên hiện `completed`, không kẹt "đang chạy" | PASS |
| TC-08 | Đo | Tổng request 59 s | So 60-110/phút trước sửa | 54 request đã hoàn tất = ~55/phút; 29 request trong 25 s đầu (~70/phút). Không có số "trước sửa" đo lại: KHÔNG ĐO baseline, không kết luận được "giảm" ngoài so với ước tính 60-110 | THÔNG TIN |
| TC-09 | Hồi quy | Cùng một frame không tải hai lần | 1 request/frame/phiên | Tải mới phiên đã xong: 1 request (5/5 lần). Phiên đang chạy: frame `d3746d4b` 2 request (14:10:25, :28), `4f65588e` 4 request (14:10:35.688, :35.707, :38.787, :46.006) theo log control-plane. Phiên huỷ và một lần tải khác: 2 request cách 4-13 ms | FAIL |
| TC-10 | Hồi quy | Trang v4 dựng hai timeline/hai SSE? | Một | 1 section "Advisory session progress"; đúng 1 EventSource `activities/stream` | PASS |
| TC-11 | Hồi quy | Fallback `after` | Lời gọi `activities?after=<ISO>` | Có `activities?after=2026-12-13T14:09:58.783Z` khi tải lại cuối phiên (đã xong 14:10:43 nên giá trị là occurred_at mới nhất trừ 10 s theo thiết kế) | PASS |
| TC-12 | Nhãn polling | `activity-timeline-model` `live=false` | Không "polling" | Unit test pass (xem dưới); trang runs không mở ở QA | PASS (unit) |
| TC-13 | Unit | `node --experimental-strip-types --test` trong apps/dashboard | 0 fail | 247 pass / 0 fail | PASS |
| TC-14 | Static | `tsc --noEmit` | exit 0 | exit 0 | PASS |

Lint: không chạy lại (dev báo eslint exit 0). Phiên có `origin.observed` dạng `origins`: không có trên fixture, chỉ unit test.
