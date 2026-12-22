# Phase 11 — test report (QA r1, 2026-12-01)

QA VERDICT: FAIL

Báo cáo đầy đủ (findings, bằng chứng, chưa test được): `reports/phase-11/qa-r1.md`. Bảng ca: `test-cases.md`.

## Môi trường
Stack cục bộ do phiên chính dựng lại (control-plane, temporal-worker, playwright-worker có cổng đồng thời 2, pids 512/mem 1536m, dashboard,
claude-bridge `claude_cli/claude-opus-5-5`, task-target); API `localhost:7000`, dashboard `localhost:3000`; header `X-Tenant-Id: demo-tenant`,
`X-Actor-Roles: tenant_admin`, actor tải lên `qa-p11-uploader`, actor duyệt `qa-p11-reviewer`. Fixture `http://task-target:7300/checklist` và
`/checklist-broken`. DB chỉ SELECT. Không chạm mongchiton.vn.

## Phán quyết theo acceptance
| Acc | KQ |
|---|---|
| 1 | PASS (ca file thật không chạy: `CHECKLIST_SAMPLE_XLSX` chưa đặt) |
| 2 | PASS |
| 3 | FAIL — F-1 (duyệt lại sau sửa-rồi-hoàn-tác không mở được cổng; `application/checklist_execution.py:289-291`, `:374-375`, phase 6) |
| 4 | PASS |
| 5 | PASS |
| 6 | PASS — `/checklist` 40/40, `/checklist-broken` 40/40, 0 ô `worker_busy` |
| 7 | PASS |
| 8 | PASS tự động; mở tay bằng LibreOffice/Excel chưa làm (không có `soffice`) |
| 9 | PASS — 1280 và 390 |
| 10 | chờ phase 12 |
| 11 | FAIL — ruff +10 lỗi ở `reports/survey/input/dump_xlsx.py`; `hgraph check --changed` còn `uncovered-changed` thật (71 file) |

Rủi ro 600 s: FAIL, chặn phase 12 (F-2): checklist 196 dòng → 200 run chấm điểm, `done` ở 610,5 s, 170 ô `error run_timeout`, 162 pass; run quá hạn
không bị huỷ và còn chạy ~8 phút sau khi checklist `done`; resolve cũng vượt 600 s (200 run, ~16 phút).

## Thời gian đo (2 run đồng thời)
| Việc | 22 dòng (20 run) | 196 dòng (200 run) |
|---|---|---|
| Phân tích Claude | 16,4 s | 65,1 s |
| Resolve | 95,8–100,2 s | ~16 phút (state `completed` ở ~600 s, ~66 run còn `queued`) |
| Chạy chấm điểm | 130,4–144,1 s | 610,5 s (103/200 run xong, 170 ô `run_timeout`) |

## Coverage
Luồng đầy đủ (tải lên → phân tích → sửa → resolve → duyệt bởi actor thứ hai → chạy → kết quả → xuất xlsx) trên cả hai trang fixture; cổng duyệt (đếm
SQL trước/sau, `reviewer_is_author`, 404, `plan_hash`, `unresolved_rows`, `accept_unresolved_invalid`, `plan_changed`); 9 ca file bị từ chối; so byte xlsx;
dashboard 1280/390 trên stack thật cho ma trận (22 và 196 dòng), hộp duyệt, tải xlsx; hồi quy 4/4 (run `failed` → triage + báo cáo; draft ADR-047;
phiên Vision `agent_loop` qua bridge Claude; `run_task_stability` `STABLE`). Test tự động của phase 1–10 được dẫn theo tên trong `test-cases.md`.

## Chưa test được
- Ca file thật Home 196 dòng (`CHECKLIST_SAMPLE_XLSX`).
- Mở xlsx bằng LibreOffice/Excel và `soffice --convert-to csv` (không có `soffice`; cần người kiểm tay).
- Đăng nhập cookie thật và thứ tự focus bàn phím trên dashboard; 409/413/5xx/loading/rỗng chỉ qua API giả (spec UI 81/0/0).
- Chồng lấn hai phiên agent cùng checklist (stack chỉ có một dòng agent); các nhánh phân tích hỏng/consent/từ khoá đổi dữ liệu chỉ qua test tự động.
- Pytest toàn bộ: dùng số của be-developer (theo yêu cầu).
- Planner engine Vision: `unavailable/exploration_coverage_incomplete` <1 s, không A/B được với HEAD.
- Acceptance 10 (phase 12).

