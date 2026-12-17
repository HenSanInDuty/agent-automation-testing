/*
 * Checklist UX harness: the ONLY allowed way to look at the Checklists screens while this plan is built.
 *
 * Why: `next dev` proxies /api/* to the local control plane, and that stack holds checklists that target a
 * production site. Opening a real checklist page already calls GET /resolve or GET /results (both write) and
 * puts a run one click away. Here every /api/v1 request is answered in the browser by
 * workers/playwright/src/fixtures/checklist-api-mock.ts, every request to another origin is aborted, and the
 * dev server started by pw-harness.config.cjs cannot reach the control plane at all.
 *
 * Run from auto-at-ui/workers/playwright (PowerShell: set the variables with $env:NAME = "value" first):
 *   HARNESS_SCENE=resolved-author node node_modules/@playwright/test/cli.js test --config ../../plan/20261201-2152-checklist-ux/harness/pw-harness.config.cjs
 *
 * Variables:
 *   HARNESS_SCENE  one scene name, several separated by commas, or "all" (default). Names: see `scenes` below.
 *                  Added by the first visual review: upload-no-site (a project with no website it may test);
 *                  upload-real (long file name, long Vietnamese headings, result columns named PC / SP, two websites
 *                  and no address filled in); analyzed-real and resolved-real (rows 1 to 14 carry long Vietnamese
 *                  texts, an address without spaces and three page names; row 11 is one Claude failed on, row 12 one
 *                  the platform refused). The plain scenes use "Item 5 / Content of item 5", which never wraps.
 *                  Added by the second visual review (plans in harness/plans/vb-1 to vb-5): overview (the page "/");
 *                  resolved-approver-notread / resolved-reviewer-notread (rows 3 and 9 not found, rows 12 and 13 never
 *                  read, row 14 not read on mobile: the approve dialog with both groups); resolved-approver-real;
 *                  resolved-hidden ("Results are hidden"); refusals: resolved-refused-author, resolved-refused-changed,
 *                  resolved-refused-changed-problems, resolved-approve-run-refused, approved-refused-origin,
 *                  approved-refused-claude, analyzed-save-refused (422 on Save), done-retry-refused; results: done-real
 *                  (long texts, a long message without spaces, AI rows not sent), done-earlier, done-reviewer,
 *                  done-viewer, done-run-again (the mock itself refuses POST /runs {} from done, the server does not),
 *                  done-shot-desktop / done-shot-mobile (screenshots of 1280x720 / 390x844 instead of the mock's 1x1 px);
 *                  upload-duplicate-used / upload-duplicate-unused (409 duplicate_upload).
 *   HARNESS_DO     steps after the page is open, separated by ";;":
 *                    click:<role>:<accessible name>     for example click:button:Open row 3
 *                    clickid:<data-testid>              for example clickid:next-step-primary
 *                    clicktext:<exact visible text>     for something without a role, for example clicktext:Technical details
 *                    dialogclick:<role>:<name>          the same as click, but only inside the open dialog. Needed for
 *                                                       "Approve plan": the next-step card is a live region, which stays
 *                                                       in the accessibility tree behind a dialog, so the plain click
 *                                                       finds the card's button first (second visual review)
 *                    imgsize:<alt text of an image>     write an IMG line: natural size, shown size, the size of its box
 *                                                       and whether that box scrolls (is a screenshot blown up or cut?)
 *                    clip                               write a CLIP line with what is on the clipboard; a run that has
 *                                                       this step may write to the clipboard (headless Chromium refuses
 *                                                       otherwise and the page shows "Copy failed")
 *                    check:<checkbox name>              fill:<label>=<text>      select:<label>=<option value>
 *                    file:<label>                       (chooses a small .csv; the mock answers the upload)
 *                    press:<key>                        for example press:Escape
 *                    wait:<milliseconds>
 *                  looking (added by the first visual review):
 *                    view:<suffix>                      a picture of the VIEWPORT only: what a person sees without
 *                                                       scrolling. This is the one to look at; it is 1280x720 or 390x844.
 *                    shot:<suffix>                      a FULL-PAGE picture (can be tens of thousands of pixels tall;
 *                                                       good for a diff, useless for reading)
 *                    scroll:<role>:<accessible name>    bring that element to the middle of the viewport, also inside
 *                                                       a dialog or a sheet that scrolls (scroll:region:Rows); an
 *                                                       element taller than the viewport is shown from its top
 *                    scrollid:<data-testid>             the same by data-testid (scrollid:plan-lock)
 *                    scrolltext:<visible text>          the same by exact visible text
 *                    scrollby:<pixels>                  scroll the window down (negative: up)
 *                    scrollend:<data-testid>            scroll that scrolling box to its bottom; also
 *                                                       scrollend:<role>:<name> (scrollend:dialog:Upload a checklist);
 *                                                       with nothing after it: the window
 *                    scrolltop                          window back to the top
 *                    measure:<label>                    write a WIDTH line (below) without a picture
 *                    cover:<role>:<accessible name>     write a COVER line (below): is that element really seen, or
 *                                                       does something lie over it? Also coverid:<data-testid> and
 *                                                       covertext:<part of its visible text> (the first match)
 *                    css:<css text>                     add a style sheet to the page, ONLY to try out a proposed fix
 *                                                       (css:[data-slot=dialog-footer]{bottom:-1.5rem}). The log gets
 *                                                       a CSS-INJECTED line; nothing after it shows the product.
 *   HARNESS_TAG    added to the file names, so two runs do not overwrite each other.
 *   HARNESS_OUT    folder for the pictures; default plan/20261201-2152-checklist-ux/qa/dev-screens.
 *   HARNESS_FULL   "1" makes the FINAL picture of each scene a full-page one. Default: viewport only.
 *   HARNESS_WIDTH  "1280" or "390" runs one size only. Default: both.
 *   HARNESS_PLAN   path of a JSON file with several runs for ONE dev-server start; it replaces HARNESS_SCENE,
 *                  HARNESS_DO, HARNESS_TAG and HARNESS_FULL: [{ "scene": "analyzed", "tag": "sheet", "do": "click:button:Open row 3;;view:sheet", "full": false }]
 *                  Every (scene, tag) pair must be unique. Use it: a server start costs more than the scenes.
 *                  The plans of the first visual review are in harness/plans/ (va-1: every screen of the list, the
 *                  upload dialog and the plan side; va-2: real-looking data and the plan / find / save flows against
 *                  the mock; va-3: tried fixes and the locked plan). Give the path as an absolute one.
 *
 * Each scene runs at 1280x720 and 390x844 and writes <scene>[-tag]-<width>.png plus <scene>[-tag]-<width>.requests.txt
 * (every /api/v1 request the page sent, and every request to another origin that was aborted).
 * The run FAILS when opening a scene sends anything but GET requests: no screen may start work on page load.
 * Before every picture the harness waits until transitions that end by themselves are over (1.5 s at most), so a
 * dialog is not caught half faded in. A toast stays for about 4 s: take its picture right after the click.
 * The round "N" at the bottom left of every picture is the Next.js dev indicator, not the product; at 390 px it lies
 * over whatever is there (for example the "Fix row n" link of the unsaved bar).
 * A click, fill, select or scroll step on a control that is out of sight makes the browser scroll to it, also
 * sideways inside a table. To judge what a person sees first, take the picture and the cover line BEFORE such a
 * step, after scrolling to something that is never hidden sideways (scroll:group:Filter rows).
 *
 * A step that cannot be done (wrong name, control disabled) fails after 15 s and leaves <scene>[-tag]-<width>-FAILED.png.
 *
 * Sideways overflow is measured, not guessed. The .requests.txt ends with one WIDTH line per picture and per
 * measure step, plus "open" (after the page loaded) and "final":
 *   WIDTH <label> document.documentElement.scrollWidth=390 window.innerWidth=390 sideways=no scrollY=0 pageHeight=5210
 *     | scrolls-sideways-inside: <boxes with overflow-x auto/scroll whose content is wider than the box, "content>box">
 *     | cut-off-inside: <outermost elements that stick out sideways of a box with overflow hidden or clip>
 *     | past-the-edge: <outermost visible elements, in no such box, that end right of the viewport or start left of it>
 *     | toast-over-unsaved-bar=yes|no (only when a toast and the region "Unsaved changes" are both on screen)
 * "sideways=yes" is the rule of spec.md 3.15 broken. That rule is NOT enough: the page can keep its width while a
 * table scrolls sideways inside its own box and hides its last column ("scrolls-sideways-inside: ... 1027>908" means
 * 119 px of the table are out of sight), or while a box cuts its content ("cut-off-inside"). Both lists are
 * candidates: a line of text shortened with "..." on purpose is listed as cut too. Look at the picture.
 * Text for screen readers only (1 px boxes, as the hidden heading row of a stacked table) is left out.
 *
 * A cover step writes:
 *   COVER <what> box(left,top,right,bottom)=24,596,366,664 | top-left=seen | ... | bottom-left=under div[dialog-footer].flex
 * asked at five points just inside the element's box: seen / under <the element drawn over it> / clipped (cut by a
 * box that hides or scrolls) / off-screen (scroll to it first). Use it for "is the last line readable above a
 * sticky footer" and "does the bar hide this button".
 *
 * The mock has no viewer block, no Claude readiness and no project policy until the qa-specs package adds them,
 * so this file answers those three reads itself. It works before and after that change.
 * Owner: qa-specs. Other packages use it as it is; if it is broken, copy this folder outside the repo, fix the
 * copy, use the copy, and report the fix.
 */
