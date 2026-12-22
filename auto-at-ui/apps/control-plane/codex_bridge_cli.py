"""Dedicated container entrypoint. Doctor never invokes a model or contacts the DB."""

import argparse
import asyncio
import json
import signal
from pathlib import Path

from agents.prompts import agent_loop, codex_exploration
from application.checklist_bridge import ChecklistBridgeService
from application.codex_bridge import BridgeService
from application.codex_generation_bridge import GenerationBridgeService
from config import Settings
from infrastructure.codex_bridge.checklist_process import ChecklistProcess
from infrastructure.codex_bridge.checklist_spool import ChecklistSpool
from infrastructure.codex_bridge.claude_process import ClaudeProcess
from infrastructure.codex_bridge.doctor import doctor
from infrastructure.codex_bridge.generation_process import GenerationProcess
from infrastructure.codex_bridge.generation_spool import GenerationSpool
from infrastructure.codex_bridge.process import CodexProcess
from infrastructure.codex_bridge.spool import FileSpool
from infrastructure.observability.logging import configure_logging

PROMPT_BUILDERS = {
    codex_exploration.PROMPT_VERSION: codex_exploration.build_prompt,
    agent_loop.PROMPT_VERSION: agent_loop.build_prompt,
}


def build_prompt(request, dom: bytes) -> bytes:
    try:
        builder = PROMPT_BUILDERS[request.prompt_version]
    except KeyError:
        raise ValueError("unsupported bridge prompt version") from None
    return builder(request, dom)


def build_engine(settings):
    """The CLI process and the side services of the configured engine: `(process, generation,
    checklist)`. Draft generation stays on Codex; checklist analysis runs only on Claude."""
    timing = dict(poll_seconds=settings.codex_bridge_cancel_poll_seconds,
                  kill_grace_seconds=settings.codex_bridge_kill_grace_seconds)
    if settings.codex_bridge_engine == "claude":
        process = ClaudeProcess(
            settings.codex_bridge_executable, settings.claude_bridge_token_file, **timing,
        )
        checklist = ChecklistBridgeService(
            ChecklistSpool(
                Path(settings.codex_bridge_container_spool) / ".checklist",
                settings.codex_bridge_id, settings.codex_bridge_allowed_tenant,
                owner_uid=settings.codex_bridge_spool_owner_uid,
            ),
            ChecklistProcess(process),
        )
        return process, None, checklist
    process = CodexProcess(settings.codex_bridge_executable, **timing)
    generation = GenerationBridgeService(
        GenerationSpool(
            Path(settings.codex_bridge_container_spool) / ".generation",
            settings.codex_bridge_id, settings.codex_bridge_allowed_tenant,
            owner_uid=settings.codex_bridge_spool_owner_uid,
        ),
        GenerationProcess(CodexProcess(settings.codex_bridge_executable)),
    )
    return process, generation, None


async def run(settings, readiness):
    stopped = asyncio.Event()
    task = asyncio.current_task()
    loop = asyncio.get_running_loop()
    for signum in (signal.SIGINT, signal.SIGTERM):
        loop.add_signal_handler(signum, task.cancel)
    spool = FileSpool(
        Path(settings.codex_bridge_container_spool), settings.codex_bridge_id,
        settings.codex_bridge_allowed_tenant, settings.codex_bridge_max_pending,
        owner_uid=settings.codex_bridge_spool_owner_uid,
    )
    process, generation, checklist = build_engine(settings)
    service = BridgeService(
        settings, spool, process, build_prompt,
        readiness.model_copy(update={"online": True}), generation=generation,
        checklist=checklist,
    )
    try:
        await service.serve(stopped)
    except asyncio.CancelledError:
        stopped.set()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("doctor", "run"))
    args = parser.parse_args()
    settings = Settings(_env_file=None)
    configure_logging(settings, service="auto-at-codex-bridge")
    readiness = doctor(settings)
    print(json.dumps(readiness.model_dump(mode="json")), flush=True)
    if args.command == "doctor":
        return 0 if readiness.capabilities_qualified and readiness.authenticated else 1
    if (not settings.codex_bridge_enabled or not readiness.configured
            or not readiness.capabilities_qualified or not readiness.authenticated):
        return 1
    try:
        asyncio.run(run(settings, readiness))
    except (OSError, ValueError):
        print('{"failure_code":"bridge_io_error"}')
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
