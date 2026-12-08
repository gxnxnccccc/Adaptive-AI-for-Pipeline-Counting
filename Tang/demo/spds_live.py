"""SPDS live launcher: update the code, start API + web (live reload), open the browser.

Open it with the "SPDS" Desktop shortcut (made once by make-shortcut.bat), which runs SPDS-live.bat.
Steps every start:
  1. git pull --ff-only (current branch). Local edits or a diverged branch: warn, keep current code.
  2. npm install when web/package-lock.json changed; pip install when api/requirements.txt changed.
  3. API (DEMO_MEMORY, uvicorn --reload) + Vite dev server, each on the first free port.
  4. Wait until the page answers, then open it. Close the window (or Ctrl+C) to stop both.
--phone ("SPDS phone" shortcut, SPDS-phone.bat): Vite also listens on the LAN and proxies /api + /health
to the API (SPDS_API_PROXY, see web/vite.config.ts); the API itself stays on 127.0.0.1. Prints the phone URL.
Standard library only: any Python 3.12+ can run it, no venv needed.
"""

from __future__ import annotations

import hashlib
import ipaddress
import json
import os
import shutil
import socket
import subprocess
import sys
import time
import urllib.request
import webbrowser
from pathlib import Path

WIN = os.name == "nt"
ROOT = Path(__file__).resolve().parents[2]
TANG = ROOT / "Tang"
WEB = TANG / "web"
API = TANG / "api"
STAMPS = TANG / "demo" / ".live-stamps.json"  # gitignored: last installed lock hashes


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
        run([base, "-m", "venv", str(API / ".venv")], API)
    req = file_hash(API / "requirements.txt")
    if stamps.get("api") != req:
        say("API packages changed: pip install...")
        run([str(py), "-m", "pip", "install", "-q", "-r", "requirements.txt"], API)
        stamps["api"] = req

    STAMPS.write_text(json.dumps(stamps))
    return npm


def venv_python() -> Path:
    return API / ".venv" / ("Scripts/python.exe" if WIN else "bin/python")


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
        except Exception:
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

    api_port = free_port(8000)
    web_port = free_port(5173)
    web_url = f"http://localhost:{web_port}"

    api_env, web_env = build_envs(phone, api_port, web_url, dict(os.environ))
    web_cmd = [npm, "run", "dev", "--", "--port", str(web_port), "--strictPort"] + (["--host"] if phone else [])
    procs = [
        subprocess.Popen(
            [str(venv_python()), "-m", "uvicorn", "app.main:app", "--port", str(api_port), "--reload"],
            cwd=API,
            env=api_env,
        ),
        subprocess.Popen(web_cmd, cwd=WEB, env=web_env),
    ]
    try:
        say("Starting API and web...")
        if wait_for(f"http://127.0.0.1:{api_port}/health") and wait_for(web_url):
            say(f"OPEN: {web_url}   (login: any ID + password spds)")
            say("Live mode: edit code and the page updates by itself. Close this window to stop.")
            if phone:
                phone_info(web_port, api_port)
            webbrowser.open(web_url)
        else:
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