import { mkdirSync, readFileSync, writeFileSync } from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { deflateSync } from "node:zlib";
import { expect, test, type Page } from "../../../workers/playwright/node_modules/@playwright/test/index.mjs";
import * as mock from "../../../workers/playwright/src/fixtures/checklist-api-mock.js";

type Viewer = { is_author: boolean; can_edit: boolean; can_decide: boolean; can_run: boolean; second_person_required?: boolean };
type Scene = {
  path: "list" | "checklist" | "overview";
  at?: "parsed" | "analyzing" | "analyzed" | "resolved" | "approved" | "running" | "done";
  setup?: (state: mock.ChecklistApiState) => void;
  /** Runs after the rows were built (seedChecklist rebuilds them), so it can rewrite single rows. */
  after?: (state: mock.ChecklistApiState) => void;
  viewer?: Viewer;
  /** D16: what the server says about a second approver. Default for a scene: "required" (every scene of the first reviews showed that rule); the "-self" and "-default" scenes say "not_required" (the product default); "absent" is an older server. */
  mode?: mock.ChecklistApiState["secondPerson"];
  claude?: "ready" | "blocked";
  sites?: string[];
  /** Width and height of the screenshot every result cell with a picture gets (default: the mock's 1x1 px). */
  shot?: [number, number];
  open?: (page: Page) => Promise<void>;
};

const here = path.dirname(fileURLToPath(import.meta.url));
const outDir = process.env.HARNESS_OUT || path.resolve(here, "../qa/dev-screens");
const tag = process.env.HARNESS_TAG ? `-${process.env.HARNESS_TAG}` : "";
const never = 100000;

const author: Viewer = { is_author: true, can_edit: true, can_decide: true, can_run: true };
const approver: Viewer = { is_author: false, can_edit: true, can_decide: true, can_run: true };
const reviewerRole: Viewer = { is_author: false, can_edit: false, can_decide: true, can_run: false };
const viewerRole: Viewer = { is_author: false, can_edit: false, can_decide: false, can_run: false };

const listed = (state: mock.ChecklistApiState) => {
  const kinds = ["parsed", "analyzed", "resolved", "running", "done"] as const;
  state.checklists = kinds.map((kind, index) => ({ ...mock.summary, id: index === 0 ? mock.checklistId : `00000000-0000-4000-8000-00000000c${index}00`, sheet_name: index === 0 ? "Home" : `Sheet ${index + 1}`, state: kind, filename: "checklist.xlsx" }));
};

