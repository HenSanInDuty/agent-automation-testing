import assert from "node:assert/strict";
import test from "node:test";
import type { LogLine } from "../generation-types";
import { LOG_FINAL_LOAD_MS, LOG_REFRESH_MS, LOG_SETTLE_MS, emptyReason, filterLines, levelRank, logErrorMessage, mergeLines, normalizeLevel, parseLogTime, refreshPlan } from "./log-model.ts";

function line(id: string, patch: Partial<LogLine> = {}): LogLine {
  return { id, timestamp: "2026-12-17T10:00:00.000Z", level: "info", service: "control-plane", event: "vision.request_completed", message: "Vision request completed.", fields: {}, ...patch };
}

test("levels: warning is warn, critical is error, anything else is info, case and spaces ignored", () => {
  assert.deepEqual(["debug", "info", "warn", "warning", "error", "critical"].map(normalizeLevel), ["debug", "info", "warn", "warn", "error", "error"]);
  assert.deepEqual([" WARNING ", "Error", "DEBUG"].map(normalizeLevel), ["warn", "error", "debug"]);
  for (const odd of ["", "trace", "fatal", "constructor", "toString", "__proto__", undefined, null, 4, {}]) assert.equal(normalizeLevel(odd), "info");
  assert.deepEqual(["debug", "info", "warning", "error", "critical", "nonsense"].map(levelRank), [0, 1, 2, 3, 3, 1]);
});

test("filterLines by level keeps warning and critical lines for warn and error", () => {
  const lines = [line("d", { level: "debug" }), line("i"), line("w", { level: "warning" }), line("w2", { level: "warn" }), line("e", { level: "error" }), line("c", { level: "critical" })];
  const ids = (minLevel?: "debug" | "info" | "warn" | "error" | null) => filterLines(lines, { minLevel }).map((l) => l.id);
  assert.deepEqual(ids(), ["d", "i", "w", "w2", "e", "c"]);
  assert.deepEqual(ids(null), ["d", "i", "w", "w2", "e", "c"]);
  assert.deepEqual(ids("debug"), ["d", "i", "w", "w2", "e", "c"]);
  assert.deepEqual(ids("info"), ["i", "w", "w2", "e", "c"]);
  assert.deepEqual(ids("warn"), ["w", "w2", "e", "c"]);
  assert.deepEqual(ids("error"), ["e", "c"]);
});

test("filterLines by service is exact and an empty service means all", () => {
  const lines = [line("a", { service: "control-plane" }), line("b", { service: "auto-at-playwright-worker" }), line("c", { service: "control-plane-2" })];
  assert.deepEqual(filterLines(lines, { service: "control-plane" }).map((l) => l.id), ["a"]);
  assert.equal(filterLines(lines, { service: "" }).length, 3);
  assert.equal(filterLines(lines, { service: null }).length, 3);
  assert.equal(filterLines(lines, { service: "missing" }).length, 0);
});

test("filterLines by query matches event, message and field values without regard to case", () => {
  const lines = [
    line("ev", { event: "vision.operation.failure_stage", message: "x" }),
    line("msg", { message: "The Browser Closed" }),
    line("field", { fields: { stage: "Merge", attempt: 3, ok: false, nothing: null } }),
    line("none"),
  ];
  const ids = (query: string) => filterLines(lines, { query }).map((l) => l.id);
  assert.deepEqual(ids("FAILURE_STAGE"), ["ev"]);
  assert.deepEqual(ids("browser closed"), ["msg"]);
  assert.deepEqual(ids("merge"), ["field"]);
  assert.deepEqual(ids("3"), ["field"]);
  assert.deepEqual(ids("false"), ["field"]);
  assert.deepEqual(ids("null"), [], "a null value has no text and the key names are not searched");
  assert.deepEqual(ids("stage"), ["ev"], "the key `stage` is not searched, the event text is");
  assert.deepEqual(ids("zzz"), []);
  assert.equal(ids("").length, 4);
  assert.equal(ids("   ").length, 4);
});

