STATUS: PASS

# Phase 16 (B3) - review r1 (leader)

VERDICT: PASS
CONVENTION: AGENTS.md + docs/code-standards.md (chi muc); repo khong co docs/api-conventions.md. Khop: thay doi hanh vi kem test, uv, khong .env/token trong repo, khong dependency moi (chi httpx da co).
GRAPH: hgraph check = 8 graph, 560 file source, khong co van de. hgraph which: scripts/run_agent_task_draft_e2e.py thuoc task-ui-stability; tests/test_agent_task_draft_e2e.py thuoc agent-task-draft; stability.py thuoc task-ui-stability. File moi da vao graph: co. agent-task-draft.md liet ke du file moi phase 08-16.

BLOCKING: khong co.

## (1) Bao cao vs du lieu that (.pytest-artifacts/task-draft-e2e/r2/)
Khop (state.json, events.jsonl, summary.json):
- ID phien/draft/run dau cua login/todo/search, marker 3833cd17/ea7cbb7a, ca b (b3f35d33 passed roi b4de3ea8 failed, "Playwright Test reported a failure."), ca j (e2e-2 broken-first failed), ca c (bdea0c32, 409 assessment_inconsistent): dung.
- Chay lai: state.json co dung 5+5+5 run via POST /api/v1/runs, tat ca passed; summary.json reruns 5/5 x3 stable true.
- So ung vien: login 3, todo 3, search 2; model calls 2/phien; 12 phien trong state (+5 phien cu o history): dung.
- events.jsonl: ca a,c,d,e,f,g,h,i,j,def deu ok true o lan cuoi; 3 dong ok false (g, bj lan 1 assessment_inconsistent; def 200 thay 201) khop phan "chay khong sach" cua bao cao.
Lech nho (khong anh huong ket luan):
- summary.json: positives 6, achieved 6, drafts_created 6; bao cao: 8/8 achieved co ung vien, 7/7 draft. Khac mau so (summary khong tinh e2e-0/e2e-c/marker lan hai).
- Bao cao "16 chay lai + ca (b)": state co 15 chay lai + 1 broken; 16 gom ca (b).
- Ca (b) chi chung minh status failed, khong chung minh ly do la assertion chu ket qua (summary chung chung); gian tiep nhung hop ly.
- Ca (e): 404 vua la tu choi vua la khong tim thay; test DB co kiem draft con pending_review nen du.
Toi khong tai chay DB/stack; phan quet psql/artifact chi doc duoc qua events (khong chua gia tri, dung thiet ke).

## (2) Tieu chi 1-8
1 dat (3/3). 2 dat (15/15 qua API; search xem F4). 3 dat a-j (i theo quyet dinh user; locator_unavailable o ca DB test_i). 4 dat theo bao cao (bon noi khai bao + cot chu tu do user chap nhan o 15c; artifact khong thanh vien la). 4b dat qua GET .../inputs (dashboard image cu; phase cho phep "hoac"). 5 dat. 6 co so lieu, ghi gioi han fixture. 7: nhom test ghi trong bao cao; ruff check toan repo KHONG sach do E501 ngoai phase (muc 6). 8 dat.

## (3) Test tu dong
- Ghim danh sach: test_the_script_pins_the_same_places_as_the_phase_14_scan so bang (==) DECLARED_* cua script voi ALLOWED_* cua test phase 14: them/bot mot noi o mot phia la fail. test_the_chain_...values_sit_only_where_declared quet moi bang (where_is) va assert unexpected_places == [] va missing_places == []: cot moi chua gia tri thi fail. test_a_value_stored_anywhere_else_makes_the_pinned_scan_fail chung minh bang ca am (ghi gia tri vao audit_events.actor). Dap ung AC3.
- Khong goi model: dung fixture world cua test_agent_task_draft_routes (phien/DB gia, Preflight stub), khong trinh duyet, khong client model/bridge.
- Test khong rong; ca am co nothing_written (dem bang truoc/sau); rerun_summary co bien dung 0,9, rong, tron loi.
- Gioi han: ca (b) khong co test tu dong (can trinh duyet, docstring noi ro); chi test patch_fixture_source + api_rerun.

## (4) An toan script
- Khong co down -v, khong prune; chi docker rm -f auto-at-ui-task-target-e2e (container cua script, lenh teardown), create/cp/start container thu hai, exec wget toi fixture, exec psql chi SELECT.
- Khong sua benchmarks/targets/task-ui/server.mjs: doc, va ban sao vao run.out/server-e2e.mjs roi docker cp vao container rieng; thieu anchor la loi cung (co test). git status khong liet ke server.mjs.
- Co vision_owned_test_target: chi doi project phu "Task UI e2e*" (ca g), bat lai trong finally. Project "Task UI fixture" chi doc co. ensure_project ep co true len project phu (scratch, chap nhan).
- Che do pha (__mode) luon tra ve set_mode() trong finally o ca b/j/g; reset_all dua hai fixture ve lanh khi setup.
- Rac: container thu hai ben cho toi khi teardown; script chet giua chung thi container con lai (ten co dinh, setup tai dung nen khong nhan doi). Bao cao r2 ghi da don. Du lieu project/phien r1/r2 con trong DB stack (ghi ro o bao cao).
- Nho (optional): cmd_setup truyen patched.relative_to(ROOT) cho docker cp ma docker() khong dat cwd, nen chi dung khi CWD la repo root; nen truyen duong dan tuyet doi.

