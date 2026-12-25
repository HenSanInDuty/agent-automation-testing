---
phase: 10
title: "Hợp nhất và đo"
status: completed
priority: P1
owner: be-developer
qa: required
dependencies: [4, 5, 6, 7, 8, 9]
---

## Chạy không người trực (user cho phép 2026-12-25)

User đã nói "chạy afk cho xong plan luôn đi, không cần hỏi tôi". Mục này thắng các bước bên dưới khi hai bên mâu thuẫn.

- **Được làm không cần hỏi:** các lần gọi Claude thật trên fixture ở bước 1 và bước 5 (qua bridge local, tổng cộng không quá ba lần lập kế hoạch); build lại bốn image; sao lưu rồi chạy migration trên database local của stack.
- **Không được làm:** bước 7 và bước 8. Không gửi request nào tới mongchiton.vn, không lập kế hoạch lại checklist `437f7a10`, không mở trang checklist nào trên `localhost:3000`. Lời cho phép chạy AFK không phủ production. `measure.md` ghi tiêu chí 11 là "chờ user" kèm đúng các bước còn lại để user chạy sau.
- Bridge báo `bridge_login_required`: đánh dấu phase `blocked` với lý do đó, không chạy xuất token.
- Mỗi lệnh `docker build` build một image, bọc `timeout 540`, `--progress=plain`, output ra file; build xong một image mới build image kế (RAM máy hẹp). Build quá 540 giây thì chạy lại đúng lệnh đó (cache giữ các lớp đã xong), tối đa ba lần mỗi image.
- Bước 1 (ghi mốc trên stack v6) phải xong trước mọi lệnh build.

## Mục tiêu

Chạy cả tính năng trên stack thật của máy này: build lại bốn image, nâng database local, một lần lập kế hoạch với Claude thật trên fixture, hồi quy checklist cũ, ghi quyết định vào ADR, rồi đo trên checklist `437f7a10` sau khi user đồng ý. QA phủ toàn bộ 11 tiêu chí của `plan.md`.

## Database Impact

- Chạy migration `add_checklist_page_map` lên database local của stack (`auto_at`). Trước đó sao lưu: `docker exec auto-at-ui-postgres-1 pg_dump -U auto_at -d auto_at -Fc` ra `auto-at-ui/auto-at-backup/auto_at-before-scan-<ngày>.dump`.
- Rollback: `op.drop_column("checklists", "page_map")` (downgrade một bước), hoặc phục hồi từ bản sao lưu.
- Không đụng database nào khác. Không xoá volume.

## File liên quan

- Sửa (backend): `docs/adr/049-checklist-driven-testing.md` (D22, D23)
- Sửa: graph `checklist-upload`, `checklist-dashboard` (đồng bộ lần cuối).
- Tạo: `plan/20261223-2140-checklist-scan-first/reports/phase-10/before.md`, `measure.md`, ảnh trong `screens/`.
- Không sửa code sản phẩm (backend hay dashboard); lỗi tìm thấy khi hợp nhất được báo lại và sửa trong một vòng riêng có nêu file.

## Luồng dữ liệu của phase này

Toàn bộ luồng ở mục E của `impact.html`, lần đầu chạy qua stack thật: dashboard → control-plane → job-worker → worker Playwright → fixture → RustFS → Claude bridge → dashboard.

## Convention áp dụng

`AGENTS.md`: hỏi user trước mọi hành động chạm hệ thống production bên ngoài hoặc tốn chi phí đáng kể (lần chạy Claude thật và lần đo trên mongchiton). ADR viết tiếp theo mẫu các mục bổ sung D20, D21 trong cùng file. Luật chung trong `plan.md` (build ba service Python cùng nhau, `--profile claude`, không in token).

## Graph liên quan

`hgraph sync checklist-upload --apply`, `hgraph sync checklist-dashboard --apply`, `hgraph check` (toàn bộ) thoát 0.

## Các bước thực hiện

