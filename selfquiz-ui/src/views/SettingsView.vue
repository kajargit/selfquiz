<script setup lang="ts">
import { onMounted, ref } from 'vue'
import PasswordInput from '../components/PasswordInput.vue'
import { LANGUAGES, fmtDateTime, language, t, type Language } from '../i18n'
import { errorText } from '../serverMessages'
import { changeLanguage } from '../composables/useAuth'
import { useApiKeySettings, usePasswordChange } from '../composables/useSettings'
import { newPasswordProblem } from '../passwords'

const apiKeys = useApiKeySettings()
const passwordChange = usePasswordChange()

const newKey = ref('')
const keyPassword = ref('')
const languageError = ref('')
const changingLanguage = ref(false)
const currentPassword = ref('')
const newPassword = ref('')
const newPasswordAgain = ref('')

function updatedAt(value: string) {
  return fmtDateTime(value, { dateStyle: 'medium', timeStyle: 'short' })
}

async function saveKey() {
  if (await apiKeys.save(newKey.value.trim(), keyPassword.value)) {
    newKey.value = ''
    keyPassword.value = ''
  }
}

async function chooseLanguage(next: Language) {
  if (next === language.value) return
  languageError.value = ''
  changingLanguage.value = true
  try {
    await changeLanguage(next)
  } catch (error) {
    languageError.value = errorText(error)
  } finally {
    changingLanguage.value = false
  }
}

async function savePassword() {
  const problem = newPasswordProblem(newPassword.value, newPasswordAgain.value)
  if (problem) {
    passwordChange.fail(t(problem))
    return
  }
  if (await passwordChange.change(currentPassword.value, newPassword.value)) {
    currentPassword.value = ''
    newPassword.value = ''
    newPasswordAgain.value = ''
  }
}

onMounted(apiKeys.load)
</script>

<template>
  <header class="page-header">
    <h1>{{ t('settings.title') }}</h1>
  </header>

  <div class="settings">
    <section class="card settings-section" aria-labelledby="settings-api-key">
      <h2 id="settings-api-key">{{ t('settings.apiKey.title') }}</h2>
      <p class="settings-description">{{ t('settings.apiKey.description') }}</p>
      <p v-if="apiKeys.loadError.value" class="error-text" role="alert">{{ apiKeys.loadError.value }}</p>
      <div v-else-if="apiKeys.status.value" class="settings-status">
        <span
          class="settings-dot"
          :class="apiKeys.status.value.configured ? 'settings-dot--on' : 'settings-dot--off'"
          aria-hidden="true"
        ></span>
        <span v-if="apiKeys.status.value.configured && apiKeys.status.value.updated_at">
          {{
            t('settings.apiKey.configured', {
              last4: apiKeys.status.value.last4,
              date: updatedAt(apiKeys.status.value.updated_at),
            })
          }}
        </span>
        <span v-else>{{ t('settings.apiKey.missing') }}</span>
        <button
          v-if="apiKeys.status.value.configured"
          type="button"
          class="btn-secondary settings-check"
          :disabled="apiKeys.checking.value"
          @click="apiKeys.check"
        >
          {{ apiKeys.checking.value ? t('settings.apiKey.checking') : t('settings.apiKey.check') }}
        </button>
      </div>
      <p v-if="apiKeys.checkPassed.value" class="settings-success" role="status">{{ t('settings.apiKey.valid') }}</p>
      <p v-if="apiKeys.checkError.value" class="error-text" role="alert">{{ apiKeys.checkError.value }}</p>

      <form class="settings-form" @submit.prevent="saveKey">
        <label class="field">
          <span class="field-label">{{ t('settings.apiKey.newKey') }}</span>
          <input
            v-model="newKey"
            class="input"
            type="password"
            autocomplete="off"
            spellcheck="false"
            maxlength="500"
            placeholder="sk-ant-…"
            required
          />
        </label>
        <label class="field">
          <span class="field-label">{{ t('settings.apiKey.password') }}</span>
          <PasswordInput v-model="keyPassword" autocomplete="current-password" maxlength="200" required />
        </label>
        <div class="settings-actions">
          <button class="btn-primary" type="submit" :disabled="apiKeys.saving.value || !newKey.trim()">
            {{ apiKeys.saving.value ? t('settings.apiKey.saving') : t('settings.apiKey.save') }}
          </button>
        </div>
        <p v-if="apiKeys.saved.value" class="settings-success" role="status">{{ t('settings.apiKey.saved') }}</p>
        <p v-if="apiKeys.saveError.value" class="error-text" role="alert">{{ apiKeys.saveError.value }}</p>
      </form>
    </section>

    <section class="card settings-section" aria-labelledby="settings-language">
      <h2 id="settings-language">{{ t('settings.language.title') }}</h2>
      <p class="settings-description">{{ t('settings.language.description') }}</p>
      <div class="segmented" role="group" :aria-label="t('settings.language.title')">
        <button
          v-for="option in LANGUAGES"
          :key="option"
          type="button"
          class="segmented-option"
          :class="{ 'segmented-option--active': option === language }"
          :aria-pressed="option === language"
          :disabled="changingLanguage"
          @click="chooseLanguage(option)"
        >
          {{ t(`languages.${option}`) }}
        </button>
      </div>
      <p v-if="languageError" class="error-text" role="alert">{{ languageError }}</p>
    </section>

    <section class="card settings-section" aria-labelledby="settings-password">
      <h2 id="settings-password">{{ t('settings.password.title') }}</h2>
      <form class="settings-form" @submit.prevent="savePassword">
        <label class="field">
          <span class="field-label">{{ t('settings.password.current') }}</span>
          <PasswordInput v-model="currentPassword" autocomplete="current-password" maxlength="200" required />
        </label>
        <label class="field">
          <span class="field-label">{{ t('settings.password.new') }}</span>
          <PasswordInput v-model="newPassword" autocomplete="new-password" maxlength="200" required />
        </label>
        <span class="hint settings-hint">{{ t('setup.passwordHint') }}</span>
        <label class="field">
          <span class="field-label">{{ t('settings.password.again') }}</span>
          <PasswordInput v-model="newPasswordAgain" autocomplete="new-password" maxlength="200" required />
        </label>
        <div class="settings-actions">
          <button class="btn-primary" type="submit" :disabled="passwordChange.saving.value">
            {{ passwordChange.saving.value ? t('settings.password.saving') : t('settings.password.save') }}
          </button>
        </div>
        <p v-if="passwordChange.done.value" class="settings-success" role="status">{{ t('settings.password.saved') }}</p>
        <p v-if="passwordChange.error.value" class="error-text" role="alert">{{ passwordChange.error.value }}</p>
      </form>
    </section>
  </div>
</template>
