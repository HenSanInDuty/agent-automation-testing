import { expect, test, type Page } from "@playwright/test";
import { access, mkdtemp, open, rm, writeFile } from "node:fs/promises";
import { tmpdir } from "node:os";
import path from "node:path";
import sharp from "sharp";
import { castVisionDisplay, DISPLAY_HEIGHT, DISPLAY_TOOLBAR, displayLaunchArgs, fitDisplayWindow, hasSessionViewport, locateVisionViewport, markerRows,
  openVisionDisplay, readXwdLayout, VIEW_HEIGHT, VIEW_WIDTH, type VisionDisplay } from "./vision-display.js";

// A framebuffer file as Xvfb writes it: 100-byte header, a two-entry colour map, then B G R x pixels.
const WIDTH = 1400, HEIGHT = 60, STRIDE = WIDTH * 4, OFFSET = 100 + 2 * 12;
function xwd(rgb: (x: number, y: number) => [number, number, number]): Buffer {
  const file = Buffer.alloc(OFFSET + HEIGHT * STRIDE);
  const fields: Record<number, number> = { 0: 100, 3: 24, 4: WIDTH, 5: HEIGHT, 7: 0, 11: 32, 12: STRIDE, 14: 0xff0000, 15: 0xff00, 16: 0xff, 19: 2 };
  for (const [index, value] of Object.entries(fields)) file.writeUInt32BE(value, Number(index) * 4);
  for (let y = 0; y < HEIGHT; y++) for (let x = 0; x < WIDTH; x++) {
    const [red, green, blue] = rgb(x, y), at = OFFSET + y * STRIDE + x * 4;
    file[at] = blue; file[at + 1] = green; file[at + 2] = red;
  }
  return file;
}

test("framebuffer layout is read from the header and other pixel formats are refused", () => {
  const file = xwd(() => [0, 0, 0]);
  expect(readXwdLayout(file.subarray(0, 80))).toEqual({ offset: OFFSET, width: WIDTH, height: HEIGHT, stride: STRIDE });
  const sixteen = Buffer.from(file.subarray(0, 80)); sixteen.writeUInt32BE(16, 11 * 4);
  const bigEndian = Buffer.from(file.subarray(0, 80)); bigEndian.writeUInt32BE(1, 7 * 4);
  for (const head of [sixteen, bigEndian, file.subarray(0, 40)]) expect(() => readXwdLayout(head)).toThrow("capture_failed");
});

test("the page is found on the display by its marker colour, below the toolbar", () => {
  const layout = { offset: OFFSET, width: WIDTH, height: HEIGHT, stride: STRIDE };
  const painted = xwd((_, y) => (y >= 17 && y < 55 ? [1, 200, 99] : [240, 240, 240]));
  expect(markerRows(painted, layout, 640)).toEqual({ top: 17, height: 38 });
  expect(markerRows(xwd(() => [240, 240, 240]), layout, 640)).toBeUndefined();
});

test("display cast sends a JPEG of the page rows when they change, in the right colours, and stops cleanly", async () => {
  const directory = await mkdtemp(path.join(tmpdir(), "vision-display-spec-"));
  const display: VisionDisplay = { name: ":0", framebuffer: path.join(directory, "Xvfb_screen0"), env: {}, close: () => undefined };
  // Toolbar rows are grey; the page rows (10..49) are one colour that the test changes.
  const frame = (page: [number, number, number]) => xwd((_, y) => (y >= 10 && y < 50 ? page : [128, 128, 128]));
  await writeFile(display.framebuffer, frame([10, 20, 240]));
  const frames: Buffer[] = [];
  let ended = 0;
  const stop = await castVisionDisplay(display, { top: 10, height: 40 }, (jpeg) => frames.push(jpeg), () => { ended += 1; });
  try {
    await expect.poll(() => frames.length).toBe(1);
    const first = await sharp(frames[0]).raw().toBuffer({ resolveWithObject: true });
    expect([first.info.width, first.info.height]).toEqual([VIEW_WIDTH, 40]);
    // Red and blue are not swapped, and no toolbar row leaked in.
    for (const at of [0, first.data.length - 3]) {
      expect(Math.abs(first.data[at] - 10)).toBeLessThan(12);
      expect(Math.abs(first.data[at + 1] - 20)).toBeLessThan(12);
      expect(Math.abs(first.data[at + 2] - 240)).toBeLessThan(12);
    }
    // A still display sends nothing more.
    await new Promise(resolve => setTimeout(resolve, 400));
    expect(frames.length).toBe(1);
    // The display changes in place, as Xvfb's file does.
    const file = await open(display.framebuffer, "r+");
    const next = frame([200, 30, 5]);
    await file.write(next, 0, next.length, 0);
    await file.close();
    await expect.poll(() => frames.length).toBe(2);
    const second = await sharp(frames[1]).raw().toBuffer();
    expect(Math.abs(second[0] - 200)).toBeLessThan(12);
    expect(Math.abs(second[2] - 5)).toBeLessThan(12);
  } finally {
    stop(); stop();
    await rm(directory, { recursive: true, force: true });
  }
  expect(ended).toBe(1);
  const count = frames.length;
  await new Promise(resolve => setTimeout(resolve, 200));
  expect(frames.length).toBe(count);
});