## Việc trả về
- be-developer (phase 6): F-1; F-2 (hạn 600 s, huỷ run quá hạn) cùng phase 5 (cỡ lô).
- be/fe phase 11: F-3 (ruff `dump_xlsx.py`), F-4 (`hgraph add` cho 71 file thật, lệnh trong báo cáo, rồi `hgraph check --changed`).

---

# Vòng r2 (2026-12-01) — kiểm F-1..F-4 + hồi quy; báo cáo đầy đủ `reports/phase-11/qa-r2.md`

QA VERDICT (phase 11, gộp r1 + r2): PASS — còn 1 việc người kiểm tay (acc 8 mở LibreOffice/Excel) và acc 10 chờ phase 12.

## Ca r2
| ID | Bước | Mong đợi | Thực tế | Bằng chứng | KQ |
|---|---|---|---|---|---|
| F1-r2-1 | broken `ce697034…`: resolve + duyệt (hash da6c3ed5) → `PUT /rows` đổi dòng 4 → `POST /runs` → `PUT /rows` đưa về → `POST /resolve` → `POST /decision` cùng hash → `POST /runs` | 409 `plan_changed` khi đã đổi; sau hoàn tác `decision` 200 `replayed:true` và state `approved`; `POST /runs` 202 | 409 `plan_changed`; resolve 0,3 s `resolved`; decision 200 `replayed:true`, state `approved`; `POST /runs` 202 (20 run), `done` 20/20, `{pass 14, fail 16, na 2, error 8, manual 4}` như r1 | `f1-setup.txt`, `f1-replay.txt`, `f1-run.txt` | PASS |
| F1-r2-2 | Người tạo (`qa-p11-uploader`) duyệt lại | 409 `reviewer_is_author` | 409 `reviewer_is_author` | `f1-neg.txt` | PASS |
| F1-r2-3 | Đổi sang plan B (hash aaf4fdc1), resolve, duyệt bằng hash cũ da6c3ed5, `POST /runs` | 409 `plan_changed` cả hai, không chạy | 409 `plan_changed` (decision) và 409 `plan_changed` (runs); state vẫn `resolved` | `f1-neg.txt` | PASS |
| F1-r2-4 | Từ plan B đưa về A, resolve, decision hash A | `approved` (không ngõ cụt) | state `approved` | `f1-neg.txt` | PASS |
| RK1-r2 | big 196 dòng `a940def6…` (hash 6b45d0a2, `PUT` đổi `confidence` dòng 5): resolve → duyệt (22 dòng đối chứng chấp nhận) → chạy | 0 `run_timeout`, 0 `resolve_missing` | resolve 927,5 s (200 run, `state` giữ `running` qua mốc 600 s, `completed` ở 927,5 s, 0 queued); chạy 200 run `done` ở 1124,9 s: `{pass 306, na 22 (hover_on_mobile), error 64 (target_unresolved)}`; 0 `run_timeout`, 0 `resolve_missing` (grep kết quả + `/rows`); 64 ô `error` = 44 ô ở 22 dòng `two-matches`/`absent-element` + 20 ô ở `items-unmatched`, đều là dòng oracle mong `error` | `f2-resolve.json`, `results-big-r2.json`, `f2.py` | PASS |
| F2-r2-2 | Huỷ run `queued` khi chốt quá hạn | run `queued` bị huỷ, không gửi thêm request | KHÔNG chạy trên stack (cấm restart nên không đổi được `CHECKLIST_RUN_SECONDS_EACH`); test dev `test_a_checklist_closed_past_its_deadline_cancels_the_runs_still_queued`, `test_a_196_row_checklist_does_not_time_out...`, resolve quá hạn: pass trên DB thật; đã đọc `cancel_queued` (`checklist_execution.py:193`: chỉ huỷ `queued`, idempotent, bắt `RunStateError`). Sau `done` của hai pha: 0 run `queued` | `r2-pytest-A.txt` | PASS (test tự động + đọc code) |
| F3-r2 | `uv run ruff check .` | chỉ còn `benchmark/vision/accuracy/run.py:292` | `Found 1 error` đúng dòng đó (E501); `git show HEAD:…/run.py` không có dòng >100 → lỗi đến từ thay đổi chưa commit của user (+16 dòng), ngoài plan | lệnh trong `qa-r2.md` | PASS |
| F4-r2 | `hgraph check`; `hgraph check --changed` | sạch; chỉ còn cảnh báo giả | `hgraph check`: 10 graph, 707 file, "Không có vấn đề". `--changed`: 24 mục = 21 đường dẫn tiền tố `auto-at-ui/` (cả 21 `hgraph which` → thuộc graph) + 3 script trong `plan/` (`live-a9.mjs`, `live-b.mjs`, `dump_xlsx.py`: script QA/khảo sát, không phải code sản phẩm) | `hgraph-changed-r2.txt` | PASS (cảnh báo giả/được giải thích) |
| HQ-r2-1 | pytest DB thật (postgres tạm + container, 0 DB skip): runs_routes + execution + resolve | xanh | 99 passed, 0 skipped | `r2-pytest-A.txt` | PASS |
| HQ-r2-2 | `tests/test_checklist_*.py`, `test_qa_p0*.py`, `test_run_use_cases.py`, `test_temporal_cancellation.py`, `test_config.py` | xanh | 1016 passed, 4 skipped (3 node không có, 1 `CHECKLIST_SAMPLE_XLSX`), 3 xfailed, 2 failed: `test_checklist_bridge::test_a_real_claude_process…` (cần tiến trình claude thật, lỗi đã biết, dev cũng gặp) và `test_checklist_phase10_qa::test_qa_dump_sources_for_the_worker_check` (`OSError: Read-only file system` do QA mount repo `:ro`; test chỉ ghi file mẫu vào `.pytest-artifacts/phase-10`, dev chạy xanh trên mount ghi được — lỗi môi trường QA, không phải sản phẩm) | `r2-pytest-B.txt` | PASS (kèm 2 ngoại lệ giải thích) |
| HQ-r2-3 | Oracle `/checklist` sau F-2: PUT đổi confidence, resolve (95,7 s), duyệt, chạy (122,6 s) | 40/40 khớp | `MISMATCHES 0 worker_busy_cells 0`; `{pass 32, na 2, error 6, agent_advisory 1, manual 3}` | `compare-correct-r2.txt` | PASS |

