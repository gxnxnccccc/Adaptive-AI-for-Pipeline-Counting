"""Tests for the pure helpers of demo/spds_live.py (phone mode, plan docs/plans/phone-run.md task 3).

Run from Tang/:  api/.venv/Scripts/python.exe -m pytest demo/tests -q
Standard library + pytest only; nothing here starts the API, Vite or touches git.
"""

from __future__ import annotations

import importlib
import json
import socket
import subprocess
import sys
from pathlib import Path

import pytest

DEMO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(DEMO))
spds_live = importlib.import_module("spds_live")  # demo/ is not a package


# ---- import has no side effects ----


def test_import_starts_nothing():
    """Re-import in a fresh interpreter with Popen/run/webbrowser poisoned: importing must not call them."""
    code = (
        "import subprocess, webbrowser, sys\n"
        "def boom(*a, **k): raise SystemExit('side effect at import')\n"
        "subprocess.Popen = boom; subprocess.run = boom; webbrowser.open = boom\n"
        f"sys.path.insert(0, {str(DEMO)!r})\n"
        "import spds_live\n"
        "print('ok', spds_live.__name__)\n"
    )
    r = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, timeout=30, check=False)
    assert r.returncode == 0, r.stderr
    assert r.stdout.strip() == "ok spds_live"


# ---- pick_lan_ipv4 ----


@pytest.mark.parametrize(
    ("addrs", "expected"),
    [
        ([], None),
        (["127.0.0.1"], None),
        (["127.0.0.1", "127.5.5.5"], None),
        (["169.254.10.20"], None),
        (["169.254.10.20", "127.0.0.1"], None),
        (["0.0.0.0"], None),
        (["8.8.8.8"], None),  # public address: not offered to the phone
        (["172.32.0.5"], None),  # just outside 172.16.0.0/12
        (["172.15.255.255"], None),  # just below 172.16.0.0/12
        (["172.16.0.1"], "172.16.0.1"),
        (["172.31.255.254"], "172.31.255.254"),
        (["10.1.2.3"], "10.1.2.3"),
        (["192.168.1.101"], "192.168.1.101"),
        # several adapters: 192.168 > 10 > 172.16-31, regardless of order
        (["172.20.0.1", "10.0.0.5", "192.168.1.101"], "192.168.1.101"),
        (["10.0.0.5", "172.20.0.1"], "10.0.0.5"),
        (["172.20.0.1", "10.0.0.5"], "10.0.0.5"),
        (["127.0.0.1", "169.254.1.1", "172.20.0.1"], "172.20.0.1"),
        (["172.32.0.5", "172.20.0.1"], "172.20.0.1"),
        # ties keep input order
        (["192.168.56.1", "192.168.1.101"], "192.168.56.1"),
        (["10.9.9.9", "10.0.0.1"], "10.9.9.9"),
        # garbage strings ignored
        (["", "not-an-ip", "fe80::1", "::1", "192.168.1", "256.1.1.1", " 10.0.0.1"], None),
        (["garbage", "fe80::1%12", "192.168.0.7"], "192.168.0.7"),
    ],
)
def test_pick_lan_ipv4(addrs, expected):
    assert spds_live.pick_lan_ipv4(addrs) == expected


def test_pick_lan_ipv4_does_not_mutate_input():
    addrs = ["127.0.0.1", "10.0.0.1", "192.168.1.2"]
    spds_live.pick_lan_ipv4(addrs)
    assert addrs == ["127.0.0.1", "10.0.0.1", "192.168.1.2"]


def test_lan_ipv4_returns_private_ipv4_or_none():
    ip = spds_live.lan_ipv4()
    assert ip is None or spds_live.pick_lan_ipv4([ip]) == ip


class _FakeUDP:
    """Stands in for the UDP socket in lan_ipv4: route=None -> connect() fails (offline)."""

    def __init__(self, route):
        self.route = route

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def connect(self, addr):
        if self.route is None:
            raise OSError("no route")

    def getsockname(self):
        return (self.route, 50000)


def _patch_net(monkeypatch, route, adapters):
    """route: UDP-route address (None = lookup fails); adapters: getaddrinfo list (None = it raises)."""

    def fake_getaddrinfo(host, port, family=0, *a, **k):
        if adapters is None:
            raise OSError("no hostname lookup")
        return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", (ip, 0)) for ip in adapters]

    monkeypatch.setattr(spds_live.socket, "socket", lambda *a, **k: _FakeUDP(route))
    monkeypatch.setattr(spds_live.socket, "gethostname", lambda: "pc")
    monkeypatch.setattr(spds_live.socket, "getaddrinfo", fake_getaddrinfo)


