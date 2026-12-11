"""SPDS live launcher: update the code, start API + web (live reload), open the browser.

Open it with the "SPDS" Desktop shortcut (made once by make-shortcut.bat), which runs SPDS-live.bat.
Steps every start:
  1. git pull --ff-only (current branch). Local edits or a diverged branch: warn, keep current code.
  2. npm install when web/package-lock.json changed; pip install when api/requirements.txt changed.
     A recreated api/.venv gets its packages again (the api/model stamps belong to one venv).
     models/best.pt present: also pip install api/requirements-model.txt (when changed) and run the API with
     DETECTOR=yolo; pip fails -> loud warning + mock. No file -> mock. DETECTOR set by you (any case, blank =
     not set) -> kept; yolo + pip fails -> loud warning, the API then most likely stops with a startup error.
  3. API (DEMO_MEMORY, uvicorn --reload) + Vite dev server, each on the first free port.
     yolo: the API output is echoed through this launcher, which stops waiting at a startup error.
  4. Wait until the page answers, then open it. Close the window (or Ctrl+C) to stop both.
--phone ("SPDS phone" shortcut, SPDS-phone.bat): Vite also listens on the LAN and proxies /api + /health
to the API (SPDS_API_PROXY, see web/vite.config.ts); the API itself stays on 127.0.0.1. Prints the phone URL.
Standard library only: any Python 3.12+ can run it, no venv needed.
"""

from __future__ import annotations

import contextlib
import hashlib
import ipaddress
import json
import os
import re
import shutil
import socket
import subprocess
import sys
import threading
import time
import urllib.request
import webbrowser
from pathlib import Path

WIN = os.name == "nt"
ROOT = Path(__file__).resolve().parents[2]
TANG = ROOT / "Tang"
WEB = TANG / "web"
API = TANG / "api"
VENV = API / ".venv"
STAMPS = TANG / "demo" / ".live-stamps.json"  # gitignored: last installed lock hashes
MODEL = TANG / "models" / "best.pt"  # gitignored YOLO weights; present -> DETECTOR=yolo
MODEL_REQ = API / "requirements-model.txt"  # ultralytics-opencv-headless (+ torch): only installed when MODEL exists
STARTUP_FAILED = "Application startup failed"  # uvicorn's line when the lifespan (check_detector) raises
YOLO_WAIT = 180  # s: torch import at API startup is slow; mock keeps wait_for's 90 s


def say(msg: str) -> None:
    print(f"[SPDS] {msg}", flush=True)


def run(cmd: list[str], cwd: Path, check: bool = True) -> subprocess.CompletedProcess:
    return subprocess.run(cmd, cwd=cwd, check=check, text=True, capture_output=not check)


def find(*names: str) -> str | None:
    for n in names:
        p = shutil.which(n)
        if p:
            return p
    return None


def update_code() -> None:
    git = find("git")
    if not git:
        say("git not found: skipping update, using the code already on disk.")
        return
    branch = run([git, "rev-parse", "--abbrev-ref", "HEAD"], ROOT, check=False).stdout.strip()
    say(f"Updating code from GitHub (branch {branch})...")
    r = run([git, "pull", "--ff-only"], ROOT, check=False)
    if r.returncode == 0:
        say((r.stdout.strip().splitlines() or ["Up to date."])[-1])
    else:
        say("Could not update automatically (local edits or the branch moved). Using the code on disk.")
        say((r.stderr or r.stdout).strip().splitlines()[-1] if (r.stderr or r.stdout).strip() else "")
    sha = run([git, "log", "-1", "--format=%h %s"], ROOT, check=False).stdout.strip()
    say(f"Running: {sha}")


