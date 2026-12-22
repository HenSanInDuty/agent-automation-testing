STATUS: PASS

VERDICT: PASS (BE, vòng 1). Không có BLOCKING. Có 5 ghi chú; 2 trong đó (N1, N2) nên xử lý trước khi đo thật trên 437f7a10.
CONVENTION: auto-at-ui/AGENTS.md (code organization, prompt management) + ADR-049. Khớp: prompt nằm trong agents/prompts và README đã cập nhật; config.py là nơi duy nhất đọc cấu hình; domain không import hạ tầng; có test kèm thay đổi.
GRAPH: `hgraph check --changed` exit 1, toàn bộ là `uncovered-changed` (gồm file FE và file ngoài phạm vi như run_dispatch.py, benchmark/.../run.py). Đây là dương tính giả đã biết với file tracked chưa commit; developer báo `hgraph check` thường exit 0. BE không có file mới nên không cần thêm vào graph.
Tôi không chạy pytest (theo lệnh). Chỉ chạy ruff, so prompt bằng script, grep.

## Kiểm theo AC (BE)
- AC1: domain/checklist.py:134-149 thêm 4 cạnh `-> analyzing`; application/checklist_analysis.py:207-210 `running` -> 409 `checklist_running` (sau kiểm consent), `analyzing` -> `transition` ném `invalid_transition` (giữ cũ). Đạt.
- AC2: analysis.py:212-217 lọc `plan_source != "human"`, rỗng -> `nothing_to_replan` ném trước mọi lần ghi (chưa gọi `set_checklist_state`). Bộ xử lý chỉ ghi `row_nos` của batch (events.py:71-72, 105-108). Đạt.
- AC3: events.py:165-184. Đạt: batch đang chạy -> `failed`, batch `queued` cùng request -> `cancelled`, không gọi `clear_model_plans`, hash tính lại từ toàn bộ dòng, về `ANALYZED` + `failure_reason`. Lần đầu (không có `replan`) đi nhánh cũ 185-190 y nguyên.
- AC4: lập lại thành công đi qua `_complete_if_last` (không đổi) với hash mới; `set_checklist_state` đặt `failure_reason=None`. Không có đường nào xoá `checklist_results`. Đạt về code; thiếu test (N2).
- AC5: audit có hậu tố `:replan` (analysis.py:239-243); consent/ack chạy trước như cũ. Đạt.
- AC6: `replan` lấy từ batch đầu của nhóm mới nhất (analysis.py:364); `failed` khi bất kỳ batch trong nhóm mới nhất có `aborted` (350-355). `request_id` khác nhau mỗi lần yêu cầu nên cờ `aborted` của lần cũ không làm lần sau báo `failed` sai. Đạt.
- AC7: so INSTRUCTIONS với khối trong plan bằng script (ast.literal_eval + so chuỗi): `True` (chỉ lệch newline cuối của literal). `PROMPT_VERSION`, `ChecklistAnalysisJob.prompt_version`, README, docs/claude-local-bridge.md đã đổi. grep `checklist-analysis-v2` ngoài plan/node_modules/.venv/.pytest-artifacts: chỉ còn dòng lịch sử D17 trong ADR (đã chú "v3 ở D18"). Không còn ghim v2 ở dashboard/worker tại thời điểm grep.
- AC8: config.py:157 mặc định 0,3. `plan_problem`/`harden` nhận `min_confidence` truyền vào; chỗ duy nhất đọc setting là events.py:83. Các test cũ truyền 0,6 tường minh vào hàm thuần nên không ngầm giả định mặc định; test mặc định đã sửa (0,29/0,3/0,45/0,59).

## Soi trọng tâm
1. Tranh chấp
   - Hai lập lại cùng lúc: `_writable` khoá hàng checklist (`FOR UPDATE`, populate_existing); yêu cầu thứ hai thấy `analyzing` -> 409 `invalid_transition`; cùng Idempotency-Key -> replay (kiểm sau khoá). Đúng.
   - `edit_rows` khi `analyzing`: analysis.py:272-273 trả `not_analyzed`, nên không dòng nào thành `human` giữa lúc yêu cầu và lúc batch chạy. Cũng nghĩa là người dùng không sửa được trong lúc lập lại (FE cần biết).
   - Lập lại khi batch lần trước còn `queued`/`running`: khi checklist đang `analyzing` thì không yêu cầu mới được. Sau abort, batch `queued` đã bị huỷ; batch lần cũ đang `running` gặp `state != ANALYZING` sẽ tự huỷ. `_siblings` so theo `request_id` đúng vì mỗi yêu cầu có `request_id` riêng.
   - Rủi ro còn lại: N1 (event cũ đã claim, chờ khoá, bị lần yêu cầu mới vượt trước).
2. Abort: không mất kế hoạch; hash tính lại từ DB; `failure_reason` đặt ở abort, xoá khi yêu cầu kế tiếp (`set_checklist_state(ANALYZING)` đặt `failure_reason=None`) và khi hoàn tất. Lần đầu từ `parsed` y nguyên. Cờ `aborted` chỉ nằm trong nhóm batch của lần đó nên không lan sang lần sau.
3. Cổng duyệt/chạy: không thấy chỗ nào cho chạy kế hoạch chưa duyệt.
   - `start_runs` (checklist_execution.py:392-407) cần `approved_for_hash(hash hiện tại)` VÀ state in (APPROVED, DONE). Sau lập lại state là `analyzing`/`analyzed` nên bị từ chối `plan_changed`.
   - `decide(approved=True)` cần state `RESOLVED` và `resolved_plan_hash == digest` (execution.py:324). `resolved_plan_hash` cũ không bị xoá nhưng chỉ khớp khi hash trở lại đúng kế hoạch đã duyệt (cơ chế "sửa đi rồi sửa lại" đã có). Bước tìm phần tử `request()` (checklist_resolve.py:196-218) chạy lại từ `ANALYZED`.
   - Trong lúc `analyzing` kế hoạch cũ vẫn còn nên `decide`/`start_runs` vẫn thấy hash cũ, nhưng cả hai bị state chặn (`resolve_stale`/`invalid_transition`/`plan_changed`).
   - `checklist_export.py:241` yêu cầu `plan_current`; `results()` tính `current` bằng hash. Kết quả cũ không bị hiểu là của kế hoạch mới.
