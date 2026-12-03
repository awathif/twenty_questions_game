<script setup lang="ts">
import type { Player } from '~/composables/useApi'
import { errorMessage } from '~/composables/useApi'

const api = useApi()
const router = useRouter()
const player = useState<Player | null>('player', () => null)
const username = ref('')
const currentPassword = ref('')
const newPassword = ref('')
const busyName = ref(false)
const busyPassword = ref(false)
const nameError = ref('')
const nameNotice = ref('')
const passwordError = ref('')
const passwordNotice = ref('')
const copied = ref(false)

onMounted(async () => {
  try {
    player.value = await api<Player>('/auth/me')
    username.value = player.value.username
  } catch {
    await router.replace('/login')
  }
})

async function saveUsername() {
  busyName.value = true
  nameError.value = ''
  nameNotice.value = ''
  try {
    player.value = await api<Player>('/account/username', { method: 'PATCH', body: { username: username.value } })
    username.value = player.value.username
    nameNotice.value = 'Username updated.'
  } catch (error) {
    nameError.value = errorMessage(error, 'Could not update username.')
  } finally { busyName.value = false }
}

async function savePassword() {
  busyPassword.value = true
  passwordError.value = ''
  passwordNotice.value = ''
  try {
    await api('/account/password', {
      method: 'PATCH', body: { current_password: currentPassword.value, new_password: newPassword.value },
    })
    currentPassword.value = ''
    newPassword.value = ''
    passwordNotice.value = 'Password changed. Your current session is still active.'
  } catch (error) {
    passwordError.value = errorMessage(error, 'Could not update password.')
  } finally { busyPassword.value = false }
}

async function copyPlayerId() {
  if (!player.value) return
  try {
    await navigator.clipboard.writeText(player.value.player_id)
    copied.value = true
    window.setTimeout(() => { copied.value = false }, 1800)
  } catch {
    copied.value = false
  }
}
</script>

<template>
  <main class="page-wrap">
    <div class="page-heading">
      <div>
        <div class="eyebrow"><span class="eyebrow-dot" /> YOUR FIELD KIT</div>
        <h1>Account & identity.</h1>
        <p class="page-subtitle">Keep your name current and your account secure.</p>
      </div>
      <NuxtLink class="btn btn-light" to="/">Back to your case ↗</NuxtLink>
    </div>

    <div v-if="player" class="settings-layout">
      <div>
        <section class="settings-card">
          <h2>Player details</h2>
          <p>Your username appears in the field register. Your player ID is permanent and unique.</p>
          <form @submit.prevent="saveUsername">
            <div class="form-field">
              <label for="settings-username">Username</label>
              <input id="settings-username" v-model="username" autocomplete="username" minlength="3" maxlength="20" required />
            </div>
            <p v-if="nameError" class="error-message" role="alert">{{ nameError }}</p>
            <p v-if="nameNotice" class="success-message" role="status">{{ nameNotice }}</p>
            <button class="btn btn-primary" type="submit" :disabled="busyName || username === player.username">{{ busyName ? 'Saving…' : 'Save username' }}</button>
          </form>
        </section>

        <section class="settings-card">
          <h2>Change password</h2>
          <p>Use your current password to set a new one. Choose at least eight characters.</p>
          <form @submit.prevent="savePassword">
            <div class="form-field">
              <label for="current-password">Current password</label>
              <input id="current-password" v-model="currentPassword" type="password" autocomplete="current-password" required />
            </div>
            <div class="form-field">
              <label for="new-password">New password</label>
              <input id="new-password" v-model="newPassword" type="password" autocomplete="new-password" minlength="8" maxlength="128" required />
            </div>
            <p v-if="passwordError" class="error-message" role="alert">{{ passwordError }}</p>
            <p v-if="passwordNotice" class="success-message" role="status">{{ passwordNotice }}</p>
            <button class="btn btn-primary" type="submit" :disabled="busyPassword">{{ busyPassword ? 'Updating…' : 'Update password' }}</button>
          </form>
        </section>
      </div>

      <aside class="settings-card">
        <h2>Player ID</h2>
        <p>This is your one-of-a-kind identity across the Field Club. It cannot be changed.</p>
        <div class="player-id-box">
          <div><small>Unique player ID</small><strong>{{ player.player_id }}</strong></div>
          <button class="btn btn-light btn-small" type="button" aria-label="Copy player ID" @click="copyPlayerId">{{ copied ? 'Copied' : 'Copy' }}</button>
        </div>
        <p class="side-note" style="margin-top:12px">Share it with friends so they can spot you on the leaderboard.</p>
        <NuxtLink class="btn btn-light btn-small" style="margin-top:14px" to="/setup?edit=1">Open game settings ↗</NuxtLink>
        <div style="height:1px;margin:22px 0;background:#eeeee7" />
        <h2>Email address</h2>
        <p style="margin-bottom:0">{{ player.email }}<br /><span class="side-note">Email changes are not available yet.</span></p>
      </aside>
    </div>
    <div v-else class="loading-bar" />
  </main>
</template>
