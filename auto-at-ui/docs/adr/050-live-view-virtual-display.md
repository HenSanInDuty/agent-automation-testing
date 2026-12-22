# ADR 050: Live view from a virtual display (headed browser on Xvfb)

Status: accepted (built 2026-12-12 after the user chose this direction; live on mongchiton.vn 10/10 with a viewer;
code review and in-container QA both PASS WITH NOTES on 2026-12-13, notes addressed; the user made it the default
and accepted the `sharp` dependency on 2026-12-13)

## Context

The live view (2026-12-12) streams JPEG frames of the session's page to the dashboard. Every way of getting those
frames out of Chromium costs the page something: the screencast reads back every compositor frame, and the paced
`Page.captureScreenshot` loop still runs a capture in the page's renderer about five times a second. On the worker's
software rendering this competes with the page itself. With one CPU a viewer made the frozen page clock (ADR-048)
miss its stop and sessions ended `initial_capture_failed`; two CPUs and a five-frames-a-second cap hide this but do
not remove it, and five frames a second is not smooth.

## Decision

With `VISION_LIVE_DISPLAY=xvfb` the worker gives each session its own virtual display and runs Chromium headed on it;
the live view is read from the display, not from Chromium.

- `openVisionDisplay` starts one `Xvfb` per session (`-displayfd`, 1400x1800x24, `-nolisten tcp`, `-fbdir` in a
  per-session temp directory) and removes it when the browser disconnects or the open fails. There is no window
  manager, no VNC server and no input path: nothing can send a key or a click to the display.
- Chromium is launched with `headless: false` and the display's `env`: the worker's environment (handed in by
  `server.ts`, the only place that reads it) plus `DISPLAY` and `XDG_CONFIG_HOME`/`XDG_CACHE_HOME` set to the same
  temp directory (the container root is read-only; without them the crash handler aborts the launch). This is the
  same environment a headless launch inherits.
- `castVisionDisplay` reads the page's rows from the framebuffer file about fifteen times a second, skips a read that
  equals the one before, and encodes the rest as JPEG with `sharp`. The frames go through the existing stream
  (`watchScreen`, the control-plane relay, the dashboard canvas): authorization, viewer limit, connection lifetime,
  frame size limit and fallback are unchanged. The loop runs only while someone watches.