1. **Ghi mốc trước khi nâng (cho tiêu chí 8).** Trên stack đang chạy bản cũ (v6), cần một checklist trỏ vào trang `/checklist` của fixture đã lập kế hoạch bằng v6. Ưu tiên dùng lại một checklist local sẵn có như vậy (tìm trong database local theo URL đích là fixture); không có thì tạo mới và lập kế hoạch một lần (một lần gọi Claude: hỏi user trước như bước 5). Với checklist đó: tìm phần tử, duyệt, chạy. Ghi vào `reports/phase-10/before.md`: mã checklist, `plan_hash`, kết quả tìm từng dòng, kết quả chạy từng dòng. Trước đó xác nhận và ghi lại: worker trong container với tới fixture bằng địa chỉ nào (service fixture trong compose, hoặc host), địa chỉ đó có trong danh sách site được phép của stack, và fixture đang chạy bản có các trang `/scan` của phase 01 (image fixture cũ thì build lại riêng image đó). Thiếu thì sửa bằng setting, không sửa code. Stack đang chạy không phải v6 (đã bị build lại giữa chừng) thì dừng báo phiên chính.
2. **ADR.** D22: quét trước khi lập kế hoạch (phạm vi quét, bản đồ, mã phần tử đổi thành `TargetRef` trước `harden`, dòng đã gắn được coi là đã tìm, checklist tự sang `resolved`, D3 vẫn đúng vì không run tìm nào tự chạy, con số khớp đúng một đến từ lần quét), giới hạn (phần tử không tên, tên trùng trong cùng vùng, một locator cho hai khung, ảnh giữ 30 ngày), và các thứ đã cắt. D23: bốn kiểm tra mới, `link_ok` là một lần GET tới trang đích, giá trị API không rời worker. Ghi nợ sẵn có: bộ kiểm nguồn không chặn `page.request`.
3. **Kiểm trước khi build.** `uv run ruff check .`; `hgraph check`; toàn bộ nhóm pytest checklist chia ba lượt (mỗi lượt dưới 540 giây); `npm test`; worker `tsc` và corpus.
4. **Build và nâng.** Sao lưu database như mục Database Impact. Build lại `control-plane`, `job-worker`, `claude-bridge`, `dashboard` (lệnh compose bốn file trong ghi nhớ của dự án, `--profile claude`), từng image một vì máy ít RAM. Khởi động lại, chạy migration theo cách stack này vẫn làm, kiểm `/healthz` 200 và ba container Python báo `checklist-analysis-v7`.
5. **Một lần Claude thật trên fixture** (hỏi user trước khi chạy nếu chưa có lời đồng ý cho lần gọi Claude này: tốn token của user). Tạo một checklist nhỏ (khoảng 15 dòng viết cho trang `/scan` của fixture, gồm dòng cho bốn loại mới, một dòng về phần tử không có trên trang, một dòng về phần tử không tên) trỏ vào fixture local. Lập kế hoạch một lần qua API. Ghi: thời gian quét, số phần tử, số dòng gắn, số dòng chưa chắc, dòng bị hạ và lý do, checklist có tự sang `resolved` không. Xem màn hình qua harness với dữ liệu chụp từ API (không mở trang checklist trên `localhost:3000`). Duyệt và chạy checklist này trên fixture; so kết quả với điều fixture thật sự có. Bridge báo `bridge_login_required` thì dừng hỏi user. Kiểm nêu tên trên run quét thật này (lần đầu kết quả đi qua `execute.ts` trong stack): số artifact bằng số ảnh cắt và không có trace hay video; `kind` ghép đúng phần tử; tải một ảnh cắt bằng `curl` qua đúng route mà dashboard dùng (`GET /api/v1/runs/{run_id}/artifacts/{artifact_id}`), ghi `Content-Type`, không có `Content-Disposition: attachment`, và người của project khác nhận 404. Lưu JSON thật của route `page-map` và của trạng thái phân tích vào `reports/phase-10/`, rồi so tập khoá với `workers/playwright/src/fixtures/checklist-api-mock.ts` và `checklist-types.ts`; lệch thì báo phiên chính (sửa mock hay sửa route là một vòng riêng).
6. **Hồi quy checklist cũ (tiêu chí 8).** Với checklist của bước 1 (không có bản đồ, kế hoạch v6): đọc dòng qua API cho cùng `plan_hash` như trong `before.md`; nó không tự sang trạng thái khác; tìm phần tử lại, duyệt và chạy cho cùng kết quả từng dòng như `before.md`. Không dùng checklist trỏ vào production cho bước này. Màn hình của checklist này chỉ xem qua harness; đường `<img>` qua dashboard thật không được trình duyệt kiểm (cấm mở trang checklist trên `localhost:3000`), ghi vào mục chưa test được.
7. **DỪNG hỏi user** trước khi chạm mongchiton.vn. Nêu rõ: lần lập kế hoạch lại trên `437f7a10` sẽ tải trang hai lần (desktop, mobile), chụp tối đa 240 ảnh nhỏ của trang công khai và giữ 30 ngày trên máy này, ghi đường dẫn và tên trường của request, gửi cho Claude mã, loại, tên phần tử và tên request. Không bấm gì, không chạy kiểm tra nào, không duyệt.
8. **Đo (chỉ khi user đồng ý).** Sao lưu dòng của `437f7a10` ra `auto-at-backup/`. Lập kế hoạch lại một lần qua API (`POST /api/v1/checklists/{id}/analysis` với `Idempotency-Key`, `{"accept_text_transfer": true}`). Ghi vào `reports/phase-10/measure.md` so với mốc D21: số dòng check, số dòng được coi là đã tìm ngay sau lập kế hoạch, số dòng chưa chắc (dưới 0,6), số dòng bị hạ và vì sao, số dòng rơi vào ba giới hạn đã biết (phần tử không tên, tên trùng trong cùng vùng, chỉ có ở một khung), thời gian quét, checklist kết thúc ở trạng thái nào; so với mốc mong đợi của tiêu chí 11 (ít nhất 40 dòng đã tìm, không quá 21 dòng dưới 0,6), không đạt thì ghi nguyên nhân. Bước tìm phần tử cho dòng còn lại, duyệt và chạy trên production là việc của user.
9. **Tài liệu và ảnh.** Thêm bảng đo vào ADR (như D21). Chụp màn hình qua harness vào `screens/`.
10. Cập nhật bảng phase trong `plan.md`.

