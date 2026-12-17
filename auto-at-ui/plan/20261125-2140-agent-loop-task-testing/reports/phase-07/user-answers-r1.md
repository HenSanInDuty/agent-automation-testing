# Phase 07 — trả lời của user sau spike và leader-r1

Ngày 2026-11-26, qua AskUserQuestion ở phiên chính.

| Câu | Quyết định của user |
| --- | --- |
| Q11 Artifact của run (trace zip, snapshot DOM, screenshot, video) chứa nguyên văn giá trị đã gõ, kể cả mật khẩu, kể cả khi test pass, giữ 30 ngày — Q10 chưa bao gồm nơi này | A — chấp nhận; mở rộng Q10 sang artifact của run (nơi 9 trong bảng ADR-047): ghi rõ trong đoạn ngoại lệ ADR-002 (sửa ở phase 13, chữ do user duyệt lúc đó), phase 16 thêm ca quét trace/screenshot bằng giá trị mẫu. Không đổi cấu hình trace/video/screenshot của runner; không thêm kiểm quyền xem artifact riêng |
| Job xoá artifact hết hạn lỗi mỗi giờ trên stack cục bộ (`artifact.retention.failed`, cả lô thất bại) — lỗi có sẵn, ngoài phạm vi plan | Ghi nợ: ghi vào plan.md (mục lưu ý) và ADR-047 (rủi ro đã biết); user sẽ xử lý riêng bằng `/h-fix`. Không thêm phase, không chặn phase 08–16 |
