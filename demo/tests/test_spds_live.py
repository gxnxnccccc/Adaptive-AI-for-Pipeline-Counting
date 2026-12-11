"""Tests for the pure helpers of demo/spds_live.py (phone mode, plan docs/plans/phone-run.md task 3).

Run from the repo root:  api/.venv/Scripts/python.exe -m pytest demo/tests -q
Standard library + pytest only; nothing here starts the API, Vite or touches git.
"""

from __future__ import annotations

import importlib
import io
import json
import socket
import subprocess
import sys
import time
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
    monkeypatch.setattr(spds_live, "setup_detector", lambda env: ({}, "detector=mock (no models/best.pt)"))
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


# ---- detector selection (plan docs/plans/yolo-detector.md task 3; no pip, no torch, no model load) ----


def test_detector_env_no_model_is_todays_behaviour():
    env, line = spds_live.detector_env({}, False, True, Path("C:/x/models/best.pt"))
    assert env == {}  # DETECTOR not forced: config default (mock) applies, exactly as before
    assert line == "detector=mock (no models/best.pt)"


def test_detector_env_model_present_selects_yolo_with_absolute_path():
    env, line = spds_live.detector_env({}, True, True, Path("models") / "best.pt")  # relative on purpose
    assert env["DETECTOR"] == "yolo"
    assert Path(env["MODEL_PATH"]).is_absolute()
    assert env["MODEL_PATH"] == str((Path("models") / "best.pt").resolve())
    assert env["YOLO_OFFLINE"] == "1"  # no Ultralytics usage events / online checks
    assert set(env) == {"DETECTOR", "MODEL_PATH", "YOLO_OFFLINE"}
    assert line == "detector=yolo (models/best.pt)"


@pytest.mark.parametrize("value", ["0", "", "1"])
def test_detector_env_respects_user_yolo_offline(value):
    env, _ = spds_live.detector_env({"YOLO_OFFLINE": value}, True, True, Path("C:/x/models/best.pt"))
    assert env["DETECTOR"] == "yolo"
    assert "YOLO_OFFLINE" not in env  # the user's value passes through from the base env untouched


def test_detector_env_pip_failed_falls_back_to_mock():
    env, line = spds_live.detector_env({}, True, False, Path("C:/x/models/best.pt"))
    assert env == {"DETECTOR": "mock"}
    assert line.startswith("detector=mock") and "failed" in line


@pytest.mark.parametrize("user", ["mock", "yolo"])
@pytest.mark.parametrize("has_model", [False, True])
@pytest.mark.parametrize("deps_ok", [False, True])
def test_detector_env_respects_user_override(user, has_model, deps_ok):
    env, line = spds_live.detector_env({"DETECTOR": user}, has_model, deps_ok, Path("C:/x/models/best.pt"))
    # the user's DETECTOR (and MODEL_PATH, if any) pass through untouched; yolo still goes offline
    assert env == ({"YOLO_OFFLINE": "1"} if user == "yolo" else {})
    assert line.startswith(f"detector={user} ") and "your environment" in line


def test_detector_env_user_yolo_and_user_offline_adds_nothing():
    env, _ = spds_live.detector_env({"DETECTOR": "yolo", "YOLO_OFFLINE": "0"}, True, True, Path("C:/x/best.pt"))
    assert env == {}


def test_detector_env_mock_never_sets_offline():
    assert "YOLO_OFFLINE" not in spds_live.detector_env({}, False, True, Path("C:/x/best.pt"))[0]
    assert "YOLO_OFFLINE" not in spds_live.detector_env({}, True, False, Path("C:/x/best.pt"))[0]


def test_detector_env_does_not_mutate_base():
    base = {"PATH": "p"}
    spds_live.detector_env(base, True, True, Path("C:/x/models/best.pt"))
    assert base == {"PATH": "p"}


@pytest.fixture
def model_files(tmp_path, monkeypatch):
    """Model file, model requirements and stamps all in tmp_path; venv python is a dummy path."""
    req = tmp_path / "requirements-model.txt"
    req.write_text("ultralytics-opencv-headless>=8.4,<8.5\n")
    stamps = tmp_path / ".live-stamps.json"
    stamps.write_text(json.dumps({"web": "w", "api": "a"}))
    model = tmp_path / "models" / "best.pt"
    monkeypatch.setattr(spds_live, "MODEL_REQ", req)
    monkeypatch.setattr(spds_live, "STAMPS", stamps)
    monkeypatch.setattr(spds_live, "MODEL", model)
    monkeypatch.setattr(spds_live, "venv_python", lambda: tmp_path / "py.exe")
    return {"req": req, "stamps": stamps, "model": model, "tmp": tmp_path}


def _record_pip(monkeypatch, returncode=0, raises=None):
    calls = []

    def fake_run(cmd, cwd=None, check=False, **k):
        calls.append({"cmd": cmd, "cwd": cwd})
        if raises:
            raise raises
        return subprocess.CompletedProcess(cmd, returncode)

    monkeypatch.setattr(spds_live.subprocess, "run", fake_run)
    return calls


