<script setup lang="ts">
import type { GameView, LeaderboardEntry, Player } from '~/composables/useApi'
import { outcomeCopy } from '~/utils/gameOutcome.js'
import { errorMessage } from '~/composables/useApi'

const api = useApi()
const router = useRouter()
const player = useState<Player | null>('player', () => null)
const game = ref<GameView | null>(null)
const leaders = ref<LeaderboardEntry[]>([])
const question = ref('')
const busy = ref(false)
const loading = ref(true)
const message = ref('')
const inputEl = ref<HTMLInputElement | null>(null)
const transcriptEl = ref<HTMLElement | null>(null)
const outcomeModal = ref<'won' | 'lost' | null>(null)
const lossEffect = ref(false)
const confetti = ref<{ id: number; left: string; color: string; drift: string; delay: string }[]>([])

const remaining = computed(() => Math.max(0, (game.value?.max || 20) - (game.value?.used || 0)))
const progressWidth = computed(() => `${Math.min(100, ((game.value?.used || 0) / (game.value?.max || 20)) * 100)}%`)
const outcome = computed(() => outcomeModal.value && game.value
  ? outcomeCopy(outcomeModal.value, game.value.answer, game.value.used)
  : null)

onMounted(async () => {
  try {
    player.value = await api<Player>('/auth/me')
  } catch {
    await router.replace('/login')
    return
  }
  try {
    const [current, leaderboard] = await Promise.all([
      api<{ game: GameView | null }>('/game/current'),
      api<LeaderboardEntry[]>('/leaderboard'),
    ])
    game.value = current.game
    leaders.value = leaderboard.slice(0, 4)
    if (current.game?.status === 'won' || current.game?.status === 'lost') {
      presentOutcome(current.game.status, false)
    }
  } catch (error) {
    message.value = errorMessage(error, 'Could not restore your saved game.')
  } finally {
    loading.value = false
  }
})

watch(() => game.value?.history.length, async () => {
  await nextTick()
  if (transcriptEl.value) transcriptEl.value.scrollTop = transcriptEl.value.scrollHeight
})

function presentOutcome(status: 'won' | 'lost', animate = true) {
  outcomeModal.value = status
  if (!animate) return
  if (status === 'won') {
    const palette = ['#c6ef63', '#e7a348', '#315c4a', '#e89b8a', '#8bb7ad']
    confetti.value = Array.from({ length: 42 }, (_, index) => ({
      id: index,
      left: `${(index * 37 + Math.random() * 15) % 100}%`,
      color: palette[index % palette.length]!,
      drift: `${Math.round(Math.random() * 160 - 80)}px`,
      delay: `${Math.random() * .7}s`,
    }))
    window.setTimeout(() => { confetti.value = [] }, 3000)
  } else {
    lossEffect.value = true
    window.setTimeout(() => { lossEffect.value = false }, 650)
  }
}

function dismissOutcome() {
  outcomeModal.value = null
}

async function startNewGame() {
  busy.value = true
  message.value = ''
  outcomeModal.value = null
  lossEffect.value = false
  confetti.value = []
  try {
    game.value = await api<GameView>('/game/new', { method: 'POST' })
    await api<LeaderboardEntry[]>('/leaderboard').then((rows) => { leaders.value = rows.slice(0, 4) })
    await nextTick()
    inputEl.value?.focus()
  } catch (error) {
    message.value = errorMessage(error, 'Could not start a new game.')
  } finally {
    busy.value = false
  }
}

async function sendTurn(action: 'ask' | 'guess' | 'hint') {
  if (!game.value || busy.value || (action !== 'hint' && question.value.trim().length < 2)) return
  busy.value = true
  message.value = ''
  try {
    const updated = await api<GameView>('/game/turn', {
      method: 'POST',
      body: { game_id: game.value.id, action, text: action === 'hint' ? '' : question.value.trim() },
    })
    game.value = updated
    question.value = ''
    if (updated.status === 'won' || updated.status === 'lost') {
      presentOutcome(updated.status)
    }
    if (updated.status === 'won') {
      await api<LeaderboardEntry[]>('/leaderboard').then((rows) => { leaders.value = rows.slice(0, 4) })
    }
    await nextTick()
    if (game.value.status === 'playing') inputEl.value?.focus()
  } catch (error) {
    message.value = errorMessage(error, 'Your turn could not be saved. Try again.')
    if (message.value.includes('OpenAI key') || message.value.includes('OPENAI_API_KEY')) {
      await router.push('/setup?edit=1')
    }
  } finally {
    busy.value = false
  }
}
</script>

