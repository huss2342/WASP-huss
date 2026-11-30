"""Lock / fullscreen probes: missing tools must never break the engine."""
from types import SimpleNamespace

import core.environment as env


def test_linux_lock_hint(monkeypatch):
    monkeypatch.setenv("XDG_SESSION_ID", "2")
    monkeypatch.setattr(env, "_run",
                        lambda cmd, **k: SimpleNamespace(returncode=0, stdout="yes\n"))
    assert env._linux_reason() == "the screen is locked"


def test_linux_fullscreen(monkeypatch):
    monkeypatch.delenv("XDG_SESSION_ID", raising=False)
    outs = [SimpleNamespace(returncode=0, stdout="window id # 0x123\n"),
            SimpleNamespace(returncode=0,
                            stdout="_NET_WM_STATE(ATOM) = _NET_WM_STATE_FULLSCREEN\n")]
    monkeypatch.setattr(env, "_run", lambda cmd, **k: outs.pop(0))
    assert env._linux_reason() == "a fullscreen app is in front"


def test_missing_tools_mean_no_problem(monkeypatch):
    monkeypatch.delenv("XDG_SESSION_ID", raising=False)

    def boom(cmd, **k):
        raise FileNotFoundError(cmd[0])

    monkeypatch.setattr(env, "_run", boom)
    assert env._linux_reason() is None
    assert env._macos_reason() is None
