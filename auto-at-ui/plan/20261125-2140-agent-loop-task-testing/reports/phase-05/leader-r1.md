STATUS: FAIL

# Leader r1 — phase 05 (đo trên mongchiton.vn)

Chỉ có 1 BLOCKING, nhỏ (gán sai nguồn một con số). Sửa một dòng là PASS.

## Kiểm
1. Số liệu khớp dữ liệu gốc — **PASS, trừ một chỗ gán sai nguồn** (xem BLOCKING). Đếm lại bằng `uv run python` từ `runs.jsonl`:
   r1 6 phiên, 0 completed, 6 `bridge_model_unavailable`; r2 6 phiên, 1 completed (1/1 đúng), 4 `state_changed_during_observation` + 1 `state_mismatch`;
   r3 6 phiên, 3 completed (3/3 đúng), 3 `state_changed_during_observation`; r4 15 phiên, 1 completed (0/1 đúng), 10 `state_changed_during_observation` + 4 `state_mismatch`.
   Gộp r3+r4: 4/21 = 19%, 17 phiên unavailable = 13 + 4. Khớp plan.md:78-86 và runner-r2/r3/r4. "5 phiên completed" = 1+3+1, khớp.
2. Kết luận đúng mức bằng chứng — **PASS**. Phiên `bef6fc15-…` đọc qua API: `status=not_achieved`, `stop_reason=agent_done`, check dòng "Android 12 / iOS 15…" là `not_checked`
   ("page text is incomplete and there was no screenshot"), check chỉ-đọc `met`, summary tự nói "can't rule it out yet"; facts 2 failed/2 completed/3 blocked. Mô tả trong plan khớp.
   Nguyên nhân "trang không đứng yên" ghi là "Nghi carousel/animation … chưa được điều tra" — đúng mức. "Sai so với kỳ vọng" dựa vào HTML (curl) + r3 #1 `achieved`, chưa có mắt người; plan đã nói rõ.
3. Phạm vi — **PASS**. `docker-compose.yml` không có diff. Các file sửa có mtime > 18:30 chỉ là `plan.md` (19:44), `phase-05-run-on-real-fe.md` (19:44) và `reports/`. Không có nguồn/compose/script/test nào bị sửa bởi phase này.
   **Sự cố của chính tôi, đã khắc phục:** khi chạy script đọc API từ `$TEMP`, `import httpx` nạp nhầm `h2.py` cũ (2026-11-21) nằm cùng thư mục và nó sửa `benchmark/vision/accuracy/run.py` (+16 dòng, `retain_panels`).
   File đó sạch trước phiên này (không có trong git status đầu phiên); tôi đã `git checkout -- benchmark/vision/accuracy/run.py` và xác nhận `git status --short benchmark` chỉ còn `codex/manifest.json` và `visual-buttons/offline-result.json` như trước. Chỉ file đó bị đổi sau 19:44 (script chỉ nhắm run.py). Phiên chính nên chạy `git status` một lần để chắc.
4. An toàn — **PASS**. GET policy: `allowed_origins=["https://mongchiton.vn"]`, `vision_owned_test_target=false`. `tasks.json` 3 task đều đọc, ghi rõ không đăng nhập/form. Không có `sk-ant`/`Bearer` trong báo cáo và `export-token.out` (57 byte: "wrote claude-oauth-token; access token expires in 6.9 h"). `password=` chỉ xuất hiện ở plan.md:147,164 và phase-05:40,81, là văn bản mô tả rule cũ, không phải secret.
5. Môi trường — **PASS**. `docker inspect … .HostConfig.Memory` = 2147483648; cgroup `memory.max` 2147483648, `memory.peak` 963289088 (0,90 GiB), `pids.peak` 123, `memory.events` max 0 / oom 0 / oom_kill 0.
6. Đóng phase 05 — khuyến nghị: đóng `completed` kèm ghi chú nợ "tiêu chí 5 còn thiếu đối chiếu bằng mắt người". Phạm vi user đã đổi thành phép đo, đo đã xong và kết quả âm rõ ràng; giữ mở chỉ để chờ một việc không có người nhận. Ba việc mở nên thành phase/h-fix riêng, và việc đối chiếu bằng mắt gắn vào việc "trang không đứng yên" (cần xem frame của 5 phiên completed + vài phiên fail). Quyết định cuối thuộc user.
7. Ba "việc mở" — đủ để lập phase, gợi ý thêm (không chặn):
   - Trang không đứng yên: nên ghi chỗ sinh `vision.state.mismatch` trong worker và thí nghiệm rẻ nhất để tách giả thuyết carousel (một phiên trên trang tĩnh hoặc carousel bị tắt).
   - `not_achieved` khi còn `not_checked`: nêu luật mong muốn ("có check `not_checked` và chưa xin ảnh thì phải `inconclusive`") và nơi áp (prompt `agent_loop.py` hay validator assessment); đổi prompt nghĩa là đổi version và phải đo lại trên fixture.
   - Đối chiếu mắt người: liệt kê session id (đã có trong runs.jsonl) và tiêu chí đúng/sai.

## BLOCKING
- plan.md:82 và plan.md:153 — "`memory.events max` 2505" gán cho r2 / "ở 1 GiB … chạm trần 2505 lần trong 6 phiên". Dữ liệu: `cgroup-pre.txt` (trước r1) max = 0; `cgroup-r2-pre.txt` không có dòng events và `memory.peak` trước r2 đã 1.073.917.952 (runner-r1 cũng báo peak chạm 1 GiB sau r1). 2505 là số luỹ kế qua r1+r2 (12 phiên mở trình duyệt ở 1 GiB, r1 chưa có việc của model), không phải riêng 6 phiên r2; runner-r2 viết đúng ("trước r1 là 0"). → Sửa thành "luỹ kế qua r1+r2 (12 phiên) là 2505, không tách được riêng r2" ở cả hai chỗ. Kết luận về RAM không đổi.

## OPTIONAL
- plan.md:86-87 "nâng RAM không giải quyết được": đúng ở nghĩa "hết chạm trần mà 4/21 vẫn thấp", nhưng runner-r3 nói 1 GiB "có góp phần" (1/6 → 3/6 ở r3). Nên viết "không đủ để đạt ngưỡng".
- Mục bef6fc15: "chưa xin ảnh chụp" suy từ câu "no screenshot" của agent; API không cho kiểm. Có thể viết "agent nêu chưa có ảnh chụp".
- home-license r4 #5 (0,2 s) là phiên gắn lại do idempotency; ghi chú trong plan.md nếu muốn.

## EVIDENCE
- `uv run python` đếm runs.jsonl (mục 1); GET policy 200 `{"allowed_origins":["https://mongchiton.vn"],"vision_max_hops":20,"vision_max_states":100,"vision_owned_test_target":false}`.
- `docker inspect` Memory 2147483648; cgroup 963289088 / 2147483648 / pids.peak 123 / events max 0 oom 0 oom_kill 0; `git diff --stat -- docker-compose.yml` rỗng.
- Không gọi model, không đổi container.