4. Prompt v3 đúng nguyên văn (AC7).
5. Ngưỡng 0,3: xem AC8.

## BLOCKING
Không có.

## Ghi chú (không chặn)
- N1. events.py:62-75 (`execute`) — event của lần yêu cầu cũ không được kiểm "có còn là lần yêu cầu mới nhất" và không bỏ qua dòng đã `human`. Kịch bản: lần yêu cầu cũ R1 (replan) có 2 batch chạy song song; b0 abort, b1 đã được claim và đang chờ `lock_checklist`; người dùng sửa dòng 5 (nay `human`), gửi R2 và R2 lấy được khoá trước b1; b1 thấy `analyzing`, ghi đè dòng 5 bằng kế hoạch model (events.py:105-108) và `_complete_if_last` (141-153) có thể đưa checklist về `analyzed` khi batch R2 còn `queued`. Cần worker chạy song song và thứ tự cấp khoá không thuận lợi: hẹp, và đã có sẵn từ lần phân tích đầu (parsed->analyzing), nhưng lập lại khiến "dòng human bị ghi đè" thành hậu quả mới. Đề nghị: ở `execute`, huỷ batch nếu `analysis.output["request_id"]` khác `request_id` của batch mới nhất trong `list_analyses`; khi `replan` chỉ ghi dòng `plan_source != "human"`. Vài dòng, không đổi hợp đồng.
- N2. Thiếu test cho điều quan trọng nhất của AC4/trọng tâm 3. Không test nào kiểm: sau lập lại từ `approved`/`done`, `POST /runs` bị từ chối `plan_changed` và `decide` bị từ chối khi chưa tìm phần tử lại; `checklist_results` còn nguyên sau lập lại (developer ghi rõ không viết); lập lại lần hai khi đang `analyzing` -> 409; `edit_rows` khi đang lập lại -> `not_analyzed`; event cũ tới muộn (N1). `force_state` ở test parametrize chỉ đặt cột `state`, nên "từ approved" không có bản ghi duyệt thật. Nên bổ sung ít nhất test cổng chạy (rẻ, không cần model) trước khi đo thật.
- N3. Batch trả lời hỏng trong lần lập lại (completed=False không fatal, hoặc crash `analysis_error`) ghi đè kế hoạch cũ TỐT của các dòng đó bằng `manual`/`analysis_failed` (events.py:97-108): hành vi v2 giữ nguyên, plan chủ ý giữ `completed`. Với lập lại đây là mất dữ liệu ở mức dòng so với tinh thần AC3; plan đã chấp nhận và có bước sao lưu (Kiểm chứng 4). Chỉ để user biết.
- N4. Sau lập lại bị abort, nếu người dùng sửa dòng (`edit_rows` đặt `failure_reason=None`) thì `GET /analysis` vẫn `state: "failed"` nhưng `failure_reason: null` (do cờ `aborted` ở batch). FE cần đọc `failed` theo `state`, không theo `failure_reason`; lời nhắn cho fe-developer của developer chưa nhắc trường hợp null này.
- N5. Developer báo 1 test lỗi `test_qa_dump_sources_for_the_worker_check` (OSError đường dẫn), chưa xác minh trên cây sạch; tôi không chạy pytest nên không xác nhận được. Phiên chính nên chạy riêng test này trước khi coi là nhiễu môi trường.

## Over-engineering
- events.py:L170-176: shrink: nhánh `try/except ValueError` rơi về đường lần đầu (xoá kế hoạch model, về `parsed`) gần như không xảy ra khi lập lại (mọi dòng đã có kế hoạch), không có test, và nếu xảy ra thì phá AC3. Giữ vì bộ xử lý không được ném (docstring module); có thể thay bằng ghi `analysis_incomplete` và vẫn về `analyzed` với hash cũ.
- analysis.py:L227: shrink: `| ({"replan": True} if replan else {})` có thể là `"replan": replan`; developer cố ý không ghi khoá cho lần đầu (test khẳng định). Bỏ qua.
Không có `delete:` / `yagni:` / `stdlib:` / `native:`.

## CONVENTION_CHANGE
Không có.

## EVIDENCE
- `uv run ruff check apps packages tests` -> `All checks passed!` (exit 0)
- Script so prompt: `True 5229 5228` (INSTRUCTIONS.rstrip('\n') == khối trong plan; không dòng nào lệch)
- `grep -rln "checklist-analysis-v2"` (trừ plan, node_modules, .venv, .git, .next, .pytest-artifacts) -> chỉ `docs/adr/049-checklist-driven-testing.md` (dòng 153, lịch sử D17)
- `hgraph check --changed` -> exit 1, chỉ `uncovered-changed`
- Đã đọc: git diff 15 file BE, checklist_analysis_events.py, checklist_analysis.py, checklist_execution.py (decide/start_runs/results), checklist_resolve.py (request/_project), checklist_repository.py (set_checklist_state, lock_checklist, claim_analysis, set_state, mark_resolved), checklist_export.py:237-242.
