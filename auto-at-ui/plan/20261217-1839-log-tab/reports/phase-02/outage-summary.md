# Thử ClickHouse chết (phiên chính, 2026-12-17) — số liệu thô: outage-30s.txt, outage-12min.txt

## Dừng 30 giây (batch out30-1797516855, 240 dòng phát)
- Sau khi bật lại: count() = uniqExact(seq) = 240 (không mất, không trùng). Loki cũng 240.
- 3 dòng cuối (238-240) chỉ vào ClickHouse lúc ingested_at 14:18:36 UTC, tức khi tôi gỡ container phát: chậm ở khâu đọc log trước fluent-bit (Kiri `container.log`, QA ghi là F-1), không phải ClickHouse. RestartCount fluent-bit = 0.

## Dừng 12 phút (batch out12-1797517151, 21:19:34 → 21:31:51 giờ máy)
- `RestartCount` fluent-bit: 0 trước, trong, sau. RSS 15,2 MiB (baseline) → 15,8–17,2 MiB trong 12 phút (ngưỡng baseline + 100 MiB: đạt).
- Buffer (`du` volume `fluent-bit-buffer` bằng busybox): chỉ có 1 mẫu, 4 564 KB ở phút 10 (script lỗi đường dẫn nên các mẫu khác trống; ngưỡng 256 MiB, mẫu này xa ngưỡng nhưng chưa phải đỉnh).
- Loki vẫn nhận dòng suốt lúc dừng: batch từ 41 → 1 499 dòng (ngừng tăng ở phút 2-5 và 9-11 do độ trễ upstream, rồi tăng lại).
- fluent-bit log có 77 dòng "cannot be retried" (chunk bị bỏ sau hết retry) trong cửa sổ thử.
- Sau khi bật lại: `healthy` sau 7 giây; dòng mới vào ClickHouse ngay (0 giây sau healthy; AC cần ≤ 30 giây): đạt.
- Mất dữ liệu (đúng như thiết kế, AC 2 chấp nhận chunk bị bỏ): Loki có 1 640 dòng của batch, ClickHouse 920 dòng, 920 duy nhất, không trùng. Mất 720 dòng. Theo nhóm 60 seq: seq 41 → 899 mất một phần hoặc toàn bộ (nhóm 0: 41, nhóm 12: 32, nhóm 13: 48, nhóm 14: 58), từ seq 900 trở đi (khoảng 5 phút cuối của lần dừng) đủ 60/60. Nghĩa là ClickHouse chết quá khoảng 7 phút thì chunk cũ bị bỏ, chunk trong 5 phút cuối còn được gửi lại. Khớp ước lượng 4-10 phút của plan.
- Giới hạn: không đo đỉnh buffer; thử "chạm trần buffer" chưa làm (cần cấu hình thử riêng).
