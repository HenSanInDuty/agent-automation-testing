STATUS: FAIL

# Phase 1 — test report (QA r1)

QA VERDICT: FAIL — một lỗi hồi quy do migration mới (xem dưới). Phần của phase (acceptance 1, API, migration) đều đạt.

## Môi trường
- Windows 11, `uv run pytest`. PostgreSQL 17-alpine dùng một lần, container `qa-p1-pg`, `127.0.0.1:55761` (cổng 55437 của fixture nằm trong dải loại trừ của Windows); plugin pytest ngoài repo đổi `vision_trace_fixtures.TEST_DATABASE_URL`. Container đã `docker rm -f` (kiểm: 0).
- `CODEX_BRIDGE_ENABLED=false`. Không đụng stack dùng chung, không migrate DB thật.

## Kết quả
| Lượt | Kết quả |
| --- | --- |
| Test phase có DB (X+U+R+Q) | **127 passed, 1 skipped** (skip = `CHECKLIST_SAMPLE_XLSX is not set`) — `reports/phase-01/qa-r1-phase-db.txt` |
| Test phase không DB | **56 passed, 72 skipped** (72 ca cần PostgreSQL 55437 tự bỏ qua) — `qa-r1-phase-nodb.txt` |
| File QA mới `test_checklist_phase1_qa.py`, chạy lại 2 lần | 23 passed, 23 passed (không chập chờn) |
| `uv run ruff check .` | 11 lỗi, toàn bộ có sẵn: `benchmark/vision/accuracy/run.py:292` (1) và `plan/.../survey/input/dump_xlsx.py` (10). 0 lỗi của phase / của file QA — `qa-r1-ruff.txt` |
| `uv run alembic heads` | một head `d1f3a5c7e9b2` |
| `pyproject.toml`, `uv.lock` | không đổi |
| Hồi quy toàn repo (chia chunk vì quá 9 phút; basetemp `.pytest-artifacts/tmp-qa1-*`, `-p qadb` để có DB) | xem bảng dưới |

Hồi quy theo chunk (file thứ tự abc, `tests/test_*.py`, 162 file):
| Chunk | Kết quả | Ghi chú |
| --- | --- | --- |
| c1 (file 1–30) | 783 passed, 31 skipped | lần đầu 26 error do `--basetemp` lồng thư mục chưa tồn tại (lỗi cách chạy, đổi tên phẳng thì sạch) |
| c2 (31–62) | 360 passed, 2 skipped | |
| c3 (63–100) | **5 failed**, 905 passed, 5 skipped, 2 xfailed | 4 ca `test_qa_p3_page_text_snapshot.py` ("HEAD already has page text") + 1 ca `test_qa_r8_agent_evidence.py:370` (khảo sát `vision-dom.ts`): oracle cũ, không liên quan phase (không file nào bị diff đụng). Đối chiếu HEAD: không thể chạy lại ở HEAD (cấm stash/checkout); lý do kết luận "có sẵn": các test đọc `git show HEAD:...vision_agent_loop.py` và file worker không bị sửa |
| c4a (101–112) | 369 passed | |
| c4b (113–123) | 1 failed, 261 passed | `test_gehihi_manifest_provenance_and_mocked_response_gates` lệch sha256 manifest, ngoài phạm vi phase |
| c4c (124–135, từng file) | `test_vision_handoff_repository.py` **1 failed**, `test_vision_migration_compatibility.py` **1 failed** (xem FAIL dưới); 8 file còn lại pass; `test_vision_live_persistence.py` 27 passed (144 s, chậm) | |
| c5 (136–162) | 401 passed | |
| `test_vision_page_batch.py` | **không chạy xong** (treo > 535 s hai lần, cùng nhóm chập chờn đã biết) | ghi "chưa test được" |

