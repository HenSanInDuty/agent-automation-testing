STATUS: DONE (chặn 5 MB ở dashboard đã sửa, test/typecheck/lint xanh; spec mới CHƯA chạy được vì cần dashboard :3000 rebuild, chỉ tsc qua)

# Phase 4 — fe-developer-junior r1: chặn file > 5 MB ngay trên trình duyệt

Phạm vi theo lệnh phiên chính (2026-11-29): chỉ dashboard + worker spec. Không sửa backend, không thêm dependency, không docker compose, không chạy server nền, không commit/stash.

```
CONTEXT_CHECK
- conventions: AGENTS.md (đọc nguyên văn); docs/code-standards.md (chỉ là mục lục trỏ về AGENTS.md, không có luật FE riêng). Bám pattern checklist-model.ts + node --test đã có.
- graphs: không graph nào phủ apps/dashboard/app/checklists, checklist-model.ts, checklist-upload.spec.ts (hgraph brief báo "chưa thuộc graph nào").
- blast radius: hgraph brief = 5 file phụ thuộc depth 2 (checklist-api.ts, checklist-model.test.ts, map-columns.tsx, upload-dialog.tsx, checklists/page.tsx). Thay đổi này không thêm file, không đổi import, nên không đụng blast radius mới.
```

Ngưỡng lấy từ server: `apps/control-plane/config.py:148` — `checklist_upload_max_bytes: int = Field(default=5 * 1024 * 1024, ...)`, tức 5 MiB = 5242880 byte. Dashboard dùng đúng số này (không làm tròn thành 5 000 000). Server vẫn trả 413 `too_large` (`api/v1/routes/checklists.py:145,165,173`), không sửa.

## Impact inventory
- Màn hình: `/checklists`, hộp thoại "Upload a checklist".
- Component sửa: `checklists/_components/upload-dialog.tsx` (chặn trước khi gọi `uploadChecklist`, hiện lỗi "File too large", xoá giá trị input). Không tạo component mới.
- Model sửa: `checklist-model.ts` (hằng ngưỡng, hàm kiểm, view lỗi dùng chung với 413 của server).
- State/data: không đổi. Không store, không query key, không request mới. Mock `state.uploads` không ghi request bị chặn.
- Contract BE: không đổi. 413 `{reject_reason: "too_large"}` vẫn được `describeError` xử lý như cũ.
- Design token/style: không đổi (dùng `Alert variant="destructive"` sẵn có như lỗi server).
- Trạng thái: file vượt ngưỡng → lỗi trong Alert, không có spinner "Reading the file...", không có sheet/map/nút tạo (nút Create vẫn disabled vì chưa có preview).
- Responsive: không đổi.
- A11y: lỗi dùng `role="alert"` sẵn có; không thêm control mới.

## Diff (file phase 4 đều là untracked nên không có `git diff`; đây là các đoạn đã sửa, LF, không có CR)

`apps/dashboard/app/checklist-model.ts` — thêm sau `uploadForm`:
```ts
/** Same ceiling as the control plane (`checklist_upload_max_bytes`, 5 MiB). The server still answers 413 past it. */
export const checklistUploadMaxBytes = 5 * 1024 * 1024;

/** True only when the file is bigger than the ceiling; exactly at the ceiling is allowed. */
export const isTooLarge = (file: { size: number }, maxBytes: number = checklistUploadMaxBytes): boolean => file.size > maxBytes;
```
Và sau `ErrorLike`, dùng chung cho 413 của server:
```ts
/** Shown both when the browser refuses a file over the ceiling and when the server answers 413. */
export const tooLargeView: ErrorView = { title: "File too large", message: rejectReasons.too_large };
```
`describeError`: nhánh 413 đổi từ object literal thành `return tooLargeView;` (cùng nội dung).

`apps/dashboard/app/checklists/_components/upload-dialog.tsx`:
- import thêm `isTooLarge`, `tooLargeView`.
- `chooseFile`: bump `generation` trước khi kiểm, rồi:
```ts
const mine = ++generation.current;
if (!file) return;
// Refused here, before any request: the file is never sent. The server keeps its own 413.
if (isTooLarge(file)) { setError(tooLargeView); event.target.value = ""; return; }
```
(Trước đó `++generation.current` nằm sau `if (!file) return;`; đổi để một file bị từ chối vô hiệu hoá luôn câu trả lời muộn của file trước.)

`apps/dashboard/app/checklist-model.test.ts`: thêm test "a file over the upload ceiling is refused in the browser; exactly the ceiling is not":
- `checklistUploadMaxBytes === 5 * 1024 * 1024`
- `isTooLarge` với size = ngưỡng → false; ngưỡng − 1 → false; ngưỡng + 1 → true; 0 → false
- `tooLargeView` = `{ title: "File too large", message: "The file is larger than the upload limit." }`
- `errorView(ControlPlaneError 413 too_large) === tooLargeView`

