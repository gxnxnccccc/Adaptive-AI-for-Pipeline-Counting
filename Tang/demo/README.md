# SPDS demo bundle (no Docker, no Node)

1. Install Python 3.12+ (tick "Add to PATH").
2. Download the repo (green Code button > Download ZIP, or `git clone`).
3. Open the `Tang/demo` folder and double-click **start.bat** (Mac/Linux: `./start.sh`).
4. Browser opens http://localhost:8000. Log in with any ID and the password `spds`.

First run installs packages (1-2 min), after that it starts in seconds. Close the window to stop.
Data lives in memory and is lost on restart. The detector is a mock.

`site/` is the built web app (rebuilt by Tang with `npm run build:demo` in `web/`). Don't edit it by hand.

## Tang's PC: one "SPDS" shortcut on the Desktop
- Make it **once**: double-click `make-shortcut.bat` (needs git, Python 3.12+, Node 20+). It puts an "SPDS" shortcut on the Desktop and removes the old `SPDS.exe`.
- Open the app = double-click **SPDS** on the Desktop. Every start it pulls the latest code (`git pull --ff-only`), installs changed packages, starts the API + web in live mode and opens the browser. New code = close the window and open SPDS again. Nothing to rebuild.
- Real model: put `best.pt` in `Tang/models/` (gitignored). The next start installs `api/requirements-model.txt` once (torch, several hundred MB) and prints `detector=yolo (models/best.pt)`; no file prints `detector=mock (no models/best.pt)`. A failed install prints a big WARNING and runs the mock; reopen to retry.
- A `DETECTOR` you set yourself in the environment is kept. With yolo the first start takes up to a minute (loading model); a startup error is shown at once instead of after a long wait.
- Moved or renamed the repo folder? Run `make-shortcut.bat` again.
- If it says "Could not update automatically", you have local edits or the branch moved: commit/stash them, then reopen.
- Phone: double-click **SPDS phone** (also made by `make-shortcut.bat`), then open the printed `PHONE: http://<PC IP>:<port>` on a phone on the same Wi-Fi. Only the web port is shared; the API stays on this PC (Vite proxies `/api`).
- Phone can't open it: Windows Firewall > Allow an app > Node.js, tick **Private**, and set the Wi-Fi profile to Private (guest/campus Wi-Fi may block it: use the phone's hotspot). Close the window when done.

| File | What |
|---|---|
| `make-shortcut.bat` | Makes the Desktop shortcut (once) |
| `SPDS-live.bat` + `spds_live.py` | What the shortcut runs |
| `start.bat` / `start.sh` + `site/` | Friends without git/Node |
