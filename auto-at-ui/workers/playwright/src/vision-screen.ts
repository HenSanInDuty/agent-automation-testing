import type { CDPSession, Page } from "@playwright/test";
import { VisionWorkerError } from "./vision-contract.js";
import { logVisionFailure, visionErrorType } from "./vision-observability.js";

// Read the rendered viewport without waiting for web fonts or altering the page.
export async function captureVisionScreen(page: Page, timeout: number, fastLossless = false): Promise<Buffer> {
  let client: CDPSession | undefined;
  let expired = false;
  let timer: ReturnType<typeof setTimeout> | undefined;
  const started = performance.now();
  let captureStage = "cdp_session";
  const capture = async () => {
    client = await page.context().newCDPSession(page);
    if (expired) { void client.detach().catch(() => undefined); throw new VisionWorkerError("capture_failed"); }
    captureStage = "screenshot";
    const frame = await client.send("Page.captureScreenshot", { format: "png", captureBeyondViewport: false,
      ...(fastLossless ? { optimizeForSpeed: true } : {}) });
    return Buffer.from(frame.data, "base64");
  };
  try {
    return await Promise.race([capture(), new Promise<never>((_, reject) => {
      timer = setTimeout(() => { expired = true; reject(new VisionWorkerError("capture_failed")); }, timeout);
    })]);
  } catch (error) {
    logVisionFailure("vision.capture.failed", {
      capture_stage: captureStage, error_type: expired ? "timeout" : visionErrorType(error),
      timeout_ms: Math.round(timeout), duration_ms: Math.round(performance.now() - started),
      page_closed: page.isClosed(), browser_connected: page.context().browser()?.isConnected() ?? false,
    });
    throw error;
  } finally {
    if (timer) clearTimeout(timer);
    void client?.detach().catch(() => undefined);
  }
}

// Live view: one JPEG of the viewport, then the next one this long after the previous finished (about 5 a second).
// Chromium's own screencast was tried first and dropped: it reads back every compositor frame, and on the one-CPU
// worker that slowed the page so much that its clock could not be stopped after an operation (ADR-048).
export const SCREEN_CAST_FRAME_MS = 200;
const SCREEN_CAST_FAILURES = 3;
// Push the rendered viewport as JPEG frames; a frame equal to the one before is not sent, so a still page is silent.
// `stop` is idempotent. `onEnd` runs once, also when the page closes by itself or cannot be captured any more.
export async function castVisionScreen(page: Page, onFrame: (jpeg: Buffer) => void, onEnd: () => void): Promise<() => void> {
  let client: CDPSession;
  try { client = await page.context().newCDPSession(page); } catch { throw new VisionWorkerError("capture_failed"); }
  let stopped = false, failures = 0;
  let last: Buffer | undefined;
  let timer: ReturnType<typeof setTimeout> | undefined;
  const stop = () => {
    if (stopped) return;
    stopped = true;
    if (timer) clearTimeout(timer);
    page.off("close", stop);
    void client.detach().catch(() => undefined);
    onEnd();
  };
  const capture = async () => {
    try {
      const frame = await client.send("Page.captureScreenshot",
        { format: "jpeg", quality: 70, captureBeyondViewport: false, optimizeForSpeed: true });
      if (stopped) return;
      failures = 0;
      const jpeg = Buffer.from(frame.data, "base64");
      if (!last?.equals(jpeg)) { last = jpeg; onFrame(jpeg); }
    } catch {
      if (stopped) return;
      if (++failures >= SCREEN_CAST_FAILURES) { stop(); return; }
    }
    timer = setTimeout(() => void capture(), SCREEN_CAST_FRAME_MS);
    timer.unref();
  };
  page.once("close", stop);
  void capture();
  return stop;
}