## Phán quyết acceptance (gộp r1 + r2)
| Acc | KQ | Ghi chú |
|---|---|---|
| 1 Đọc file | PASS | r1; ca file thật `CHECKLIST_SAMPLE_XLSX` vẫn skip |
| 2 Phân tích | PASS | r1 |
| 3 Cổng duyệt | PASS | F-1 đã sửa (F1-r2-1..4) |
| 4 Spec sinh ra | PASS | r1 |
| 5 Kết quả theo dòng | PASS | r1 + oracle 40/40 sau F-2 |
| 6 Oracle | PASS | r1 + HQ-r2-3 |
| 7 Dòng agent | PASS | r1 (+ 1 phiên agent trong lượt oracle r2: `agent_advisory`) |
| 8 Xuất xlsx | PASS (tự động); mở tay LibreOffice/Excel CHƯA làm | việc người kiểm tay, không có `soffice` |
| 9 Dashboard | PASS | r1 |
| 10 Chạy thật | chờ phase 12 | |
| 11 Cổng chất lượng | PASS | F-3 và F-4 đã sạch như bảng trên; 1 lỗi ruff sẵn có ngoài plan |

## Thời gian đo r2 (196 dòng, 200 run, 2 run đồng thời)
| Pha | Thực tế | Hạn tính ra |
|---|---|---|
| Resolve | 927,5 s (~4,6 s/run) | 600 + ceil(200/2)×30 = 3600 s |
| Chạy chấm điểm | 1124,9 s | 3600 s |

Hạn mới dư gấp ~3,2 lần so với pha dài nhất. Chú ý: ở tốc độ này mỗi pha ~15–19 phút cho 196 dòng; không có timeout nhưng người dùng chờ lâu (không phải lỗi, lưu ý cho phase 12).

## Chưa test được (r2)
- Mở xlsx bằng LibreOffice/Excel (acc 8): người kiểm tay.
- Huỷ run `queued` quá hạn trên stack: không đổi được hạn khi không restart container; chỉ test tự động + đọc code.
- `test_checklist_bridge` thật (cần claude process thật) và `test_qa_dump_sources_for_the_worker_check` (mount `:ro`, không chạy lại).
- Acc 10 (phase 12). Stress test: phép đo 196 dòng ở trên chính là stress.
