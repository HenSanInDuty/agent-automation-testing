STATUS: PASS

# Leader review phase 04 (do r4)

VERDICT: PASS
CONVENTION: phase do, khong doi code; doi chieu phase-04-stability-remeasure.md - khop.
GRAPH: khong ap dung (khong co file code moi/doi).

## Kiem doc lap
1. runs.jsonl: 50 dong, 50 cap (task,run) duy nhat, 10 task x run 1..5, 50 session_id khac nhau. Tinh lai: completed 50/50 = 100%; dung ky vong 49/50 = 98%; duration min 0,2 / median 25,4 / max 40,5 / mean 27,1 - khop bao cao. `report` chay lai: STABLE, completed 100%, agreement 98%, expected match 98% - khop. Phien sai duy nhat: search-results #3 (7d301479...), not_achieved.
2. Hai dong 0,2 s: tabs-switch #5 (10c46e32..., 10:02:28Z) va search-results #5 (db247dbd..., 10:07:43Z), deu achieved. Co che khop scripts/run_task_stability.py:135-171: resume bo qua cap da ghi, submit lai cung Idempotency-Key (`batch:task:run`, stability.py idempotency_key) -> server tra cung phien; wait_terminal (dong 103-121) tra ngay khi state da terminal; duration chi do tu luc reset/submit cua lan resume nen ~0,2 s. Ket qua la cua phien da chay xong (doc o trang thai terminal). Phan "cung phien" dua vao idempotency cua server - toi khong truy van DB (khong dung stack); rui ro con lai nho. Do nhay: bo 2 mau nay van 48/48 completed, 47/48 nhat quan (~98%) -> ket luan on dinh khong doi (nguong 90%). Thoi gian/phien nen doc theo so da loai 2 dong (20,3/25,4/40,5); bao cao da lam.
3. Nguong: stability.py STABLE_THRESHOLD = 0.9, is_stable dung ca completed va agreement, khong ha. "Nhat quan" = so phien trung trang thai modal cua tung task / so phien co assessment (khong phai so voi ky vong); 49/50 -> 98%. Hieu dung.
4. Pham vi: git status khong co file ngoai " M"/"??" la; thay doi source dang co la cua phase 02-03. plan.md diff gom thay doi ngoai phase 04 (progress_url, muc "Trang thai", hang bang phase 01-03) - thuoc phien chinh/phase truoc; phan cua phase 04 dung la mot hang r4 + thay cau "Chua co luot...". Hang r4 ghi prompt `agent-loop-v4`, ghi ro khong so truc tiep voi r1-r3 (v3). Hang bang phase 04 trong plan.md van "pending" (phien chinh cap nhat sau review - khong chan).
5. Tai nguyen: chay lai docker exec (chi doc): pids.peak 118, memory.peak 911241216 B (~869 MiB), memory.events toan 0 - khop. Bao cao ghi peak tinh tu luc container khoi dong (gom phase 03/QA), co the gom page cache, neu mau thuan voi 394 MiB cu, va noi ro khong ket luan ve gioi han. Trung thuc.
6. Du muc tieu chi 3: so phien, completed, nhat quan, dung ky vong, thoi gian, luot goi model/phien (2,32; 116 job), phien xin anh (5/50), danh sach khong completed (none), HEAD d7d2b06 + prompt v4.

## BLOCKING
- khong co.

## OPTIONAL
- runner-r1.md:12 - prompt v4 chi chung minh gian tiep (cot prompt_version khong phan anh v4); chap nhan duoc nhung la suy dien.
- runner-r1.md:40 - "sai lech phia agent/model" la dien giai, chua dieu tra; bao cao da tu neu chua du ket luan. Khong chan.
- So luot model/phien dua vao truy van DB/scratchpad cua runner, toi khong dung lai (tranh dung stack); doi chieu chi o muc cgroup.

## EVIDENCE
- python tinh lai tu runs.jsonl: `50 50 50`, completed 50, match 49, duration `0.2 25.4 40.5 27.1`.
- `uv run python scripts/run_task_stability.py report --out .pytest-artifacts/task-stability/r4` -> Verdict STABLE; Runs 50, completed 100%, agreement 98%, expected match 98%.
- docker exec cgroup: `118 / 911241216 / low 0 high 0 max 0 oom 0 oom_kill 0 oom_group_kill 0`.
- `git diff --stat -- plan.md`: 8 chen, 6 xoa (gom thay doi phien chinh, xem muc 4).
