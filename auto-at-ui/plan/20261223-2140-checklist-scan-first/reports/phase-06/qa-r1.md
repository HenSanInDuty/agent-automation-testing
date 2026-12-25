STATUS: PASS

QA VERDICT: PASS
GRAPH: `hgraph check` -> "12 graph, 985 file source - Không có vấn đề." (exit 0). `hgraph check --changed` exit 1 chỉ vì dương tính giả đã biết (file tracked chưa commit) và bản sao script QA trong `qa/phase-06/rerun/` (classify.py, run.mjs, cases.json, specs/); hook chặn lệnh xoá có biến nên tôi không xoá được: leader xoá thư mục `rerun/{specs,classify.py,run.mjs,cases.json}` (giữ `out/`, `verdicts.json`) hoặc chạy `hgraph add`. Không file source phase 06 nào (28 spec corpus, 4 renderer) nằm trong danh sách uncovered.
Đã test: 20 case (test-cases.md); rerun 68 ô, 0 lệch, 0 rò; pass 20 / fail 0.

Bằng chứng
- Fixture `PORT=7390 node benchmarks/targets/task-ui/server.mjs` PID 10920, đã kill, cổng 7390 trả 000. (Lần đầu quên PORT chạy ở 7300, PID 10902, đã kill.)
- Rerun: `classify.py` -> "68 cells, 0 mismatches, 0 leaks". `grep SENTINEL` trong out/run.txt và out/report.json = 0.
- Tám lần đạt/không đạt: request_ok (/scan-clean pass; /scan fail 2 request lỗi), image_loaded (pass; fail "image is not loaded"), link_ok (200 pass; 404 fail "link answered 404"), api_text_match (pass; fail "differs from the field data.shop.slogan (page 20 chars, 1 value(s))"). Ca phụ: href rỗng / # / javascript: fail với thông báo tự dựng; link ra site khác = error test_failed; ảnh lazy và nhóm 3 ảnh; trường trong mảng; giá trị >300 ký tự; không reply khớp và thân không đọc được = error target_unresolved; 4 dòng oracle 21-24 pass ở cả hai trang/khung.
- Kho spec: không file cũ nào sửa; chỉ `page-desktop.spec.ts` xoá (phase 04, thay bằng scan-page.spec.ts); 28 file mới.
- pytest (9 file bước 11 + test_checklist_map.py, `--basetemp .pytest-artifacts/qa6`): `1 failed, 666 passed in 50.38s`, 0 skip; fail duy nhất là `phase10_qa::test_qa_dump_sources_for_the_worker_check` Errno 22 (có sẵn). Output: `qa/phase-06/pytest.out`.
- Worker: `108 passed (3.1s)` (`qa/phase-06/pw-corpus.out`). ruff: All checks passed.

FAIL: không.
Chưa test được: không chạy lại ca `link_ok` trên site thật hay mongchiton.vn (cấm); `RENDERER_VERSION` không đổi và không có mã kết quả mới (đúng thiết kế, không có gì để kiểm thêm). Test phase10_qa Errno 22 vẫn đỏ do môi trường Windows, không thuộc phase 06. Stress: không cần, không có vòng lặp tập lớn/query/job hàng loạt.
Tài liệu: qa/phase-06/test-cases.md, qa/phase-06/pytest.out, qa/phase-06/pw-corpus.out, qa/phase-06/rerun/out/, qa/phase-06/rerun/verdicts.json. Không có file automation mới (dùng lại harness của dev). test-report.md: nội dung nằm trong báo cáo này.
