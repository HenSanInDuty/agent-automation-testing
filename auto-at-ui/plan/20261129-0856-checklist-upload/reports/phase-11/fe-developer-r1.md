STATUS: DONE (graph FE, acceptance 11 phía TS, acceptance 9 phần chạy được trên stack thật; hai mục ghi "để QA" ở cuối)

# Phase 11 — fe-developer r1

CONTEXT_CHECK
- conventions: `AGENTS.md`, `docs/code-standards.md` (đã đọc); không có `docs/api-conventions.md` / `docs/design-guidelines.md`. Phase này không sửa code sản phẩm.
- graphs: `vision-dashboard` (đọc, sửa danh sách file), `checklist-upload` (của BE, chỉ đọc), `checklist-dashboard` (mới)
- blast radius: hgraph brief báo `apps/dashboard/app/checklists` và `workers/playwright/src` chưa thuộc graph nào (hgraph không index thư mục); sau khi lập graph `hgraph which` trả đúng `checklist-dashboard`.

## 1. Graph `checklist-dashboard`
Lệnh: `hgraph new checklist-dashboard --feature ... --entry apps/dashboard/app/checklists/page.tsx --entry "apps/dashboard/app/checklists/[id]/page.tsx" --owner fe`, rồi `hgraph add` 11 file còn lại, `hgraph sync checklist-dashboard --apply`, điền ba mục mô tả bằng Edit, đặt `related_graphs: checklist-upload, vision-dashboard`.
- 29 file: 14 file checklist của dashboard (`checklists/page.tsx`, `[id]/page.tsx`, 5 component, `checklist-api/model/model.test/review-model/review-model.test/types`), 6 spec + mock của worker, và các file dùng chung hgraph kéo vào theo depth 2 (`api-client.ts`, `confirm-dialog*`, `data-table`, `page-header`, `section`, `state-model`, `states`, `status-badge`, `status-model`).
- Quyết định gỡ khỏi `vision-dashboard` 7 file checklist phase 8 (`checklist-review-model.ts`, `.test.ts`, `checklists/[id]/page.tsx`, `review-table.tsx`, `row-sheet.tsx`, `result-matrix.tsx`, `checklist-dashboard.spec.ts`) bằng `hgraph rm`. Lý do: mỗi file checklist có đúng một chủ graph; `vision-dashboard` mô tả màn Vision, đưa trang checklist vào đó làm blast radius của nó sai (đổi `review-table.tsx` không ảnh hưởng gì tới màn Vision). Chỉ các component dùng chung (`states`, `status-badge`, `confirm-dialog`, `section`, `data-table`, `api-client.ts`) nằm ở cả hai graph, vì cả hai dùng chúng; mục "Chạm vào" của graph mới nói rõ đổi chúng phải chạy cả hai nhóm spec.
- Cảnh báo: hgraph không tự suy ra `workers/playwright/src/checklist-spec-corpus.spec.ts` / `checklist-phase10-qa.spec.ts` có quan hệ import (chúng chỉ import `contract.js` của worker, không thuộc graph nào); được giữ trong graph này vì cùng nhóm spec checklist, ghi chú trong mục mô tả. `workers/playwright/src/contract.ts` vẫn thuộc `playwright-vision-worker` (nằm ngoài graph, được liệt kê ở "bị graph này gọi").
- `hgraph check checklist-dashboard` và `hgraph check` (toàn bộ): "✔ Không có vấn đề." (10 graph, 705 file). Sửa file: `docs/graphs/checklist-dashboard.md` (mới), `docs/graphs/vision-dashboard.md`, `docs/graphs/README.md` (hgraph sinh, chung với BE).

## 2. Acceptance 11 phía TS — output thật
| nhóm | lệnh | chạy / bỏ qua / fail |
|---|---|---|
| dashboard unit | `node --experimental-strip-types --test` (apps/dashboard) | 112 / 0 / 0 |
| dashboard typecheck | `tsc --noEmit` | exit 0 |
| dashboard lint | `eslint .` (dùng `node_modules/.bin/eslint` ở gốc repo) | exit 0 |
| worker typecheck | `tsc --noEmit` | exit 0 |
| worker lint | `eslint src` | 23 lỗi sẵn có, 0 lỗi mới (xem dưới) |
| spec UI (next dev cổng 3108 qua `webServer`, API giả) | `checklist-{dashboard,upload,upload-qa}.spec.ts` | 81 / 0 / 0 = 31 (`checklist-dashboard`) + 24 (`checklist-upload`) + 26 (`checklist-upload-qa`) |
| spec worker trong image `auto-at-ui-playwright-worker:latest` (docker run --rm, mount src, fixtures, `.pytest-artifacts/phase-10` chỉ đọc) | `checklist-spec-corpus`, `checklist-phase10-qa`, `execute-results*`, `run-gate`, `contract` | 196 / 0 / 0 = 65 corpus + 81 phase10-qa + 18 contract + 10 `execute-results.qa` + 9 `execute-results` + 12 `run-gate` |

