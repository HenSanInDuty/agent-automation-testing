STATUS: PASS

QA VERDICT: PASS
Đã test: 3 mục r2 — pass 3 (TC-09, đếm request, phiên kết thúc)

- TC-09: 2 phiên fixture mới (51aad247-491d-4e59-975b-6f3babe96bcd và phiên trong qa/phase-05/r2-sid2.txt), mở trang khi phiên đang chạy. Mỗi frame đúng 1 request (4 frame: ae005396, b44eb1f0, 7eda9d4a, 7f3dd9e5), đo bằng agent-browser network requests và docker logs control-plane grep operation-frames/<id>. r1: 4 và 2 request/frame.
- Đếm 60 s: phiên 2, ~61 s, 113 request gồm tài nguyên trang, 77 request /api/v1/ (providers 13, result 12, trace 9, locators 9, stream 5). Không so được với r1 (54, cách đếm khác); baseline trước sửa KHÔNG ĐO (không có build cũ).
- Phiên kết thúc: state=completed cả hai phiên, trang hiện "3 thao tác hoàn tất · 0 lỗi", không kẹt "đang chạy".
- KHÔNG ĐO: ảnh chụp r2; chạy lại unit/lint/tsc (tin báo cáo developer 249/249, tsc 0, eslint 0); hgraph check --changed (false positive cây bẩn như r1).
- Mock /auth/me trong trình duyệt để vượt đăng nhập (như r1).

Tài liệu: qa/phase-05/test-report.md (thêm mục r2 ở đầu), qa/phase-05/r2-req-all.txt, r2-req-t60.txt, r2-sid.txt, r2-sid2.txt. Đã đóng agent-browser.
