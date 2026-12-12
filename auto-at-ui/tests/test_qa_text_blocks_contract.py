"""ADR-046 text blocks (last page-text group): worker output must satisfy the Python contract.

The fixture `qa-text-blocks-positive.json` (in the worker's src/fixtures) is shared with
`qa-text-blocks.spec.ts`, which proves the worker emits exactly these items for these pages.
Here every expected item must pass `CodexPageTextItem`, and a full 48-item page text must pass
the observation model (49 items, or too many bytes, must not).
"""

import json
from pathlib import Path

import pytest
from auto_at.contracts.codex_bridge import (
    PAGE_TEXT_MAX_BYTES,
    PAGE_TEXT_MAX_CHARS,
    PAGE_TEXT_MAX_ITEMS,
    CodexDomObservation,
    CodexPageTextItem,
)
from pydantic import ValidationError

FIXTURE = (Path(__file__).resolve().parents[1]
           / "workers/playwright/src/fixtures/qa-text-blocks-positive.json")
CASES = json.loads(FIXTURE.read_text(encoding="utf-8"))["cases"]
ITEMS = [(kind, text) for case in CASES for kind, text in case["expected"]]


def observation(page_text):
    return CodexDomObservation.model_validate({
        "tenant_id": "t", "project_id": "00000000-0000-0000-0000-000000000001",
        "session_id": "00000000-0000-0000-0000-000000000002", "fencing_token": 1,
        "observation_id": "00000000-0000-0000-0000-000000000004",
        "snapshot_id": "00000000-0000-0000-0000-000000000003", "state_fingerprint": "a" * 64,
        "captured_at": "2026-11-26T09:00:00Z", "viewport": {"width": 1280, "height": 720},
        "elements": [], "truncated": False, "scrollable": False, "skipped_count": 0,
        "page_text": page_text, "page_text_truncated": True,
    })


def test_caps_are_the_ones_the_worker_uses():
    assert (PAGE_TEXT_MAX_ITEMS, PAGE_TEXT_MAX_CHARS, PAGE_TEXT_MAX_BYTES) == (48, 160, 4096)
    worker = (FIXTURE.parents[1] / "vision-dom.ts").read_text(encoding="utf-8")
    assert "PAGE_TEXT_ITEMS = 48, PAGE_TEXT_CHARS = 160, PAGE_TEXT_BYTES = 4096" in worker


@pytest.mark.parametrize(("kind", "text"), ITEMS, ids=[f"{i:02d}" for i in range(len(ITEMS))])
def test_every_expected_block_item_is_accepted(kind, text):
    assert kind == "paragraph"
    item = CodexPageTextItem(kind=kind, text=text)
    assert item.text == text and text == " ".join(text.split())  # single spaces, nothing to trim


def test_the_whole_fixture_is_one_valid_page_text():
    assert len(ITEMS) <= PAGE_TEXT_MAX_ITEMS
    observation([{"kind": k, "text": t} for k, t in ITEMS])


def test_48_block_items_pass_and_49_do_not():
    # about 70 bytes each, 3.4 KB for 49 lines
    lines = [{"kind": "paragraph", "text": f"Dòng {i:02d} " + "ệ" * 20} for i in range(49)]
    observation(lines[:48])
    with pytest.raises(ValidationError):
        observation(lines)


def test_block_items_still_obey_the_byte_budget():
    # 452 bytes each
    wide = [{"kind": "paragraph", "text": f"{i:02d}" + "ế" * 150} for i in range(10)]
    observation(wide[:9])
    with pytest.raises(ValidationError, match="byte limit"):
        observation(wide)
