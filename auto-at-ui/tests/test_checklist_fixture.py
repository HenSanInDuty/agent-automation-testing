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
import urllib.error
import urllib.parse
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


# -- pages of the page scan (scan-first plan, phase 1; cases S1..S22 in phase-01/spike.md)

_VOID = {"img", "meta", "link", "input", "br", "hr"}
_LANDMARKS = ("nav", "footer", "main", "header")
_SENTINEL = re.compile(r"SENTINEL-[A-Z]+-[0-9a-f]+")


class Node:
    def __init__(self, tag, attrs, ancestors):
        self.tag, self.attrs, self.ancestors = tag, attrs, ancestors
        self.text = ""
        self.image_alt = ""

    @property
    def name(self) -> str:
        return " ".join((self.attrs.get("aria-label") or self.text or self.image_alt).split())

    @property
    def landmark(self) -> str | None:
        return next((tag for tag in reversed(self.ancestors) if tag in _LANDMARKS), None)


class Tree(HTMLParser):
    """Every element with ancestors and text, and the text a person reads (no script, style)."""

    def __init__(self):
        super().__init__()
        self.nodes: list[Node] = []
        self.visible: list[str] = []
        self._stack: list[Node] = []

    def handle_starttag(self, tag, attrs):
        node = Node(tag, dict(attrs), tuple(n.tag for n in self._stack))
        self.nodes.append(node)
        if tag in _VOID:
            for parent in self._stack:
                parent.image_alt += node.attrs.get("alt", "")
        else:
            self._stack.append(node)

    def handle_endtag(self, tag):
        for index in range(len(self._stack) - 1, -1, -1):
            if self._stack[index].tag == tag:
                del self._stack[index:]
                return

    def handle_data(self, data):
        for node in self._stack:
            node.text += data
        if not any(node.tag in {"script", "style", "title"} for node in self._stack):
            self.visible.append(data)

    def find(self, tag, **attrs) -> list[Node]:
        return [
            n for n in self.nodes
            if n.tag == tag and all(n.attrs.get(k) == v for k, v in attrs.items())
        ]

    def named(self, tag, name) -> list[Node]:
        return [n for n in self.nodes if n.tag == tag and n.name == name]

    def interactive(self) -> list[tuple[str, str]]:
        return [
            (n.tag, n.name) for n in self.nodes
            if n.tag == "button" or (n.tag == "a" and "href" in n.attrs)
        ]

    def visible_text(self) -> str:
        return " ".join(" ".join(self.visible).split())


def get(base, path, timeout=10):
    try:
        with urllib.request.urlopen(base + path, timeout=timeout) as reply:
            return reply.status, reply.headers, reply.read()
    except urllib.error.HTTPError as error:
        return error.code, error.headers, error.read()


def scan_tree(base, path) -> tuple[str, Tree]:
    status, _, raw = get(base, path)
    assert status == 200, path
    body = raw.decode("utf-8")
    tree = Tree()
    tree.feed(body)
    return body, tree


def api_json(base, path):
    status, headers, raw = get(base, path)
    return status, headers, json.loads(raw)


def test_scan_page_has_the_cases_of_the_elements(served):
    body, tree = scan_tree(served, "/scan")
    contact = tree.named("a", "Liên hệ")  # S1: one name, two landmarks, so two different locators
    assert sorted(n.landmark for n in contact) == ["footer", "nav"]
    twins = tree.named("button", "Thêm vào giỏ")  # S2: one name, one main, nothing tells them apart
    assert len(twins) == 2 and {n.landmark for n in twins} == {"main"}
    nameless = [n for n in tree.find("button", **{"class": "arrow"})]  # S3
    assert len(nameless) == 2 and all(n.name == "" and n.landmark == "main" for n in nameless)
    desktop_only = tree.find("button", **{"class": "only-desktop"})  # S4
    assert [n.name for n in desktop_only] == ["Xem bản đồ cửa hàng"]
    assert [n.name for n in tree.find("button", **{"class": "only-mobile"})] == ["Mở menu"]  # S5
    assert ".only-mobile { display: none; }" in body and "@media (max-width: 700px)" in body
    spacer = tree.find("div", **{"class": "spacer"})[0]  # S6
    below = tree.find("button", id="below-fold")[0]
    assert tree.nodes.index(spacer) < tree.nodes.index(below) and "height: 4000px" in body
    assert len(tree.find("button", id="subscribe")) == 1  # S19


