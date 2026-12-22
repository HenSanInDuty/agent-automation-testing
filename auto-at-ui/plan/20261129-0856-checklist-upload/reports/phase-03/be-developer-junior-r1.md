STATUS: DONE

# Phase 3 — gỡ điều kiện `bridge_engine_not_claude` (be-developer-junior, vòng 1)

CONTEXT_CHECK
- conventions: `AGENTS.md` (Code organization rules, Required checks 5) đã đọc. `docs/code-standards.md` không có trong repo khi chạy lượt này; `docs/api-conventions.md` cũng không có. Không có CONVENTION_ISSUE.
- graphs: không đọc lại graph (lượt này chỉ gỡ một điều kiện trong file đã thuộc phạm vi phase 3; không thêm/xoá file, không đổi import). Graph `checklist-upload` chưa lập (phase 11).
- blast radius: 2 file, cả hai là file phase 3 (`application/checklist_analysis.py`, `tests/test_checklist_analysis_routes.py`). Không đụng `config.py`, `plan.md`, `phase-03-llm-analysis.md`.

Ghi chú: lượt này không có `hgraph brief` mới trong bước 0 vì phạm vi đã khoanh gọn từ r1 (`hgraph impact` của r1 cho `application/checklist_analysis.py` và test route: không có file phụ thuộc ngoài phase 3).

## Việc đã làm

1. Gỡ điều kiện `bridge_engine_not_claude` khỏi `consent_failure`. Thứ tự điều kiện còn lại: `bridge_disabled`, `bridge_tenant_mismatch`, `vision_policy_disabled`, `provider_not_claude_cli`, `dom_transfer_not_accepted`, `bridge_offline`.
2. Gỡ mã này khỏi test route (`break_engine` và một mục parametrize) và khỏi test `consent_failure` (một ca). Không có chỗ nào khác trong `apps/` và `tests/` (grep rỗng, xem dưới).
3. Thêm test cho ca readiness báo provider khác `claude_cli`: `break_readiness_provider` (policy claude_cli, readiness `codex_cli` online/authenticated/qualified) → 409 `{"code": "bridge_offline"}`, 0 hàng `checklist_analyses`, 0 outbox, state `parsed`, không audit `checklist.analysis*`. Ca này trước đó chỉ có ở mức đơn vị (`consent_failure`), chưa có ở mức route.
4. Thêm một khẳng định trong `test_consent_failure_names_the_first_unmet_condition_in_the_documented_order`: với engine `codex` và mọi điều kiện khác đủ, `consent_failure` trả `None` (chứng minh producer không còn bị chặn vì engine).

Không đụng `config.py` (validator engine↔executable giữ nguyên), không đụng plan, không đụng file phase 3 khác.

## Diff thật

Các file này là untracked (`??`), nên `git diff` không hiện. Thay đổi chính xác:

`apps/control-plane/application/checklist_analysis.py` (hàm `consent_failure`, trước → sau):
```
-    if settings.codex_bridge_engine != "claude":
-        return "bridge_engine_not_claude"
     if not policy.enabled:
```

`tests/test_checklist_analysis_routes.py`:
```
-def break_engine(world):
-    world.settings = world.settings.model_copy(update={"codex_bridge_engine": "codex"})
+def break_readiness_provider(world):
+    """The policy says claude_cli, but the bridge that is running reports codex_cli."""
+    world.ready.value = CodexBridgeReadiness(
+        provider="codex_cli", configured=True, online=True, authenticated=True,
+        capabilities_qualified=True)
 ...
-        ("bridge_engine_not_claude", break_engine),
+        ("bridge_offline", break_readiness_provider),
 ...
-        ("bridge_engine_not_claude", settings.model_copy(update={"codex_bridge_engine": "codex"}),
-         TENANT, valid_policy(), ready),
+    # the producer may run with engine `codex`; what matters is the live bridge's readiness
+    codex_engine = settings.model_copy(update={"codex_bridge_engine": "codex"})
+    assert consent_failure(codex_engine, TENANT, valid_policy(), ready) is None
```

## Kiểm tra bằng đọc code