@pytest.mark.parametrize(
    ("route", "adapters", "expected"),
    [
        # hotspot route beats the VirtualBox host-only adapter (which would win on ranking alone)
        ("172.20.10.2", ["192.168.56.1", "172.20.10.2"], "172.20.10.2"),
        ("10.0.0.7", ["192.168.56.1", "172.19.0.1", "10.0.0.7"], "10.0.0.7"),
        # route lookup fails (offline) -> adapters ranked by pick_lan_ipv4
        (None, ["172.19.0.1", "10.0.0.5", "192.168.56.1"], "192.168.56.1"),
        # route not private (public / 0.0.0.0) -> adapters ranked
        ("0.0.0.0", ["127.0.0.1", "10.1.1.1"], "10.1.1.1"),
        ("8.8.4.4", ["172.20.0.1"], "172.20.0.1"),
        # hostname lookup fails -> route alone
        ("192.168.1.101", None, "192.168.1.101"),
        # nothing usable
        (None, None, None),
        (None, ["127.0.0.1", "169.254.1.1"], None),
    ],
)
def test_lan_ipv4_prefers_private_route(monkeypatch, route, adapters, expected):
    _patch_net(monkeypatch, route, adapters)
    assert spds_live.lan_ipv4() == expected


# ---- build_envs ----

BASE = {"PATH": "C:\\bin", "HOME": "x", "VITE_API_URL": "http://inherited:9999"}


def test_build_envs_pc_mode():
    api_env, web_env = spds_live.build_envs(False, 8001, "http://localhost:5174", dict(BASE))
    assert web_env["VITE_API_URL"] == "http://localhost:8001"  # beats the inherited one and web/.env
    assert "SPDS_API_PROXY" not in web_env
    assert web_env["PATH"] == "C:\\bin"
    assert api_env["DEMO_MEMORY"] == "true"
    assert json.loads(api_env["CORS_ORIGINS"]) == ["http://localhost:5174"]
    assert api_env["PATH"] == "C:\\bin"


def test_build_envs_pc_mode_drops_stray_proxy():
    base = {**BASE, "SPDS_API_PROXY": "http://127.0.0.1:1"}
    _, web_env = spds_live.build_envs(False, 8001, "http://localhost:5174", base)
    assert "SPDS_API_PROXY" not in web_env
    # otherwise PC web env = base + VITE_API_URL, nothing else changed
    assert web_env == {"PATH": "C:\\bin", "HOME": "x", "VITE_API_URL": "http://localhost:8001"}


def test_build_envs_phone_mode():
    _, web_env = spds_live.build_envs(True, 8001, "http://localhost:5174", dict(BASE))
    assert web_env["SPDS_API_PROXY"] == "http://127.0.0.1:8001"
    assert "VITE_API_URL" not in web_env  # removed even though it was inherited
    assert web_env["PATH"] == "C:\\bin"
    assert web_env["HOME"] == "x"


def test_build_envs_phone_without_inherited_vite_url():
    base = {"PATH": "p"}
    _, web_env = spds_live.build_envs(True, 8000, "http://localhost:5173", base)
    assert web_env == {"PATH": "p", "SPDS_API_PROXY": "http://127.0.0.1:8000"}


def test_build_envs_api_env_identical_in_both_modes():
    pc_api, _ = spds_live.build_envs(False, 8003, "http://localhost:5175", dict(BASE))
    phone_api, _ = spds_live.build_envs(True, 8003, "http://localhost:5175", dict(BASE))
    assert pc_api == phone_api
    assert "SPDS_API_PROXY" not in phone_api


def test_build_envs_does_not_mutate_base():
    base = dict(BASE)
    snapshot = dict(base)
    for phone in (False, True):
        api_env, web_env = spds_live.build_envs(phone, 8000, "http://localhost:5173", base)
        assert base == snapshot
        assert api_env is not base and web_env is not base


# ---- port_busy / free_port (own short-lived listeners) ----


def _listener(family: int, host: str) -> socket.socket:
    s = socket.socket(family, socket.SOCK_STREAM)
    if family == socket.AF_INET6 and hasattr(socket, "IPPROTO_IPV6"):
        s.setsockopt(socket.IPPROTO_IPV6, socket.IPV6_V6ONLY, 1)
    s.bind((host, 0))
    s.listen(1)
    return s


def _unused_port() -> int:
    """A port nobody listens on: the OS hands out a free v4 port, and ::1 can bind it too.
    (Not checked with port_busy itself: on Windows a refused connect takes ~2 s per address family.)"""
    for _ in range(20):
        with socket.socket(socket.AF_INET) as s:
            s.bind(("127.0.0.1", 0))
            port = s.getsockname()[1]
        if not _has_ipv6_loopback():
            return port
        try:
            with socket.socket(socket.AF_INET6) as s6:
                s6.bind(("::1", port))
            return port
        except OSError:
            continue
    pytest.skip("could not find an unused port")


def _has_ipv6_loopback() -> bool:
    try:
        with socket.socket(socket.AF_INET6) as s:
            s.bind(("::1", 0))
        return True
    except OSError:
        return False