const openUpload = async (page: Page) => { await page.getByRole("button", { name: "Upload checklist", exact: true }).click(); await expect(page.getByRole("dialog")).toBeVisible(); };

// What a real file looks like: long Vietnamese texts, an address without spaces, three pages, rows Claude failed on.
// The fixture's "Item 5 / Content of item 5" is so short that nothing ever wraps or is cut.
const realRows = (state: mock.ChecklistApiState) => {
  const pages = ["Trang chủ", "Giới thiệu công ty", "Liên hệ"];
  const long = "Khi người dùng bấm vào nút đăng ký nhận bản tin ở chân trang thì biểu mẫu phải hiện thông báo cảm ơn bằng tiếng Việt có dấu, không tải lại trang, và ô email được xoá trắng để nhập địa chỉ khác";
  state.rows.slice(0, 14).forEach((row, index) => {
    row.page = pages[index % pages.length];
    row.area = index % 2 ? "Chân trang (footer) - cột liên kết nhanh" : "Thanh điều hướng chính";
    row.item = index % 3 === 0 ? "Nút đăng ký nhận bản tin khuyến mãi hằng tuần ở chân trang" : `Liên kết số ${index + 1}`;
    row.content = long;
    row.label = index % 4 === 0 ? "https://www.example.com/san-pham/danh-muc/khuyen-mai-thang-12?utm_source=newsletter&utm_medium=email" : "Đăng ký nhận bản tin ngay hôm nay";
    if (row.plan?.row_class === "check" && row.plan.target) row.plan = { ...row.plan, target: { ...row.plan.target, name: row.label } };
  });
  const failed = state.rows[10];
  const refused = state.rows[11];
  if (failed?.plan) { failed.plan = { row_no: failed.row_no, row_class: "manual", confidence: 0, manual_reason: "analysis_failed" }; failed.resolve = null; }
  if (refused?.plan) { refused.plan = { row_no: refused.row_no, row_class: "manual", confidence: 0.9, manual_reason: "agent_task_mutating" }; refused.resolve = null; }
};
const realUpload = (state: mock.ChecklistApiState) => {
  state.uploadReply = { status: 201, body: {
    ...mock.preview,
    filename: "Checklist kiểm thử giao diện trang chủ và trang sản phẩm - bản cập nhật tháng 12 năm 2026 (final v3).xlsx",
    sheets: [
      { name: "Trang chủ - kiểm thử giao diện máy tính và di động", hidden: false, header_row: 3, row_count: 201, header: ["STT", "Màn hình / Trang cần kiểm tra", "Khu vực", "Hạng mục kiểm tra chi tiết (tên ngắn)", "Mô tả nội dung cần kiểm tra và kết quả mong đợi", "Nhãn", "PC", "SP", "Ghi chú của người kiểm thử"] },
      ...mock.preview.sheets.slice(1),
    ],
  } };
};

// Second visual review (VB). Rows 12 and 13: the page could not be read on either screen; row 14: not read on mobile only.
const notReadRows = (state: mock.ChecklistApiState) => {
  const unread = { count: null, reason: "resolve_missing" };
  for (const no of [12, 13]) { const row = state.rows[no - 1]; if (row?.plan?.row_class === "check") row.resolve = { desktop: { ...unread }, mobile: { ...unread } }; }
  const half = state.rows[13];
  if (half?.plan?.row_class === "check" && half.resolve) half.resolve = { ...half.resolve, mobile: { ...unread } };
};
const refusal = (code: string, extra: object = {}): mock.Reply => ({ status: 409, body: { detail: { code, ...extra } } });
// A screenshot of a real size (the mock's is 1x1 px, which says nothing about how the large picture is scaled): light bands
// and a grey line every 100 px, a red 4 px frame so it is plain whether the whole picture is in view.
const crc32 = (buffer: Buffer) => { let c = ~0; for (const byte of buffer) { c ^= byte; for (let k = 0; k < 8; k += 1) c = (c >>> 1) ^ (0xedb88320 & -(c & 1)); } return ~c >>> 0; };
const pngChunk = (type: string, data: Buffer) => { const head = Buffer.alloc(4); head.writeUInt32BE(data.length); const body = Buffer.concat([Buffer.from(type, "latin1"), data]); const tail = Buffer.alloc(4); tail.writeUInt32BE(crc32(body)); return Buffer.concat([head, body, tail]); };
function pngOf(width: number, height: number): Buffer {
  const line = width * 3 + 1;
  const raw = Buffer.alloc(line * height);
  for (let y = 0; y < height; y += 1) for (let x = 0; x < width; x += 1) {
    const frame = x < 4 || x >= width - 4 || y < 4 || y >= height - 4;
    const [r, g, b] = frame ? [200, 0, 0] : x % 100 === 0 || y % 100 === 0 ? [90, 90, 90] : Math.floor(y / 100) % 2 ? [222, 232, 250] : [250, 250, 250];
    const at = y * line + 1 + x * 3;
    raw[at] = r; raw[at + 1] = g; raw[at + 2] = b;
  }
  const head = Buffer.alloc(13);
  head.writeUInt32BE(width, 0); head.writeUInt32BE(height, 4); head[8] = 8; head[9] = 2;
  return Buffer.concat([Buffer.from([137, 80, 78, 71, 13, 10, 26, 10]), pngChunk("IHDR", head), pngChunk("IDAT", deflateSync(raw)), pngChunk("IEND", Buffer.alloc(0))]);
}
const duplicateUpload = (state: mock.ChecklistApiState) => { state.uploadReply = refusal("duplicate_upload", { upload_id: mock.uploadId }); };
// Results as a real run leaves them: a long message without spaces, AI rows that were not sent (rate limit), an AI answer with a long summary.
const realResults = (state: mock.ChecklistApiState, planCurrent: boolean) => {
  const rows = mock.resultRows(state.rows);
  const longMessage = "locator('a[href=\"https://www.example.com/san-pham/danh-muc/khuyen-mai-thang-12?utm_source=newsletter&utm_medium=email\"]').first() expected to be visible, received hidden. Timeout 15000ms exceeded while waiting for the element";
  const patch = (no: number, change: (row: (typeof rows)[number]) => void) => { const row = rows.find((item) => item.row_no === no); if (row) change(row); };
  patch(2, (row) => { row.cells.desktop = { ...row.cells.desktop!, detail: { code: "assertion_failed", message: longMessage } }; });
  patch(17, (row) => { row.cells.desktop = { ...row.cells.desktop!, detail: { code: "agent_task_assessment", assessment_status: "passed", summary: "Tôi đã mở trình đơn chính, đọc được năm nhãn: Trang chủ, Giới thiệu, Sản phẩm, Tin tức, Liên hệ. Tất cả đều khớp với mô tả của dòng này và không có nhãn nào bị cắt chữ trên màn hình máy tính." } }; });
  for (const no of [34, 51, 68]) patch(no, (row) => { row.cells.desktop = { status: "not_run", run_id: null, test_name: null, artifact_id: null, session_id: null, detail: { code: "rate_limited" } }; });
  const counts: Record<string, number> = {};
  for (const row of rows) for (const item of Object.values(row.cells)) if (item) counts[item.status] = (counts[item.status] ?? 0) + 1;
  state.replies.results = { status: 200, body: { checklist_state: "done", approval_id: "00000000-0000-4000-8000-0000000000aa", plan_hash: state.detail.plan_hash, plan_current: planCurrent, runs_total: 10, runs_done: 10, counts, rows } };
};

