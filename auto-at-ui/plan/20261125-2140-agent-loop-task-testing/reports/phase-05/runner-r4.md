STATUS: DONE

# Phase 05 runner r4 (mongchiton.vn, chỉ đọc, worker 2 GiB, 3 task × 5 lần)

Mọi đối chiếu là của runner, chưa phải mắt người. Dữ liệu: `.pytest-artifacts/task-trial-mongchiton/r4/runs.jsonl`.

## Thiết lập
- Project `Project-MCT` (`8f2d5531-f00d-4ce9-981e-f4b626657818`), allowed origin chỉ `https://mongchiton.vn`, `vision_owned_test_target=false` (GET policy kiểm trước khi chạy). Suite `tasks.json` không sửa. `--repeat 5 --no-reset`, đúng 15 phiên.
- Worker vẫn 2 GiB, không restart. `memory.peak`, `pids.peak`, `memory.events` là luỹ kế r3 + r4.
- cgroup ngay trước phiên đầu của r4: memory.max 2147483648, memory.peak 929386496, memory.current 319926272, pids.peak 123, pids.current 53, events max 0 / oom 0.
- cgroup sau phiên cuối: memory.max 2147483648, memory.peak 963289088 (khoảng 0,90 GiB), memory.current 388272128, pids.peak 123, pids.current 53, events max 0 / oom 0 / oom_kill 0. Phần tăng thêm của r4: memory.peak +33,9 MB (so với đỉnh của r3), pids.peak không tăng, 0 lần chạm trần.
- Lệnh `run` lần đầu bị `timeout 540` cắt khi đang ở `home-license` #5. Lần gọi thứ hai tiếp tục và ghi `home-license #5` với 0,2 giây `state_mismatch`; thời gian 0,2 giây là do gắn lại phiên đã có (khoá idempotency), không phải một lần đo thật, nên coi con số này là không đáng tin. Không có lỗi chụp ảnh (grep "screenshot" trong log worker: 0 dòng).

## 15 phiên
| Task | Lần | Session id (8 ký tự đầu) | Trạng thái | Lý do / assessment | Thời gian |
| --- | ---: | --- | --- | --- | ---: |
| home-requirements | 1 | 747d5fe7 | unavailable | `state_mismatch` | 131,3 s |
| home-requirements | 2 | bef6fc15 | completed | `not_achieved` (SAI so với kỳ vọng `achieved`) | 86,1 s |
| home-requirements | 3 | cf0f34f0 | unavailable | `state_changed_during_observation` | 40,6 s |
| home-requirements | 4 | f728dc0c | unavailable | `state_mismatch` | 25,4 s |
| home-requirements | 5 | db7d2514 | unavailable | `state_mismatch` | 50,6 s |
| home-license | 1 | 460b7588 | unavailable | `state_changed_during_observation` | 38,1 s |
| home-license | 2 | 89b89177 | unavailable | `state_changed_during_observation` | 35,6 s |
| home-license | 3 | e3ae2276 | unavailable | `state_changed_during_observation` | 60,8 s |
| home-license | 4 | 269b1274 | unavailable | `state_changed_during_observation` | 50,7 s |
| home-license | 5 | e28d5fc6 | unavailable | `state_mismatch` | 0,2 s (xem lưu ý trên) |
| home-missing-shop | 1 | 9e5c3d1b | unavailable | `state_changed_during_observation` | 55,7 s |
| home-missing-shop | 2 | 05c98b08 | unavailable | `state_changed_during_observation` | 40,5 s |
| home-missing-shop | 3 | aa4a73c7 | unavailable | `state_changed_during_observation` | 50,7 s |
| home-missing-shop | 4 | c67cf71e | unavailable | `state_changed_during_observation` | 40,6 s |
| home-missing-shop | 5 | b230cbf0 | unavailable | `state_changed_during_observation` | 40,6 s |

## Theo task (r4)
| Task | `completed` | Đúng kỳ vọng | Nhất quán giữa các phiên `completed` |
| --- | ---: | ---: | --- |
| home-requirements | 1/5 | 0/5 | không đánh giá được (chỉ 1 phiên) |
| home-license | 0/5 | 0/5 | không đánh giá được |
| home-missing-shop | 0/5 | 0/5 | không đánh giá được (r3: 2/2 cùng `not_achieved`) |
| Tổng | 1/15 (7%) | 0/15 | |

