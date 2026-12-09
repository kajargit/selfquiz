import { ref } from 'vue'
import { createQuiz } from '../api'
import axios from 'axios'
import { errorText, isServerMessage } from '../serverMessages'
import type { Quiz, QuizCreate } from '../types'

const dialogOpen = ref(false)
const creating = ref(false)
const createError = ref('')
const apiKeyMissing = ref(false)

function isApiKeyMissing(error: unknown): boolean {
  if (!axios.isAxiosError(error)) return false
  const detail = (error.response?.data as { detail?: unknown } | undefined)?.detail
  return isServerMessage(detail) && detail.code === 'api_key_missing'
}

function openNewQuiz() {
  createError.value = ''
  apiKeyMissing.value = false
  dialogOpen.value = true
}

function closeNewQuiz() {
  if (!creating.value) dialogOpen.value = false
}

async function create(request: QuizCreate): Promise<Quiz | null> {
  creating.value = true
  createError.value = ''
  apiKeyMissing.value = false
  try {
    const quiz = await createQuiz(request)
    dialogOpen.value = false
    return quiz
  } catch (error) {
    createError.value = errorText(error)
    apiKeyMissing.value = isApiKeyMissing(error)
    return null
  } finally {
    creating.value = false
  }
}

export function useNewQuiz() {
  return { dialogOpen, creating, createError, apiKeyMissing, openNewQuiz, closeNewQuiz, create }
}