const scenes: Record<string, Scene> = {
  // D16 (2026-12-02): scenes without `mode` show the strict rule; these show the product default (one person may approve their own plan).
  "resolved-self": { path: "checklist", at: "resolved", viewer: author, claude: "ready", mode: "not_required", setup: (state) => { state.problemRows = [...mock.problemRowNos]; } },
  "resolved-self-clean": { path: "checklist", at: "resolved", viewer: author, claude: "ready", mode: "not_required" },
  "resolved-self-old-server": { path: "checklist", at: "resolved", viewer: author, claude: "ready", mode: "absent" },
  "resolved-reviewer-default": { path: "checklist", at: "resolved", viewer: reviewerRole, mode: "not_required" },
  "resolved-viewer-default": { path: "checklist", at: "resolved", viewer: viewerRole, mode: "not_required" },
  "approved-default": { path: "checklist", at: "approved", viewer: author, claude: "ready", mode: "not_required" },
  "parsed-default": { path: "checklist", at: "parsed", claude: "ready", viewer: author, mode: "not_required" },
  "list-default": { path: "list", setup: listed, mode: "not_required" },
  "list-empty-default": { path: "list", mode: "not_required" },
  "list-strict": { path: "list", setup: listed, mode: "required" },
  "list-old-server": { path: "list", setup: listed, mode: "absent" },
  "upload-default": { path: "list", setup: listed, claude: "ready", sites: ["https://fixture.test"], open: openUpload, mode: "not_required" },
  "upload-strict": { path: "list", setup: listed, claude: "ready", sites: ["https://fixture.test"], open: openUpload, mode: "required" },
  "list": { path: "list", setup: listed },
  "list-empty": { path: "list" },
  "upload": { path: "list", setup: listed, claude: "ready", sites: ["https://fixture.test"], open: openUpload },
  "upload-two-sites": { path: "list", claude: "blocked", sites: ["https://fixture.test", "https://staging.fixture.test"], open: openUpload },
  "upload-no-site": { path: "list", setup: listed, claude: "ready", sites: [], open: openUpload },
  "upload-real": { path: "list", setup: realUpload, claude: "ready", sites: ["https://fixture.test", "https://staging.fixture.test"], open: openUpload },
  "parsed": { path: "checklist", at: "parsed" },
  "parsed-ready": { path: "checklist", at: "parsed", claude: "ready", viewer: author },
  "parsed-blocked": { path: "checklist", at: "parsed", claude: "blocked", viewer: author },
  "parsed-failed": { path: "checklist", at: "parsed", claude: "ready", setup: (state) => { state.detail = { ...state.detail, failure_reason: "bridge_model_unavailable" }; } },
  "parsed-viewer": { path: "checklist", at: "parsed", claude: "ready", viewer: viewerRole },
  "analyzing": { path: "checklist", at: "analyzing", setup: (state) => { state.analysisPolls = never; } },
  "analyzed": { path: "checklist", at: "analyzed", viewer: author },
  "analyzed-real": { path: "checklist", at: "analyzed", viewer: author, after: realRows },
  "analyzed-d17": { path: "checklist", at: "analyzed", viewer: author, after: (state) => { Object.assign(state.rows[59], { item: "Button Đăng Ký", content: "Nhấn nút Đăng Ký để mở trang đăng ký" }); } },
  "analyzed-looking": { path: "checklist", at: "analyzed", viewer: author, setup: (state) => { state.resolveStarted = true; state.resolvePolls = never; } },
  "resolved": { path: "checklist", at: "resolved" },
  "resolved-author": { path: "checklist", at: "resolved", viewer: author, setup: (state) => { state.problemRows = [...mock.problemRowNos]; } },
  "resolved-real": { path: "checklist", at: "resolved", viewer: author, setup: (state) => { state.problemRows = [...mock.problemRowNos]; }, after: realRows },
  "resolved-approver": { path: "checklist", at: "resolved", viewer: approver },
  "resolved-approver-problems": { path: "checklist", at: "resolved", viewer: approver, setup: (state) => { state.problemRows = [...mock.problemRowNos]; } },
  "resolved-reviewer": { path: "checklist", at: "resolved", viewer: reviewerRole },
  "resolved-viewer": { path: "checklist", at: "resolved", viewer: viewerRole },
  "approved": { path: "checklist", at: "approved", viewer: author, claude: "ready" },
  "approved-cannot-run": { path: "checklist", at: "approved", viewer: reviewerRole },
  "running": { path: "checklist", at: "running", viewer: author, setup: (state) => { state.resultsPolls = never; } },
  "done": { path: "checklist", at: "done", viewer: author, claude: "ready" },
  // Added by the second visual review (VB): the approval, the results and the refusals.
  "overview": { path: "overview" },
  "resolved-approver-notread": { path: "checklist", at: "resolved", viewer: approver, claude: "ready", setup: (state) => { state.problemRows = [...mock.problemRowNos]; }, after: notReadRows },
  "resolved-reviewer-notread": { path: "checklist", at: "resolved", viewer: reviewerRole, claude: "ready", setup: (state) => { state.problemRows = [...mock.problemRowNos]; }, after: notReadRows },
  "resolved-approver-real": { path: "checklist", at: "resolved", viewer: approver, claude: "ready", setup: (state) => { state.problemRows = [...mock.problemRowNos]; }, after: realRows },
  "resolved-refused-author": { path: "checklist", at: "resolved", viewer: approver, claude: "ready", setup: (state) => { state.reviewerIsAuthor = true; } },
  "resolved-refused-changed": { path: "checklist", at: "resolved", viewer: approver, claude: "ready", setup: (state) => { state.replies.decision = refusal("plan_changed"); } },
  "resolved-hidden": { path: "checklist", at: "resolved", viewer: author, setup: (state) => { state.detail = { ...state.detail, status_counts: { pass: 300, fail: 2 } }; } },
  "approved-refused-origin": { path: "checklist", at: "approved", viewer: author, claude: "ready", setup: (state) => { state.replies.runs = refusal("target_origin_not_allowed"); } },
  "approved-refused-claude": { path: "checklist", at: "approved", viewer: author, claude: "ready", setup: (state) => { state.replies.runs = refusal("bridge_offline"); } },
  "done-real": { path: "checklist", at: "done", viewer: author, claude: "ready", after: (state) => { realRows(state); realResults(state, true); } },
  "done-earlier": { path: "checklist", at: "done", viewer: author, claude: "ready", after: (state) => { realResults(state, false); } },
  "done-reviewer": { path: "checklist", at: "done", viewer: reviewerRole, claude: "ready" },
  "done-viewer": { path: "checklist", at: "done", viewer: viewerRole },
  // A refusal that arrives while the person is far from the top of the page (the alert is under the card at the top).
  "analyzed-save-refused": { path: "checklist", at: "analyzed", viewer: author, setup: (state) => { state.replies.edit = { status: 422, body: { detail: { code: "plan_rejected", row_no: 1, reason: "agent_task_mutating" } } }; } },
  "done-retry-refused": { path: "checklist", at: "done", viewer: author, claude: "ready", setup: (state) => { state.replies.runs = refusal("no_failed_batches"); } },
  "resolved-approve-run-refused": { path: "checklist", at: "resolved", viewer: approver, claude: "ready", setup: (state) => { state.replies.runs = refusal("target_origin_not_allowed"); } },
  "resolved-refused-changed-problems": { path: "checklist", at: "resolved", viewer: approver, claude: "ready", setup: (state) => { state.problemRows = [...mock.problemRowNos]; state.replies.decision = refusal("plan_changed"); } },
  "done-shot-desktop": { path: "checklist", at: "done", viewer: author, claude: "ready", shot: [1280, 720] },
  "done-shot-mobile": { path: "checklist", at: "done", viewer: author, claude: "ready", shot: [390, 844] },
  "upload-duplicate-used": { path: "list", setup: (state) => { listed(state); duplicateUpload(state); }, claude: "ready", sites: ["https://fixture.test"], open: openUpload },
  "upload-duplicate-unused": { path: "list", setup: duplicateUpload, claude: "ready", sites: ["https://fixture.test"], open: openUpload },
  // The mock refuses POST /runs {} from done (the real server accepts it), so "Run everything again" would end in a refusal here; this scene accepts it.
  "done-run-again": { path: "checklist", at: "done", viewer: author, claude: "ready", setup: (state) => { state.replies.runs = { status: 202, body: { checklist_state: "running", approval_id: "00000000-0000-4000-8000-0000000000aa", run_ids: [mock.runId], batches_created: 10, replayed: false } }; } },
};

