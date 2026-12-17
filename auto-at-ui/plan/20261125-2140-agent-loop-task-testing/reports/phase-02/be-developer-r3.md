STATUS: DONE

# Phase 02 vòng 3 — sửa F3 (worker giữ chữ có İ/ı mà Python từ chối)

CONTEXT_CHECK: ok
- conventions: `auto-at-ui/AGENTS.md` (đã đọc), `docs/code-standards.md` (theo brief, không mở lại vì prompt giới hạn phạm vi); convention phase-02 là `reports/phase-02/leader-r2.md`.
- graphs: `playwright-vision-worker` (đọc qua brief; `vision-dom.ts` thuộc graph này).
- blast radius: 21 file phụ thuộc depth 2 (hgraph brief); thay đổi chỉ là nội bộ một hàm, không đổi export/contract.

## Nguyên nhân
`workers/playwright/src/vision-dom.ts` `PAGE_TEXT_SENSITIVE` dùng cờ `iu` của JS: không gập `İ` (U+0130) và `ı` (U+0131) về `i`. Python `re.IGNORECASE` (`_SENSITIVE_LOCATOR`, `vision.py:227`) thì gập. Kết quả: `apİ key`, `cookıe`, `authorızatıon failed` lọt khỏi bộ lọc worker, `CodexPageTextItem` từ chối, control plane mất observation.

## Impact inventory
### Database
Database: không đụng.

### File & contract
- `workers/playwright/src/vision-dom.ts` (sửa, dòng 40-43): thêm `.replace(/[İı]/g, "i")` lên BẢN SAO trước `PAGE_TEXT_SENSITIVE.test`. `safeLocatorValue`, đường tên element, `vision-contract.ts`, Python nguồn: không đổi. Chữ trả về trong `page_text` giữ nguyên bản gốc.
- `packages/contracts/fixtures/vision-page-text-v1/samples.json` (sửa): thêm 4 mẫu, dòng 18-21:
  - `apİ key`, `cookıe`, `authorızatıon failed`: `worker_keeps=false`, `python_accepts=false`.
  - `Işık açık` (I + ş + ı + k + a + ç + ı + k): `worker_keeps=true`, `python_accepts=true`.
- `benchmark/vision/codex/manifest.json` (sửa qua `refresh_manifest.py`): cập nhật sha của `vision-dom.ts`. Không sửa tay.
- Caller: không có hàm nào đổi chữ ký. `pageTextSafe` là hàm cục bộ, chỉ gọi ở `vision-dom.ts:89` (dòng `if (!pageTextSafe(item.text))`).
- Đếm mẫu: `vision-agent-mode.spec.ts:550-555`, `tests/test_codex_bridge_contracts.py:254-269`, `fixtures/agent-loop-target.ts:100-104` đều đọc file, không hard-code số 14. Không cần sửa spec/test nào để đổi số đếm.
- Test QA (`qa-page-text.spec.ts`, `test_qa_p2_page_text.py`): không sửa.
- `vision-visual-buttons.spec.ts`: không chạy.

### Vì sao cách sửa đúng
Python gập `İ`/`ı` về `i` ở mọi vị trí (từ khóa, `[a-z]`, TLD). Gập cả chuỗi trước khi kiểm thì worker chặt bằng hoặc hơn Python ở mọi vị trí đó. Chữ thường/hoa khác không đổi. Đã kiểm trực tiếp bằng Python thật (`CodexPageTextItem`, `scratchpad/check_py_page_text.py`): `apİ key` REJECT, `cookıe` REJECT, `authorızatıon failed` REJECT, `Işık açık` ACCEPT, `Isik acik` ACCEPT, `İzmir đẹp` ACCEPT.

## Lệnh đã chạy và output thật

Thứ tự: c11a (ghi ứng viên) -> typecheck -> playwright (W10 ghi `qa-p2-kept.json` mới) -> refresh manifest -> pytest.