## Unit test phải viết

Không có code mới. Phase này chạy lại toàn bộ bộ test (bước 3) và thu bằng chứng.

## Tiêu chí xong (checklist)

- [ ] Bốn image build lại; `/healthz` 200; ba container Python báo v7; database local có cột `page_map`; có file sao lưu.
- [ ] Một lần Claude thật trên fixture có số liệu trong báo cáo; checklist đó chạy cho kết quả khớp fixture.
- [ ] Tiêu chí 8: checklist cũ cho cùng `plan_hash` và cùng kết quả như `before.md`.
- [ ] Run quét thật: artifact chỉ gồm ảnh cắt, một ảnh tải được qua route của dashboard; tập khoá của JSON thật khớp API giả.
- [ ] QA: bảng 11 tiêu chí của `plan.md`, mỗi tiêu chí một bằng chứng (tên test hoặc output); tiêu chí 11 là tiêu chí duy nhất được ghi "chờ user" (khi user chưa đồng ý đo) mà phase vẫn xong.
- [ ] ADR có D22, D23 và bảng đo (hoặc ghi rõ chưa đo).
- [ ] `hgraph check` thoát 0; `ruff check` sạch; mọi bộ test ở bước 3 qua.
- [ ] Không tiến trình nào của phase còn chạy; stack ở trạng thái chạy bình thường.

## Rủi ro & tín hiệu nhận biết hỏng

- Run quét vượt 65 giây trên mongchiton dù vừa trên fixture: checklist vẫn lập kế hoạch theo đường cũ (tiêu chí 9); ghi vào báo cáo đo, không thử lại nhiều lần trên production (tối đa một lần lập kế hoạch lại nếu lần đầu hỏng vì lý do của máy này).
- Kiri trả 503 cho `docker exec` hoặc build: chờ, không khởi động lại Kiri khi chưa hỏi user (app thật của user chạy ở đó).
- Claude thật trả lời khác mong đợi với v7 (bịa mã, bỏ qua bản đồ): mã lạ đã bị hạ; ghi tỉ lệ vào báo cáo; sửa prompt là một vòng riêng có nâng version.
- Migration lỗi trên database local: phục hồi từ bản sao lưu, không sửa tay bảng.
- Lập kế hoạch lại trên `437f7a10` thay kế hoạch đang có: có bản sao lưu dòng và bản dump trước khi làm.
