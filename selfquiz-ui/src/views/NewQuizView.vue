<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, onMounted, ref, useId, watch } from 'vue'
import { onBeforeRouteLeave, RouterLink, useRoute, useRouter } from 'vue-router'
import ConfirmDialog from '../components/ConfirmDialog.vue'
import TopicInput from '../components/TopicInput.vue'
import { listMaterials, listTopics } from '../api'
import { intlLocale, language, t, type MessageKey } from '../i18n'
import { useNewQuiz } from '../composables/useNewQuiz'
import { useQuizEstimate } from '../composables/useQuizEstimate'
import type { Difficulty, Material, QuizEstimateRequest } from '../types'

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
const SOURCES: Source[] = ['topic', 'material']
const PDF_MEDIA_TYPE = 'application/pdf'

type Field = 'material' | 'pages' | 'topic' | 'title' | 'questionCount'
type Source = 'topic' | 'material'

const route = useRoute()
const router = useRouter()
const { creating, progress, createError, apiKeyMissing, clearCreateError, create } = useNewQuiz()

function materialFromQuery() {
  const value = Number(route.query.material)
  return Number.isInteger(value) && value > 0 ? value : null
}

const initialMaterialId = materialFromQuery()

const ids = {
  source: useId(),
  material: useId(),
  pages: useId(),
  topic: useId(),
  title: useId(),
  questionCount: useId(),
  difficulty: useId(),
  instructions: useId(),
}
const topicInput = ref<InstanceType<typeof TopicInput> | null>(null)
const titleInput = ref<HTMLInputElement | null>(null)
const countInput = ref<HTMLInputElement | null>(null)
const materialSelect = ref<HTMLSelectElement | null>(null)
const pageFromInput = ref<HTMLInputElement | null>(null)

const source = ref<Source>(initialMaterialId === null ? 'topic' : 'material')
const materialId = ref<number | ''>(initialMaterialId ?? '')
const materials = ref<Material[]>([])
const materialsLoading = ref(false)
const materialsError = ref(false)
const pageFrom = ref<number | ''>('')
const pageTo = ref<number | ''>('')
const topic = ref('')
const title = ref('')
const titleEdited = ref(false)
const questionCount = ref<number | ''>(DEFAULT_QUESTIONS)
const difficulty = ref<Difficulty>(DEFAULT_DIFFICULTY)
const instructions = ref('')
const topicSuggestions = ref<string[]>([])
const submitted = ref(false)
const now = ref(Date.now())
const leaveConfirmOpen = ref(false)
let timer: number | undefined
let resolveLeave: ((leave: boolean) => void) | null = null
let left = false

const errors = computed<Partial<Record<Field, MessageKey>>>(() => {
  const found: Partial<Record<Field, MessageKey>> = {}
  if (source.value === 'material' && materialId.value === '') found.material = 'newQuiz.errors.materialRequired'
  if (pagesShown.value && !validPages()) found.pages = 'newQuiz.errors.pageRange'
  if (source.value === 'topic' && !topic.value.trim()) found.topic = 'newQuiz.errors.topicRequired'
  if (!title.value.trim()) found.title = 'newQuiz.errors.titleRequired'
  const count = questionCount.value
  if (count === '' || !Number.isInteger(count) || count < MIN_QUESTIONS || count > MAX_QUESTIONS) {
    found.questionCount = 'newQuiz.errors.questionCount'
  }
  return found
})

const shownErrors = computed(() => (submitted.value ? errors.value : {}))
const elapsedSeconds = computed(() => (progress.value ? Math.max(0, Math.floor((now.value - progress.value.startedAt) / 1000)) : 0))
const selectedMaterial = computed(() =>
  source.value === 'material' ? (materials.value.find(material => material.id === materialId.value) ?? null) : null,
)
const titleBase = computed(() => topic.value.trim() || selectedMaterial.value?.name || '')
const pagesShown = computed(() => selectedMaterial.value?.media_type === PDF_MEDIA_TYPE)
const pageCount = computed(() => selectedMaterial.value?.page_count ?? null)
const summarySource = computed(() => {
  if (source.value === 'topic') return topic.value.trim() || '—'
  const name = selectedMaterial.value?.name ?? '—'
  if (!pagesShown.value || (pageFrom.value === '' && pageTo.value === '')) return name
  return t('newQuiz.summaryPages', {
    name,
    from: pageFrom.value === '' ? 1 : pageFrom.value,
    to: pageTo.value === '' ? (pageCount.value ?? '…') : pageTo.value,
  })
})

