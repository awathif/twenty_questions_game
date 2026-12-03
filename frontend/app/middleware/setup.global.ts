export default defineNuxtRouteMiddleware(async (to) => {
  if (import.meta.server || to.path === '/setup') return
  try {
    const api = useApi()
    const status = await api<{ configured: boolean }>('/setup/status')
    if (!status.configured) return navigateTo('/setup')
  } catch {
    // Keep navigation available when the API is offline; its status will surface on the page.
  }
})
