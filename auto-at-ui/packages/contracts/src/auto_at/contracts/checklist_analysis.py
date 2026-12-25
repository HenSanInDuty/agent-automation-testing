"""Closed contracts for the model's analysis of an uploaded checklist, and the private bridge job.

The model only proposes a `RowPlan` per row; the platform validates it (`plan_problem`), demotes
anything invalid or below the confidence floor (`checklist_min_confidence`, default 0.3) to
`manual` (`harden`, never the other way) and a human approves. Of a row, only the five
text columns ever reach the model; the verdict columns, notes, file name and target URL never do.
Since prompt v5 the model may also get an outline of the target page (roles and names, decision
D20); since v6 a target can say which part of the page it is in (`within`, decision D21); since
v7 it can name an element of the page map by its code (`element`, plan checklist-scan-first) and
four more kinds exist (`request_ok`, `image_loaded`, `link_ok`, `api_text_match`).
Hard-coded values (keywords, parameter whitelists) live here so the rules are reviewable.
"""

import json
import re
import unicodedata
from collections.abc import Callable, Iterable
from datetime import datetime
from typing import Annotated, Literal
from uuid import UUID

from auto_at.contracts.codex_bridge import CodexUsage, FailureCode
from pydantic import BaseModel, ConfigDict, Field, StrictBool, StrictInt, model_validator

CheckKind = Literal[
    "text_present",
    "viewport_visible",
    "link_target_blank",
    "cursor_on_hover",
    "style_on_hover",
    "attribute_literal",
    "seo_meta",
    "url_slug",
    "carousel_autoplay",
    "network_state",
    "request_ok",
    "image_loaded",
    "link_ok",
    "api_text_match",
]
RowClass = Literal["check", "agent", "manual"]
ManualReason = Literal[
    # set by the platform
    "analysis_failed",
    "low_confidence",
    "agent_task_mutating",
    "literal_id_not_in_source",
    "params_not_allowed",
    "target_missing",
    # chosen by the model (or a person)
    "design_comparison",
    "needs_account",
    "not_observable",
    "no_question",  # a heading, a note, an empty row: nothing to check, by hand or otherwise
    "other",
]

PROMPT_VERSION = "checklist-analysis-v7"
ANALYSIS_PROVIDER = "claude_cli"
ANALYSIS_MODEL = "claude-opus-5-5"
MAX_OUTPUT_BYTES = 65_536
MAX_BATCH_SECONDS = 120

# Rule 2 (ADR-049 addendum, decision D17): an agent task is refused when it ASKS to change data,
# not when it merely names a button ("Check that the "Tải game" button is shown" is accepted).
# These lists are mirrored by packages/contracts/fixtures/checklist-agent-task-rule.json (binding
# for the tests of both sides) and by the dashboard (apps/dashboard/app/checklist-words.ts).
HARD_TERMS = ("password=",)
SUBSTRING_KEYWORDS = (
    "gửi", "đăng ký", "đăng kí", "đăng nhập", "nạp", "thanh toán", "xoá", "xóa", "đặt hàng",
    "tải", "submit", "register", "login", "pay", "delete", "download", "send",
)
WHOLE_WORD_KEYWORDS = ("log in", "sign in", "sign up", "check out", "checkout")
INTERACTION_TERMS = (
    "click", "press", "tap", "type", "fill", "enter", "input", "select", "choose", "tick",
    "toggle", "upload", "drag", "nhấn", "bấm", "nhấp", "nhập", "điền", "gõ", "chọn", "tích",
    "kéo",
    "with", "work", "works", "working", "flow", "process", "successfully",
    "create", "creates", "với", "chức năng", "hoạt động", "thành công", "luồng", "quy trình",
)
OBSERVATION_STARTERS = (
    "hover", "look", "check", "verify", "read", "count", "scroll", "observe", "see", "compare",
    "inspect", "find", "note", "report", "view", "di chuột", "rê chuột", "kiểm tra", "xem",
    "đọc", "đếm", "cuộn", "quan sát",
)
LEAD_WORDS = (
    "to", "can", "could", "and", "then", "or", "try", "please", "will", "must", "should", "để",
    "có thể", "rồi", "và", "hãy", "thử", "sẽ", "phải",
    "also", "finally", "now", "otherwise", "after", "before", "while", "by", "using", "via",
    "when", "if", "you", "after that", "khi", "sau khi", "trước khi", "bằng cách", "sau đó", "nếu",
)
# Every word the rule can report, in the order it reports them.
MUTATING_KEYWORDS = (*SUBSTRING_KEYWORDS, *WHOLE_WORD_KEYWORDS, *HARD_TERMS)

