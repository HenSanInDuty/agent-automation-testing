"""ADR-047 (phase 10): assertion candidates the controller verifies, never the model.

The agent writes quotes in the `evidence` of a `met` check whose `source` is `page_text`. A quote
becomes a candidate only when it equals text the session itself observed (page text or a control
name, both already filtered by the worker and by `validate_locator_value`) or sits inside one
page-text item. The expected text therefore always comes from the page, not from the model. Pure
functions, no I/O.
"""

import re
import unicodedata
from collections.abc import Sequence

from auto_at.contracts.vision import validate_locator_value

# Same cap as the worker's page text (`PAGE_TEXT_MAX_CHARS`, codex_bridge.py:127).
CANDIDATE_MAX_CHARS = 160
# What the controller remembers per session (memory only, never stored).
OBSERVED_MAX_ITEMS = 200
# Same cap as the trace contract (`VERIFIED_TEXT_ITEMS_MAX`); a candidate over it counts as dropped.
VERIFIED_ITEMS_MAX = 100
CONTROL_KIND = "control_name"
# ponytail: a quote shorter than this may only match a whole observed item, never a fragment of
# a paragraph, or `'a'` would "verify" against any sentence. Raise it if real runs show noise.
FRAGMENT_MIN_CHARS = 2

_QUOTED = (
    re.compile(r'"([^"]+)"'),
    re.compile(r"“([^”]+)”"),
    # A single quote counts only when it is not an apostrophe inside a word ("don't").
    re.compile(r"(?<!\w)'([^']+)'(?!\w)"),
)


def squash(text: str) -> str:
    """Whitespace collapsed to single spaces, case kept (split idiom of vision_scope.py:8)."""
    return " ".join(text.split())


class ObservedText:
    """Bounded set of (kind, text) the session saw; field values are never added."""

    def __init__(self, limit: int = OBSERVED_MAX_ITEMS):
        self.limit = limit
        self.items: dict[tuple[str, str], None] = {}
        self.truncated = False

    def _add(self, kind: str, text: str) -> None:
        text = squash(text)
        if not text or (kind, text) in self.items:
            return
        if len(self.items) >= self.limit:
            self.truncated = True
            return
        self.items[(kind, text)] = None

    def add(self, observation) -> None:
        """Page text and control names of one observation; an old one without page text is fine."""
        for item in getattr(observation, "page_text", ()) or ():
            self._add(item.kind, item.text)
        for element in getattr(observation, "elements", ()) or ():
            self._add(CONTROL_KIND, element.name or "")


def quoted_segments(text: str) -> list[str]:
    """Quoted parts of `text` in order of appearance, whitespace collapsed, duplicates removed."""
    found = sorted(
        (match.start(), squash(match.group(1)))
        for pattern in _QUOTED for match in pattern.finditer(text)
    )
    return [*dict.fromkeys(segment for _, segment in found if segment)]


def _kind_of(segment: str, observed: ObservedText) -> str | None:
    if len(segment) > CANDIDATE_MAX_CHARS:
        return None
    for kind, text in observed.items:
        if text == segment:
            return kind
    if len(segment) >= FRAGMENT_MIN_CHARS:
        for kind, text in observed.items:
            if kind != CONTROL_KIND and segment in text:
                return kind
    return None


def _comparable(text: str) -> str:
    """Form used only to compare: whitespace collapsed, case folded, Unicode composed (NFC).

    Typed text and page text may spell the same letter composed or decomposed ("ệ" as U+1EC7 or as
    e + U+0323 + U+0302); without NFC they would not overlap. The stored text is never rewritten.
    """
    return unicodedata.normalize("NFC", squash(text).casefold())


def _overlaps(candidate: str, typed: str) -> bool:
    """One of the two texts is the other or sits inside it (case ignored, whitespace collapsed,
    Unicode composed).

    A part shorter than `FRAGMENT_MIN_CHARS` only counts as a whole match, the same rule as
    `_kind_of`, so a typed `"a"` does not mark every sentence that has an `a` in it.
    """
    candidate, typed = _comparable(candidate), _comparable(typed)
    if not candidate or not typed:
        return False
    if candidate == typed:
        return True
    shorter, longer = sorted((candidate, typed), key=len)
    return len(shorter) >= FRAGMENT_MIN_CHARS and shorter in longer


