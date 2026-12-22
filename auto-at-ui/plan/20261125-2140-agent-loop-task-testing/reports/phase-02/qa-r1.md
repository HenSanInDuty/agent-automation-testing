STATUS: FAIL

QA VERDICT: FAIL

Chi tiết đầy đủ (lệnh, output thật, lỗi, giới hạn): `../../qa/phase-02/test-report.md`; bảng case: `../../qa/phase-02/test-cases.md`.

## Tóm tắt
- Đã test 33 case: pass 30 / fail 3. Automation: 9 spec Playwright (`workers/playwright/src/qa-page-text.spec.ts`, đều pass) + 24 test pytest (`tests/test_qa_p2_page_text.py`, 21 pass, 3 đỏ cố ý = F1).
- Hồi quy sạch: export `--check` exit 0, ruff sạch, typecheck sạch, pytest developer + benchmark qua, Playwright vision-dom + agent-mode 87 pass, nhóm vision khác 49 + 124 pass. Fixture cũ không bị sửa. Không gặp `invalid_step_deadline`.

## FAIL
- F1 `workers/playwright/src/vision-dom.ts:82` (lọc `safeLocatorValue`, `vision-contract.ts:23`, regex ASCII) vs `codex_bridge.py` `CodexPageTextItem.safe_text` (`validate_locator_value`, regex Unicode) — case W06/C08/C09.
  Tái hiện: trang có `<p>Mã ١٢٣٤٥٦٧٨ ở đây</p>` hoặc `<p>đ@example.com</p>`; worker giữ (skipped=0), `CodexDomObservation.model_validate(JSON worker)` -> ValidationError => cả observation (kể cả elements) mất ở control plane.
  Kỳ vọng: worker bỏ + đếm `page_text_skipped`, không làm hỏng observation. Lệch regex đã có với tên element nhưng chữ trang tự do nên dễ gặp hơn nhiều.
- F2 (rủi ro, ghi nhận) `vision-contract.ts:148` `validateVision` không kiểm `page_text`: không có đường chữ nhạy cảm ASCII lọt ra khỏi worker (W01, W02, DEV spec; kể cả owned-test-target, kể cả mốc 160 ký tự: cắt trước lọc, phần sau 160 không rời worker), nhưng không có lưới thứ hai phía TS nếu bộ lọc ở `vision-dom.ts` lệch (F1 là ví dụ).

## Ca developer chưa phủ đã thử (đều PASS)
Nhạy cảm trong heading/alert; sát/qua ký tự 160; unicode/emoji/RTL; khoảng trắng/xuống dòng/NBSP/ký tự điều khiển; trùng lặp; alt/title/noscript/template/svg/details đóng/iframe/shadow đóng; 1500 đoạn (123 ms); `max_bytes` hẹp không làm mất element; ma trận gating 6 tổ hợp.

## Chưa test được / ghi chú
- Gõ trực tiếp vào ô mật khẩu rồi observe -> `state_mismatch` (sẵn có), dùng thuộc tính `value`.
- `hgraph check --changed`: drift `workers/playwright/src/qa-page-text.spec.ts` + uncovered (9 file lỗi giả tiền tố `auto-at-ui/` đã biết, file test Python/fixture/QA chưa thuộc graph). Không chạy `hgraph add/sync`.
- `benchmark/vision/visual-buttons/offline-result.json` bị spec visual-buttons ghi lại (chỉ line ending, diff rỗng nội dung), không tự hoàn tác.
- Trả về be-developer sửa F1, sau đó QA chạy lại `tests/test_qa_p2_page_text.py` (C08/C09).
