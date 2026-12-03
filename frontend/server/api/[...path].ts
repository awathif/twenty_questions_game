import { isAllowedApiRequest } from '../utils/proxyPolicy.js'

export default defineEventHandler((event) => {
  const path = getRouterParam(event, 'path') || ''
  const method = getMethod(event)
  if (!isAllowedApiRequest(method, path)) {
    throw createError({ statusCode: 404, statusMessage: 'API route is not allowed through this proxy.' })
  }

  const config = useRuntimeConfig(event)
  const upstream = String(config.apiInternalBase).replace(/\/+$/, '')
  const search = getRequestURL(event).search
  const target = `${upstream}/api/${path}${search}`

  return proxyRequest(event, target, {
    headers: getProxyRequestHeaders(event),
  })
})
