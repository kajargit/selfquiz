import axios from 'axios'
import { computed, onBeforeUnmount, ref, watch } from 'vue'
import { estimateQuiz } from '../api'
import { errorText, isServerMessage } from '../serverMessages'
import type { QuizEstimate, QuizEstimateRequest } from '../types'

const ESTIMATE_DELAY_MS = 600
const BLOCKING_CODES = [
  'material_not_found',
  'material_file_missing',
  'material_page_range_invalid',
  'material_too_many_pages',
  'material_pages_not_pdf',
  'claude_material_rejected',
]

function errorCode(error: unknown): string | null {
  if (!axios.isAxiosError(error)) return null
  const detail = (error.response?.data as { detail?: unknown } | undefined)?.detail
  return isServerMessage(detail) ? detail.code : null
}

export function useQuizEstimate(request: () => QuizEstimateRequest | null) {
  const estimate = ref<QuizEstimate | null>(null)
  const estimating = ref(false)
  const estimateError = ref('')
  const errorBlocks = ref(false)
  let sequence = 0
  let timer: number | undefined

  const requestKey = computed(() => {
    const current = request()
    return current ? JSON.stringify(current) : ''
  })

  const blocks = computed(() => errorBlocks.value || estimate.value?.fits === false)

  function reset() {
    estimate.value = null
    estimateError.value = ''
    errorBlocks.value = false
    estimating.value = false
  }

  async function fetchEstimate(current: QuizEstimateRequest, ticket: number) {
    try {
      const result = await estimateQuiz(current)
      if (ticket !== sequence) return
      estimate.value = result
    } catch (error) {
      if (ticket !== sequence) return
      estimateError.value = errorText(error)
      errorBlocks.value = BLOCKING_CODES.includes(errorCode(error) ?? '')
    } finally {
      if (ticket === sequence) estimating.value = false
    }
  }

  watch(requestKey, key => {
    window.clearTimeout(timer)
    sequence++
    reset()
    const current = request()
    if (!key || !current) return
    estimating.value = true
    const ticket = sequence
    timer = window.setTimeout(() => void fetchEstimate(current, ticket), ESTIMATE_DELAY_MS)
  })

  onBeforeUnmount(() => {
    window.clearTimeout(timer)
    sequence++
  })

  return { estimate, estimating, estimateError, blocks }
}