test("display cast refuses a file that is not a framebuffer", async () => {
  const directory = await mkdtemp(path.join(tmpdir(), "vision-display-spec-"));
  const display: VisionDisplay = { name: ":0", framebuffer: path.join(directory, "Xvfb_screen0"), env: {}, close: () => undefined };
  try {
    await expect(castVisionDisplay(display, { top: 0, height: 10 }, () => undefined, () => undefined)).rejects.toThrow("capture_failed");
    await writeFile(display.framebuffer, Buffer.alloc(200));
    await expect(castVisionDisplay(display, { top: 0, height: 10 }, () => undefined, () => undefined)).rejects.toThrow("capture_failed");
  } finally { await rm(directory, { recursive: true, force: true }); }
});

// A browser window whose page area is `chrome` rows shorter than the window and `border` columns narrower.
function fakeWindow(chrome: number, border: number, stuck = false) {
  const bounds: { width: number; height: number }[] = [];
  let detached = false;
  const client = {
    send: async (method: string, params?: { bounds: { width: number; height: number } }) => {
      if (method === "Browser.getWindowForTarget") return { windowId: 7 };
      if (method === "Browser.setWindowBounds") { bounds.push(params!.bounds); return {}; }
      const last = stuck ? bounds[0] : bounds[bounds.length - 1];
      const png = Buffer.alloc(24);
      png.writeUInt32BE(last.width - border, 16); png.writeUInt32BE(last.height - chrome, 20);
      return { data: png.toString("base64") };
    },
    detach: async () => { detached = true; },
  };
  const page = { context: () => ({ newCDPSession: async () => client }) } as unknown as Page;
  return { page, bounds, detached: () => detached };
}

test("a headed window is sized until the page is drawn at exactly the viewport size", async () => {
  expect(displayLaunchArgs()).toContain(`--window-size=${VIEW_WIDTH},${VIEW_HEIGHT + DISPLAY_TOOLBAR}`);
  // The idle X pointer (screen centre) stays below the window, with room for a taller toolbar.
  expect(DISPLAY_HEIGHT / 2).toBeGreaterThan(VIEW_HEIGHT + DISPLAY_TOOLBAR + 40);
  const exact = fakeWindow(DISPLAY_TOOLBAR, 0);
  expect(await fitDisplayWindow(exact.page)).toEqual({ top: DISPLAY_TOOLBAR, height: VIEW_HEIGHT });
  expect(exact.bounds.map(({ width, height }) => [width, height])).toEqual([[VIEW_WIDTH, VIEW_HEIGHT + DISPLAY_TOOLBAR]]);
  expect(exact.detached()).toBe(true);
  // Another toolbar height or a window border: the second size is corrected by what the screenshot showed.
  const other = fakeWindow(95, 2);
  // The page of this window starts 95 rows down: the crop follows the window, not the first window's toolbar.
  expect(await fitDisplayWindow(other.page)).toEqual({ top: 95, height: VIEW_HEIGHT });
  expect(other.bounds.map(({ width, height }) => [width, height]))
    .toEqual([[VIEW_WIDTH, VIEW_HEIGHT + DISPLAY_TOOLBAR], [VIEW_WIDTH + 2, VIEW_HEIGHT + 95]]);
});

