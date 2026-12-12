import { spawn } from "node:child_process";
import { mkdtemp, open, rm } from "node:fs/promises";
import { tmpdir } from "node:os";
import path from "node:path";
import type { Page } from "@playwright/test";
import { VisionWorkerError } from "./vision-contract.js";

// The screen is larger than the 1280x720 viewport: without a window manager the browser window keeps its toolbar,
// so the page sits below it (measured at open, see `locateVisionViewport`).
// The X pointer starts at the centre of the screen and nothing ever moves it (Playwright's mouse is synthetic). The
// screen is tall enough that this centre is below the browser window, so the page gets no hover from it.
export const DISPLAY_WIDTH = 1400, DISPLAY_HEIGHT = 1800;
// `env` is the environment for the browser: the caller's, plus this display and a writable directory for the
// browser's config and cache (the worker's root filesystem is read-only; without it Chromium's crash handler aborts
// the launch).
// `alive` turns false once the display was closed or its X server is gone; the framebuffer file can still be read
// then, so readers must ask.
export type VisionDisplay = { name: string; framebuffer: string; env: Record<string, string>; close: () => void;
  alive?: () => boolean };
export type VisionDisplayFactory = () => Promise<VisionDisplay>;

// One private X display (Xvfb) per session. A headed browser draws on it, so a live view can read finished pixels
// from the display's framebuffer file instead of asking Chromium for a screenshot. The display has no TCP listener
// and nothing here sends input to it. `-displayfd` lets Xvfb pick a free number and report it once it is ready.
// `baseEnv` comes from the entry point (the only place that reads the process environment). `command` is the X server
// to start; tests pass a stand-in.
export async function openVisionDisplay(baseEnv: Record<string, string | undefined> = {}, timeoutMs = 5000,
  command: string[] = ["Xvfb"]): Promise<VisionDisplay> {
  const directory = await mkdtemp(path.join(tmpdir(), "vision-display-"));
  const child = spawn(command[0], [...command.slice(1), "-displayfd", "3", "-screen", "0",
    `${DISPLAY_WIDTH}x${DISPLAY_HEIGHT}x24`, "-nolisten", "tcp", "-fbdir", directory, "-ac"],
  { stdio: ["ignore", "ignore", "ignore", "pipe"] });
  let closed = false, exited = false;
  child.once("exit", () => { exited = true; });
  child.once("error", () => { exited = true; });
  const close = () => {
    if (closed) return;
    closed = true;
    child.kill("SIGTERM");
    // An X server that ignores the request must not outlive its session.
    setTimeout(() => { if (!exited) child.kill("SIGKILL"); }, 2000).unref();
    void rm(directory, { recursive: true, force: true }).catch(() => undefined);
  };
  try {
    const number = await new Promise<string>((resolve, reject) => {
      const timer = setTimeout(() => reject(new Error("display_timeout")), timeoutMs);
      let text = "";
      child.stdio[3]?.on("data", (chunk) => {
        text += String(chunk);
        if (text.includes("\n")) { clearTimeout(timer); resolve(text.trim()); }
      });
      child.once("error", (error) => { clearTimeout(timer); reject(error); });
      child.once("exit", () => { clearTimeout(timer); reject(new Error("display_exited")); });
    });
    if (!/^\d+$/.test(number)) throw new Error("display_number");
    const env = Object.fromEntries(Object.entries(baseEnv).filter((entry): entry is [string, string] => entry[1] !== undefined));
    return { name: `:${number}`, framebuffer: path.join(directory, "Xvfb_screen0"), close, alive: () => !closed && !exited,
      env: { ...env, DISPLAY: `:${number}`, XDG_CONFIG_HOME: directory, XDG_CACHE_HOME: directory } };
  } catch (error) { close(); throw error; }
}

