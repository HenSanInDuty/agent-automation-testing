---
title: "Quét trang trước khi đọc checklist"
status: completed
created: 2026-12-23
slug: checklist-scan-first
auto_continue: false
progress_url: "https://claude.ai/artifact/BaVRRfuh2akMnC7LfaECg5"  # slug 55a87236-fea4-4437-806b-0fa12b0bfcfe
---

# Quét trang trước khi đọc checklist

Trang phạm vi và luồng đã duyệt (2026-12-23): `impact.html` trong thư mục này, bản xem được ở https://claude.ai/artifact/3CEpyp2qF33uvf9HKP7PMG

Khảo sát gốc, có `file:dòng` cho mọi khẳng định về hiện trạng: `reports/survey/be-developer.md`, `reports/survey/fe-developer.md`, `reports/survey/contract.md`. Developer đọc báo cáo của vai mình trước khi làm.

## Hợp đồng

**Kết quả.** Một lần quét chỉ đọc khi lập kế hoạch tạo ra bản đồ trang (phần tử và request). Claude gắn từng dòng checklist vào mã phần tử. Dòng đã gắn được coi là đã tìm và có ảnh cắt cho người duyệt. Request đã ghi dùng cho dòng về mạng và bốn loại kiểm tra mới.

**Ràng buộc.**
- Quét = lần tải đầu của trang đích ở desktop (1280×720) và mobile (390×844), không bấm, không rê chuột.
- Gửi Claude chỉ địa chỉ, trạng thái, tên trường JSON. Giá trị JSON không rời worker.
- Chỉ quét site trong danh sách được phép; tắt được bằng setting `checklist_page_grounding` và bằng `read_page: false` của từng lần lập kế hoạch.
- Checklist cũ và dòng tự tả tay vẫn chạy theo đường cũ.
- Quét hỏng hoặc quá giờ thì vẫn lập kế hoạch như hiện nay (D20, D21).
- Giữ nguyên `TestExecutionRequest` và `TestExecutionResult`. Không sửa mã nguồn worker Playwright. Không thêm thư viện.

**Không làm.** Dòng so thiết kế; dòng cần đăng nhập; thứ chỉ hiện sau khi bấm; quét nhiều trang; đổi cách chấm đạt hay không đạt lúc chạy; rê chuột lúc quét; kiểm link hỏng cho mọi link trên trang; gắn phần tử không có tên (ba mục cuối user đã duyệt cắt ngày 2026-12-23).

**Tiêu chí nghiệm thu.**

