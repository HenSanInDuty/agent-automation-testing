STATUS: PASS

CONVENTION: AGENTS.md (Code organization: infrastructure implements ports; kèm test) — khớp. ArtifactRepository port (domain/ports.py:148-150) khai báo list_expired/delete_expired; giờ SqlAlchemyArtifactRepository thực hiện đúng port.
GRAPH: dev báo hgraph check exit 0; không file mới; artifact_retention.py chưa thuộc graph nào (có từ trước) — không chặn.

Kiểm chuyển method:
- Grep toàn auto-at-ui: caller duy nhất của list_expired/delete_expired là application/artifact_retention.py:25,31 (qua ArtifactRepository). Không nơi nào gọi trên SqlAlchemyConfigurationRepository; debug-evidence dùng tên khác (*_debug_evidence). Diff chỉ di chuyển nguyên văn (không đổi SQL, limit).
- Điều kiện list_expired: retention_until IS NOT NULL AND retention_until <= before, before = now(UTC) mặc định (artifact_retention.py:23) — khớp `retention_until <= now()` của SQL bước 5; NULL không bị xoá (khớp vì NULL <= now() cũng không đúng). Order by retention_until, id; limit 100.
- delete_expired lọc theo tenant_id + id.

BLOCKING: không có.

OPTIONAL:
- tests/test_artifact_retention.py:123 — `store.deleted in ([due.id],[other_tenant.id])` lỏng vì list_expired không lọc tenant (đúng thiết kế: job xoá mọi tenant); ổn.
- Cần graph cho artifact_retention (dev đã nêu), việc của phiên chính.
- Bước 5 chưa làm (điểm dừng bắt buộc); không dựng lại worker trước khi user đồng ý. Lưu ý trừ 3 703 dòng quá hạn: job xoá mọi tenant, không giới hạn theo kind.

OVER-ENGINEERING (ponytail): không có. Sửa là di chuyển 2 method, không abstraction, không try/except mới; test 6 cái đều có mục đích (1 test tái hiện trên repo thật, 1 test tenant scope). Test viết lại file cũ nhưng trong phạm vi phase.

Scope: chỉ repositories.py (hunk `frame` ở SqlAlchemyVisualTraceRepository là thay đổi chưa commit có sẵn, dev đã nêu, không thuộc phase này), tests/test_artifact_retention.py. artifact_retention.py không sửa.

EVIDENCE:
- `CODEX_BRIDGE_ENABLED=false uv run pytest tests/test_artifact_retention.py -q` -> 6 passed in 0.97s
- `uv run ruff check` repositories.py + test file -> All checks passed
- Nguyên nhân (AttributeError do method nằm nhầm lớp) khớp code: ports + diff.
