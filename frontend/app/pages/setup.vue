<script setup lang="ts">
import { errorMessage } from '~/composables/useApi'

interface SetupStatus {
  configured: boolean
  key_masked: string | null
  model: string
  email_configured: boolean
  email_address: string | null
}

const api = useApi()
const route = useRoute()
const router = useRouter()
const editing = computed(() => route.query.edit === '1')
const status = ref<SetupStatus>({ configured: false, key_masked: null, model: 'gpt-4o-mini', email_configured: false, email_address: null })
const form = reactive({ apiKey: '', model: 'gpt-4o-mini', email: '', appPassword: '', smtpHost: '', smtpPort: 587, smtpSsl: false })
const advancedOpen = ref(false)
const emailOpen = ref(false)
const otherProvider = ref(false)
const keyTested = ref(false)
const emailTested = ref(false)
const busyAction = ref<'key' | 'email' | 'save' | null>(null)
const error = ref('')
const notice = ref('')

onMounted(async () => {
  try {
    status.value = await api<SetupStatus>('/setup/status')
    form.model = status.value.model || 'gpt-4o-mini'
    form.email = status.value.email_address || ''
    emailOpen.value = status.value.email_configured
  } catch (reason) {
    error.value = errorMessage(reason, 'Could not reach the local game server.')
  }
})

watch(() => [form.apiKey, form.model], () => { keyTested.value = false })
watch(() => [form.email, form.appPassword, form.smtpHost, form.smtpPort, form.smtpSsl], () => { emailTested.value = false })

async function testKey() {
  if (busyAction.value) return
  busyAction.value = 'key'
  error.value = ''
  notice.value = ''
  try {
    await api('/setup/test-key', { method: 'POST', body: { api_key: form.apiKey, model: form.model } })
    keyTested.value = true
    notice.value = 'Key test passed. The key stays on this computer.'
  } catch (reason) {
    keyTested.value = false
    error.value = errorMessage(reason, 'The key test failed.')
  } finally { busyAction.value = null }
}

async function testEmail() {
  if (busyAction.value) return
  busyAction.value = 'email'
  error.value = ''
  notice.value = ''
  try {
    await api('/setup/test-email', {
      method: 'POST', body: {
        email: form.email, app_password: form.appPassword, smtp_host: form.smtpHost,
        smtp_port: Number(form.smtpPort), smtp_ssl: form.smtpSsl,
      },
    })
    emailTested.value = true
    notice.value = 'Test email sent to your address.'
  } catch (reason) {
    emailTested.value = false
    error.value = errorMessage(reason, 'Email setup failed. You can skip email and still play.')
  } finally { busyAction.value = null }
}

async function save(skipEmail: boolean) {
  if (busyAction.value) return
  error.value = ''
  notice.value = ''
  if (!keyTested.value) {
    error.value = 'Test your OpenAI key before saving.'
    return
  }
  if (!skipEmail && form.email && !emailTested.value) {
    error.value = 'Test the email settings, or choose Skip email.'
    return
  }
  busyAction.value = 'save'
  try {
    await api('/setup/save', {
      method: 'POST',
      body: {
        api_key: form.apiKey, model: form.model,
        email: skipEmail ? '' : form.email,
        app_password: skipEmail ? '' : form.appPassword,
        smtp_host: skipEmail ? '' : form.smtpHost,
        smtp_port: Number(form.smtpPort), smtp_ssl: skipEmail ? false : form.smtpSsl,
      },
    })
    await router.replace(editing.value ? '/settings' : '/login')
  } catch (reason) {
    error.value = errorMessage(reason, 'Could not save your local settings.')
  } finally { busyAction.value = null }
}
</script>

