# Quyết định của user sau phase 15c r1 (ESCALATE F2), 2026-11-28

F2: **mở rộng phạm vi 15c** sang `apps/control-plane/application/vision_agent_loop.py` (`ObservedText` verify theo quan sát cuối
trước khi model kết luận, không cộng dồn mọi quan sát) + test (`tests/test_vision_verified_text.py` / `tests/test_vision_agent_loop*.py`),
theo đề xuất trong `be-developer-r1.md`. Không đổi contract `AgentTaskTrace`/`trace_hash`; renderer giữ nguyên. Phase 16 r2 dùng phiên mới.
