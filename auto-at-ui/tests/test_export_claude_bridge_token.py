"""scripts/export_claude_bridge_token.py: the manual copy and the scheduled --sync pass."""

import importlib.util
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
_spec = importlib.util.spec_from_file_location(
    "export_claude_bridge_token", ROOT / "scripts" / "export_claude_bridge_token.py"
)
assert _spec is not None and _spec.loader is not None
script = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(script)

NOW = 1_800_000_000.0
TOKEN_A = "sk-ant-oat01-" + "a" * 95
TOKEN_B = "sk-ant-oat01-" + "b" * 95
MANUAL = "sk-ant-oat01-" + "m" * 95


def host(tmp_path: Path, token: str = TOKEN_A, hours: float = 8.0) -> Path:
    source = tmp_path / "host" / ".credentials.json"
    source.parent.mkdir(parents=True, exist_ok=True)
    expires_at = (NOW + hours * 3600) * 1000
    oauth = {"accessToken": token, "refreshToken": "never-copied", "expiresAt": expires_at}
    source.write_text(json.dumps({"claudeAiOauth": oauth}), encoding="utf-8")
    return source


def secrets(tmp_path: Path) -> Path:
    return tmp_path / "home" / "claude-bridge-secrets"


def token_file(target_dir: Path) -> Path:
    return target_dir / script.TOKEN_NAME


def no_secret_outside_the_token_file(tmp_path: Path) -> None:
    """The state and the log sit beside the token directory and hold no token of any kind."""
    for path in (tmp_path / "home").iterdir():
        if path.is_file():
            text = path.read_text(encoding="utf-8")
            assert "sk-ant" not in text and "never-copied" not in text, path.name


def test_first_pass_writes_the_token_and_keeps_the_state_outside_the_mounted_dir(tmp_path):
    target = secrets(tmp_path)
    assert script.sync(host(tmp_path), target, NOW) == "updated"
    assert token_file(target).read_text(encoding="utf-8") == TOKEN_A
    assert sorted(path.name for path in target.iterdir()) == [script.TOKEN_NAME]
    assert script.state_path(target).exists() and script.log_path(target).exists()
    assert "refreshToken" not in token_file(target).read_text(encoding="utf-8")
    no_secret_outside_the_token_file(tmp_path)


def test_a_pass_with_nothing_new_writes_nothing_and_logs_nothing(tmp_path):
    target, source = secrets(tmp_path), host(tmp_path)
    script.sync(source, target, NOW)
    log_before = script.log_path(target).read_text(encoding="utf-8")
    assert script.sync(source, target, NOW + 300) == "current"
    assert script.sync(source, target, NOW + 600) == "current"
    assert token_file(target).read_text(encoding="utf-8") == TOKEN_A
    lines = script.log_path(target).read_text(encoding="utf-8").splitlines()
    assert lines[: len(log_before.splitlines())] == log_before.splitlines()
    assert [line.split()[1] for line in lines] == ["updated", "current"]


def test_a_renewed_host_token_replaces_the_managed_copy(tmp_path):
    target = secrets(tmp_path)
    script.sync(host(tmp_path, TOKEN_A), target, NOW)
    assert script.sync(host(tmp_path, TOKEN_B), target, NOW + 300) == "updated"
    assert token_file(target).read_text(encoding="utf-8") == TOKEN_B
    no_secret_outside_the_token_file(tmp_path)


def test_a_token_put_there_by_hand_is_kept(tmp_path):
    target = secrets(tmp_path)
    script.sync(host(tmp_path, TOKEN_A), target, NOW)
    token_file(target).write_text(MANUAL, encoding="utf-8")  # for example from `claude setup-token`
    assert script.sync(host(tmp_path, TOKEN_B), target, NOW + 300) == "manual_token_kept"
    assert token_file(target).read_text(encoding="utf-8") == MANUAL


def test_a_file_from_before_the_sync_existed_is_treated_as_placed_by_hand(tmp_path):
    target = secrets(tmp_path)
    target.mkdir(parents=True)
    token_file(target).write_text(MANUAL, encoding="utf-8")
    assert script.sync(host(tmp_path), target, NOW) == "manual_token_kept"
    assert token_file(target).read_text(encoding="utf-8") == MANUAL


def test_the_manual_export_keeps_a_token_placed_by_hand_unless_forced(tmp_path):
    target = secrets(tmp_path)
    target.mkdir(parents=True)
    token_file(target).write_text(MANUAL, encoding="utf-8")
    code, message = script.export(host(tmp_path, TOKEN_A), target, NOW)
    assert code == 1 and "--force" in message and MANUAL not in message
    assert token_file(target).read_text(encoding="utf-8") == MANUAL


def test_the_manual_export_with_force_takes_the_file_back_under_management(tmp_path):
    target = secrets(tmp_path)
    target.mkdir(parents=True)
    token_file(target).write_text(MANUAL, encoding="utf-8")
    code, message = script.export(host(tmp_path, TOKEN_A), target, NOW, force=True)
    assert code == 0 and message.startswith(f"wrote {script.TOKEN_NAME}; access token expires in")
    assert TOKEN_A not in message
    assert script.sync(host(tmp_path, TOKEN_B), target, NOW + 300) == "updated"
    assert token_file(target).read_text(encoding="utf-8") == TOKEN_B


