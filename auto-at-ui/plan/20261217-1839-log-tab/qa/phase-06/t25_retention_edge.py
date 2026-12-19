# ruff: noqa
"""T25 re-check: the retention boundary moves with the clock, so pick the real sessions around now-30d at run time."""
import importlib.util, json, sys
from datetime import UTC, datetime, timedelta
from pathlib import Path
spec = importlib.util.spec_from_file_location("p3", Path(__file__).resolve().parents[1] / "phase-03" / "live_qa_log_tab_p3.py")
sys.path.insert(0, str(Path(__file__).resolve().parents[4] / "apps" / "control-plane"))
p3 = importlib.util.module_from_spec(spec); spec.loader.exec_module(p3)
now = datetime.now(UTC)
cut = now - timedelta(days=30)
lo, hi = (cut - timedelta(days=4)).strftime("%Y-%m-%d"), (cut + timedelta(days=4)).strftime("%Y-%m-%d")
rows = p3.psql(f"select id, updated_at from visual_exploration_sessions where updated_at between '{lo}' and '{hi}' order by updated_at")
out, bad = [], 0
for sid, upd in rows:
    st, h, b, _ = p3.call(sid)
    j = json.loads(b)
    updated = p3.parse_pg(upd.replace(" ", "T") + ("+00" if "+" not in upd else ""))
    want = updated + timedelta(minutes=2) < cut
    ok = st == 200 and j["retention_exceeded"] == want
    bad += not ok
    out.append((upd[:19], j["retention_exceeded"], want, ok))
flips = {r[1] for r in out}
print(f"cutoff(now-30d) = {cut:%Y-%m-%d %H:%M}Z; sessions in +-4 days: {len(out)}; flag values seen: {sorted(flips)}; mismatches: {bad}")
for r in out: print(r)
raise SystemExit(0 if bad == 0 and flips == {True, False} else 1)
