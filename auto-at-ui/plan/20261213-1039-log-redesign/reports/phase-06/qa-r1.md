STATUS: PASS (phần không chạm stack; phần stack chưa chạy, chờ user)

QA VERDICT: PASS
GRAPH: `hgraph check` -> "Không có vấn đề." exit 0. `hgraph check --changed` exit 1: uncovered-changed ~73 file (chủ yếu thay đổi chưa commit của phase khác, false positive đã biết), gồm tests/test_artifact_retention.py (chưa thuộc graph từ trước). Phiên chính nên `hgraph add` hai file retention vào một graph.
Đã test: 9 case (6 test retention + hồi quy 35 passed/33 skipped tổng) - pass 9 / fail 0
Output: `35 passed, 33 skipped, 1 warning in 75.49s`
Đọc code: list_expired = `retention_until IS NOT NULL AND retention_until <= before`, limit 100 mặc định, chưa hạn và NULL không bị đụng, delete_expired theo tenant; hai method nay ở SqlAlchemyArtifactRepository (repositories.py:549-618). T5/T6 gọi lớp thật nên đỏ nếu bị chuyển lại.
Chưa test được:
- đếm trước/sau, GET RustFS, trang run cũ, dựng lại temporal-worker: chờ user duyệt bước 5
- 33 test skip cần Postgres host
Tài liệu: qa/phase-06/test-cases.md, qa/phase-06/test-report.md, tests/test_artifact_retention.py
