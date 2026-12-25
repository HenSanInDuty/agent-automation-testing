# Phase 10: đo trên checklist 437f7a10 (tiêu chí 11)

**Trạng thái: chờ user.** Không request nào tới mongchiton.vn, không lập kế hoạch lại `437f7a10`, không mở trang checklist trên `localhost:3000` trong lượt này (lệnh của phase: "Chạy không người trực" cấm bước 7 và 8). Tiêu chí 11 là tiêu chí duy nhất được phép ở trạng thái này; phase vẫn xong.

Mốc D21 để so (ADR-049): 54 dòng check; 49 dòng check mà mọi target khớp đúng một (ước lượng ngoại tuyến); 21 dòng dưới 0,6; làm tay 114 (9 dòng không có gì để kiểm); agent 33.
Mốc mong đợi của tiêu chí 11: ít nhất 40 dòng check được coi là đã tìm ngay sau lập kế hoạch và không quá 21 dòng dưới 0,6. Không đạt thì ghi nguyên nhân, không chặn phase.

## Việc phải làm trước khi đo (CHẶN): outbox đang có sự kiện độc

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