# Kinds that describe a single page rather than an element need no `target`.
PAGE_LEVEL_KINDS = frozenset({"url_slug", "seo_meta", "network_state", "request_ok"})
# Kinds that can be asked of several named elements in one row (`RowPlan.targets`): the same
# question, with the same params, for each of them. The row passes only when every one passes.
MULTI_TARGET_KINDS = frozenset(
    {"viewport_visible", "link_target_blank", "cursor_on_hover", "style_on_hover", "image_loaded"}
)
MAX_TARGETS = 8
# The part of the page a target is in (`TargetRef.within`): one of the five page landmarks, as
# the page outline writes them, or "outside" for an element that is in none of them (a floating
# bar, a pop-up). It tells two elements with the same role and name apart.
Within = Literal["banner", "navigation", "main", "contentinfo", "complementary", "outside"]

_Param = str | StrictInt | StrictBool


def _text(value: object) -> bool:
    return isinstance(value, str) and 0 < len(value) <= 200


def _flag(value: object) -> bool:
    return isinstance(value, bool)


def _milliseconds(value: object) -> bool:
    return type(value) is int and 100 <= value <= 60_000


def _field_path(value: object) -> bool:
    """A path of field names of a JSON reply ("data.shop.items[].title"), never a value."""
    return (
        isinstance(value, str)
        and 0 < len(value) <= 120
        and re.fullmatch(r"[A-Za-z0-9_.$\[\]-]+", value) is not None
    )


def _choice(*allowed: str) -> Callable[[object], bool]:
    return lambda value: isinstance(value, str) and value in allowed


# params accepted per kind: key -> value validator. Anything else is outside the whitelist.
PARAM_RULES: dict[str, dict[str, Callable[[object], bool]]] = {
    "text_present": {"text": _text},
    "viewport_visible": {},
    "link_target_blank": {"href_contains": _text},
    "cursor_on_hover": {"cursor": _text},
    "style_on_hover": {"property": _text},
    "attribute_literal": {"attribute": _text, "value": _text},
    "seo_meta": {"meta": _text, "value": _text},
    "url_slug": {"slug": _text},
    "carousel_autoplay": {"interval_ms": _milliseconds, "pause_on_hover": _flag},
    "network_state": {
        "url_pattern": _text,
        "state": _choice("loading", "empty", "error"),
        "expect_text": _text,
    },
    "request_ok": {"url_pattern": _text},
    "image_loaded": {},
    "link_ok": {},
    "api_text_match": {"url_pattern": _text, "field": _field_path},
}
# Params a kind cannot do without: a row that lacks one is `params_not_allowed`.
REQUIRED_PARAMS: dict[str, tuple[str, ...]] = {"api_text_match": ("url_pattern", "field")}
# `TargetRef.element`: the code of an element of the page map (`application/checklist_map.py`).
ELEMENT_PATTERN = r"^e_[0-9a-f]{6,10}$"


class _Closed(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, allow_inf_nan=False)


class TargetRef(_Closed):
    """How to find the element: a description, never a CSS selector or script."""

    role: str | None = Field(default=None, max_length=40)
    name: str | None = Field(default=None, max_length=200)
    text: str | None = Field(default=None, max_length=200)
    alt: str | None = Field(default=None, max_length=200)
    label: str | None = Field(default=None, max_length=200)
    literal_id: str | None = Field(default=None, max_length=200)
    # Narrows any of the ways above to one part of the page; alone it finds nothing.
    within: Within | None = None
    # The code of the page-map element this target came from. The platform rebuilds the other
    # fields from the map (`expand`); alone it is still an empty target.
    element: str | None = Field(default=None, max_length=20, pattern=ELEMENT_PATTERN)

    @model_validator(mode="before")
    @classmethod
    def _name_without_role_is_text(cls, data: object) -> object:
        """A name with no role cannot be looked up by role: read it as the visible text.

        The model often names the control and leaves the role out; without this the whole
        proposal was dropped as `target_missing`.
        """
        if isinstance(data, dict) and data.get("name") and not data.get("role"):
            data = dict(data)
            name = data.pop("name")
            if not data.get("text"):
                data["text"] = name
        return data

    def is_empty(self) -> bool:
        return not any(
            (self.role and self.name, self.text, self.alt, self.label, self.literal_id)
        )