| # | Tiêu chí | Phase kiểm |
|---|---|---|
| 1 | Mỗi lần gọi `POST .../analysis` có `read_page: true` tạo đúng một run quét (lập lại tạo đúng một run mới). Mỗi phần tử trong bản đồ có đủ mã, loại, tên, vùng, hiện hay ẩn và duy nhất hay không theo từng khung, có chọn được không, ảnh cắt theo từng khung. Trên trang `/scan` của fixture: hai link trùng tên ở `nav` và `footer` có hai mã khác nhau, mỗi mã khớp đúng một; hai nút trùng tên trong `main` không duy nhất; nút không tên không chọn được | 04 |
| 2 | Mã không có trong bản đồ (từ Claude hoặc từ người sửa dòng) không bao giờ thành target. Dòng của Claude bị hạ làm tay với lý do `target_missing`, không có trong spec nào và không đếm vào `unresolved_rows`. Lần lưu của người sửa mang mã lạ bị từ chối như một target thiếu, theo luật lưu hiện có | 03, 05 |
| 3 | Dòng check đã gắn sinh spec bằng đúng chuỗi locator của bản đồ; chạy thật trên fixture có ca đạt và ca không đạt | 05 |
| 4 | Checklist có bản đồ mà sau khi điền kết quả tìm từ bản đồ, `unresolved_rows` rỗng (xem "Dòng nào được coi là đã tìm") đi từ `analyzing` sang `resolved` với 0 run tìm phần tử và `resolved_plan_hash` bằng hash hiện tại. Còn một dòng tự tả tay, hoặc một dòng `network_state` không có request khớp, thì ở `analyzed`. Checklist không có bản đồ không bao giờ tự sang `resolved` | 05 |
| 5 | Bảng duyệt hiện ảnh cắt; bộ lọc "Needs a look" hiện đúng tập dòng chưa gắn và chưa chắc, số dòng khớp số trên thẻ; ở 1280 px và 390 px với 150 dòng có ảnh, `scrollWidth` của trang không vượt bề rộng khung nhìn; mọi ảnh có `alt`, ảnh lỗi thay bằng tên phần tử | 08 |
| 6 | Fixture đặt giá trị đánh dấu trong thân JSON (ở trường không hiện trên trang), trong một thân phản hồi không phải JSON hợp lệ, trong query của request, trong cookie và trong query của một `href`. Giá trị đó không có trong: (1) ghi chú và thông báo lỗi của run quét; (2) artifact của run quét đạt, vốn chỉ gồm ảnh cắt và bản trùng của chúng (không trace, video, ảnh toàn trang); run quét hỏng giữ trace và video trong kho như mọi run hỏng hiện nay, và không bao giờ là nguồn cho bản đồ, ghi chú, lý do quét hay dữ liệu gửi Claude (sửa sau phase 01, user duyệt 2026-12-25); (3) `page_map` đã lưu và JSON của route `page-map`; (4) các byte gửi Claude; (5) DOM của dashboard khi mở với bản đồ đó; (6) thông báo của `api_text_match` khi không đạt | 04, 05, 06, 09 |
| 7 | `request_ok`, `image_loaded`, `link_ok`, `api_text_match` mỗi loại có ca đạt và ca không đạt chạy thật trên fixture | 06 |
| 8 | Checklist không có bản đồ chạy như trước: kế hoạch đã lưu cho cùng `plan_hash`; thẻ, nút tìm phần tử, duyệt, chạy cho cùng kết quả | 03, 05, 07, 10 |
| 9 | Quét hỏng hoặc quá giờ thì không có bản đồ cho khung nào, vẫn lập kế hoạch được và mọi dòng đi đường cũ. Khi run quét đạt mà một khung tự ghi là không quét được (trang tải được nhưng không có gì để quét), dòng chạy ở cả hai khung đi đường cũ và dòng chỉ chạy ở khung còn lại vẫn gắn được (sửa sau phase 01, user duyệt 2026-12-25: quá giờ làm mất cả hai khung) | 04, 05 |
| 10 | Với ba biến thể của trang sau khi quét (tên bị nhân đôi, phần tử biến mất, phần tử bị ẩn), spec `score` của dòng đã gắn không bao giờ cho `pass`; hai biến thể đầu cho `target_unresolved` | 05 |
| 11 | Đo một lần trên `437f7a10`, chỉ sau khi user đồng ý ở phase 10. `measure.md` ghi số thật cạnh mốc D21 (54 dòng check, 49 dòng có mọi phần tử khớp đúng một theo ước lượng, 21 dòng dưới 0,6). Mốc mong đợi: ít nhất 40 dòng check được coi là đã tìm ngay sau lập kế hoạch và không quá 21 dòng dưới 0,6. Không đạt mốc thì báo cáo ghi nguyên nhân, không chặn phase 10. User chưa đồng ý thì ghi "chờ user"; đây là tiêu chí duy nhất được phép ở trạng thái đó. **Đã đo 2026-12-25 (user đồng ý): 34 trên 59 dòng check đã tìm, 29 dòng dưới 0,6; không đạt cả hai mốc, nguyên nhân ở `reports/phase-10/measure.md`. User giữ luật "duy nhất ở mọi khung" và chọn nới ngân sách chụp ở desktop** | 10 |

**Dòng nào được coi là đã tìm.** Không có khái niệm mới: dùng đúng cổng duyệt sẵn có `unresolved_rows` (`checklist_execution.py:243-268`). Sau khi lập kế hoạch, nền tảng điền tài liệu resolve từ bản đồ cho các dòng sau, rồi checklist tự sang `resolved` khi và chỉ khi có bản đồ và `unresolved_rows` rỗng.

| Loại dòng check | Tài liệu resolve từ bản đồ |
|---|---|
| Có target, mọi target mang mã có trong bản đồ, `TargetRef` đã lưu bằng `TargetRef` của bản đồ, khớp đúng một ở mọi khung sẽ chạy | `count: 1`, tên, thẻ, ảnh cắt |
| Mức trang (`PAGE_LEVEL_KINDS`, kể cả `request_ok`) | `count: 1` với tiêu đề trang ghi lúc quét, cùng hình dạng mà run tìm phần tử ghi cho loại mức trang |
| `network_state` có `url_pattern` khớp ít nhất một request trong bản đồ | `count: 1` kèm danh sách request khớp (như `_network_resolve` hiện nay: 1 khi có, bất kể mấy request) |
| `network_state` không có request khớp; dòng tự tả tay; target lệch khỏi bản đồ; phần tử không duy nhất ở một khung sẽ chạy; khung đó quét hỏng | không điền; dòng đi qua run tìm phần tử như hiện nay |
| Loại mà cổng duyệt vốn miễn (`attribute_literal` theo `literal_id`, loại chưa có bộ sinh spec) | không điền và không chặn, đúng như cổng hiện nay |