test("a window that will not take the size ends the session start instead of running with a wrong page area", async () => {
  const stuck = fakeWindow(80, 0, true);
  await expect(fitDisplayWindow(stuck.page)).rejects.toMatchObject({ code: "capture_failed" });
  expect(stuck.bounds).toHaveLength(3);
  expect(stuck.detached()).toBe(true);
});

test("a source that cannot be read any more stops by itself and says so once", async () => {
  const directory = await mkdtemp(path.join(tmpdir(), "vision-display-spec-"));
  try {
    const framebuffer = path.join(directory, "Xvfb_screen0");
    await writeFile(framebuffer, xwd(() => [9, 9, 9]));
    let frames = 0, ended = 0;
    // Rows 50..89 of a 60-row screen: every read comes back short.
    const stop = await castVisionDisplay({ name: ":0", framebuffer, env: {}, close: () => undefined },
      { top: 50, height: 40 }, () => { frames++; }, () => { ended++; });
    await expect.poll(() => ended, { timeout: 5000 }).toBe(1);
    stop();
    expect([frames, ended]).toEqual([0, 1]);
  } finally { await rm(directory, { recursive: true, force: true }); }
});

// A screen file of the given height with the marker colour on `rows` rows starting at `top`.
function markedScreen(height: number, top: number, rows: number): Buffer {
  const stride = WIDTH * 4, file = Buffer.alloc(OFFSET + height * stride);
  const fields: Record<number, number> = { 0: 100, 3: 24, 4: WIDTH, 5: height, 7: 0, 11: 32, 12: stride, 14: 0xff0000, 15: 0xff00, 16: 0xff, 19: 2 };
  for (const [index, value] of Object.entries(fields)) file.writeUInt32BE(value, Number(index) * 4);
  const row = Buffer.alloc(stride);
  for (let x = 0; x < WIDTH; x++) { row[x * 4] = 99; row[x * 4 + 1] = 200; row[x * 4 + 2] = 1; }
  for (let y = top; y < top + rows; y++) row.copy(file, OFFSET + y * stride);
  return file;
}

test("the page position is kept only from a full-height measurement, and the marker is always removed", async () => {
  const directory = await mkdtemp(path.join(tmpdir(), "vision-display-spec-"));
  try {
    const scripts: string[] = [];
    const page = { evaluate: async (script: string) => { scripts.push(script); } } as unknown as Page;
    const display = (name: string): VisionDisplay =>
      ({ name: ":0", framebuffer: path.join(directory, name), env: {}, close: () => undefined });
    // No screen file at all: the position the window size implies is used, and nothing is remembered.
    expect(await locateVisionViewport(display("missing"), page, { top: 91, height: VIEW_HEIGHT })).toEqual({ top: 91, height: VIEW_HEIGHT });
    expect(scripts.filter(script => script.includes("removeAttribute"))).toHaveLength(1);
    // A page caught half drawn (650 rows) is not kept either.
    await writeFile(path.join(directory, "partial"), markedScreen(900, 87, 650));
    expect(await locateVisionViewport(display("partial"), page)).toEqual({ top: DISPLAY_TOOLBAR, height: VIEW_HEIGHT });
    // A full page is measured where it really is, and that measurement serves every later session.
    await writeFile(path.join(directory, "full"), markedScreen(900, 90, VIEW_HEIGHT));
    expect(await locateVisionViewport(display("full"), page)).toEqual({ top: 90, height: VIEW_HEIGHT });
    expect(await locateVisionViewport(display("missing"), page, { top: 5, height: VIEW_HEIGHT })).toEqual({ top: 90, height: VIEW_HEIGHT });
    expect(scripts.filter(script => script.includes("removeAttribute"))).toHaveLength(3);
  } finally { await rm(directory, { recursive: true, force: true }); }
});

// Stand-ins for the X server: one reports a display number and stays, one exits at once, one never reports.
async function fakeServer(directory: string, body: string): Promise<string[]> {
  const script = path.join(directory, `server-${Math.random().toString(16).slice(2)}.cjs`);
  await writeFile(script, body);
  return [process.execPath, script];
}
const exists = (file: string) => access(file).then(() => true, () => false);