`consent_failure` nhận `readiness` từ `CodexBridgeReadiness` do bridge đang chạy ghi (`infrastructure/codex_bridge/doctor.py:241`, đọc từ heartbeat/readiness của bridge). Vì vậy `readiness.provider` phản ánh bridge thật, không phải cấu hình của producer. Với provider khác `claude_cli`, hàm trả `bridge_offline` (dòng `if readiness.provider != ANALYSIS_PROVIDER or not readiness.ready`), route trả 409 trước khi ghi job (test route ở trên xác nhận 0 hàng và 0 outbox).

Rủi ro còn lại (chỉ nêu, không kiểm được trên máy này): nếu bridge đổi engine giữa lúc kiểm readiness và lúc job được nhặt, job nằm trong spool `.checklist` mà bridge codex không phục vụ, nên sẽ hết hạn rồi thành `manual`/`analysis_failed` thay vì `bridge_offline` ngay. Không sai dữ liệu (không có lần gửi tới Claude), chỉ chậm và thông báo khác. Không sửa ở lượt này.

## Output thật

Test có PostgreSQL (container tạm `jr-p3-pg`, `127.0.0.1:55791`, plugin ngoài repo `scratchpad/jrp3/jrp3db.py` chỉ đổi URL fixture; `PYTHONPATH` dùng đường dẫn Windows):

Nhóm A:
```
CODEX_BRIDGE_ENABLED=false PYTHONPATH="C:/Users/hen/.../scratchpad/jrp3;tests" uv run pytest tests/test_checklist_analysis_routes.py tests/test_checklist_analysis_contract.py tests/test_checklist_analyzer.py tests/test_checklist_bridge.py -p jrp3db -p no:cacheprovider --basetemp=.pytest-artifacts/tmp-jr3 -q -rs
........................................................................ [ 55%]
.........................................................s               [100%]
SKIPPED [1] tests\test_checklist_bridge.py:346: claude -p is Linux-only
129 passed, 1 skipped, 2 warnings in 39.76s
```

Nhóm B (`test_checklist_routes`, `test_checklist_upload`, `test_checklist_phase1_qa`, `test_checklist_xlsx`):
```
SKIPPED [1] tests\test_checklist_xlsx.py:430: CHECKLIST_SAMPLE_XLSX is not set
127 passed, 1 skipped, 6 warnings in 61.39s (0:01:01)
```

Không DB (`tests/test_checklist_*.py`, sau khi `docker rm -f jr-p3-pg`):
```
SKIPPED [1] tests\test_checklist_upload.py:498: isolated PostgreSQL fixture unavailable on 127.0.0.1:55437
SKIPPED [1] tests\test_checklist_upload.py:529: isolated PostgreSQL fixture unavailable on 127.0.0.1:55437
SKIPPED [1] tests\test_checklist_xlsx.py:430: CHECKLIST_SAMPLE_XLSX is not set
151 passed, 107 skipped, 1 warning in 219.67s (0:03:39)
```
107 skip là các test DB-backed khi không có PostgreSQL (đã chạy đủ ở hai nhóm có DB trên).

Ruff:
```
uv run ruff check apps/control-plane/application/checklist_analysis.py tests/test_checklist_analysis_routes.py
All checks passed!
```

Grep:
```
grep -rn bridge_engine_not_claude apps tests --include=*.py
(không có dòng nào, exit 1)
```

Dọn dẹp: `docker rm -f jr-p3-pg` xong; `docker ps -a --filter name=jr-p3-` → 0. Không đụng stack `auto-at-ui-*`. Không commit, không stash, không checkout/reset, không migration, không heredoc. Không mở tiến trình nền nào.

## Việc để phiên chính biết (không sửa ở lượt này)

- `reports/phase-03/be-developer-r1.md`, mục "Cần quyết định hoặc biết" mục đầu và bước 2 của "Quyết định" (stack: đặt `CODEX_BRIDGE_ENGINE=claude` và `CODEX_BRIDGE_EXECUTABLE` ở `control-plane`/`temporal-worker`) không còn cần: theo quyết định 2026-11-29, producer giữ `codex`. Báo cáo r1 và phase doc chưa cập nhật; đó là việc của phiên chính / phase 5 (ADR-049).
- `phase-03-llm-analysis.md` và `plan.md` đã ghi quyết định mới (gạch điều kiện, dòng "Điều kiện engine"): không đổi thêm.
