---
phase: 5
title: "Timeline và nhịp làm mới của dashboard"
status: completed
priority: P2
owner: fe-developer
qa: required
dependencies: [4]
---

## Mục tiêu

Timeline phiên vision ngắn hơn và trả lời được "phiên hỏng ở đâu" ngay dòng đầu; dashboard không gọi lặp những request không cần.

Hiện trạng (khảo sát FE, `reports/survey/fe-developer.md`): mỗi sự kiện SSE kéo theo 4 GET không gom (`vision-dashboard.tsx:141-164`); cùng một frame được tải hai lần (`vision-live-screen.tsx:128`); `agent.step` không có nhãn nên hiện "Advisory progress updated"; `activity-timeline-model.ts:20` hiện chữ "polling" khi không hỏi lại; chế độ dự phòng của timeline tải lại toàn bộ danh sách mỗi 5 giây (`vision-progress-timeline.tsx:45`).

## Database Impact

Không đụng.

## File liên quan

Sửa:
- `apps/dashboard/app/components/vision-progress-timeline.tsx`
- `apps/dashboard/app/components/vision-progress-timeline-model.ts` và `vision-progress-timeline-model.test.ts`
- `apps/dashboard/app/vision-dashboard.tsx` — **đang có thay đổi chưa commit, sửa chồng lên.**
- `apps/dashboard/app/components/vision-live-screen.tsx`
- `apps/dashboard/app/components/vision-session-detail.tsx` — timeline được dựng ở hai nơi: file này (dòng 109) và `vision-dashboard.tsx:298`; cả hai phải truyền thông tin phiên cho dòng lý do hỏng.
- `apps/dashboard/app/components/vision-operation-model.ts` và test của nó — nơi đặt hàm thuần cho việc gom làm mới (repo không có test render component; chỉ có test model).
- `apps/dashboard/app/components/activity-timeline-model.ts` và `activity-timeline-model.test.ts`
- `apps/dashboard/app/generation-api.ts` — thêm tham số `after` tuỳ chọn cho lời gọi danh sách activity của vision (dòng 79); route nhận `after` từ phase 4.

Không tạo component mới. Không sửa `projects/page.tsx` (thuộc phase 2).

## Luồng dữ liệu của phase này

SSE `…/activities/stream` → `vision-progress-timeline.tsx` gộp theo id (`orderedVisionProgress`) → model dựng danh sách dòng → render. Mỗi sự kiện gọi `onActivity` → `refreshSelected` (4 GET). Chế độ dự phòng khi SSE lỗi: hỏi danh sách mỗi 5 giây.

## Convention áp dụng

`AGENTS.md`: TypeScript chỉ cho dashboard và worker; thay đổi hành vi kèm test. Không có convention giao diện riêng trong repo; theo mẫu component và model sẵn có trong `apps/dashboard/app/components/`.

## Graph liên quan

- Đọc trước: `docs/graphs/vision-dashboard.md`.
- Không thêm hay xoá file. Sau khi xong chạy `hgraph check` trong `auto-at-ui/`, đọc exit code trực tiếp.

## Các bước thực hiện

1. Model timeline:
   - thêm nhãn cho `agent.step`;
   - `operation.completed` hiện thời lượng khi metadata có `duration_ms` (dòng cũ không có thì không hiện);
   - `origin.observed` với metadata `origins` (hình dạng mới của phase 4) hiện số origin; dòng cũ kiểu một origin (`metadata.origin` là chuỗi, đang đọc ở `vision-progress-timeline.tsx:82`) vẫn hiện như trước; một phiên có thể chứa cả hai kiểu;
   - **giữ** nhãn của các stage đã ngừng ghi (`operation.prepared`, `operation.executing`, `edge.proposed`, `locator.verified`, `state.restore_started`) để phiên cũ vẫn đọc được.
