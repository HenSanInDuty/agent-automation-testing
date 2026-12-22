/**
 * Reader for the live screen stream (`multipart/x-mixed-replace`, one JPEG per part).
 * The worker writes `Content-Length` on every part, so a frame is cut by length and the boundary text is never searched for.
 */

export const SCREEN_STREAM_MAX_BUFFER = 8 * 1024 * 1024;

function headerEnd(bytes: Uint8Array): number {
  for (let index = 0; index + 3 < bytes.length; index++) {
    if (bytes[index] === 13 && bytes[index + 1] === 10 && bytes[index + 2] === 13 && bytes[index + 3] === 10) return index;
  }
  return -1;
}

/** Feed it the chunks in order; it returns the frames each chunk completes. Throws on a part without a length or on an oversized buffer. */
export function createScreenStreamParser(): (chunk: Uint8Array) => Uint8Array[] {
  let buffer = new Uint8Array(0);
  return (chunk) => {
    const merged = new Uint8Array(buffer.length + chunk.length);
    merged.set(buffer); merged.set(chunk, buffer.length);
    buffer = merged;
    const frames: Uint8Array[] = [];
    for (;;) {
      const head = headerEnd(buffer);
      if (head < 0) break;
      let text = "";
      for (let index = 0; index < head; index++) text += String.fromCharCode(buffer[index]);
      const length = /content-length:[ \t]*(\d+)/i.exec(text);
      if (!length) throw new Error("screen stream part has no length");
      const start = head + 4, size = Number(length[1]);
      if (size > SCREEN_STREAM_MAX_BUFFER) throw new Error("screen stream frame is too large");
      if (buffer.length < start + size) break;
      frames.push(buffer.slice(start, start + size));
      buffer = buffer.slice(start + size);
    }
    if (buffer.length > SCREEN_STREAM_MAX_BUFFER) throw new Error("screen stream buffer is too large");
    return frames;
  };
}

/** What the dashboard does with the answer to a stream request. */
export type ScreenStreamAnswer = "frames" | "waiting" | "denied" | "unsupported" | "unavailable";

export function screenStreamAnswer(status: number, contentType: string | null, hasBody: boolean): ScreenStreamAnswer {
  if (status === 204) return "waiting";
  if (status === 401 || status === 403) return "denied";
  // 404 is also what an older control plane answers; the one-second preview then decides whether access is gone.
  if (status === 404 || status === 405 || status === 501) return "unsupported";
  if (status !== 200) return "unavailable";
  return hasBody && (contentType ?? "").toLowerCase().startsWith("multipart/x-mixed-replace") ? "frames" : "unsupported";
}