def test_port_busy_false_for_unused_port():
    assert spds_live.port_busy(_unused_port()) is False


def test_port_busy_ipv4_listener():
    with _listener(socket.AF_INET, "127.0.0.1") as s:
        assert spds_live.port_busy(s.getsockname()[1]) is True


@pytest.mark.skipif(not _has_ipv6_loopback(), reason="no IPv6 loopback on this machine")
def test_port_busy_ipv6_only_listener():
    """Vite without --host listens on ::1 only: the old 127.0.0.1-only check missed it."""
    with _listener(socket.AF_INET6, "::1") as s:
        port = s.getsockname()[1]
        with socket.socket(socket.AF_INET) as v4:
            v4.settimeout(1)
            assert v4.connect_ex(("127.0.0.1", port)) != 0  # really v6-only
        assert spds_live.port_busy(port) is True


def test_free_port_skips_busy_ipv4_port():
    with _listener(socket.AF_INET, "127.0.0.1") as s:
        busy = s.getsockname()[1]
        got = spds_live.free_port(busy)
        assert got != busy
        assert busy < got < busy + 30


@pytest.mark.skipif(not _has_ipv6_loopback(), reason="no IPv6 loopback on this machine")
def test_free_port_skips_busy_ipv6_port():
    with _listener(socket.AF_INET6, "::1") as s:
        busy = s.getsockname()[1]
        assert spds_live.free_port(busy) != busy


def test_free_port_returns_start_when_free():
    port = _unused_port()
    assert spds_live.free_port(port) == port


def test_free_port_exits_when_all_busy(monkeypatch):
    monkeypatch.setattr(spds_live, "port_busy", lambda port: True)
    with pytest.raises(SystemExit, match="No free port near 41000"):
        spds_live.free_port(41000)


def test_port_busy_survives_missing_ipv6(monkeypatch):
    """socket(AF_INET6) raising OSError (no IPv6 stack) must not crash; v4 answer still counts."""
    real_socket = socket.socket

    def fake_socket(family=socket.AF_INET, *a, **k):
        if family == socket.AF_INET6:
            raise OSError("no ipv6")
        return real_socket(family, *a, **k)

    monkeypatch.setattr(spds_live.socket, "socket", fake_socket)
    port = _unused_port()
    assert spds_live.port_busy(port) is False
    with _listener(socket.AF_INET, "127.0.0.1") as s:
        assert spds_live.port_busy(s.getsockname()[1]) is True


# ---- storage_of ----


def test_storage_of_unreachable_port_is_question_mark():
    assert spds_live.storage_of(_unused_port()) == "?"


# ---- main() wiring: phone flag -> web cmd and envs (no real processes) ----


class _FakeProc:
    def __init__(self, cmd, cwd=None, env=None):
        self.cmd, self.cwd, self.env = cmd, cwd, env

    def poll(self):
        return 0  # "exited" -> main leaves its wait loop at once

    def terminate(self):
        pass


@pytest.mark.parametrize("phone", [False, True])
def test_main_wiring(monkeypatch, phone):
    started: list[_FakeProc] = []
    monkeypatch.setattr(sys, "argv", ["spds_live.py"] + (["--phone"] if phone else []))
    monkeypatch.setattr(spds_live, "update_code", lambda: None)
    monkeypatch.setattr(spds_live, "install_deps", lambda: "npm")
    monkeypatch.setattr(spds_live, "free_port", lambda start: start + 7)
    monkeypatch.setattr(spds_live, "wait_for", lambda url, seconds=90: True)
    monkeypatch.setattr(spds_live, "phone_info", lambda w, a: None)
    monkeypatch.setattr(spds_live.webbrowser, "open", lambda url: None)
    monkeypatch.setattr(spds_live.subprocess, "Popen", lambda cmd, cwd=None, env=None: started.append(
        _FakeProc(cmd, cwd, env)) or started[-1])
    monkeypatch.setenv("VITE_API_URL", "http://inherited:1")
    spds_live.main()

    api, web = started
    assert api.cmd[1:] == ["-m", "uvicorn", "app.main:app", "--port", "8007", "--reload"]  # no --host: 127.0.0.1
    assert "--host" not in api.cmd
    assert web.cmd[:7] == ["npm", "run", "dev", "--", "--port", "5180", "--strictPort"]
    if phone:
        assert web.cmd[7:] == ["--host"]
        assert web.env["SPDS_API_PROXY"] == "http://127.0.0.1:8007"
        assert "VITE_API_URL" not in web.env
    else:
        assert web.cmd[7:] == []
        assert web.env["VITE_API_URL"] == "http://localhost:8007"
        assert "SPDS_API_PROXY" not in web.env
    assert api.env["DEMO_MEMORY"] == "true"
    assert json.loads(api.env["CORS_ORIGINS"]) == ["http://localhost:5180"]