<template>
  <main class="auth-page setup-page">
    <div class="auth-shell setup-shell">
      <aside class="auth-aside">
        <NuxtLink class="auth-aside-brand" to="/login" aria-label="Field Club sign in">
          <span class="brand-orbit" aria-hidden="true" /> <span>FIELD CLUB</span>
        </NuxtLink>
        <div class="auth-aside-copy">
          <div class="eyebrow"><span class="eyebrow-dot" /> PRIVATE TO THIS DEVICE</div>
          <h1>{{ editing ? 'Your local settings.' : 'One last thing.' }}</h1>
          <p>Your OpenAI key is used by the local game server only. It is never sent back to the page or included in game logs.</p>
        </div>
        <div class="auth-aside-foot">No key in the browser. No key in the repo.</div>
      </aside>

      <section class="auth-form-panel setup-panel">
        <form class="auth-form" @submit.prevent="save(false)">
          <h2>{{ editing ? 'Game settings' : 'Connect your game host.' }}</h2>
          <p class="auth-intro">Paste your own API key. OpenAI bills your account for the small test request and game calls.</p>
          <div class="form-field">
            <label for="openai-key">OpenAI API key</label>
            <input id="openai-key" v-model="form.apiKey" type="password" autocomplete="off" spellcheck="false" placeholder="sk-…" />
            <span v-if="status.key_masked" class="side-note">Saved key: {{ status.key_masked }}. Enter it again only to replace it.</span>
            <a class="text-link" href="https://platform.openai.com/api-keys" target="_blank" rel="noreferrer">Where do I get a key? ↗</a>
          </div>
          <div class="setup-action-row">
            <button class="btn btn-light btn-small" type="button" :disabled="busyAction !== null || form.apiKey.length < 20" @click="testKey">{{ busyAction === 'key' ? 'Testing…' : 'Test key' }}</button>
            <span v-if="keyTested" class="success-message" role="status">Key accepted</span>
          </div>

          <button class="text-link setup-disclosure" type="button" :aria-expanded="advancedOpen" @click="advancedOpen = !advancedOpen">Advanced · model {{ advancedOpen ? '−' : '+' }}</button>
          <div v-if="advancedOpen" class="form-field" style="margin-top:12px">
            <label for="model">Model</label>
            <input id="model" v-model="form.model" autocomplete="off" required placeholder="gpt-4o-mini" />
          </div>

          <button class="text-link setup-disclosure" type="button" :aria-expanded="emailOpen" @click="emailOpen = !emailOpen">Email for password recovery <span class="setup-optional">OPTIONAL</span> {{ emailOpen ? '−' : '+' }}</button>
          <section v-if="emailOpen" class="setup-email">
            <p class="side-note">Without email setup, a forgotten password cannot be recovered. Use an email app password—not your normal mailbox password.</p>
            <div class="form-field" style="margin-top:12px">
              <label for="email">Email address</label>
              <input id="email" v-model="form.email" type="email" autocomplete="email" placeholder="you@example.com" />
            </div>
            <div class="form-field">
              <label for="app-password">Email app password</label>
              <input id="app-password" v-model="form.appPassword" type="password" autocomplete="new-password" placeholder="Only if you want password reset mail" />
              <span class="side-note">Gmail: Google Account → Security → 2-Step Verification → App passwords.</span>
            </div>
            <button class="text-link" type="button" @click="otherProvider = !otherProvider">{{ otherProvider ? 'Use a suggested provider' : 'Other provider' }}</button>
            <div v-if="otherProvider" class="setup-smtp-grid">
              <div class="form-field"><label for="smtp-host">SMTP server</label><input id="smtp-host" v-model="form.smtpHost" placeholder="smtp.example.com" /></div>
              <div class="form-field"><label for="smtp-port">Port</label><input id="smtp-port" v-model.number="form.smtpPort" type="number" min="1" max="65535" /></div>
              <label class="setup-checkbox"><input v-model="form.smtpSsl" type="checkbox" /> Use SSL (usually port 465)</label>
            </div>
            <div class="setup-action-row">
              <button class="btn btn-light btn-small" type="button" :disabled="busyAction !== null || !form.email || !form.appPassword" @click="testEmail">{{ busyAction === 'email' ? 'Sending…' : 'Test email' }}</button>
              <span v-if="emailTested" class="success-message" role="status">Mail delivered</span>
            </div>
          </section>

          <p v-if="error" class="error-message" role="alert">{{ error }}</p>
          <p v-if="notice" class="success-message" role="status">{{ notice }}</p>
          <div class="setup-buttons">
            <button class="btn btn-primary" type="submit" :disabled="busyAction !== null || !keyTested || (!!form.email && !emailTested)">{{ busyAction === 'save' ? 'Saving…' : 'Save and play' }} <span aria-hidden="true">→</span></button>
            <button class="btn btn-quiet btn-small" type="button" :disabled="busyAction !== null || !keyTested" @click="save(true)">{{ status.email_configured || form.email ? 'Save key, disable email' : 'Skip email' }}</button>
          </div>
          <p class="auth-note">Settings are saved outside the installation folder at {{ 'your user profile' }}. Your key is never returned to this page.</p>
        </form>
      </section>
    </div>
  </main>
</template>
