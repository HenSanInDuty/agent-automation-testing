# ruff: noqa: E501
"""Phase 6 real run, step 1: render the score specs of the four new kinds for the fixture.

Run from auto-at-ui/:  uv run python plan/.../reports/phase-06/real-run/gen.py
Writes specs/<case>-<viewport>.spec.ts (one test each) and cases.json (what each case must give).
The fixture is served at 127.0.0.1:7390 (`PORT=7390 node benchmarks/targets/task-ui/server.mjs`).
"""

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[5]
sys.path[:0] = [str(ROOT / "apps/control-plane"), str(ROOT / "packages/contracts/src")]

from application.checklist_renderer import VIEWPORTS, assemble, render_test  # noqa: E402
from auto_at.contracts.checklist_analysis import RowPlan, TargetRef  # noqa: E402
from auto_at.contracts.execution import validate_playwright_test_source  # noqa: E402

HERE = Path(__file__).resolve().parent
BASE = "http://127.0.0.1:7390"


def one(kind, target=None, **params):
    return RowPlan(row_no=1, row_class="check", confidence=0.9, check_kind=kind, target=target,
                   params=params)


def many(kind, *targets, **params):
    return RowPlan(row_no=1, row_class="check", confidence=0.9, check_kind=kind,
                   targets=list(targets), params=params)


def link(name):
    return one("link_ok", TargetRef(role="link", name=name))


def image(alt):
    return TargetRef(alt=alt)


PRODUCTS = "**/api/scan/products"
# case id -> (page, plan, expected status, expected code, note)
CASES = {
    # request_ok
    "ok-pass-clean": ("/scan-clean", one("request_ok"), "pass", None, "S20: no failed request"),
    "ok-fail-scan": ("/scan", one("request_ok"), "fail", "assertion_failed", "S12: /api/scan/broken is 500"),
    "ok-pattern-pass": ("/scan", one("request_ok", url_pattern="**/api/scan/search"), "pass", None,
                        "the 500 is outside the pattern"),
    "ok-pattern-fail": ("/scan", one("request_ok", url_pattern="**/api/scan/broken"), "fail",
                        "assertion_failed", "the pattern selects the 500"),
    # image_loaded
    "img-pass": ("/scan", one("image_loaded", image("Ảnh bìa cửa hàng")), "pass", None, "S7"),
    "img-fail": ("/scan", one("image_loaded", image("Ảnh bị lỗi")), "fail", "assertion_failed", "S8"),
    "img-lazy-pass": ("/scan", one("image_loaded", image("Ảnh tải lười")), "pass", None,
                      "S9: lazy, below the first screen, scrolled to"),
    "img-group-pass": ("/scan", many("image_loaded", image("Ảnh thư viện một"),
                                     image("Ảnh thư viện hai"), image("Ảnh thư viện ba")),
                       "pass", None, "S10: three images, one row"),
    "img-group-fail": ("/scan", many("image_loaded", image("Ảnh thư viện một"), image("Ảnh bị lỗi")),
                       "fail", "assertion_failed", "S10 + S8: one of two is broken"),
    # link_ok
    "link-pass-200": ("/scan", link("Xem chính sách"), "pass", None, "S18a: 200"),
    "link-fail-404": ("/scan", link("Bài viết cũ"), "fail", "assertion_failed", "S18b: 404"),
    "link-error-other-site": ("/scan", link("Đối tác"), "error", "test_failed", "S18c: not opened"),
    "link-fail-empty": ("/scan", link("Liên kết rỗng"), "fail", "assertion_failed", "S18d"),
    "link-fail-hash": ("/scan", link("Về đầu trang"), "fail", "assertion_failed", "S18e"),
    "link-fail-script": ("/scan", link("Mở hộp thư"), "fail", "assertion_failed", "S18f"),
    "link-pass-anchor": ("/scan", link("Sản phẩm"), "pass", None, "#san-pham exists on the page"),
    "link-pass-sentinel": ("/scan", link("Giới thiệu"), "pass", None,
                           "S16e: the query of the href holds a marker; it must not be printed"),
    # api_text_match
    "api-pass-name": ("/scan", one("api_text_match", TargetRef(role="heading", name="cửa hàng hoa mai"),
                                   url_pattern=PRODUCTS, field="data.shop.name"),
                      "pass", None, "S17a"),
    "api-fail-slogan": ("/scan", one("api_text_match", TargetRef(text="giao hàng trong tuần"),
                                     url_pattern=PRODUCTS, field="data.shop.slogan"),
                        "fail", "assertion_failed", "S17b: the page says another thing"),
    "api-pass-array": ("/scan", one("api_text_match", TargetRef(text="quần jean nam"),
                                    url_pattern=PRODUCTS, field="data.shop.items[].title"),
                       "pass", None, "S17c: a field inside an array"),
    "api-pass-long": ("/scan", one("api_text_match", TargetRef(literal_id="shop-description"),
                                   url_pattern=PRODUCTS, field="data.shop.description"),
                      "pass", None, "S17d: a value over 300 characters, equal"),
    "api-fail-long": ("/scan", one("api_text_match", TargetRef(role="heading", name="cửa hàng hoa mai"),
                                   url_pattern=PRODUCTS, field="data.shop.description"),
                      "fail", "assertion_failed", "S17d: the long value must not be in the message"),
    "api-fail-hidden-field": ("/scan", one("api_text_match",
                                           TargetRef(role="heading", name="cửa hàng hoa mai"),
                                           url_pattern=PRODUCTS, field="data.shop.internal_note"),
                              "fail", "assertion_failed", "S16a: a marker value in the field"),
    "api-error-no-reply": ("/scan", one("api_text_match",
                                        TargetRef(role="heading", name="cửa hàng hoa mai"),
                                        url_pattern="**/api/scan/nothing", field="data.shop.name"),
                           "error", "target_unresolved", "no response matches"),
    "api-error-unread": ("/scan", one("api_text_match",
                                      TargetRef(role="heading", name="cửa hàng hoa mai"),
                                      url_pattern="**/api/scan/search", field="results[].name"),
                         "error", "target_unresolved", "the page never reads that body: no value"),
    "api-error-garbled": ("/scan", one("api_text_match",
                                       TargetRef(role="heading", name="cửa hàng hoa mai"),
                                       url_pattern="**/api/scan/garbled", field="title"),
                          "error", "target_unresolved", "S13: not JSON"),
}