// Xvfb's `-fbdir` file is an XWD dump: a big-endian header, a colour map, then the pixels (32 bits, B G R x).
export type XwdLayout = { offset: number; width: number; height: number; stride: number };
export function readXwdLayout(head: Buffer): XwdLayout {
  const field = (index: number) => head.readUInt32BE(index * 4);
  if (head.length < 80 || field(11) !== 32 || field(7) !== 0 || field(14) !== 0xff0000 || field(16) !== 0xff) {
    throw new VisionWorkerError("capture_failed");
  }
  return { offset: field(0) + field(19) * 12, width: field(4), height: field(5), stride: field(12) };
}
async function readXwdHead(file: Awaited<ReturnType<typeof open>>): Promise<XwdLayout> {
  const head = Buffer.alloc(80);
  await file.read(head, 0, head.length, 0);
  return readXwdLayout(head);
}

// Where the page is on the display: its left edge is the screen's, its top is below the browser toolbar.
export type DisplayView = { top: number; height: number };
export const VIEW_WIDTH = 1280, VIEW_HEIGHT = 720;
export const DISPLAY_TOOLBAR = 87;
const MARKER = [1, 200, 99] as const;
// Rows of the column at `x` that hold the marker colour, as the first row and the number of rows after it.
export function markerRows(pixels: Buffer, layout: XwdLayout, x: number): DisplayView | undefined {
  const is = (y: number) => {
    const at = layout.offset + y * layout.stride + x * 4;
    return pixels[at] === MARKER[2] && pixels[at + 1] === MARKER[1] && pixels[at + 2] === MARKER[0];
  };
  let top = 0;
  while (top < layout.height && !is(top)) top++;
  if (top >= layout.height) return undefined;
  let bottom = top;
  while (bottom < layout.height && is(bottom)) bottom++;
  return { top, height: Math.min(VIEW_HEIGHT, bottom - top) };
}
// Measured once per worker: the blank first page is painted in one colour and found on the display. The colour is
// removed again before the session's first state is read. The same browser build puts every window the same way.
// Only a full-height measurement is kept: a page caught half drawn would otherwise crop every later session.
// `fitted` is where the window size says the page is (see `fitDisplayWindow`); it is used when nothing is measured.
let measured: DisplayView | undefined;
export async function locateVisionViewport(display: VisionDisplay, page: Page,
  fitted: DisplayView = { top: DISPLAY_TOOLBAR, height: VIEW_HEIGHT }): Promise<DisplayView> {
  if (measured) return measured;
  const fallback = fitted;
  try {
    await page.evaluate(`document.documentElement.style.background = "rgb(${MARKER.join(",")})"`);
    const file = await open(display.framebuffer, "r");
    try {
      const layout = await readXwdHead(file);
      const pixels = Buffer.alloc(layout.offset + layout.height * layout.stride);
      for (let attempt = 0; attempt < 15; attempt++) {
        await file.read(pixels, 0, pixels.length, 0);
        const view = markerRows(pixels, layout, VIEW_WIDTH / 2);
        if (view?.height === VIEW_HEIGHT) { measured = view; break; }
        await new Promise(resolve => setTimeout(resolve, 100));
      }
    } finally { await file.close(); }
  } catch { /* the fallback is the value measured for the pinned browser build */ }
  finally {
    await page.evaluate("document.documentElement.removeAttribute('style')").catch(() => undefined);
  }
  return measured ?? fallback;
}