def test_scan_page_has_the_images_of_the_cases(served):
    _, tree = scan_tree(served, "/scan")
    src = {n.attrs["alt"]: n.attrs["src"] for n in tree.nodes if n.tag == "img"}
    assert src["Ảnh bìa cửa hàng"] == "/scan-assets/cover.svg"  # S7: loads
    assert src["Ảnh bị lỗi"] == "/scan-assets/missing.png"  # S8: answers 404
    assert get(served, src["Ảnh bìa cửa hàng"])[0] == 200
    assert get(served, src["Ảnh bị lỗi"])[0] == 404
    lazy = tree.find("img", alt="Ảnh tải lười")[0]  # S9
    spacer = tree.find("div", **{"class": "spacer"})[0]
    assert lazy.attrs["loading"] == "lazy" and tree.nodes.index(spacer) < tree.nodes.index(lazy)
    gallery = [  # S10
        n for n in tree.nodes if n.tag == "img" and n.attrs["alt"].startswith("Ảnh thư viện")
    ]
    assert len(gallery) == 3 and len({n.attrs["src"] for n in gallery}) == 3


def test_scan_page_has_the_six_kinds_of_href_of_the_cases(served):
    _, tree = scan_tree(served, "/scan")
    hrefs = {
        n.name: n.attrs["href"]
        for n in tree.nodes
        if n.tag == "a" and n.attrs.get("href") is not None
    }
    assert hrefs["Xem chính sách"] == "/scan-ok"  # S18a: same site, 200
    assert hrefs["Bài viết cũ"] == "/scan-missing"  # S18b: same site, 404
    assert hrefs["Đối tác"].startswith("https://partner.example.test/")  # S18c: another site
    assert hrefs["Liên kết rỗng"] == ""  # S18d
    assert hrefs["Về đầu trang"] == "#"  # S18e
    assert hrefs["Mở hộp thư"].startswith("javascript:")  # S18f
    assert get(served, "/scan-ok")[0] == 200 and get(served, "/scan-missing")[0] == 404


def test_scan_endpoints_answer_the_request_cases(served):
    status, headers, products = api_json(served, "/api/scan/products")  # S11
    shop = products["data"]["shop"]
    assert status == 200 and headers["content-type"].startswith("application/json")
    assert isinstance(shop["items"], list) and shop["items"][0]["price"]["amount"] == 150000
    assert get(served, "/api/scan/broken")[0] == 500  # S12
    status, headers, raw = get(served, "/api/scan/garbled")  # S13: JSON type, body is not JSON
    assert status == 200 and headers["content-type"].startswith("application/json")
    with pytest.raises(ValueError):
        json.loads(raw)
    status, _, raw = get(served, "/api/scan/big")  # S14
    assert status == 200 and len(raw) > 200_000 and json.loads(raw)["items"]
    status, _, ids = api_json(served, "/api/scan/ids")  # S15
    assert status == 200
    assert any(key.isdigit() for key in ids)
    uuid = r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}"
    assert any(re.fullmatch(uuid, key) for key in ids)
    assert any(re.fullmatch(r"[0-9a-f]{32}", key) for key in ids)
    assert any(not re.fullmatch(r"[\w-]+", key) for key in ids)
    assert get(served, "/api/scan/orders/1234567")[0] == 200  # S15b: a path segment that is an id
    assert get(served, "/api/scan/users/3f2b8c9e-5d1a-4e6f-9a7b-0c1d2e3f4a5b")[0] == 200
    assert get(served, "/api/scan/search?q=anything")[0] == 200
    assert get(served, "/api/scan/legacy")[0] == 200
    assert get(served, "/api/scan/heavy/7")[0] == 200
    assert get(served, "/api/scan/nothing")[0] == 404


def test_scan_page_text_matches_one_api_field_and_not_another(served):
    body, tree = scan_tree(served, "/scan")
    _, _, products = api_json(served, "/api/scan/products")
    shop = products["data"]["shop"]
    # S17a, S17c, S17d: the page shows these fields, written by the page's own script
    shown = (("shop-name", "d.data.shop.name"), ("shop-description", "d.data.shop.description"))
    for target, field in shown:
        assert f"show('{target}', {field})" in body
    assert "entry.textContent = item.title" in body
    assert len(shop["description"]) > 300 and shop["items"][0]["title"]
    assert shop["name"] == shop["name"].lower()
    # S17b: the slogan on the page is not the slogan of the reply
    assert tree.visible_text().count("giao hàng trong tuần") == 1
    assert shop["slogan"] == "giao hàng trong ngày" and shop["slogan"] not in tree.visible_text()