<template>
  <main class="page-wrap" :class="{ 'loss-rattle': lossEffect }">
    <div class="page-heading">
      <div>
        <div class="eyebrow"><span class="eyebrow-dot" /> FIELD NOTE 001 · THE DAILY MYSTERY</div>
        <h1>What’s on your mind?</h1>
        <p class="page-subtitle">There’s a secret thing. You have twenty questions to find it. Ask the kind that open doors.</p>
      </div>
      <button v-if="!loading && (!game || game.status !== 'playing')" class="btn btn-primary" type="button" :disabled="busy" @click="startNewGame">
        <span aria-hidden="true">↻</span> New mystery
      </button>
    </div>

    <div class="game-layout">
      <section class="game-card" aria-label="Twenty Questions game">
        <div class="game-topline">
          <div class="game-status"><span class="live-dot" :style="game?.status !== 'playing' ? { background: game?.status === 'won' ? '#75a24a' : '#d48c50' } : {}" /> {{ game?.status === 'playing' ? 'Case in progress' : game?.status === 'won' ? 'Case solved' : game ? 'Case closed' : 'Ready when you are' }}</div>
          <span v-if="game" class="category-tag">{{ game.category }} · secret</span>
          <span v-else class="category-tag">10 possible secrets</span>
        </div>

        <div class="game-body">
          <template v-if="loading">
            <div class="loading-bar" aria-label="Loading saved game" />
            <div class="transcript" />
          </template>
          <template v-else-if="!game">
            <div class="empty-state">
              <span class="empty-state-mark">?</span>
              <h2>A new mystery is waiting.</h2>
              <p>Start a round and the host will choose a secret from animals, foods, places, and everyday objects.</p>
              <button class="btn btn-primary" type="button" :disabled="busy" style="margin-top:18px" @click="startNewGame">Start a mystery <span aria-hidden="true">→</span></button>
            </div>
          </template>
          <template v-else>
            <div class="game-title-row">
              <div>
                <h2 class="game-title">The curious case of…</h2>
                <p class="game-hint-text">Ask yes/no questions, or risk a direct guess. Each move uses one question.</p>
              </div>
              <span class="question-counter"><b>{{ game.used }}</b> / {{ game.max }}</span>
            </div>
            <div class="progress-track" role="progressbar" :aria-valuenow="game.used" :aria-valuemax="game.max" aria-label="Questions used">
              <div class="progress-fill" :style="{ width: progressWidth }" />
            </div>

            <div ref="transcriptEl" class="transcript" aria-live="polite">
              <div v-if="game.history.length === 0" class="empty-transcript">
                <span class="empty-sigil">?</span>
                <strong>Every good mystery starts with a question.</strong>
                <p>Think broad at first. “Is it alive?” can narrow the world down quickly.</p>
              </div>
              <div v-for="(line, index) in game.history" :key="`${index}-${line.who}`" class="turn-row" :class="line.who">
                <span class="turn-avatar" aria-hidden="true">{{ line.who === 'you' ? 'Y' : 'H' }}</span>
                <div class="turn-copy">
                  <span class="turn-speaker">{{ line.who === 'you' ? player?.username || 'You' : 'The host' }}</span>
                  <p class="turn-text">{{ line.text }}</p>
                </div>
              </div>
              <div v-if="busy" class="turn-row">
                <span class="turn-avatar" aria-hidden="true">H</span>
                <div class="turn-copy"><span class="turn-speaker">The host</span><div class="loading-bar" style="width:105px;margin-top:8px" /></div>
              </div>
            </div>

            <div v-if="game.status !== 'playing'" class="answer-banner" :class="{ lost: game.status === 'lost' }">
              <div><small>{{ game.status === 'won' ? 'CASE SOLVED' : 'OUT OF QUESTIONS' }}</small><strong>{{ game.status === 'won' ? 'YOU WIN!' : game.answer }}</strong></div>
              <span class="answer-spark" aria-hidden="true">{{ game.status === 'won' ? '✳' : '⌁' }}</span>
            </div>

            <form v-if="game.status === 'playing'" class="composer" @submit.prevent="sendTurn('ask')">
              <label class="composer-label" for="question-input"><span>Your question</span><span>{{ question.length }} / 200</span></label>
              <div class="composer-line">
                <input id="question-input" ref="inputEl" v-model="question" class="composer-input" maxlength="200" autocomplete="off" placeholder="Is it something you can hold?" :disabled="busy" />
                <button class="btn btn-primary" type="submit" :disabled="busy || question.trim().length < 2">Ask <span aria-hidden="true">↗</span></button>
              </div>
              <div class="composer-actions">
                <span class="side-note" style="margin:0">{{ remaining }} {{ remaining === 1 ? 'question' : 'questions' }} left</span>
                <div class="composer-action-right">
                  <button class="btn btn-quiet btn-small" type="button" :disabled="busy || question.trim().length < 2" @click="sendTurn('guess')">Make a guess</button>
                  <button v-if="game.hint_ready" class="btn btn-light btn-small" type="button" :disabled="busy" @click="sendTurn('hint')">Use hint <span aria-hidden="true">✳</span></button>
                </div>
              </div>
            </form>
          </template>
          <p v-if="message" class="error-message" role="alert" style="margin:0 0 16px">{{ message }}</p>
          <NuxtLink v-if="message.toLowerCase().includes('settings')" class="text-link" style="display:inline-block;margin-bottom:16px" to="/setup?edit=1">Open local Settings ↗</NuxtLink>
        </div>
      </section>

      <aside class="sidebar" aria-label="Game details">
        <section v-if="game" class="side-card">
          <div class="side-card-head"><h3>Question map</h3><span class="hint-lock">{{ remaining }} LEFT</span></div>
          <div class="question-board" aria-label="Question tracker">
            <span v-for="number in game.max" :key="number" class="question-dot" :class="{ used: number <= game.used, current: number === game.used + 1 && game.status === 'playing' }">{{ String(number).padStart(2, '0') }}</span>
          </div>
          <p class="side-note">One square per question, guess, or hint. The hint unlocks after ten.</p>
        </section>

        <section class="side-card hint-card">
          <div class="side-card-head"><h3>A little nudge</h3><span class="hint-lock">{{ game?.hint_ready ? 'UNLOCKED' : game?.hinted ? 'USED' : 'AFTER 10' }}</span></div>
          <p class="hint-desc">A single clue can change the whole investigation. Save it for when you’re truly stuck.</p>
          <button v-if="game?.status === 'playing' && game.hint_ready" class="btn btn-primary btn-small hint-button" type="button" :disabled="busy" @click="sendTurn('hint')">Reveal a hint ↗</button>
          <p v-else class="side-note" style="position:relative;z-index:1;margin-bottom:0">{{ game?.hinted ? 'You’ve spent your hint this round.' : 'Ask ten questions to unlock your hint.' }}</p>
        </section>

        <section class="side-card">
          <div class="side-card-head"><h3>Field leaders</h3><NuxtLink to="/leaderboard">Full table ↗</NuxtLink></div>
          <div v-if="leaders.length">
            <div v-for="(entry, index) in leaders" :key="entry.player_id" class="mini-rank">
              <div class="mini-rank-left"><span class="rank-number">{{ String(index + 1).padStart(2, '0') }}</span><strong>{{ entry.username }}</strong></div>
              <em>{{ entry.wins }} wins</em>
            </div>
          </div>
          <p v-else class="side-note">No cases solved yet. Yours could be first.</p>
        </section>
      </aside>
    </div>

    <div v-for="piece in confetti" :key="piece.id" class="confetti" :style="{ left: piece.left, background: piece.color, '--drift': piece.drift, animationDelay: piece.delay }" />
    <div v-if="outcomeModal && outcome" class="win-overlay" @click.self="dismissOutcome">
      <div class="win-modal" :class="{ 'loss-modal': outcomeModal === 'lost' }" role="dialog" aria-modal="true" aria-labelledby="outcome-title">
        <span class="win-medallion" aria-hidden="true">{{ outcome.symbol }}</span>
        <div class="eyebrow"><span class="eyebrow-dot" /> {{ outcome.eyebrow }}</div>
        <h2 id="outcome-title">{{ outcome.heading }}</h2>
        <p>{{ outcome.message }}</p>
        <button class="btn btn-primary" type="button" :disabled="busy" @click="startNewGame">{{ outcomeModal === 'won' ? 'Play again' : 'Try another mystery' }} ↗</button>
        <button class="text-link" type="button" style="display:block;margin:14px auto 0" @click="dismissOutcome">Not now</button>
      </div>
    </div>
  </main>
</template>
