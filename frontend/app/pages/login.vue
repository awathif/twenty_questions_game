<script setup lang="ts">
import type { Player } from '~/composables/useApi'
import { errorMessage } from '~/composables/useApi'

const api = useApi()
const router = useRouter()
const route = useRoute()
const player = useState<Player | null>('player', () => null)
const emailConfigured = ref(false)
const mode = ref<'login' | 'register' | 'forgot' | 'reset'>('login')
const busy = ref(false)
const error = ref('')
const notice = ref('')
const resetToken = ref('')
const form = reactive({ email: '', username: '', password: '', currentPassword: '', newPassword: '' })

onMounted(async () => {
  const token = typeof route.query.token === 'string' ? route.query.token : ''
  if (token) {
    resetToken.value = token
    mode.value = 'reset'
  }
  try {
    const setup = await api<{ email_configured: boolean }>('/setup/status')
    emailConfigured.value = setup.email_configured
  } catch { /* setup status will be shown by the server if offline */ }
  try {
    player.value = await api<Player>('/auth/me')
    if (player.value) await router.replace('/')
  } catch { /* signed out */ }
})

function changeMode(next: typeof mode.value) {
  mode.value = next
  error.value = ''
  notice.value = ''
}

async function submitLogin() {
  busy.value = true
  error.value = ''
  try {
    player.value = await api<Player>('/auth/login', {
      method: 'POST', body: { email: form.email, password: form.password },
    })
    await router.push('/')
  } catch (reason) {
    error.value = errorMessage(reason, 'Could not sign in.')
  } finally { busy.value = false }
}

async function submitRegistration() {
  busy.value = true
  error.value = ''
  try {
    player.value = await api<Player>('/auth/register', {
      method: 'POST', body: { email: form.email, username: form.username, password: form.password },
    })
    await router.push('/')
  } catch (reason) {
    error.value = errorMessage(reason, 'Could not create your account.')
  } finally { busy.value = false }
}

async function requestReset() {
  if (!emailConfigured.value) {
    notice.value = 'Password reset is off. Add an email and app password in Settings.'
    return
  }
  busy.value = true
  error.value = ''
  notice.value = ''
  resetToken.value = ''
  try {
    const response = await api<{ message: string; reset_token?: string }>('/auth/forgot-password', {
      method: 'POST', body: { email: form.email },
    })
    notice.value = response.message
    if (response.reset_token) resetToken.value = response.reset_token
  } catch (reason) {
    error.value = errorMessage(reason, 'Could not request a reset link.')
  } finally { busy.value = false }
}

async function submitReset() {
  busy.value = true
  error.value = ''
  notice.value = ''
  try {
    await api('/auth/reset-password', {
      method: 'POST', body: { token: resetToken.value, password: form.password },
    })
    notice.value = 'Password changed. Sign in with your new password.'
    form.password = ''
    mode.value = 'login'
  } catch (reason) {
    error.value = errorMessage(reason, 'This reset link is invalid or expired.')
  } finally { busy.value = false }
}
</script>

