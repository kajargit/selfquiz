import axios from 'axios'
import { ref } from 'vue'
import { createQuiz } from '../api'
import { errorText, isServerMessage } from '../serverMessages'
import type { Quiz, QuizCreate } from '../types'

interface Progress {
  questionCount: number
  label: string
  startedAt: number
}

const creating = ref(false)
const progress = ref<Progress | null>(null)
const createError = ref('')
const apiKeyMissing = ref(false)

function isApiKeyMissing(error: unknown): boolean {
  if (!axios.isAxiosError(error)) return false
  const detail = (error.response?.data as { detail?: unknown } | undefined)?.detail
  return isServerMessage(detail) && detail.code === 'api_key_missing'
}

function clearCreateError() {
  if (creating.value) return
  createError.value = ''
  apiKeyMissing.value = false
}

async function create(request: QuizCreate, label: string): Promise<Quiz | null> {
  creating.value = true
  progress.value = { questionCount: request.question_count, label, startedAt: Date.now() }
  createError.value = ''
  apiKeyMissing.value = false
  try {
    return await createQuiz(request)
  } catch (error) {
    createError.value = errorText(error)
    apiKeyMissing.value = isApiKeyMissing(error)
    return null
  } finally {
    creating.value = false
    progress.value = null
  }
}

export function useNewQuiz() {
  return { creating, progress, createError, apiKeyMissing, clearCreateError, create }
}