def file_hash(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest() if p.exists() else ""


def install_deps() -> str:
    stamps = json.loads(STAMPS.read_text()) if STAMPS.exists() else {}

    npm = find("npm.cmd", "npm") if WIN else find("npm")
    if not npm:
        sys.exit("[SPDS] Node.js (npm) not found. Install Node 20+ from nodejs.org, then try again.")
    lock = file_hash(WEB / "package-lock.json")
    if stamps.get("web") != lock or not (WEB / "node_modules").exists():
        say("Web packages changed: npm install (1-2 min the first time)...")
        run([npm, "install", "--no-audit", "--no-fund"], WEB)
        stamps["web"] = lock

    py = venv_python()
    if not py.exists():
        base = find("py", "python", "python3") if WIN else find("python3", "python")
        if not base:
            sys.exit("[SPDS] Python not found. Install Python 3.12+ (tick 'Add to PATH'), then try again.")
        say("First run: creating the API environment...")
        run([base, "-m", "venv", str(VENV)], API)
    stamps = venv_stamps(stamps, venv_id())  # after the venv exists: its id is the one to remember
    req = file_hash(API / "requirements.txt")
    if stamps.get("api") != req:
        say("API packages changed: pip install...")
        run([str(py), "-m", "pip", "install", "-q", "-r", "requirements.txt"], API)
        stamps["api"] = req

    STAMPS.write_text(json.dumps(stamps))
    return npm


def venv_python() -> Path:
    return VENV / ("Scripts/python.exe" if WIN else "bin/python")


def venv_id() -> str:
    """Identity of api/.venv: mtime of its pyvenv.cfg (written when the venv is made). "" = no venv."""
    try:
        return str((VENV / "pyvenv.cfg").stat().st_mtime_ns)
    except OSError:
        return ""


def venv_stamps(stamps: dict, vid: str) -> dict:
    """The "api" / "model" stamps are only true for the venv they were installed into. Another venv (deleted and
    made again, or a stamp file from before this check) -> drop them, so pip installs into the new one."""
    if stamps.get("venv") == vid:
        return stamps
    out = {k: v for k, v in stamps.items() if k not in ("api", "model")}
    out["venv"] = vid
    return out


def user_detector(env: dict[str, str]) -> str:
    """DETECTOR as the user set it, normalised once: strip + lower; "" = not set (also when blank)."""
    return env.get("DETECTOR", "").strip().lower()


def install_model_deps() -> bool:
    """pip install requirements-model.txt into the API venv when its hash changed (stamp key "model").
    True = packages in place. Failure -> False and NO stamp, so the next start tries again."""
    stamps = json.loads(STAMPS.read_text()) if STAMPS.exists() else {}
    req = file_hash(MODEL_REQ)
    if stamps.get("model") == req:
        return True
    say("Model packages changed: pip install ultralytics-opencv-headless + torch (several hundred MB, "
        "first time can take 5-15 min)...")
    t0 = time.time()
    try:  # not captured: pip's progress/errors show in this window
        ok = subprocess.run([str(venv_python()), "-m", "pip", "install", "-q", "-r", str(MODEL_REQ)],
                            cwd=API, check=False).returncode == 0
    except OSError:
        ok = False
    if not ok:
        return False
    say(f"Model packages installed in {(time.time() - t0) / 60:.1f} min.")
    stamps["model"] = req
    STAMPS.write_text(json.dumps(stamps))
    return True


def detector_env(base_env: dict[str, str], has_model: bool, deps_ok: bool, model: Path) -> tuple[dict, str]:
    """-> (env to add to the API env, the one detector line to print). Pure: no files, no pip.
    The API env's own DETECTOR is replaced by this one (absent = the API's default, mock); a user value is passed
    on normalised ("YOLO" -> "yolo": the API only accepts lower case; blank = not set).
    MODEL_PATH is absolute: a relative value would resolve against the API's working directory.
    yolo also gets YOLO_OFFLINE=1 (no Ultralytics usage events / online checks) unless you set YOLO_OFFLINE."""
    offline = {} if "YOLO_OFFLINE" in base_env else {"YOLO_OFFLINE": "1"}
    user = user_detector(base_env)
    if user:
        env = {"DETECTOR": user, **(offline if user == "yolo" else {})}
        return env, f"detector={user} (DETECTOR set in your environment, not changed by the launcher)"
    if not has_model:
        return {}, "detector=mock (no models/best.pt)"
    if not deps_ok:
        return {"DETECTOR": "mock"}, "detector=mock (model packages failed to install, see the warning above)"
    env = {"DETECTOR": "yolo", "MODEL_PATH": str(model.resolve()), **offline}
    return env, "detector=yolo (models/best.pt)"


def setup_detector(base_env: dict[str, str]) -> tuple[dict, str]:
    """Model file present (and DETECTOR not set to something else): install its packages, then pick the detector."""
    has_model = MODEL.is_file()
    user = user_detector(base_env)
    deps_ok = True
    if has_model and user in ("", "yolo"):
        deps_ok = install_model_deps()
        if not deps_ok:
            bar = "!" * 72
            what = ("You set DETECTOR=yolo yourself, so the API stays yolo: it will most likely fail to start "
                    "(ultralytics missing). Unset DETECTOR to run with the mock detector." if user else
                    "The app starts with the MOCK detector: counts are NOT from the real model.")
            for line in (bar,
                         "WARNING: installing the model packages (api/requirements-model.txt) FAILED.",
                         what,
                         "Read the pip error above (internet? disk space?), then reopen SPDS: it tries again.",
                         bar):
                say(line)
    return detector_env(base_env, has_model, deps_ok, MODEL)


def tee_output(proc, sink=None) -> list[str]:
    """Echo proc.stdout to the window (sink) from a daemon thread; returns the list the lines are added to
    (first 2000 kept: only the startup lines are ever checked)."""
    lines: list[str] = []

    def pump() -> None:
        out = sink or sys.stdout
        for line in proc.stdout:
            if len(lines) < 2000:
                lines.append(line)
            with contextlib.suppress(OSError, ValueError):  # console gone / encoding: never kill the reader
                out.write(line)
                out.flush()

    threading.Thread(target=pump, daemon=True).start()
    return lines


def startup_error(lines: list[str]) -> str | None:
    """API output -> the error that stopped startup (uvicorn prints STARTUP_FAILED after the traceback), else None."""
    snap = lines[:]
    if not any(STARTUP_FAILED in ln for ln in snap):
        return None
    errs = [ln.strip() for ln in snap if re.match(r"[\w.]+(Error|Exception)\b", ln)]
    return errs[-1] if errs else "Application startup failed (see the API errors above)"


def _answers(url: str) -> bool:
    try:
        with urllib.request.urlopen(url, timeout=2):
            return True
    except Exception:  # noqa: BLE001 - not up yet
        return False


def wait_api(url: str, seconds: int, proc, lines: list[str]) -> str | None:
    """Like wait_for, but gives up as soon as the API reports a startup error or its process exits.
    (uvicorn --reload: a failed startup kills only the worker, the reloader keeps running.)
    None = the API answers; else the reason it did not start."""
    end = time.time() + seconds
    while True:
        if _answers(url):
            return None
        err = startup_error(lines)
        if err:
            return err
        if proc.poll() is not None:
            return "the API process exited (see the errors above)"
        if time.time() >= end:
            return f"the API did not answer within {seconds} s"
        time.sleep(0.5)


def port_busy(port: int) -> bool:
    """Something answers on 127.0.0.1 or ::1 (Vite alone listens on ::1 only). Wildcard listeners
    (0.0.0.0, :: as with Vite --host) answer on these too. No IPv6 on the machine -> only 127.0.0.1."""
    for family, host in ((socket.AF_INET, "127.0.0.1"), (socket.AF_INET6, "::1")):
        try:
            with socket.socket(family) as s:
                s.settimeout(0.2)  # a refused loopback connect otherwise takes ~2 s on Windows
                if s.connect_ex((host, port)) == 0:
                    return True
        except OSError:
            pass
    return False


def free_port(start: int) -> int:
    for port in range(start, start + 30):
        if not port_busy(port):
            return port
    sys.exit(f"[SPDS] No free port near {start}.")


def wait_for(url: str, seconds: int = 90) -> bool:
    end = time.time() + seconds
    while time.time() < end:
        try:
            with urllib.request.urlopen(url, timeout=2):
                return True
        except Exception:  # noqa: BLE001 - not up yet, keep polling
            time.sleep(0.5)
    return False


def pick_lan_ipv4(addrs: list[str]) -> str | None:
    """Best address for the phone: first 192.168.*, else 10.*, else 172.16-31.*; anything else -> None.
    Loopback (127.*), link-local (169.254.*), 0.* and non-IPv4 strings are skipped. Ties keep input order."""
    def rank(a: str) -> int | None:
        try:
            ip = ipaddress.IPv4Address(a)
        except ValueError:
            return None
        if ip in ipaddress.IPv4Network("192.168.0.0/16"):
            return 0
        if ip in ipaddress.IPv4Network("10.0.0.0/8"):
            return 1
        if ip in ipaddress.IPv4Network("172.16.0.0/12"):
            return 2
        return None  # 127.*, 169.254.*, 0.*, public, ...

    ranked = [(r, a) for a in addrs if (r := rank(a)) is not None]
    return min(ranked, key=lambda t: t[0])[1] if ranked else None


def lan_ipv4() -> str | None:
    """This PC's LAN IPv4. UDP connect() only picks the outgoing interface, no packet is sent.
    The route address wins when it is private, so VirtualBox/WSL adapters (192.168.56.1, 172.19.*)
    never beat the real Wi-Fi/hotspot one; otherwise the adapters are ranked by pick_lan_ipv4."""
    route: list[str] = []
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(("8.8.8.8", 80))
            route.append(s.getsockname()[0])
    except OSError:
        pass
    addrs: list[str] = []
    try:
        addrs = [str(i[4][0]) for i in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET)]
    except OSError:
        pass
    return pick_lan_ipv4(route) or pick_lan_ipv4(addrs)


