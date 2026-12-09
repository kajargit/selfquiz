import { ref } from 'vue'
import { getAttempt, listAttempts } from '../api'
import { errorText } from '../serverMessages'
import type { AttemptDetail, AttemptSummary } from '../types'

export function scorePercent(attempt: { correct: number; total: number }) {
  return attempt.total ? Math.round((attempt.correct / attempt.total) * 100) : 0
}

export function useAttemptList() {
  const attempts = ref<AttemptSummary[]>([])
  const loading = ref(false)
  const loadError = ref('')

  async function load() {
    loading.value = true
    loadError.value = ''
    try {
      attempts.value = await listAttempts()
    } catch (error) {
      loadError.value = errorText(error)
    } finally {
      loading.value = false
    }
  }

  return { attempts, loading, loadError, load }
}

export function useAttemptDetail() {
  const attempt = ref<AttemptDetail | null>(null)
  const loading = ref(false)
  const loadError = ref('')

  async function load(id: number) {
    loading.value = true
    loadError.value = ''
    attempt.value = null
    try {
      attempt.value = await getAttempt(id)
    } catch (error) {
      loadError.value = errorText(error)
    } finally {
      loading.value = false
    }
  }

  return { attempt, loading, loadError, load }
}
