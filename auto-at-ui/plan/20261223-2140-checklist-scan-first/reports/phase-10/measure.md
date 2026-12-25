# Phase 10: đo trên checklist 437f7a10 (tiêu chí 11)

**Trạng thái: đã đo ngày 2026-12-25**, sau khi user đồng ý ("gỡ 1 với làm 2 đi"). Kết quả ở mục "Kết quả đo" cuối file. Một request lập kế hoạch lại, một run quét (hai lần tải trang mongchiton.vn: desktop và mobile, không bấm gì). Không bấm "Find", không duyệt, không chạy; không mở trang checklist trên `localhost:3000`.

Mốc D21 để so (ADR-049): 54 dòng check; 49 dòng check mà mọi target khớp đúng một (ước lượng ngoại tuyến); 21 dòng dưới 0,6; làm tay 114 (9 dòng không có gì để kiểm); agent 33.
Mốc mong đợi của tiêu chí 11: ít nhất 40 dòng check được coi là đã tìm ngay sau lập kế hoạch và không quá 21 dòng dưới 0,6. Không đạt thì ghi nguyên nhân, không chặn phase.

## Việc phải làm trước khi đo: outbox có sự kiện độc (đã sửa 2026-12-25)

Đã sửa trong sản phẩm theo cách 1 dưới đây, trước khi đo: `agents/shared/evidence.py` cắt danh sách artifact của gói bằng chứng về 100 (file chữ trước), và `PublishOutbox` xử lý từng sự kiện trong một savepoint, sự kiện lỗi chỉ mất phần ghi của chính nó. Build lại `job-worker` và `control-plane`; sự kiện `feaf97cb` xuất bản lúc 16:07:45 UTC, không còn sự kiện chờ, 0 lỗi xuất bản trong lúc đo. Phần dưới giữ lại làm hồ sơ.

Trong lượt này một sự kiện cũ `agent.run_report.requested.v1` (id `feaf97cb-5594-4cc6-bbea-8eda79ce4dc7`, run `ab63caeb-7a81-437e-bd53-ba8acccdfdaa` của test `qa-p2-evidence-pass`, 485 artifact) nằm chưa xuất bản từ 2026-12-24 19:23 UTC. Mỗi lượt xuất bản của `job-worker` xử lý nó bằng `build_run_report_evidence_bundle`, ném `ValidationError` (`EvidenceBundle.artifacts` tối đa 100, run có 485: `apps/control-plane/agents/shared/evidence.py:54`), và vì cả lượt chạy trong một transaction nên mọi việc của lượt đó bị hoàn lại, kể cả batch lập kế hoạch checklist. Hệ quả đã thấy: batch `e0131e76` gọi Claude 4 lần (mỗi lần kết quả bị rollback) và mãi ở `analyzing`. Lần đo trên `437f7a10` sẽ gặp đúng như vậy (và tốn thêm lần gọi Claude cho mỗi lượt lặp). Cần một trong hai, do user hoặc một vòng sửa riêng:

1. Sửa sản phẩm (đề nghị): cắt `artifacts` về 100 mục ở `evidence.py` trước khi dựng `EvidenceBundle`, và để `PublishOutbox.execute` (`apps/control-plane/application/runs.py:449-485`) bắt lỗi từng sự kiện thay vì huỷ cả lượt.
2. Tạm thời: đánh dấu sự kiện đó là đã xuất bản (một dòng, hoàn lại được bằng `published_at = NULL`):

```bash
docker exec auto-at-ui-postgres-1 psql -U auto_at -d auto_at -c "UPDATE outbox_events SET published_at = now() WHERE id = 'feaf97cb-5594-4cc6-bbea-8eda79ce4dc7' AND published_at IS NULL"
```

Kiểm đã hết kẹt: `docker logs --since 1m auto-at-ui-job-worker-1 2>&1 | grep -c publish_failed` trả 0.

## Các bước còn lại (làm theo thứ tự, từ `auto-at-ui/`)

