STATUS: DONE

# Báo cáo PM r1 — lập 6 file phase từ "Việc tiếp theo" (plan.md)

Ngày 2026-11-26. Chỉ ghi file trong `plan/20261125-2140-agent-loop-task-testing/`; không sửa source.

## Đã đọc / khảo sát
`plan.md`, `docs/adr/046-agent-loop-task-testing.md`, `docs/code-standards.md` (chỉ mục trỏ `AGENTS.md`), `AGENTS.md`,
Grep/Glob các file liên quan (`CodexDomObservation` ở `packages/contracts/.../codex_bridge.py:125`,
`render_snapshot` ở `application/vision_agent_loop.py:122`, `worker_capabilities` `:101`, capability worker ở
`vision-operations.ts:141-235`, exporter `packages/contracts/export_vision_worker.py` + test
`tests/test_vision_worker_contracts.py`, `docs/graphs/*`, danh sách task `benchmarks/task-ui/tasks.v1.json`).

## Phase đã tạo (6, vì tách việc 3 thành hai)
| File | Owner | QA | Phụ thuộc |
| --- | --- | --- | --- |
| phase-01-commit-branch.md | none | skip | — |
| phase-02-page-text-contract-worker.md | both | required | 01 |
| phase-03-page-text-snapshot-prompt.md | be-developer | required | 02 |
| phase-04-stability-remeasure.md | none | skip | 03 |
| phase-05-run-on-real-fe.md | none | skip | 01, 04 |
| phase-06-design-assessment-to-playwright-draft.md | none | skip | 01 |

## Quyết định lập kế hoạch
- Tách P2 thành contract+worker (~10 file, đổi contract chung, sinh lại `vision-contract.generated.ts`) và Python
  render+prompt (~5 file), vì dev/QA từng nửa độc lập và Python không phụ thuộc vào TS chưa có QA.
- Đảo thứ tự: đo lại (việc 2 cũ) sau chữ trang (việc 3 cũ), vì tiêu chí là "đo trên code cuối".
- Phase 06 phụ thuộc chỉ phase 01 (thiết kế, không cần số đo); ghi dependency có thể đổi sang 04 nếu user muốn
  dùng số nhất quán làm đầu vào thiết kế.
- Các "Quyết định còn chờ người dùng" gắn vào Rủi ro của từng phase (ánh xạ nằm trong mục "Phase" của plan.md);
  không phase nào tự quyết.
- plan.md: chỉ thêm mục "Phase" (bảng + ánh xạ), không xoá nội dung có sẵn.

## Điểm cần chú ý cho người chạy
- P1 cần user: đồng ý commit, số ticket `[TPLWS-<số>]`, một hay nhiều commit.
- P2 mở ra một câu hỏi dữ liệu: chữ đoạn văn của trang đi tới model provider (AGENTS.md yêu cầu phân loại dữ liệu/redaction).
  Phase ghi đề xuất giữ (chỉ agent mode, lọc nhạy cảm, trần byte); user có thể siết (chỉ alert/status/heading).
- P4 tốn quota model (50 phiên ≈ 25–50 phút, > trần 9 phút/lệnh; script resume); cần user chốt 3 hay 5 lần.
- P5 cần URL/origin FE thật, tài khoản test, xác nhận môi trường test, và (nếu worker không tới được FE) sửa cấu hình compose.
- Chưa khảo sát sâu `vision-dom.ts` (chữ trang) — dev phase 02 chạy `hgraph impact` trước; danh sách file P2 là
  ước lượng từ Grep, dev phải hỏi PM nếu cần ra ngoài.

## NEEDS_USER_INPUT
Không có câu hỏi chặn việc lập kế hoạch. Các việc cần user nằm trong phase tương ứng (P1, P4, P5, P6).