## Phase

| # | Tên | Trạng thái | Phụ thuộc | Ai làm | QA |
|---|---|---|---|---|---|
| 01 | Đo thử trên fixture | completed | không | be-developer | skip |
| 02 | Mockup màn hình | completed | không | fe-developer | skip (user duyệt) |
| 03 | Hợp đồng v7 và bản đồ thuần | completed | 01 | be-developer | required |
| 04 | Quét trang và lưu bản đồ | completed | 01, 03 | be-developer | required |
| 05 | Lập kế hoạch theo bản đồ | completed | 03, 04 | be-developer | required |
| 06 | Bốn kiểm tra mới | completed | 03 | be-developer | required |
| 07 | Dashboard: quét trong hộp lập kế hoạch | completed | 02, 03 | fe-developer | required |
| 08 | Dashboard: ảnh cắt và bộ chọn phần tử | completed | 05, 07 | fe-developer | required |
| 09 | Dashboard: request, kiểm tra mới, hộp duyệt | completed | 06, 08 | fe-developer | required |
| 10 | Hợp nhất và đo | completed 2026-12-25 (leader PASS, QA PASS; tiêu chí 11 đo 2026-12-25, không đạt mốc; lỗi outbox evidence.py:54 đã sửa 2026-12-25) | 04 đến 09 | be-developer | required |

Phase 02 và 10 cần user (`afk: manual`): phase 02 chờ user duyệt mockup, phase 10 dừng hỏi user trước khi đo trên mongchiton.vn.

Plan đã được leader và QA soi (`reports/plan-review/leader.md`, `reports/plan-review/qa.md`); các điểm phải sửa của hai báo cáo đã được đưa vào plan và các file phase.

## Quyết định đã chốt (user duyệt cùng trang phạm vi)

1. Đổi mã thành locator ngay sau khi Claude trả lời, trước `harden`; kế hoạch lưu như hiện nay nên `plan_hash` và `plan_snapshot` không đổi cách tính. Mã giữ trong `TargetRef.element` làm nguồn gốc.
2. Bản đồ nằm ở cột mới `checklists.page_map` (JSONB). Ảnh cắt đi đường artifact sẵn có, đọc qua `GET /api/v1/runs/{run_id}/artifacts/{artifact_id}`.
3. Checklist có bản đồ tự sang `resolved` khi `unresolved_rows` rỗng sau khi điền kết quả tìm từ bản đồ (bảng "Dòng nào được coi là đã tìm"). Dòng mức trang tính là đã tìm vì lần quét đã tải trang; quyết định này do phiên lập plan chốt sau khi leader soi, theo đúng mục tiêu user đã duyệt, và được báo lại cho user. Không có run tìm phần tử nào tự chạy (D3 của ADR-049 vẫn đúng); việc này được ghi thành D22 ở phase 10.
4. Người sửa chọn phần tử khác trong bản đồ rồi lưu thì không phải tìm lại. Tự tả bằng chữ thì dòng đó đi đường cũ.
5. Bỏ ô tự tìm sau khi lập kế hoạch và phần nhớ trong `sessionStorage`. Nút tìm chỉ hiện khi còn dòng tự tả tay hoặc với checklist cũ.
6. Một ô quét duy nhất, dùng lại cờ `read_page`. Không có nút quét lại riêng; "Plan again" quét lại.
7. Phần tử chỉ có ở một khung: giữ luật hiện nay (khung thiếu tính là không tìm thấy, người duyệt quyết).
8. Tác giả và người duyệt đều thấy ảnh cắt; người duyệt vẫn bị khoá sửa (D16).
9. Thanh sáu bước giữ nguyên; mockup ở phase 02 quyết có gộp bước không.
10. Ảnh giữ 30 ngày, tối đa 120 ảnh mỗi khung, chờ quét tối đa 150 giây. Sau phase 01 (user chọn 2026-12-25): giữ 120 ảnh, vòng chụp tự dừng khi test chạy quá 18 giây, phần tử còn lại không có ảnh; `test.setTimeout` 26 giây. Sau lần đo tiêu chí 11 (user chọn 2026-12-25): khung desktop được 26 giây và `test.setTimeout` 34 giây, khung mobile giữ 18 và 26 giây. Đo Bước 0 phase 04 (2026-12-25, run `/scan-heavy` 120 ảnh mỗi khung qua `POST /api/v1/runs` của stack local): 485 hàng `artifacts`, 0 `artifact.promotion_failed`; worker xong sau 31,4 giây, đưa lên kho và ghi kết quả thêm 6,2 giây; cả lượt dispatch 37,8 giây trên lease 60 giây (còn dư 37%, ngưỡng 30%) nên **giữ 120, không phải hạ mức** (chi tiết `reports/phase-04/be-developer-r1.md`).
11. Một route mới `GET /api/v1/checklists/{id}/page-map`; không trả locator, không có giá trị JSON.
12. Tên loại kiểm tra mới: `request_ok`, `image_loaded`, `link_ok`, `api_text_match`. `link_ok` chỉ mở link của chính dòng đó bằng `page.goto`, chỉ với site được phép; link ra site khác kết thúc bằng đường lỗi sẵn có với lý do trong thông báo, không thêm mã kết quả mới.
13. Bản đồ ghi thêm vài dữ kiện xem trước của phần tử (kiểu con trỏ lúc nghỉ, có mở tab mới không, host và đường dẫn của link đã bỏ query). Chúng chỉ hiện ở mục "Technical details" của bảng sửa dòng, không bao giờ là kết quả đạt hay không đạt.
14. Bản đồ không có trần theo byte; trần là 200 phần tử, 40 request, 60 tên trường mỗi request, và ngân sách thời gian của spec. Bị cắt thì đặt cờ `truncated`.

