"""Copy only the current Claude Code OAuth access token for the local claude-bridge.

The refresh token never leaves the host credential file, so the container cannot
rotate the user's login. The bridge reads the file for every job, so a new token
needs no restart. Nothing is printed or logged except times and states.

    uv run python scripts/export_claude_bridge_token.py [--force] <private-directory>

        Copy the host's current access token now. From then on the file is managed:
        --sync keeps it in step with the host login. A token this script did not
        write (for example a long-lived one from `claude setup-token`) is replaced
        only with --force.

    python scripts/export_claude_bridge_token.py --sync <private-directory>

        One quiet pass, for the scheduled task of
        scripts/install_claude_bridge_token_sync.ps1. Copies the host's token when it
        changed, but only while the file is still the one this script last wrote: a
        token put there by hand is left alone. Prints nothing; appends one line to
        <private-directory>.sync.log whenever the status changes and for every copy.

The host token is renewed only by Claude Code on the host, when it is used, and the
copy stops working as soon as the host renews it. While the host token is expired,
--sync waits; a long-lived token from `claude setup-token` avoids that gap.
"""

import hashlib
import json
import math
import os
import sys
import time
from pathlib import Path

TOKEN_NAME = "claude-oauth-token"
# --sync exit code 0: the bridge file is as it should be.
SETTLED = frozenset({"current", "updated", "manual_token_kept"})
# The bridge accepts a printable value shorter than this (claude_process.read_token).
MAX_TOKEN_CHARS = 4096


def host_credentials() -> Path:
    return Path.home() / ".claude" / ".credentials.json"


def usable(token: object) -> bool:
    """A value the bridge would accept as a token."""
    return isinstance(token, str) and 0 < len(token) < MAX_TOKEN_CHARS and token.isprintable()


def read_host_token(source: Path, now: float) -> tuple[str | None, str, float]:
    """(token, status, hours left). The token is None unless the host login is usable."""
    try:
        oauth = json.loads(source.read_text(encoding="utf-8"))["claudeAiOauth"]
        token, expires_at = oauth["accessToken"], float(oauth["expiresAt"])
    except (OSError, ValueError, KeyError, TypeError):
        return None, "host_credentials_unreadable", 0.0
    token = token.strip() if isinstance(token, str) else token
    if not usable(token) or not math.isfinite(expires_at):
        return None, "host_credentials_unreadable", 0.0
    hours = (expires_at / 1000 - now) / 3600
    if hours <= 0:
        return None, "host_token_expired", hours
    return token, "ok", hours


def read_bridge_token(target: Path) -> str | None:
    """The token in the bridge file, or None when there is none the bridge could use."""
    try:
        text = target.read_text(encoding="utf-8").strip()
    except (OSError, ValueError):
        return None
    return text if usable(text) else None


def state_path(target_dir: Path) -> Path:
    """Outside the token directory: the container mounts that directory and needs nothing else."""
    return target_dir.parent / f"{target_dir.name}.sync.json"


def log_path(target_dir: Path) -> Path:
    return target_dir.parent / f"{target_dir.name}.sync.log"


def _digest(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _replace(path: Path, text: str) -> None:
    """Write beside the target under a name of this process only, then swap it in."""
    temporary = path.with_name(f"{path.name}.{os.getpid()}.tmp")
    try:
        temporary.write_text(text, encoding="utf-8")
        os.replace(temporary, path)  # the directory is bind-mounted, so replacement is visible
    finally:
        temporary.unlink(missing_ok=True)


def _read_state(path: Path) -> dict[str, object]:
    try:
        state = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return state if isinstance(state, dict) else {}


def _stamp(now: float) -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%S%z", time.localtime(now))


def _log(target_dir: Path, line: str) -> None:
    try:
        with log_path(target_dir).open("a", encoding="utf-8") as log:
            log.write(line + "\n")
    except OSError:
        pass  # a log that cannot be written must not stop the copy


def export(source: Path, target_dir: Path, now: float, *, force: bool = False) -> tuple[int, str]:
    """Copy the host token now and remember it as managed."""
    token, status, hours = read_host_token(source, now)
    if token is None:
        if status == "host_token_expired":
            return 1, "access token expired; run any `claude` command to refresh, then retry"
        return 1, f"cannot read {source}"
    target = target_dir / TOKEN_NAME
    state = _read_state(state_path(target_dir))
    current = read_bridge_token(target)
    if (not force and current is not None and current != token
            and _digest(current) != state.get("sha256")):
        return 1, (
            f"{TOKEN_NAME} holds a token this script did not write (for example from "
            "`claude setup-token`); rerun with --force to replace it with the host's token"
        )
    target_dir.mkdir(parents=True, exist_ok=True)
    state.update(sha256=_digest(token), status="updated", checked_at=_stamp(now))
    _replace(state_path(target_dir), json.dumps(state))
    _replace(target, token)
    return 0, f"wrote {TOKEN_NAME}; access token expires in {hours:.1f} h"


def sync(source: Path, target_dir: Path, now: float) -> str:
    """One pass of --sync. Returns the status; logs it when it differs from the last pass."""
    states = state_path(target_dir)
    state = _read_state(states)
    before = state.get("status")
    token, status, hours = read_host_token(source, now)
    detail = ""
    if token is not None:
        target = target_dir / TOKEN_NAME
        current = read_bridge_token(target)
        if current == token:
            status = "current"
            state["sha256"] = _digest(token)  # a file equal to the host token is safe to adopt
        elif current is not None and _digest(current) != state.get("sha256"):
            status = "manual_token_kept"
        else:
            # The new hash is stored first: a crash between the two writes leaves a file that
            # equals the host token, which the next pass adopts.
            state["sha256"] = _digest(token)
            try:
                target_dir.mkdir(parents=True, exist_ok=True)
                _replace(states, json.dumps({**state, "status": before, "checked_at": _stamp(now)}))
                _replace(target, token)
                status = "updated"
            except OSError as error:
                status, detail = "write_failed", f" error={type(error).__name__}"
        if status != "write_failed":
            detail = f" expires_in_h={hours:.1f}"
    state.update(status=status, checked_at=_stamp(now))
    try:
        _replace(states, json.dumps(state))
    except OSError as error:
        status, detail = "write_failed", f" error={type(error).__name__}"
    if status in {"updated", "write_failed"} or status != before:
        _log(target_dir, f"{_stamp(now)} {status}{detail}")
    return status


def main(argv: list[str]) -> int:
    args = argv[1:]
    syncing, force = "--sync" in args, "--force" in args
    args = [arg for arg in args if arg not in {"--sync", "--force"}]
    if len(args) != 1 or (syncing and force):
        print(__doc__)
        return 2
    target_dir = Path(args[0]).expanduser().resolve()
    if syncing:
        try:
            return 0 if sync(host_credentials(), target_dir, time.time()) in SETTLED else 1
        except Exception as error:  # pythonw shows nothing: leave a trace, never the token
            _log(target_dir, f"{_stamp(time.time())} error error={type(error).__name__}")
            return 1
    code, message = export(host_credentials(), target_dir, time.time(), force=force)
    print(message)
    return code


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
