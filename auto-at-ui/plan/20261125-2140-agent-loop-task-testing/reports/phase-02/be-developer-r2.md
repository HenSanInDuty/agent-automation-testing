STATUS: DONE (với một test QA không thể xanh: C08, xem dưới)

# Phase 02 vòng 2 — sửa F1 (lệch bộ lọc Unicode worker/Python)

## Cách sửa
`workers/playwright/src/vision-dom.ts:34-40` — thêm `PAGE_TEXT_SENSITIVE` (bản Unicode của `_SENSITIVE_LOCATOR` trong `vision.py`: `\b` -> lookaround `[\p{L}\p{N}_]`, `\w` -> `[\p{L}\p{N}_]`, `\d` -> `\p{Nd}`, cờ `iu` để gập hoa-thường Unicode như `re` của Python) và `pageTextSafe` = `safeLocatorValue` (ASCII, giữ nguyên) VÀ không khớp regex Unicode; dòng lọc trong `collectPageText` dùng `pageTextSafe`. `safeLocatorValue` dùng chung không đổi (planner v4 và tên element không đổi). Mục bị loại đếm vào `page_text_skipped` như trước. Worker chặt bằng hoặc hơn Python.

## File đổi trong vòng này
- `workers/playwright/src/vision-dom.ts` (sửa)
- `workers/playwright/src/fixtures/agent-loop-target.ts` (route `/page-text-samples`, đọc mẫu dùng chung)
- `workers/playwright/src/vision-agent-mode.spec.ts` (spec đối chiếu chéo)
- `tests/test_codex_bridge_contracts.py` (test đối chiếu chéo `test_page_text_filter_parity_with_the_worker`, 14 ca)
- `packages/contracts/fixtures/vision-page-text-v1/samples.json` (MỚI, 14 chuỗi mẫu: `worker_keeps`, `python_accepts`; thư mục riêng nên `vision.spec.ts` không quét). Không có file mới khác.
- `benchmark/vision/codex/manifest.json` (qua `refresh_manifest.py`), `docs/graphs/playwright-vision-worker.md` + `docs/graphs/README.md` (qua `hgraph add`/`sync`).
Không sửa file QA, không sửa `vision-contract.ts`, `codex_bridge.py`.

## Ca đối chiếu (samples.json, cả hai phía dùng chung)
Worker giữ và Python chấp nhận: chữ thường, 6 chữ số Latin, 6 chữ số Ả Rập, `ab١٢٣٤٥٦٧` (chữ liền, không có ranh giới).
Worker bỏ (đếm skipped) và Python từ chối: `١٢٣٤٥٦٧٨`, `１２３４５６７` (full-width), `12345678`, `đ@example.com`, `mai@đại.vn`, `Reset password`, `password` + dấu kết hợp U+0301, `TO` + K Kelvin (U+212A) `EN`, URL.
Worker bỏ nhưng Python chấp nhận (chặt hơn, đúng ý): `passwordé`.
Spec worker kiểm: tập giữ đúng bằng `worker_keeps`, `page_text_skipped` = số mẫu bị bỏ. Test Python kiểm: `python_accepts` đúng thực tế, và `worker_keeps => python_accepts`.

## Output thật
```
$ npm.cmd run typecheck           -> tsc --noEmit, không lỗi
$ npx.cmd playwright test src/vision-dom.spec.ts src/vision-agent-mode.spec.ts src/qa-page-text.spec.ts
  97 passed (3.5m)
$ CODEX_BRIDGE_ENABLED=false uv run pytest tests/test_vision_worker_contracts.py tests/test_codex_bridge_contracts.py tests/test_vision_dom_transport.py tests/test_qa_p2_page_text.py -q --basetemp=.pytest-artifacts/tmp-p2r2 -p no:cacheprovider
  FAILED test_qa_c08_..._must_be_accepted_by_python[Mã ١٢٣٤٥٦٧٨ ở đây]
  FAILED test_qa_c08_..._must_be_accepted_by_python[đ@example.com]
  2 failed, 162 passed in 0.95s
$ uv run ruff check .             -> All checks passed!
$ uv run python packages/contracts/export_vision_worker.py --check ; echo $?   -> 0
$ uv run python .pytest-artifacts/refresh_manifest.py -> 1 refreshed: tests/test_codex_bridge_contracts.py
$ pytest tests/test_codex_bridge_benchmark.py -> 7 passed, 3 skipped
```
C09 (`test_qa_c09_worker_output_of_those_strings_parses_in_python`) xanh: output thật của worker cho hai chuỗi lỗi nay parse được ở Python (mục bị bỏ, observation hợp lệ).