Header cho mọi lệnh (header auth local, tenant `demo-tenant`): `-H "X-Tenant-Id: demo-tenant" -H "X-Actor-Id: <tên>" -H "X-Actor-Roles: tenant_admin"`. Không cần mở trang web nào.

1. Hỏi và ghi đồng ý của user: lần lập lại tải trang mongchiton.vn hai lần (desktop 1280×720 và mobile 390×844, không bấm gì), chụp tối đa 120 ảnh nhỏ mỗi khung của trang công khai (giữ 30 ngày trên máy này), ghi đường dẫn và tên trường JSON của request; gửi cho Claude mã, loại, tên phần tử và tên request (không gửi giá trị JSON).
2. Sao lưu dòng của checklist (dump database đã có: `auto-at-backup/auto_at-before-scan-20261225.dump`, lấy trước khi nâng) và bản JSON dòng hiện có:

```bash
C=437f7a10-04d0-48f9-8450-6e1e07cc174d
curl -s -H "X-Tenant-Id: demo-tenant" -H "X-Actor-Id: measure" -H "X-Actor-Roles: tenant_admin" "localhost:7000/api/v1/checklists/$C/rows?limit=500" -o auto-at-backup/checklist-437f7a10-rows-before-scan.json
curl -s -H "X-Tenant-Id: demo-tenant" -H "X-Actor-Id: measure" -H "X-Actor-Roles: tenant_admin" "localhost:7000/api/v1/checklists/$C" -o auto-at-backup/checklist-437f7a10-detail-before-scan.json
```

3. Lập kế hoạch lại một lần (một lần gọi Claude cho mỗi batch; checklist có 6 batch theo lần đo D20):

```bash
curl -s -X POST "localhost:7000/api/v1/checklists/$C/analysis" -H "Content-Type: application/json" -H "Idempotency-Key: scan-measure-$(date +%s)" -H "X-Tenant-Id: demo-tenant" -H "X-Actor-Id: measure" -H "X-Actor-Roles: tenant_admin" -d '{"accept_text_transfer": true, "read_page": true}'
```

4. Chờ `GET /api/v1/checklists/$C/analysis` có `"state":"completed"` (lần D20 mất khoảng 2 phút 15 giây; trần 150 giây chờ quét cho mỗi batch). Lưu: `.../analysis` (số `scan.elements`, `scan.requests`, `scan.viewports`, `scan.reason`, `page`), `.../page-map`, `.../rows?limit=500`, `.../checklist` vào `reports/phase-10/measure-*.json`. Thời gian quét = `started_at` đến `completed_at` trong `result` của run (`SELECT result->>'started_at', result->>'completed_at' FROM test_runs WHERE test_case_id LIKE 'checklist-437f7a10%-page-%' ORDER BY created_at DESC LIMIT 1`).
5. Không bấm "Find", không duyệt, không chạy. Bước tìm phần tử cho dòng còn lại, duyệt và chạy trên production là việc của user.
6. Các số cần ghi vào bảng này và vào bảng đo của ADR-049 (D22) cạnh mốc D21:

| Số cần ghi | Mốc D21 | Lần đo này |
|---|---|---|
| Số dòng check | 54 | |
| Số dòng check được coi là đã tìm ngay sau lập kế hoạch (`resolve` của dòng có `count: 1` ở mọi khung sẽ chạy, từ `rows`) | (49 theo ước lượng) | |
| Số dòng check dưới 0,6 | 21 | |
| Số dòng bị hạ làm tay với `target_missing` (và các mã bị hạ khác), lý do | | |
| Số dòng rơi vào ba giới hạn: phần tử không tên; tên trùng trong cùng vùng (không duy nhất); chỉ có ở một khung | | |
| Số dòng `network_state`/`request_ok`/`api_text_match` được gắn từ request | | |
| Thời gian quét (giây), số phần tử, số request, `truncated` | 4,8 s (đọc dàn ý D21) | |
| Trạng thái kết thúc của checklist (`resolved` nếu mọi dòng đã tìm, `analyzed` nếu còn) | `analyzed` | |
| Số lần gọi Claude / token vào-ra mỗi batch | | |

   Tính "đã tìm": dòng `row_class = check` mà `rows[].resolve` có `count == 1` ở cả `desktop` và `mobile` (hoặc chỉ khung dòng đó chạy). Dưới 0,6: `plan.confidence < 0.6`.