```
$ CODEX_BRIDGE_ENABLED=false uv run pytest tests/test_qa_p2_page_text.py -k c11a -q --basetemp=.pytest-artifacts/tmp-p2r3-c11a -p no:cacheprovider
1 passed, 26 deselected in 0.26s

$ cd workers/playwright && npm.cmd run typecheck
> @auto-at/playwright-worker@0.1.0 typecheck
> tsc --noEmit
(exit 0, không lỗi)

$ npx.cmd playwright test src/vision-dom.spec.ts src/vision-agent-mode.spec.ts src/qa-page-text.spec.ts
  99 passed (3.3m)       (exit 0; log: scratchpad\pw-r3.log)
  Slow test file: src\vision-agent-mode.spec.ts (3.2m) ...

$ uv run python .pytest-artifacts/refresh_manifest.py
1 refreshed: workers/playwright/src/vision-dom.ts

$ CODEX_BRIDGE_ENABLED=false uv run pytest tests/test_qa_p2_page_text.py tests/test_codex_bridge_contracts.py tests/test_vision_worker_contracts.py tests/test_vision_dom_transport.py tests/test_codex_bridge_benchmark.py -q --basetemp=.pytest-artifacts/tmp-p2r3 -p no:cacheprovider
178 passed, 3 skipped in 1.00s
```
Lần chạy trước refresh manifest: `1 failed, 177 passed, 3 skipped` — `test_offline_manifest_provenance_and_explicit_live_boundary` lệch sha `vision-dom.ts` (đúng như dự kiến khi đổi source). Sau `refresh_manifest.py` thì xanh.

Chi tiết các test QA liên quan (lệnh riêng, sau khi chạy xong):
```
$ CODEX_BRIDGE_ENABLED=false uv run pytest tests/test_qa_p2_page_text.py -k "c11b or c09 or c08" -v ...
test_qa_c08_python_filter_still_rejects_unicode_sensitive_text[Mã ١٢٣٤٥٦٧٨ ở đây] PASSED
test_qa_c08_python_filter_still_rejects_unicode_sensitive_text[đ@example.com] PASSED
test_qa_c09_worker_output_of_those_strings_parses_in_python PASSED
test_qa_c11b_nothing_python_rejects_survives_the_worker PASSED
4 passed, 23 deselected in 0.18s
```
W10 đã chạy thật (không skip): `qa-p2-kept.json` mới ghi lúc 13:24:48 (giờ máy), c11b đọc file này và không còn chuỗi Python-rejected nào lọt. Số ATTACK cụ thể in ra console của QA spec, không có trong log playwright đã lưu; xác nhận bằng c11b xanh.

```
$ uv run ruff check .
All checks passed!

$ uv run python packages/contracts/export_vision_worker.py --check
(exit 0, không in gì)

$ hgraph check
hgraph check — 7 graph, 529 file source
✔ Không có vấn đề.
(exit 0)
```

## Ghi chú về C11b / W10 và C08
- C11b (lần này) xanh, không có `survivors`.
- C08 đã xanh (quyết định của QA vòng 2: Python vẫn từ chối).
- W10 chạy đúng thứ tự: c11a -> playwright -> c11b.

## GRAPH_UPDATE
- graph đã cập nhật: không (lần này không thêm/xoá file, không đổi quan hệ import; `vision-dom.ts` vẫn thuộc `playwright-vision-worker`).
- file mới đã đưa vào graph: không có file mới trong vòng này. Lưu ý: `packages/contracts/fixtures/vision-page-text-v1/samples.json` là file mới của phase 02 (từ vòng 2) và chưa thuộc graph nào (hgraph brief báo). Thêm nó vào graph cần sửa `docs/graphs/`, nằm ngoài phạm vi file prompt cho phép, nên tôi không làm. Đề nghị leader cho phép hoặc tự chạy `hgraph add playwright-vision-worker packages/contracts/fixtures/vision-page-text-v1/samples.json`.
- hgraph check --changed: không chạy trong vòng này (prompt yêu cầu `hgraph check`, đã có output thật ở trên). Vòng 2 ghi `hgraph check --changed` chỉ còn lỗi giả `[uncovered-changed]`.

## Chưa làm / ngoài phạm vi (không đổi)
- Lệch ASCII/Unicode ở tên element (`vision-contract.ts:23-25`, `safeLocatorValue`) — leader r2 đã ghi là vấn đề riêng, không sửa ở đây.
- Không chạy `vision-visual-buttons.spec.ts` (theo yêu cầu).
- Không commit, stash, reset, checkout, restore. Không đụng stack docker. Không tiến trình nào do tôi mở còn chạy (các lệnh playwright/pytest tự kết thúc).

## File đã đổi trong vòng này
- `workers/playwright/src/vision-dom.ts` (dòng 40-43)
- `packages/contracts/fixtures/vision-page-text-v1/samples.json` (dòng 18-21)
- `benchmark/vision/codex/manifest.json` (qua `refresh_manifest.py`)
- Không đổi: file QA, `vision-contract.ts`, `codex_bridge.py`, `vision.py`, spec/test đối chiếu (không cần đổi số đếm).