## (5) F5 - danh gia
Xac nhan bang code: agent_task_renderer._candidate_lines (apps/control-plane/application/agent_task_renderer.py:61-75) ghep nguyen van verified_text cua phien lam assertion; _body thay gia tri nguoi yeu cau vao buoc type nhung khong dong toi ung vien. Hai gia tri khac nhau (chi can cung do dai) thi test assert chu chua gia tri cu cua agent va failed. Du lieu that: draft 81267bb8, run ea7cbb7a (marker) failed.
- Muc do: trung binh, fail-safe (false negative, KHONG pass nham, khong lo gia tri). Khong chan ket luan phase 16: ba test chinh (nhap dung gia tri task) 15/15 passed; marker la phep tham do dieu kien "gia tri chi nhap luc xin draft".
- He qua can ghi: (a) "gia tri chi nhap luc xin draft thi vang o DB phien" dung nhung chuoi do chua cho test chay duoc khi gia tri khac task; (b) voi FE that, nguoi yeu cau thuong nhap gia tri khac, test sinh ra se failed sai cho; phai ghi la gioi han da biet trong ADR-047 (Rui ro) va bao cao cuoi.
- Huong sua (chi de xuat, phase sau): o phase 10 (worker, noi biet chinh xac chu go) danh dau ung vien verified_text co chua gia tri go (co derived_from_typed, khong luu gia tri); renderer hoac (i) loai ung vien do va neu trong stop_conditions, hoac (ii) thay doan trung bang gia tri nguoi yeu cau luc render (can offset). (i) re hon, khong doi chinh sach redaction, chi them 1 co vao contract phase 10; can user duyet vi dung contract.
F4 (search chi assert ten dieu khien): no da biet, nhat quan voi bao cao; khong chan.

## (6) E501 benchmark/vision/accuracy/run.py:292
KHONG thuoc phase 16. git diff cho thay dong 292 la docstring ham moi retain_panels (+16 dong, ADR-043) chua commit; git log file: lan sua gan nhat d351561 va 8e58cfa (phase cu). Dong dai 104 ky tu. Chu cua phan ADR-043 can sua truoc commit. He qua: tieu chi 7 "ruff check ." chua xanh toan repo cho toi khi sua; cac file phase 16 sach.

## Over-engineering (ponytail-review)
Khong co delete/yagni/stdlib/native, khong dependency moi ngoai plan, nen khong FAIL.
- scripts/run_agent_task_draft_e2e.py:182 (patch_fixture_source): shrink: va server.mjs bang anchor chuoi trong container thu hai de co che do pha. Phase cho phep khi ca b can; chap nhan, nhung server.mjs doi thi anchor vo (co test canh bao). Dai han: them /__mode vao fixture that o phase rieng.
- scripts/run_agent_task_draft_e2e.py (865 dong): shrink: mot script nhieu lenh con; chap nhan, khong de xuat tach.
- tests/test_agent_task_draft_e2e.py test_project_suffix_renames_only_the_two_scratch_projects: shrink: cac dong monkeypatch.setattr(e2e, X, e2e.X) tu gan de khoi phuc global; hop le. Ghi chu.
- benchmark/task_ui/stability.py:190 rerun_summary: dung co (mot ham, dung _rate va STABLE_THRESHOLD san co, khong doi cong thuc cu, 5 ca test).
Ngoai diff phase: khong co goi y.

## Evidence (host, 2026-11-28)
- ruff check cho scripts/run_agent_task_draft_e2e.py, tests/test_agent_task_draft_e2e.py, benchmark/task_ui, tests/test_task_stability.py: All checks passed!
- ruff check . (toan repo): Found 1 error, E501 benchmark/vision/accuracy/run.py:292 (docstring retain_panels, ngoai phase 16).
- CODEX_BRIDGE_ENABLED=false uv run pytest tests/test_agent_task_draft_e2e.py tests/test_task_stability.py -q -p no:cacheprovider: 53 passed, 18 skipped, 1 error. 18 skip = ca DB (127.0.0.1:55437 khong toi duoc tu host); 1 error = PermissionError khi ghi thu muc pytest-of-hen trong TEMP (moi truong host, khong phai code).
- Chay lai test_files_containing voi --basetemp trong scratchpad: 1 passed.
- hgraph check: 8 graph, 560 file source, khong co van de.
- Ca DB (18) khong tai chay o day; bao cao r2 ghi 70 passed (e2e + task_stability) tren container postgres tam, 882 va 344 passed cho nhom 08-15c va 02-10: toi khong tai xac minh cac so nay.

## Yeu cau cho phien chinh
1. Quyet F5 (nen mo phase sua, can user duyet vi dung contract phase 10) va ghi F4/F5 lam gioi han vao ket luan phase 16 va ADR-047.
2. Chu cua hunk retain_panels (ADR-043) sua E501 truoc khi commit de ruff check . xanh.
3. Thong nhat mau so (6 vs 8 phien achieved) giua bao cao cuoi va summary.json.