def build_envs(phone: bool, api_port: int, web_url: str, base_env: dict[str, str]) -> tuple[dict, dict]:
    """-> (api_env, web_env). PC mode: the web calls the API at localhost. Phone mode: no VITE_API_URL
    (vite.config.ts forces same-origin calls) and Vite proxies to the API, which stays on 127.0.0.1."""
    api_env = {**base_env, "DEMO_MEMORY": "true", "CORS_ORIGINS": json.dumps([web_url])}
    if phone:
        web_env = {k: v for k, v in base_env.items() if k != "VITE_API_URL"}
        web_env["SPDS_API_PROXY"] = f"http://127.0.0.1:{api_port}"
    else:  # a stray SPDS_API_PROXY must not turn PC mode into proxy mode
        web_env = {k: v for k, v in base_env.items() if k != "SPDS_API_PROXY"}
        web_env["VITE_API_URL"] = f"http://localhost:{api_port}"  # beats web/.env
    return api_env, web_env


def storage_of(api_port: int) -> str:
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{api_port}/health", timeout=3) as r:
            return str(json.load(r).get("storage", "?"))
    except Exception:  # noqa: BLE001 - info line only, never stop the launcher
        return "?"


def phone_info(web_port: int, api_port: int) -> None:
    ip = lan_ipv4()
    if ip:
        say(f"PHONE: http://{ip}:{web_port}   (phone on the same Wi-Fi as this PC)")
    else:
        say("PHONE: no Wi-Fi/LAN IPv4 found. Join a Wi-Fi (or the phone's hotspot) and reopen SPDS phone.")
    storage = storage_of(api_port)
    note = {"supabase": "", "memory": "   (no Supabase keys in api/.env: data is lost on restart)"}
    say(f"storage={storage}{note.get(storage, '')}")
    say("Phone can't open it? Windows Firewall > Allow an app > Node.js: tick Private; Wi-Fi profile must be Private.")