test("filterLines treats the query as plain text, finds NFC and NFD Vietnamese alike, and reads nested fields", () => {
  const nfc = "Đăng nhập thất bại".normalize("NFC");
  const nfd = nfc.normalize("NFD");
  assert.notEqual(nfc, nfd);
  const lines = [line("nfc", { message: nfc }), line("nfd", { message: nfd }), line("plain", { message: "dang nhap" })];
  assert.deepEqual(filterLines(lines, { query: nfd }).map((l) => l.id), ["nfc", "nfd"]);
  assert.deepEqual(filterLines(lines, { query: nfc.toUpperCase().normalize("NFD") }).map((l) => l.id), ["nfc", "nfd"]);
  const regexy = [line("a", { message: "cost (a+b)* [x] $5 ^ \\d" }), line("b", { message: "aaa" })];
  for (const query of ["(a+b)*", "[x]", "$5", "^", "\\d", ".*", "a|b"]) assert.deepEqual(filterLines(regexy, { query }).map((l) => l.id), query === ".*" || query === "a|b" ? [] : ["a"], query);
  const nested = line("nested", { fields: { outer: { inner: ["deep value", 7] } } as unknown as LogLine["fields"] });
  assert.deepEqual(filterLines([nested], { query: "DEEP" }).map((l) => l.id), ["nested"]);
  assert.deepEqual(filterLines([nested], { query: "7" }).map((l) => l.id), ["nested"]);
  const cycle: Record<string, unknown> = {}; cycle.self = cycle;
  assert.deepEqual(filterLines([line("c", { fields: cycle as LogLine["fields"] })], { query: "x" }), [], "a cyclic value is cut off, not followed forever");
});

test("filterLines combines the three filters and keeps the input order and objects", () => {
  const a = line("a", { level: "error", service: "s1", message: "disk full" });
  const b = line("b", { level: "error", service: "s2", message: "disk full" });
  const c = line("c", { level: "info", service: "s1", message: "disk full" });
  const lines = [c, b, a];
  const out = filterLines(lines, { minLevel: "error", service: "s1", query: "DISK" });
  assert.deepEqual(out, [a]);
  assert.equal(out[0], a);
  assert.deepEqual(filterLines(lines, { query: "disk" }), [c, b, a]);
  assert.deepEqual(filterLines([], { minLevel: "error", query: "x" }), []);
  const long = "x".repeat(200_000);
  assert.equal(filterLines([line("long", { message: `${long}needle${long}` })], { query: "NEEDLE" }).length, 1);
});

test("parseLogTime reads a time without a zone as UTC and rejects non-times", () => {
  const z = Date.UTC(2026, 11, 17, 10, 0, 0, 123);
  assert.equal(parseLogTime("2026-12-17T10:00:00.123Z"), z);
  assert.equal(parseLogTime("2026-12-17T10:00:00.123"), z);
  assert.equal(parseLogTime("2026-12-17 10:00:00.123"), z);
  assert.equal(parseLogTime("2026-12-17T17:00:00.123+07:00"), z);
  assert.equal(parseLogTime("2026-12-17"), Date.UTC(2026, 11, 17));
  assert.ok(Number.isNaN(parseLogTime("")));
  assert.ok(Number.isNaN(parseLogTime("not a time")));
});

test("mergeLines drops repeats by id, sorts by time then id and leaves the inputs alone", () => {
  const first = line("a", { timestamp: "2026-12-17T10:00:01.000Z" });
  const second = line("b", { timestamp: "2026-12-17T10:00:02.000Z" });
  const third = line("c", { timestamp: "2026-12-17T10:00:03.000Z" });
  const existing = [first, second];
  const incoming = [second, third];
  const { lines, trimmed } = mergeLines(existing, incoming);
  assert.deepEqual(lines.map((l) => l.id), ["a", "b", "c"]);
  assert.equal(trimmed, false);
  assert.deepEqual(existing, [first, second]);
  assert.deepEqual(incoming, [second, third]);
});

