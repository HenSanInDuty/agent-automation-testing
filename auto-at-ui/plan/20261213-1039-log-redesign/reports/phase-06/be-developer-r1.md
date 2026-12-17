STATUS: DONE (bước 1-4; bước 5 chưa làm theo chỉ đạo, chờ user)

CONTEXT_CHECK
- conventions: docs/code-standards.md (brief), AGENTS.md; docs/api-conventions.md không có
- graphs: không graph nào chứa artifact_retention.py (brief báo "chưa thuộc graph nào"); repositories.py thuộc checklist-upload, vision-exploration
- blast radius: 33 file bị phụ thuộc / 4 file phụ thuộc (hgraph brief)

## Nguyên nhân (chuỗi nhân quả)
1. `expire_artifacts_forever` (temporal_worker.py:144-169) dựng `ExpireArtifacts(SqlAlchemyArtifactRepository(session), RustFSArtifactStore(settings)).execute()`.
2. `ExpireArtifacts.execute` (artifact_retention.py:25) gọi `self._artifacts.list_expired(...)`.
3. `list_expired` và `delete_expired` KHÔNG nằm trong `SqlAlchemyArtifactRepository` (repositories.py:549) mà nằm nhầm ở cuối `SqlAlchemyConfigurationRepository` (dòng 849, hai method ở 873 và 897). Commit d5e8648 thêm chúng nhầm lớp.
4. Gọi `.list_expired` trên repo artifact ném `AttributeError`, ngoài `try` từng artifact trong `execute`, nên lọt tới `except Exception` của vòng lặp, ghi `artifact.retention.failed` với `error_type=AttributeError`. Không artifact nào được chạm tới.
5. Mọi vòng đều lỗi vì lỗi nằm ở cấu trúc lớp, không phụ thuộc dữ liệu hay RustFS: lớp thiếu method nên vòng nào cũng vậy (mỗi giờ một lần, vòng đầu 4 giây sau khi khởi động). Đây là lý do 3 703 dòng quá hạn không bao giờ bị xoá. Cũng vì vậy RustFS/`artifact.promotion_failed` không chung gốc.

Bằng chứng chỉ-đọc: `docker exec auto-at-ui-temporal-worker-1 ... /app/.venv/bin/python` import repositories, in `hasattr(SqlAlchemyArtifactRepository,'list_expired')=False`, `'delete_expired'=False`, `hasattr(SqlAlchemyConfigurationRepository,'list_expired')=True`. Container chạy đúng cùng cấu trúc với mã nguồn. Không gọi delete, không đổi gì trên stack.
Test tái hiện đỏ trước khi sửa: `test_the_real_artifact_repository_can_run_the_expiry_round` và `test_delete_expired_is_scoped_to_the_tenant` đều `AttributeError: 'SqlAlchemyArtifactRepository' object has no attribute 'delete_expired'` (2 failed, 4 passed); xanh sau khi sửa.

## Sửa
- `apps/control-plane/infrastructure/persistence/repositories.py`: chuyển nguyên văn `list_expired` + `delete_expired` từ `SqlAlchemyConfigurationRepository` sang `SqlAlchemyArtifactRepository` (sau `add`). Không đổi logic SQL, không đổi giới hạn 100, không try/except mới. Thay đổi chưa commit sẵn có trong file (hàm `frame`) giữ nguyên.
- `rustfs.py`: không sửa (diff chưa commit về checklist_source giữ nguyên). `artifact_retention.py`: không sửa. `failure_stage`: không thêm, vì error_type + đọc code đã định vị đủ.
- `tests/test_artifact_retention.py`: viết lại, 6 test: xoá byte trước metadata; chưa tới hạn không bị đụng; một delete lỗi không chặn phần còn lại và tính vào failed (metadata còn); 150 quá hạn -> một vòng xoá 100; test tái hiện trên repo thật (SQLite, bảng artifacts; có dòng chưa hạn, `retention_until` NULL, tenant khác); delete_expired theo tenant. Vòng lỗi ghi `artifact.retention.failed` có `error_type`: đã có sẵn ở tests/test_telemetry.py (`test_a_retention_round_that_raises_logs_the_error_class_only`), pass.

## Kiểm tra (output thật)
- `CODEX_BRIDGE_ENABLED=false uv run pytest tests/test_artifact_retention.py tests/test_telemetry.py tests/test_rustfs_artifacts.py tests/test_run_routes.py tests/test_checklist_upload.py --basetemp=.pytest-artifacts/tmp-p6 -p no:cacheprovider -q` -> `35 passed, 33 skipped in 75.10s` (skip = test cần Postgres host, không chạy được ở đây).
- Toàn bộ `uv run pytest` không chạy trọn: không có CODEX_BRIDGE_ENABLED=false thì 45 lỗi thu thập (ValidationError Settings do `.env`, có từ trước, không liên quan); full suite > 40 phút trên máy này nên chỉ chạy tập liên quan ở trên.
- `uv run ruff check .` -> 2 lỗi, đều ở file không phải của phase này: `benchmark/vision/accuracy/run.py:292:101` (dòng dài; file đang sửa dở sẵn) và `tests/live_qa_log_redesign_p5.py:12:1` (import chưa sắp, file chưa theo dõi của QA phase 5). File của tôi sạch.
- `hgraph check` -> exit 0 ("Không có vấn đề.").

GRAPH_UPDATE
- graph đã cập nhật: không cần — không thêm/xoá file, không đổi quan hệ import
- file mới đã đưa vào graph: không có
- hgraph check: exit 0, "Không có vấn đề."
- Ghi chú: `application/artifact_retention.py` và `tests/test_artifact_retention.py` chưa thuộc graph nào (từ trước); nên có graph "artifact-retention" nhỏ hoặc gộp vào một graph, do phiên chính quyết.

## Còn lại
Bước 5 (điểm dừng): chưa dựng lại temporal-worker, chưa chạy job thật. Container hiện chạy mã cũ nên vẫn lỗi cho tới khi dựng lại; khi dựng lại sẽ xoá không hoàn tác tối đa 100 dòng/giờ (3 703 dòng, ~38 giờ). Phiên chính cần trình user các số liệu ở phase-06 bước 5.
