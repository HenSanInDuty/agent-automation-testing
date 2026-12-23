"""Classify one batch of checklist rows through a bounded model, with one retry on a bad answer.

The model is a port (`AnalysisModel`); this module owns what is sent (five text columns of each row
and, when the page was read, a bounded outline of it), how the answer is checked (exact row
coverage, then `harden` per row) and what a failure costs: the rows of that batch become `manual`
/ `analysis_failed`. Failures of the bridge itself that no retry can fix are reported as `fatal`
so the caller can stop the whole analysis instead.
"""

import json
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Protocol
from uuid import UUID, uuid5

from auto_at.contracts.checklist_analysis import (
    ChecklistAnalysisResponse,
    RowPlan,
    harden,
    manual_plan,
)

from agents.shared.redaction import redact_value

# A bridge that is offline, logged out or revoked will not recover within this analysis.
FATAL_CODES = frozenset({
    "bridge_offline", "bridge_login_required", "bridge_policy_revoked", "bridge_cli_unsupported",
    "bridge_model_unavailable", "bridge_queue_full",
})
# Only an answer that broke the contract is worth asking for again; a timeout or an output over
# the size limit would just repeat.
RETRYABLE_CODES = frozenset({"bridge_malformed_output"})
CELL_LIMITS = (400, 200, 100)
MAX_PAYLOAD_BYTES = 100_000
# The page outline (decision D20) takes at most this much of the payload, in whole lines, each
# line at most PAGE_LINE_CHARS long. Sent again with every batch, so it is kept small.
PAGE_BYTES = 30_000
PAGE_LINE_CHARS = 200
TEXT_COLUMNS = ("page", "area", "item", "content", "label")


class SourceRow(Protocol):
    row_no: int
    page: str
    area: str
    item: str
    content: str
    label: str


class AnalysisModel(Protocol):
    async def analyze(self, job_id: UUID, payload: bytes) -> ChecklistAnalysisResponse: ...


@dataclass(frozen=True)
class BatchResult:
    plans: list[RowPlan]
    completed: bool
    failure_reason: str | None = None
    fatal: str | None = None
    attempts: int = 0
    input_tokens: int = 0
    output_tokens: int = 0


def page_block(outline: str | None) -> dict[str, object] | None:
    """The page part of the payload: the first whole lines of the outline that fit `PAGE_BYTES`,
    redacted like the cells. `cut` tells the model that the page goes on."""
    lines: list[str] = []
    size, cut = 0, False
    for raw in str(redact_value(outline or "")).splitlines():
        line = raw.rstrip()
        if not line.strip():
            continue
        if len(line) > PAGE_LINE_CHARS:
            line = line[:PAGE_LINE_CHARS] + " …"
        size += len(line.encode()) + 1
        if size > PAGE_BYTES:
            cut = True
            break
        lines.append(line)
    return {"outline": "\n".join(lines), "cut": cut} if lines else None


def build_payload(rows: Sequence[SourceRow], page: str | None = None) -> bytes:
    """All that leaves the platform: row_no and the five text columns of each row, redacted of
    credential-looking assignments and cut short, and the page outline when there is one."""
    cells = [
        {name: str(redact_value(getattr(row, name))) for name in TEXT_COLUMNS} for row in rows
    ]
    block = page_block(page)
    for limit in CELL_LIMITS:
        document: dict[str, object] = {
            "rows": [
                {"row_no": row.row_no} | {name: text[:limit] for name, text in cell.items()}
                for row, cell in zip(rows, cells, strict=True)
            ]
        }
        if block is not None:
            document["page"] = block
        data = json.dumps(document, ensure_ascii=False, separators=(",", ":")).encode()
        if len(data) <= MAX_PAYLOAD_BYTES:
            return data
    raise ValueError("payload_too_large")


def _manual_batch(
    rows: Sequence[SourceRow], reason: str, attempts: int = 0, input_tokens: int = 0,
    output_tokens: int = 0,
) -> BatchResult:
    plans = [manual_plan(row.row_no, 0.0, "analysis_failed") for row in rows]
    return BatchResult(
        plans, completed=False, failure_reason=reason, attempts=attempts,
        input_tokens=input_tokens, output_tokens=output_tokens,
    )


async def analyze_batch(
    model: AnalysisModel, rows: Sequence[SourceRow], *, job_id: UUID, min_confidence: float,
    page: str | None = None,
) -> BatchResult:
    """`page` is the outline of the target page, or None when it was not read."""
    rows = sorted(rows, key=lambda row: row.row_no)
    try:
        payload = build_payload(rows, page)
    except ValueError:
        return _manual_batch(rows, "payload_too_large")
    by_number = {row.row_no: row for row in rows}
    input_tokens = output_tokens = 0
    failure = "analysis_failed"
    attempts = 0
    for attempt in range(2):
        attempts += 1
        response = await model.analyze(job_id if attempt == 0 else uuid5(job_id, "retry"), payload)
        if response.usage is not None:
            input_tokens += response.usage.input_tokens
            output_tokens += response.usage.output_tokens
        if response.failure_code is not None:
            if response.failure_code in FATAL_CODES:
                return BatchResult(
                    [], completed=False, failure_reason=response.failure_code,
                    fatal=response.failure_code, attempts=attempts,
                    input_tokens=input_tokens, output_tokens=output_tokens,
                )
            failure = response.failure_code
            if response.failure_code in RETRYABLE_CODES:
                continue
            break
        output = response.output
        try:
            if output is None:  # unreachable: the contract demands an output or a failure code
                raise ValueError("no output")
            output.require_rows(by_number)
        except ValueError:
            failure = "invalid_output"
            continue
        plans = [
            harden(
                plan,
                [getattr(by_number[plan.row_no], name) for name in TEXT_COLUMNS],
                min_confidence=min_confidence,
            )
            for plan in sorted(output.rows, key=lambda plan: plan.row_no)
        ]
        return BatchResult(
            plans, completed=True, attempts=attempts,
            input_tokens=input_tokens, output_tokens=output_tokens,
        )
    return _manual_batch(
        rows, failure, attempts=attempts, input_tokens=input_tokens, output_tokens=output_tokens
    )