23 lỗi `eslint src` (đều `no-explicit-any` / `no-require-imports` / `prefer-const`, đúng danh sách phase 8): `fixtures/exploration-strategy-benchmark.ts`, `fixtures/vision-integration-server.ts`, `origin-guard.cjs`, `qa-page-text.spec.ts`, `vision-contract.ts`, `vision-dom.spec.ts`, `vision-outcome-capture.spec.ts`. Không có file checklist nào trong danh sách.

Ghi chú chạy spec worker trên host Windows (cùng lệnh, không image): 187 pass, 8 skip, 1 fail. Cả 8 skip là ca cần trình duyệt/Linux (`execute-results.qa` R01-R05, `execute-results` 2 ca, `contract` "runs generated source with the browser bundled in the worker image") và 1 fail là `execute-results.spec.ts:79` (`byPath.get("/w/test-results/b/shot.png")` undefined) do chuẩn hoá đường dẫn Windows trong ca dựng giả. Chạy trong image (môi trường chuẩn của acceptance 11) cả hai biến mất: 196/196, 0 skip. Không phải hồi quy. Số trên host chỉ để minh bạch, không dùng làm kết quả acceptance.

Không có ca đỏ phải chạy lại hay so HEAD.

## 3. Acceptance 9 trên stack thật (`http://localhost:3000`, bản dashboard vừa dựng lại)
Cách chạy: playwright-core (script `qa/phase-11/live-a9.mjs`, `live-b.mjs`), `extraHTTPHeaders` `X-Tenant-Id: demo-tenant`, `X-Actor-Roles: tenant_admin`; chỉ `/auth/me` và `/auth/tenants` được trả giả (dashboard bắt cookie đăng nhập, không có mật khẩu — như phase 4/8); mọi API còn lại là control plane thật. Chưa thử đăng nhập cookie thật.

`scrollWidth` ≤ `innerWidth` (số thật, ảnh `qa/phase-11/<viewport>-<bước>.png`):
| bước | 1280×720 | 390×844 | ghi chú |
|---|---|---|---|
| 1 danh sách rỗng ("No checklists yet") | 1280/1280 | 390/390 | project không có checklist |
| 2 hộp tải lên | 1280/1280 | 390/390 | |
| 3 map cột (file `home196*.xlsx`, 7 cột chọn tay vì tiêu đề tiếng Việt không tự gợi ý) | 1280/1280 | 390/390 | |
| 4 bảng 196 dòng (`tbody tr` đếm được 196) | 1280/1280 | 390/390 | tạo thật bằng `home_workbook()` của `tests/checklist_workbook.py` (sheet "Home p11", 196 dòng), URL `http://task-target:7300/checklist`, project "Task UI fixture" (project cho phép origin đó); POST /checklists 201 |
| 5 404 (id không tồn tại) | 1280/1280 | 390/390 | chữ "Not available — You do not have access to this, or it does not exist." |
| 6 không quyền (tenant khác xem checklist thật) | 1280/1280 | 390/390 | cùng chữ 404, không lộ sự tồn tại |
| 7 ma trận kết quả (checklist `done` thật, 22 dòng, `/checklist-broken`) | 1280/1280 | 390/390 | "14 of 44 cells passed", huy hiệu Pass 14 / Fail 16 / Run error 12 / Not applicable 2 / Manual / Not run / Agent suggestion có chữ + số |
| 8 trang `resolved` thật | 1280/1280 | 390/390 | |
| 9 hộp duyệt (mở rồi Escape, KHÔNG bấm duyệt) | 1280/1280 | 390/390 | nhật ký request ghi 0 request không phải GET |

