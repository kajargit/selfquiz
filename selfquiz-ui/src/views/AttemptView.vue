<script setup lang="ts">
import { computed, watch } from 'vue'
import { RouterLink } from 'vue-router'
import { fmtDateTime, t } from '../i18n'
import { scorePercent, useAttemptDetail } from '../composables/useResults'
import type { AttemptAnswer, Question } from '../types'

const props = defineProps<{ id: number }>()

const { attempt, loading, loadError, load } = useAttemptDetail()

const OPTION_LETTERS = ['A', 'B', 'C', 'D']

const answers = computed(
  () => new Map<number, AttemptAnswer>(attempt.value?.answers.map(answer => [answer.question_id, answer]) ?? []),
)

function optionClass(question: Question, optionIndex: number) {
  const chosen = answers.value.get(question.id)?.chosen_index
  return {
    'option--chosen': chosen === optionIndex,
    'option--correct': chosen === optionIndex && optionIndex === question.correct_index,
    'option--wrong': chosen === optionIndex && optionIndex !== question.correct_index,
    'option--answer': optionIndex === question.correct_index,
  }
}

function verdict(question: Question) {
  const answer = answers.value.get(question.id)
  if (!answer) return { text: t('attempt.unanswered'), className: 'verdict--revealed' }
  if (answer.chosen_index === null) return { text: t('quiz.revealed'), className: 'verdict--revealed' }
  return answer.is_correct
    ? { text: t('quiz.correct'), className: 'verdict--correct' }
    : { text: t('quiz.wrong'), className: 'verdict--wrong' }
}

watch(() => props.id, load, { immediate: true })
</script>

<template>
  <RouterLink :to="{ name: 'results' }" class="back-link">← {{ t('attempt.back') }}</RouterLink>

  <p v-if="loading" class="hint">{{ t('attempt.loading') }}</p>
  <p v-else-if="loadError" class="error-text" role="alert">{{ loadError }}</p>

  <template v-else-if="attempt">
    <header class="quiz-header">
      <h1 class="title-heading">{{ attempt.quiz.title }}</h1>
      <p v-if="attempt.quiz.topic" class="quiz-topic">{{ attempt.quiz.topic }}</p>
      <p class="quiz-list-meta">
        {{ fmtDateTime(attempt.finished_at ?? attempt.started_at, { dateStyle: 'medium', timeStyle: 'short' }) }} ·
        {{ t(`modes.${attempt.mode}`) }}
      </p>
      <div class="attempt-bar">
        <p class="attempt-progress">
          <template v-if="attempt.finished_at">
            {{ t('attempt.score', { correct: attempt.correct, total: attempt.total, percent: scorePercent(attempt) }) }}
          </template>
          <template v-else>
            {{ t('results.inProgress') }} ·
            {{ t('attempt.progress', { answered: attempt.answered, total: attempt.total, correct: attempt.correct }) }}
          </template>
        </p>
        <RouterLink :to="{ name: 'quiz', params: { id: attempt.quiz.id } }" class="btn-secondary attempt-open-quiz">
          {{ t('attempt.openQuiz') }}
        </RouterLink>
      </div>
    </header>

    <ol class="questions">
      <li v-for="question in attempt.questions" :key="question.id" class="card question">
        <p class="question-text">
          <span class="question-number">{{ question.position }}.</span> {{ question.text }}
        </p>

        <div class="options">
          <div
            v-for="(option, optionIndex) in question.options"
            :key="optionIndex"
            class="option option--static"
            :class="optionClass(question, optionIndex)"
          >
            <span class="option-letter">{{ OPTION_LETTERS[optionIndex] }}</span>
            <span>{{ option }}</span>
            <span v-if="answers.get(question.id)?.chosen_index === optionIndex" class="option-tag">
              {{ t('attempt.yourAnswer') }}
            </span>
          </div>
        </div>

        <p class="verdict" :class="verdict(question).className">{{ verdict(question).text }}</p>

        <ul class="answer" :aria-label="t('quiz.explanations')">
          <li
            v-for="(explanation, optionIndex) in question.explanations"
            :key="optionIndex"
            class="answer-item"
            :class="{ 'answer-item--correct': optionIndex === question.correct_index }"
          >
            <p class="answer-option">
              <span class="option-letter">{{ OPTION_LETTERS[optionIndex] }}</span>
              <span>{{ question.options[optionIndex] }}</span>
              <span v-if="optionIndex === question.correct_index" class="answer-badge">{{ t('quiz.answer') }}</span>
            </p>
            <p class="answer-explanation">{{ explanation }}</p>
          </li>
        </ul>
      </li>
    </ol>
  </template>
</template>
