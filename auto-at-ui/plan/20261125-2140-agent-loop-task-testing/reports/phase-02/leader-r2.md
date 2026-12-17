STATUS: FAIL

# Phase 02 - leader review r2 (delta F1)

## BLOCKING
- workers/playwright/src/vision-dom.ts:34-40 (PAGE_TEXT_SENSITIVE, flag "iu") - khong tuong duong `_SENSITIVE_LOCATOR` (vision.py:227) o case-folding: Python `(?i)i` khop U+0130 (I cham tren) va U+0131 (i khong cham); JS `/i/iu` KHONG khop hai ky tu nay (gap hoa-thuong don gian theo Unicode). Hai tu khoa co chu "i": `authorization`, `api[_ -]?key`.
  Kich ban hong: paragraph/alert "authorızation failed" (U+0131), "authorİzation", "apı key". Worker: safeLocatorValue (ASCII) khong bat, PAGE_TEXT_SENSITIVE khong bat -> giu, vao page_text. Python `CodexPageTextItem` -> REJECT (da chay). Ket qua: mat ca observation - dung loi F1 dev vua sua, chi khac ky tu. Da kiem thuc te:
  `CodexPageTextItem(kind="alert", text=s)`: "authorızation failed" REJECT, "authorİzation" REJECT, "apı key" REJECT, "ok" ACCEPT; JS regex `.test`: ca ba -> false.
  Sua goi y: them U+0130/U+0131 vao lop `i` (vd thay `i` trong tu khoa bang `[iİı]`), hoac bo han: loc bo muc chua ky tu ngoai ASCII khop `\p{L}` dac biet; them hai mau vao samples.json (worker_keeps khong chua, python_accepts=false).

## Doi chieu tung nhanh (chay fuzz toan bo codepoint, Python 3 vs Node)
- `\w` Python = `[\p{L}\p{N}_]` TS: 0 sai khac (0..10FFFF). Lookaround thay `\b`: dung vi tu khoa/so luon bat dau-ket thuc bang ky tu word.
- `\d` Python = `\p{Nd}`: 0 sai khac.
- Case-fold cho moi chu cai a-z va tung chu trong tu khoa: chi U+0130, U+0131 (chu i) lech; K Kelvin U+212A va s dai U+017F khop dung o ca hai.
- Email, https?://, [redacted]: tuong duong (cung \w, [a-z] voi iu). Mark ket hop (password + U+0301): Python \b khop, TS lookahead khop (mark khong thuoc W) - ca hai bat.
- `passwordé`: TS chat hon Python, chap nhan.

## Cac muc khac
2. `safeLocatorValue` (vision-contract.ts:23) khong doi; duong ten element (vision-contract.ts:147, vision-dom.ts) khong dung pageTextSafe -> planner v4 giu nguyen byte. OK.
3. Thu muc `fixtures/vision-page-text-v1/` cung kieu thu muc theo contract nhu `vision-locator-v1/`, `vision-worker-v4/`; vision.spec.ts chi doc 2 thu muc tuong minh, exporter khong quet fixtures -> khong bi quet nham. OK.
4. Route `/page-text-samples` chi nam trong `src/fixtures/agent-loop-target.ts` (file fixture test). OK.
5. Over-engineering: khong co delete:/yagni:/stdlib:/native:. shrink: vision-dom.ts:34-40 - mot regex Unicode thu cong song song voi safeLocatorValue; chap nhan duoc, nhung la khoang doi cho den khi sua chung safeLocatorValue (xem y kien).
6. Diff graph playwright-vision-worker.md 102+/95-: chi do sync (doi ngay `updated`, them muc `qa-page-text.spec.ts` role test, xep lai thu tu danh sach caller, them qa-page-text.spec.ts vao caller cua vision-contract/vision-operations) va README 1 dong. Khong co thay doi y nghia khac. OK.

## Y kien ngoai pham vi (mot dong)
Lech ASCII/Unicode o ten element (`vision-contract.ts:23-25`) la co that va anh huong planner v4; nen sua rieng, co ADR/phase rieng vi doi byte planner.

## Evidence
- uv run ruff check . -> All checks passed!
- cd workers/playwright && npm.cmd run typecheck -> tsc --noEmit, khong loi
- CODEX_BRIDGE_ENABLED=false uv run pytest tests/test_codex_bridge_contracts.py tests/test_vision_worker_contracts.py tests/test_codex_bridge_benchmark.py -q -> 108 passed, 3 skipped in 0.89s
- hgraph check -> 7 graph, 529 file source, khong co van de
- Fuzz: python re vs node RegExp tren moi codepoint cho \w, \d, va case-fold tung chu cai (ket qua o tren).