## Đã chuẩn bị cho AFK

Ngày 2026-12-25, user nói "chạy afk cho xong plan luôn đi, không cần hỏi tôi". Phiên chuẩn bị đã làm và chốt các điều sau.

- **Không commit.** Cây làm việc có thay đổi chưa commit của phase 01, user chưa yêu cầu commit: lượt AFK để mọi thay đổi trên cây.
- **`hgraph check --changed` báo `uncovered-changed` cho file đã theo dõi mà chưa commit** dù file đã thuộc graph: đây là dương tính giả đã biết (leader xác nhận ở phase 01). Tiêu chí graph của mỗi phase trong lượt này là: `hgraph check` (toàn bộ) thoát 0, và mỗi file sản phẩm mới hoặc sửa có mặt trong `hgraph which <file>`. File mới vẫn phải `hgraph add`.
- **Fixture trong stack đã có trang mới.** Image `task-target` build lại và container `auto-at-ui-task-target-1` tạo lại ngày 2026-12-25; `http://task-target:7300/scan-heavy` trả 200 từ trong mạng của stack. Sau này sửa `server.mjs` thì build lại riêng image đó (`docker compose ... build task-target` rồi `up -d --no-deps task-target`).
- **Postgres cho pytest trên host đang chạy:** container `agent-task-fixture-postgres`, cổng `127.0.0.1:55437`. Không chạy thì bật lại bằng lệnh trong mục Luật chung.
- **Các image `control-plane`, `job-worker`, `claude-bridge`, `dashboard`, `playwright-worker` đang là bản v6 và phải giữ nguyên cho tới bước 1 của phase 10** (ghi mốc hồi quy). Phase 03 đến 09 không build lại, không khởi động lại các container đó.
- **Phase 02 không chờ user duyệt mockup; phase 10 không chạy phần mongchiton.vn.** Chi tiết ở mục "Chạy không người trực" đầu hai file phase đó.
- **Production vẫn cấm:** không request nào tới mongchiton.vn, không mở trang checklist trên `localhost:3000`, không đụng container hay tiến trình của `makemoney` và `lore-admin`, không `docker system prune` hay `docker volume prune`.
- **Quyết định user đã chốt sau phase 01:** giữ 120 ảnh mỗi khung kèm ngân sách vòng chụp 18 giây (quyết định 10); tiêu chí 6 và 9 đã viết lại.
- **Một việc nặng một lúc** (build, pytest, Chromium): RAM máy hẹp, việc chạy song song bị hệ điều hành giết.

## Một chỗ lệch luật mỗi file một phase

