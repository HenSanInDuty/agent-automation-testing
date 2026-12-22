STATUS: DONE

# FE junior, phase 1 log-tab, round 2 (sửa 2 BLOCKING của leader-r1)

## CONTEXT_CHECK
- conventions: auto-at-ui/docs/code-standards.md (chỉ mục, trỏ tới auto-at-ui/AGENTS.md; đã đọc). Không có docs/design-guidelines.md cho việc này.
- graphs: vision-dashboard (hgraph brief gắn cả 2 file vào graph này). checklist-dashboard không liên quan.
- blast radius: 11 file phụ thuộc (depth 2) / 1 file nền. Không đụng file nào ngoài phạm vi.

## Phạm vi
Chỉ sửa:
- auto-at-ui/apps/dashboard/app/components/vision-provider-model.ts
- auto-at-ui/apps/dashboard/app/components/vision-provider-model.test.ts

Diff stat của 2 file này gồm cả phần phase 1 chưa commit trước đó (182 insertions). Phần của round này chỉ là 2 dòng copy và 2 dòng assert.

## Thay đổi

1. `unsafe_replay` (vision-provider-model.ts:152)
   - Trước: "Exploration stopped because going back to an earlier page would have meant repeating an action that is not safe to repeat. Nothing was replayed; earlier evidence is saved."
   - Sau: "Exploration ended with incomplete coverage because going back to an earlier page would have meant repeating an action that is not safe to repeat. Earlier evidence is saved."
   - Bỏ "Nothing was replayed" và "stopped because" (ngụ ý dừng ngay tại chỗ). Câu không khẳng định gì về việc đã/không replay, và đúng cho cả phiên cũ lẫn phiên sau ADR-044 (coverage không đầy đủ).

2. `vision model returned an invalid candidate batch` (vision-provider-model.ts:157)
   - Trước: "Exploration stopped because the Vision model returned an invalid list of candidate actions. No action was taken from that response."
   - Sau: "Exploration stopped because the Vision model request failed, or its response contained candidate actions that could not be used. No action was taken from that step."
   - Bao cả nhánh gọi model lỗi (executor.py:193-199) và nhánh validate sai (executor.py:204-213). Cả hai đều trả status="unavailable", nên "No action was taken from that step" đúng.
   - Giữ cụm "candidate actions".
   - Không thêm "This session was recorded by an older version": leader-r1 gợi ý câu đó, nhưng executor.py:199 và :213 vẫn phát đúng chuỗi này ở backend hiện tại, nên ghi "phiên cũ" sẽ sai cho phiên mới.

3. Test (vision-provider-model.test.ts ~171-181)
   - Dòng prefix: `startsWith("Exploration stopped")` đổi thành `startsWith("Exploration ")`, vì `unsafe_replay` không còn bắt đầu bằng "Exploration stopped".
   - `unsafe_replay`: thay `assert.match(/not safe to repeat/)` bằng so sánh bằng toàn câu.
   - `invalid candidate batch`: thêm so sánh bằng toàn câu, và `doesNotMatch(/invalid list|that response|older version/)` để khóa lại đúng câu cũ đã bỏ. Vẫn giữ assert `/candidate actions/` qua so sánh toàn câu.

Không đổi gì khác: không đụng backend, không đụng file ngoài phạm vi, không commit.

## Kết quả kiểm tra (output thật)

Lệnh: `cd auto-at-ui/apps/dashboard && npm test` (đuôi output)
```
ℹ tests 256
ℹ suites 0
ℹ pass 256
ℹ fail 0
ℹ cancelled 0
ℹ skipped 0
ℹ todo 0
ℹ duration_ms 1404.8636
EXIT=0
```

Lệnh: `npx tsc --noEmit`
```
TSC_EXIT=0
```
(không có output)

Lệnh: `npx eslint .`
```
ESLINT_EXIT=0
```
(không có output)

Lệnh: `cd auto-at-ui && hgraph check` (không qua pipe)
```
hgraph check — 10 graph, 750 file source
✔ Không có vấn đề.
HGRAPH_EXIT=0
```
Ghi chú: lệnh được yêu cầu là `hgraph check`, không phải `hgraph check --changed`. Nếu cần bản `--changed` thì chạy riêng.

## GRAPH_UPDATE
- graph đã cập nhật: không cần — không thêm/xoá file, không đổi quan hệ import.
- file mới đã đưa vào graph: không có.
- hgraph check: exit 0, output như trên.

## Không làm
- Không commit, không stash, không push.
- Không sửa executor.py hoặc bất kỳ file backend nào. Đọc executor.py:186-215 chỉ để xác minh.
- Không có ESCALATE, không có NEEDS_PERMISSION.