test("mergeLines orders lines of the same millisecond by id, whatever order they come in", () => {
  const same = "2026-12-17T10:00:00.000Z";
  const lines = ["c", "a", "b"].map((id) => line(id, { timestamp: same }));
  assert.deepEqual(mergeLines([], lines).lines.map((l) => l.id), ["a", "b", "c"]);
  assert.deepEqual(mergeLines([], [...lines].reverse()).lines.map((l) => l.id), ["a", "b", "c"]);
  assert.deepEqual(mergeLines(mergeLines([], lines).lines, lines).lines.map((l) => l.id), ["a", "b", "c"]);
});

test("mergeLines accepts incoming lines in reverse order and zone-less times", () => {
  const late = line("late", { timestamp: "2026-12-17T10:00:05.000Z" });
  const early = line("early", { timestamp: "2026-12-17T10:00:01.000" });
  const middle = line("middle", { timestamp: "2026-12-17 10:00:03.000" });
  assert.deepEqual(mergeLines([late], [middle, early]).lines.map((l) => l.id), ["early", "middle", "late"]);
});

test("mergeLines keeps the incoming copy when an id repeats with different content", () => {
  const old = line("same", { message: "old", timestamp: "2026-12-17T10:00:01.000Z" });
  const fresh = line("same", { message: "new", timestamp: "2026-12-17T10:00:01.000Z" });
  const { lines } = mergeLines([old], [fresh]);
  assert.equal(lines.length, 1);
  assert.equal(lines[0], fresh);
  assert.equal(mergeLines([], [old, fresh]).lines[0], fresh, "within one batch the later copy wins");
});

test("mergeLines with empty input", () => {
  assert.deepEqual(mergeLines([], []), { lines: [], trimmed: false });
  const one = line("a");
  assert.deepEqual(mergeLines([one], []), { lines: [one], trimmed: false });
  assert.deepEqual(mergeLines([], [one]), { lines: [one], trimmed: false });
});

test("mergeLines keeps the newest max lines and flags the cut", () => {
  const items = Array.from({ length: 6 }, (_, i) => line(`id${i}`, { timestamp: `2026-12-17T10:00:0${i}.000Z` }));
  assert.deepEqual(mergeLines(items.slice(0, 3), items.slice(3), 6), { lines: items, trimmed: false });
  const cut = mergeLines(items.slice(0, 3), items.slice(3), 4);
  assert.deepEqual(cut.lines.map((l) => l.id), ["id2", "id3", "id4", "id5"]);
  assert.equal(cut.trimmed, true);
  assert.equal(mergeLines(items, [], 1).lines[0].id, "id5");
  assert.deepEqual(mergeLines(items, [], 0), { lines: [], trimmed: true });
  const again = mergeLines(cut.lines, items.slice(4), 4);
  assert.deepEqual(again, { lines: cut.lines, trimmed: false }, "re-sent lines change nothing, so nothing is trimmed again");
  const many = Array.from({ length: 5001 }, (_, i) => line(`m${i}`, { timestamp: new Date(Date.UTC(2026, 11, 17, 10, 0, 0, i)).toISOString() }));
  const byDefault = mergeLines([], many);
  assert.equal(byDefault.lines.length, 5000);
  assert.equal(byDefault.lines[0].id, "m1");
  assert.equal(byDefault.trimmed, true);
});

test("mergeLines sorts a line with an unreadable time first instead of breaking the order", () => {
  const bad = line("bad", { timestamp: "garbage" });
  const good = line("good", { timestamp: "2026-12-17T10:00:00.000Z" });
  const other = line("another", { timestamp: "also garbage" });
  assert.deepEqual(mergeLines([good], [bad, other]).lines.map((l) => l.id), ["another", "bad", "good"]);
});

