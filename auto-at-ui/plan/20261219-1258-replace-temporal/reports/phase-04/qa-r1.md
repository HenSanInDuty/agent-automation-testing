STATUS: DONE (giai đoạn 1: test case + script xong, `bash -n` sạch; chưa chạy vì không có docker; chờ phiên chính chạy rồi gửi lại để làm giai đoạn 2)

# QA phase 4, giai đoạn 1

## File đã tạo (đều dưới `auto-at-ui/plan/20261219-1258-replace-temporal/qa/phase-04/`)

- `test-cases.md`: 20 case cho AC 2, 3, 4, 5, 6, 7, 8(a)(b)(c), 10 (+ tiền đề PRE-1), mỗi case có bước, dữ liệu, kết quả mong đợi, truy vấn đo.
- `run-live.sh`: một script, chạy từng AC theo đối số.
- `override-cap6.yml`: file compose thứ năm, chỉ đặt `RUN_DISPATCH_MAX_CONCURRENT_RUNS=6` cho `temporal-worker`, dùng riêng cho đối chứng AC3.
- `payloads/*.json`: `pass-baseline`, `fail-baseline` (y hệt baseline phase 1, có tiếng Việt), `fast-pass`, `slow-6s`, `slow-24s`.
- Bằng chứng sẽ được script ghi vào `evidence/<ac>.txt` (+ `evidence/summary.txt`, `evidence/ids.txt`, `evidence/tmp/` là rác tạm, không cần giữ).

## Cách chạy (Git Bash, thư mục nào cũng được, script tự `cd` về `auto-at-ui/`)

```
plan/20261219-1258-replace-temporal/qa/phase-04/run-live.sh preflight
plan/20261219-1258-replace-temporal/qa/phase-04/run-live.sh ac2     # ac3 ac4 ac5 ac6 ac7 ac8a ac8b ac8c (hoặc ac8) ac10 | all
```
Khuyến nghị: `preflight`, rồi `ac2` đầu tiên (nếu ac2 fail thì các AC sau vô nghĩa), rồi `ac4` trước `ac10` (AC10 đọc run id của AC4 trong `evidence/ids.txt` để đối chiếu dòng `run.retry` trong ClickHouse). `all` chạy tuần tự theo thứ tự đó. Mã thoát khác 0 nếu có `CHECK FAIL`. Mỗi AC trong subshell có `trap cleanup`: luôn bật lại `playwright-worker` và `temporal-worker`, và dựng lại worker không có override nếu AC3 chết giữa đối chứng.

Ước lượng thời gian: ac2 ~1 phút, ac3 ~4 phút (hai đợt sáu run + hai lần dựng lại worker), ac4 ~1 phút, ac5/ac6 ~1,5 phút, ac7 ~2 phút, ac8a ~2-3 phút (chờ lease 60 s), ac8b ~1 phút, ac8c ~30 s, ac10 ~1,5 phút.

## Quyết định thiết kế đáng biết

1. **Auth local:** `X-Tenant-Id: demo-tenant`, `X-Actor-Id`, `X-Actor-Roles: tenant_admin` (`authorization.py:12-52`); CSRF bỏ qua khi không có cookie phiên (`:99-108`). Cùng project và test case như baseline; script lấy project từ DB và tạo test case qua API nếu thiếu.
2. **Target chậm:** repo không có endpoint chậm. Dùng trang `/checklist` của `task-target` (carousel 3 s mỗi slide, `server.mjs:293-304`): `expect_text "Slide ba"` buộc run chờ >= 6 s mà vẫn `passed`; lặp 4 lần cho >= 24 s (AC8a, AC7b). Không sửa file sản phẩm. Chỉ dùng chữ ASCII trong payload do script sinh; payload có tiếng Việt là file UTF-8 gửi bằng `curl --data-binary @file` (không đi qua đối số dòng lệnh Windows).
3. **Đối chứng trần 6 (AC3):** `up -d --no-deps --force-recreate temporal-worker` với file `override-cap6.yml` làm `-f` thứ năm, rồi dựng lại không có file đó; kiểm bằng `printenv` trong container (cap 6 rồi biến không đặt = mặc định 2). Không `docker compose run` (tránh hai worker cùng tranh hàng đợi), không đụng `.env`.
4. **AC6 không dừng worker lúc gieo tuổi:** dừng worker để tạo 4 run (không bị nhận sớm), giữ cả 4 bằng `next_attempt_at = now()+1h`, bật worker, rồi **trong một giao dịch** đặt `next_attempt_at = now()+4s` và `requested_at` (hoặc `created_at` khi bỏ `requested_at`) tính theo cùng `now()`. Nhờ vậy tuổi lúc nhận chính xác theo giây, không phụ thuộc thời gian khởi động worker. Đây là mở rộng nhỏ so với "chỉ `jsonb_set`": có thêm UPDATE `next_attempt_at`/`created_at` trên dòng của run do script tạo (nêu rõ để phiên chính đồng ý hay bác).
5. **Biên 1199 s:** mặc định dùng 1198 s tại thời điểm đến hạn, vì vòng poll 1 s cộng độ trễ có thể làm tuổi lúc nhận vượt 1200 s dù gieo đúng 1199. Đặt `INSIDE_AGE=1199` để chạy đúng giá trị của AC; script in `age_at_dispatch` để đọc. Biên 1199/1201 chính xác đã có ở đơn vị (`test_run_dispatch.py:614-645`). Bên "không gửi" dùng 1201 s (tuổi lúc nhận luôn >= 1201).
6. **AC8a kill:** `docker kill` đúng container id lấy từ `docker compose ps -q temporal-worker` của dự án; mốc = `SELECT now()` ngay trước lệnh. Vì `docker kill` không đặt cờ "dừng thủ công" nên chính sách `unless-stopped` có thể tự khởi động lại; script kiểm trạng thái sau 3 s và chỉ `start` nếu chưa chạy. Chặn trên = 60 + 30 + thời lượng lần thử 2 (dispatch attempt 2 đến completed), đo bằng đồng hồ DB; `version=2` và đúng một `completed` chứng minh chỉ một kết quả.
7. **AC8b/8c gieo dữ liệu:** 8b gieo `claimed_by='dead'`, lease +25 s, `attempts=1` và lấy mẫu ngay sau `start` (còn `dead` nghĩa là chưa bị cướp khi lease sống), sau đó kiểm `published_at > lease đã gieo`. 8c để một run tự chạy tới `passed`, rồi UPDATE `published_at/claimed_by/lease/next_attempt_at` về NULL (mô phỏng chết giữa ghi kết quả và `complete`), kiểm chỉ có `complete` (không `dispatch/running` thứ hai, không `dispatch/errored`, `completed` vẫn 1, `version` không đổi, Playwright không bị gọi lại).
8. **AC10:** (i) run `failed` baseline, đợi `agent.triage.requested.v1` + `agent.run_report.requested.v1` đều `published_at` bởi `PublishOutbox`, kèm activity `triage`/`reporting`; (ii) ClickHouse: dòng của `service='auto-at-temporal-worker'` trong 10 phút (tên chuỗi này đổi ở phase 5) và, nếu AC4 đã chạy, đúng hai dòng `run.retry` cho run đó; (iii) vision v4: chỉ in điều kiện tiên quyết (bridge/task-target/playwright chạy, `VISION_TRACE_V4_ENABLED`) và số event vision qua lane; **không tự chạy phiên**.

