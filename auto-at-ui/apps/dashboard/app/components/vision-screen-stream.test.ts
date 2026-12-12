import assert from "node:assert/strict";
import test from "node:test";
import { createScreenStreamParser, SCREEN_STREAM_MAX_BUFFER, screenStreamAnswer } from "./vision-screen-stream.ts";

const boundary = "auto-at-frame";
const encode = (text: string) => new TextEncoder().encode(text);
const join = (...parts: Uint8Array[]) => {
  const out = new Uint8Array(parts.reduce((sum, part) => sum + part.length, 0));
  let offset = 0;
  for (const part of parts) { out.set(part, offset); offset += part.length; }
  return out;
};
// Exactly what the worker writes: the opening boundary once, then header + image + boundary for every frame.
const opening = encode(`--${boundary}\r\n`);
const part = (body: Uint8Array) => join(encode(`Content-Type: image/jpeg\r\nContent-Length: ${body.length}\r\n\r\n`), body, encode(`\r\n--${boundary}\r\n`));

test("frames come out whole, in order, however the bytes are split", () => {
  // The second image contains CRLF CRLF and the boundary text: length, not content, decides where it ends.
  const first = new Uint8Array([255, 216, 1, 2, 3, 255, 217]);
  const second = join(new Uint8Array([255, 216]), encode(`\r\n\r\n--${boundary}\r\nContent-Length: 3\r\n\r\n`), new Uint8Array([255, 217]));
  const wire = join(opening, part(first), part(second));
  for (const step of [1, 2, 7, 64, wire.length]) {
    const parse = createScreenStreamParser(), frames: Uint8Array[] = [];
    for (let offset = 0; offset < wire.length; offset += step) frames.push(...parse(wire.slice(offset, offset + step)));
    assert.deepEqual(frames.map((frame) => Array.from(frame)), [Array.from(first), Array.from(second)], `chunk size ${step}`);
  }
});

test("a frame is returned as soon as its last byte arrives", () => {
  const parse = createScreenStreamParser();
  const body = new Uint8Array([9, 8, 7]);
  const head = join(opening, encode("Content-Type: image/jpeg\r\nContent-Length: 3\r\n\r\n"));
  assert.equal(parse(head).length, 0);
  assert.equal(parse(body.slice(0, 2)).length, 0);
  assert.deepEqual(parse(body.slice(2)).map((frame) => Array.from(frame)), [[9, 8, 7]]);
});

test("a part without a length or a runaway buffer stops the reader", () => {
  assert.throws(() => createScreenStreamParser()(join(opening, encode("Content-Type: image/jpeg\r\n\r\nabc"))), /no length/);
  assert.throws(() => createScreenStreamParser()(join(opening, encode(`Content-Length: ${SCREEN_STREAM_MAX_BUFFER + 1}\r\n\r\n`))), /too large/);
  assert.throws(() => createScreenStreamParser()(new Uint8Array(SCREEN_STREAM_MAX_BUFFER + 1)), /too large/);
});

test("the answer to a stream request decides between stream, wait, fallback and stop", () => {
  const multipart = `multipart/x-mixed-replace; boundary=${boundary}`;
  assert.equal(screenStreamAnswer(200, multipart, true), "frames");
  assert.equal(screenStreamAnswer(200, "Multipart/X-Mixed-Replace; boundary=x", true), "frames");
  assert.equal(screenStreamAnswer(200, multipart, false), "unsupported");
  assert.equal(screenStreamAnswer(200, "image/png", true), "unsupported");
  assert.equal(screenStreamAnswer(204, null, false), "waiting");
  assert.equal(screenStreamAnswer(401, null, false), "denied");
  assert.equal(screenStreamAnswer(403, null, false), "denied");
  for (const status of [404, 405, 501]) assert.equal(screenStreamAnswer(status, null, false), "unsupported");
  for (const status of [500, 502, 503]) assert.equal(screenStreamAnswer(status, null, false), "unavailable");
});

// QA edge cases for the reader.
test("header names are matched whatever their case and spacing", () => {
  for (const header of ["content-length: 3", "CONTENT-LENGTH: 3", "Content-length:3", "content-LENGTH:\t3"]) {
    const parse = createScreenStreamParser();
    const wire = join(opening, encode(`Content-Type: image/jpeg\r\n${header}\r\n\r\n`), new Uint8Array([1, 2, 3]), encode(`\r\n--${boundary}\r\n`));
    assert.deepEqual(parse(wire).map((frame) => Array.from(frame)), [[1, 2, 3]], header);
  }
});

test("a zero-byte frame is returned empty and does not swallow the next frame", () => {
  const parse = createScreenStreamParser();
  const frames = parse(join(opening, part(new Uint8Array(0)), part(new Uint8Array([7, 7]))));
  assert.deepEqual(frames.map((frame) => Array.from(frame)), [[], [7, 7]]);
});

test("many frames in one chunk all come out, and empty chunks change nothing", () => {
  const parse = createScreenStreamParser();
  assert.deepEqual(parse(new Uint8Array(0)), []);
  const bodies = [1, 2, 3, 4, 5].map((n) => new Uint8Array(n).fill(n));
  const frames = parse(join(opening, ...bodies.map(part)));
  assert.deepEqual(frames.map((frame) => Array.from(frame)), bodies.map((body) => Array.from(body)));
  assert.deepEqual(parse(new Uint8Array(0)), []);
  // an empty chunk in the middle of a frame
  const wire = join(part(new Uint8Array([9, 9, 9])));
  assert.deepEqual(parse(wire.slice(0, 48)), []);
  assert.deepEqual(parse(new Uint8Array(0)), []);
  assert.deepEqual(parse(wire.slice(48)).map((frame) => Array.from(frame)), [[9, 9, 9]]);
});

test("a header split inside the CRLF CRLF terminator still resolves", () => {
  const parse = createScreenStreamParser();
  const wire = join(opening, part(new Uint8Array([4, 5])));
  const cut = wire.length - 2 - 2 - `\r\n--${boundary}\r\n`.length - 2; // inside the blank line of the header
  const first = parse(wire.slice(0, cut + 1));
  const second = parse(wire.slice(cut + 1));
  assert.deepEqual([...first, ...second].map((frame) => Array.from(frame)), [[4, 5]]);
});

test("a frame exactly at the buffer limit is accepted when it arrives whole", () => {
  const parse = createScreenStreamParser();
  const head = encode(`Content-Length: ${SCREEN_STREAM_MAX_BUFFER - 64}\r\n\r\n`);
  const frames = parse(join(head, new Uint8Array(SCREEN_STREAM_MAX_BUFFER - 64)));
  assert.equal(frames.length, 1);
  assert.equal(frames[0].length, SCREEN_STREAM_MAX_BUFFER - 64);
});