test("emptyReason: three meanings plus the filter case", () => {
  const live = emptyReason({ sessionState: "running", retentionExceeded: false, loadedAny: false });
  assert.equal(live.kind, "arriving");
  assert.match(live.text, /arrive a few seconds after/);
  const old = emptyReason({ sessionState: "completed", retentionExceeded: false, loadedAny: false, finishedAt: "2026-12-17T10:00:00Z", now: Date.parse("2026-12-17T11:00:00Z") });
  assert.equal(old.kind, "none_stored");
  assert.match(old.text, /No log lines were stored for this session/);
  const expired = emptyReason({ sessionState: "completed", retentionExceeded: true, loadedAny: false });
  assert.equal(expired.kind, "expired");
  assert.match(expired.text, /kept for 30 days/);
  assert.match(emptyReason({ sessionState: "completed", retentionExceeded: true, loadedAny: false, retentionHours: 48 }).text, /kept for 2 days/);
  const filtered = emptyReason({ sessionState: "completed", retentionExceeded: false, loadedAny: true });
  assert.equal(filtered.kind, "filtered");
  assert.match(filtered.text, /No log line matches the current filters/);
});

test("emptyReason: queued is arriving, a session that just ended is arriving for 10 seconds, then none stored", () => {
  assert.equal(emptyReason({ sessionState: "queued", retentionExceeded: false, loadedAny: false }).kind, "arriving");
  const finishedAt = Date.parse("2026-12-17T10:00:00Z");
  const at = (offset: number, state = "completed") => emptyReason({ sessionState: state, retentionExceeded: false, loadedAny: false, finishedAt, now: finishedAt + offset }).kind;
  assert.equal(at(0), "arriving");
  assert.equal(at(LOG_SETTLE_MS), "arriving");
  assert.equal(at(LOG_SETTLE_MS + 1), "none_stored");
  assert.equal(at(5000, "unavailable"), "arriving");
  assert.equal(at(5000, "cancelled"), "arriving");
  assert.equal(emptyReason({ sessionState: "completed", retentionExceeded: false, loadedAny: false }).kind, "none_stored", "no clock given: not a recent end");
  assert.equal(emptyReason({ sessionState: "completed", retentionExceeded: false, loadedAny: false, finishedAt: Number.NaN, now: 5 }).kind, "none_stored");
  assert.equal(emptyReason({ sessionState: "completed", retentionExceeded: false, loadedAny: false, finishedAt: "nonsense", now: 5 }).kind, "none_stored");
});

test("emptyReason: the retention beats loadedAny and a live session", () => {
  for (const state of ["queued", "running", "completed"]) for (const loadedAny of [true, false]) {
    assert.equal(emptyReason({ sessionState: state, retentionExceeded: true, loadedAny }).kind, "expired", `${state} ${loadedAny}`);
  }
  assert.equal(emptyReason({ sessionState: "running", retentionExceeded: false, loadedAny: true }).kind, "filtered", "lines were loaded before, so it is the filters");
});

const NOW = Date.parse("2026-12-17T10:10:00Z");
const base = { sessionLive: true, tabVisible: true, detailsOpen: true, documentVisible: true, finishedAt: null, lastLoadAt: NOW - 3000, now: NOW };

test("refreshPlan schedules nothing unless the tab is selected, Technical details is open and the document is visible", () => {
  for (const sessionLive of [true, false]) for (const tabVisible of [true, false]) for (const detailsOpen of [true, false]) for (const documentVisible of [true, false]) for (const lastLoadAt of [null, NOW - 1000, NOW - 600_000]) {
    const plan = refreshPlan({ ...base, sessionLive, tabVisible, detailsOpen, documentVisible, lastLoadAt, finishedAt: NOW - 2000 });
    const shown = tabVisible && detailsOpen && documentVisible;
    // None of the sampled last loads is at or after the last-load time of an ended session, so only a hidden panel gives null.
    assert.equal(plan === null, !shown, JSON.stringify({ sessionLive, tabVisible, detailsOpen, documentVisible, lastLoadAt, plan }));
  }
});

