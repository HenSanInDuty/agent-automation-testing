STATUS: PASS

# Phase 8 - leader r1

VERDICT: PASS
CONVENTION: AGENTS.md, docs/code-standards.md (chi muc), docs/architecture.md "Governed generation experience" - khop: dashboard chi phan anh 404/409 `code` cua control plane, khong quyet dinh quyen (nut chi la goi y, server van tu choi). Repo khong co api-conventions.md.
GRAPH: `hgraph check vision-dashboard` -> "Khong co van de."; 7 file moi da vao graph: co. CONTEXT_CHECK va GRAPH_UPDATE deu co trong bao cao developer.

BLOCKING: khong co.

Doi chieu tung diem yeu cau
- API that: `DecisionRequest.accept_unresolved` (checklist_runs.py:42), `RunsRequest.only_failed_batches` (:61), 422 `transfer_not_acknowledged` / `plan_rejected` (checklist_analysis.py:100-113) khop client + `reviewErrorView`. `checkKinds` (10 gia tri) khop `CheckKind` o packages/contracts/src/auto_at/contracts/checklist_analysis.py:19-30. `analysisTarget` khop `ANALYSIS_MODEL = "claude-opus-5-5"` (:49).
- Quyen: khong co logic quyen o trinh duyet; `actionsFor` chi bat/tat nut theo state/dirty/plan_hash, 409 `reviewer_is_author` hien nguyen thong bao server.
- XSS: grep `dangerouslySetInnerHTML` trong checklists/ va model = 0; html_excerpt/name/message render dang text qua `clip(...,200)`.
- Poll: page.tsx effect poll co `clearInterval` trong cleanup, co `disposed` chan setState sau unmount, `polling` ref chan chong tick; chi poll `/analysis`, `/resolve`, `/results` (shouldPollChecklist).
- Poll khong ghi de chinh sua: drafts la state rieng, `reload` chi thay `rows`; `withoutSaved` chi xoa draft con bang ban da gui.
- aria-label kem so dong: review-table.tsx (Class of row N, Open row N), row-sheet.tsx (moi select/input/textarea), result-matrix.tsx (screenshot/run/agent).
- So dat: `summarizeResults` chi dem `pass`; `agent_advisory` co nhan "Not counted as passed." + test.
- Pham vi: khong co file backend; file phase 4 chi sua kieu/them theo ngoai le plan. Khong dependency moi. `<img>` giong artifacts-section.
- Test: bay trang thai, 18 ma 409, diff/undo, poll dung, clip theo ky tu co trong test model.

Over-engineering (ponytail-review)
- checklist-review-model.ts (`Actions.download`, `download: state === "done"`): yagni: truong khong co noi dung (page dung `state === "done"` truc tiep, chi test doc). Bo truong hoac dung no trong page. -> shrink, khong chan.
- checklist-review-model.ts (`withField`): shrink: chi la `{...plan, ...patch}`, 3 cho dung trong row-sheet; co the viet thang. Khong chan.
- Khong co dependency moi, khong co delete:/stdlib:/native: can FAIL. Cac export phu (`relevant`, `planGap`, `joinResults`, `cellNote`...) deu co noi dung va test.

Y kien ve cac diem developer neu
- Hang provider/model mirror: chap nhan (khop contract, gia tri server uu tien). Rui ro troi khi contract doi; goi y (ngoai phase) backend tra 2 truong ngay o `state: none` roi bo hang.
- So run = `batches_total` cua resolve: chap nhan cho phase nay, da ghi rui ro. QA doi chieu so run that khi duyet/chay; neu phase 9/10 doi cach chia lo cham diem thi phai chinh. Khong chan.
- Chuoi UI tieng Anh: khop dashboard hien co. Chap nhan; can tieng Viet thi doi sau.

OPTIONAL
- Muc "mot luot di tren stack that" chua co (developer de QA); tieu chi xong cua phase con muc nay - QA phai hoan thanh.
- `hgraph check --changed` co 128 uncovered file cua phase khac/phase 4 (da giai thich; phase 11 lap graph checklist-dashboard).

EVIDENCE
- `node --experimental-strip-types --test app/checklist-review-model.test.ts` -> tests 20, pass 20, fail 0.
- `tsc --noEmit` (apps/dashboard) -> exit 0.
- eslint: khong chay lai duoc (khong co binary trong apps/dashboard/node_modules); lay ket qua developer (exit 0), chua tu xac minh.
- `hgraph check vision-dashboard` -> "Khong co van de."
- Khong chay spec Playwright (QA song song), khong dung container/next dev.