## FAIL
1. `tests/test_vision_handoff_repository.py:214` — `assert reader.scalar(text("SELECT version_num FROM alembic_version")) == "c8d0e2f4a6b8"` → mong đợi head cũ, thực tế `d1f3a5c7e9b2` (head của migration `d1f3a5c7e9b2_add_checklist_tables.py`). Cùng nguyên nhân làm `tests/test_vision_migration_compatibility.py::test_upgraded_legacy_session_is_readable_without_invented_operations` đỏ. Tái hiện: `uv run pytest tests/test_vision_handoff_repository.py tests/test_vision_migration_compatibility.py -p qadb` (cần DB). Trước migration mới hai test này xanh; sau thì đỏ nên là hồi quy do phase 1. Developer báo "76 passed" nhưng danh sách test phụ thuộc của họ không có hai file này. Đề xuất sửa: test nên upgrade tới head của script (`ScriptDirectory.get_current_head()`) hoặc kiểm bản ghi tới `c8d0e2f4a6b8` rồi dừng, không pin revision.

## Cổng graph
`hgraph check --changed`: còn `uncovered-changed` (file mới của phase chưa vào graph, gồm cả `tests/test_checklist_phase1_qa.py`; developer đã nêu, graph lập ở phase 11) → theo quy trình QA là chưa sạch. Lệnh để xử lý: `hgraph add <slug> <file...>` hoặc `/h-graph` lập graph `checklist-upload`. Phần này cũng góp vào FAIL, nhưng plan đã hoãn tới phase 11; PM quyết.

## Test QA thêm (`tests/test_checklist_phase1_qa.py`, 23 ca)
12 loại file bị từ chối **qua HTTP thật** (xlsm, vbaProject, externalLinks, zip bomb, 501+ entry, DOCTYPE UTF-8/UTF-16/UTF-16-LE, ENTITY, 0 byte, PDF, OLE) mỗi ca đếm cả sáu bảng = 0, 0 object, đúng một audit; cap 5 MiB mặc định (đúng cap = 201, cap+1 = 413); 500/501 entry; 500/501 dòng xlsx; viewer; `GET /uploads`; tên file Việt/`../`; csv HTTP; hai sheet; 4 luồng đồng thời; CSRF với body hợp lệ; từ chối rồi gửi lại không 409.

## Chưa test được
- Ca file thật `CHECKLIST_SAMPLE_XLSX`: bỏ qua (file không có trên máy). Quy tắc "dòng kiểm", vai trò cột và ngưỡng 100:1 trên workbook thật 13 sheet chưa kiểm.
- Tỉ lệ nén đúng biên 100:1 (khó dựng chính xác; đo 13,7:1 qua, bomb > 100 bị chặn).
- Stress test: không cần — upload bị chặn 5 MB/500 entry/50 MB, không vòng lặp trên tập lớn ngoài cap 500 dòng; ca vùng gộp 1M dòng đã nằm trong test dev.
- `test_vision_page_batch.py` treo ở máy này; không liên quan checklist.
- Hồi quy ở HEAD cho 6 ca có sẵn (p3 snapshot, r8, gehihi) chưa đối chiếu trực tiếp (không được checkout/stash).
- Không chạy `pnpm`/dashboard (phase 1 không đụng).

## Vòng r2

QA VERDICT (r2): PASS. Chi tiết: `reports/phase-01/qa-r2.md`.

- Hai FAIL r1 (`test_vision_handoff_repository.py:214`, `test_vision_migration_compatibility.py::test_upgraded_legacy_session_is_readable_without_invented_operations`) hết: `tests/test_checklist_*.py` + hai file vision với PostgreSQL tạm `qa2-p1-pg` -> 134 passed, 1 skipped (CHECKLIST_SAMPLE_XLSX).
- Bản sửa chỉ đụng `tests/test_vision_handoff_repository.py` (head lấy từ ScriptDirectory).
- Đối chiếu HEAD 63f3a13 bằng worktree tạm: p3 snapshot x4, r8:370, gehihi cùng fail ở HEAD (sẵn có). `test_vision_page_batch.py` flaky/chậm (>500s) ở cả HEAD và working tree, fail ngẫu nhiên khác nhau (hạn chót bước), không do phase. Cập nhật mục "chưa đối chiếu HEAD" ở trên: đã đối chiếu.
- Còn: graph `uncovered-changed` (phase 11), thiếu file mẫu thật.
