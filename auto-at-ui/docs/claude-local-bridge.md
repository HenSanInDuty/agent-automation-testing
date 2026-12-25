# Claude local bridge (`claude -p`)

Claude runs as the Vision provider `claude_cli` / `claude-opus-5-5` through the
same DOM-first local bridge protocol as Codex. No Anthropic API key is used: the
bridge container runs `claude -p` with the existing Claude Code login.
Decision record: [ADR-037](adr/037-claude-cli-bridge-engine.md).

## What is identical to Codex

- Spool, job/claim/response protocol, deadlines, fencing, consent snapshot and
  hashes; DOM-first observation; optional screenshot stage with separate consent.
- Task prompt `codex-dom-v11` and the response JSON schema (byte-identical), the
  local validator, target preflight, guards, oracle and scoring.

## What differs

- Engine: `claude -p` (Claude Code 2.1.328), `--effort low`, fixed argv
  (`claude_process.py`). Built-in tools, MCP servers, settings files, slash
  commands and session persistence are all disabled; the only tool is the
  `StructuredOutput` tool created by `--json-schema`. Any other tool, MCP server
  or model in the event stream fails the job (`bridge_tool_rejected` /
  `bridge_model_unavailable`).
- System prompt: `agents/prompts/claude_bridge.py` replaces Claude Code's coding
  agent prompt. The task prompt is unchanged.
- Draft generation stays on Codex; the Claude engine only answers Vision jobs.
- One bridge runs one engine. `codex-bridge` and `claude-bridge` share the bridge
  ID and spool, so run exactly one of them. Readiness carries the provider, and a
  bridge answers another provider's job with `bridge_model_unavailable`.

## Credentials

The container receives only an OAuth **access** token file, never the refresh
token, so it cannot rotate or log out the host login:

```powershell
uv run python scripts/export_claude_bridge_token.py $HOME/.auto-at/claude-bridge-secrets
```

The script refuses to replace a token it did not write itself (for example a
long-lived one from `claude setup-token`); add `--force` to replace it anyway.

The access token expires after a few hours (the script prints the remaining
time), and the copy stops working as soon as Claude Code on the host renews its
own token. An expired token surfaces as `bridge_login_required`. Usage counts
against the Claude subscription of that login.

Keeping it current by itself (Windows host, added 2026-12-03):

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File scripts\install_claude_bridge_token_sync.ps1
# remove: the same command with -Uninstall
```

This registers a scheduled task for the current user that runs
`export_claude_bridge_token.py --sync` every 5 minutes (and at logon) with the
project's `pythonw.exe`, so no window opens. Each pass copies the host's access
token only when it changed. The bridge reads the file for every job, so nothing
needs a restart. What it writes beside the token directory, never inside it:
`claude-bridge-secrets.sync.json` (a SHA-256 of the last token it wrote, the
last status) and `claude-bridge-secrets.sync.log` (one line whenever the status
changes, plus one per copy). Neither holds a token. A pass that cannot write
logs `write_failed` and the next pass tries again.

- The file is managed only while it is the one the script last wrote. A token
  put there by hand, for example a long-lived one from `claude setup-token`, is
  left alone (`manual_token_kept`). A file that already equals the host token, or
  that the bridge could not use anyway (empty, not text), is taken over.
  Running the script once with `--force` takes any file back under management;
  the installer says so when the first pass finds a file it will not touch.
- The host token is renewed only by Claude Code on the host, when it is used.
  After a long pause (overnight) the host token is expired, the task logs
  `host_token_expired` and the bridge answers `bridge_login_required` until
  Claude Code runs again on the host; the next pass then copies the new token.
  For unattended use, put a long-lived token from `claude setup-token` in the
  file instead.

The `claude-bridge` container has `restart: unless-stopped`, like the rest of the
stack: it comes back by itself after a Docker or WSL restart and after a crash.
`docker compose stop claude-bridge` (for example to switch to `codex-bridge`)
keeps it stopped across Docker restarts, but a later `docker compose ... --profile
claude up -d` starts it again: do not run that while `codex-bridge` is in use, the
two share one spool. Without a usable token file the bridge exits at start and
Docker starts it again with a growing delay (up to about a minute) until the file
is there. `codex-bridge` keeps `restart: "no"`.

## Start / switch

```powershell
$env:CLAUDE_BRIDGE_TOKEN_DIR = "$HOME/.auto-at/claude-bridge-secrets"
docker compose -f docker-compose.yml -f docker-compose.codex.yml --profile codex stop codex-bridge
docker compose -f docker-compose.yml -f docker-compose.codex.yml --profile claude build claude-bridge
docker compose -f docker-compose.yml -f docker-compose.codex.yml --profile claude up -d claude-bridge
```

Then in **Vision settings** select **Claude (claude -p, local bridge)**, accept
page-element transfer to Anthropic (and optionally screenshots), enable and save.
Switching provider clears consent. Rollback: stop `claude-bridge`, start
`codex-bridge`, select Codex again.

## Checklist analysis jobs

The Claude engine also serves a second job type: classifying the rows of an uploaded QA checklist
(`checklist-analysis-v7`, plan `plan/20261129-0856-checklist-upload`, phase 3). It is a separate,
text-only protocol under `<spool>/.checklist`, handled by `ChecklistBridgeService`
(`application/checklist_bridge.py`, `infrastructure/codex_bridge/checklist_*.py`). The Claude process,
isolation flags and token are those of the Vision jobs; only the system prompt
(`agents/prompts/checklist_analysis.py`), the schema and the output parser differ. The Vision job
bytes and argv do not change. The Codex engine never starts this service.

Requirements for the feature (the engine setting is read by the producers too):

- `claude-bridge` is running, and the image is rebuilt after this change
  (`docker compose ... --profile claude build claude-bridge`); `job-worker` is rebuilt too, it
  hosts the event consumer.
- `control-plane` and `job-worker` run with `CODEX_BRIDGE_ENGINE=claude` and
  `CODEX_BRIDGE_EXECUTABLE=/usr/local/bin/claude` (otherwise `bridge_engine_not_claude`).
- The tenant's Vision policy is enabled with provider `claude_cli` and page-element (DOM) transfer to
  `claude_cli` accepted: that consent is reused for checklist text. Each request must also send
  `accept_text_transfer: true`.

Since prompt v5 (ADR-049 addendum D20) a job's payload may hold a second part, `page`: an outline
of the checklist's target page (roles and names, at most 30 000 bytes, redacted like the cells).
The control plane reads it with one read-only Playwright run when planning is requested, under
the same consent; the bridge only passes it on to the prompt as a second untrusted block. It is
absent when `CHECKLIST_PAGE_GROUNDING=false`, when the request sends `read_page: false`, when the
target address is not in the project's allowed origins, or when the page was not read within
`CHECKLIST_PAGE_WAIT_SECONDS` (default 150). The job contract pins the prompt version, so
`control-plane`, `job-worker` and `claude-bridge` must be rebuilt together.

## Validation

- `tests/test_claude_bridge.py`: contracts, policy, argv, event validation,
  engine/provider binding, heartbeat identity (offline, no model call).
- Host probe (2026-11-19): real `claude -p` with the production schema returned a
  schema-valid `CodexOutput` through `ClaudeEventReader`.