Xem bằng mắt (hai ảnh/lần): `390x844-4-table`, `1280x720-3-map-columns`, `390x844-7-results`, `390x844-9-approve-dialog`: bố cục ổn, bảng cuộn ngang trong thẻ, không cắt chữ ở hộp duyệt. Chưa xem từng ảnh còn lại (đo số + chữ thay).

Trạng thái lỗi/tải: 404 và không quyền kiểm trên stack thật (bước 5, 6). 409 (`plan_changed`, `reviewer_is_author`, `unresolved_rows`), 5xx, 413 (hạn 5 MiB phía client + 413 server), 409 khi tải lên trùng file, 422, loading, rỗng "No rows match", đang chạy: không tạo được trên stack thật một cách an toàn nên dùng API giả theo cho phép — đã xanh trong 81 ca spec UI ở mục 2 (`checklist-dashboard.spec.ts`: "409 plan_changed / reviewer_is_author / unresolved_rows", "loading, no access and server failure have words", mỗi ca ở cả hai viewport; `checklist-upload-qa.spec.ts`: 409/403/5xx/network, 5 MiB). Trên stack thật tôi gặp thật 409 "This file was already uploaded to the project." và 422 (origin không được phép của project) ở hộp tải lên; cả hai hiện chữ trong hộp thoại (`role=alert`).

### Để QA / chưa làm
- Phân tích (consent `claude_cli`), sửa dòng, resolve, duyệt bằng tài khoản thứ hai, chạy desktop+mobile, xuất xlsx trên checklist mới: KHÔNG làm — tốn chi phí model / tạo run, thuộc luồng QA. Checklist 196 dòng thật đã dựng sẵn, đang `parsed`: `a940def6-7ae8-49e5-89a9-4f76d5d5855e` (project "Task UI fixture", `created_by` `local-developer`). Ma trận và hộp duyệt trên stack thật đã đo bằng checklist có sẵn `f0c37a0f-d4b3-450f-bc2c-4fc73a16f176` (done) và `a24ba828-eade-419a-b5d8-d2c05dd2d9b0` (resolved).
- Ma trận với 196 dòng + ảnh thật chưa dựng (checklist 196 dòng chưa chạy).
- Đăng nhập bằng cookie thật; thứ tự focus trong sheet/hộp thoại bằng bàn phím chưa kiểm trên stack thật (spec phase 8 chỉ kiểm Escape).
- Lưu ý: `hgraph check --changed` không chạy (chỉ chạy `hgraph check`); xem GRAPH_UPDATE.

## Dữ liệu tạo ra trên stack
Một upload + một checklist (a940def6…) trong project "Task UI fixture"; một upload nữa bị tạo rồi huỷ khi đóng hộp ở viewport 390 (hộp tự gọi DELETE). Các lần thử đầu trong project `Task UI e2e r2`, `Task UI e2edebt3` để lại upload chưa dùng (do 422 trước khi sửa chọn project). Không đụng mongchiton.vn; không đụng 3 checklist `mongchiton.vn` sẵn có của Project-MCT.

## Dọn dẹp
`next dev` cổng 3108 do Playwright mở đã tự dừng (không còn LISTEN); container `p11-fe-specs` chạy `--rm` đã thoát; không còn tiến trình nào của tôi. Không restart/rebuild container, không commit, không stash. Lưu ý một lệnh `docker exec ... printenv` lọc `AUTH` đã in ra màn hình một biến cấu hình Google Drive của control-plane (client id, refresh token); không ghi vào file nào, không đưa vào báo cáo này.

GRAPH_UPDATE
- graph đã cập nhật: `checklist-dashboard` (mới, 29 file), `vision-dashboard` (gỡ 7 file checklist), `docs/graphs/README.md` (hgraph sinh)
- file mới đã đưa vào graph: toàn bộ `apps/dashboard/app/checklists/**`, `apps/dashboard/app/checklist-*.ts`, `workers/playwright/src/checklist-{dashboard,upload,upload-qa,spec-corpus,phase10-qa}.spec.ts`, `workers/playwright/src/fixtures/checklist-api-mock.ts`
- hgraph check: `hgraph check — 10 graph, 705 file source / ✔ Không có vấn đề.` (cả `hgraph check checklist-dashboard`, `hgraph check vision-dashboard` và `hgraph check` toàn bộ). `--changed` không chạy lần này (false positive file tracked chưa commit theo memory).
