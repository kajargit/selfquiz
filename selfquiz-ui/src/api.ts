import axios from 'axios'
import { isServerMessage } from './serverMessages'
import type {
  ApiKeyStatus,
  Attempt,
  AttemptDetail,
  AttemptMode,
  AttemptSummary,
  CurrentUser,
  Material,
  Quiz,
  QuizCreate,
  QuizEstimate,
  QuizEstimateRequest,
  QuizSummary,
  QuizUpdate,
  SetupStatus,
} from './types'
import type { Language } from './i18n'

const http = axios.create({ baseURL: '/api' })

let onUnauthorized = () => {}

export function setUnauthorizedHandler(handler: () => void) {
  onUnauthorized = handler
}

function isSessionExpired(error: unknown): boolean {
  if (!axios.isAxiosError(error) || error.response?.status !== 401) return false
  const detail = (error.response.data as { detail?: unknown } | undefined)?.detail
  return isServerMessage(detail) && detail.code === 'not_logged_in'
}

http.interceptors.response.use(
  response => response,
  error => {
    if (isSessionExpired(error)) onUnauthorized()
    return Promise.reject(error)
  },
)

export const getSetupStatus = () =>
  http.get<SetupStatus>('/auth/setup').then(r => r.data)

export const createAccount = (username: string, password: string, language: Language) =>
  http.post<CurrentUser>('/auth/setup', { username, password, language }).then(r => r.data)

export const login = (username: string, password: string) =>
  http.post<CurrentUser>('/auth/login', { username, password }).then(r => r.data)

export const logout = () =>
  http.post('/auth/logout').then(() => undefined)

export const getMe = () =>
  http.get<CurrentUser>('/auth/me').then(r => r.data)

export const saveLanguage = (language: Language) =>
  http.put<CurrentUser>('/auth/me/language', { language }).then(r => r.data)

export const changePassword = (currentPassword: string, newPassword: string) =>
  http.put('/auth/me/password', { current_password: currentPassword, new_password: newPassword }).then(() => undefined)

export const getApiKeys = () =>
  http.get<ApiKeyStatus[]>('/settings/api-keys').then(r => r.data)

export const saveAnthropicKey = (apiKey: string, password: string) =>
  http.put<ApiKeyStatus>('/settings/api-keys/anthropic', { api_key: apiKey, password }).then(r => r.data)

export const checkAnthropicKey = () =>
  http.post('/settings/api-keys/anthropic/check').then(() => undefined)

export const createQuiz = (quiz: QuizCreate) =>
  http.post<Quiz>('/quizzes', quiz).then(r => r.data)

export const estimateQuiz = (request: QuizEstimateRequest) =>
  http.post<QuizEstimate>('/quizzes/estimate', request).then(r => r.data)

export const listQuizzes = () =>
  http.get<QuizSummary[]>('/quizzes').then(r => r.data)

export const getQuiz = (id: number) =>
  http.get<Quiz>(`/quizzes/${id}`).then(r => r.data)

export const deleteQuiz = (id: number) =>
  http.delete(`/quizzes/${id}`).then(() => undefined)

export const updateQuiz = (id: number, update: QuizUpdate) =>
  http.patch<Quiz>(`/quizzes/${id}`, update).then(r => r.data)

export const startAttempt = (quizId: number, mode: AttemptMode) =>
  http.post<Attempt>(`/quizzes/${quizId}/attempts`, { mode }).then(r => r.data)

export const answerQuestion = (attemptId: number, questionId: number, chosenIndex: number | null) =>
  http.put<Attempt>(`/attempts/${attemptId}/answers/${questionId}`, { chosen_index: chosenIndex }).then(r => r.data)

export const listAttempts = () =>
  http.get<AttemptSummary[]>('/attempts').then(r => r.data)

export const getAttempt = (id: number) =>
  http.get<AttemptDetail>(`/attempts/${id}`).then(r => r.data)

export const listMaterials = () =>
  http.get<Material[]>('/materials').then(r => r.data)

export function uploadMaterial(file: File, name: string | null) {
  const form = new FormData()
  form.append('file', file)
  if (name) form.append('name', name)
  return http.post<Material>('/materials', form).then(r => r.data)
}

export const createTextMaterial = (name: string, text: string) =>
  http.post<Material>('/materials/text', { name, text }).then(r => r.data)

export const renameMaterial = (id: number, name: string) =>
  http.patch<Material>(`/materials/${id}`, { name }).then(r => r.data)

export const deleteMaterial = (id: number) =>
  http.delete(`/materials/${id}`).then(() => undefined)

export const materialFileUrl = (id: number, download = false) =>
  `/api/materials/${id}/file${download ? '?download=true' : ''}`

export const listTags = () =>
  http.get<string[]>('/tags').then(r => r.data)

export const listTopics = () =>
  http.get<string[]>('/topics').then(r => r.data)