def test_the_sentinels_are_in_five_places_and_never_in_what_a_person_reads(served):
    status, headers, raw = get(served, "/scan")
    body = raw.decode("utf-8")
    tree = Tree()
    tree.feed(body)
    sentinels = api_json(served, "/__sentinels")[2]
    assert set(sentinels) == {"json", "body", "query", "cookie", "href"}
    assert len(set(sentinels.values())) == 5
    assert all(_SENTINEL.fullmatch(v) for v in sentinels.values())
    assert not _SENTINEL.search(tree.visible_text())  # no text of the page
    for node in tree.nodes:  # no attribute but the href of one link (alt, aria-label, id, class...)
        for key, value in node.attrs.items():
            if key != "href":
                assert not _SENTINEL.search(value or ""), (node.tag, key)
    marked = [
        n for n in tree.nodes if n.tag == "a" and sentinels["href"] in n.attrs.get("href", "")
    ]
    assert len(marked) == 1 and not _SENTINEL.search(marked[0].name)  # S16e
    assert f"/api/scan/search?q={sentinels['query']}" in body  # S16c: in a request
    assert sentinels["cookie"] in headers["set-cookie"] and sentinels["cookie"] not in body  # S16d
    assert sentinels["json"] in get(served, "/api/scan/products")[2].decode()  # S16a
    assert sentinels["body"] in get(served, "/api/scan/garbled")[2].decode()  # S16b
    for place in ("/api/scan/products", "/api/scan/garbled", "/api/scan/big", "/api/scan/ids"):
        # its own value at most
        assert len(_SENTINEL.findall(get(served, place)[2].decode())) <= 1, place
    assert sentinels["href"] not in body.replace(marked[0].attrs["href"], "")


def test_scan_clean_has_no_failing_request_and_no_broken_image(served):
    body, tree = scan_tree(served, "/scan-clean")
    scan_body, scan = scan_tree(served, "/scan")
    assert "/api/scan/broken" not in body and "missing.png" not in body
    assert "/api/scan/broken" in scan_body and "missing.png" in scan_body
    assert tree.interactive() == scan.interactive()  # the same elements, only the failures are gone
    assert get(served, "/scan-clean")[1]["set-cookie"].startswith("scan_pref=")


def test_scan_heavy_has_the_size_the_measurement_needs(served):
    body, tree = scan_tree(served, "/scan-heavy")
    assert len(tree.interactive()) >= 200
    assert len([n for n in tree.nodes if n.tag == "img"]) == 100
    assert int(re.search(r"const total = (\d+);", body).group(1)) > 40
    assert sorted(n.landmark for n in tree.named("a", "Liên hệ")) == ["footer", "nav"]
    assert get(served, "/api/scan/heavy/50")[0] == 200
    assert not _SENTINEL.search(body)


def test_scan_changed_alters_one_element_in_each_mode(served):
    plain, base = scan_tree(served, "/scan-changed")
    assert plain == scan_tree(served, "/scan")[0]  # no mode: the page of /scan

    def others(tree):
        return [item for item in tree.interactive() if item != ("button", "Đăng ký nhận tin")]

    _, dup = scan_tree(served, "/scan-changed?mode=dup")
    assert len(dup.named("button", "Đăng ký nhận tin")) == 2  # S19: the name twice
    assert others(dup) == others(base)
    assert all(n.landmark == "main" for n in dup.named("button", "Đăng ký nhận tin"))
    _, gone = scan_tree(served, "/scan-changed?mode=gone")
    assert gone.named("button", "Đăng ký nhận tin") == [] and others(gone) == others(base)
    _, hidden = scan_tree(served, "/scan-changed?mode=hidden")
    shut = hidden.named("button", "Đăng ký nhận tin")
    assert len(shut) == 1 and "display:none" in shut[0].attrs["style"]
    assert others(hidden) == others(base)
    assert get(served, "/scan-changed?mode=other")[0] == 400


def test_scan_slow_answers_later_than_a_test_may_wait(served):
    started = time.monotonic()
    status, _, raw = get(served, "/scan-slow?delay=300")
    assert status == 200 and time.monotonic() - started >= 0.29
    assert raw == get(served, "/scan")[2]
    host = urllib.parse.urlsplit(served)  # the default delay: nothing comes back within a second
    with socket.create_connection((host.hostname, host.port), timeout=5) as connection:
        connection.sendall(b"GET /scan-slow HTTP/1.1\r\nHost: fixture\r\nConnection: close\r\n\r\n")
        connection.settimeout(1.0)
        with pytest.raises(TimeoutError):
            connection.recv(1)
