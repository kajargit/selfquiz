import { computed, reactive, ref } from 'vue'
import { answerQuestion, getQuiz, listTags, startAttempt, updateQuiz } from '../api'
import { errorText } from '../serverMessages'
import type { Attempt, AttemptAnswer, AttemptMode, Question, Quiz, QuizUpdate } from '../types'

export function useQuiz() {
  const quiz = ref<Quiz | null>(null)
  const loading = ref(false)
  const loadError = ref('')
  const attempt = ref<Attempt | null>(null)
  const pending = reactive(new Set<number>())
  const revealed = reactive(new Set<number>())
  const answerError = ref('')
  const starting = ref(false)
  const saving = ref(false)
  const saveError = ref('')
  const tagSuggestions = ref<string[]>([])
  let startRequest: Promise<Attempt> | null = null

  const questions = computed<Question[]>(() => {
    if (!quiz.value) return []
    if (!attempt.value) return quiz.value.questions
    const byId = new Map(quiz.value.questions.map(question => [question.id, question]))
    return attempt.value.question_ids.flatMap(id => byId.get(id) ?? [])
  })

  const isRepeat = computed(() => attempt.value?.mode === 'wrong')
  const finished = computed(() => Boolean(attempt.value?.finished_at))
  const correctCount = computed(() => attempt.value?.answers.filter(answer => answer.is_correct).length ?? 0)
  const answeredCount = computed(() => attempt.value?.answers.length ?? 0)
  const missedQuestions = computed(() => questions.value.filter(question => answerFor(question)?.is_correct === false))

  async function load(id: number) {
    loading.value = true
    loadError.value = ''
    quiz.value = null
    attempt.value = null
    pending.clear()
    revealed.clear()
    answerError.value = ''
    saveError.value = ''
    try {
      quiz.value = await getQuiz(id)
      attempt.value = quiz.value.attempt
    } catch (error) {
      loadError.value = errorText(error)
    } finally {
      loading.value = false
    }
  }

  function answerFor(question: Question): AttemptAnswer | undefined {
    return attempt.value?.answers.find(answer => answer.question_id === question.id)
  }

  function openAttempt(quizId: number): Promise<Attempt> {
    const current = attempt.value
    if (current && !current.finished_at) return Promise.resolve(current)
    startRequest ??= startAttempt(quizId, 'all')
      .then(started => {
        attempt.value = started
        revealed.clear()
        return started
      })
      .finally(() => {
        startRequest = null
      })
    return startRequest
  }

  async function submit(question: Question, chosenIndex: number | null) {
    if (!quiz.value || answerFor(question) || pending.has(question.id)) return
    pending.add(question.id)
    answerError.value = ''
    try {
      const current = await openAttempt(quiz.value.id)
      attempt.value = await answerQuestion(current.id, question.id, chosenIndex)
    } catch (error) {
      answerError.value = errorText(error)
    } finally {
      pending.delete(question.id)
    }
  }

  function choose(question: Question, optionIndex: number) {
    void submit(question, optionIndex)
  }

  function reveal(question: Question) {
    revealed.add(question.id)
    void submit(question, null)
  }

  async function restart(mode: AttemptMode): Promise<boolean> {
    if (!quiz.value) return false
    starting.value = true
    answerError.value = ''
    try {
      attempt.value = await startAttempt(quiz.value.id, mode)
      revealed.clear()
      return true
    } catch (error) {
      answerError.value = errorText(error)
      return false
    } finally {
      starting.value = false
    }
  }

  async function loadTagSuggestions() {
    try {
      tagSuggestions.value = await listTags()
    } catch {
      tagSuggestions.value = []
    }
  }

  async function update(changes: QuizUpdate) {
    if (!quiz.value) return
    saving.value = true
    saveError.value = ''
    try {
      quiz.value = await updateQuiz(quiz.value.id, changes)
      if (changes.tags) await loadTagSuggestions()
    } catch (error) {
      saveError.value = errorText(error)
    } finally {
      saving.value = false
    }
  }

  return {
    quiz,
    loading,
    loadError,
    attempt,
    questions,
    isRepeat,
    finished,
    correctCount,
    answeredCount,
    missedQuestions,
    pending,
    revealed,
    answerError,
    starting,
    saving,
    saveError,
    tagSuggestions,
    load,
    answerFor,
    choose,
    reveal,
    restart,
    update,
    loadTagSuggestions,
  }
}
