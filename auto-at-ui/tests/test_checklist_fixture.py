"""Phase 5: the checklist pages of the `task-ui` fixture and their oracle, offline.

The oracle (`benchmarks/targets/task-ui/checklist-oracle.json`) is what the stack run is judged
against (acceptance 6). Here it is checked for consistency, for being renderable, and against the
HTML the fixture really serves (a node subprocess, skipped when node is absent).
"""

import json
import os
import re
import shutil
import socket
import subprocess
import time
import urllib.request
from html.parser import HTMLParser
from pathlib import Path

import pytest
from application.checklist_renderer import (
    CHECK_RENDERERS,
    VIEWPORTS,
    RenderRow,
    render_checklist,
)
from auto_at.contracts.checklist_analysis import RowPlan

TARGET = Path(__file__).resolve().parents[1] / "benchmarks/targets/task-ui"
ORACLE = json.loads((TARGET / "checklist-oracle.json").read_text(encoding="utf-8"))
ROWS = ORACLE["rows"]
STATUSES = {"pass", "fail", "error", "na"}


def plan(row) -> RowPlan:
    return RowPlan.model_validate(row["plan"])


def test_the_oracle_rows_are_valid_plans_numbered_in_order_with_unique_ids():
    assert [row["plan"]["row_no"] for row in ROWS] == list(range(1, len(ROWS) + 1))
    assert len({row["id"] for row in ROWS}) == len(ROWS)
    assert {plan(row).row_class for row in ROWS} == {"check"}
    assert set(ORACLE["pages"]) == {"correct", "broken"}


def test_expectations_follow_the_rules_of_the_plan():
    for row in ROWS:
        hover = CHECK_RENDERERS[row["plan"]["check_kind"]].desktop_only
        for page in ("correct", "broken"):
            expected = row["expected"][page]
            assert set(expected) == set(VIEWPORTS) and set(expected.values()) <= STATUSES
            assert (expected["mobile"] == "na") == hover, row["id"]  # hover x mobile, and only it
            assert hover <= (expected["desktop"] != "na")
        if row.get("control"):  # ambiguous or absent target: error on both pages, never pass
            assert {v for page in row["expected"].values() for v in page.values()} == {"error"}
        if row["defect"] is None:
            assert row["expected"]["correct"] == row["expected"]["broken"], row["id"]


def test_the_oracle_covers_what_the_plan_asks_of_it():
    cells = [v for row in ROWS for page in row["expected"].values() for v in page.values()]
    assert {"pass", "fail", "error", "na"} <= set(cells)
    counts = {row["id"]: row["resolve"]["count"] for row in ROWS}
    assert counts["two-matches"] == 2 and counts["absent-element"] == 0
    assert counts["late-banner"] == 1  # the element that appears after 500 ms
    kinds = {row["plan"]["check_kind"] for row in ROWS}
    assert kinds == set(CHECK_RENDERERS)  # every rendered kind has an oracle row
    assert any(row["plan"]["target"].get("literal_id") for row in ROWS if row["plan"].get("target"))


@pytest.mark.parametrize("mode", ["resolve", "score"])
def test_every_oracle_row_renders_in_every_applicable_viewport(mode):
    rows = [RenderRow(row["plan"]["row_no"], row["area"], plan(row)) for row in ROWS]
    rendering = render_checklist(rows, "http://task-target:7300/checklist", mode)
    assert rendering.unrendered == {}
    seen = {(n, b.viewport) for b in rendering.batches for n in b.row_nos}
    expected = {
        (row["plan"]["row_no"], viewport)
        for row in ROWS for viewport, status in row["expected"]["correct"].items()
        if status != "na"
    }
    assert seen == expected


# -- the pages as served ---------------------------------------------------------------------------