class RowPlan(_Closed):
    """What to do with one row. `row_class` is the field the checklist class counts read."""

    row_no: int = Field(ge=1)
    row_class: RowClass
    confidence: float = Field(ge=0, le=1)
    check_kind: CheckKind | None = None
    target: TargetRef | None = None
    # Two or more elements asked the same question (`MULTI_TARGET_KINDS`); then `target` is None.
    targets: list[TargetRef] | None = Field(default=None, max_length=MAX_TARGETS)
    params: dict[Annotated[str, Field(max_length=40)], _Param] = Field(
        default_factory=dict, max_length=8
    )
    agent_task: str | None = Field(default=None, max_length=500)
    manual_reason: ManualReason | None = None

    @model_validator(mode="before")
    @classmethod
    def _one_target_or_a_list(cls, data: object) -> object:
        """`target` holds a single element and `targets` two or more, never both.

        A `target` given next to `targets` joins the list, repeats are dropped, and a list that
        is left with one element becomes `target`.
        """
        if not isinstance(data, dict) or not isinstance(data.get("targets"), list):
            return data
        data = dict(data)
        # An empty entry is kept: it must be refused as `target_missing`, not dropped unseen.
        listed = [item for item in (data.get("target"), *data["targets"]) if item is not None]
        unique = [item for at, item in enumerate(listed) if item not in listed[:at]]
        data["target"] = unique[0] if len(unique) == 1 else None
        data["targets"] = unique if len(unique) > 1 else None
        return data

    @model_validator(mode="after")
    def required_for_class(self) -> "RowPlan":
        if self.row_class == "check" and self.check_kind is None:
            raise ValueError("a check row needs check_kind")
        if self.row_class == "agent" and not (self.agent_task and self.agent_task.strip()):
            raise ValueError("an agent row needs agent_task")
        if self.row_class == "manual" and self.manual_reason is None:
            raise ValueError("a manual row needs manual_reason")
        return self


class ChecklistAnalysis(_Closed):
    """The model's whole answer for one batch: exactly one plan per requested row."""

    rows: list[RowPlan] = Field(min_length=1, max_length=200)

    @model_validator(mode="after")
    def unique_rows(self) -> "ChecklistAnalysis":
        numbers = [plan.row_no for plan in self.rows]
        if len(set(numbers)) != len(numbers):
            raise ValueError("duplicate row_no")
        return self

    def require_rows(self, expected: Iterable[int]) -> None:
        """Raise `ValueError` unless the answer covers exactly the requested rows."""
        if {plan.row_no for plan in self.rows} != set(expected):
            raise ValueError("answer does not cover exactly the requested rows")


def analysis_schema() -> bytes:
    """The JSON schema the bridge enforces on the structured output (deterministic bytes)."""
    schema = ChecklistAnalysis.model_json_schema()
    return json.dumps(schema, sort_keys=True, separators=(",", ":")).encode()


# Whitespace, one explicit set shared with the dashboard: str.strip() and JS trim() disagree on
# U+0085, U+001C-U+001F and U+FEFF, so every character of this set becomes a plain space first.
_WHITESPACE = frozenset(
    "\t\n\v\f\r\x1c\x1d\x1e\x1f \x85\xa0\u1680\u2028\u2029\u202f\u205f\u3000"
    + "".join(chr(code) for code in range(0x2000, 0x200B))
)


def _fold(value: str) -> str:
    """NFKC, no format characters (zero-width, soft hyphen, BOM ...), plain spaces, lower case."""
    text = unicodedata.normalize("NFKC", value)
    text = "".join(
        " " if char in _WHITESPACE else char
        for char in text
        if unicodedata.category(char) != "Cf"
    )
    return text.lower()


def _is_word_char(char: str) -> bool:
    return unicodedata.category(char)[0] in "LN"


def _word_at(text: str, start: int, word: str) -> bool:
    """`word` sits at `start` and no letter or digit touches it on either side."""
    end = start + len(word)
    return (
        text.startswith(word, start)
        and not (start > 0 and _is_word_char(text[start - 1]))
        and not (end < len(text) and _is_word_char(text[end]))
    )