## Điều kiện và rủi ro cho phiên chính

- **Chưa chạy lần nào:** `bash -n` sạch và các hàm thuần (`iso`, `ids_sql`, `check`, trích run id bằng `sed`, thay `__PROJECT_ID__`) đã thử riêng; mọi lệnh `docker compose`/`psql`/`curl` là lần đầu. Chạy `preflight` rồi `ac2` trước để bắt lỗi cú pháp lệnh sớm. Giả định chưa kiểm: `psql -q -At` không in nhãn `UPDATE n` (script có `head -1` ở chỗ cần), `docker compose logs --no-log-prefix` có sẵn, `clickhouse-client` không cần mật khẩu (docs/operations.md dùng đúng lệnh này).
- **Máy phải yên:** không run nào khác đang `queued`/đang gửi, không phiên vision/checklist đang dùng `playwright-worker` (AC3 đo trần 2, AC4 dừng playwright, AC8a kill worker, đều làm gián đoạn dịch vụ dùng chung của dự án). `preflight` kiểm không còn event `test.run.requested.v1` chưa xong.
- **Can thiệp tay:** AC10 phần vision v4 (nếu điều kiện đủ, chạy tay một phiên và gửi `session_id`; script không làm). Ngoài ra không AC nào cần can thiệp tay nếu stack đang healthy; AC4, AC5, AC6, AC7a, AC8b dừng một service rồi tự bật lại.
- **Lệnh phá huỷ:** không có `prune`, không `volume rm`, không `docker system`. Chỉ `stop/start/kill/up --no-deps --force-recreate` trên `temporal-worker` và `playwright-worker` của dự án `auto-at-ui`. Dữ liệu gieo chỉ bằng UPDATE `outbox_events` trên dòng của run do script tạo. Compose có đọc `.env` để nội suy biến (`CODEX_BRIDGE_ID`...) như mọi lệnh compose khác; script không tự đọc/ghi `.env`.
- **Dữ liệu để lại:** mỗi lần chạy thêm run QA vào DB local (đều có `X-Actor-Id: qa-p4`, project baseline); AC6 để lại hai run `errored` do thiết kế. `evidence/tmp/` là file tạm.
- **Đo đạc có thể nhạy:** AC2 ngưỡng 10 s dùng run nhanh chạy riêng (baseline cũ 13 s do khởi động lạnh Chromium; nếu lần chạy đầu sau khi dựng lại bị lạnh, chạy lại `ac2` và ghi nhận); AC4 khoảng cách backoff cho phép dung sai poll (>= backoff, <= backoff + 2,5 s); AC3 đối chứng cap 6 bị cổng 2 chỗ của Playwright (`run-gate.ts`, chờ tối đa 20 s) làm vài run chờ hoặc retry `worker_busy`, tiêu chí chỉ là `max_overlap > 2`.
- **Lệch nhỏ so với plan cần phiên chính biết:** (a) `safe_summary` của event `dispatch` đổi ("The run dispatcher sent the browser run." thay cho "Durable workflow dispatched ..."), script so (source, stage, status) chứ không so câu chữ; (b) không dùng `jsonb_set` thuần ở AC6 (xem mục 4); (c) AC5 `RunStateError` chỉ ở mức đơn vị, như plan cho phép.
- **Không phủ ở phase này:** AC1, AC9, AC11, AC12, AC13; stress test không cần (không thêm vòng lặp lớn/endpoint gọi dày; trần đồng thời đo ở AC3).

## Giai đoạn 2 (sau khi phiên chính chạy)

Phiên chính gửi `SendMessage`; qa đọc `evidence/*.txt` + `summary.txt`, đối chiếu từng case ở `test-cases.md` (điền cột Kết quả), ghi `qa/phase-04/test-report.md` kèm `QA VERDICT: PASS|FAIL`, chạy `hgraph check` (không `--changed`).
