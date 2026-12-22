STATUS: PASS
QA VERDICT: PASS (phần đo được; agent loop + Grafana KHÔNG ĐO)

Đã test: 6 case đo được, pass 6 / fail 0. Chi tiết: qa/phase-03/test-cases.md

Bằng chứng chính:
- Dương: 3 correlation id uuid4 (7d34ee1a-45c3-4c9b-96e0-e6c30c653a6b, 7556c754-113d-4c97-85d6-5580a662aa0a, cd7b9642-59c1-4598-83b7-45ffc0decafa) đều thấy `api.request.completed` trong Loki (query_range qua `docker exec auto-at-ui-loki-1 wget`).
- Theo service (15m): codex-bridge 68, control-plane 53, playwright-worker 13, temporal-worker 23.
- Âm (sau dương): `count_over_time({service=~".+",service!~"auto-at-.+"}[15m])` -> `result":[]`. Lưu ý: selector chỉ có matcher phủ định bị Loki trả 400, nên thêm `service=~".+"`. Label `service` chỉ có 4 giá trị auto-at-*.
- LogConfig fluent-bit và loki: `{json-file map[max-file:3 max-size:10m]}`.
- Loki không còn dòng info của chính nó (không có stream nào ngoài 4 service dự án).
- pytest: `5 passed in 0.21s`.

Chưa đo (KHÔNG ĐO):
- Phiên agent loop trên task-ui và ảnh Grafana: cần tạo run thật / trình duyệt, không nhanh; phase 7 kiểm tiêu chí 4 đầy đủ.
- Tiêu tiêu chí 10 trên Kiri: cấu hình đạt, không đo được max-size trên Kiri; hành vi mặc định trên Docker thật: KHÔNG ĐO.
- Từ r1: inotify tail 28/30 container dự án.

Graph: `hgraph check --changed` liệt kê ~48 file uncommitted (dashboard, control-plane, benchmark, contracts...) thuộc việc khác trong cây làm việc; không phải file phase 3, nên không coi là FAIL của phase này, nhưng chưa sạch. Phiên chính cần quyết định/đồng bộ graph trước khi commit.

Dọn dẹp: không mở tiến trình/stack nào; xoá tmp/pt.
Tài liệu: plan/20261213-1039-log-redesign/qa/phase-03/test-cases.md (test-report = file này).
