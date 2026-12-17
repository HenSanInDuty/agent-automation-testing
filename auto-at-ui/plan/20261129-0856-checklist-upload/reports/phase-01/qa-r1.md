STATUS: FAIL

QA VERDICT: FAIL

Chi tiết: `plan/20261129-0856-checklist-upload/qa/phase-01/test-report.md`, `test-cases.md` (cùng thư mục). Output thô: `reports/phase-01/qa-r1-*.txt`.

```
QA VERDICT: FAIL
GRAPH: hgraph check --changed → còn [uncovered-changed]: file mới của phase chưa vào graph (developer hoãn tới phase 11); drift/stale-file: không
Đã test: 151 ca của phase (127 + 23 QA + 1 skipped file thật) — pass 150 / fail 0 trong phase; hồi quy toàn repo có 2 fail do migration + 6 fail có sẵn
FAIL:
- MIG-2 — tests/test_vision_handoff_repository.py:214 — mong đợi alembic version 'c8d0e2f4a6b8' vs thực tế 'd1f3a5c7e9b2' (hồi quy do migration mới); tests/test_vision_migration_compatibility.py::test_upgraded_legacy_session_is_readable_without_invented_operations đỏ cùng lý do. Tái hiện: uv run pytest tests/test_vision_handoff_repository.py tests/test_vision_migration_compatibility.py (cần PostgreSQL)
- GRAPH — hgraph check --changed → uncovered-changed (14 file mới/đổi); lệnh: hgraph add <slug> <file...> hoặc lập graph checklist-upload
Có sẵn, không tính: test_qa_p3_page_text_snapshot.py x4, test_qa_r8_agent_evidence.py:370, test_gehihi_manifest_provenance... (oracle cũ / manifest)
Chưa test được: CHECKLIST_SAMPLE_XLSX (không có file); biên đúng 100:1; test_vision_page_batch.py treo >535s hai lần
```

Môi trường DB: container `qa-p1-pg` cổng 55761, đã xoá. ruff: 11 lỗi toàn có sẵn, 0 lỗi mới. Nhật ký: `qa-r1.md.log`.