// Live view from the display: read the page's rows of the framebuffer about 15 times a second and send a JPEG only
// when they differ from the rows read before. Nothing is asked of the browser, so the page is not slowed down.
export const DISPLAY_FRAME_MS = 66;
export async function castVisionDisplay(display: VisionDisplay, view: DisplayView, onFrame: (jpeg: Buffer) => void,
  onEnd: () => void): Promise<() => void> {
  let file: Awaited<ReturnType<typeof open>>, layout: XwdLayout;
  const { default: sharp } = await import("sharp");
  try {
    file = await open(display.framebuffer, "r");
    try { layout = await readXwdHead(file); } catch (error) { await file.close(); throw error; }
  } catch { throw new VisionWorkerError("capture_failed"); }
  const length = view.height * layout.stride, position = layout.offset + view.top * layout.stride;
  let current = Buffer.allocUnsafe(length), previous = Buffer.alloc(0);
  let stopped = false, failures = 0;
  let timer: ReturnType<typeof setTimeout> | undefined;
  const stop = () => {
    if (stopped) return;
    stopped = true;
    if (timer) clearTimeout(timer);
    void file.close().catch(() => undefined);
    onEnd();
  };
  const capture = async () => {
    // A dead display leaves a readable file with its last picture: stop instead of watching it for ever.
    if (display.alive?.() === false) { stop(); return; }
    try {
      const { bytesRead } = await file.read(current, 0, length, position);
      if (stopped) return;
      if (bytesRead !== length) throw new Error("short_read");
      if (!current.equals(previous)) {
        const jpeg = await sharp(current, { raw: { width: layout.stride / 4, height: view.height, channels: 4 } })
          .extract({ left: 0, top: 0, width: Math.min(VIEW_WIDTH, layout.width), height: view.height })
          .removeAlpha().recomb([[0, 0, 1], [0, 1, 0], [1, 0, 0]]).jpeg({ quality: 70 }).toBuffer();
        if (stopped) return;
        [previous, current] = [current, previous.length === length ? previous : Buffer.allocUnsafe(length)];
        onFrame(jpeg);
      }
      failures = 0;
    } catch {
      if (stopped) return;
      if (++failures >= 3) { stop(); return; }
    }
    timer = setTimeout(() => void capture(), DISPLAY_FRAME_MS);
    timer.unref();
  };
  void capture();
  return stop;
}

// Headed windows have a toolbar. Playwright sizes the window from a fixed guess of its height, which is two rows
// short here, so the page would be laid out for 1280x720 but drawn (and screenshotted) as 1288x718. The window is
// set to the measured size and checked with one screenshot; the check corrects the size if the guess is wrong.
// Returns where the page then is on the display: the window is at the top of the screen and the page is the part of
// it below the toolbar, so a popup window with another toolbar height gets its own crop.
export function displayLaunchArgs(): string[] {
  return ["--hide-scrollbars", "--window-position=0,0", `--window-size=${VIEW_WIDTH},${VIEW_HEIGHT + DISPLAY_TOOLBAR}`];
}
export async function fitDisplayWindow(page: Page): Promise<DisplayView> {
  const client = await page.context().newCDPSession(page);
  try {
    const { windowId } = await client.send("Browser.getWindowForTarget");
    let width = VIEW_WIDTH, height = VIEW_HEIGHT + DISPLAY_TOOLBAR;
    for (let attempt = 0; attempt < 3; attempt++) {
      await client.send("Browser.setWindowBounds", { windowId, bounds: { left: 0, top: 0, width, height } });
      await new Promise(resolve => setTimeout(resolve, 100));
      const shot = Buffer.from((await client.send("Page.captureScreenshot",
        { format: "png", captureBeyondViewport: false, optimizeForSpeed: true })).data, "base64");
      const drawn = { width: shot.readUInt32BE(16), height: shot.readUInt32BE(20) };
      if (drawn.width === VIEW_WIDTH && drawn.height === VIEW_HEIGHT) return { top: Math.max(0, height - VIEW_HEIGHT), height: VIEW_HEIGHT };
      width += VIEW_WIDTH - drawn.width; height += VIEW_HEIGHT - drawn.height;
    }
    throw new VisionWorkerError("capture_failed");
  } finally { await client.detach().catch(() => undefined); }
}

// A popup opened with its own size (`window.open(url, name, "width=600,height=400")`) is not given the session
// viewport by Playwright, headless or headed. Such a window is left as the page asked for, as in headless mode.
export async function hasSessionViewport(page: Page): Promise<boolean> {
  try {
    const size = await page.evaluate("[innerWidth, innerHeight]") as number[];
    return size[0] === VIEW_WIDTH && size[1] === VIEW_HEIGHT;
  } catch { return false; }
}
