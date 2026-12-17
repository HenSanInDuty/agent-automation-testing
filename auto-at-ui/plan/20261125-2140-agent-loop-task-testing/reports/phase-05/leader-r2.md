STATUS: PASS

# Leader r2 — phase 05 (delta)

- BLOCKING r1 đã sửa đúng: `grep -n 2505` chỉ còn 2 chỗ, plan.md:82 ("luỹ kế r1 + r2, trước r1 là 0, không tách được riêng r2") và plan.md:155-156 ("luỹ kế qua 12 phiên r1 + r2 … không đo riêng từng lượt; không OOM kill"). Đều khớp cgroup-pre.txt (max 0) và cgroup-r2-post.txt (max 2505). `phase-05-run-on-real-fe.md` không chứa 2505; không còn chỗ nào gán 2505 cho riêng r2 hay "6 phiên".
- Hai mục OPTIONAL đã áp dụng, không gây số liệu mới sai.
- Phạm vi: `git status --short benchmark` chỉ còn codex/manifest.json và visual-buttons/offline-result.json (run.py sạch). Không chạy script ngoài repo.
