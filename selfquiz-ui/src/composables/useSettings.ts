import { ref } from 'vue'
import { changePassword, checkAnthropicKey, getApiKeys, saveAnthropicKey } from '../api'
import { errorText } from '../serverMessages'
import type { ApiKeyStatus } from '../types'

export function useApiKeySettings() {
  const status = ref<ApiKeyStatus | null>(null)
  const loadError = ref('')
  const saving = ref(false)
  const saveError = ref('')
  const saved = ref(false)
  const checking = ref(false)
  const checkError = ref('')
  const checkPassed = ref(false)

  function resetMessages() {
    saveError.value = ''
    saved.value = false
    checkError.value = ''
    checkPassed.value = false
  }

  async function load() {
    loadError.value = ''
    try {
      status.value = (await getApiKeys()).find(entry => entry.provider === 'anthropic') ?? null
    } catch (error) {
      loadError.value = errorText(error)
    }
  }

  async function save(apiKey: string, password: string): Promise<boolean> {
    resetMessages()
    saving.value = true
    try {
      status.value = await saveAnthropicKey(apiKey, password)
      saved.value = true
      return true
    } catch (error) {
      saveError.value = errorText(error)
      return false
    } finally {
      saving.value = false
    }
  }

  async function check() {
    resetMessages()
    checking.value = true
    try {
      await checkAnthropicKey()
      checkPassed.value = true
    } catch (error) {
      checkError.value = errorText(error)
    } finally {
      checking.value = false
    }
  }

  return { status, loadError, saving, saveError, saved, checking, checkError, checkPassed, load, save, check }
}

export function usePasswordChange() {
  const saving = ref(false)
  const error = ref('')
  const done = ref(false)

  async function change(currentPassword: string, newPassword: string): Promise<boolean> {
    saving.value = true
    error.value = ''
    done.value = false
    try {
      await changePassword(currentPassword, newPassword)
      done.value = true
      return true
    } catch (e) {
      error.value = errorText(e)
      return false
    } finally {
      saving.value = false
    }
  }

  function fail(message: string) {
    done.value = false
    error.value = message
  }

  return { saving, error, done, change, fail }
}