<template>
  <main class="auth-page">
    <div class="auth-shell">
      <aside class="auth-aside">
        <NuxtLink class="auth-aside-brand" to="/" aria-label="Field Club home">
          <span class="brand-orbit" aria-hidden="true" /> <span>FIELD CLUB</span>
        </NuxtLink>
        <div class="auth-aside-copy">
          <div class="eyebrow"><span class="eyebrow-dot" /> A GAME FOR THE INQUISITIVE</div>
          <h1>Curiosity looks good on you.</h1>
          <p>Make a player ID, keep your cases, and see how your instincts stack up against the field.</p>
        </div>
        <div class="auth-aside-foot">Somewhere, a secret is waiting.</div>
      </aside>

      <section class="auth-form-panel">
        <form v-if="mode === 'login' || mode === 'register'" class="auth-form" @submit.prevent="mode === 'login' ? submitLogin() : submitRegistration()">
          <h2>{{ mode === 'login' ? 'Welcome back.' : 'Join the field.' }}</h2>
          <p class="auth-intro">{{ mode === 'login' ? 'Sign in and pick up where your curiosity left off.' : 'Your account comes with a permanent, one-of-a-kind player ID.' }}</p>
          <div class="auth-tabs" role="tablist" aria-label="Account access">
            <button class="auth-tab" :class="{ selected: mode === 'login' }" type="button" role="tab" :aria-selected="mode === 'login'" @click="changeMode('login')">Sign in</button>
            <button class="auth-tab" :class="{ selected: mode === 'register' }" type="button" role="tab" :aria-selected="mode === 'register'" @click="changeMode('register')">Create account</button>
          </div>
          <div v-if="mode === 'register'" class="form-field">
            <label for="username">Username</label>
            <input id="username" v-model="form.username" autocomplete="username" minlength="3" maxlength="20" required placeholder="e.g. curious_mind" />
          </div>
          <div class="form-field">
            <label for="email">Email address</label>
            <input id="email" v-model="form.email" autocomplete="email" type="email" maxlength="254" required placeholder="you@example.com" />
          </div>
          <div class="form-field">
            <label for="password">Password</label>
            <input id="password" v-model="form.password" :autocomplete="mode === 'login' ? 'current-password' : 'new-password'" type="password" minlength="8" maxlength="128" required placeholder="At least 8 characters" />
          </div>
          <p v-if="error" class="error-message" role="alert">{{ error }}</p>
          <p v-if="notice" class="success-message" role="status">{{ notice }}</p>
          <button class="btn btn-primary auth-submit" type="submit" :disabled="busy">
            {{ busy ? 'One moment…' : mode === 'login' ? 'Sign in to your account' : 'Create my account' }} <span aria-hidden="true">→</span>
          </button>
          <div class="auth-links">
            <button v-if="mode === 'login'" class="text-link" type="button" @click="changeMode('forgot')">Forgot password?</button>
            <span v-else class="side-note" style="margin:0">Player ID is assigned automatically.</span>
            <button v-if="mode === 'register'" class="text-link" type="button" @click="changeMode('login')">Already a member?</button>
          </div>
          <p class="auth-note">By continuing, you agree to keep the game friendly. Your player ID is unique and cannot be changed.</p>
        </form>

        <form v-else-if="mode === 'forgot'" class="auth-form" @submit.prevent="requestReset">
          <h2>Find your way back.</h2>
          <p class="auth-intro">{{ emailConfigured ? 'Enter the email on your account. We’ll send a one-time reset link that expires in 30 minutes.' : 'Password reset is off. Add your email and app password in Settings to enable it.' }}</p>
          <div v-if="emailConfigured" class="form-field">
            <label for="reset-email">Email address</label>
            <input id="reset-email" v-model="form.email" type="email" autocomplete="email" required placeholder="you@example.com" />
          </div>
          <p v-else class="side-note">You can still play. Without a configured mailbox, forgotten passwords cannot be recovered.</p>
          <p v-if="error" class="error-message" role="alert">{{ error }}</p>
          <p v-if="notice" class="success-message" role="status">{{ notice }}</p>
          <div v-if="resetToken" class="reset-token">
            <b>Local development reset token</b><br />{{ resetToken }}
            <button class="text-link" type="button" style="display:block;margin-top:10px" @click="changeMode('reset')">Continue to set a new password →</button>
          </div>
          <button v-else-if="emailConfigured" class="btn btn-primary auth-submit" type="submit" :disabled="busy">{{ busy ? 'Creating reset link…' : 'Send reset link' }} <span aria-hidden="true">→</span></button>
          <NuxtLink v-else class="btn btn-light auth-submit" style="margin-top:14px" to="/setup?edit=1">Open Settings ↗</NuxtLink>
          <div class="auth-links"><button class="text-link" type="button" @click="changeMode('login')">← Back to sign in</button></div>
        </form>

        <form v-else class="auth-form" @submit.prevent="submitReset">
          <h2>Choose a new password.</h2>
          <p class="auth-intro">The reset token can be used once and expires after 30 minutes.</p>
          <div class="form-field">
            <label for="reset-token">Reset token</label>
            <input id="reset-token" v-model="resetToken" autocomplete="off" required placeholder="Paste your reset token" />
          </div>
          <div class="form-field">
            <label for="new-password">New password</label>
            <input id="new-password" v-model="form.password" type="password" autocomplete="new-password" minlength="8" maxlength="128" required placeholder="At least 8 characters" />
          </div>
          <p v-if="error" class="error-message" role="alert">{{ error }}</p>
          <p v-if="notice" class="success-message" role="status">{{ notice }}</p>
          <button class="btn btn-primary auth-submit" type="submit" :disabled="busy">{{ busy ? 'Saving…' : 'Reset password' }} <span aria-hidden="true">→</span></button>
          <div class="auth-links"><button class="text-link" type="button" @click="changeMode('login')">← Back to sign in</button></div>
        </form>
      </section>
    </div>
  </main>
</template>