def test_install_model_deps_stamp_unchanged_no_pip(model_files, monkeypatch):
    stamps = json.loads(model_files["stamps"].read_text())
    stamps["model"] = spds_live.file_hash(model_files["req"])
    model_files["stamps"].write_text(json.dumps(stamps))
    calls = _record_pip(monkeypatch)
    assert spds_live.install_model_deps() is True
    assert calls == []


def test_install_model_deps_changed_runs_pip_and_writes_stamp(model_files, monkeypatch):
    calls = _record_pip(monkeypatch, returncode=0)
    assert spds_live.install_model_deps() is True
    assert len(calls) == 1
    assert calls[0]["cmd"] == [str(model_files["tmp"] / "py.exe"), "-m", "pip", "install", "-q", "-r",
                               str(model_files["req"])]
    assert calls[0]["cwd"] == spds_live.API
    stamps = json.loads(model_files["stamps"].read_text())
    assert stamps == {"web": "w", "api": "a", "model": spds_live.file_hash(model_files["req"])}


@pytest.mark.parametrize("kw", [{"returncode": 1}, {"raises": OSError("pip missing")}])
def test_install_model_deps_failure_writes_no_stamp(model_files, monkeypatch, kw):
    calls = _record_pip(monkeypatch, **kw)
    assert spds_live.install_model_deps() is False
    assert len(calls) == 1
    assert json.loads(model_files["stamps"].read_text()) == {"web": "w", "api": "a"}  # retried next start


def test_setup_detector_no_model_no_pip(model_files, monkeypatch):
    calls = _record_pip(monkeypatch)
    env, line = spds_live.setup_detector({})
    assert calls == []
    assert (env, line) == ({}, "detector=mock (no models/best.pt)")


def test_setup_detector_model_present(model_files, monkeypatch):
    model_files["model"].parent.mkdir()
    model_files["model"].write_bytes(b"not loaded, only checked to exist")
    _record_pip(monkeypatch, returncode=0)
    env, line = spds_live.setup_detector({})
    assert env == {"DETECTOR": "yolo", "MODEL_PATH": str(model_files["model"].resolve()), "YOLO_OFFLINE": "1"}
    assert line == "detector=yolo (models/best.pt)"


def test_setup_detector_pip_failure_is_loud_and_uses_mock(model_files, monkeypatch, capsys):
    model_files["model"].parent.mkdir()
    model_files["model"].write_bytes(b"x")
    _record_pip(monkeypatch, returncode=1)
    env, _line = spds_live.setup_detector({})
    out = capsys.readouterr().out
    assert env == {"DETECTOR": "mock"}
    assert "WARNING" in out and "MOCK" in out
    assert len([ln for ln in out.splitlines() if ln.strip()]) >= 4  # several lines, hard to miss
    assert "model" not in json.loads(model_files["stamps"].read_text())


def test_setup_detector_user_mock_skips_pip(model_files, monkeypatch):
    model_files["model"].parent.mkdir()
    model_files["model"].write_bytes(b"x")
    calls = _record_pip(monkeypatch)
    env, line = spds_live.setup_detector({"DETECTOR": "mock"})
    assert calls == []
    assert env == {} and line.startswith("detector=mock ") and "your environment" in line


# ---- fast failure: API startup error seen in its output ----

_FAIL_LOG = [
    "INFO:     Started server process [1]\n",
    "INFO:     Waiting for application startup.\n",
    "ERROR:    Traceback (most recent call last):\n",
    '  File "x.py", line 5, in lifespan\n',
    "RuntimeError: DETECTOR=yolo but ultralytics cannot be imported (No module named 'ultralytics')\n",
    "\n",
    "ERROR:    Application startup failed. Exiting.\n",
]


def test_startup_error_none_while_starting():
    assert spds_live.startup_error(_FAIL_LOG[:5]) is None  # traceback alone: not (yet) a startup failure
    assert spds_live.startup_error([]) is None


def test_startup_error_returns_the_error_line():
    assert spds_live.startup_error(_FAIL_LOG) == (
        "RuntimeError: DETECTOR=yolo but ultralytics cannot be imported (No module named 'ultralytics')")


def test_startup_error_other_exception_type():
    log = ["OSError: [WinError 126] Error loading fbgemm.dll\n", "ERROR:    Application startup failed. Exiting.\n"]
    assert spds_live.startup_error(log) == "OSError: [WinError 126] Error loading fbgemm.dll"


def test_startup_error_marker_without_error_line():
    msg = spds_live.startup_error(["ERROR:    Application startup failed. Exiting.\n"])
    assert msg and "startup failed" in msg


class _PollProc:
    def __init__(self, code=None):
        self.code = code

    def poll(self):
        return self.code


def _no_health(monkeypatch):
    def refuse(url, timeout=0):
        raise OSError("refused")

    monkeypatch.setattr(spds_live.urllib.request, "urlopen", refuse)
    monkeypatch.setattr(spds_live.time, "sleep", lambda s: None)


