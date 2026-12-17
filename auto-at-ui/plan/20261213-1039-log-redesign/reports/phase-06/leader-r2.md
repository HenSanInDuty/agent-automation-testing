STATUS: PASS

CONVENTION: AGENTS.md (infrastructure implements ports, kèm test; không try/except che lỗi) + docs/code-standards.md (chỉ trỏ về AGENTS.md) — khớp. ADR-006 (xoá byte rồi mới xoá metadata) — khớp.
GRAPH: `hgraph check --changed` exit 1 vì 245 file chưa commit "uncovered-changed" (phần lớn không thuộc phase; false positive đã biết với file tracked chưa commit). Dev báo `hgraph check` exit 0. artifact_retention.py, runners.py chưa thuộc graph nào — gợi ý graph "artifact-retention", không FAIL. Không file mới trong phase.

BLOCKING: không có.

Đối chiếu tiêu chí:
1. Xoá local chỉ trong `<root>/<run_id>/`: runners.py:166-171 `delete` -> `_path_for_uri` (runners.py:173-180) gọi `.resolve()` nên `..` và symlink bị giải trước khi so; `path.parent != self._root / str(run_id)` (root cũng đã resolve, runners.py:110) -> ValueError. Symlink trong run dir trỏ ra ngoài resolve ra ngoài -> bị từ chối; run dir là symlink cũng vậy. `unlink(missing_ok=True)` -> file mất = xong. Test (test_artifact_retention.py "refuses to delete outside the run directory") phủ run khác, ngoài root, `..`, URI s3; KHÔNG có test symlink (máy Windows không có quyền tạo symlink, tôi không kiểm được bằng thực nghiệm; kết luận dựa trên đọc code). Optional.
2. Chọn store theo scheme: temporal_worker.py `ArtifactExpiryStore.delete`: `file://` -> local, còn lại -> RustFS (s3:// đi qua rustfs.py như cũ, rustfs.py không đổi). URI lạ (http://, FILE:// hoa) vào RustFS -> ValueError("artifact URI is invalid") -> tính failed, không nuốt.
3. Không thêm try/except: artifact_retention.py chỉ đổi `except Exception:` có sẵn thành `as error` để đếm; `limit=100` giữ nguyên (dòng 25); không đổi retain_days. `error_type=` thêm vào các log lỗi khác trong temporal_worker.py là thay đổi chưa commit ngoài phase (có từ trước), không tính.
4. failed_by: khoá `"<ClassName>/<scheme>"` (artifact_retention.py), không message, không URI; test_telemetry khẳng định record.failed_by; test log `error_type` chỉ chứa tên lớp.
5. Thứ tự: `store.delete` trước, `delete_expired` sau; delete lỗi -> `continue`, dòng DB còn nguyên (test one-failing-delete: repository.items == [bad]). Nếu commit DB hỏng sau khi file đã xoá, vòng sau file mất = xong (idempotent).
6. Test thật: test "legacy file artifact whose bytes are gone" tái hiện hành vi cũ (store chỉ-RustFS -> deleted=0, failed=1, failed_by {"ValueError/file":1}) rồi chạy store mới -> deleted=2, failed=0, bảng rỗng, trên SQLAlchemy+SQLite thật. Có test file còn tồn tại bị xoá khỏi đĩa, test routing, test ngoài run scope.
ExpiryResult.failed_by `compare=False` -> so sánh cũ `ExpiryResult(deleted=, failed=)` không đổi; contract thay đổi chỉ thêm field có default.

OPTIONAL:
- temporal_worker.py `ArtifactExpiryStore.__init__(remote, local)` không type hint (ruff vẫn qua); có thể dùng Protocol/VerifiedArtifactStore.
- Thêm test symlink với skip khi không tạo được symlink.
- Dòng `artifact.retention.completed` giờ ghi mọi vòng kể cả 0/0 (đổi hành vi log, phục vụ nhịp sống của job, có test) — ghi nhận.
- Quy trình: dev tự thú touch/rm probe trong container và heredoc — chỉ ghi nhận.
- Phạm vi: temporal_worker.py và test_telemetry.py còn chứa nhiều hunk chưa commit không thuộc phase (checklist_analysis, build_worker, configure_logging, error_type); chỉ phần ArtifactExpiryStore / expire_artifacts_forever / failed_by được xét.

EVIDENCE:
- `CODEX_BRIDGE_ENABLED=false uv run pytest tests/test_artifact_retention.py tests/test_telemetry.py --basetemp=.pytest-artifacts/tmp-p6-leader -p no:cacheprovider -q` -> `24 passed in 3.48s`
- `uv run ruff check` (runners.py, temporal_worker.py, artifact_retention.py, test_artifact_retention.py, test_telemetry.py) -> `All checks passed!`
- `hgraph check --changed` -> exit 1, chỉ uncovered-changed (xem GRAPH).
- Thử symlink thật: không được (WinError 1314), đã xoá file probe ở scratchpad.
