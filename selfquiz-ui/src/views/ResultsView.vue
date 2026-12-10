<script setup lang="ts">
import { computed, onMounted, useId } from 'vue'
import { RouterLink, useRoute, useRouter } from 'vue-router'
import { fmtDateTime, t } from '../i18n'
import { scorePercent, useAttemptList } from '../composables/useResults'
import { useTagFilter } from '../composables/useTagFilter'
import ScoreChart from '../components/ScoreChart.vue'
import { tagColorClass } from '../tagColors'
import type { AttemptSummary } from '../types'

const route = useRoute()
const router = useRouter()
const { attempts, loading, loadError, load } = useAttemptList()
const quizFilterId = useId()

const { selectedTags, allTags, matches, isSelected, toggleTag, clearFilter } = useTagFilter(() =>
  attempts.value.map(attempt => attempt.quiz.tags),
)

const quizOptions = computed(() => {
  const byId = new Map(attempts.value.map(attempt => [attempt.quiz.id, attempt.quiz]))
  return [...byId.values()].sort((a, b) => a.title.localeCompare(b.title))
})

const selectedQuizId = computed(() => {
  const value = Number(route.query.quiz)
  return Number.isInteger(value) && value > 0 ? value : null
})

const filtered = computed(() =>
  attempts.value.filter(
    attempt =>
      (selectedQuizId.value === null || attempt.quiz.id === selectedQuizId.value) && matches(attempt.quiz.tags),
  ),
)

const finished = computed(() => filtered.value.filter(attempt => attempt.finished_at))

const stats = computed(() => {
  const count = finished.value.length
  const average = count
    ? Math.round(finished.value.reduce((sum, attempt) => sum + scorePercent(attempt), 0) / count)
    : null
  return { count, average, quizzes: new Set(finished.value.map(attempt => attempt.quiz.id)).size }
})

const filterActive = computed(() => selectedQuizId.value !== null || selectedTags.value.length > 0)

function selectQuiz(event: Event) {
  const value = (event.target as HTMLSelectElement).value
  router.replace({ query: { ...route.query, quiz: value || undefined } })
}

function clearAllFilters() {
  router.replace({ query: { ...route.query, quiz: undefined, tag: undefined } })
}

function attemptDate(attempt: AttemptSummary) {
  return fmtDateTime(attempt.finished_at ?? attempt.started_at, { dateStyle: 'medium', timeStyle: 'short' })
}

function openAttempt(id: number) {
  router.push({ name: 'attempt', params: { id } })
}

onMounted(load)
</script>

<template>
  <header class="page-header">
    <h1>{{ t('results.title') }}</h1>
  </header>

  <p v-if="loading" class="hint">{{ t('results.loading') }}</p>
  <p v-else-if="loadError" class="error-text" role="alert">{{ loadError }}</p>
  <p v-else-if="attempts.length === 0" class="empty-state">{{ t('results.empty') }}</p>

  <template v-else>
    <div class="results-filters">
      <label class="results-quiz-filter" :for="quizFilterId">
        <span class="tag-filter-label">{{ t('results.quizFilter') }}</span>
        <select :id="quizFilterId" class="input input--select" :value="selectedQuizId ?? ''" @change="selectQuiz">
          <option value="">{{ t('results.allQuizzes') }}</option>
          <option v-for="quiz in quizOptions" :key="quiz.id" :value="quiz.id">{{ quiz.title }}</option>
        </select>
      </label>
      <div v-if="allTags.length" class="tag-filter results-tag-filter" role="group" :aria-label="t('home.filter')">
        <span class="tag-filter-label">{{ t('home.filter') }}</span>
        <button
          v-for="tag in allTags"
          :key="tag"
          type="button"
          class="tag-pill tag-filter-pill"
          :class="[tagColorClass(tag), { 'tag-filter-pill--selected': isSelected(tag) }]"
          :aria-pressed="isSelected(tag)"
          @click="toggleTag(tag)"
        >
          {{ tag }}
        </button>
        <button v-if="selectedTags.length" type="button" class="btn-link" @click="clearFilter">
          {{ t('home.clearFilter') }}
        </button>
      </div>
    </div>

    <div v-if="filtered.length === 0" class="empty-state">
      <p>{{ t('results.noMatches') }}</p>
      <button v-if="filterActive" type="button" class="btn-secondary" @click="clearAllFilters">
        {{ t('home.clearFilter') }}
      </button>
    </div>

    <template v-else>
      <dl class="results-stats">
        <div class="card results-stat">
          <dt>{{ t('results.stats.attempts') }}</dt>
          <dd>{{ stats.count }}</dd>
        </div>
        <div class="card results-stat">
          <dt>{{ t('results.stats.average') }}</dt>
          <dd>{{ stats.average === null ? '–' : `${stats.average} %` }}</dd>
        </div>
        <div class="card results-stat">
          <dt>{{ t('results.stats.quizzes') }}</dt>
          <dd>{{ stats.quizzes }}</dd>
        </div>
      </dl>

      <section class="card results-section" aria-labelledby="results-chart-title">
        <h2 id="results-chart-title" class="results-section-title">{{ t('results.chartTitle') }}</h2>
        <ScoreChart v-if="finished.length" :attempts="finished" @open="openAttempt" />
        <p v-else class="hint">{{ t('results.chartEmpty') }}</p>
      </section>

      <section class="card results-section" aria-labelledby="results-table-title">
        <h2 id="results-table-title" class="results-section-title">{{ t('results.tableTitle') }}</h2>
        <div class="results-table-wrap">
          <table class="results-table">
            <thead>
              <tr>
                <th scope="col">{{ t('results.columns.date') }}</th>
                <th scope="col">{{ t('results.columns.quiz') }}</th>
                <th scope="col">{{ t('results.columns.mode') }}</th>
                <th scope="col" class="results-number">{{ t('results.columns.score') }}</th>
                <th scope="col" class="results-number">{{ t('results.columns.percent') }}</th>
                <th scope="col">{{ t('results.columns.status') }}</th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="attempt in filtered" :key="attempt.id" class="results-row" @click="openAttempt(attempt.id)">
                <td class="results-date">
                  <RouterLink :to="{ name: 'attempt', params: { id: attempt.id } }" @click.stop>
                    {{ attemptDate(attempt) }}
                  </RouterLink>
                </td>
                <td>
                  <span class="results-quiz-title">{{ attempt.quiz.title }}</span>
                  <span v-if="attempt.quiz.topic" class="quiz-topic">{{ attempt.quiz.topic }}</span>
                </td>
                <td>{{ t(`modes.${attempt.mode}`) }}</td>
                <td class="results-number">
                  <template v-if="attempt.finished_at">{{ attempt.correct }}/{{ attempt.total }}</template>
                  <template v-else>{{ t('results.answered', { answered: attempt.answered, total: attempt.total }) }}</template>
                </td>
                <td class="results-number">{{ attempt.finished_at ? `${scorePercent(attempt)} %` : '–' }}</td>
                <td>
                  <span :class="attempt.finished_at ? 'results-status' : 'results-status results-status--open'">
                    {{ attempt.finished_at ? t('results.finished') : t('results.inProgress') }}
                  </span>
                </td>
              </tr>
            </tbody>
          </table>
        </div>
      </section>
    </template>
  </template>
</template>
