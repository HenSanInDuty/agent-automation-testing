import assert from "node:assert/strict";
import test from "node:test";
import { requestAnalysis } from "./checklist-api.ts";
import { pageReadLine, pageReadWords } from "./checklist-review-model.ts";
import type { AnalysisBatch, AnalysisStatus } from "./checklist-types.ts";

// D20 page reading: the request body and the one line that says what happened to the page.

const batch = (batch_no: number, page?: AnalysisBatch["page"]): AnalysisBatch => ({ batch_no, state: "completed", rows: 5, failure_reason: null, attempts: 1, input_tokens: 0, output_tokens: 0, classes: null, ...(page === undefined ? {} : { page }) });
const answer = (extra: Partial<AnalysisStatus>): Pick<AnalysisStatus, "page" | "page_reason" | "batches"> => ({ batches: [batch(0, "read"), batch(1, "missing"), batch(2, "read")], ...extra });

async function bodyOf(readPage: boolean): Promise<unknown> {
  const original = globalThis.fetch;
  let body: unknown = null;
  globalThis.fetch = (async (_url: unknown, init?: RequestInit) => { body = JSON.parse(String(init?.body)); return new Response("{}", { status: 202 }); }) as typeof fetch;
  try { await requestAnalysis("http://cp", "abc", readPage); } finally { globalThis.fetch = original; }
  return body;
}

test("the request always carries read_page as a real boolean", async () => {
  assert.deepEqual(await bodyOf(true), { accept_text_transfer: true, read_page: true });
  assert.deepEqual(await bodyOf(false), { accept_text_transfer: true, read_page: false });
});

test("pending, read and missing each have their line", () => {
  assert.equal(pageReadLine(answer({ page: "pending" })), "Reading the page…");
  assert.equal(pageReadLine(answer({ page: "read" })), "Claude saw the page: element names come from the page as it first loads.");
  assert.equal(pageReadLine(answer({ page: "missing" })), "The page could not be read. This plan comes from the checklist text only; plan again to retry.");
});

test("partial counts the parts that got the page out of all parts", () => {
  assert.equal(pageReadLine(answer({ page: "partial" })), "The page was read for 2 of 3 parts of this plan.");
  assert.equal(pageReadLine({ page: "partial", page_reason: null, batches: [batch(0, "read"), batch(1, null)] }), "The page was read for 1 of 2 parts of this plan.");
});

test("off says why, and says nothing without a reason", () => {
  assert.equal(pageReadLine(answer({ page: "off", page_reason: "not_asked" })), "The page was not read (you chose not to).");
  assert.equal(pageReadLine(answer({ page: "off", page_reason: "target_origin_not_allowed" })), "The page was not read: its address is not in this project's allowed origins.");
  assert.equal(pageReadLine(answer({ page: "off", page_reason: "disabled" })), "Page reading is turned off on this server.");
  assert.equal(pageReadLine(answer({ page: "off", page_reason: "source_rejected" })), pageReadWords.neutral);
  assert.equal(pageReadLine(answer({ page: "off", page_reason: "something_new" as never })), pageReadWords.neutral);
  assert.equal(pageReadLine(answer({ page: "off", page_reason: null })), null);
});

test("an older server (no page, no reason, no batch page) and no answer show nothing", () => {
  assert.equal(pageReadLine({ batches: [batch(0)] } as never), null);
  assert.equal(pageReadLine({ page: undefined, page_reason: undefined, batches: [] }), null);
  assert.equal(pageReadLine(null), null);
  assert.equal(pageReadLine({ page: "surprise" as never, batches: [] }), null);
});
