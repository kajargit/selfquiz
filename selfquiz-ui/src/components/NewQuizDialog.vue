<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, ref, useId, watch } from 'vue'
import { RouterLink, useRouter } from 'vue-router'
import Icon from './Icon.vue'
import TopicInput from './TopicInput.vue'
import { listTopics } from '../api'
import { language, t, type MessageKey } from '../i18n'
import { useNewQuiz } from '../composables/useNewQuiz'
import type { Difficulty } from '../types'

const TEXT_MAX_LENGTH = 200
const COUNTER_FROM = 160
const DEFAULT_TITLE_LENGTH = 60
const MIN_QUESTIONS = 1
const MAX_QUESTIONS = 20
const DEFAULT_QUESTIONS = 10
const INSTRUCTIONS_MAX_LENGTH = 500
const INSTRUCTIONS_COUNTER_FROM = 400
const DIFFICULTIES: Difficulty[] = ['beginner', 'intermediate', 'expert']
const DEFAULT_DIFFICULTY: Difficulty = 'intermediate'

type Field = 'topic' | 'title' | 'questionCount'

const router = useRouter()
const { dialogOpen, creating, createError, apiKeyMissing, closeNewQuiz, create } = useNewQuiz()

const ids = {
  topic: useId(),
  title: useId(),
  questionCount: useId(),
  difficulty: useId(),
  instructions: useId(),
}
const dialog = ref<HTMLDialogElement | null>(null)
const topicInput = ref<InstanceType<typeof TopicInput> | null>(null)
const titleInput = ref<HTMLInputElement | null>(null)
const countInput = ref<HTMLInputElement | null>(null)

const topic = ref('')
const title = ref('')
const titleEdited = ref(false)
const questionCount = ref<number | ''>(DEFAULT_QUESTIONS)
const difficulty = ref<Difficulty>(DEFAULT_DIFFICULTY)
const instructions = ref('')
const topicSuggestions = ref<string[]>([])
const submitted = ref(false)
const elapsedSeconds = ref(0)
let timer: number | undefined

const errors = computed<Partial<Record<Field, MessageKey>>>(() => {
  const found: Partial<Record<Field, MessageKey>> = {}
  if (!topic.value.trim()) found.topic = 'newQuiz.errors.topicRequired'
  if (!title.value.trim()) found.title = 'newQuiz.errors.titleRequired'
  const count = questionCount.value
  if (count === '' || !Number.isInteger(count) || count < MIN_QUESTIONS || count > MAX_QUESTIONS) {
    found.questionCount = 'newQuiz.errors.questionCount'
  }
  return found
})

const shownErrors = computed(() => (submitted.value ? errors.value : {}))
const progressCount = computed(() => (questionCount.value === '' ? DEFAULT_QUESTIONS : questionCount.value))

function defaultTitle(value: string) {
  const text = value.trim().replace(/\s+/g, ' ')
  if (text.length <= DEFAULT_TITLE_LENGTH) return text
  const cut = text.slice(0, DEFAULT_TITLE_LENGTH)
  const lastSpace = cut.lastIndexOf(' ')
  return `${(lastSpace > 0 ? cut.slice(0, lastSpace) : cut).replace(/[\s,.;:–-]+$/, '')}…`
}

function describedBy(field: Field) {
  return shownErrors.value[field] ? `${ids[field]}-error` : `${ids[field]}-hint`
}

watch(topic, value => {
  if (!titleEdited.value) title.value = defaultTitle(value)
})

watch(creating, active => {
  window.clearInterval(timer)
  if (!active) return
  elapsedSeconds.value = 0
  timer = window.setInterval(() => elapsedSeconds.value++, 1000)
})

onBeforeUnmount(() => window.clearInterval(timer))

async function loadTopicSuggestions() {
  try {
    topicSuggestions.value = await listTopics()
  } catch {
    topicSuggestions.value = []
  }
}

watch(dialogOpen, async open => {
  const element = dialog.value
  if (!element) return
  if (open && !element.open) {
    topic.value = ''
    title.value = ''
    titleEdited.value = false
    questionCount.value = DEFAULT_QUESTIONS
    difficulty.value = DEFAULT_DIFFICULTY
    instructions.value = ''
    submitted.value = false
    void loadTopicSuggestions()
    element.showModal()
    await nextTick()
    topicInput.value?.focus()
  }
  if (!open && element.open) element.close()
})

function onCancel(event: Event) {
  event.preventDefault()
  closeNewQuiz()
}

function focusFirstError() {
  if (errors.value.topic) topicInput.value?.focus()
  else if (errors.value.title) titleInput.value?.focus()
  else countInput.value?.focus()
}

async function submit() {
  if (creating.value) return
  submitted.value = true
  if (Object.keys(errors.value).length) {
    focusFirstError()
    return
  }
  const quiz = await create({
    title: title.value.trim(),
    topic: topic.value.trim(),
    question_count: questionCount.value as number,
    language: language.value,
    difficulty: difficulty.value,
    instructions: instructions.value.trim() || null,
  })
  if (quiz) await router.push({ name: 'quiz', params: { id: quiz.id } })
}
</script>