def test_an_expired_host_token_is_never_copied_and_is_logged_once(tmp_path):
    target = secrets(tmp_path)
    script.sync(host(tmp_path, TOKEN_A), target, NOW)
    expired = host(tmp_path, TOKEN_B, hours=-1)
    assert script.sync(expired, target, NOW + 300) == "host_token_expired"
    assert script.sync(expired, target, NOW + 600) == "host_token_expired"
    assert token_file(target).read_text(encoding="utf-8") == TOKEN_A
    lines = script.log_path(target).read_text(encoding="utf-8").splitlines()
    statuses = [line.split()[1] for line in lines]
    assert statuses == ["updated", "host_token_expired"]
    assert script.sync(host(tmp_path, TOKEN_B), target, NOW + 900) == "updated"


def test_unreadable_host_credentials_change_nothing(tmp_path):
    target = secrets(tmp_path)
    script.sync(host(tmp_path), target, NOW)
    broken = tmp_path / "host" / "broken.json"
    broken.write_text("{not json", encoding="utf-8")
    assert script.sync(broken, target, NOW + 300) == "host_credentials_unreadable"
    missing = tmp_path / "missing.json"
    assert script.sync(missing, target, NOW + 600) == "host_credentials_unreadable"
    assert token_file(target).read_text(encoding="utf-8") == TOKEN_A


def test_the_manual_export_refuses_an_expired_host_token(tmp_path):
    code, message = script.export(host(tmp_path, hours=-0.1), secrets(tmp_path), NOW)
    assert code == 1 and "expired" in message
    assert not token_file(secrets(tmp_path)).exists()


def test_a_file_equal_to_the_host_token_is_adopted_even_without_a_state(tmp_path):
    # Reviewer S-1/F-1: a file written before the state existed must not be stuck forever.
    target = secrets(tmp_path)
    target.mkdir(parents=True)
    token_file(target).write_text(TOKEN_A, encoding="utf-8")
    assert script.sync(host(tmp_path, TOKEN_A), target, NOW) == "current"
    assert script.sync(host(tmp_path, TOKEN_B), target, NOW + 300) == "updated"
    assert token_file(target).read_text(encoding="utf-8") == TOKEN_B


def test_a_log_that_cannot_be_written_does_not_stop_the_copy_or_lose_the_state(tmp_path):
    target = secrets(tmp_path)
    script.log_path(target).parent.mkdir(parents=True, exist_ok=True)
    script.log_path(target).mkdir()  # a directory where the log file should be
    assert script.sync(host(tmp_path, TOKEN_A), target, NOW) == "updated"
    assert script.sync(host(tmp_path, TOKEN_B), target, NOW + 300) == "updated"
    assert token_file(target).read_text(encoding="utf-8") == TOKEN_B


def test_a_failed_write_is_reported_logged_and_retried_without_leftovers(tmp_path):
    target = secrets(tmp_path)
    target.parent.mkdir(parents=True)
    target.write_text("not a directory", encoding="utf-8")  # mkdir and writes below it fail
    assert script.sync(host(tmp_path), target, NOW) == "write_failed"
    assert "write_failed" in script.log_path(target).read_text(encoding="utf-8")
    target.unlink()
    assert script.sync(host(tmp_path), target, NOW + 300) == "updated"
    assert token_file(target).read_text(encoding="utf-8") == TOKEN_A
    leftovers = [path.name for path in tmp_path.rglob("*.tmp")]
    assert leftovers == []


def test_a_token_file_the_bridge_cannot_use_is_replaced(tmp_path):
    for index, content in enumerate((b"", b"   \n", b"\xff\xfeb\x00a\x00d\x00", b"two\nlines")):
        root = tmp_path / str(index)
        target = secrets(root)
        target.mkdir(parents=True)
        token_file(target).write_bytes(content)
        assert script.sync(host(root), target, NOW) == "updated", content
        assert token_file(target).read_text(encoding="utf-8") == TOKEN_A


def test_a_host_value_the_bridge_would_refuse_is_never_copied(tmp_path):
    target = secrets(tmp_path)
    script.sync(host(tmp_path, TOKEN_A), target, NOW)
    for bad in ("sk-x\nsk-y", "x" * 5000, "   ", "tab\there"):
        assert script.sync(host(tmp_path, bad), target, NOW + 300) == "host_credentials_unreadable"
    source = tmp_path / "host" / "nan.json"
    for expires in ("NaN", "Infinity"):
        oauth = '{"accessToken": "' + TOKEN_B + '", "expiresAt": ' + expires + "}"
        source.write_text('{"claudeAiOauth": ' + oauth + "}", encoding="utf-8")
        assert script.sync(source, target, NOW + 600) == "host_credentials_unreadable"
    assert token_file(target).read_text(encoding="utf-8") == TOKEN_A


def test_main_exit_codes(tmp_path, monkeypatch):
    target = secrets(tmp_path)
    monkeypatch.setattr(script, "host_credentials", lambda: host(tmp_path))
    monkeypatch.setattr(script.time, "time", lambda: NOW)
    assert script.main(["x", "--sync", str(target)]) == 0
    assert script.main(["x", str(target)]) == 0
    assert script.main(["x"]) == 2
    assert script.main(["x", "--sync", "--force", str(target)]) == 2
    monkeypatch.setattr(script, "host_credentials", lambda: host(tmp_path, hours=-1))
    assert script.main(["x", "--sync", str(target)]) == 1
