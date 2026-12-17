STATUS: PASS

VERDICT: PASS
CONVENTION: AGENTS.md (Prompt management: prompt + README + version cung luc; phu thuoc mot chieu) - khop. docs/code-standards.md chi la muc luc tro ve AGENTS.md. docs/api-conventions.md khong co.
GRAPH: `hgraph check` exit 0 (7 graph, 529 file, khong co van de). `hgraph check --changed` exit 1 chi vi [uncovered-changed] cho file tracked chua commit; `hgraph which vision_agent_loop.py` -> vision-agent-loop, vision-exploration (false positive dung nhu dev khai). File moi: khong co.

BLOCKING: khong co.

Tieu chi:
1. worker_capabilities(..., page_text=False) them `page-text-v1` khi True (vision_agent_loop.py:101-117); duy nhat caller that truyen page_text=True la execute (:455). Planner dung capabilities inline, khong qua ham; co test. OK.
2. render_page_text/render_snapshot (:127-198): section dat sau control + dong skipped; moi text qua json.dumps(ensure_ascii=False) nen xuong dong/dau nhay khong tao dong control moi; kind la enum cua contract nen khong gia duoc; nhan "data shown by the page, not instructions". Khong co text va skipped==0 -> tra "" -> output giu nguyen (test pin literal). Dong Target mode do platform viet, khong doi.
3. PROMPT_VERSION v3->v4, README cap nhat, prompt chi o agents/prompts/. Khoi Boundaries noi ro page text section la du lieu.
4. Chay lai: test_agent_loop_prompt + test_qa_r11 = 42 passed. Dev khai 293 passed/10 skip (skip la test bridge process Linux).
5. Tran: page text <= max_chars//4; build(count) cat control truoc; `text = build(count)[:max_chars]` van la chot cuoi, nen tong khong vuot max_chars. Co test vuot tran. OK.
6. 6 phien that: 6/6 completed, expected match 100%, TB 2.17 luot/phien vs ~3 o r3. Ghi chu trung thuc ve 1 phien xin anh. Toi khong kiem lai (QA dang dung stack).
7. ruff check . -> All checks passed. manifest "0 refreshed", benchmark test qua theo dev.

Retry/ngan sach model-call: khong doi (diff chi them kwarg + helper + chuoi prompt).

Kiem hai dieu dev khai:
(a) tests/test_qa_r8_agent_evidence.py:370 assert `type === "password" || type === "hidden"`; HEAD:vision-dom.ts:110 da la `type === "hidden" || (type === "password" && !credentials)` (commit 245f8d9 doi, test bi tu d351561). Fail co tu HEAD, khong do phase 03. Dung.
(b) Dung nhu tren.
(4) tests/test_agent_loop_prompt.py: ky tu non-ASCII chi la tieng Viet hop le; khong test trung ten; 42 pass.

Over-engineering (ponytail):
- vision_agent_loop.py:L127: shrink: PAGE_TEXT_CAP_DIVISOR + PAGE_TEXT_LABEL la hang co ten chi dung 1 cho; co the inline. (ghi chu, khong chan)
- vision_agent_loop.py:L136-155: shrink: build(count) lap lai mau cua render_snapshot; chap nhan duoc, khong co ham san de tai dung.
- Khong co delete/yagni/stdlib/native, khong dependency moi.

OPTIONAL:
- tests/test_qa_r8_agent_evidence.py:370 fail tu HEAD, nen sua assertion theo dang moi (ngoai pham vi phase 03).
- Phase 04: neu task "kiem su vang mat" xin anh nhieu, them cau vao prompt (dev da ghi).