const policy = (accepted: boolean) => ({
  enabled: true, provider: "claude_cli", model: "claude-opus-5-5", raw_screenshot_transfer_accepted: false,
  codex: { input_mode: "dom_first", dom_transfer_accepted: accepted, dom_transfer_provider: accepted ? "claude_cli" : null, max_dom_elements: 200, max_dom_bytes: 100000 },
  max_steps: 20, max_screenshot_bytes: 1000000, max_session_seconds: 120, max_cost_usd: 0.25, max_requests_per_minute: 5, agent_loop_enabled: true,
});
const providers = { items: [{ id: "claude_cli", display_name: "Claude", models: [{ id: "claude-opus-5-5", display_name: "Claude Opus" }], configured: true, supports_inline_images: false, bridge_readiness: { configured: true, online: true, authenticated: true, capabilities_qualified: true, model_access: "available", failure_code: null } }] };

async function install(page: Page, origin: string, scene: Scene, log: string[]) {
  // Lowest priority: nothing may leave the dashboard's own origin.
  await page.route("**/*", (route) => {
    const url = route.request().url();
    if (url.startsWith(origin) || url.startsWith("data:") || url.startsWith("blob:")) return route.fallback();
    log.push(`ABORTED ${route.request().method()} ${url}`);
    return route.abort();
  });
  const state = mock.newChecklistApiState();
  state.secondPerson = scene.mode ?? "required";
  scene.setup?.(state); // before the rows are built: seedChecklist reads problemRows and keeps the other fields
  if (scene.at) mock.seedChecklist(state, scene.at);
  scene.after?.(state);
  await mock.installChecklistApi(page, origin, state);
  // Registered after the mock, so these win. They read `state` at request time.
  await page.route((url) => url.pathname.endsWith(`/api/v1/checklists/${mock.checklistId}`), (route) => {
    if (route.request().method() !== "GET") return route.fallback();
    return route.fulfill({ status: 200, json: { filename: "checklist.xlsx", ...state.detail, ...(scene.viewer ? { viewer: { ...(state.secondPerson === "absent" ? {} : { second_person_required: state.secondPerson === "required" }), ...scene.viewer } } : {}) } });
  });
  if (scene.claude) {
    await page.route("**/api/v1/vision/policy", (route) => (route.request().method() === "GET" ? route.fulfill({ status: 200, json: policy(scene.claude === "ready") }) : route.fallback()));
    await page.route("**/api/v1/vision/providers", (route) => route.fulfill({ status: 200, json: providers }));
  }
  if (scene.shot) {
    const image = pngOf(scene.shot[0], scene.shot[1]);
    await page.route((url) => /\/api\/v1\/runs\/[^/]+\/artifacts\/[^/]+$/.test(url.pathname), (route) => route.fulfill({ status: 200, body: image, contentType: "image/png" }));
  }
  if (scene.sites) {
    await page.route("**/api/v1/test-generations/projects/*/policy", (route) => (route.request().method() === "GET" ? route.fulfill({ status: 200, json: { allowed_origins: scene.sites, vision_max_hops: 3, vision_max_states: 20, vision_owned_test_target: false } }) : route.fallback()));
  }
  return state;
}

