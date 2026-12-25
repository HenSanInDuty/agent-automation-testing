"""Classify one batch of checklist rows through a bounded model, with one retry on a bad answer.

The model is a port (`AnalysisModel`); this module owns what is sent (five text columns of each row
and, when the page was read, a bounded outline of it and the lines of its page map), how the
answer is checked (exact row coverage, then `harden` per row) and what a failure costs: the rows
of that batch become `manual` / `analysis_failed`. Failures of the bridge itself that no retry
can fix are reported as `fatal` so the caller can stop the whole analysis instead.
"""

import json
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from typing import Any, Protocol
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
# The page map (plan checklist-scan-first): the element lines and the request lines each have
# their own cap, in whole lines, and are sent again with every batch like the outline.
MAP_BYTES = 20_000
REQUEST_BYTES = 6_000
NAME_CHARS = 120
REQUEST_LINE_CHARS = 400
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


def _plain(text: object, limit: int) -> str:
    """One line of data: whitespace runs (so also line breaks) become one space, then cut."""
    return " ".join(str(text).split())[:limit]


def _lines_within(lines: Sequence[str], budget: int) -> tuple[str, bool]:
    """The first whole `lines` that fit `budget` bytes (redacted like the cells), and whether
    some were left out."""
    kept: list[str] = []
    size = 0
    for line in lines:
        text = str(redact_value(line))
        size += len(text.encode()) + 1
        if size > budget:
            return "\n".join(kept), True
        kept.append(text)
    return "\n".join(kept), False


def element_lines(page_map: Mapping[str, Any]) -> list[str]:
    """One line per element of the map: its code, role, name, part of the page and the viewports
    it shows in. An element no locator can pick out has no code and says so, so the model cannot
    choose it. Never a locator, box, picture or address."""
    lines: list[str] = []
    for code, element in (page_map.get("elements") or {}).items():
        shown = [view for view, seen in (element.get("visible") or {}).items() if seen]
        kind = element.get("role") if element.get("kind") == "role" else element.get("kind")
        line = (
            f'{_plain(kind, 40)} "{_plain(element.get("name"), NAME_CHARS)}" '
            f'[{_plain(element.get("region"), 40)}] shown: {"+".join(shown) or "none"}'
        )
        lines.append(
            f"{code} {line}" if element.get("locator_ok") is True
            else f"- {line} (not selectable)"
        )
    return lines


def request_lines(page_map: Mapping[str, Any]) -> list[str]:
    """One line per API request: id, method, path (no query), status, kind and field names."""
    lines: list[str] = []
    for request in page_map.get("requests") or []:
        fields = ", ".join(request.get("fields") or []) if request.get("body_read") else "unknown"
        lines.append(_plain(
            f'{request.get("id")} {request.get("method")} {request.get("path")} '
            f'{request.get("status") or "-"} {request.get("content_type") or "-"} '
            f'fields: {fields or "none"}', REQUEST_LINE_CHARS,
        ))
    return lines


def page_block(
    outline: str | None, page_map: Mapping[str, Any] | None = None
) -> dict[str, object] | None:
    """The page part of the payload: the first whole lines of the outline that fit `PAGE_BYTES`,
    redacted like the cells; `cut` tells the model that the page goes on. With a page map it
    also holds the element lines (at most `MAP_BYTES`) and the request lines (at most
    `REQUEST_BYTES`), each with its own `*_cut` flag."""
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
    block: dict[str, object] = {"outline": "\n".join(lines), "cut": cut} if lines else {}
    if page_map is not None:
        for key, source, budget in (
            ("elements", element_lines(page_map), MAP_BYTES),
            ("requests", request_lines(page_map), REQUEST_BYTES),
        ):
            text, left_out = _lines_within(source, budget)
            if text:
                block |= {key: text, f"{key}_cut": left_out}
    return block or None


def build_payload(
    rows: Sequence[SourceRow], page: str | None = None,
    page_map: Mapping[str, Any] | None = None,
) -> bytes:
    """All that leaves the platform: row_no and the five text columns of each row, redacted of
    credential-looking assignments and cut short, and the page outline, the element lines and
    the request lines when there are any (from `page_map`, a stored map as a plain dict)."""
    cells = [
        {name: str(redact_value(getattr(row, name))) for name in TEXT_COLUMNS} for row in rows
    ]
    block = page_block(page, page_map)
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
    page: str | None = None, page_map: Mapping[str, Any] | None = None,
    transform: Callable[[RowPlan], RowPlan] | None = None,
) -> BatchResult:
    """`page` is the outline of the target page and `page_map` the stored map of its elements
    and requests; each is None when the page was not read. `transform` rewrites every plan the
    model returned just before `harden` (the caller turns element codes into targets there; this
    module does not know the map's model, so the dependency keeps its direction)."""
    rows = sorted(rows, key=lambda row: row.row_no)
    try:
        payload = build_payload(rows, page, page_map)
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
                plan if transform is None else transform(plan),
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
