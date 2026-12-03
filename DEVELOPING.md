# Developer guide

## Get the code

- Collaborator: the repository owner invites you through GitHub **Settings → Collaborators**; accept, then clone the repository.
- Outside contributor: fork it, clone your fork, and open a pull request to the original repository.

The current folder has not been connected to a GitHub remote yet. Do not invent or publish a repository URL; set the real origin before a release.

## Run from source

Requirements: Python 3.12, Node.js 22 LTS (20.19+ supported), and PostgreSQL only when using the developer PostgreSQL mode.

1. Copy the blank template and add your own OpenAI key/model. Never share `.env`.

   | PowerShell | Linux |
   |---|---|
   | `Copy-Item .env.example .env` | `cp .env.example .env` |

2. Backend environment: the default is SQLite (`DB_DIALECT=sqlite`) in the user data directory. To use a developer PostgreSQL database, set `DB_DIALECT=postgresql` and provide `DB_HOST`, `DB_PORT`, `DB_NAME`, `DB_USER`, and `DB_PASSWORD`, or a PostgreSQL `DATABASE_URL`. The API applies `schema.sql` and verifies the connection during startup.

3. Install Python dependencies once:

   | PowerShell | Linux |
   |---|---|
   | `py -3.12 -m venv .venv` | `python3.12 -m venv .venv` |
   | `\.venv\Scripts\python.exe -m pip install -r requirements.txt` | `.venv/bin/python -m pip install -r requirements.txt` |

4. Terminal 1, from the repository root:

   ```sh
   python -m uvicorn api:app --reload --host 127.0.0.1 --port 8401
   ```

5. Terminal 2:

   ```sh
   cd frontend
   npm ci
   npm run dev
   ```

6. Open <http://127.0.0.1:3010>. The browser calls the same-origin `/api` route; Nuxt’s server-side allow-listed proxy forwards it to `http://127.0.0.1:8401`. Do not point browser code directly at the database or OpenAI.

## Tests and checks

From the repository root:

```sh
python -m pytest -q
```

From `frontend/`:

```sh
npm test
npm run typecheck
npm run build
```

Tests use temporary SQLite databases, mocked model calls, and synthetic settings; they do not call OpenAI or send mail. PostgreSQL integration was verified separately against the configured developer database. The installer workflow runs on its own OS runner; PyInstaller does not cross-compile.

## Build player installers

The deliverable is one Windows installer and one Linux AppImage. Installers are not committed; a tagged GitHub release builds and attaches them.

- Windows 10/11 x64: install Inno Setup, activate a Python 3.12 environment with `requirements.txt`, then run `powershell -ExecutionPolicy Bypass -File installer/build-windows.ps1 -Version 1.0.0`.
- Ubuntu 22.04+/Debian 12+ x64: install `appimagetool`, activate Python 3.12 with `requirements.txt`, then run `bash installer/build-linux.sh 1.0.0`.
- Both scripts run `npm ci`, `npm run generate`, bundle Python/backend/static files with PyInstaller, and write the installer into ignored `dist/`.
- Release automation is `.github/workflows/release.yml`; pushing a `v*` tag builds on Windows and Ubuntu and attaches the files to the GitHub Release.

Test each release artifact on a clean Windows/Linux system with no Python, Node.js, or Docker. Verify the first-run key setup, a full round, persisted account/game data after restart, and data-preserving uninstall.

## Cost and speed report (paid)

`twenty/report.py` makes live OpenAI calls. It plays a fixed 20-move game with 19 model calls per run. Set `OPENAI_MODEL`, `OPENAI_PRICE_INPUT_PER_M`, and `OPENAI_PRICE_OUTPUT_PER_M` in `.env`; run `python -m twenty.report --runs 20` and answer its `Continue?` prompt only when you approve the estimated spend. Do not run `--yes` casually.

Copy the generated `reports/cost_report_*.md` and `.csv` to `submission/cost_report.md` and `submission/cost_report.csv`. Write `submission/estimate.md` with the actual model/date/prices, measured average and p95 latency, average cost and 100/1000-game calculations, plus one cost/latency improvement idea. The current submission report is explicitly marked pending because no paid benchmark has been run.

## Working rules

1. Create a feature branch; never work directly on `main`.
2. Keep commits small and run tests before opening a pull request.
3. Never commit `.env`, generated reports, user data, installer output, API keys, passwords, or test accounts.
4. Run these checks before pushing; both should print nothing:

   ```powershell
   git ls-files | Select-String -Pattern '(^|/)\.env$'
   git grep -n -I -E 'sk-[A-Za-z0-9_-]{20,}'
   ```

## Where code lives

| Change | Files |
|---|---|
| Secrets/facts and rules | `twenty/rules.py` |
| LangGraph graph and host prompts | `twenty/graph.py`, `twenty/models.py` |
| OpenAI client and token/call meter | `twenty/llm.py`, `twenty/meter.py` |
| Browser API, auth, setup and routing | `api.py`, `game_service.py` |
| SQLite/PostgreSQL schema and adapters | `database.py`, `postgres_database.py`, `schema.sql` |
| Local player settings | `twenty/settings.py`, `/api/setup/*`, `frontend/app/pages/setup.vue` |
| Nuxt API proxy/allow-list | `frontend/server/api/[...path].ts`, `frontend/server/utils/proxyPolicy.js` |
| Player pages and outcome effects | `frontend/app/pages/`, `frontend/app/assets/css/main.css` |
| Installer launcher/build scripts | `installer/`, `.github/workflows/release.yml` |
