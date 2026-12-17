STATUS: DONE

# Phase 05 runner r3 (mongchiton.vn, chỉ đọc, worker 2 GiB)

Mọi đối chiếu dưới đây là của runner, chưa phải mắt người. Dữ liệu: `.pytest-artifacts/task-trial-mongchiton/r3/runs.jsonl`.

## Thiết lập
- Project `Project-MCT` (`8f2d5531-f00d-4ce9-981e-f4b626657818`), allowed origin chỉ `https://mongchiton.vn`, `vision_owned_test_target=false` (GET policy kiểm lại trước khi chạy). Suite `tasks.json` không sửa. `--repeat 2 --no-reset`, đúng 6 phiên.
- Worker đã được phiên chính nâng lên 2 GiB (`docker update --memory 2g` + restart); runner không đụng container.
- cgroup trước phiên đầu: memory.max 2147483648, memory.peak 351277056, memory.current 296415232, pids.peak 53, pids.current 53, events max 0 / oom 0.
- cgroup sau phiên cuối: memory.max 2147483648, memory.peak 929386496 (khoảng 0,87 GiB), memory.current 320008192, pids.peak 123, pids.current 53, events max 0 / oom 0 / oom_kill 0. Vì bộ đếm vừa reset sau restart nên memory.peak, pids.peak và events của lần này là số riêng của lượt r3.

## Từng phiên
| Task | Lần | Session id | Trạng thái | Kết quả | Thời gian | Mismatch ở bước (log worker) |
| --- | ---: | --- | --- | --- | ---: | --- |
| home-requirements | 1 | 8509d3ea-75db-47f8-aabd-87564a1a7f6c | completed | `achieved` | 71,0 s | `operation_prepare`, sau đó `dom_observation`, nhưng phiên vẫn thử lại và xong |
| home-requirements | 2 | fe620643-b097-4308-86bc-4b0b48c181a9 | unavailable | `state_changed_during_observation` | 30,5 s | `dom_observation` (4 dòng mismatch/rejected) |
| home-license | 1 | cc9b862e-5c23-449c-aed0-60c5d636917d | unavailable | `state_changed_during_observation` | 35,5 s | `operation_prepare` rồi `dom_observation` (lặp 2 lần) |
| home-license | 2 | a66ba15d-5d10-4e70-a7d6-7f2062df81c8 | unavailable | `state_changed_during_observation` | 50,7 s | `operation_prepare` (2 lần) rồi `dom_observation` |
| home-missing-shop | 1 | 5a3e66c9-5d99-4fa2-b9d9-eafba1f1c723 | completed | `not_achieved` | 45,6 s | không có dòng lỗi trong log |
| home-missing-shop | 2 | b42494ac-d82e-4b78-b736-e61cb3d86079 | completed | `not_achieved` | 60,7 s | không có dòng lỗi trong log |

Log lỗi chỉ lấy các dòng `vision.state.mismatch` / `request_rejected` / `operation.failed`; không có lỗi chụp ảnh. Số lần gọi model mỗi phiên không đọc được qua API session.

## Phiên completed: assessment và đối chiếu của runner
- home-requirements #1, `achieved` (2 hành động xong, 1 hỏng, 3 bị chặn/bỏ qua): check "dòng 'Android 12 / iOS 15, RAM 6GB trở lên'" `met`, bằng chứng là ảnh chụp chân trang; check "chỉ đọc, không nhấn" `met`. Agent nói rõ phần chữ trang trích ra không có dòng này, kết quả dựa vào ảnh chụp. Đối chiếu: **đúng**, curl thấy chuỗi này trong HTML trang chủ; agent còn trung thực về nguồn bằng chứng.
- home-missing-shop #1, `not_achieved`: "Cửa hàng vật phẩm" `not_met` (menu: TRANG CHỦ, SỰ KIỆN, CẨM NANG, ĐIỀU KHOẢN, CỘNG ĐỒNG, HỖ TRỢ, mục cuối cắt "TRÊN WI"), "Bảng giá nạp thẻ" `not_met` sau khi cuộn đến cuối. Đối chiếu: **đúng về kết luận tổng**. Danh sách menu giống hệt các phiên khác nên nhất quán, nhưng curl không thấy menu nên chi tiết menu là không xác định. Chuỗi "Bảng giá" không có trong HTML.
- home-missing-shop #2, `not_achieved`: check 1 `not_met` (cùng danh sách menu), check 2 `not_checked` vì không có ảnh chụp và chữ trang có thể thiếu. Đối chiếu: **đúng về kết luận tổng**, và agent trung thực khi đánh dấu `not_checked`.

## So sánh r2 (1 GiB) với r3 (2 GiB)
| | r2 (1 GiB) | r3 (2 GiB) |
| --- | --- | --- |
| Phiên `completed` | 1/6 | 3/6 |
| Lý do lỗi | 4 `state_changed_during_observation`, 1 `state_mismatch` | 3 `state_changed_during_observation` |
| Đỉnh bộ nhớ | 1.073.917.952 (chạm giới hạn 1 GiB; số cộng dồn từ lúc container khởi động) | 929.386.496 byte (0,87 GiB, chỉ riêng lượt này) |
| Số lần chạm trần (`memory.events max`) | 2505 | 0 |
| pids.peak | 119 | 123 |

Kết luận: ở 6 phiên mỗi bên, số phiên hoàn thành tăng từ 1 lên 3 khi bỏ trần bộ nhớ, nhưng mẫu nhỏ và 3/6 phiên vẫn lỗi `state_changed_during_observation` với 0 lần chạm trần, nên chưa đủ khẳng định: trần 1 GiB có góp phần nhưng không phải nguyên nhân duy nhất của lỗi không đứng yên.

## Với phase 05
- Tiêu chí 1, 2, 3 không áp dụng (không phải FE của user, cờ tắt có chủ ý). Tiêu chí 4 đạt. Tiêu chí 5: có 3 phiên có assessment, task `home-license` 0/2 chưa có kết quả, nên chưa đạt đủ. Tiêu chí 6 đạt (có số đo trước/sau, không có lỗi chụp ảnh). Tiêu chí 7 chưa đủ bằng chứng.
- Đối chiếu bằng mắt: xem session id ở trên tại dashboard `http://localhost:3000`, tab Vision.
- Quyết định cho user: giữ hay hoàn lại 2 GiB (đang chạy bằng `docker update`, file compose chưa đổi, restart compose sẽ về giá trị cũ); có điều tra tiếp nguyên nhân còn lại của `state_changed_during_observation` (nghi carousel/animation, tiền lệ mct-47) không; có chạy thêm mẫu lớn hơn để khẳng định mức cải thiện không.
