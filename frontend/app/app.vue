<script setup lang="ts">
import type { Player } from '~/composables/useApi'

const route = useRoute()
const router = useRouter()
const api = useApi()
const player = useState<Player | null>('player', () => null)
const isAuth = computed(() => route.path === '/login' || route.path === '/setup')
const navItems = [
  { label: 'Play', to: '/' },
  { label: 'Leaderboard', to: '/leaderboard' },
  { label: 'Account', to: '/settings' },
]

onMounted(async () => {
  try {
    player.value = await api<Player>('/auth/me')
  } catch {
    player.value = null
  }
})

async function signOut() {
  try { await api('/auth/logout', { method: 'POST' }) } catch { /* the cookie may already be gone */ }
  player.value = null
  await router.push('/login')
}
</script>

<template>
  <div class="app-shell">
    <header class="site-header">
      <div class="header-inner">
        <NuxtLink class="brand" to="/" aria-label="Twenty Questions Field Club home">
          <span class="brand-orbit" aria-hidden="true" />
          <span class="brand-name">TWENTY QUESTIONS<small>FIELD CLUB · EST. TODAY</small></span>
        </NuxtLink>

        <nav v-if="player && !isAuth" class="nav-links" aria-label="Main navigation">
          <NuxtLink v-for="item in navItems" :key="item.to" :to="item.to" class="nav-link" :class="{ active: route.path === item.to }">
            {{ item.label }}
          </NuxtLink>
        </nav>
        <div v-else class="header-actions">
          <NuxtLink v-if="!isAuth" class="header-signin" to="/login">Sign in <span aria-hidden="true">↗</span></NuxtLink>
          <NuxtLink v-else class="header-signin" to="/login">Curiosity Club</NuxtLink>
        </div>

        <div v-if="player && !isAuth" class="header-actions">
          <div class="header-player">
            <span class="player-avatar">{{ player.username.slice(0, 1).toUpperCase() }}</span>
            <span class="player-meta"><b>{{ player.username }}</b><small>{{ player.player_id }}</small></span>
          </div>
          <button class="btn btn-quiet btn-small" type="button" @click="signOut">Sign out</button>
        </div>
      </div>
    </header>

    <NuxtPage />

    <footer v-if="!isAuth" class="site-footer">
      <span>Ask well. Think sideways.</span>
      <span>One secret · twenty questions · no rush</span>
    </footer>
  </div>
</template>
