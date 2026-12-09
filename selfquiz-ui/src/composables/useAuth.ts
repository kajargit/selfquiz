import { ref } from 'vue'
import axios from 'axios'
import {
  createAccount,
  getMe,
  getSetupStatus,
  login as loginRequest,
  logout as logoutRequest,
  saveLanguage,
  setUnauthorizedHandler,
} from '../api'
import { applyLanguage, isLanguage, type Language } from '../i18n'
import type { CurrentUser } from '../types'

export const currentUser = ref<CurrentUser | null>(null)
export const sessionChecked = ref(false)
export const needsSetup = ref(false)
export const serverUnreachable = ref(false)

setUnauthorizedHandler(() => {
  currentUser.value = null
})

function signedIn(user: CurrentUser) {
  currentUser.value = user
  serverUnreachable.value = false
  if (isLanguage(user.language)) applyLanguage(user.language)
}

async function loadSetupStatus() {
  try {
    needsSetup.value = (await getSetupStatus()).needs_setup
  } catch {
    serverUnreachable.value = true
  }
}

export async function checkSession() {
  try {
    signedIn(await getMe())
  } catch (error) {
    currentUser.value = null
    if (axios.isAxiosError(error) && error.response?.status === 401) await loadSetupStatus()
    else serverUnreachable.value = true
  } finally {
    sessionChecked.value = true
  }
}

export async function login(username: string, password: string) {
  signedIn(await loginRequest(username, password))
}

export async function setupAccount(username: string, password: string, language: Language) {
  signedIn(await createAccount(username, password, language))
  needsSetup.value = false
}

export async function changeLanguage(next: Language) {
  if (!currentUser.value || currentUser.value.language === next) return
  signedIn(await saveLanguage(next))
}

export async function logout() {
  await logoutRequest()
  currentUser.value = null
}