def _occurrences(text: str, word: str, *, whole: bool) -> list[int]:
    found, at = [], text.find(word)
    while at != -1:
        if not whole or _word_at(text, at, word):
            found.append(at)
        at = text.find(word, at + 1)
    return found


def _ends_with_word(before: str, term: str) -> bool:
    """`before` ends with `term` as a whole word."""
    return before.endswith(term) and not (
        len(before) > len(term) and _is_word_char(before[-len(term) - 1])
    )


def _starts_an_action(before: str) -> bool:
    """What precedes a word reads as 'now do': nothing, . ; , : or a lead word."""
    before = before.rstrip(" ")
    return (
        before == ""
        or before[-1] in ".;,:"
        or any(_ends_with_word(before, _fold(lead)) for lead in LEAD_WORDS)
    )


_QUOTE_PAIRS = (('"', '"'), ("“", "”"), ("«", "»"))
_NAME_MAX_CHARS = 40
_NAME_MAX_WORDS = 5


# After these a quoted span is still read as one more name in a list ("Tải game" and "Đăng Ký").
_LIST_LEADS = frozenset({"and", "or", "và"})


def _quote_starts_action(before: str) -> bool:
    """A quoted span stands where an instruction stands: text start, . ; or a lead word."""
    before = before.rstrip(" ")
    return (
        before == ""
        or before[-1] in ".;"
        or any(
            _ends_with_word(before, _fold(lead))
            for lead in LEAD_WORDS
            if lead not in _LIST_LEADS
        )
    )


def _is_name(inner: str, before: str) -> bool:
    """A quoted span is a control's name: short, and not where an instruction would stand."""
    if len(inner) > _NAME_MAX_CHARS or len([w for w in inner.split(" ") if w]) > _NAME_MAX_WORDS:
        return False
    if _quote_starts_action(before):
        return False
    before = before.rstrip(" ")
    return not any(_ends_with_word(before, _fold(term)) for term in INTERACTION_TERMS)


def _without_quoted(text: str) -> str:
    """`text` with each quoted name replaced by one space; an unclosed mark removes nothing.

    A span that is too long to be a name, or sits where an instruction stands, keeps its words
    (the marks become spaces).
    """
    out, i = "", 0
    while i < len(text):
        close = next((c for o, c in _QUOTE_PAIRS if text[i] == o), None)
        end = text.find(close, i + 1) if close else -1
        if end != -1:
            inner = text[i + 1 : end]
            out += " " if _is_name(inner, out) else f" {inner} "
            i = end + 1
        else:
            out += text[i]
            i += 1
    return out


def agent_task_refusal(task: str) -> str | None:
    """The word for which an agent task is refused, or None when it only looks and reads.

    A hard term refuses at once, even inside quotes. Otherwise quoted names (button names) are
    ignored; a keyword refuses unless the task starts with an observation verb, asks for no
    interaction and uses no keyword as an instruction. See the fixture for the exact rule.
    """
    full = _fold(task or "")
    for hard in HARD_TERMS:
        if _fold(hard) in full:
            return hard
    text = _without_quoted(full)
    hits = [
        (word, at)
        for word, whole in (
            *((w, False) for w in SUBSTRING_KEYWORDS), *((w, True) for w in WHOLE_WORD_KEYWORDS)
        )
        if (at := _occurrences(text, _fold(word), whole=whole))
    ]
    if not hits:
        return None
    blank = list(text)
    for word, places in hits:
        for at in places:
            blank[at : at + len(_fold(word))] = " " * len(_fold(word))
    blanked = "".join(blank)
    first = hits[0][0]
    if any(_occurrences(blanked, _fold(t), whole=True) for t in INTERACTION_TERMS):
        return first
    trimmed = text.strip(" ")
    if not any(
        trimmed.startswith(_fold(s))
        and not (len(_fold(s)) < len(trimmed) and _is_word_char(trimmed[len(_fold(s))]))
        for s in OBSERVATION_STARTERS
    ):
        return first
    for word, places in hits:
        if any(_starts_an_action(text[:at]) for at in places):
            return word
    return None


