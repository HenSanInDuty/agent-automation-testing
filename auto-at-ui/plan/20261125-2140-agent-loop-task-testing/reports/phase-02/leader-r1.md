STATUS: PASS

# Phase 02 - leader review r1

CONVENTION: AGENTS.md (contracts in packages/contracts, tests with each change) - khop. code-standards.md chi tro AGENTS.md.
GRAPH: `hgraph check` -> "Khong co van de" (7 graph, 527 file). `--changed` khong chay lai (loi gia da biet); dev chung minh bang `hgraph which`. File moi duy nhat la fixture JSON, khong thuoc graph (nhu fixture anh em).

BLOCKING: khong co.

## Diem soi
1. Byte/hash: model Python bo page_text/page_text_truncated/page_text_skipped khi mac dinh (model_serializer wrap, codex_bridge.py). Moi noi hash/do byte o control plane tinh tren model Python (canonical_bytes(bound.observation) trong codex_candidates.py, vision_agent_loop.py:536; spool/codex_exploration parse model_validate_json roi moi serialize). Khong thay noi hash JSON tho cua worker. Cach hieu tieu chi 3 (mac dinh rong o JSON tho worker, vang mat sau parse Python) chap nhan duoc; worker da chua byte cho 3 truong mac dinh. Hash codex-dom-v11 duoc test co dinh (qua). Planner v4 khong xin capability nen worker khong thu chu.
2. Loc nhay cam: chay TRONG worker truoc khi tra ve - vision-dom.ts collectPageText goi safeLocatorValue(item.text, 320) roi moi dua vao items; muc bi loai chi tang bo dem. Co ownedTestTarget khong duoc tham chieu trong collectPageText nen khong noi. Thu thap loai SCRIPT/STYLE/NOSCRIPT/TEMPLATE/INPUT/TEXTAREA/SELECT/BUTTON..., contenteditable, aria-hidden, checkVisibility (display/visibility/opacity), 1px, lech man hinh. validateVision TS (vision-contract.ts:147) khong de quy vao page_text chi la thieu lop phong thu thu hai (fixture rejected), khong phai lo hong: lop loc chinh o worker (vision-dom.ts, vong loc cuoi collectPageText) + validator Python CodexPageTextItem.safe_text o control plane. Phan: KHONG blocking. Goi y: phase sau them check de quy page_text vao vision-contract.ts + fixture rejected.
3. Tran: 24 muc / 160 ky tu (cat them "...") / 4096 byte o worker va o Python (max_length + validator byte). Vuot max_bytes observation: vong while kept.pop() bo chu truoc, element giu nguyen, dat co truncated. Spec "page text is capped" phu 30 doan, tran 4096 byte, max_bytes nho (theo bao cao dev: 87 spec qua; toi khong chay Playwright theo yeu cau).
4. export_vision_worker.py --check exit 0 (ban sinh khop).
5. Khong dung render_snapshot, prompt, vision_agent_loop.py, codex_exploration.py, danh sach tu nhay cam, step_deadline: diff chi 11 file + 1 fixture, deu trong "File lien quan".

## Over-engineering (ponytail)
- codex_bridge.py (CodexDomObservation.bounded): shrink: kiem tra tong 4096 byte o Python song song voi worker; la rang buoc contract nen giu duoc.
- vision-dom.ts (PAGE_TEXT_SCAN=64, PAGE_TEXT_NODES=400): shrink: hai tran phu ngoai ba tran da chot; hop ly chan trang lon, da co ghi chu ponytail.
- Khong co delete:/yagni:/stdlib:/native:, khong dependency moi.

## Evidence
- uv run ruff check . -> All checks passed!
- CODEX_BRIDGE_ENABLED=false uv run pytest tests/test_vision_worker_contracts.py tests/test_codex_bridge_contracts.py tests/test_vision_dom_transport.py tests/test_codex_bridge_benchmark.py -q -> 133 passed, 3 skipped in 1.41s
- uv run python packages/contracts/export_vision_worker.py --check -> exit 0
- cd workers/playwright && npm.cmd run typecheck -> tsc --noEmit, khong loi
- hgraph check -> khong co van de

## OPTIONAL
- Cat chu dai khong dat page_text_truncated (dev da ghi); on vi co "...".
- Noi dung ADR muc 9 khong doc sau; dev bao co.
