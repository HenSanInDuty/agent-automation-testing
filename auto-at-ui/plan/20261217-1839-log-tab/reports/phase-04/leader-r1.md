STATUS: PASS

VERDICT: PASS
CONVENTION: AGENTS.md "Code organization rules" (hanh vi doi kem test) - khop; docs/code-standards.md chi la muc luc, khong co luat dashboard rieng (so voi pattern san co: getVisualLocators/apiRequest, vision-progress-timeline-model.ts).
GRAPH: `hgraph check` (khong --changed) exit 0: "11 graph, 764 file source / Khong co van de." - file moi da vao graph vision-dashboard: co (log-model.ts + log-model.test.ts; developer co du CONTEXT_CHECK va GRAPH_UPDATE).

BLOCKING: khong co.

OPTIONAL (khong chan):
- log-model.ts refreshPlan: `finishedAt` khong doc duoc (null/NaN) o phien da xong, lan tai cuoi truoc do la luc con chay -> khong co luot cuoi. Chap nhan (da ghi trong doc va test); phase 5 phai truyen `finishedAt` cho moi trang thai ket thuc.
- Timer no som vai ms so voi `due` lam `lastLoadAt < due` va sinh them mot request thua. Developer da neu cach xu ly cho phase 5 (`lastLoadAt = max(now, due)`); nho lam o phase 5.
- emptyReason: `loadedAny` do phase 5 tinh. Neu phase 5 gui `min_level` len server thi phan hoi rong do loc phia server se khong co `loadedAny` -> ra "arriving/none_stored" thay vi "filtered". Phase 5 can chot: loc level chi o client (nhu model gia dinh) hoac truyen co khac.

Doi chieu hop dong (kiem tung truong)
- `LogPage` = `SessionLogsResponse` (vision_logs.py:41-48): session_id, items, returned, truncated, window{from,to} (alias from_ -> from), retention_hours, retention_exceeded. Khop.
- `LogLine` = `LogLineResponse` (:28-35): id, timestamp, level, service, event, message, fields. `fields` BE str|int|float|bool|None -> TS string|number|boolean|null khop. `level` de `string` dung (BE giu chu tho; `warning`/`critical` co trong `_LEVELS` log_lines.py:19-24).
- `LogLevel` = Literal debug|info|warn|error (:79). Khop.
- Loi: 503/504 body {"detail": {"code"}} (:62-67) -> `apiRequest` doc `detail.code` (api-client.ts:30-33). 404 `detail` la chuoi (:87). 422 do FastAPI, detail la mang. Ma: log_store_unavailable/timeout/query_too_heavy/misconfigured/unconfigured (log_lines.py:54-74) - du 5 ma trong `logErrorMessage`, co test.
- `normalizeLevel` critical->error khop `levels_at_least("error")` = (error, critical); mo rong hop ly so voi plan (la -> info).

Checklist
1. Tieu chi xong: kieu khop route - co. log-model.ts chi import type tu `../generation-types` (khong React, khong .tsx, khong timer, khong Date.now; `now` do caller truyen) - co. Test xanh, tsc/eslint sach - co. hgraph exit 0 + file moi trong graph - co.
2. Blast radius: chi them export vao generation-api.ts (12 file import) va generation-types.ts; `git diff` cho thay 0 dong xoa o 3 file. Khong caller nao bi doi.
3. Public contract: khong doi chu ky co san. Ham moi `getVisionLog(apiUrl, sessionId, {limit?, after?, minLevel?, signal?})`, cache no-store, GET khong CSRF (apiRequest chi them CSRF khi method khac GET/HEAD). `query.size` da duoc dung san trong file (generation-api.ts:56), khong dua rui ro trinh duyet moi.
4. Database: khong dung.
5. Convention: AGENTS.md "thay doi hanh vi kem test" - co test. Chuoi UI tieng Anh inline nhu plan.
6. Test: phu danh sach "Unit test phai viet":
   - filterLines: level ke ca warning/critical, service, query hoa-thuong, NFC/NFD, ky tu regex, fields long, chuoi 400k ky tu.
   - mergeLines: khu trung, thu tu on dinh cung ms, dao nguoc, id trung khac noi dung, mang rong, tran N + co, gio hong.
   - emptyReason: ba nghia + filtered, queued, ranh gioi 10 s, retention thang loadedAny.
   - refreshPlan: bang 2x2x2x2x3, NaN/Infinity/chuoi rac/tuong lai/lech dong ho nho, now < finishedAt, sau luot cuoi tra null, Technical details dong.
   - logErrorMessage: 404/422/503/504, tung ma, ma la, mang hong.
   - generation-api.test.ts: URL/tham so (after, min_level ma hoa; limit khong gui khi khong dat), 503/504 mang code, loi khong co JSON body, signal da huy, TypeError mang. Ghi chu: mau 200 duoc dung theo tap khoa test route assert (developer noi test route khong co JSON literal) - chap nhan.
   Test co assert that, khong rong.
