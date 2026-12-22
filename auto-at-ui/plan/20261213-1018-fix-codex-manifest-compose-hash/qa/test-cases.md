# Test cases — fix hash docker-compose.codex.yml trong manifest

| ID | Bước | Mong đợi | Thực tế | Kết quả |
|---|---|---|---|---|
| TC-01 | `uv run pytest tests/test_codex_bridge_benchmark.py::test_offline_manifest_provenance_and_explicit_live_boundary` | pass | 1 passed | PASS |
| TC-02 | cả `tests/test_codex_bridge_benchmark.py` | 7 passed, 3 skipped | 7 passed, 3 skipped | PASS |
| TC-03 | 4 file của TC-07 gốc | 94 passed, 7 skipped, 0 failed | lần 1: 82 passed, 7 skipped, 12 errors (PermissionError tạo `C:\Users\hen\AppData\Local\Temp\pytest-of-hen`, hạ tầng máy, không phải code). Lần 2 thêm `--basetemp=<scratchpad>/pt`: 94 passed, 7 skipped | PASS (kèm `--basetemp`) |
| TC-04 | script trong bộ nhớ: hash file compose hiện tại so hash cũ/mới | cũ lệch, mới khớp | cur = 885517a8...4b3c; old==cur False; new==cur True | PASS |
| TC-05a | đối chiếu 71 nguồn trong cây làm việc (chuẩn hoá CRLF→LF) | 0 lệch | n=71, mismatches = [] | PASS |
| TC-05b | `git show HEAD:` manifest + từng nguồn, hash | 0 lệch | HEAD mismatches = [] | PASS |
| TC-06a | manifest parse json, không có CR | parse được, không CR | parse được, CR=False | PASS |
| TC-06b | `git diff -U0` manifest | đúng 2 dòng (37, 48) | `@@ -37` và `@@ -48`, numstat 2/2 | PASS |
| TC-07a | `test_opt_in_overlay_keeps_credentials_out_of_producers` | pass | 1 passed | PASS |
| TC-07b | `git diff --numstat` compose và file test | compose 3/1; test không diff | compose 3 thêm/1 bớt; test không xuất hiện | PASS |
| TC-08 | `hgraph check --changed` | exit 0 (trước fix) | exit 1: 196 file `uncovered-changed`; manifest và compose KHÔNG nằm trong danh sách; không có drift/stale-file | FAIL (cổng; ngoài phạm vi fix) |

Stress test: không cần, chỉ đổi một chuỗi hash trong JSON.
