import assert from 'node:assert/strict'
import test from 'node:test'

import { isAllowedApiRequest } from '../server/utils/proxyPolicy.js'

test('allows only documented auth, game, account, and leaderboard operations', () => {
  const allowed = [
    ['POST', '/auth/register'], ['POST', '/auth/login'], ['GET', '/auth/me'],
    ['POST', '/game/new'], ['POST', '/game/turn'], ['GET', '/game/current'],
    ['PATCH', '/account/username'], ['PATCH', '/account/password'], ['GET', '/leaderboard'],
  ]
  for (const [method, path] of allowed) assert.equal(isAllowedApiRequest(method, path), true, `${method} ${path}`)
})

test('rejects unlisted paths and method/path mismatches', () => {
  assert.equal(isAllowedApiRequest('DELETE', '/auth/me'), false)
  assert.equal(isAllowedApiRequest('POST', '/admin/users'), false)
  assert.equal(isAllowedApiRequest('GET', '/account/password'), false)
})
