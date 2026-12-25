# ruff: noqa: E501
"""Phase 6 real run, step 3: classify out/report.json with the platform's own `classify_test`,
compare each cell with cases.json, and look for the fixture markers in every output.

Run from auto-at-ui/:  uv run python plan/.../reports/phase-06/real-run/classify.py
Writes verdicts.json; exit 1 when a cell differs from what the case expects or a marker leaked.
"""

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[5]
sys.path[:0] = [str(ROOT / "apps/control-plane"), str(ROOT / "packages/contracts/src")]

from application.checklist_execution import classify_test  # noqa: E402

HERE = Path(__file__).resolve().parent
CASES = json.loads((HERE / "cases.json").read_text(encoding="utf-8"))
REPORT = json.loads((HERE / "out/report.json").read_text(encoding="utf-8"))
MARKERS = [
    "SENTINEL-JSON-7f3a91", "SENTINEL-BODY-2c58d0", "SENTINEL-QUERY-91be64",
    "SENTINEL-COOKIE-d04e7a", "SENTINEL-HREF-3b6f12",
]
ANSI = re.compile(r"\x1b\[[0-9;]*m")


def tests(suite, out):
    for spec in suite.get("specs", []):
        for item in spec.get("tests", []):
            out.append((spec["file"], spec["title"], item))
    for child in suite.get("suites", []):
        tests(child, out)
    return out


rows = {}
for file, title, item in tests({"suites": REPORT["suites"]}, []):
    results = item.get("results", [])
    last = results[-1] if results else {}
    error = (last.get("errors") or [None])[0] or last.get("error") or {}
    message = ANSI.sub("", error.get("message", "")) if error else None
    record = {
        "title": title, "flaky": item.get("status") == "flaky", "status": last.get("status"),
        "error_message": message or None, "annotations": item.get("annotations", []),
        "duration_ms": sum(r.get("duration", 0) for r in results),
    }
    case = re.sub(r"-(desktop|mobile)\.spec\.ts$", "", Path(file).name)
    viewport = "mobile" if file.endswith("-mobile.spec.ts") else "desktop"
    status, code = classify_test([record])
    rows[(case, viewport)] = {"status": status, "code": code, "ms": record["duration_ms"],
                              "message": (message or "")[:300]}

verdicts, bad = {}, []
for case, want in CASES.items():
    for viewport in ("desktop", "mobile"):
        got = rows.get((case, viewport))
        entry = {"expected": [want["status"], want["code"]], "note": want["note"], "got": got}
        ok = got is not None and (got["status"], got["code"]) == (want["status"], want["code"])
        entry["ok"] = ok
        if not ok:
            bad.append(f"{case} {viewport}: {got and (got['status'], got['code'])} != {want['status'], want['code']}")
        verdicts[f"{case}@{viewport}"] = entry

leaks = []
for path in (HERE / "out").glob("*"):
    text = path.read_bytes().decode("utf-8", "replace")
    leaks += [f"{path.name}: {marker}" for marker in MARKERS if marker in text]
long_value = "cửa hàng bán quần áo"  # the start of the 400-character description
leaks += [f"{k}: description value" for k, v in verdicts.items()
          if v["got"] and long_value in v["got"]["message"]]
leaks += [f"{k}: field value" for k, v in verdicts.items()
          if v["got"] and re.search(r"hoa mai|áo thun|quần jean|balo", v["got"]["message"])]

(HERE / "verdicts.json").write_text(
    json.dumps({"cases": verdicts, "mismatches": bad, "marker_leaks": leaks}, ensure_ascii=False, indent=1),
    encoding="utf-8")
print(f"{len(verdicts)} cells, {len(bad)} mismatches, {len(leaks)} leaks")
for line in bad + leaks:
    print("  ", line)
sys.exit(1 if bad or leaks else 0)
