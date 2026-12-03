<script setup lang="ts">
import type { LeaderboardEntry, Player } from '~/composables/useApi'
import { errorMessage } from '~/composables/useApi'

const api = useApi()
const player = useState<Player | null>('player', () => null)
const rows = ref<LeaderboardEntry[]>([])
const loading = ref(true)
const error = ref('')

onMounted(async () => {
  try {
    const [ranking, account] = await Promise.all([
      api<LeaderboardEntry[]>('/leaderboard'),
      api<Player>('/auth/me').catch(() => null),
    ])
    rows.value = ranking
    player.value = account
  } catch (reason) {
    error.value = errorMessage(reason, 'Could not load the leaderboard.')
  } finally {
    loading.value = false
  }
})

function medalClass(index: number) {
  return index < 3 ? ['first', 'second', 'third'][index] : ''
}
</script>

<template>
  <main class="page-wrap">
    <div class="page-heading">
      <div>
        <div class="eyebrow"><span class="eyebrow-dot" /> THE FIELD REGISTER</div>
        <h1>Sharp eyes, noted.</h1>
        <p class="page-subtitle">Players ranked by solved cases. Ties go to the fewest questions used.</p>
      </div>
      <NuxtLink v-if="player" class="btn btn-primary" to="/">Return to your case ↗</NuxtLink>
      <NuxtLink v-else class="btn btn-light" to="/login">Join the field ↗</NuxtLink>
    </div>

    <section class="leaderboard-card" aria-label="Leaderboard">
      <div class="leaderboard-head"><span>Rank</span><span>Player</span><span>Cases solved</span><span>Questions used</span></div>
      <div v-if="loading" class="empty-state" style="min-height:170px"><div class="loading-bar" /></div>
      <div v-else-if="error" class="empty-state"><span class="empty-state-mark">!</span><h2>Couldn’t reach the register.</h2><p>{{ error }}</p></div>
      <div v-else-if="!rows.length" class="empty-state">
        <span class="empty-state-mark">✳</span>
        <h2>The register is still blank.</h2>
        <p>Every great streak starts with a first solved case. Be the one who gets it started.</p>
        <NuxtLink class="btn btn-primary" style="margin-top:17px" :to="player ? '/' : '/login'">{{ player ? 'Start a mystery' : 'Create an account' }} →</NuxtLink>
      </div>
      <div v-else>
        <div v-for="(entry, index) in rows" :key="entry.player_id" class="leader-row" :class="{ mine: player?.player_id === entry.player_id }">
          <span class="rank-medal" :class="medalClass(index)">{{ String(index + 1).padStart(2, '0') }}</span>
          <div class="leader-player">
            <span class="player-avatar">{{ entry.username.slice(0, 1).toUpperCase() }}</span>
            <span class="leader-name"><strong>{{ entry.username }} <span v-if="player?.player_id === entry.player_id" style="color:#82906d">· YOU</span></strong><small>{{ entry.player_id }}</small></span>
          </div>
          <span class="leader-value">{{ entry.wins }}</span>
          <span class="leader-value">{{ entry.questions_used }}</span>
        </div>
      </div>
    </section>
    <p class="side-note" style="margin-top:13px">The rankings update whenever a case is solved. Only completed wins count.</p>
  </main>
</template>