function validPage(value: number | '') {
  return value === '' || (Number.isInteger(value) && value >= 1 && (pageCount.value === null || value <= pageCount.value))
}

function validPages() {
  const from = pageFrom.value
  const to = pageTo.value
  return validPage(from) && validPage(to) && (from === '' || to === '' || from <= to)
}

function estimateRequestFor(): QuizEstimateRequest | null {
  if (creating.value) return null
  const blocking = Object.keys(errors.value).filter(field => field !== 'title')
  if (blocking.length) return null
  const pages = pagesShown.value
  return {
    topic: topic.value.trim() || null,
    material_id: source.value === 'material' ? (materialId.value as number) : null,
    page_from: pages && pageFrom.value !== '' ? pageFrom.value : null,
    page_to: pages && pageTo.value !== '' ? pageTo.value : null,
    question_count: questionCount.value as number,
    language: language.value,
    difficulty: difficulty.value,
    instructions: instructions.value.trim() || null,
  }
}

const { estimate, estimating, estimateError, blocks: estimateBlocks } = useQuizEstimate(estimateRequestFor)

function usd(value: number) {
  return new Intl.NumberFormat(intlLocale.value, {
    style: 'currency',
    currency: 'USD',
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  }).format(value)
}

function tokens(value: number) {
  return new Intl.NumberFormat(intlLocale.value).format(value)
}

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

watch(materialId, () => {
  pageFrom.value = ''
  pageTo.value = ''
})

watch(titleBase, value => {
  if (!titleEdited.value) title.value = defaultTitle(value)
})

watch(
  creating,
  active => {
    window.clearInterval(timer)
    if (!active) return
    now.value = Date.now()
    timer = window.setInterval(() => (now.value = Date.now()), 1000)
  },
  { immediate: true },
)

function warnBeforeUnload(event: BeforeUnloadEvent) {
  if (creating.value) event.preventDefault()
}

function answerLeave(leave: boolean) {
  leaveConfirmOpen.value = false
  resolveLeave?.(leave)
  resolveLeave = null
}

onBeforeRouteLeave(() => {
  if (!creating.value) return true
  answerLeave(false)
  leaveConfirmOpen.value = true
  return new Promise<boolean>(resolve => (resolveLeave = resolve))
})

onMounted(async () => {
  window.addEventListener('beforeunload', warnBeforeUnload)
  clearCreateError()
  void loadTopicSuggestions()
  void loadMaterials()
  await nextTick()
  focusFirstField()
})

onBeforeUnmount(() => {
  left = true
  window.clearInterval(timer)
  window.removeEventListener('beforeunload', warnBeforeUnload)
})

async function loadTopicSuggestions() {
  try {
    topicSuggestions.value = await listTopics()
  } catch {
    topicSuggestions.value = []
  }
}

async function loadMaterials() {
  materialsLoading.value = true
  materialsError.value = false
  try {
    materials.value = await listMaterials()
  } catch {
    materials.value = []
    materialsError.value = true
  } finally {
    materialsLoading.value = false
  }
}

function focusFirstField() {
  if (source.value === 'material' && materialId.value === '') materialSelect.value?.focus()
  else topicInput.value?.focus()
}

async function chooseSource(value: Source) {
  source.value = value
  submitted.value = false
  await nextTick()
  focusFirstField()
}

function focusFirstError() {
  if (errors.value.material) materialSelect.value?.focus()
  else if (errors.value.pages) pageFromInput.value?.focus()
  else if (errors.value.topic) topicInput.value?.focus()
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
  const request = estimateRequestFor()
  if (!request) return
  if (estimateBlocks.value) {
    if (pagesShown.value) pageFromInput.value?.focus()
    else materialSelect.value?.focus()
    return
  }
  const quiz = await create({ ...request, title: title.value.trim() }, titleBase.value)
  answerLeave(false)
  if (quiz && !left) await router.push({ name: 'quiz', params: { id: quiz.id } })
}
</script>

