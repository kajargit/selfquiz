import type { Language } from './i18n'

export interface CurrentUser {
  id: number
  username: string
  language: Language
}

export interface ApiKeyStatus {
  provider: 'anthropic'
  configured: boolean
  last4: string | null
  updated_at: string | null
}

export interface SetupStatus {
  needs_setup: boolean
}

export type Difficulty = 'beginner' | 'intermediate' | 'expert'

export interface QuizCreate {
  title: string
  topic: string
  question_count: number
  language: Language
  difficulty: Difficulty
  instructions: string | null
}

export interface AttemptResult {
  answered: number
  correct: number
  total: number
  finished: boolean
}

export interface QuizSummary {
  id: number
  title: string
  topic: string
  language: Language
  question_count: number
  difficulty: Difficulty
  model: string
  created_at: string
  tags: string[]
  last_result: AttemptResult | null
}

export interface QuizUpdate {
  title?: string
  tags?: string[]
}

export interface Question {
  id: number
  position: number
  text: string
  options: string[]
  correct_index: number
  explanations: string[]
}

export interface AttemptAnswer {
  question_id: number
  chosen_index: number | null
  is_correct: boolean
}

export interface Attempt {
  id: number
  mode: AttemptMode
  question_ids: number[]
  started_at: string
  finished_at: string | null
  answers: AttemptAnswer[]
}

export type AttemptMode = 'all' | 'wrong'

export interface Quiz extends QuizSummary {
  instructions: string | null
  questions: Question[]
  attempt: Attempt | null
}

export interface AttemptQuiz {
  id: number
  title: string
  topic: string
  tags: string[]
}

export interface AttemptSummary {
  id: number
  mode: AttemptMode
  started_at: string
  finished_at: string | null
  answered: number
  correct: number
  total: number
  quiz: AttemptQuiz
}

export interface AttemptDetail extends AttemptSummary {
  answers: AttemptAnswer[]
  questions: Question[]
}