def main() -> None:
    phone = "--phone" in sys.argv[1:]
    say(f"Project folder: {ROOT}")
    if not WEB.exists():
        sys.exit(f"[SPDS] Can't find {WEB}. Run make-shortcut.bat again from your repo folder.")
    update_code()
    npm = install_deps()
    det_env, det_line = setup_detector(dict(os.environ))

    api_port = free_port(8000)
    web_port = free_port(5173)
    web_url = f"http://localhost:{web_port}"

    api_env, web_env = build_envs(phone, api_port, web_url, dict(os.environ))
    api_env.pop("DETECTOR", None)  # det_env holds the normalised value (or none: blank must not reach the API)
    api_env.update(det_env)
    yolo = api_env.get("DETECTOR") == "yolo"
    say(det_line)
    api_cmd = [str(venv_python()), "-m", "uvicorn", "app.main:app", "--port", str(api_port), "--reload"]
    web_cmd = [npm, "run", "dev", "--", "--port", str(web_port), "--strictPort"] + (["--host"] if phone else [])
    if yolo:  # echo the API output through here so a startup error is seen at once (wait_api)
        api_env["PYTHONUNBUFFERED"] = "1"
        api_env["PYTHONIOENCODING"] = "utf-8"  # matches the utf-8 pipe below (Windows would write cp1252 / cp874)
        api = subprocess.Popen(api_cmd, cwd=API, env=api_env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                               text=True, encoding="utf-8", errors="replace")
        api_lines = tee_output(api)
    else:
        api = subprocess.Popen(api_cmd, cwd=API, env=api_env)
    procs = [api, subprocess.Popen(web_cmd, cwd=WEB, env=web_env)]
    try:
        say("Starting API and web...")
        api_err = None
        if yolo:
            say("loading model, first start can take a minute...")
            api_err = wait_api(f"http://127.0.0.1:{api_port}/health", YOLO_WAIT, api, api_lines)
            if api_err:
                say(f"The API did not start: {api_err}")
        if api_err is None and (yolo or wait_for(f"http://127.0.0.1:{api_port}/health")) and wait_for(web_url):
            say(f"OPEN: {web_url}   (login: any ID + password spds)")
            say("Live mode: edit code and the page updates by itself. Close this window to stop.")
            if phone:
                phone_info(web_port, api_port)
            webbrowser.open(web_url)
        elif api_err is None:  # a specific API error was already printed: no generic line after it
            say("The app did not start in time. Read the errors above.")
        while all(p.poll() is None for p in procs):
            time.sleep(1)
    except KeyboardInterrupt:
        pass
    finally:
        for p in procs:
            if p.poll() is None:
                p.terminate()


if __name__ == "__main__":
    main()
