# Twenty Questions — Field Club

A solo Twenty Questions game: the host chooses a secret from ten animals, foods, places, and objects. Ask yes/no questions, use one hint after ten moves, or make a direct guess. You have twenty moves; solve it to win, or the host reveals the answer. Accounts, saved rounds, and wins on the leaderboard are persisted.

## Players: download, install, play

**Downloads:** the Windows and Linux installers are built by the release workflow and attached to GitHub Releases after this workspace is published. No GitHub remote or release URL is configured in this folder yet.

1. Download `TwentyQuestions-Setup-<version>.exe` on Windows 10/11, or `TwentyQuestions-<version>.AppImage` on supported 64-bit Linux.
2. On Windows, double-click the `.exe` and follow Next/Finish. On Linux, run `chmod +x ~/Downloads/TwentyQuestions-<version>.AppImage`, then double-click it. Windows may warn that the app is unsigned: choose **More info → Run anyway**.
3. Open **Twenty Questions Field Club** from the Start menu, desktop shortcut, or applications menu.
4. On first run, enter your own OpenAI API key and press **Test key**. The game makes one short test request. OpenAI bills your account for that request and later question/hint calls. The model is prefilled and can be changed under Advanced.
5. Email is optional. Add an email and its app password only if you want password-reset mail. Without email, the game works but a forgotten password cannot be recovered. Do not use your normal email password.
6. Create an account and play. Type a question and press Enter/Ask; choose **Make a guess** for a direct guess; the hint unlocks after ten moves.

![The first-run settings screen asks for an OpenAI key and optional password-recovery email.](docs/first-run-settings.png)

The key is stored in the local user settings file, not the installer or browser. It is never returned to the page and is shown only as a masked last-four value in Settings. Installed game data uses SQLite under the user profile. Windows data/settings are in `%APPDATA%\TwentyQuestions`; Linux game data is in `~/.local/share/twenty-questions` and settings in `~/.config/twenty-questions`.

**Uninstall:** Windows asks whether to remove saved data (default **No**). Deleting the Linux AppImage removes the program but keeps data; to remove the local profile too, delete `~/.local/share/twenty-questions` and `~/.config/twenty-questions` (or run `installer/uninstall-linux.sh` from a source checkout).

**Measured AI cost:** not yet reported. Do not treat a guess as measured cost; see `DEVELOPING.md` for the opt-in paid report.

### Troubleshooting

- **API or developer database will not connect:** start FastAPI from the project root (`python -m uvicorn api:app --host 127.0.0.1 --port 8401`) and check `http://127.0.0.1:3010/api/health`. For PostgreSQL, set `DB_DIALECT=postgresql`, verify the host/port/database/user/password, and give that database user permission to create tables and indexes; the API applies `schema.sql` at startup.
- **The page does not open:** keep the launcher window open and use **Open game**. It selects a free local port if the usual one is busy.
- **Key rejected / no AI response:** Account → **Open game settings**, re-enter the key, and press **Test key**. Check OpenAI API access and billing.
- **Forgot password is off:** configure and test an email app password in Settings.
- **Change your key/model:** Account → **Open game settings**.

See [`DEVELOPING.md`](DEVELOPING.md) for source setup, tests, PostgreSQL mode, report generation, installer builds, and collaboration workflow. See [`ARCHITECTURE.md`](ARCHITECTURE.md) for the real request path.

## Developer quick start


Prerequisites for source: Python 3.12 and Node.js 22 LTS (Node 20.19+ is supported).

1. Install the backend dependencies from this folder:

   ```sh
   python -m venv .venv
   # Windows PowerShell: .venv\Scripts\Activate.ps1
   # macOS/Linux: source .venv/bin/activate
   python -m pip install -r requirements.txt
   ```

2. Keep the existing `.env` file or create one from `.env.example`. The AI host needs a valid `OPENAI_API_KEY` and `OPENAI_MODEL`.

3. Start the API in this folder:

   ```sh
   python -m uvicorn api:app --reload --host 127.0.0.1 --port 8401
   ```

4. In a second terminal:

   ```sh
   cd frontend
   npm install
   npm run dev
   ```

5. Open <http://127.0.0.1:3010>. The Nuxt dev server proxies only allowed `/api` routes to the local FastAPI server at <http://127.0.0.1:8401>. The backend is bound to loopback and its docs are at <http://127.0.0.1:8401/docs>.

## Account and password recovery

- The API allocates a permanent `QST-XXXX-XXXX` player ID. Email and usernames are case-insensitively unique; the ID cannot be changed.
- Sign-in uses an HttpOnly cookie. Passwords are hashed with scrypt.
- Password reset requires email plus an app password configured in the first-run Settings screen. Without that, the login page says reset is off; in development mode the API returns a one-time test token instead of mailing.
- Account settings support username changes, authenticated password changes, and reopening the local OpenAI/email settings screen.

## Configuration

Use your local `.env` for developer secrets; `.env.example` is only a blank template.

- `DB_DIALECT=sqlite` is the embedded player default. The installed launcher sets it explicitly and places `game.sqlite3` in the user data folder.
- Developer PostgreSQL is opt-in with `DB_DIALECT=postgresql` (or auto-selected when PostgreSQL host/name settings are supplied and no SQLite override is present). Set `DATABASE_URL` or `DB_HOST`, `DB_PORT`, `DB_NAME`, `DB_USER`, and `DB_PASSWORD`; API startup connects and applies `schema.sql`.
- `DATABASE_PATH` overrides the SQLite file path; if omitted, the app uses `%APPDATA%\TwentyQuestions\game.sqlite3` on Windows or `~/.local/share/twenty-questions/game.sqlite3` on Linux.
- `SESSION_SECRET` is optional; if omitted, a random local secret is written outside the install folder with owner-only permissions.
- `FRONTEND_ORIGINS` — comma-separated browser origins allowed by CORS.
- `APP_ENV=production` and `COOKIE_SECURE=true` behind HTTPS.
- `SMTP_HOST`, `SMTP_PORT`, `SMTP_USERNAME`, `SMTP_PASSWORD`, `SMTP_FROM`, `SMTP_STARTTLS`, `SMTP_SSL`, and `PUBLIC_FRONTEND_URL` to send password reset email.
- `NUXT_PUBLIC_API_BASE=/api` keeps browser calls same-origin; `NUXT_API_INTERNAL_BASE` is the Nuxt server’s FastAPI upstream (default `http://127.0.0.1:8401`).

Do not commit `.env`, `data/`, or SMTP credentials. Configure email and strong session secrets before exposing a production deployment.

## What is persisted

Installed players use SQLite under their profile; developers can point the same API at PostgreSQL. Accounts, reset-token hashes/expiry, and complete game snapshots are stored in the selected database. The API returns only the public view; the secret answer is withheld until the game ends. API startup creates PostgreSQL tables from `schema.sql`. The public leaderboard ranks solved cases by wins, then by fewest questions.

## Tests

Run backend tests from this folder:

```sh
python -m unittest discover -s tests -v
```

Build/typecheck the Nuxt app from `frontend/`:

```sh
npm test
npm run typecheck
npm run build
```
