STATUS: FAIL

Báo cáo đầy đủ: `plan/20261125-2140-agent-loop-task-testing/qa/phase-08/test-report.md` và `test-cases.md`.

```
QA VERDICT: FAIL
GRAPH: hgraph check "✔ Không có vấn đề."; check --changed chỉ còn 16 dương tính giả cũ (không file phase 08)
Đã test: 88 (40 developer + 48 QA) — pass 86 / xfail(finding) 2 / fail 0; skip 0; hồi quy 148 pass, ruff sạch
FAIL:
- AC4 / test_p08_agent_ref_written_in_the_assessment_summary_does_not_reach_the_trace — ref agent `1:7` trong task_assessment.summary/evidence được chép vào gói vết (contracts/agent_task_trace.py:71-81, domain/agent_task_trace.py:57-68) — xảy ra thật ở phiên cục bộ e660f6a3 (1/169)
Lưu ý (không chặn): giá trị gõ do model viết trong summary/evidence cũng lọt nguyên (steps thì sạch); domain/agent_task_trace.py:130 ném ValueError thô với operation_ids không phải UUID
Chưa test được: giá trị gõ thật trong DB cục bộ (không được lưu); RBAC (phase 14)
Tài liệu: qa/phase-08/test-cases.md, qa/phase-08/test-report.md, tests/test_qa_p08_agent_task_trace.py
```