## Phiên `completed` SAI kỳ vọng (phát hiện quan trọng nhất)
Phiên `home-requirements` #2, session đầy đủ `bef6fc15-38a3-4e79-b8ee-52901dcbc29d`: kết luận `not_achieved` (agent_done, 2 hành động hỏng, 2 xong, 3 bị chặn/bỏ qua).
- Check "dòng 'Android 12 / iOS 15, RAM 6GB trở lên'": `not_checked`. Agent nói không thấy dòng này trong chữ trang sau khi cuộn tới chân trang, chữ trang có thể thiếu, 14 điều khiển nằm ngoài snapshot, chưa có ảnh chụp nên chưa loại trừ được ảnh hoặc mục ẩn. Check "chỉ đọc" `met`.
- Đối chiếu runner: chuỗi này có trong HTML trang chủ (curl, 1 lần), và ở r3 phiên #1 cùng task đã `achieved` nhờ ảnh chụp chân trang. Vậy kết luận `not_achieved` ở đây là **sai**: agent không lấy ảnh chụp dù tự nêu rằng cần, nhưng vẫn chốt `not_achieved` thay vì `inconclusive`. Phần chữ trích ra của trang không chứa dòng này. Việc check ghi `not_checked` cho thấy agent trung thực về mức bằng chứng, nhưng trạng thái tổng chưa nhất quán với check đó.

## Tổng hợp 2 GiB (r3 + r4, cùng suite và cấu hình) và so với 1 GiB
| | r2 (1 GiB) | r3 (2 GiB) | r4 (2 GiB) | r3 + r4 |
| --- | ---: | ---: | ---: | ---: |
| Số phiên | 6 | 6 | 15 | 21 |
| `completed` | 1 | 3 | 1 | 4/21 (19%) |
| Đúng kỳ vọng trong số `completed` | 1/1 | 3/3 | 0/1 | 3/4 |
| `state_changed_during_observation` | 4 | 3 | 10 | 13 |
| `state_mismatch` | 1 | 0 | 4 | 4 |
| Chạm trần bộ nhớ (events max) | 2505 | 0 | 0 | 0 |

(r3 + r4 còn lại: 21 − 4 `completed` = 17 `unavailable` = 13 + 4.) Phân bố lỗi r4: 10 `state_changed_during_observation`, 4 `state_mismatch`, 1 `completed`. Mẫu 1 GiB chỉ có 6 phiên nên so 1 GiB với 2 GiB vẫn yếu; điều đủ chắc là ở 2 GiB, sau khi hết chạm trần, tỉ lệ `completed` vẫn thấp (4/21).

## Lỗi không đứng yên, theo bước trong log worker
Tất cả 15 phiên r4 có dòng `vision.state.mismatch`, mỗi phiên 3–13 dòng, chủ yếu ở `dom_observation`, một phần ở `operation_prepare` và `operation_ack` (ví dụ `747d5fe7`: 13 `dom_observation`, 4 `operation_prepare`, 2 `operation_ack`). Lỗi trải đều cả ba task: `home-license` 0/10 qua r3 và r4, `home-missing-shop` 0/5 ở r4 sau khi 2/2 ở r3, `home-requirements` 1/5 ở r4. Không thấy lỗi tập trung vào một task; trang chủ nói chung không đứng yên (nghi carousel/animation, tiền lệ mct-47), với 0 lần chạm trần bộ nhớ.

## Kết luận theo ngưỡng của bộ đo
- Ngưỡng ổn định: `completed` ≥ 90% và nhất quán ≥ 90%. Kết quả r4: `completed` 1/15 (7%), r3 + r4 4/21 (19%), nhất quán không đánh giá được vì quá ít phiên cùng task hoàn thành. **Không đạt.**
- Trên mongchiton.vn, engine mở được phiên và không bị chính sách từ chối, nhưng không chạy ổn định task chỉ đọc: trang không đứng yên theo kiểm tra của worker. Việc nâng RAM lên 2 GiB hết chạm trần nhưng không đưa tỉ lệ `completed` lên gần ngưỡng.
- Phase 05: tiêu chí 1, 2, 3 không áp dụng. Tiêu chí 4 đạt. Tiêu chí 5 chưa đạt (mongchiton không ổn định). Tiêu chí 6 đạt. Tiêu chí 7: engine chưa đủ tốt trên trang này.
- Quyết định cho user: có chấp nhận landing page có animation nằm ngoài khả năng engine hiện tại và thử trên FE tĩnh của chính user; có điều tra riêng ngưỡng "đứng yên" của worker cho trang động; có hoàn lại 2 GiB (đang áp bằng `docker update`, compose chưa đổi); và cách xử lý phiên `completed` chốt `not_achieved` khi check còn `not_checked` (đề xuất `inconclusive`). Xem frame tại `http://localhost:3000`, tab Vision, theo session id.