class Page(HTMLParser):
    def __init__(self):
        super().__init__()
        self.tags: list[tuple[str, dict]] = []
        self.anchors: list[tuple[dict, str]] = []  # (attributes, text) of every <a>
        self.title = ""
        self._open: list | None = None
        self._in_title = False

    def handle_starttag(self, tag, attrs):
        self.tags.append((tag, dict(attrs)))
        if tag == "a":
            self._open = [dict(attrs), ""]
        self._in_title = tag == "title"

    def handle_endtag(self, tag):
        if tag == "a" and self._open is not None:
            self.anchors.append((self._open[0], self._open[1].strip()))
            self._open = None
        self._in_title = False

    def handle_data(self, data):
        if self._open is not None:
            self._open[1] += data
        if self._in_title:
            self.title += data

    def by_id(self, ident):
        return [attrs for _, attrs in self.tags if attrs.get("id") == ident]

    def links(self, text):
        return [attrs for attrs, name in self.anchors if name == text]


@pytest.fixture(scope="module")
def served():
    node = shutil.which("node")
    if node is None:
        pytest.skip("node is not installed")
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        port = probe.getsockname()[1]
    process = subprocess.Popen(
        [node, "server.mjs"], cwd=TARGET, env={**os.environ, "PORT": str(port)},
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )
    base = f"http://127.0.0.1:{port}"
    try:
        for _ in range(50):
            try:
                urllib.request.urlopen(base + "/healthz", timeout=1)
                break
            except OSError:
                time.sleep(0.1)
        else:
            pytest.skip("the fixture server did not start")
        yield base
    finally:
        process.kill()
        process.wait(timeout=10)


def fetch(base, path) -> tuple[str, Page]:
    body = urllib.request.urlopen(base + path, timeout=5).read().decode("utf-8")
    page = Page()
    page.feed(body)
    return body, page


def test_the_correct_page_has_what_the_oracle_expects(served):
    body, page = fetch(served, ORACLE["pages"]["correct"])
    assert page.title == "Checklist - Cửa hàng mẫu"
    assert any(a.get("name") == "description" and a["content"] == "Trang mẫu để kiểm checklist"
               for tag, a in page.tags if tag == "meta")
    assert page.by_id("btn-ios") and page.by_id("btn-android") and not page.by_id("btn-andriod")
    downloads = page.by_id("btn-ios") + page.by_id("btn-android")
    assert all(a.get("target") == "_blank" for a in downloads)
    assert len(page.links("Xem thêm")) == 2  # the row that must match twice
    assert page.links("Khuyến mãi") and page.links("Sản phẩm")
    fan = page.links("Fanpage")
    assert len(fan) == 1 and fan[0]["target"] == "_blank" and "facebook.com" in fan[0]["href"]
    assert any(a.get("alt") == "Logo Cửa hàng" for tag, a in page.tags if tag == "img")
    assert "cursor: pointer" in body and ".menu a:hover" in body
    assert "setTimeout" in body and ", 500)" in body and "late-banner" in body
    assert not page.by_id("late-banner")  # not in the HTML: added by the timer


def test_the_broken_page_has_exactly_the_defects_the_oracle_lists(served):
    body, page = fetch(served, ORACLE["pages"]["broken"])
    assert page.title == "Checklist lỗi - Cửa hàng mẫu"
    assert page.by_id("btn-andriod") and not page.by_id("btn-android")
    fan = page.links("Fanpage")
    assert len(fan) == 1 and "target" not in fan[0]
    assert not page.links("Khuyến mãi") and page.links("Sản phẩm")
    assert "cursor: default" in body and ".menu a:hover" not in body
    assert len(page.links("Xem thêm")) == 2 and page.by_id("btn-ios")
    assert "setTimeout" in body and ", 500)" in body
    defects = [
        row["id"] for row in ROWS
        if row["defect"] and not row.get("control") and row["plan"]["row_no"] <= 15
    ]
    assert len(defects) == 6  # one line of the oracle per intentional defect of phase 5


def test_the_old_pages_do_not_link_the_new_ones_and_still_answer(served):
    for path in ("/", "/login", "/todos", "/tabs", "/search", "/broken"):
        body, _ = fetch(served, path)
        assert "/checklist" not in body, path
    assert re.search(r"Chào mừng đến với Task UI", fetch(served, "/")[0])