7. Lint/type/build: chay lai (xem EVIDENCE) - sach.
8. Scope: chi 3 file san co (chi them) + 2 file moi + graph vision-dashboard; khong dung component, backend.
9. Graph: sach.

Hanh vi refreshPlan (di tung moc)
- Luot cuoi: due = finishedAt + 8000; lastLoadAt >= due -> null; nguoc lai max(0, due - now). Phien vua xong cho phan con lai cua 8 s, da qua han thi 0, sau do null. Test xac nhan (ranh gioi lastLoadAt == due -> null).
- `lastLoadAt` = moc BAT DAU request gan nhat (ca khi loi) nen loi duoc thu lai sau 15 s, khong bao request; null -> 0 cho moi trang thai. Chan lastLoadAt o tuong lai bang min(15000, ...). Hop ly.
- `detailsOpen`: Technical details dong thi khong tu lam moi ke ca lan tai dau (khop AC "0 request khi chua mo"); mo lai thi tai ngay neu qua han. La them tham so ngoai chu ky trong plan nhung da neu ro trong bao cao va co test; chap nhan. Phase 5 phai truyen dung `tabVisible` = tab Log duoc chon.
- finishedAt: ISO co/khong Z doc la UTC (parseLogTime); lech dong ho > 60 s ve tuong lai -> null; nho hon thi van hen (khong lap vo han).

emptyReason nghia thu tu `filtered`: la dien giai (plan chi neu ba nghia, `loadedAny` khong duoc dinh nghia). Hop ly: da tung nhan dong ma danh sach rong -> do bo loc. Ghi nhan, khong FAIL. Phase 5 can dung dung ngu nghia nay (xem OPTIONAL).

Ponytail (over-engineering)
- log-model.ts:L29-32 (valueTexts, depth > 4): shrink: gioi han do sau de chong vong tron, ma JSON.parse khong tao duoc vong tron (test "vong tron" kiem dau vao khong the co). Co the bo `depth` neu muon gon; giu cung vo hai.
- log-model.ts:L47-50 (parseLogTime: regex offset, thay khoang trang bang T): shrink: BE chi phat `...Z` (vision_logs.py `_iso`); plan chi can co/khong Z. Ghi chu, khong chan.
- log-model.ts:L25 `levelRank` export: shrink: chi test dung ngoai file. Ghi chu.
- Khong co delete:/yagni:/stdlib:/native: va khong co dependency moi (package.json khong doi). Dung Object.hasOwn, Map, structuredClone, URLSearchParams thuan chuan.
=> Ponytail: khong FAIL.

EVIDENCE (chay trong apps/dashboard, exit code doc truc tiep)
- npm test -> tests 287 / pass 287 / fail 0 / cancelled 0 / skipped 0; exit 0
- npx tsc --noEmit -> exit 0, khong in gi
- npx eslint . -> exit 0, khong in gi
- hgraph check (auto-at-ui) -> "hgraph check - 11 graph, 764 file source / Khong co van de."; exit 0
- git diff 3 file: chi dong them.
