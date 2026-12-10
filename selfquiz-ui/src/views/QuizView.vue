<script setup lang="ts">
import { nextTick, onMounted, ref, watch } from 'vue'
import { RouterLink } from 'vue-router'
import { materialFileUrl } from '../api'
import { fmtDateTime, t } from '../i18n'
import { useQuiz } from '../composables/useQuiz'
import ConfirmDialog from '../components/ConfirmDialog.vue'
import Icon from '../components/Icon.vue'
import TagEditor from '../components/TagEditor.vue'
import TitleEditor from '../components/TitleEditor.vue'
import type { AttemptMode, Question } from '../types'

const props = defineProps<{ id: number }>()

const {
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
} = useQuiz()

const OPTION_LETTERS = ['A', 'B', 'C', 'D']

const confirmRestart = ref(false)
const resultSection = ref<HTMLElement | null>(null)

function optionClass(question: Question, optionIndex: number) {
  const chosen = answerFor(question)?.chosen_index
  return {
    'option--chosen': chosen === optionIndex,
    'option--correct': chosen === optionIndex && optionIndex === question.correct_index,
    'option--wrong': chosen === optionIndex && optionIndex !== question.correct_index,
    'option--answer': showsExplanations(question) && optionIndex === question.correct_index,
  }
}

function showsExplanations(question: Question) {
  return revealed.has(question.id) || answerFor(question)?.chosen_index === null
}

function verdict(question: Question) {
  const answer = answerFor(question)
  if (!answer) return null
  if (answer.chosen_index === null) return { text: t('quiz.revealed'), className: 'verdict--revealed' }
  return answer.is_correct
    ? { text: t('quiz.correct'), className: 'verdict--correct' }
    : { text: t('quiz.wrong'), className: 'verdict--wrong' }
}

function askRestart() {
  if (attempt.value && !finished.value && answeredCount.value > 0) confirmRestart.value = true
  else void startOver('all')
}

async function startOver(mode: AttemptMode) {
  if (await restart(mode)) {
    confirmRestart.value = false
    window.scrollTo({ top: 0, behavior: 'smooth' })
  }
}

watch(finished, async done => {
  if (!done) return
  await nextTick()
  resultSection.value?.scrollIntoView({ behavior: 'smooth', block: 'start' })
})

watch(() => props.id, load, { immediate: true })
onMounted(loadTagSuggestions)
</script>

<template>
  <RouterLink to="/" class="back-link">← {{ t('quiz.back') }}</RouterLink>

  <p v-if="loading" class="hint">{{ t('quiz.loading') }}</p>
  <p v-else-if="loadError" class="error-text" role="alert">{{ loadError }}</p>

  <template v-else-if="quiz">
    <header class="quiz-header">
      <TitleEditor :title="quiz.title" :topic="quiz.topic" :disabled="saving" @save="title => update({ title })" />
      <p class="quiz-list-meta">
        {{ t('home.questions', { count: quiz.question_count }) }} ·
        {{ t(`difficulties.${quiz.difficulty}`) }} ·
        {{ fmtDateTime(quiz.created_at, { dateStyle: 'medium', timeStyle: 'short' }) }} ·
        <RouterLink :to="{ name: 'results', query: { quiz: quiz.id } }">{{ t('quiz.results') }}</RouterLink>
      </p>
      <p v-if="quiz.material" class="quiz-topic quiz-material">
        <Icon name="file" :size="14" />
        {{ t('quiz.material') }}:
        <a :href="materialFileUrl(quiz.material.id)" target="_blank" rel="noopener">{{ quiz.material.name }}</a>
      </p>
      <p v-if="quiz.instructions" class="quiz-instructions">
        <span class="quiz-instructions-label">{{ t('quiz.instructions') }}:</span> {{ quiz.instructions }}
      </p>
      <TagEditor
        :tags="quiz.tags"
        :suggestions="tagSuggestions"
        :disabled="saving"
        @change="tags => update({ tags })"
      />
      <p v-if="saveError" class="error-text" role="alert">{{ saveError }}</p>
      <div v-if="attempt" class="attempt-bar">
        <p class="attempt-progress">
          <span v-if="isRepeat" class="attempt-mode">{{ t('quiz.repeatMode', { count: questions.length }) }} · </span>
          {{ t('quiz.progress', { answered: answeredCount, total: questions.length, correct: correctCount }) }}
        </p>
        <button
          v-if="!finished && answeredCount > 0"
          type="button"
          class="btn-secondary attempt-restart"
          :disabled="starting"
          @click="askRestart"
        >
          {{ t('quiz.restart') }}
        </button>
      </div>
    </header>

    <ol class="questions">
      <li v-for="question in questions" :id="`question-${question.id}`" :key="question.id" class="card question">
        <p class="question-text">
          <span class="question-number">{{ question.position }}.</span> {{ question.text }}
        </p>

        <div class="options" role="group" :aria-label="t('quiz.options')">
          <button
            v-for="(option, optionIndex) in question.options"
            :key="optionIndex"
            type="button"
            class="option"
            :class="optionClass(question, optionIndex)"
            :disabled="Boolean(answerFor(question)) || pending.has(question.id)"
            @click="choose(question, optionIndex)"
          >
            <span class="option-letter">{{ OPTION_LETTERS[optionIndex] }}</span>
            <span>{{ option }}</span>
          </button>
        </div>

        <p v-if="verdict(question)" class="verdict" :class="verdict(question)!.className">
          {{ verdict(question)!.text }}
        </p>

        <button
          v-if="!showsExplanations(question)"
          type="button"
          class="btn-secondary"
          :disabled="pending.has(question.id)"
          @click="reveal(question)"
        >
          {{ t('quiz.showAnswer') }}
        </button>
        <ul v-else class="answer" :aria-label="t('quiz.explanations')">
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

    <p v-if="answerError" class="error-text answer-error" role="alert">{{ answerError }}</p>

    <section
      v-if="finished"
      ref="resultSection"
      class="card quiz-result"
      aria-labelledby="quiz-result-title"
      aria-live="polite"
    >
      <h2 id="quiz-result-title" class="quiz-result-title">
        {{ t('quiz.result', { correct: correctCount, total: questions.length }) }}
      </h2>
      <template v-if="missedQuestions.length">
        <p class="quiz-result-label">{{ t('quiz.missed') }}</p>
        <ul class="quiz-result-missed">
          <li v-for="question in missedQuestions" :key="question.id">
            <a :href="`#question-${question.id}`">{{ question.position }}. {{ question.text }}</a>
          </li>
        </ul>
      </template>
      <p v-else class="quiz-result-label">{{ t('quiz.allCorrect') }}</p>
      <div class="quiz-result-actions">
        <button
          v-if="missedQuestions.length"
          type="button"
          class="btn-primary"
          :disabled="starting"
          @click="startOver('wrong')"
        >
          {{ t('quiz.repeatWrong', { count: missedQuestions.length }) }}
        </button>
        <button type="button" class="btn-secondary" :disabled="starting" @click="startOver('all')">
          {{ t('quiz.restart') }}
        </button>
      </div>
    </section>

    <ConfirmDialog
      :open="confirmRestart"
      :title="t('quiz.restartTitle')"
      :message="t('quiz.restartMessage')"
      :confirm-label="starting ? t('quiz.starting') : t('quiz.restart')"
      :cancel-label="t('quiz.restartCancel')"
      :busy="starting"
      :error="confirmRestart ? answerError : ''"
      @confirm="startOver('all')"
      @cancel="confirmRestart = false"
    />
  </template>
</template>
