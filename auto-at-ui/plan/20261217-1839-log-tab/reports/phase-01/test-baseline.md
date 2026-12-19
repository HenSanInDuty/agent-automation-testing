# Baseline trước khi cook (2026-12-17)

Cây git: source sạch (chỉ còn `plan/` và `qa/` chưa theo dõi/sửa); HEAD 7f51706 trên `feat/agent-live-display`.

## Dashboard (`apps/dashboard`) — dùng cho phase 1, 4, 5
- `npm test`: 249 pass, 0 fail, 0 skipped
- `npx tsc --noEmit`: exit 0
- `npx eslint .`: exit 0

## Backend
Chưa chạy. Phase 1 không đụng backend. Baseline pytest cho các file liên quan (phase 2, 3) sẽ lưu ở `reports/phase-02/test-baseline.md` trước khi spawn dev phase 2.