test("a display is opened with its own environment and directory, and closing it twice removes both once", async () => {
  const directory = await mkdtemp(path.join(tmpdir(), "vision-display-spec-"));
  try {
    const pidFile = path.join(directory, "pid").replaceAll("\\", "/");
    const command = await fakeServer(directory,
      `require("node:fs").writeFileSync(${JSON.stringify(pidFile)}, String(process.pid)); require("node:fs").writeSync(3, "42\\n"); setInterval(() => {}, 1000);`);
    const display = await openVisionDisplay({ KEPT: "yes", DROPPED: undefined, DISPLAY: ":old" }, 10_000, command);
    expect(display.name).toBe(":42");
    const home = path.dirname(display.framebuffer);
    expect(display.env).toEqual({ KEPT: "yes", DISPLAY: ":42", XDG_CONFIG_HOME: home, XDG_CACHE_HOME: home });
    expect(await exists(home)).toBe(true);
    const pid = Number(await (await open(pidFile, "r")).readFile({ encoding: "utf8" }).finally(() => undefined));
    expect(display.alive?.()).toBe(true);
    display.close(); display.close();
    expect(display.alive?.()).toBe(false);
    await expect.poll(() => exists(home), { timeout: 5000 }).toBe(false);
    await expect.poll(() => { try { process.kill(pid, 0); return true; } catch { return false; } }, { timeout: 5000 }).toBe(false);
  } finally { await rm(directory, { recursive: true, force: true }); }
});

test("a display server that exits or never answers fails the open and leaves no directory", async () => {
  const directory = await mkdtemp(path.join(tmpdir(), "vision-display-spec-"));
  const before = new Set((await import("node:fs")).readdirSync(tmpdir()).filter(name => name.startsWith("vision-display-") && !name.startsWith("vision-display-spec-")));
  try {
    await expect(openVisionDisplay({}, 10_000, await fakeServer(directory, "process.exit(1);"))).rejects.toThrow("display_exited");
    await expect(openVisionDisplay({}, 300, await fakeServer(directory, "setInterval(() => {}, 1000);"))).rejects.toThrow("display_timeout");
    await expect(openVisionDisplay({}, 10_000, await fakeServer(directory, `require("node:fs").writeSync(3, "x1\\n"); setInterval(() => {}, 1000);`)))
      .rejects.toThrow("display_number");
    await expect.poll(async () => (await import("node:fs")).readdirSync(tmpdir())
      .filter(name => name.startsWith("vision-display-") && !name.startsWith("vision-display-spec-") && !before.has(name)), { timeout: 5000 }).toEqual([]);
  } finally { await rm(directory, { recursive: true, force: true }); }
});

test("a cast ends when its display is gone, although the screen file can still be read", async () => {
  const directory = await mkdtemp(path.join(tmpdir(), "vision-display-spec-"));
  try {
    const framebuffer = path.join(directory, "Xvfb_screen0");
    await writeFile(framebuffer, xwd(() => [9, 9, 9]));
    let alive = true, frames = 0, ended = 0;
    const stop = await castVisionDisplay({ name: ":0", framebuffer, env: {}, close: () => undefined, alive: () => alive },
      { top: 10, height: 40 }, () => { frames++; }, () => { ended++; });
    await expect.poll(() => frames, { timeout: 5000 }).toBe(1);
    alive = false;
    await expect.poll(() => ended, { timeout: 5000 }).toBe(1);
    // Nothing is read after that, even when the file changes.
    await writeFile(framebuffer, xwd(() => [200, 9, 9]));
    await new Promise(resolve => setTimeout(resolve, 300));
    stop();
    expect([frames, ended]).toEqual([1, 1]);
  } finally { await rm(directory, { recursive: true, force: true }); }
});

test("only a window that has the session viewport is resized", async () => {
  const page = (size: unknown) => ({ evaluate: async () => { if (size === undefined) throw new Error("closed"); return size; } }) as unknown as Page;
  expect(await hasSessionViewport(page([VIEW_WIDTH, VIEW_HEIGHT]))).toBe(true);
  expect(await hasSessionViewport(page([600, 400]))).toBe(false);
  expect(await hasSessionViewport(page(undefined))).toBe(false);
});
