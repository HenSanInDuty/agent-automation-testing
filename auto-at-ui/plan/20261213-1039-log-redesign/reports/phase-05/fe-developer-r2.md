STATUS: DONE

CONTEXT_CHECK
- conventions: docs/code-standards.md (brief), phase-05-dashboard.md
- graphs: vision-dashboard
- blast radius: 2 file bi phu thuoc (vision-session-detail.tsx, vision-dashboard.tsx)

Nguyen nhan that (doc code, chua do tren browser)
- Gia thuyet `release?.()` truoc `holdFrame` (dong 167) SAI: trong lan chay effect do `release` luon null, khong tru refcount.
- Nguyen nhan: `ScreenImage` duoc key theo `selectedId/role/saved/availability` va `recent.id`; refresh 1/s doi `frame?.availability`, `recent` hien/mat, `lastClick` doi -> instance cu unmount (cleanup release -> refs ve 0 -> abort + xoa cache) TRUOC khi instance moi mount va holdFrame cung frame -> tai lai. Cach nhau 4 ms = unmount+mount trong cung commit. Cung effect deps [.., saved, label] chay lai cung kieu.
- Khong xac minh bang request that (chua rebuild); QA chay lai TC-09 sau khi rebuild.

Sua
- vision-operation-model.ts: ham thuan moi `createHeldCache(create, dispose, graceMs=5000, timers)`: refcount + evict tre; hold trong thoi gian cho se huy evict; `forget` bo muc tai loi.
- vision-live-screen.tsx: `holdFrame` dung `createHeldCache` (thay Map tu viet); blob URL revoke khi evict that.
- vision-operation-model.test.ts: 2 test moi (khong tao lai khi release roi hold ngay; release hai lan; evict sau grace; forget khi loi / forget cu bi bo qua).

Output that (apps/dashboard)
- npm test: tests 249, pass 249, fail 0
- npx tsc --noEmit: exit 0
- npx eslint .: exit 0

GRAPH_UPDATE
- khong can: khong them/xoa file, khong doi import giua file (chi them export trong file co san)
- hgraph check --changed: khong chay (false positive voi file tracked chua commit theo ghi chu; khong doi quan he file)