`workers/playwright/src/checklist-upload.spec.ts`: thêm một ca top-level (không lặp theo viewport) trước ca sidebar:
```ts
test("a file over 5 MB is refused in the browser, with no upload request sent", async ({ page }) => {
  const state = await open(page);
  const uploadRequests: string[] = [];
  page.on("request", (request) => { if (request.method() === "POST" && request.url().includes("/checklists/uploads")) uploadRequests.push(request.url()); });
  await page.getByRole("button", { name: "Upload checklist", exact: true }).click();
  const dialog = page.getByRole("dialog", { name: "Upload a checklist" });
  await expect(dialog).toBeVisible();
  await dialog.getByLabel("Checklist file").setInputFiles({ name: "too-big.csv", mimeType: "text/csv", buffer: Buffer.alloc(5 * 1024 * 1024 + 1, "a") });
  await expect(dialog.getByRole("alert")).toContainText("File too large");
  await expect(dialog.getByRole("alert")).toContainText("The file is larger than the upload limit.");
  await expect(dialog.getByLabel("Sheet", { exact: true })).toHaveCount(0);
  expect(state.uploads).toEqual([]);
  expect(uploadRequests).toEqual([]);
});
```
`state.uploads` được fixture ghi trước khi trả lời (`fixtures/checklist-api-mock.ts:75-77`), nên mảng rỗng chứng minh không có request upload nào tới mock; `uploadRequests` là listener độc lập trên trình duyệt.

## Output thật

Dashboard test (script `test` của `apps/dashboard/package.json`, chạy bằng node vì `pnpm` không có trên PATH):
```
$ cd apps/dashboard && node --experimental-strip-types --test
ℹ tests 92
ℹ suites 0
ℹ pass 92
ℹ fail 0
ℹ cancelled 0
ℹ skipped 0
ℹ todo 0
```
(91 của r1 + 1 test mới. Dòng `EXIT=0` trong terminal là exit của `tail`; số fail 0 là kết quả thật.)

Typecheck:
```
$ cd apps/dashboard && node node_modules/typescript/bin/tsc --noEmit        -> (không in gì), exit 0
$ cd workers/playwright && node node_modules/typescript/bin/tsc --noEmit    -> (không in gì), exit 0
```

Lint:
```
$ cd apps/dashboard && node ../../node_modules/eslint/bin/eslint.js .                      -> (không in gì), exit 0
$ cd workers/playwright && node ../../node_modules/eslint/bin/eslint.js src/checklist-upload.spec.ts src/fixtures/checklist-api-mock.ts -> (không in gì), exit 0
```
(`workers/playwright/node_modules/eslint` không có; dùng eslint của root `../../node_modules`, như r1 đã làm.)

Spec: CHƯA CHẠY. Lý do: spec cần dashboard thật ở `VISION_DASHBOARD_URL`; cổng 3000 là image cũ không có `/checklists` (theo r2). Không chạy được để xác nhận ca mới pass. Đã xác nhận bằng tsc và eslint là biên dịch được. Phiên chính cần rebuild dashboard rồi chạy:
```
cd workers/playwright; $env:VISION_DASHBOARD_URL='http://127.0.0.1:3000'; node node_modules/@playwright/test/cli.js test checklist-upload
```
Kỳ vọng: 24 chạy (23 cũ + 1 mới), 0 bỏ qua.

Chưa xác minh bằng mắt: chưa xem Alert "File too large" hiện ra trên trình duyệt. Chưa thử file đúng 5 MiB qua proxy (r2 đã ghi nhận 5 MB qua :3000 được 201 trước đó, nên đường đi không đổi, nhưng chưa chạy lại sau thay đổi này).

## hgraph
```
$ hgraph check --changed
✖ [uncovered-changed] file vừa đổi/mới nhưng chưa thuộc graph nào  -> exit 1
```
Không có drift/stale. Lỗi `uncovered-changed` là của phase 4 từ trước (file `checklists/`, `checklist-model.ts`, `checklist-upload.spec.ts` chưa thuộc graph; theo phase-04 graph `checklist-dashboard` lập ở phase 11). Thay đổi này không thêm file và không đổi quan hệ import, nên không cần `hgraph add`/`sync` ở lượt này.

```
GRAPH_UPDATE
- graph đã cập nhật: không cần — không thêm/xoá file, không đổi quan hệ import
- file mới đã đưa vào graph: không có
- hgraph check --changed: exit 1, chỉ [uncovered-changed] cho file phase 4 đã có từ trước; không drift/stale
```

## Vấn đề tồn đọng
- `apps/dashboard/app/checklists/_components/upload-dialog.tsx` — kiểm ngưỡng chỉ ở client; server vẫn là nguồn quyết định (đúng theo lệnh). Hai nguồn cùng số 5 MiB: nếu đổi `checklist_upload_max_bytes` ở config thì dashboard phải đổi theo (hiện chưa có cách lấy ngưỡng từ server). Ghi nhận cho phase 8/11.
- `apps/dashboard/app/checklist-model.ts` — ngưỡng hard-code, không đọc từ `/platform` hay API. Đây là lựa chọn đơn giản nhất; nếu cần đồng bộ động thì phải thêm endpoint (ngoài phạm vi, cần quyết định).
- Vấn đề 500 ngẫu nhiên khi file quá cỡ đi qua proxy Next (r2) vẫn còn, không thuộc lượt này. Với file > 5 MB, giờ dashboard chặn trước nên người dùng không gặp đường đó nữa, trừ khi gửi thẳng qua API.
- Spec chưa chạy (xem trên).

REPORT: D:/Person/CaoHoc/KhoaLuanTotNghiep/agent-at/auto-at-ui/plan/20261129-0856-checklist-upload/reports/phase-04/fe-developer-junior-r1.md
