STATUS: DONE

# Báo cáo QA — fix hash manifest cho docker-compose.codex.yml

**QA VERDICT: FAIL (chỉ vì cổng graph; hành vi của bản fix đúng hoàn toàn)**

## Môi trường
Windows 11, nhánh feat/agent-live-display, `uv run pytest`, `CODEX_BRIDGE_ENABLED=false`. Không sửa file repo, không Docker, không mạng. File tạm ở scratchpad (`chk.py`, `pt/`).

## Kết quả (output thật, phần cuối)
- TC-01: `1 passed in 0.32s`
- TC-02: `7 passed, 3 skipped in 0.35s`
- TC-03 lần 1: `82 passed, 7 skipped, 12 errors` — lỗi `PermissionError: [WinError 5] Access is denied: 'C:\Users\hen\AppData\Local\Temp\pytest-of-hen'` ở test_qa_r8_agent_evidence (fixture tmp_path). Lần 2 với `--basetemp` trong scratchpad: `94 passed, 7 skipped in 3.16s`.
- Script đối chiếu:
```
CR in manifest: False
n sources 71
worktree mismatches: []
HEAD mismatches: []
cur 885517a825949536a951721aa5d67c17b5c6625f60cbf77159b825d962c04b3c
old==cur False new==cur True
```
- Diff manifest: chỉ `@@ -37` (compose, f4739c8c... -> 885517a8...) và `@@ -48` (codex_bridge.py, có từ trước). numstat 2/2.
- Compose 3/1, file test không diff. `test_opt_in_overlay_keeps_credentials_out_of_producers`: 1 passed.
- `hgraph check --changed`: **exit 1**, 196 file `uncovered-changed` (router.py, runs.py, codex_bridge.py, dashboard, ...). manifest.json và docker-compose.codex.yml không nằm trong danh sách; không có drift/stale-file.

## Phán quyết
Bản fix đạt mọi tiêu chí hành vi (TC-01..07). Theo quy tắc cổng, `hgraph check --changed` chưa sạch nên không được ra PASS. Nguyên nhân là 196 file thay đổi chưa vào graph của công việc live-display khác, không do bản fix (fix chỉ đổi một chuỗi hash). Cần xác nhận "trước fix exit 0": tôi không tái dựng được trạng thái đó nên không kiểm chứng được. Nếu người duyệt chấp nhận cổng graph thuộc phạm vi việc khác, bản fix có thể coi là PASS.

## Chưa test được
- Mốc "hgraph exit 0 trước fix": không có trạng thái cũ để chạy lại (không được stash/checkout).
- Không chạy toàn bộ pytest (theo ràng buộc); 7 skipped là skip có sẵn (live/opt-in).
- Kiểm chứng âm chỉ trong bộ nhớ, không chạy test thật trên bản manifest cũ (không đụng file thật).

## Bất thường ngoài phạm vi
- `C:\Users\hen\AppData\Local\Temp\pytest-of-hen` không ghi được: chạy pytest mặc định sẽ lỗi 12 test dùng tmp_path; cần `--basetemp` hoặc sửa quyền thư mục đó.
- Git cảnh báo manifest.json: LF sẽ bị đổi thành CRLF khi git chạm vào (autocrlf); hash tính theo LF nên không ảnh hưởng test.
- Dòng 48 của manifest (codex_bridge.py) đang chưa commit; nếu commit riêng từng việc thì nhớ tách.

## Quyết định sau QA (phiên chính ghi, 2026-12-13 10:35)
Chủ repo chọn **chấp nhận và ghi nợ** cổng graph: `hgraph check --changed` exit 1 có từ trước bản fix (31 file `uncovered-changed`, không có file nào của bản fix; 23 file đã thuộc graph và bị báo nhầm do công cụ so sai tiền tố `auto-at-ui/`, 8 file thật sự chưa có graph thuộc việc cũ chưa commit). `hgraph check` thường exit 0. Với quyết định này, bản fix TC-07 được đóng; nợ: `hgraph add` cho 8 file đó khi việc cũ được commit.