type Role = Parameters<Page["getByRole"]>[0];
type Camera = { shot: (suffix: string) => Promise<void>; view: (suffix: string) => Promise<void>; measure: (label: string) => Promise<void>; note: (line: string) => void };

/** Measured in the page: the two widths of spec.md 3.15, boxes that scroll sideways inside, and elements past the edge. */
async function widthLine(page: Page, label: string): Promise<string> {
  const found = await page.evaluate(() => {
    const inner = window.innerWidth;
    const nameOf = (el: Element) => {
      const id = el.getAttribute("data-testid");
      const classes = typeof el.className === "string" ? el.className.trim().split(/\s+/).filter(Boolean).slice(0, 3).join(".") : "";
      return `${el.tagName.toLowerCase()}${id ? `[data-testid=${id}]` : ""}${classes ? `.${classes}` : ""}`;
    };
    // The nearest ancestor that does not let its content show outside its own box, sideways.
    const clipOf = (el: Element) => {
      for (let up = el.parentElement; up; up = up.parentElement) {
        const x = getComputedStyle(up).overflowX;
        if (x !== "visible") return { box: up, scrolls: x === "auto" || x === "scroll" };
      }
      return null;
    };
    const past: string[] = [];
    const inside: string[] = [];
    const cut: string[] = [];
    const flagged = new Set<Element>();
    const parked = new Set<Element>();
    for (const el of Array.from(document.body.querySelectorAll("*"))) {
      const rect = el.getBoundingClientRect();
      if (rect.width <= 1 || rect.height <= 1) { parked.add(el); continue; } // also the 1 px boxes that hold text for screen readers only
      const style = getComputedStyle(el);
      if (style.display === "none" || style.visibility === "hidden") continue;
      if ((style.overflowX === "auto" || style.overflowX === "scroll") && el.scrollWidth > el.clientWidth + 1) inside.push(`${nameOf(el)} ${el.scrollWidth}>${el.clientWidth}`);
      const clip = clipOf(el);
      if (clip && parked.has(clip.box)) { parked.add(el); continue; } // inside such a 1 px box: nobody sees it
      const parentFlagged = !!el.parentElement && flagged.has(el.parentElement);
      if (clip) {
        // Bounded by a box: it can stick out of that box, never out of the page.
        const box = clip.box.getBoundingClientRect();
        if (rect.right > box.right + 1 || rect.left < box.left - 1) {
          flagged.add(el);
          // A box that scrolls is already in `inside`. A box that hides (overflow hidden or clip) cuts the element off for good.
          if (!clip.scrolls && !parentFlagged) cut.push(`${nameOf(el)} left=${Math.round(rect.left)} right=${Math.round(rect.right)} cut by ${nameOf(clip.box)} left=${Math.round(box.left)} right=${Math.round(box.right)}`);
        }
      } else if (rect.right > inner + 1 || rect.left < -1) {
        flagged.add(el);
        if (!parentFlagged) past.push(`${nameOf(el)} left=${Math.round(rect.left)} right=${Math.round(rect.right)}`);
      }
    }
    const bar = document.querySelector('[aria-label="Unsaved changes"]')?.getBoundingClientRect();
    const toasts = Array.from(document.querySelectorAll("[data-sonner-toast]")).map((el) => el.getBoundingClientRect()).filter((rect) => rect.width > 1 && rect.height > 1);
    const over = bar && toasts.length ? toasts.some((rect) => rect.left < bar.right && rect.right > bar.left && rect.top < bar.bottom && rect.bottom > bar.top) : null;
    return { scrollWidth: document.documentElement.scrollWidth, inner, scrollY: Math.round(window.scrollY), pageHeight: document.documentElement.scrollHeight, past, inside, cut, over };
  });
  const some = (items: string[]) => `${items.slice(0, 6).join("; ")}${items.length > 6 ? ` (+${items.length - 6} more)` : ""}`;
  const parts = [`WIDTH ${label} document.documentElement.scrollWidth=${found.scrollWidth} window.innerWidth=${found.inner} sideways=${found.scrollWidth > found.inner ? "yes" : "no"} scrollY=${found.scrollY} pageHeight=${found.pageHeight}`];
  if (found.inside.length) parts.push(`scrolls-sideways-inside: ${some(found.inside)}`);
  if (found.cut.length) parts.push(`cut-off-inside: ${some(found.cut)}`);
  if (found.past.length) parts.push(`past-the-edge: ${some(found.past)}`);
  if (found.over !== null) parts.push(`toast-over-unsaved-bar=${found.over ? "yes" : "no"}`);
  return parts.join(" | ");
}

