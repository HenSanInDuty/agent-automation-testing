# QA phase 03 - báo cáo

Môi trường: host Windows, `uv run pytest --basetemp=C:/Users/hen/AppData/Local/Temp/p3qa`, `CODEX_BRIDGE_ENABLED=false`, không DB, không docker.

## Kết quả

- 6 file hợp đồng: `464 passed, 1 warning in 7.92s`, 0 skip. Gồm `test_checklist_checks_dynamic.py::test_the_page_level_list_of_the_contract_matches_the_renderer`, nay xanh vì assertion đã thành `set(PAGE_LEVEL_KINDS) - {"request_ok"}` (có comment; phase 06 phải trả về dấu bằng). Dev ghi trong báo cáo là file này chưa sửa; sau đó có người sửa 1 dòng. Ghi nhận cho leader: file nằm ngoài danh sách File liên quan của phase.
- Tiêu chí 8 (hash): hash ghi cứng `697ac1146f9f0c1577ead8e82bba6fea77cd64d35e2619e4099d245425200315` đúng bằng hash do code `plan_hash` ở HEAD (băm dict đã lưu, không có khoá `element`). Đổi một ký tự trong dict thì hash đổi, test không rỗng. Kế hoạch mới dump qua model có `"element": null` nên hash khác kế hoạch cũ (đúng ý, có test).
- Tiêu chí 2 ở mức hàm thuần: mutation M1 đến M5 đều làm test đỏ; file khôi phục nguyên vẹn (cmp + sha256).
- Loại mới qua `render_checklist`: đã có test của dev (4 tham số, gồm `request_ok`), không ném lỗi, `kind_not_supported`.
- `phase10_qa::test_qa_dump_sources_for_the_worker_check`: lỗi môi trường. Thư mục `.pytest-artifacts/phase-10/sources` không ghi được file nào (Errno 22, thử cả bằng file thăm dò), thư mục cha ghi được. Với `OUT` đổi sang Temp, test qua. Không liên quan phase 03. Gợi ý: xoá/dựng lại thư mục đó (QA không xoá, ngoài phạm vi).

## Chưa test được / ngoài phạm vi

- Không chạy `ruff`, `hgraph check --changed` (dev đã báo: false positive đã biết với file tracked chưa commit; leader chạy cổng graph).
- Không chạy toàn bộ `tests/test_checklist*.py` (có DB, nặng); chỉ 6 file phase yêu cầu.
- Stress test: không cần, phase chỉ có hàm thuần với trần cố định.
- Mutation chỉ trên `checklist_map.py`; không mutation trên hợp đồng/prompt.

QA VERDICT: PASS
