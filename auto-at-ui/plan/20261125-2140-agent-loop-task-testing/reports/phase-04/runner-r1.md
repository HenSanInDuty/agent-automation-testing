STATUS: DONE

# Phase 04 — đo độ ổn định r4 (50 phiên, `--repeat 5`)

## CONTEXT_CHECK
- conventions: phase-04-stability-remeasure.md, plan.md ("Cách chạy", "Kết quả đo", "Lưu ý"), be-developer-r1.md phase 03 (cách tra lượt gọi model). Đo thuần, không đổi code nên không áp dụng api-conventions.
- graphs: không áp dụng (không đổi code, không cập nhật graph).
- blast radius: không có (chỉ ghi `.pytest-artifacts/task-stability/r4/`, báo cáo này, một hàng + một câu trong plan.md).

## Định danh lượt đo
- `git rev-parse HEAD` = `d7d2b06dc5e284ac971da875482e2d2dfbd5de58`. Ghi chú: working tree có thay đổi chưa commit của phase 02-03 (`git status --short | wc -l` = 36 dòng).
- Prompt `agent-loop-v4` (theo phase 03; cột `prompt_version` của session không phản ánh v4). Bằng chứng gián tiếp: tất cả 116 job bridge dùng `claude-opus-5-5`, và stack được build sau phase 03 (container worker khởi động 09:19 UTC = 16:14 giờ máy, capability `page-text-v1`).
- Model: `claude_cli / claude-opus-5-5`. Stack không bị build/restart/dừng.
- Dữ liệu: `.pytest-artifacts/task-stability/r4/runs.jsonl` (50 dòng, đủ 10 × 5).

## Output thật của `report`
```
Verdict: **STABLE** (needs completed rate and agreement rate >= 90%)
Runs: 50, completed: 100%, agreement: 98%, expected match: 98%

| Task | Expected | Runs | Completed | Agreement | Expected match | Statuses |
| modal-open-close | achieved | 5 | 100% | 100% | 100% | achieved=5 |
| login-success | achieved | 5 | 100% | 100% | 100% | achieved=5 |
| login-failure | achieved | 5 | 100% | 100% | 100% | achieved=5 |
| todo-add | achieved | 5 | 100% | 100% | 100% | achieved=5 |
| todo-delete | achieved | 5 | 100% | 100% | 100% | achieved=5 |
| tabs-switch | achieved | 5 | 100% | 100% | 100% | achieved=5 |
| search-results | achieved | 5 | 100% | 80% | 80% | achieved=4, not_achieved=1 |
| search-empty | achieved | 5 | 100% | 100% | 100% | achieved=5 |
| broken-save | not_achieved | 5 | 100% | 100% | 100% | not_achieved=5 |
| broken-counter | not_achieved | 5 | 100% | 100% | 100% | not_achieved=5 |

## Runs that did not complete
- none
```

## Số theo tiêu chí 3
- Số phiên 50; completed 100%; nhất quán 98%; đúng kỳ vọng 98% (49/50). Ngưỡng (≥ 90% cả hai) đạt: "ổn định".
- Phiên không `completed`: không có. Không có `bridge_offline`, `bridge_model_unavailable`, lỗi worker/token nào. Lỗi hạ tầng: 0; lỗi engine (task_assessment sai): 1.
- Phiên sai kỳ vọng: `search-results #3` (session `7d301479-ffe7-47d9-82c7-96f3aec09d42`), `not_achieved` thay vì `achieved`. `task_assessment`: check "có Balo laptop" `not_met` với bằng chứng "Trang báo 'Không tìm thấy sản phẩm' và không có 'Balo laptop'", agent gõ và nhấn Tìm hai lần (5 action completed, 1 blocked/skipped). 4 phiên còn lại của task đều `achieved`. Đây là sai lệch phía agent/model (không phải hạ tầng), 1/5 trên một task; không đủ để kết luận nhóm nguyên nhân gốc, chưa điều tra cú gõ (không trong phạm vi đo).
- Không tách thêm nhóm nguyên nhân vì ngưỡng đạt; chỉ đề xuất theo dõi `search-results` nếu lượt đo sau lặp lại.