/**
 * Is that element really on screen, or is something lying over it? Asked at five points just inside its box.
 * "under <x>" = another element is drawn over that point (a sticky footer over the last line of a text);
 * "clipped" = the point belongs to an ancestor, so a box that hides or scrolls cut the element there;
 * "off-screen" = the point is outside the viewport (scroll to it first).
 */
async function coverLine(target: ReturnType<Page["locator"]>, label: string): Promise<string> {
  const found = await target.first().evaluate((el) => {
    const nameOf = (item: Element) => {
      const id = item.getAttribute("data-testid") || item.getAttribute("data-slot");
      const classes = typeof item.className === "string" ? item.className.trim().split(/\s+/).filter(Boolean).slice(0, 3).join(".") : "";
      return `${item.tagName.toLowerCase()}${id ? `[${id}]` : ""}${classes ? `.${classes}` : ""}`;
    };
    const rect = el.getBoundingClientRect();
    const points: [string, number, number][] = [
      ["top-left", rect.left + 3, rect.top + 3], ["top-right", rect.right - 3, rect.top + 3], ["middle", rect.left + rect.width / 2, rect.top + rect.height / 2],
      ["bottom-left", rect.left + 3, rect.bottom - 3], ["bottom-right", rect.right - 3, rect.bottom - 3],
    ];
    const answers = points.map(([where, x, y]) => {
      if (x < 0 || y < 0 || x > window.innerWidth || y > window.innerHeight) return `${where}=off-screen`;
      const top = document.elementFromPoint(x, y);
      if (!top || top === el || el.contains(top)) return `${where}=seen`;
      return top.contains(el) ? `${where}=clipped` : `${where}=under ${nameOf(top)}`;
    });
    return { box: [rect.left, rect.top, rect.right, rect.bottom].map(Math.round).join(","), answers };
  });
  return `COVER ${label} box(left,top,right,bottom)=${found.box} | ${found.answers.join(" | ")}`;
}

/** Waits until transitions and animations that end by themselves have ended (a dialog that zooms in, a toast that slides in); 1.5 s at most. */
const settle = (page: Page) => page.evaluate(() => Promise.race([
  Promise.all(document.getAnimations().filter((item) => { const end = item.effect?.getComputedTiming().endTime; return typeof end === "number" && Number.isFinite(end); }).map((item) => item.finished.catch(() => undefined))),
  new Promise((done) => setTimeout(done, 1500)),
]).then(() => undefined));

// The middle of the viewport; an element taller than the viewport is shown from its top instead.
const toMiddle = (target: ReturnType<Page["locator"]>) => target.first().evaluate((el) => el.scrollIntoView({ block: el.getBoundingClientRect().height > window.innerHeight ? "start" : "center", inline: "nearest" }));
const byRole = (page: Page, text: string) => { const cut = text.indexOf(":"); return page.getByRole(text.slice(0, cut) as Role, { name: text.slice(cut + 1), exact: true }); };

async function step(page: Page, raw: string, camera: Camera) {
  const [verb, ...restParts] = raw.trim().split(":");
  const rest = restParts.join(":");
  const shot = camera.shot;
  if (verb === "click") {
    const cut = rest.indexOf(":");
    await page.getByRole(rest.slice(0, cut) as Role, { name: rest.slice(cut + 1), exact: true }).first().click();
  } else if (verb === "dialogclick") {
    // Inside the open dialog only. Needed because the next-step card is a live region: Radix keeps live regions (and so the
    // card's buttons) in the accessibility tree while a dialog is open, so "Approve plan" matches the card AND the dialog.
    const cut = rest.indexOf(":");
    await page.getByRole("dialog").getByRole(rest.slice(0, cut) as Role, { name: rest.slice(cut + 1), exact: true }).first().click();
  } else if (verb === "imgsize") {
    // IMG <alt> natural=WxH shown=WxH box=WxH box-scrolls=yes|no window=WxH : how a picture is scaled inside its box.
    camera.note(await page.getByAltText(rest, { exact: true }).first().evaluate((el) => {
      const img = el as HTMLImageElement;
      const rect = img.getBoundingClientRect();
      const box = img.parentElement!;
      return `IMG ${img.alt} natural=${img.naturalWidth}x${img.naturalHeight} shown=${Math.round(rect.width)}x${Math.round(rect.height)} box=${box.clientWidth}x${box.clientHeight} box-scrolls=${box.scrollHeight > box.clientHeight + 1 ? "yes" : "no"} window=${window.innerWidth}x${window.innerHeight}`;
    }));
  } else if (verb === "clip") {
    camera.note(`CLIP ${await page.evaluate(() => navigator.clipboard.readText()).catch((error) => `could not read the clipboard: ${String(error)}`)}`);
  } else if (verb === "clickid") {
    await page.getByTestId(rest).first().click();
  } else if (verb === "clicktext") {
    await page.getByText(rest, { exact: true }).first().click();
  } else if (verb === "cover") {
    camera.note(await coverLine(byRole(page, rest), rest));
  } else if (verb === "coverid") {
    camera.note(await coverLine(page.getByTestId(rest), rest));
  } else if (verb === "covertext") {
    camera.note(await coverLine(page.getByText(rest), rest));
  } else if (verb === "css") {
    await page.addStyleTag({ content: rest });
    camera.note(`CSS-INJECTED ${rest}  (every picture and line after this shows a TRIED FIX, not the product)`);
  } else if (verb === "press") {
    await page.keyboard.press(rest);
  } else if (verb === "view") {
    await camera.view(`-${rest}`);
  } else if (verb === "measure") {
    await camera.measure(rest || "measure");
  } else if (verb === "scroll") {
    await toMiddle(byRole(page, rest));
  } else if (verb === "scrollid") {
    await toMiddle(page.getByTestId(rest));
  } else if (verb === "scrolltext") {
    await toMiddle(page.getByText(rest, { exact: true }));
  } else if (verb === "scrollby") {
    await page.evaluate((pixels) => window.scrollBy(0, pixels), Number(rest) || 0);
  } else if (verb === "scrollend") {
    if (rest) await (rest.includes(":") ? byRole(page, rest) : page.getByTestId(rest)).first().evaluate((el) => { el.scrollTop = el.scrollHeight; });
    else await page.evaluate(() => window.scrollTo(0, document.documentElement.scrollHeight));
  } else if (verb === "scrolltop") {
    await page.evaluate(() => window.scrollTo(0, 0));
  } else if (verb === "check") {
    await page.getByRole("checkbox", { name: rest, exact: true }).first().check();
  } else if (verb === "fill" || verb === "select") {
    const cut = rest.indexOf("=");
    const field = page.getByLabel(rest.slice(0, cut), { exact: true }).first();
    if (verb === "fill") await field.fill(rest.slice(cut + 1)); else await field.selectOption(rest.slice(cut + 1));
  } else if (verb === "file") {
    await page.getByLabel(rest, { exact: true }).first().setInputFiles({ name: "checklist.csv", mimeType: "text/csv", buffer: Buffer.from("Item,Content,PC,Mobile\nLogo,Logo is shown,-,-\n") });
  } else if (verb === "wait") {
    await page.waitForTimeout(Number(rest) || 0);
  } else if (verb === "shot") {
    await shot(`-${rest}`);
  } else {
    throw new Error(`Unknown harness step: ${raw}`);
  }
}

