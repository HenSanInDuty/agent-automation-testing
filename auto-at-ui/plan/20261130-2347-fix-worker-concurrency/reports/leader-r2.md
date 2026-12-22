STATUS: PASS

r1 BLOCKING (gate blocked /preflight -> 503) is fixed:
- execute.ts:305-322: preflight no longer acquires/releases the gate; it only spawns `cli.js test --list`, no chromium.launch. server.ts has no WorkerBusyError/503 branch left.
- /execute gate intact: execute.ts:41, 363-373, 454 (releaseSlot, queueWaitMs, WorkerBusyError all still used). No unused import/variable.
- No dead code: PREFLIGHT_QUEUE_WAIT_MS removed.
- Evidence: npm --prefix workers/playwright run typecheck -> tsc --noEmit, clean.