<template>
  <RouterLink to="/" class="back-link">← {{ t('quiz.back') }}</RouterLink>
  <header class="page-header">
    <h1>{{ t('newQuiz.title') }}</h1>
  </header>

  <div v-if="creating && progress" class="card new-quiz-progress" role="status" aria-live="polite">
    <span class="spinner" aria-hidden="true"></span>
    <p class="new-quiz-progress-title">
      {{ t('newQuiz.progress', { count: progress.questionCount, topic: progress.label }) }}
    </p>
    <p class="field-hint">{{ t('newQuiz.progressHint') }}</p>
    <p class="new-quiz-elapsed">{{ t('newQuiz.elapsed', { seconds: elapsedSeconds }) }}</p>
  </div>

  <form v-else class="new-quiz-layout" novalidate @submit.prevent="submit">
    <div class="card new-quiz-form">
      <div class="form-field">
        <span :id="ids.source" class="field-label">{{ t('newQuiz.source') }}</span>
        <div class="segmented" role="group" :aria-labelledby="ids.source">
          <button
            v-for="option in SOURCES"
            :key="option"
            type="button"
            class="segmented-option"
            :class="{ 'segmented-option--active': option === source }"
            :aria-pressed="option === source"
            @click="chooseSource(option)"
          >
            {{ t(`newQuiz.sources.${option}`) }}
          </button>
        </div>
      </div>

      <div v-if="source === 'material'" class="form-field">
        <label class="field-label" :for="ids.material">{{ t('newQuiz.material') }}</label>
        <select
          :id="ids.material"
          ref="materialSelect"
          class="input input--select"
          v-model="materialId"
          :disabled="materialsLoading"
          :aria-invalid="Boolean(shownErrors.material)"
          :aria-describedby="describedBy('material')"
        >
          <option value="">
            {{ materialsLoading ? t('newQuiz.materialsLoading') : t('newQuiz.materialPlaceholder') }}
          </option>
          <option v-for="material in materials" :key="material.id" :value="material.id">{{ material.name }}</option>
        </select>
        <p v-if="shownErrors.material" :id="`${ids.material}-error`" class="field-error">
          {{ t(shownErrors.material) }}
        </p>
        <p v-else :id="`${ids.material}-hint`" class="field-hint">
          <template v-if="materialsError">{{ t('newQuiz.materialsError') }}</template>
          <template v-else-if="!materialsLoading && materials.length === 0">
            {{ t('newQuiz.noMaterials') }}
            <RouterLink :to="{ name: 'materials' }">{{ t('newQuiz.openMaterials') }}</RouterLink>
          </template>
          <template v-else>{{ t('newQuiz.materialHint') }}</template>
        </p>
      </div>

      <fieldset v-if="pagesShown" class="form-field page-range">
        <legend :id="ids.pages" class="field-label">
          {{ t('newQuiz.pages') }} <span class="field-optional">{{ t('newQuiz.optional') }}</span>
        </legend>
        <div class="page-range-inputs">
          <input
            ref="pageFromInput"
            v-model.number="pageFrom"
            class="input input--count"
            type="number"
            inputmode="numeric"
            min="1"
            :max="pageCount ?? undefined"
            :placeholder="t('newQuiz.pageFrom')"
            :aria-label="t('newQuiz.pageFromLabel')"
            :aria-invalid="Boolean(shownErrors.pages)"
            :aria-describedby="describedBy('pages')"
          />
          <span aria-hidden="true">–</span>
          <input
            v-model.number="pageTo"
            class="input input--count"
            type="number"
            inputmode="numeric"
            min="1"
            :max="pageCount ?? undefined"
            :placeholder="t('newQuiz.pageTo')"
            :aria-label="t('newQuiz.pageToLabel')"
            :aria-invalid="Boolean(shownErrors.pages)"
            :aria-describedby="describedBy('pages')"
          />
        </div>
        <p v-if="shownErrors.pages" :id="`${ids.pages}-error`" class="field-error">
          {{ t(shownErrors.pages, { count: pageCount ?? '?' }) }}
        </p>
        <p v-else :id="`${ids.pages}-hint`" class="field-hint">
          {{ pageCount === null ? t('newQuiz.pagesHintUnknown') : t('newQuiz.pagesHint', { count: pageCount }) }}
        </p>
      </fieldset>

      <div class="form-field">
        <label class="field-label" :for="ids.topic">
          {{ source === 'material' ? t('newQuiz.materialTopic') : t('newQuiz.topic') }}
          <span v-if="source === 'material'" class="field-optional">{{ t('newQuiz.optional') }}</span>
        </label>
        <TopicInput
          :id="ids.topic"
          ref="topicInput"
          v-model="topic"
          :suggestions="topicSuggestions"
          :maxlength="TEXT_MAX_LENGTH"
          :placeholder="source === 'material' ? t('newQuiz.materialTopicPlaceholder') : t('newQuiz.topicPlaceholder')"
          :aria-invalid="Boolean(shownErrors.topic)"
          :aria-describedby="describedBy('topic')"
          @submit="submit"
        />
        <div class="field-footer">
          <p v-if="shownErrors.topic" :id="`${ids.topic}-error`" class="field-error">{{ t(shownErrors.topic) }}</p>
          <p v-else :id="`${ids.topic}-hint`" class="field-hint">
            {{ source === 'material' ? t('newQuiz.materialTopicHint') : t('newQuiz.topicHint') }}
          </p>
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

    </div>

    <aside class="card new-quiz-summary">
      <h2 class="new-quiz-summary-title">{{ t('newQuiz.summary') }}</h2>
      <dl class="new-quiz-facts">
        <dt>{{ t(`newQuiz.sources.${source}`) }}</dt>
        <dd>{{ summarySource }}</dd>
        <dt>{{ t('newQuiz.questionCount') }}</dt>
        <dd>{{ questionCount === '' ? '—' : questionCount }} · {{ t(`difficulties.${difficulty}`) }}</dd>
      </dl>

      <div class="quiz-estimate" aria-live="polite">
        <p v-if="estimating" class="field-hint">{{ t('newQuiz.estimating') }}</p>
        <p v-else-if="estimateError" class="quiz-estimate-error" :class="{ 'form-error': estimateBlocks }" role="alert">
          {{ estimateError }}
        </p>
        <template v-else-if="estimate">
          <p v-if="!estimate.fits" class="form-error" role="alert">
            {{
              t('newQuiz.tooLong', {
                tokens: tokens(estimate.input_tokens),
                limit: tokens(estimate.context_window),
              })
            }}
          </p>
          <template v-else>
            <p class="quiz-estimate-cost">
              {{
                t('newQuiz.estimate', {
                  min: usd(estimate.cost_min_usd),
                  max: usd(estimate.cost_max_usd),
                  tokens: tokens(estimate.input_tokens),
                })
              }}
            </p>
            <p class="field-hint">{{ t('newQuiz.estimateNote', { date: estimate.prices_checked }) }}</p>
          </template>
        </template>
      </div>

      <p v-if="createError" class="form-error" role="alert">
        {{ createError }}
        <RouterLink v-if="apiKeyMissing" :to="{ name: 'settings' }">{{ t('newQuiz.openSettings') }}</RouterLink>
      </p>

      <button class="btn-primary new-quiz-submit" type="submit">{{ t('newQuiz.create') }}</button>
      <RouterLink to="/" class="new-quiz-cancel">{{ t('newQuiz.cancel') }}</RouterLink>
      <p class="new-quiz-language">
        {{ t('newQuiz.languageNote') }}
        <RouterLink :to="{ name: 'settings' }">{{ t('newQuiz.changeLanguage') }}</RouterLink>
      </p>
    </aside>
  </form>

  <ConfirmDialog
    :open="leaveConfirmOpen"
    :title="t('newQuiz.leaveTitle')"
    :message="t('newQuiz.leaveMessage')"
    :confirm-label="t('newQuiz.leaveConfirm')"
    :cancel-label="t('newQuiz.leaveCancel')"
    @confirm="answerLeave(true)"
    @cancel="answerLeave(false)"
  />
</template>