type Run = { scene: string; tag: string; steps: string[]; full: boolean };
const stepsOf = (text: string | undefined) => (text || "").split(";;").filter((item) => item.trim());
const tagOf = (text: string | undefined) => (text ? `-${text}` : "");

function readRuns(): Run[] {
  if (process.env.HARNESS_PLAN) {
    const listed = JSON.parse(readFileSync(process.env.HARNESS_PLAN, "utf8")) as { scene: string; tag?: string; do?: string; full?: boolean }[];
    return listed.map((item) => ({ scene: item.scene, tag: tagOf(item.tag), steps: stepsOf(item.do), full: item.full === true }));
  }
  const wanted = (process.env.HARNESS_SCENE || "all").split(",").map((name) => name.trim()).filter(Boolean);
  const names = wanted.includes("all") ? Object.keys(scenes) : wanted;
  return names.map((scene) => ({ scene, tag, steps: stepsOf(process.env.HARNESS_DO), full: process.env.HARNESS_FULL === "1" }));
}

const runs = readRuns();
for (const run of runs) if (!scenes[run.scene]) throw new Error(`Unknown HARNESS_SCENE "${run.scene}". Known: ${Object.keys(scenes).join(", ")}`);
if (new Set(runs.map((run) => `${run.scene}${run.tag}`)).size !== runs.length) throw new Error("Two runs have the same scene and tag: their pictures would overwrite each other.");

const sizes = [{ width: 1280, height: 720 }, { width: 390, height: 844 }].filter((size) => !process.env.HARNESS_WIDTH || String(size.width) === process.env.HARNESS_WIDTH);
if (!sizes.length) throw new Error('HARNESS_WIDTH must be "1280" or "390".');

for (const viewport of sizes) {
  test.describe(`${viewport.width}x${viewport.height}`, () => {
    test.use({ viewport });
    for (const run of runs) {
      test(`scene ${run.scene}${run.tag}`, async ({ page, baseURL }) => {
        const scene = scenes[run.scene];
        const origin = new URL(baseURL!).origin;
        const log: string[] = [];
        const widths: string[] = [];
        page.on("request", (request) => { const url = new URL(request.url()); if (url.pathname.includes("/api/")) log.push(`${request.method()} ${url.pathname}`); });
        await install(page, origin, scene, log);
        // Headless Chromium refuses clipboard writes unless asked: a run with a "clip" step is allowed to, so "Copy link" can be seen to work.
        if (run.steps.some((item) => item.trim() === "clip")) await page.context().grantPermissions(["clipboard-read", "clipboard-write"], { origin });
        page.setDefaultTimeout(15000); // a step with a wrong name fails in 15 s instead of holding port 3108 for two minutes
        mkdirSync(outDir, { recursive: true });
        const base = path.join(outDir, `${run.scene}${run.tag}-${viewport.width}`);
        const measure = async (label: string) => { widths.push(await widthLine(page, label)); };
        const picture = async (suffix: string, fullPage: boolean) => { await settle(page); await page.screenshot({ path: `${base}${suffix}.png`, fullPage }); await measure(suffix ? suffix.slice(1) : "final"); };
        const camera: Camera = { shot: (suffix) => picture(suffix, true), view: (suffix) => picture(suffix, false), measure, note: (line) => { widths.push(line); } };

        await page.goto(scene.path === "overview" ? "/" : scene.path === "list" ? "/checklists" : `/checklists/${mock.checklistId}`);
        await expect(page.getByRole("heading", { level: 1, name: scene.path === "overview" ? "Overview" : scene.path === "list" ? "Checklists" : "Home", exact: true })).toBeVisible();
        await page.waitForTimeout(2600); // one poll tick, so a page that starts work by itself is caught below
        const writes = log.filter((line) => !line.startsWith("GET ") && !line.startsWith("ABORTED "));
        expect(writes, "opening a screen must send GET requests only").toEqual([]);
        expect(log.filter((line) => !line.startsWith("ABORTED ") && !line.includes("/api/v1/")), "an API request went past the mock").toEqual([]);
        await measure("open");

        try {
          if (scene.open) await scene.open(page);
          for (const raw of run.steps) await step(page, raw, camera);
          await picture("", run.full); // the final picture: the viewport, or the full page with HARNESS_FULL=1 / "full": true
        } catch (error) {
          await picture("-FAILED", false).catch(() => {}); // what the screen looked like when a step could not be done
          throw error;
        } finally {
          // Written also when a step failed, so the log of what the page sent is never lost.
          writeFileSync(`${base}.requests.txt`, `${log.join("\n")}\n${widths.join("\n")}\n`);
        }
      });
    }
  });
}