## Vì sao C08 vẫn đỏ (cần QA/PM xử lý, tôi không sửa file QA)
`tests/test_qa_p2_page_text.py::test_qa_c08_*` gọi thẳng `CodexPageTextItem(text="Mã ١٢٣٤٥٦٧٨ ở đây")` và `"đ@example.com"` rồi đòi Python chấp nhận. Test này chỉ chạy phía Python, không qua worker, nên chỉ xanh nếu validator Python chấp nhận hai chuỗi nhạy cảm đó. Điều đó trái yêu cầu (không nới bộ lọc, không đổi `validate_locator_value`) và là hướng sai: bộ lọc Python đúng, worker mới là bên phải bỏ. Đề nghị QA đổi C08 thành: đưa hai chuỗi qua worker (đã có C09) hoặc đảo kỳ vọng (Python từ chối) và xem F1 đã đóng bằng C09 + test đối chiếu chéo ở trên.

## Lệch tương tự cho TÊN ELEMENT (chỉ ghi nhận, không sửa, ngoài phạm vi)
`workers/playwright/src/vision-contract.ts:23-25` (`safeLocatorValue`) và regex chuỗi ở `vision-dom.ts` (khoảng dòng 172+, truyền vào `page.evaluate` làm `sensitive`) dùng `\b`/`\d`/`\w` ASCII, còn `vision.py:227` `_SENSITIVE_LOCATOR` + `CodexDomElement.safe_name` (`codex_bridge.py`) dùng Unicode. Ví dụ: nút tên `Mã ١٢٣٤٥٦٧٨` hoặc `đ@example.com` qua worker, bị Python từ chối -> mất cả observation. Hiện tượng có sẵn từ trước phase này, planner v4 bị ảnh hưởng như nhau.

## Graph
- `hgraph add playwright-vision-worker workers/playwright/src/qa-page-text.spec.ts`: đã thêm (tổng 39); `hgraph sync playwright-vision-worker --apply`: chạy. Lệnh sync cập nhật `docs/graphs/playwright-vision-worker.md` (diff lớn do CRLF/LF) và `README.md` 1 dòng; mục "20 file ngoài đang gọi vào graph" là gợi ý, tôi không thêm.
- `hgraph check`: exit 0, "Không có vấn đề" (529 file).
- `hgraph check --changed`: exit 1, chỉ còn `[uncovered-changed]` giả do tiền tố `auto-at-ui/` (đã `hgraph which`: `qa-page-text.spec.ts` và `vision-dom.ts` thuộc `playwright-vision-worker`) cùng 3 file test Python chưa thuộc graph nào như trước (`tests/test_codex_bridge_contracts.py`, `tests/test_vision_worker_contracts.py`, `tests/test_qa_p2_page_text.py`); không còn `drift`.

## git status --short (cuối, bỏ plan/)
```
 M benchmark/vision/codex/manifest.json
 M benchmark/vision/visual-buttons/offline-result.json     (spec ghi lại, chỉ line ending, không đụng)
 M docs/adr/046-agent-loop-task-testing.md
 M docs/graphs/README.md
 M docs/graphs/playwright-vision-worker.md
 M packages/contracts/src/auto_at/contracts/codex_bridge.py
 M packages/contracts/src/auto_at/contracts/vision_worker.py
 M tests/test_codex_bridge_contracts.py
 M tests/test_vision_worker_contracts.py
 M workers/playwright/src/fixtures/agent-loop-target.ts
 M workers/playwright/src/vision-agent-mode.spec.ts
 M workers/playwright/src/vision-contract.generated.ts
 M workers/playwright/src/vision-dom.ts
 M workers/playwright/src/vision-operations.ts
?? packages/contracts/fixtures/vision-page-text-v1/
?? packages/contracts/fixtures/vision-worker-v4/dom-observation.page-text.accepted.json
?? tests/test_qa_p2_page_text.py
?? workers/playwright/src/qa-page-text.spec.ts
```