2. Dòng lý do hỏng: `VisionProgressTimeline` hiện chỉ nhận `{apiUrl, sessionId, live, onActivity, onProgress}` (`vision-progress-timeline.tsx:16-22`), không biết trạng thái phiên. Thêm một prop tuỳ chọn mang lý do hỏng đã tính sẵn (chuỗi hoặc `undefined`); hai nơi dựng timeline (`vision-session-detail.tsx:109`, `vision-dashboard.tsx:298`) tính chuỗi đó bằng `visionFailureMessage` (`components/vision-provider-model.ts:136`) từ dữ liệu phiên chúng đang có. Khi chuỗi rỗng hoặc phiên chưa kết thúc lỗi thì không hiện dòng nào.
3. Gom làm mới (`vision-dashboard.tsx:141-164`): mỗi sự kiện SSE hiện gọi `refreshSelected` (4 GET). Giới hạn còn tối đa một lượt mỗi giây. `refreshSelected` đang có chốt `refreshing.current === expectedContext → return` (~dòng 142-144), nên một sự kiện tới trong lúc đang làm mới sẽ bị bỏ: phải ghi nhớ "còn sự kiện chưa được phản ánh" và chạy thêm một lượt ngay khi lượt hiện tại xong. Sự kiện kết thúc phiên luôn dẫn tới một lượt làm mới sau nó. Viết quyết định "chạy ngay / hoãn / chạy lại sau khi xong" thành một hàm thuần trong `vision-operation-model.ts` để test được.
4. `vision-live-screen.tsx`: khi ảnh "gần nhất" và ảnh "lần bấm cuối" là cùng một frame id thì dùng lại blob URL đã tải, không gọi `getOperationFrameBlob` lần hai. Chỉ thu hồi blob URL khi không còn ảnh nào dùng nó.
5. Chế độ dự phòng của timeline (`vision-progress-timeline.tsx:45`): truyền `after` bằng `occurred_at` của dòng mới nhất đang có trừ 10 giây, rồi gộp theo id như hiện nay (`orderedVisionProgress` đã khử trùng).
6. `activity-timeline-model.ts:20`: khi `live` là `false` không hiện nhãn "polling"; hiện nhãn đúng với việc chỉ tải một lần.
7. Dùng kết quả "huỷ phiên giữa lúc thao tác" của QA phase 4: nếu thao tác dở không còn thấy ở đâu trên trang thì nêu trong báo cáo (không tự thêm dòng mới vào timeline; đó là quyết định của user).
8. Chạy test của dashboard (`pnpm` theo script trong `apps/dashboard/package.json`) và lint.

## Unit test phải viết

- Model timeline: phiên lỗi → dòng đầu là lý do hỏng; phiên thành công → không có dòng đó.
- Model timeline: `agent.step` có nhãn riêng; `operation.completed` có `duration_ms` → chuỗi thời lượng; không có → không hiện.
- Model timeline: `origin.observed` hình dạng mới và hình dạng cũ đều ra dòng hợp lệ, kể cả khi cùng nằm trong một phiên.
- Model timeline: danh sách chứa stage đã ngừng ghi vẫn dựng được, không ném lỗi.
- Logic "đang chờ model" (`isVisionModelPending`) không đổi kết quả với chuỗi sự kiện không còn `operation.prepared` / `operation.executing`.
- `activity-timeline-model`: `live=false` không trả nhãn "polling".
- Hàm gom làm mới (hàm thuần): 10 sự kiện trong 1 giây → tối đa 2 lượt; sự kiện cuối luôn có lượt sau nó; sự kiện tới trong lúc một lượt đang chạy → đúng một lượt nữa sau khi lượt đó xong.

## Tiêu chí xong (checklist)

- [ ] Phiên lỗi hiện lý do ở dòng đầu timeline.
- [ ] `agent.step` có nhãn; `operation.completed` hiện thời lượng.
- [ ] Phiên cũ (có stage đã ngừng ghi) hiển thị bình thường.
- [ ] Một loạt sự kiện SSE không kéo theo quá một lượt làm mới mỗi giây.
- [ ] Cùng một frame không tải hai lần.
- [ ] Nhãn "polling" không hiện sai.
- [ ] Test và lint của dashboard qua.

QA (bắt buộc), dùng harness màn hình ở cổng 3108 cho ảnh tĩnh và stack local (sau khi phiên chính rebuild `dashboard`) cho luồng thật:
- Ảnh chụp timeline của: một phiên đang chạy, một phiên thành công, một phiên lỗi, một phiên cũ trước khi sửa. Đối chiếu tiêu chí 6 của plan.
- Trong một phiên đang chạy, đếm request ở tab Network trong 60 giây; ghi số vào báo cáo cùng số ước tính trước khi sửa (60 đến 110 mỗi phút theo khảo sát).
- Kiểm bố cục ở chiều rộng điện thoại (~400 px): dòng lý do hỏng không tràn.
- Một phiên bị huỷ giữa lúc thao tác: chụp timeline và bảng thao tác; ghi rõ người dùng còn thấy thao tác dở ở đâu.
- Trang phiên v4 có dựng đồng thời hai timeline cho cùng một phiên hay không (hai kết nối SSE): kiểm ở tab Network và ghi vào báo cáo.

## Rủi ro & tín hiệu nhận biết hỏng

- Gom làm mới có thể làm trạng thái cuối của phiên hiện chậm hoặc không hiện nếu lượt chót bị nuốt. Tín hiệu: phiên đã xong mà bảng thao tác còn "đang chạy" cho tới khi tải lại trang.
- `vision-dashboard.tsx` đang sửa dở cho nhánh `feat/agent-live-display`: đọc `git diff` của file trước khi sửa; không hoàn tác phần luồng màn hình live.
- Dùng lại blob URL: thu hồi URL khi một trong hai ảnh còn dùng sẽ làm ảnh kia trắng. Tín hiệu: ảnh "lần bấm cuối" biến mất sau thao tác kế.
- `visionFailureMessage` có thể trả chuỗi rỗng cho một số mã lỗi; khi rỗng thì không hiện dòng, không hiện dòng trống.