test("refreshPlan: Technical details closed while the Log tab stays selected means no request, and reopening loads when due", () => {
  const live = { ...base, lastLoadAt: NOW - 40_000 };
  assert.equal(refreshPlan({ ...live, detailsOpen: false }), null);
  assert.equal(refreshPlan({ ...live, detailsOpen: false, lastLoadAt: null }), null, "not even the first load");
  assert.equal(refreshPlan({ ...live, detailsOpen: true }), 0, "reopened after a long pause: load now");
  assert.equal(refreshPlan({ ...live, detailsOpen: true, lastLoadAt: NOW - 4000 }), LOG_REFRESH_MS - 4000, "reopened soon: wait the rest of the gap");
  const ended = { ...base, sessionLive: false, finishedAt: NOW - 3000, lastLoadAt: NOW - 3500 };
  assert.equal(refreshPlan({ ...ended, detailsOpen: false }), null, "the pending last load is not made behind a closed panel");
  assert.equal(refreshPlan({ ...ended, detailsOpen: true }), LOG_FINAL_LOAD_MS - 3000, "it is made once the panel is open again");
  assert.equal(refreshPlan({ ...ended, detailsOpen: true, now: NOW + 60_000 }), 0, "and at once if the time has passed");
});

test("refreshPlan: a live session loads every 15 seconds", () => {
  assert.equal(refreshPlan(base), LOG_REFRESH_MS - 3000);
  assert.equal(refreshPlan({ ...base, lastLoadAt: NOW }), LOG_REFRESH_MS);
  assert.equal(refreshPlan({ ...base, lastLoadAt: NOW - LOG_REFRESH_MS }), 0);
  assert.equal(refreshPlan({ ...base, lastLoadAt: NOW - 3_600_000 }), 0);
  assert.equal(refreshPlan({ ...base, lastLoadAt: NOW + 5000 }), LOG_REFRESH_MS, "a last load ahead of the clock never waits longer than the gap");
  assert.equal(refreshPlan({ ...base, finishedAt: Number.NaN }), LOG_REFRESH_MS - 3000, "finishedAt is ignored while live");
});

test("refreshPlan: never loaded means load now, live or not", () => {
  assert.equal(refreshPlan({ ...base, lastLoadAt: null }), 0);
  assert.equal(refreshPlan({ ...base, lastLoadAt: Number.NaN }), 0);
  assert.equal(refreshPlan({ ...base, sessionLive: false, lastLoadAt: null, finishedAt: NOW - 3_600_000 }), 0);
  assert.equal(refreshPlan({ ...base, sessionLive: false, lastLoadAt: null, finishedAt: Number.NaN }), 0);
});

test("refreshPlan: an ended session gets one last load about 8 seconds after it ended, then none", () => {
  const ended = { ...base, sessionLive: false, finishedAt: NOW - 2000, lastLoadAt: NOW - 1000 };
  assert.equal(refreshPlan(ended), LOG_FINAL_LOAD_MS - 2000);
  assert.equal(refreshPlan({ ...ended, now: NOW + LOG_FINAL_LOAD_MS - 2000 }), 0);
  assert.equal(refreshPlan({ ...ended, now: NOW + 20_000 }), 0, "late for the last load: load now");
  const loadedAfter = { ...ended, lastLoadAt: NOW - 2000 + LOG_FINAL_LOAD_MS };
  assert.equal(refreshPlan({ ...loadedAfter, now: loadedAfter.lastLoadAt }), null);
  assert.equal(refreshPlan({ ...loadedAfter, now: loadedAfter.lastLoadAt + 3_600_000 }), null, "after the last load there is no appointment");
  assert.equal(refreshPlan({ ...ended, finishedAt: NOW - 3_600_000, lastLoadAt: NOW - 1000 }), null, "ended long ago and loaded since");
  assert.equal(refreshPlan({ ...ended, finishedAt: new Date(NOW - 2000).toISOString() }), LOG_FINAL_LOAD_MS - 2000, "finishedAt as an ISO string");
  assert.equal(refreshPlan({ ...ended, finishedAt: new Date(NOW - 2000).toISOString().replace("Z", "") }), LOG_FINAL_LOAD_MS - 2000, "and without a zone");
});

