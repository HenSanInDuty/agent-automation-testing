"""Bridge side: run one checklist analysis job through the existing `ClaudeProcess`.

Same isolation as the Vision jobs (no tools, no MCP, no settings, one structured-output turn); only
the system prompt, the schema and the output parser differ. The schema the control plane wrote to
the spool is compared with the bridge's own copy, so a tampered schema cannot change what is
accepted.
"""

import json

from agents.prompts.checklist_analysis import SYSTEM_PROMPT, build_prompt
from auto_at.contracts.checklist_analysis import ChecklistAnalysis, analysis_schema
from domain.codex_bridge import BridgeProcessResult

from infrastructure.codex_bridge.claude_process import CLAUDE_EFFORT


def checklist_command(executable: str, request, schema: bytes) -> list[str]:
    """Fixed argv, no shell. Identical capability switches to `claude_command`, other prompt."""
    return [
        executable, "-p",
        "--model", request.model, "--effort", CLAUDE_EFFORT,
        "--tools", "",
        "--strict-mcp-config", "--mcp-config", '{"mcpServers":{}}',
        "--setting-sources", "",
        "--disable-slash-commands", "--no-session-persistence",
        "--system-prompt", SYSTEM_PROMPT,
        "--json-schema", json.dumps(json.loads(schema), separators=(",", ":")),
        "--input-format", "stream-json", "--output-format", "stream-json", "--verbose",
    ]


class ChecklistProcess:
    def __init__(self, process):
        self.process = process

    async def run(self, request, directory, payload, stop):
        schema = analysis_schema()
        try:
            if (directory / "response.schema.json").read_bytes() != schema:
                return BridgeProcessResult(failure_code="bridge_malformed_output")
            prompt = build_prompt(payload)
        except (OSError, ValueError):
            return BridgeProcessResult(failure_code="bridge_io_error")
        return await self.process.run(
            request, directory, prompt, stop,
            argv=checklist_command(self.process.executable, request, schema),
            output_parser=ChecklistAnalysis.model_validate_json,
        )
