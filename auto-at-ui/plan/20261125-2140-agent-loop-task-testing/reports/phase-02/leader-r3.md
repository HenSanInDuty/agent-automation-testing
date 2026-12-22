STATUS: PASS

# Phase 02 - leader review r3 (delta)

BLOCKING r2 (U+0130/U+0131 lech case-fold): da sua dung. vision-dom.ts:42-43 `pageTextSafe` = safeLocatorValue(...) && !PAGE_TEXT_SENSITIVE.test(text.replace(/[İı]/g,"i")).

1. Fuzz: Python `(?i)<letter>` fullmatch tren moi codepoint (tru surrogate) cho 26 chu a-z, so voi JS `/^<letter>$/iu` ap len ky tu da qua replace(/[İı]/g,"i") -> 0 miss (toan bo tu khoa + [a-z] cua email). Truoc do chi U+0130/U+0131 lech; nay khong con. Cac nhanh \w, \d da fuzz o r2 (0 lech), khong doi.
2. Ban sao chuan hoa chi dung trong .test(); `text` goc khong bi gan lai, item.text tra ve van la ban goc (replace tra chuoi moi). Khong ro ri vao page_text.
3. safeLocatorValue / vision-contract.ts khong doi (git diff vision-contract.ts = 0 dong); duong ten element khong dung pageTextSafe.
4. Over-engineering: khong co delete:/yagni:/stdlib:/native:. Diff vong nay 1 dong replace + 4 mau; shrink: khong co.
samples.json: de nhu cac fixture JSON anh em, khong can hgraph add (graph chi phu source).

## Evidence
- uv run ruff check . -> All checks passed!
- npm.cmd run typecheck -> tsc --noEmit, khong loi
- CODEX_BRIDGE_ENABLED=false uv run pytest tests/test_codex_bridge_contracts.py tests/test_vision_worker_contracts.py tests/test_qa_p2_page_text.py tests/test_codex_bridge_benchmark.py -q -> 139 passed, 3 skipped in 0.93s
- hgraph check -> 7 graph, 529 file source, khong co van de
- fuzz node/python: "misses 0"