test("refreshPlan: a finishedAt that is not a time, or far ahead of the clock, schedules nothing after the first load", () => {
  const ended = { ...base, sessionLive: false, lastLoadAt: NOW - 1000 };
  for (const finishedAt of [Number.NaN, Number.POSITIVE_INFINITY, "nonsense", "", null, undefined, NOW + 61_000]) assert.equal(refreshPlan({ ...ended, finishedAt }), null, String(finishedAt));
  assert.equal(refreshPlan({ ...ended, finishedAt: NOW + 2000 }), LOG_FINAL_LOAD_MS + 2000, "a small clock mismatch still schedules it");
  assert.equal(refreshPlan({ ...ended, finishedAt: NOW + 60_000 }), LOG_FINAL_LOAD_MS + 60_000);
});

test("refreshPlan: it is a pure function of its input", () => {
  const input = { ...base, sessionLive: false, finishedAt: NOW - 2000, lastLoadAt: NOW - 1000 };
  const copy = structuredClone(input);
  assert.equal(refreshPlan(input), refreshPlan(input));
  assert.deepEqual(input, copy);
});

test("logErrorMessage: a 404 is the access message with no retry (the route never sends 403)", () => {
  assert.deepEqual(logErrorMessage(404), { message: "You do not have access to this session's log.", retry: false });
  assert.deepEqual(logErrorMessage(404, undefined), logErrorMessage(404, null));
});

test("logErrorMessage: each log code has its own message and a retry hint", () => {
  const cases: [number, string, RegExp, boolean][] = [
    [503, "log_store_unavailable", /^The log store is unavailable\. The session itself is not affected\.$/, true],
    [504, "log_store_timeout", /took too long/, true],
    [503, "log_store_unconfigured", /not set up/, false],
    [503, "log_store_misconfigured", /misconfigured/, false],
    [503, "log_query_too_heavy", /too large/, false],
  ];
  for (const [status, code, message, retry] of cases) {
    const got = logErrorMessage(status, code);
    assert.match(got.message, message, code);
    assert.equal(got.retry, retry, code);
  }
  const texts = new Set(cases.map(([status, code]) => logErrorMessage(status, code).message));
  assert.equal(texts.size, 5);
});

test("logErrorMessage: status alone, an unknown code and a network failure", () => {
  assert.deepEqual(logErrorMessage(503), logErrorMessage(503, "log_store_unavailable"));
  assert.deepEqual(logErrorMessage(503, "something_new"), logErrorMessage(503, "log_store_unavailable"));
  assert.deepEqual(logErrorMessage(504), logErrorMessage(504, "log_store_timeout"));
  assert.deepEqual(logErrorMessage(422), { message: "The log request was not valid. Reload the page and try again.", retry: false });
  assert.deepEqual(logErrorMessage(500), { message: "The log could not be loaded.", retry: true });
  assert.deepEqual(logErrorMessage(502, "other"), { message: "The log could not be loaded.", retry: true });
  assert.deepEqual(logErrorMessage(400), { message: "The log could not be loaded.", retry: false });
  assert.equal(logErrorMessage(401).retry, false);
  for (const status of [undefined, null, 0]) assert.deepEqual(logErrorMessage(status), { message: "Could not reach the server. Check your connection and try again.", retry: true });
  assert.equal(logErrorMessage(404, "log_store_unavailable").retry, true, "a known code wins over the status");
});