# What the loop remembers of one typed value: the text (memory only, never stored) and the position
# of its `type` step among the `type` steps of the trace, or None when it must not be asserted
# (field is sensitive, the action did not run). A bare string is the same as (text, None).
TypedValue = str | tuple[str, int | None]

_SENSITIVE_FIELD_TERMS = (
    "password", "passwd", "passcode", "mật khẩu", "mat khau", "mật mã", "secret", "token", "cvv",
)


def sensitive_typed_target(input_type: str | None, name: str | None, text: str) -> bool:
    """True for a field/value the draft must never assert: a password-like control, or text the
    credential guard refuses (same filter as an element name, `validate_locator_value`)."""
    folded = unicodedata.normalize("NFC", name or "").casefold()
    if (input_type or "").casefold() == "password":
        return True
    if any(term in folded for term in _SENSITIVE_FIELD_TERMS):
        return True
    try:
        validate_locator_value(text)
    except ValueError:
        return True
    return False


def _pairs(typed: Sequence[TypedValue]) -> list[tuple[str, int | None]]:
    return [(item, None) if isinstance(item, str) else item for item in typed]


def typed_match(text: str, typed: Sequence[TypedValue]) -> tuple[bool, int | None]:
    """-> (holds or is part of a typed value, the one `type` step it can be tied to).

    The step is given only when the text holds, in full, every typed value it overlaps, and those
    values all belong to the same step that can be asserted. A text that is only a part of a typed
    value (page "Balo" for typed "balo da") is flagged but names no step: the requester may type
    something else, so the assertion must not follow the typed value. Two steps, or a value that
    cannot be asserted, also leave the step None.
    """
    touched = [(value, step) for value, step in _pairs(typed) if _overlaps(text, value)]
    if not touched:
        return False, None
    if not all(_comparable(value) in _comparable(text) for value, _ in touched):
        return True, None
    steps = {step for _, step in touched}
    return True, (next(iter(steps)) if len(steps) == 1 else None)


def derived_from_typed(text: str, typed: Sequence[TypedValue]) -> bool:
    """True when `text` holds, or is part of, a value the agent typed in the session (F5).

    The requester may later type another value, so such a candidate would stop matching the page.
    The typed values are only compared here, in memory; they are never stored or returned.
    """
    return typed_match(text, typed)[0]


def verify_quotes(checks, observed: ObservedText, typed: Sequence[TypedValue] = ()) -> dict:
    """Candidates from the `met` checks whose evidence `source` is `page_text` only.

    A check with another source, or none (stored before the field existed), makes no candidate and
    adds nothing to `dropped`: its quote is not wrong, it just cannot be asserted as page text (a
    logo seen only in the screenshot must not become an assertion on the same words in a footer).

    -> {"items": [{"kind", "text", "check_index"[, "derived_from_typed": True[, "typed_step": n]]}],
        "dropped": n, "truncated": bool}
    `dropped` counts quotes that matched nothing observed; `truncated` says the observed set hit
    its cap, so a missing candidate may only mean the text was never remembered.
    `typed` are the values the agent typed in the session: an item that holds, or is part of, one
    gets `derived_from_typed: True` (key absent otherwise, so a session without typed text keeps the
    exact stored shape and trace hash it had before phase 17). `typed_step` is added only when the
    item holds that value in full (see `typed_match`).
    """
    items, dropped = [], 0
    for index, check in enumerate(checks):
        if check.status != "met" or getattr(check, "source", None) != "page_text":
            continue
        for segment in dict.fromkeys(
            [*quoted_segments(check.evidence), *quoted_segments(check.expectation)]
        ):
            kind = _kind_of(segment, observed)
            if kind is None or len(items) >= VERIFIED_ITEMS_MAX:
                dropped += 1
            else:
                item = {"kind": kind, "text": segment, "check_index": index}
                holds, step = typed_match(segment, typed)
                if holds:
                    item["derived_from_typed"] = True
                    if step is not None:
                        item["typed_step"] = step
                items.append(item)
    return {"items": items, "dropped": dropped, "truncated": observed.truncated}