def plan_problem(
    plan: RowPlan, source_texts: Iterable[str], *, min_confidence: float | None
) -> ManualReason | None:
    """The reason `plan` cannot stay as proposed, or None. Never promotes a row.

    `min_confidence` is None for a person's edit (a person's decision needs no confidence).
    """
    if min_confidence is not None and plan.confidence < min_confidence:
        return "low_confidence"
    if plan.row_class == "agent":
        if agent_task_refusal(plan.agent_task or "") is not None:
            return "agent_task_mutating"
    if plan.row_class != "check":
        return None
    rules = PARAM_RULES.get(plan.check_kind or "")
    if rules is None or any(
        key not in rules or not rules[key](value) for key, value in plan.params.items()
    ) or any(key not in plan.params for key in REQUIRED_PARAMS.get(plan.check_kind or "", ())):
        return "params_not_allowed"
    if plan.targets is not None:
        if plan.check_kind not in MULTI_TARGET_KINDS:
            return "params_not_allowed"
        if any(target.is_empty() for target in plan.targets):
            return "target_missing"
    elif plan.check_kind not in PAGE_LEVEL_KINDS and (
        plan.target is None or plan.target.is_empty()
    ):
        return "target_missing"
    literal_ids = [
        target.literal_id
        for target in (plan.targets or [plan.target])
        if target is not None and target.literal_id
    ]
    if literal_ids:
        cells = [unicodedata.normalize("NFC", text) for text in source_texts]
        for literal_id in literal_ids:
            if not any(unicodedata.normalize("NFC", literal_id) in cell for cell in cells):
                return "literal_id_not_in_source"
    return None


def manual_plan(row_no: int, confidence: float, reason: ManualReason) -> RowPlan:
    return RowPlan(
        row_no=row_no, row_class="manual", confidence=confidence, manual_reason=reason
    )


def harden(
    plan: RowPlan, source_texts: Iterable[str], *, min_confidence: float | None
) -> RowPlan:
    """`plan` with fields foreign to its class dropped, or a `manual` plan when it has a problem."""
    reason = plan_problem(plan, source_texts, min_confidence=min_confidence)
    if reason is not None:
        return manual_plan(plan.row_no, plan.confidence, reason)
    if plan.row_class == "check":
        return plan.model_copy(update={"agent_task": None, "manual_reason": None})
    if plan.row_class == "agent":
        return RowPlan(
            row_no=plan.row_no, row_class="agent", confidence=plan.confidence,
            agent_task=plan.agent_task,
        )
    return manual_plan(plan.row_no, plan.confidence, plan.manual_reason or "other")


class ChecklistAnalysisJob(_Closed):
    """One batch sent to the Claude bridge. Carries the three fields `ClaudeProcess.run` reads."""

    protocol: Literal["checklist-analysis-v1"] = "checklist-analysis-v1"
    job_id: UUID
    bridge_id: UUID
    tenant_id: str = Field(min_length=1, max_length=200)
    project_id: UUID
    correlation_id: UUID
    provider: Literal["claude_cli"] = "claude_cli"
    model: Literal["claude-opus-5-5"] = "claude-opus-5-5"
    stage: Literal["analysis"] = "analysis"
    prompt_version: Literal["checklist-analysis-v7"] = "checklist-analysis-v7"
    input_hash: str = Field(pattern=r"^[a-f0-9]{64}$")
    input_bytes: int = Field(ge=1, le=100_000)
    max_output_bytes: int = Field(default=MAX_OUTPUT_BYTES, ge=1, le=MAX_OUTPUT_BYTES)
    created_at: datetime
    deadline: datetime

    @model_validator(mode="after")
    def bounded_deadline(self) -> "ChecklistAnalysisJob":
        if (
            self.created_at.tzinfo is None
            or self.deadline.tzinfo is None
            or not 0 < (self.deadline - self.created_at).total_seconds() <= MAX_BATCH_SECONDS
        ):
            raise ValueError("invalid analysis deadline")
        return self


class ChecklistAnalysisResponse(_Closed):
    request_hash: str = Field(pattern=r"^[a-f0-9]{64}$")
    output: ChecklistAnalysis | None = None
    failure_code: FailureCode | None = None
    usage: CodexUsage | None = None

    @model_validator(mode="after")
    def exclusive_result(self) -> "ChecklistAnalysisResponse":
        if (self.output is None) == (self.failure_code is None):
            raise ValueError("exactly one analysis result required")
        return self
