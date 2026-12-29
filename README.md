# Adaptive AI for Pipeline Counting (RAI Capstone)

Photograph a stack of steel pipes, get a count, correct it, and keep the record.

Building a client? See the [API guide](docs/api-guide.md).

The detector is the team's YOLO model when `models/best.pt` is present (gitignored). Without it the app uses an OpenCV circle finder as a stand-in (mock).

| Folder | What |
|---|---|
| `api/` | FastAPI backend. API docs at `http://localhost:8000/docs` when running. See [api/README.md](api/README.md) |
| `web/` | Web app (Vite, React, TypeScript, Tailwind): login, new detection, records, dashboard |
| `demo/` | Launchers and the built web app. See [demo/README.md](demo/README.md) |
| `docs/` | **[Future improvements](docs/FUTURE-IMPROVEMENTS.md)**, [API guide](docs/api-guide.md), [API contract](docs/api-contract.md), [CI/CD](docs/ci-cd.md), [requirements](docs/requirements.md), [tech stack](docs/tech-stack.md), screen designs, source material |

## Run with Docker
```bash
git clone https://github.com/gxnxnccccc/Adaptive-AI-for-Pipeline-Counting
cd Adaptive-AI-for-Pipeline-Counting
docker compose up --build
```
Open http://localhost:8080 and log in with any ID and the password `spds`.

Data is kept in memory and is lost when the containers restart. To use Supabase instead, put the keys in `api/.env` and uncomment the `env_file` lines in `docker-compose.yml`.

One container instead of two: `docker build -t spds . && docker run -p 127.0.0.1:8000:8000 spds`, then http://localhost:8000.

## Run without Docker
- **Bundle (Python 3.12+ only):** double-click `demo/start.bat` (Mac/Linux: `demo/start.sh`), then open http://localhost:8000.
- **Windows with git and Node 20+:** run `demo/make-shortcut.bat` once, then open **SPDS** from the Desktop.
- **Manual (development):**

```bash
# terminal 1: API
cd api
python -m venv .venv
.venv/Scripts/pip install -r requirements-dev.txt # runtime + test tools. macOS/Linux: .venv/bin/pip
cp .env.example .env                              # optional: Supabase keys. The API starts without them
.venv/Scripts/python -m uvicorn app.main:app --port 8000

# terminal 2: web
cd web
npm install
cp .env.example .env                              # VITE_API_URL=http://localhost:8000
npm run dev                                       # http://localhost:5173
```

The login (password `spds`) is a placeholder, not security: the API itself has no authentication.

## Checks
```bash
cd api && .venv/Scripts/python -m pytest && .venv/Scripts/python -m ruff check .
cd web && npx vitest run
api/.venv/Scripts/python -m pytest demo/tests -q   # from the repo root
```

## Older plan files
Some documents and code comments cite `docs/plans/...`, `decisions.md` or `problem-log.md`. Those were removed in the restructure. Read one with `git show pre-restructure:Tang/docs/<file>`.
