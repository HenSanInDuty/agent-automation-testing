STATUS: PASS

# Leader review phase 1 (r1)

VERDICT: PASS
CONVENTION: AGENTS.md (Code organization rules, Required checks), docs/code-standards.md (tro ve AGENTS.md); repo khong co docs/api-conventions.md. Khop: route chi goi use case (session mo o dependencies/checklists.py), config.py la noi doc env, contract o packages/contracts, chi uv.
GRAPH: `hgraph check --changed` -> chi [uncovered-changed] (file moi + 5 file tracked false positive da biet; them tests/test_checklist_phase1_qa.py cua QA). Khong drift/stale. File moi da vao graph: khong (graph lap o phase 11, dung plan).

BLOCKING: khong co.

Checklist
1. Acceptance 1: dat. tests/test_checklist_xlsx.py:58 oracle 196 dong / 35 o gop / 1000 hang trong; :74 dong trong ngoai vung gop khong dien; tu choi parametrize (:280) + UTF-16 DOCTYPE (test_checklist_upload.py:170), ratio, externalLinks, macro, 5 MB, khong phai zip. Ca file that: BO QUA (test_checklist_xlsx.py:431), dev ghi ro.
2. Blast radius: bon file sua chi them (router +2, config +12, rustfs +61, models +131); khong doi chu ky cu.
3. Public contract: them contract checklist, 8 config key, 6 route; khong doi cai cu. Response khop bang API plan.md (them 200 khi goi lai, da neu ro).
4. DB: migration d1f3a5c7e9b2, down_revision c8d0e2f4a6b8 dung, downgrade drop dung thu tu, index tung phan dung WHERE, chi bang moi, khong backfill/lock. Dev da chay up/down/up tren DB dung mot lan.
5. An toan file: infolist truoc giai nen (entries, tong, ratio, vbaProject, externalLinks, encrypted, trung ten); moi entry doc read(cap+1); DOCTYPE/ENTITY quet tho theo 5 encoding tren .xml/.rels/.vml; content-type macro; chan body o route truoc khi Starlette ghi dia. Khong thay lo.
6. Test: co duong loi va bien; khong assert rong.
7. Lint/test: toi chay `uv run ruff check apps packages tests migrations` -> All checks passed. `pytest tests/test_checklist_{xlsx,upload,routes}.py` -> 55 passed, 50 skipped (50 test can DB; cong fixture 55437 khong toi duoc tren may nay, nhu dev da neu). Phan DB-backed (route, migration, repo) toi dua vao output cua dev (104 passed 1 skipped voi DB tam), chua tu chay lai. pyproject.toml/uv.lock khong doi.
8. Scope: trong "File lien quan" + ngoai le plan; dump_xlsx.py va run.py bo qua. Dev tu neu su co `git stash` + pop (da phuc hoi; ghi nhan).
9. CONTEXT_CHECK va GRAPH_UPDATE co trong bao cao dev.

Quyet dinh dev tu chot
- ColumnMap 0-based + header_row bat buoc: plan/phase khong quy dinh hinh dang; hop le, khop "cot trong pham vi sheet, vai tro bat buoc du". Phase 4 phai dung dung dang nay.
- Khong co vai tro `note`: khong lech phase (sau bang khong co cot ghi chu; o khong map thi khong bao gio doc/gui nen acceptance 2 va 4 van dung). Luu y phase 3/4: test marker "ghi chu" nen dat o cot khong map.
- String(64) thay char(64): theo convention repo, chap nhan.
- class_counts can `row_class` trong RowPlan (phase 3).

Over-engineering (ponytail): khong co delete/yagni/stdlib/native, khong dependency moi.
OPTIONAL
- apps/control-plane/api/v1/dependencies/checklists.py:22: shrink: `checklist_correlation_id` lap `vision_policy_correlation_id` (dependencies/vision.py:66). Dung lai neu cung ngu nghia.
- apps/control-plane/api/v1/routes/checklists.py:_read_form: shrink: ~20 dong boc `receive`; can giu vi neu bo Starlette ghi ca body ra dia, chi ghi chu.
- application/checklist_upload.py: `existing =self._repository...` thieu khoang trang (ruff check khong bat).
- Phat hien ngoai pham vi cua dev: CORS thieu DELETE (main.py), docs/api-examples.md cho phase 11.
EVIDENCE: cac lenh tren; ruff sach; pytest 55 passed / 50 skipped (DB khong toi duoc); hgraph chi uncovered-changed.