def oracle_cases() -> None:
    """The four oracle rows of the fixture (rows 21 to 24), on /checklist and /checklist-broken."""
    oracle = json.loads((ROOT / "benchmarks/targets/task-ui/checklist-oracle.json").read_text(
        encoding="utf-8"))
    for row in oracle["rows"]:
        if row["plan"]["row_no"] < 21:
            continue
        for page, path in oracle["pages"].items():
            want = row["expected"][page]
            CASES[f"oracle-{row['id']}-{page}"] = (
                path, RowPlan.model_validate(row["plan"]), want["desktop"], None, "oracle row")


def main() -> None:
    oracle_cases()
    specs = HERE / "specs"
    specs.mkdir(exist_ok=True)
    for stale in specs.glob("*.spec.ts"):
        stale.unlink()
    cases = {}
    for case, (page, plan, status, code, note) in CASES.items():
        for viewport in VIEWPORTS:
            block = render_test(plan, viewport, BASE + page, "score")
            source = assemble(viewport, "score", [block])
            validate_playwright_test_source(source)
            (specs / f"{case}-{viewport}.spec.ts").write_text(source, encoding="utf-8", newline="\n")
        cases[case] = {"page": page, "kind": plan.check_kind, "status": status, "code": code,
                       "note": note}
    (HERE / "cases.json").write_text(json.dumps(cases, ensure_ascii=False, indent=1), encoding="utf-8")
    print(len(CASES), "cases,", len(CASES) * len(VIEWPORTS), "specs")


main()
