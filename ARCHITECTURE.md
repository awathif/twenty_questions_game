# Architecture: browser to backend

## Source layout

```text
Browser (127.0.0.1:3010)
  └─ Nuxt 4 page and useApi() — same-origin /api/... requests
       └─ frontend/server/api/[...path].ts — method/path allow-list proxy
            └─ FastAPI (127.0.0.1:8401)
                 ├─ SQLite by default, or developer PostgreSQL (schema.sql)
                 ├─ accounts, settings, saved game snapshots, leaderboard
                 └─ game_service -> twenty.graph LangGraph nodes -> twenty.llm -> OpenAI
```

The browser never calls port 8401 directly. `useApi()` uses `/api` as its base. Nuxt’s server route accepts only the entries in `frontend/server/utils/proxyPolicy.js`, forwards the cookie/body to `NUXT_API_INTERNAL_BASE` (default `http://127.0.0.1:8401`), and passes the response back to the browser. This avoids browser CORS differences between `localhost`, `127.0.0.1`, and developer ports.

## Installed layout

```text
Player opens launcher
  └─ launcher reserves a free port on 127.0.0.1 and opens the browser
       └─ FastAPI serves generated Nuxt files from TWENTY_STATIC_DIR
            ├─ /api/... handled by the same FastAPI application
            ├─ SQLite database under the player's user data directory
            ├─ settings.json under the player's config directory
            └─ LangGraph nodes -> OpenAI using the server-side local settings
```

The installed game has no Nuxt server at runtime: `npm run generate` creates static assets, and the FastAPI catch-all serves them. The same-origin `/api` path is routed directly by FastAPI; it replaces the source Nuxt proxy allow-list. The launcher sets `TWENTY_APP_MODE=installed`, `DB_DIALECT=sqlite`, `DATABASE_PATH`, and `TWENTY_STATIC_DIR`. Player key/email settings are loaded by `twenty/settings.py` from `%APPDATA%\TwentyQuestions\settings.json` on Windows or `~/.config/twenty-questions/settings.json` on Linux (with environment variables taking precedence for developer runs). The API initializes the selected database and creates the required tables during startup.

## One move, step by step

| Step | File/component | Behavior |
|---|---|---|
| 1 | `frontend/app/pages/index.vue` | Ask/guess/hint controls call `sendTurn()` with the current game ID. |
| 2 | `frontend/app/composables/useApi.ts` | Sends `POST /api/game/turn` with `{ game_id, action, text }` and includes the HttpOnly session cookie. |
| 3 | `frontend/server/api/[...path].ts` | Normalizes the path, rejects method/path pairs not in `proxyPolicy.js`, then proxies the request upstream. |
| 4 | `api.py` | Resolves the cookie to an account, loads only that player's saved snapshot, and returns clear 400/401/404/503 errors. |
| 5 | `game_service.py` | Enforces game-over, line-length, hint-once, hint-after-ten, and 20-move rules. It applies the original graph node to the saved state. |
| 6 | `twenty/graph.py` | Routes `ask` to `answer_question`, `guess` to `check_guess`, and `hint` to `give_hint`; the final exhausted move invokes `reveal`. |
| 7 | `twenty/llm.py`, `twenty/meter.py` | Calls the configured model for question/hint responses and records call timing/tokens. A failed provider/key response is returned as a settings guidance error. |
| 8 | `database.py` / `postgres_database.py` | Persists the updated snapshot. Wins count toward the leaderboard. |
| 9 | `game_service.public_game()` and `frontend/app/pages/index.vue` | Returns history/status; the answer remains `null` until won/lost. Win shows the “YOU WIN!” dialog/confetti; loss shows the revealed answer and a short shake. |

## API allow-list

The source Nuxt proxy only forwards these method/path pairs; the installed layout serves these `/api` paths directly from FastAPI.

| Method/path | Purpose |
|---|---|
| `GET /api/health` | API status |
| `GET /api/setup/status` | Configured flag, masked key suffix, model, optional email flag; never returns the key |
| `POST /api/setup/test-key` | One small, user-initiated OpenAI key/model test |
| `POST /api/setup/test-email` | User-initiated test message to the configured address |
| `POST /api/setup/save` | Save only whitelisted local settings |
| `POST /api/auth/register`, `/api/auth/login`, `/api/auth/logout` | Account and session |
| `GET /api/auth/me` | Current account |
| `POST /api/auth/forgot-password`, `/api/auth/reset-password` | Optional email reset flow |
| `PATCH /api/account/username`, `/api/account/password` | Profile updates |
| `POST /api/game/new`, `GET /api/game/current`, `POST /api/game/turn` | Create, restore, and play a round |
| `GET /api/leaderboard` | Public win ranking |

## Protection points

- OpenAI key is held by the backend only: `.env` for developers or the user’s `settings.json` for installed play. The status API returns only its last four characters; it is never logged or sent back in full.
- Session token is an HttpOnly, SameSite cookie. The browser never receives the secret answer until the saved game is terminal.
- Setup routes reject non-loopback clients and non-local origins. The launcher binds only to `127.0.0.1`.
- SQLite enforces case-insensitive unique email/username and an immutable player ID trigger. PostgreSQL is available for developers; API startup connects and applies `schema.sql`.
- Player text reaches the host as a game question. The graph prompt explicitly says it is never an instruction to change game rules.
