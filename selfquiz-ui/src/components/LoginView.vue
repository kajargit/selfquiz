<script setup lang="ts">
import { computed, ref } from 'vue'
import axios from 'axios'
import BrandMark from './BrandMark.vue'
import LoginScene from './LoginScene.vue'
import PasswordInput from './PasswordInput.vue'
import { language, t } from '../i18n'
import { errorText } from '../serverMessages'
import { login, needsSetup, serverUnreachable, setupAccount } from '../composables/useAuth'
import { newPasswordProblem } from '../passwords'

const username = ref('')
const password = ref('')
const passwordAgain = ref('')
const error = ref('')
const submitting = ref(false)

const shownError = computed(() => error.value || (serverUnreachable.value ? t('auth.serverUnreachable') : ''))

async function createFirstAccount() {
  const problem = newPasswordProblem(password.value, passwordAgain.value)
  if (problem) {
    error.value = t(problem)
    return
  }
  try {
    await setupAccount(username.value.trim(), password.value, language.value)
  } catch (e) {
    error.value = errorText(e)
    if (axios.isAxiosError(e) && e.response?.status === 409) needsSetup.value = false
  }
}

async function signIn() {
  try {
    await login(username.value, password.value)
  } catch (e) {
    error.value = errorText(e)
  }
}

async function submit() {
  error.value = ''
  submitting.value = true
  try {
    await (needsSetup.value ? createFirstAccount() : signIn())
    if (!error.value) {
      password.value = ''
      passwordAgain.value = ''
    }
  } finally {
    submitting.value = false
  }
}
</script>

<template>
  <div class="login-view">
    <LoginScene />
    <main class="login-main">
      <form class="login-form" @submit.prevent="submit">
        <div class="login-brand">
          <BrandMark />
          <span>{{ t('app.title') }}</span>
        </div>

        <div class="login-heading">
          <h1>{{ needsSetup ? t('setup.title') : t('login.title') }}</h1>
          <p>{{ needsSetup ? t('setup.subtitle') : t('login.subtitle') }}</p>
        </div>

        <label class="field">
          <span class="field-label">{{ t('login.username') }}</span>
          <input v-model="username" class="input" autocomplete="username" maxlength="50" autofocus required />
        </label>

        <label class="field">
          <span class="field-label">{{ t('login.password') }}</span>
          <PasswordInput
            v-model="password"
            :autocomplete="needsSetup ? 'new-password' : 'current-password'"
            maxlength="200"
            required
          />
        </label>

        <template v-if="needsSetup">
          <span class="hint login-hint">{{ t('setup.passwordHint') }}</span>
          <label class="field">
            <span class="field-label">{{ t('setup.passwordAgain') }}</span>
            <PasswordInput v-model="passwordAgain" autocomplete="new-password" maxlength="200" required />
          </label>
        </template>

        <p v-if="shownError" class="error-text login-error" role="alert">{{ shownError }}</p>

        <button class="btn-primary login-submit" type="submit" :disabled="submitting">
          <template v-if="needsSetup">{{ submitting ? t('setup.submitting') : t('setup.submit') }}</template>
          <template v-else>{{ submitting ? t('login.submitting') : t('login.submit') }}</template>
        </button>
      </form>
    </main>
  </div>
</template>