Phía backend mỗi file sản phẩm thuộc đúng một phase. Phía dashboard các file sau bị nhiều phase chạm vì repo để mọi chữ giao diện trong một file và mọi test giao diện trong một spec: `checklist-words.ts`, `checklist-review-model.ts`, `workers/playwright/src/checklist-dashboard.spec.ts`, `workers/playwright/src/fixtures/checklist-api-mock.ts`, `checklists/_components/row-sheet.tsx`, và ở mức nhẹ hơn `checklist-types.ts` (07: kiểu của bản đồ; 09: kiểu trường cài đặt) cùng `checklist-scan-model.ts` (07 tạo, 08 và 09 mở rộng). Các phase 07 đến 09 chạy lần lượt và mỗi file phase ghi rõ phần được sửa trong các file đó. Test Python chỉ đổi literal version ở phase 03 không tính là sở hữu.

## Luật chung cho mọi phase

- **Trang thật.** mongchiton.vn là production. Không phase nào mở, quét hay chạy gì trên đó trừ bước cuối của phase 10 sau khi user đồng ý lúc đó. Mọi đo và test dùng fixture `benchmarks/targets/task-ui`.
- **Không mở trang checklist trên `localhost:3000`** (GET `/resolve` và `/results` có ghi, checklist local trỏ vào production). Màn hình checklist chỉ xem qua harness: `next dev` riêng ở cổng 3108 với `CONTROL_PLANE_INTERNAL_URL=http://127.0.0.1:9` và API giả (`workers/playwright/src/fixtures/checklist-api-mock.ts`).
- **Máy dùng chung và ít RAM.** Mỗi lúc một việc nặng (build, pytest, Playwright). Không `docker system prune`, không `docker volume prune`, không giết tiến trình theo tên. `localhost:1000` là app thật của user, không đụng.
- **Python.** Chạy qua `uv`. `uv run ruff check .` được; không chạy `ruff format`. Pytest trên host: `docker run --rm -d --name agent-task-fixture-postgres -e POSTGRES_PASSWORD=vision-fixture-only -p 127.0.0.1:55437:5432 postgres:17-alpine`, rồi `CODEX_BRIDGE_ENABLED=false uv run pytest --basetemp=.pytest-artifacts/<tên mới> -p no:cacheprovider -q --tb=short --show-capture=no <file>`. Không thêm `-p no:logging`. Đếm số test bị skip: skip với lý do "isolated PostgreSQL fixture unavailable" nghĩa là chưa kiểm gì.
- **Dashboard.** Trong `apps/dashboard`: `npm test`, `npm run typecheck`, `npm run lint`. Worker: trong `workers/playwright`: `npx tsc --noEmit`, `npx playwright test src/checklist-spec-corpus.spec.ts`.
- **Tìm kiếm.** Không chạy `grep -r` trên cả repo (quá 120 giây); dùng công cụ Grep của agent với `glob` giới hạn vào `apps/`, `packages/`, `tests/`, `workers/playwright/src/`.
- **Fixture.** Trang fixture chạy bằng `node benchmarks/targets/task-ui/server.mjs` (cổng xem trong file đó; dùng một cổng cố định cho mọi lượt). Fixture, pytest và Playwright không chạy việc nặng cùng lúc: bật fixture, chạy từng bộ lần lượt, tắt fixture bằng đúng PID khi xong. Các ca của trang `/scan` có mã `S1`, `S2`... liệt kê trong `reports/phase-01/spike.md`; phase sau trích mã đó.
- **Bằng chứng chạy thật.** Spec sinh ra để chạy thật trên fixture (phase 05, 06) được lưu cùng output vào `reports/phase-NN/real-run/` để chạy lại được, không xoá.
- **Prompt và image.** Prompt chỉ nằm trong `apps/control-plane/agents/prompts/`. `control-plane`, `job-worker`, `claude-bridge` dùng chung hợp đồng ghim version prompt: build lại cùng nhau, chỉ ở phase 10. `codex-bridge` và `claude-bridge` không chạy cùng lúc (`--profile claude`).
- **Bí mật.** Không in nội dung `.env` hay file token. Bridge báo `bridge_login_required` thì dừng hỏi user.
- **Graph.** File mới: `hgraph add <slug> <file>`; đổi import: `hgraph sync <slug> --apply`; `hgraph check --changed` phải thoát 0. Chạy `hgraph` trong `auto-at-ui/`, không đặt `MSYS_NO_PATHCONV=1`.
- **Commit.** Không commit khi user chưa yêu cầu. Tiền tố conventional, không có hậu tố mã ticket.
