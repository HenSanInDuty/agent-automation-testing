STATUS: PASS

QA VERDICT: PASS

Vòng r2 phase 1 checklist-upload. Đầu ra thô: scratchpad `r2a.txt`, `r2-head.txt`, `r2-work.txt`, `pb-head.txt`, `pb-work.txt`. Nhật ký: `qa-r2.md.log`.

## 1. Hai FAIL r1 đã hết
PostgreSQL 17-alpine `qa2-p1-pg` cổng 55771, plugin `qadb2` (bản `qadb` đổi cổng).
```
uv run pytest tests/test_checklist_*.py tests/test_vision_handoff_repository.py tests/test_vision_migration_compatibility.py -p qadb2 -q -rs
SKIPPED [1] tests\test_checklist_xlsx.py:430: CHECKLIST_SAMPLE_XLSX is not set
134 passed, 1 skipped, 12 warnings in 73.38s
```
- `test_vision_handoff_repository.py` (ca ghim revision :214) xanh; `test_vision_migration_compatibility.py::test_upgraded_legacy_session_is_readable_without_invented_operations` xanh; `test_checklist_*.py` (có `test_checklist_phase1_qa.py`) xanh. Ca skip duy nhất là file thật, biết từ r1.
- Diff bản sửa: trong `git diff --stat` chỉ `tests/test_vision_handoff_repository.py` (+3/-1, dùng `ScriptDirectory.get_current_head()`) là mới so với r1; `test_vision_migration_compatibility.py` không đổi. Các file `apps/...` và `models.py` trong diff là thay đổi phase 1 từ trước, không phải bản sửa r2. `benchmark/vision/accuracy/run.py` là thay đổi có sẵn của user, không đụng.

## 2. Đối chiếu ở HEAD (63f3a13)
Worktree tạm trong scratchpad. `git worktree add` đầy đủ lỗi "Filename too long" (file review của benchmark/accuracy/runs) nên dùng `--no-checkout` + sparse-checkout loại `auto-at-ui/benchmark/vision/accuracy/runs/`; chạy bằng `.venv` python chính (pythonpath tương đối). Với page_batch thêm junction `node_modules` vào worktree (để chạy fixture node), đã gỡ junction trước khi xoá worktree (node_modules chính còn nguyên).

| Test | HEAD | Working tree | Kết luận |
|---|---|---|---|
| test_qa_p3_page_text_snapshot.py q03, q04, q05, q10 | fail | fail | sẵn có ở HEAD |
| test_qa_r8_agent_evidence.py:370 (worker_dom_skips_private_inputs...) | fail | fail | sẵn có ở HEAD |
| test_vision_benchmark.py::test_gehihi_manifest_provenance_and_mocked_response_gates | fail | fail | sẵn có ở HEAD |
| test_vision_page_batch.py | không DB: 82 skip. Có DB: 42 passed, nhiều FAILED ngẫu nhiên, vẫn >500s (timeout) | có DB: 40 passed, 10 FAILED, >500s (timeout) | sẵn có ở HEAD (flaky + chậm) |

Chi tiết:
- Sáu ca đầu: cùng 6 failed ở cả hai cây (`r2-head.txt`, `r2-work.txt`).
- page_batch: bộ param thất bại khác nhau giữa hai lần chạy và giữa hai lần ở HEAD (ca `[prepare_hop_limit]` ở HEAD fail lần 1 với `invalid_step_deadline`, lần sau pass; ở working tree pass). Lỗi thuộc loại hạn chót bước (timing), không đụng checklist/migration. Cả hai cây đều không chạy hết trong 500s nên r1 ghi "treo" thực chất là rất chậm + flaky. Không có bằng chứng do phase gây ra.

## 3. Dọn dẹp
`docker rm -f qa2-p1-pg` (kiểm: 0 container), `git worktree remove --force` + `prune` (`git worktree list` chỉ còn cây chính), không còn tiến trình node fixture. Không commit/stash/checkout; không sửa code sản phẩm.

## 4. Chưa test được / lưu ý
- `CHECKLIST_SAMPLE_XLSX` không có file thật (như r1).
- page_batch không chạy hết (>500s mỗi lần), kết luận dựa trên tập con chạy được ở cả hai cây.
- GRAPH: `hgraph check --changed` vẫn `uncovered-changed` (file phase 1 chưa vào graph, kế hoạch lập graph `checklist-upload` ở phase 11; developer r2 ghi cùng kết quả). Đây là mục r1 đã nêu, không do r2; verdict PASS theo tiêu chí leader giao (hai FAIL test hết, đỏ còn lại đều sẵn có). Graph vẫn cần xử lý trước khi đóng phase 11.