7. Đối chiếu với mốc mong đợi (ít nhất 40 đã tìm, không quá 21 dưới 0,6). Không đạt thì ghi nguyên nhân (ví dụ phần tử không tên, tên trùng trong cùng vùng, khung mobile thiếu).
8. Thêm bảng vào ADR-049 sau D22 (thay dòng "chưa đo" ở cuối D23) và đổi ô tiêu chí 11 của `plan.md` từ "chờ user" sang số thật.

Nếu `scan.state` là `failed` hoặc `page` là `missing` (quét vượt hạn trên mongchiton dù vừa trên fixture): checklist vẫn lập kế hoạch theo đường cũ (tiêu chí 9). Ghi vào bảng, không thử lại nhiều lần trên production (tối đa một lần lập lại nếu lần đầu hỏng vì lý do của máy này).

Hoàn lại nếu cần: `pg_restore` từ `auto-at-backup/auto_at-before-scan-20261225.dump`, hoặc lập kế hoạch lại bằng `read_page: false` để về đường cũ.

## Số của lần đo trên fixture (để so khi đo thật)

Checklist `e0131e76` (16 dòng viết cho `http://task-target:7300/scan`, một lần lập kế hoạch với Claude thật): xem `be-developer-r1.md` mục "Bước 5". Quét 10,7 giây, 26 phần tử, 9 request; 11 dòng check, 5 làm tay; checklist tự sang `resolved` với 0 run tìm phần tử.

## Kết quả đo (2026-12-25, 16:08:39 đến 16:11:25 UTC)

Request: `POST /api/v1/checklists/437f7a10…/analysis` với `{"accept_text_transfer": true, "read_page": true}`, `Idempotency-Key: scan-measure-20261225-1`, trả 202. Run quét `30ad39ab-d76c-44c8-9091-26461d37cc19` là run duy nhất được tạo. Run quét không sinh sự kiện báo cáo run (chỉ có `test.run.requested.v1`). File: `measure-timeline.txt`, `measure-post.json`, `measure-analysis.json`, `measure-page-map.json`, `measure-rows.json`, `measure-checklist.json`. Bản trước khi đo: `auto-at-backup/checklist-437f7a10-{rows,detail,analysis}-before-scan.json` (thư mục bị gitignore). Checklist không có dòng người sửa tay trước lần đo.

| Số cần ghi | Mốc D21 | Lần đo 2026-12-25 (prompt v7, có quét) |
|---|---|---|
| Dòng theo loại | check 54, làm tay 114, agent 33 | check 59, làm tay 111, agent 31 (11 dòng làm tay thành check, 6 dòng check thành làm tay, 3 dòng agent thành làm tay, 1 dòng làm tay thành agent) |
| Dòng check được coi là đã tìm ngay sau lập kế hoạch | 0 thật (49 theo ước lượng ngoại tuyến) | **34 trên 59** (mốc mong đợi: ít nhất 40, không đạt) |
| Dòng check dưới 0,6 | 21 | **29** (mốc mong đợi: không quá 21, không đạt); 16 trong số đó là dòng đã tìm |
| Dòng check mà mọi target mang mã phần tử | không có | 57 trên 59; 2 dòng còn lại là dòng mức trang (`network_state`) |
| Dòng bị hạ làm tay với `target_missing` | không có | 2 (dòng 116 và 121, nút "Xem Toàn Bộ"; lần trước là dòng check) |
| Dòng check chưa tìm, theo nguyên nhân | | 25, tất cả có phần tử trong bản đồ nhưng không duy nhất ở cả hai khung mà dòng chạy: 19 dòng phần tử không có ở khung mobile (12 `viewport_visible`, 7 `link_target_blank`), 5 dòng tên lặp ở khung mobile, 1 dòng tên lặp ở khung desktop |
| Phần tử không tên | | 17 mỗi khung, không vào bản đồ; không đếm được theo dòng |
| Dòng gắn từ request | không có | 2 dòng `network_state` (172, 173), cả hai đã tìm từ request `/api/v1/post` |
| Run quét | đọc dàn ý 4,8 giây | 40,7 giây (test desktop 22,2 giây, test mobile 13,9 giây), trạng thái `passed` |
| Bản đồ | | 93 phần tử, 16 request; `truncated: true` vì vòng chụp ở khung desktop dừng ở ngân sách 18 giây |
| Ảnh cắt | | 53 (desktop 13, mobile 40); 111 artifact = 53 ảnh + 53 bản trùng + 5 file cố định |
| Trạng thái kết thúc của checklist | `analyzed` | `analyzed` (25 dòng check còn phải qua bước tìm phần tử) |
| Số lần gọi Claude | 6 | 6 (mỗi lô một lần, không lặp); 92 078 token vào, 13 479 token ra; mỗi lô 14 529 đến 16 058 vào, 1 487 đến 2 817 ra |
| Thời gian cả lần lập lại | khoảng 2 phút 15 giây | 2 phút 46 giây |