### Thời gian/phiên (giây)
- Toàn bộ 50 dòng: min 0,2, median 25,4, max 40,5, trung bình 27,1.
- Hai dòng 0,2 s (`tabs-switch #5`, `search-results #5`) KHÔNG phải thời gian thật: lệnh `timeout` 170 s của tôi cắt giữa lúc phiên đang chạy (quá thấp so với 5 phiên × 25–40 s + reset); phiên bị bỏ lại vẫn chạy xong ở server, lần chạy lại dùng lại session đó (batch cố định) nên ghi 0,2 s. Kết quả của hai phiên này vẫn hợp lệ (`completed achieved`, có job bridge đầy đủ). Bỏ hai dòng này: min 20,3, median 25,4, max 40,5.
- Theo task (min / median / max): modal-open-close 35,5/35,5/35,5; login-success 20,3/25,4/25,4; login-failure 25,4/25,4/25,4; todo-add 25,3/25,4/30,4; todo-delete 25,4/25,5/30,4; tabs-switch 0,2*/35,5/35,5; search-results 0,2*/35,5/40,5; search-empty 25,3/25,4/30,5; broken-save 25,4/25,5/35,5; broken-counter 20,4/20,4/25,4. (* = dòng 0,2 s ở trên)

### Lượt gọi model/phiên (bảng `codex_bridge_jobs`, join theo `session_id`; 116 job, tất cả `completed`, `safe_reason` rỗng)
- Tổng 116 job: 111 `dom`, 5 `image`. Trung bình 2,32 lượt/phiên (r3 v3: ~3; phase 03 xác nhận: 2,17). Phân bố: 2 lượt = 34 phiên, 3 lượt = 16 phiên.
- Phiên xin ảnh: 5/50 (10%): `search-results` 4/5 phiên, `broken-save` 1/5 phiên. Các task khác 0.

| Task | Lượt/phiên (5 phiên) | Phiên có ảnh | Trung bình |
| --- | --- | ---: | ---: |
| modal-open-close | 3,3,3,3,3 | 0 | 3,0 |
| login-success | 2,2,2,2,2 | 0 | 2,0 |
| login-failure | 2,2,2,2,2 | 0 | 2,0 |
| todo-add | 2,2,2,2,2 | 0 | 2,0 |
| todo-delete | 2,2,2,2,2 | 0 | 2,0 |
| tabs-switch | 3,3,3,3,3 | 0 | 3,0 |
| search-results | 3,3,3,3,3 | 4 | 3,0 |
| search-empty | 2,2,2,2,2 | 0 | 2,0 |
| broken-save | 2,2,2,3,2 | 1 | 2,2 |
| broken-counter | 2,2,2,2,2 | 0 | 2,0 |

(Cách lấy: `psql` trong `auto-at-ui-postgres-1`, DB `auto_at`, bảng `codex_bridge_jobs`, lọc 2 giờ gần nhất, nối với `session_id` trong `runs.jsonl`; script tổng hợp ở thư mục scratchpad, không nằm trong repo.)

## Tài nguyên worker (sau lượt chạy)
Lệnh `docker exec auto-at-ui-playwright-worker-1 sh -c 'cat /sys/fs/cgroup/pids.peak /sys/fs/cgroup/memory.peak; cat /sys/fs/cgroup/memory.events'`:
- `pids.peak` = 118; `memory.peak` = 911241216 B (≈ 869 MiB); hiện tại pids 49, memory 781860864 B (≈ 746 MiB).
- `memory.events`: low 0, high 0, max 0, oom 0, oom_kill 0, oom_group_kill 0.
- Lưu ý: peak tính từ lúc container khởi động (09:19 UTC = 16:14 giờ máy), gồm cả các phiên phase 03 và QA, không riêng r4. `memory.peak` có thể gồm page cache. Không kết luận về giới hạn container (quyết định chờ user); chỉ ghi số: fixture đơn giản.
- Lưu ý so với plan.md: memory peak 869 MiB cao hơn con số 394 MiB đã ghi trước đó (cùng loại fixture); gần mức 1 GiB nhưng `memory.events max` = 0. Số này chỉ là dữ liệu đầu vào cho phase 05.

## Ghi chú vận hành / phát hiện
- Chạy từng task (5 phiên/lệnh), `timeout` 260/170/175 s. Hai lần `timeout` 170–175 s cắt giữa phiên thứ 5 (tabs-switch, search-results); lần chạy lại resume đúng, đủ 50 dòng, không dòng nào bị xoá hay sửa.
- Không có `bridge_offline`: kiểm hàng tranh chấp spool/heartbeat đã sửa không tái diễn trong 50 phiên (116 job, 0 safe_reason).
- Thời gian: tổng ~30 phút; không đụng token, không ghi `.env*`, không sửa source, không commit; không mở tiến trình nền nào; stack và postgres fixture để nguyên.
- plan.md: thêm đúng một hàng r4 và thay câu "Chưa có lượt 10 task × nhiều lần…" bằng câu "Ổn định…". Không sửa chỗ khác.

## GRAPH_UPDATE
- graph đã cập nhật: không cần — không thêm/xoá file, không đổi quan hệ import
- file mới đã đưa vào graph: không
- hgraph check --changed: không chạy (phase đo, không đổi code)
