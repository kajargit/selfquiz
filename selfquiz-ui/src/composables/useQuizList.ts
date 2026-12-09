import { ref } from 'vue'
import { deleteQuiz, listQuizzes } from '../api'
import { errorText } from '../serverMessages'
import type { QuizSummary } from '../types'

export function useQuizList() {
  const quizzes = ref<QuizSummary[]>([])
  const loading = ref(false)
  const loadError = ref('')
  const deleting = ref(false)
  const deleteError = ref('')

  async function load() {
    loading.value = true
    loadError.value = ''
    try {
      quizzes.value = await listQuizzes()
    } catch (error) {
      loadError.value = errorText(error)
    } finally {
      loading.value = false
    }
  }

  async function remove(id: number): Promise<boolean> {
    deleting.value = true
    deleteError.value = ''
    try {
      await deleteQuiz(id)
      quizzes.value = quizzes.value.filter(quiz => quiz.id !== id)
      return true
    } catch (error) {
      deleteError.value = errorText(error)
      return false
    } finally {
      deleting.value = false
    }
  }

  function clearDeleteError() {
    deleteError.value = ''
  }

  return { quizzes, loading, loadError, deleting, deleteError, load, remove, clearDeleteError }
}
