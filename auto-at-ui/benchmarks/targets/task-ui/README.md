# task-ui fixture

Deterministic local web UI for testing the `agent_loop` task-testing engine (ADR-046). It replaces the
live third-party site as a test target: no animations, timers, randomness or external requests.
Dependency-free Node server, plain server-rendered HTML with a little inline JavaScript.

Run: `node server.mjs` (port `7300`, override with `PORT=...`). In compose it is the `task-target`
service from `docker-compose.agent-loop.yml`, reachable as `http://task-target:7300`.

State lives in the server process. `POST /__reset` restores the initial state (todos, login sessions).

## Pages (all linked from the nav bar)

| Path | What it has |
|---|---|
| `/` | Heading and a "Mở hộp thoại giới thiệu" button that opens a modal dialog (`role="dialog"`) with a "Đóng hộp thoại" button |
| `/login` | Username and password form. Valid -> redirect to `/dashboard` ("Xin chào, demo", "Đăng xuất" button). Wrong -> "Sai tên đăng nhập hoặc mật khẩu". Empty -> "Vui lòng nhập tên đăng nhập và mật khẩu" |
| `/dashboard` | Needs the login cookie, otherwise redirects to `/login` |
| `/todos` | Add form ("Thêm"), items with a "hoàn thành" checkbox and "Xoá" button, counter such as "2 việc, 1 đã xong". Seeded with "Học bài" (open) and "Đi chợ" (done) |
| `/tabs` | Three tabs (Tổng quan, Chi tiết, Cài đặt) with `role="tablist"/"tab"/"tabpanel"` and `aria-selected` |
| `/search` | Text input plus "Tìm" button over 8 seeded products; live filtering while typing; empty state "Không tìm thấy sản phẩm" |
| `/broken` | Intentionally defective page, see below |

## Test account

`demo` / `Demo1234`. It is a public fixture credential, not a secret.

## Intentional defects (`/broken`)

Do not fix these. They give negative tasks a known ground truth (`expected_status: not_achieved`).

1. "Lưu thay đổi" does nothing: no message, no navigation, no state change.
2. The "Đếm" button never changes the displayed number ("Số lần đếm: 0").

## Notes for agent tasks

Forms use ordinary `POST` plus `303` redirects. Controls are real `<button>`/`<input>`/`<label for>`
elements, so the agent finds them by accessible role and name. On a project that is not marked
`vision_owned_test_target`, the engine's safety rules block submit-type buttons and names such as
"Xoá" and "Đăng xuất"; run `scripts/run_task_stability.py prepare` first.

## Checklist pages (checklist-upload plan, phase 5)

Two extra pages, not linked from the nav bar, for the checklist spec renderer. The only timers in the fixture live here.

| Path | What it has |
|---|---|
| `/checklist` | Correct page: logo (`img alt="Logo Cửa hàng"` in a link, `cursor: pointer`), menu (Sản phẩm, Khuyến mãi, Liên hệ) with a hover style, App Store / Google Play links with ids `btn-ios` / `btn-android` and `target="_blank"`, a Fanpage link with `target="_blank"`, two links named "Xem thêm" (a row that matches 2), `<title>` and `description` meta, and a button "Ưu đãi hôm nay" added by a 500 ms timer |
| `/checklist-broken` | Same page with intentional defects: the logo cursor is `default`, the Fanpage link has no `target`, the Google Play id is `btn-andriod`, the menu item Khuyến mãi is missing, the menu links have no hover style, the title is "Checklist lỗi - Cửa hàng mẫu" |

`checklist-oracle.json` lists one `RowPlan` per row with the defect it exposes and the expected result per page and viewport
(`pass`, `fail`, `error`, `na`; hover on mobile is `na`). Rows marked `control` (two matches, absent element) are `error`
on both pages by design. Do not "fix" the broken page; change a page and the oracle together. `tests/test_checklist_fixture.py`
checks the oracle and the served HTML.

### Dynamic areas (phase 10, oracle rows 16 to 20)

Both checklist pages also have a carousel and a list loaded from a fake API (`GET /api/checklist/items`, three items).
They add the only `setInterval` of the fixture; the pages above are otherwise unchanged and rows 1 to 15 keep their results.

| Area | `/checklist` | `/checklist-broken` |
|---|---|---|
| Carousel `Banner khuyến mãi` (region, 3 slides) | the slide changes every 3 s and the timer stops while the pointer is over it | the timer is never started: the slide stays put |
| List `Danh sách sản phẩm` | the status line says "Đang tải danh sách..." while loading, "Chưa có sản phẩm" for `[]`, "Không tải được danh sách" on an error | the status line stays empty in all three cases |

Row 20 uses a URL pattern that matches no request: `error` on both pages (control row).