def test_wait_api_stops_at_startup_failure(monkeypatch):
    _no_health(monkeypatch)
    t0 = time.monotonic()
    err = spds_live.wait_api("http://127.0.0.1:1/health", 180, _PollProc(None), list(_FAIL_LOG))
    assert err is not None and "ultralytics cannot be imported" in err
    assert time.monotonic() - t0 < 5  # not the full 180 s


def test_wait_api_stops_when_process_exits(monkeypatch):
    _no_health(monkeypatch)
    err = spds_live.wait_api("http://127.0.0.1:1/health", 180, _PollProc(1), [])
    assert err is not None and "exited" in err


def test_wait_api_timeout(monkeypatch):
    _no_health(monkeypatch)
    err = spds_live.wait_api("http://127.0.0.1:1/health", 0, _PollProc(None), [])
    assert err is not None and "0 s" in err


def test_wait_api_ok(monkeypatch):
    class _Resp:
        def __enter__(self):
            return self

        def __exit__(self, *e):
            return False

    monkeypatch.setattr(spds_live.urllib.request, "urlopen", lambda url, timeout=0: _Resp())
    assert spds_live.wait_api("http://127.0.0.1:1/health", 180, _PollProc(None), []) is None


def test_tee_output_echoes_and_keeps_lines():
    class _P:
        stdout = io.StringIO("".join(_FAIL_LOG))

    sink = io.StringIO()
    lines = spds_live.tee_output(_P(), sink)
    for _ in range(200):  # reader thread ends at EOF
        if len(lines) == len(_FAIL_LOG):
            break
        time.sleep(0.01)
    assert lines == _FAIL_LOG
    assert sink.getvalue() == "".join(_FAIL_LOG)


# ---- main() wiring with the detector step ----


class _FakeProcKw(_FakeProc):
    def __init__(self, cmd, cwd=None, env=None, **kw):
        super().__init__(cmd, cwd, env)
        self.kw = kw
        self.stdout = io.StringIO("")


def _main_common(monkeypatch, det, wait_api_result=None):
    started: list = []
    waited: dict = {}
    opened: list = []
    monkeypatch.setattr(sys, "argv", ["spds_live.py"])
    monkeypatch.setattr(spds_live, "update_code", lambda: None)
    monkeypatch.setattr(spds_live, "install_deps", lambda: "npm")
    monkeypatch.setattr(spds_live, "setup_detector", lambda env: det)
    monkeypatch.setattr(spds_live, "free_port", lambda start: start + 7)
    monkeypatch.setattr(spds_live, "wait_for", lambda url, seconds=90: True)

    def fake_wait_api(url, seconds, proc, lines):
        waited.update(url=url, seconds=seconds)
        return wait_api_result

    monkeypatch.setattr(spds_live, "wait_api", fake_wait_api)
    monkeypatch.setattr(spds_live.webbrowser, "open", lambda url: opened.append(url))
    monkeypatch.setattr(spds_live.subprocess, "Popen", lambda cmd, **kw: started.append(_FakeProcKw(cmd, **kw))
                        or started[-1])
    monkeypatch.delenv("DETECTOR", raising=False)
    spds_live.main()
    return started, waited, opened


def test_main_mock_api_started_as_before(monkeypatch, capsys):
    started, waited, opened = _main_common(monkeypatch, ({}, "detector=mock (no models/best.pt)"))
    api = started[0]
    assert api.kw == {}  # same Popen call as before: output straight to the window, no pipe
    assert "DETECTOR" not in api.env and "MODEL_PATH" not in api.env
    assert waited == {}  # mock keeps the old 90 s wait_for
    out = capsys.readouterr().out
    assert "detector=mock (no models/best.pt)" in out
    assert "loading model" not in out
    assert opened == ["http://localhost:5180"]


def test_main_yolo_env_pipe_and_long_wait(monkeypatch, capsys):
    det = ({"DETECTOR": "yolo", "MODEL_PATH": "C:\\abs\\models\\best.pt"}, "detector=yolo (models/best.pt)")
    started, waited, opened = _main_common(monkeypatch, det)
    api = started[0]
    assert api.env["DETECTOR"] == "yolo"
    assert api.env["MODEL_PATH"] == "C:\\abs\\models\\best.pt"
    assert api.env["DEMO_MEMORY"] == "true"
    assert api.env["PYTHONUNBUFFERED"] == "1"
    assert api.kw["stdout"] is subprocess.PIPE and api.kw["stderr"] is subprocess.STDOUT
    assert waited == {"url": "http://127.0.0.1:8007/health", "seconds": 180}
    out = capsys.readouterr().out
    assert "detector=yolo (models/best.pt)" in out
    assert "loading model, first start can take a minute" in out
    assert opened == ["http://localhost:5180"]


def test_main_yolo_startup_failure_shown_fast(monkeypatch, capsys):
    det = ({"DETECTOR": "yolo", "MODEL_PATH": "C:\\abs\\models\\best.pt"}, "detector=yolo (models/best.pt)")
    _, _, opened = _main_common(monkeypatch, det, wait_api_result="RuntimeError: boom")
    out = capsys.readouterr().out
    assert "RuntimeError: boom" in out
    assert opened == []  # browser not opened on a dead API