<template>
  <dialog ref="dialog" class="dialog dialog--wide" aria-labelledby="new-quiz-title" @cancel="onCancel">
    <div class="dialog-header">
      <h2 id="new-quiz-title" class="dialog-title">{{ t('newQuiz.title') }}</h2>
      <button
        v-if="!creating"
        type="button"
        class="btn-icon"
        :aria-label="t('newQuiz.close')"
        :title="t('newQuiz.close')"
        @click="closeNewQuiz"
      >
        <Icon name="x" />
      </button>
    </div>

    <div v-if="creating" class="new-quiz-progress" role="status" aria-live="polite">
      <span class="spinner" aria-hidden="true"></span>
      <p class="new-quiz-progress-title">
        {{ t('newQuiz.progress', { count: progressCount, topic: topic.trim() }) }}
      </p>
      <p class="field-hint">{{ t('newQuiz.progressHint') }}</p>
      <p class="new-quiz-elapsed">{{ t('newQuiz.elapsed', { seconds: elapsedSeconds }) }}</p>
    </div>

    <form v-else class="new-quiz-form" novalidate @submit.prevent="submit">
      <div class="form-field">
        <label class="field-label" :for="ids.topic">{{ t('newQuiz.topic') }}</label>
        <TopicInput
          :id="ids.topic"
          ref="topicInput"
          v-model="topic"
          :suggestions="topicSuggestions"
          :maxlength="TEXT_MAX_LENGTH"
          :placeholder="t('newQuiz.topicPlaceholder')"
          :aria-invalid="Boolean(shownErrors.topic)"
          :aria-describedby="describedBy('topic')"
          @submit="submit"
        />
        <div class="field-footer">
          <p v-if="shownErrors.topic" :id="`${ids.topic}-error`" class="field-error">{{ t(shownErrors.topic) }}</p>
          <p v-else :id="`${ids.topic}-hint`" class="field-hint">{{ t('newQuiz.topicHint') }}</p>
          <span v-if="topic.length >= COUNTER_FROM" class="field-counter">
            {{ topic.length }}/{{ TEXT_MAX_LENGTH }}
          </span>
        </div>
      </div>

      <div class="form-field">
        <label class="field-label" :for="ids.title">{{ t('newQuiz.titleLabel') }}</label>
        <input
          :id="ids.title"
          ref="titleInput"
          v-model="title"
          class="input"
          type="text"
          :maxlength="TEXT_MAX_LENGTH"
          :placeholder="t('newQuiz.titlePlaceholder')"
          :aria-invalid="Boolean(shownErrors.title)"
          :aria-describedby="describedBy('title')"
          @input="titleEdited = true"
        />
        <p v-if="shownErrors.title" :id="`${ids.title}-error`" class="field-error">{{ t(shownErrors.title) }}</p>
        <p v-else :id="`${ids.title}-hint`" class="field-hint">{{ t('newQuiz.titleHint') }}</p>
      </div>

      <div class="form-field">
        <span :id="ids.difficulty" class="field-label">{{ t('newQuiz.difficulty') }}</span>
        <div
          class="segmented"
          role="group"
          :aria-labelledby="ids.difficulty"
          :aria-describedby="`${ids.difficulty}-hint`"
        >
          <button
            v-for="option in DIFFICULTIES"
            :key="option"
            type="button"
            class="segmented-option"
            :class="{ 'segmented-option--active': option === difficulty }"
            :aria-pressed="option === difficulty"
            @click="difficulty = option"
          >
            {{ t(`difficulties.${option}`) }}
          </button>
        </div>
        <p :id="`${ids.difficulty}-hint`" class="field-hint">{{ t(`newQuiz.difficultyHints.${difficulty}`) }}</p>
      </div>

      <div class="form-field">
        <label class="field-label" :for="ids.questionCount">{{ t('newQuiz.questionCount') }}</label>
        <input
          :id="ids.questionCount"
          ref="countInput"
          v-model.number="questionCount"
          class="input input--count"
          type="number"
          inputmode="numeric"
          :min="MIN_QUESTIONS"
          :max="MAX_QUESTIONS"
          step="1"
          :aria-invalid="Boolean(shownErrors.questionCount)"
          :aria-describedby="describedBy('questionCount')"
        />
        <p v-if="shownErrors.questionCount" :id="`${ids.questionCount}-error`" class="field-error">
          {{ t(shownErrors.questionCount) }}
        </p>
        <p v-else :id="`${ids.questionCount}-hint`" class="field-hint">{{ t('newQuiz.questionCountHint') }}</p>
      </div>

      <div class="form-field">
        <label class="field-label" :for="ids.instructions">
          {{ t('newQuiz.instructions') }} <span class="field-optional">{{ t('newQuiz.optional') }}</span>
        </label>
        <textarea
          :id="ids.instructions"
          v-model="instructions"
          class="input instructions-textarea"
          rows="2"
          :maxlength="INSTRUCTIONS_MAX_LENGTH"
          :placeholder="t('newQuiz.instructionsPlaceholder')"
          :aria-describedby="`${ids.instructions}-hint`"
        ></textarea>
        <div class="field-footer">
          <p :id="`${ids.instructions}-hint`" class="field-hint">{{ t('newQuiz.instructionsHint') }}</p>
          <span v-if="instructions.length >= INSTRUCTIONS_COUNTER_FROM" class="field-counter">
            {{ instructions.length }}/{{ INSTRUCTIONS_MAX_LENGTH }}
          </span>
        </div>
      </div>

      <p v-if="createError" class="form-error" role="alert">
        {{ createError }}
        <RouterLink v-if="apiKeyMissing" :to="{ name: 'settings' }" @click="closeNewQuiz">
          {{ t('newQuiz.openSettings') }}
        </RouterLink>
      </p>

      <div class="new-quiz-footer">
        <p class="new-quiz-language">
          {{ t('newQuiz.languageNote') }}
          <RouterLink :to="{ name: 'settings' }" @click="closeNewQuiz">{{ t('newQuiz.changeLanguage') }}</RouterLink>
        </p>
        <div class="new-quiz-actions">
          <button type="button" class="btn-secondary" @click="closeNewQuiz">{{ t('newQuiz.cancel') }}</button>
          <button class="btn-primary" type="submit">{{ t('newQuiz.create') }}</button>
        </div>
      </div>
    </form>
  </dialog>
</template>
