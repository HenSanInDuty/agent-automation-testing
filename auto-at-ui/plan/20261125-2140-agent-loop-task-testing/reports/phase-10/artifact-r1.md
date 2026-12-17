STATUS: DONE

Đã sửa `progress.html` bằng Edit: dòng `row-10` thành "Hoàn thành" kèm link `#phase-10` và tóm tắt; thêm `<section id="phase-10" class="phase">` trước `<!-- PHASE-SECTIONS-END -->`, cấu trúc theo phase-09. Không publish, không nạp skill.

Chi tiết cần biết:
- Số dòng lấy từ `wc -l`/`git diff --numstat`; `verified_text.py` là 101 dòng (r1 ghi 99, r2 thêm hằng trần). `vision_agent_loop.py` ghi +6/−1 theo r1 (numstat cả file +53/−5 do phase khác).
- Ponytail `FRAGMENT_MIN_CHARS`: comment ở dòng 18 (grep), hằng ở dòng 20 theo QA.
- Không có dòng `net:` trong báo cáo, đã ghi rõ.
- Kiểm thẻ: script đếm mở/đóng trong section mới, không báo MISMATCH.
