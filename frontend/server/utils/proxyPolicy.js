const allowed = new Set([
  'GET /health',
  'POST /auth/register', 'POST /auth/login', 'POST /auth/logout',
  'GET /auth/me', 'POST /auth/forgot-password', 'POST /auth/reset-password',
  'PATCH /account/username', 'PATCH /account/password',
  'GET /leaderboard', 'GET /game/current',
  'POST /game/new', 'POST /game/turn',
  'GET /setup/status', 'POST /setup/test-key', 'POST /setup/test-email', 'POST /setup/save',
])

/** @param {string} method @param {string} path */
export function isAllowedApiRequest(method, path) {
  const normalized = `/${String(path).replace(/^\/+/, '').replace(/^api\//, '').replace(/\/+$/, '')}`
  return allowed.has(`${String(method).toUpperCase()} ${normalized}`)
}