- The page area must be exactly the session viewport. Playwright sizes a headed window from a fixed guess of the
  toolbar height, which on this image draws the page as 1288x718 while it is laid out for 1280x720. A screenshot of
  that size was refused by the image stage (`CodexImage.validate` compares it with the observation's viewport) and
  the session ended `bridge_stale_result`. `fitDisplayWindow` therefore sets the window bounds, checks one screenshot
  and corrects the bounds up to three times; it runs for the first page and for a popup window. If the size cannot be
  reached the open fails with `capture_failed` rather than running with a wrong page area. It returns where the page
  then is (the window height minus the viewport height), and a popup's own value is kept per page, because a popup
  window can have another toolbar height.
- The screen is taller than the window needs: the X pointer rests at the screen centre and nothing moves it, so a
  900-row screen left it over the middle of the page (a hover the headless browser never has, and a stray cursor in
  the view). At 1800 rows the centre is below the window.
- `locateVisionViewport` finds where the first page starts on the display by painting a marker colour once per
  worker process; the stream crops to those rows. Only a full-height measurement is remembered; otherwise the
  position `fitDisplayWindow` returned is used and nothing is cached.
- A display source that fails three reads in a row, or whose display is closed or whose X server has exited, ends
  the stream for its viewers, who reconnect or fall back. The second condition is needed because the framebuffer
  file stays readable, with its last picture, after the X server dies. The three-failures rule now also ends the
  headless capture loop's stream (before, the last frame was repeated until the connection expired).
- A popup is resized only when it has the session viewport (`hasSessionViewport`). A popup opened with its own size
  (`window.open(url, name, "width=600,height=400")`) is not given that viewport by Playwright in either mode; it is
  left as opened, as in headless mode, and the live view then shows the display region of the first window.
- `close` sends SIGTERM and, two seconds later, SIGKILL if the X server is still there.

`docker-compose.yml` sets the variable to `xvfb` unless the environment says otherwise; `VISION_LIVE_DISPLAY=headless`
(any value but `xvfb`) gives headless Chromium and the paced capture loop, and so does a worker started without
the variable, which is how the specs run on a host without an X server.

## Why not VNC/noVNC

The option was first described as "headed browser, view over VNC". A VNC server plus a WebSocket proxy would need a
new authenticated path through the worker, the control plane and the dashboard proxy, and VNC carries input by
design, so view-only would rest on server configuration. Reading the framebuffer reuses the stream that is already
authorized and tested, and has no input channel at all. The cost is that frames are JPEG stills, not a video codec.

## Measurements (2026-12-12 and 2026-12-13, mongchiton.vn, read-only tasks)

Worker with two CPUs:

- Ten suite tasks with a viewer, three runs on successive builds (after the window fix, after the pointer fix, after
  the review fixes): 10/10 as expected each time (8 `achieved`, 2 `not_achieved` for the two absent-feature tasks),
  16-62 s each, 4-12 frames a second at peak (frames are sent only when the display changes), one or two
  `vision.clock.stop_retried` per run, no `freeze_failed`.
- Without a viewer on the pointer-fix build: 3/3.
- Before the window fix: 6/8 with a viewer; both failures were the image-stage size mismatch above.
- One wrong verdict in between: a `home-hero-slogan` session ended `not_achieved` because the screenshot the model
  got showed the hero image part-way through its entrance animation (the page clock had stopped there). The same
  half-drawn state is visible in headless recordings, so this is probably not specific to the display, but that was
  not proven; the task passed its next seven runs.
- No leftover `Xvfb` or temp directory after the sessions; worker memory about 285 MiB anonymous when idle.

In-container QA with a real headed browser (2026-12-13, pages built for the test): a display frame matches
`Page.captureScreenshot` of the same page (same size, corners and last row/column within 2/255, no row offset);
tab popups and sized popups sit where `fitDisplayWindow` says; three concurrent displays never show each other's
pixels; close, `kill -9` of the browser and fifteen open/close cycles leave no process, directory or socket; no
element is hovered and no cursor is drawn; no TCP listener; an animated page gives 11 frames a second, a still page
none after the first. QA's one finding, a cast that kept running after the X server or browser was killed, is the
`alive` check above; rerun on the fixed build, the cast ends about 100 ms after either is killed.

Worker limited to one CPU (`docker update --cpus 1`, six sessions with a viewer): 5/6. Five of the six needed
`stop_retried` (five to seven failed clock checks each), and one click ended `settle_timeout`, which turned an
`achieved` task into `not_achieved`. The display removes the capture cost, but headed software rendering alone
fills one CPU: **the worker still needs two CPUs in this mode.**

## Consequences and open points

- New worker dependency `sharp` (prebuilt binaries; `pnpm-lock.yaml` changed, and the dashboard image build reads
  that lockfile).
- Headed Chromium is a different rendering path from headless: fonts, scrollbars (hidden by flag) and focus can
  differ. The ten-task suite is the only comparison so far; evidence screenshots still come from
  `Page.captureScreenshot`, not from the display.
- A popup is a second window on the same display, drawn over the first; closing it shows the first again (checked
  in the container). The live view of a popup session has not been looked at through the dashboard.
- The last build (the `alive` check and the popup rule) could not be checked on mongchiton.vn at first: downloads
  from that site inside the engine's containers had dropped to about 36 KB/s (2 MB/s from the host) and three of four
  sessions gave wrong verdicts for that reason. After the engine was restarted the speed was normal again, and the
  suite on that build with the compose default gave 9 of 10 with a viewer. The tenth, `home-missing-shop`, ended
  `unavailable` (`state_mismatch`): the agent scrolled to the part of the home page with two self-running carousels
  and the page did not stay still for 800 ms within 10 s, with the clock running and after it was stopped. Three
  more runs of that task ended correctly with the same scroll. The display was not the cause: a headless browser
  shows the same thing, a ring that rotates for ever on the selected character card and sweeps over a corner of the
  next card, which flipped that card's corner hit probe on every sample. ADR-042 rule C now treats such a corner as
  unchanged; after it the task ended correctly four times and the suite gave 10 of 10 with a viewer.
- The worker specs run headless on the host; headed mode is covered by unit tests with a fake window, framebuffer and
  X server (`vision-display.spec.ts`, and one session-level case in `vision-operations.spec.ts`) and by the live
  runs, not by a browser test in CI.
- Several viewers (2026-12-13, one mongchiton.vn session, five viewers started together): four received the same
  35 frames, the fifth was refused for the whole session, and the session ended with the right verdict.
- `-ac` turns off X access control on the per-session display. Any process in the worker container running as the
  same user could already read the browser's memory and temp directory, so this adds little; per-session xauth
  would be the stricter form and is not done.
- The crop always starts at the left edge of the screen: a window border is corrected in size by `fitDisplayWindow`
  but would shift the picture. The pinned image has no border (no window manager).
