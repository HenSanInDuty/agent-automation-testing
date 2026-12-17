STATUS: PASS

# Phase 8 — test report (QA r1 + r2)

QA VERDICT: PASS (UI phase 8; hai điều cần leader biết ở cuối: cổng graph theo plan hoãn tới phase 11, và lỗi worker F-W1 ngoài phase 8)

## Môi trường
Windows 11, node v24.12, chromium của Playwright. Dashboard `auto-at-ui-dashboard-1` :3000 (code phase 8), control plane :7000, worker `auto-at-ui-playwright-worker-1`, `task-target` trong mạng docker. Auth local bằng header (`X-Tenant-Id: demo-tenant`, `X-Actor-Roles: tenant_admin`, actor `qa-p8-uploader` tạo/phân tích, `qa-p8-reviewer` duyệt/chạy), `/auth/me` trả giả ở route trình duyệt (phiên cookie thật chưa thử). Không rebuild/restart container, không chạm origin ngoài, không sửa code sản phẩm.

## Vòng 1 (độc lập, còn nguyên giá trị)
- Unit dashboard `tests 112 / pass 112 / fail 0 / skipped 0`; `tsc --noEmit` dashboard và worker exit 0; `eslint .` exit 0.
- Spec `checklist-dashboard.spec.ts` (31) + `checklist-upload.spec.ts` (24): `55 passed`, không skipped; sau khi xong :3108 không còn LISTEN.
- Stack thật: tải lên, map, tạo checklist `85d56474-0557-4c6f-80df-712896f556d2` (201/201); phân tích lỗi `bridge_model_unavailable` hiện đúng lý do (r1), sau khi export token: phân tích OK, sửa dòng, resolve, người tạo bị từ chối 409 `reviewer_is_author`, actor thứ hai duyệt (`unresolved_rows` dòng 12, 13 -> giữ), bấm chạy.

## Vòng 2 (stack thật, checklist đã `done`)
Script: `.pytest-artifacts/phase-08/drive2.mjs` (stage `results`, `rerun`; mọi chờ <= 60 s, tổng bị chặn cứng 240 s). `drive.mjs run` cũ chờ `Download filled xlsx` tới 480 s rồi còn nhiều bước nên vượt 8 phút; không chạy lại.

| Mục | Kết quả thật |
| --- | --- |
| Số run hộp duyệt vs thật | hộp: "14 check rows ... in 10 runs"; `POST /runs` 202 `run_ids` 10, `batches_created` 10; `/results` `runs_total 10, runs_done 10` — khớp |
| Ma trận | 15 dòng x 2 viewport, nhãn chữ: Pass 20, Fail 0, Run error 7, N/A 1, Manual 2, Not run yet 0, Agent suggestion 0. Lỗi: `run_errored` x5 (xem F-W1) và `target_unresolved` x4 (dòng 12, 13, đúng oracle) hiện lý do bằng chữ. Trạng thái fail / advisory / not-run không có trong dữ liệu thật: phủ bằng spec 7 trạng thái và unit |
| Số đạt | "20 of 30 cells passed. Agent suggestions are not counted." = `counts.pass` 20; advisory 0 nên so loại trừ chỉ chứng minh bằng unit `B4` |
| Link "Mở run" | 27 link `Open run of row n on desktop/mobile`, href `/runs/{run_id}`; bấm cái đầu mở `/runs/d334a3c6…` (Errored) |
| Ảnh chụp | 24 `<img>` tới `/api/v1/runs/{run}/artifacts/{id}`, 24/24 `naturalWidth>0` (390 mobile, 1280 desktop). Response 200, `content-type: application/octet-stream`, không có `Content-Disposition` nên là inline (không attachment); trình duyệt nhận dạng ảnh được |
| Tải xlsx | href `/api/v1/checklists/{id}/export.xlsx`, tải về `p8-fixture-ket-qua.xlsx`, `GET -> 200`, zip hợp lệ có `xl/worksheets/sheet1.xml`; chữ "Both result columns in the file will be written again with these results." |
| "Run failed batches again" | `POST /runs` 202 `batches_created 3` (đúng 3 lô lỗi) -> UI Running "7 of 10 runs finished" -> Done; đạt 20 -> 21 |
| `scrollWidth` | 60 lần đo (r1 + r2, mọi bước gồm ma trận, trang run, đang chạy lại) ở 1280 và 390: không lần nào vượt |

Ảnh: `desktop|mobile-{23-done-top,24-matrix,25-open-run,26-rerun-started,27-rerun-finished}.png` cùng thư mục.

## Phát hiện ngoài phase 8 (F-W1)
`workers/playwright/src/execute.ts:401`: nhánh `catch` chung gọi `policyResult`, nên mọi lỗi runtime của lần chạy trình duyệt đều ghi là "Generated source blocked by execution policy." Quan sát: lô desktop dòng 2-4 (`d334a3c6`) và lô desktop dòng 10-13 khi chạy lại (`1d073970`) đều `errored` sau ~65 s (log worker: accepted 11:08:11 -> completed 11:09:16 `errored`), trong khi mã nguồn của lô `2ed7527d` (cùng dòng, lần trước pass) và `1d073970` giống hệt (diff rỗng) => lỗi chập chờn ở runtime, không phải chính sách. Hệ quả người dùng: 5 ô "Run error / run errored" cho dòng đúng; "Chạy lại lô lỗi" làm dòng 10, 11 desktop từ Pass thành Error (số đạt chỉ 20 -> 21). UI phase 8 phản ánh đúng dữ liệu control plane; cần developer backend/worker (phase 5-6) điều tra nguyên nhân thật và đổi nhãn lỗi. Không chặn verdict phase 8.

## Cổng graph
`hgraph check vision-dashboard`: "Không có vấn đề." (7 file phase 8 trong graph). `hgraph check --changed`: còn `[uncovered-changed]` cho file của phase 1-7 và phase 4 (không drift/stale), không file nào là file mới của phase 8. Plan lập graph `checklist-dashboard` ở phase 11, nên giữ đến lúc đó; theo quy tắc cổng cuối, đây là điều kiện phase 11 phải đóng. Leader quyết nếu muốn coi là chặn.

## Chưa test được và vì sao
- Phiên đăng nhập cookie thật (dùng header local).
- Dòng `agent_advisory` / trạng thái `fail` trên stack thật: fixture không sinh ra (phân tích không gán lớp agent, assertion không fail); phủ bằng spec và unit.
- Trạng thái rỗng "No rows match" (không có assertion riêng); chế độ tối; thứ tự focus trong sheet.
- Stress test: không cần — dashboard chỉ poll 2 giây một endpoint tổng hợp; không có vòng lặp trên tập lớn ở backend, không đổi transaction/lock.

## Tài liệu
`qa/phase-08/test-cases.md`, file này, ảnh cùng thư mục, `p8-export-r2.xlsx`. Script tạm: `.pytest-artifacts/phase-08/{drive.mjs,drive2.mjs,state.json}`. Không thêm automation vào repo (spec dev đã phủ mục "Spec UI").