"Đã tìm" tính như bước 6: dòng check mà `resolve` có `count: 1` ở mọi khung dòng đó chạy.

### Đối chiếu với mốc mong đợi: không đạt cả hai

1. **34 dòng đã tìm, mốc là 40.** Mã phần tử thì Claude chọn được cho 57 trên 57 dòng có target. Thiếu là do luật "duy nhất ở mọi khung dòng chạy": `viewport_visible` và `link_target_blank` chạy ở cả hai khung, còn trên trang này nhiều phần tử chỉ có ở desktop (nhóm nút tải game ở thanh bên, 19 dòng) hoặc tên lặp ở mobile (5 dòng). Các loại chỉ chạy desktop (`cursor_on_hover` 13, `style_on_hover` 10) và `carousel_autoplay` 5 thì đã tìm hết. Nếu dòng được coi là đã tìm ở khung có phần tử và khung còn lại ghi "không có ở khung này", số này sẽ là 53 trên 59 (19 dòng thêm vào 34; 6 dòng tên lặp vẫn chưa tìm); đó là đổi luật, chưa làm.
2. **29 dòng dưới 0,6, mốc là 21.** Nhóm 0,55 tăng từ 7 lên 15 dòng. Chưa xác định được nguyên nhân; 16 trong 29 dòng là dòng đã tìm, nên độ tin cậy thấp không chặn việc tìm, nhưng màn hình duyệt vẫn xếp chúng vào nhóm cần xem.
3. **Ảnh cắt ở desktop thiếu.** Trên trang thật mỗi ảnh ở khung desktop mất hơn một giây, nên ngân sách 18 giây chỉ đủ 13 ảnh (mobile được 40). Phần tử còn lại có `crop: null` ở desktop và người duyệt không có ảnh để xem. Fixture không cho thấy điều này.
4. Thời gian quét 40,7 giây nằm dưới trần 65 giây của worker và dưới ước lượng 52 đến 55,5 giây của phase 01.

### Quyết định sau lần đo

Quyết định của user sau lần đo (2026-12-25): (1) giữ luật "dòng chỉ được coi là đã tìm khi phần tử duy nhất ở mọi khung dòng chạy", nên dòng có phần tử chỉ ở một khung vẫn qua bước tìm phần tử; (2) nới ngân sách vòng chụp. Vòng chụp của khung desktop giờ dừng sau 26 giây tính từ lúc test bắt đầu (trước là 18 giây), khung mobile giữ 18 giây; `test.setTimeout` là 34 và 26 giây. Cả hai khung cùng chạm ngân sách thì run mất khoảng 4,6 + (26 + 4,2) + (18 + 4,2) = 57 giây trên trần 65 giây của worker. Đã chạy lại bộ quét bằng Chromium trên fixture (118 ca qua); chưa đo lại trên trang thật, nên số ảnh desktop có thêm trên mongchiton.vn chưa biết.
