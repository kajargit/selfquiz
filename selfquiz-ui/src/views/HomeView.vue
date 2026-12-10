<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { RouterLink } from 'vue-router'
import { fmtDateTime, t } from '../i18n'
import { useQuizList } from '../composables/useQuizList'
import { useTagFilter } from '../composables/useTagFilter'
import ConfirmDialog from '../components/ConfirmDialog.vue'
import Icon from '../components/Icon.vue'
import { tagColorClass } from '../tagColors'
import type { QuizSummary } from '../types'

const { quizzes, loading, loadError, deleting, deleteError, load, remove, clearDeleteError } = useQuizList()

const quizToDelete = ref<QuizSummary | null>(null)

const { selectedTags, allTags, matches, isSelected, toggleTag, clearFilter } = useTagFilter(() =>
  quizzes.value.map(quiz => quiz.tags),
)

const filteredQuizzes = computed(() => quizzes.value.filter(quiz => matches(quiz.tags)))

function askDelete(quiz: QuizSummary) {
  clearDeleteError()
  quizToDelete.value = quiz
}

function cancelDelete() {
  quizToDelete.value = null
}

async function confirmDelete() {
  if (quizToDelete.value && (await remove(quizToDelete.value.id))) quizToDelete.value = null
}

function createdAt(value: string) {
  return fmtDateTime(value, { dateStyle: 'medium', timeStyle: 'short' })
}

onMounted(load)
</script>

<template>
  <header class="page-header">
    <h1>{{ t('home.title') }}</h1>
    <RouterLink :to="{ name: 'new-quiz' }" class="btn-primary btn-with-icon">
      <Icon name="plus" :size="16" /> {{ t('nav.newQuiz') }}
    </RouterLink>
  </header>

  <div v-if="allTags.length" class="tag-filter" role="group" :aria-label="t('home.filter')">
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

  <p v-if="loading" class="hint">{{ t('home.loading') }}</p>
  <p v-else-if="loadError" class="error-text" role="alert">{{ loadError }}</p>
  <div v-else-if="quizzes.length === 0" class="empty-state">
    <p>{{ t('home.empty') }}</p>
  </div>
  <div v-else-if="filteredQuizzes.length === 0" class="empty-state">
    <p>{{ t('home.noMatches') }}</p>
    <button type="button" class="btn-secondary" @click="clearFilter">{{ t('home.clearFilter') }}</button>
  </div>
  <ul v-else class="quiz-grid">
    <li v-for="quiz in filteredQuizzes" :key="quiz.id" class="quiz-card">
      <RouterLink :to="{ name: 'quiz', params: { id: quiz.id } }" class="quiz-card-link">
        <span class="quiz-card-heading">
          <span class="quiz-card-title">{{ quiz.title }}</span>
          <span v-if="quiz.topic" class="quiz-topic">{{ quiz.topic }}</span>
          <span v-if="quiz.material" class="quiz-topic quiz-material">
            <Icon name="file" :size="14" /> {{ quiz.material.name }}
          </span>
        </span>
        <span v-if="quiz.tags.length" class="quiz-list-tags">
          <span v-for="tag in quiz.tags" :key="tag" class="tag-pill tag-pill--small" :class="tagColorClass(tag)">
            {{ tag }}
          </span>
        </span>
        <span class="quiz-list-meta">
          {{ t('home.questions', { count: quiz.question_count }) }} · {{ t(`difficulties.${quiz.difficulty}`) }} ·
          {{ createdAt(quiz.created_at) }}
        </span>
        <span v-if="quiz.last_result" class="quiz-card-result" :class="{ 'quiz-card-result--open': !quiz.last_result.finished }">
          {{
            quiz.last_result.finished
              ? t('home.resultFinished', { correct: quiz.last_result.correct, total: quiz.last_result.total })
              : t('home.resultUnfinished', { answered: quiz.last_result.answered, total: quiz.last_result.total })
          }}
        </span>
      </RouterLink>
      <button
        type="button"
        class="btn-icon-delete"
        :title="t('home.delete')"
        :aria-label="t('home.deleteQuizLabel', { title: quiz.title })"
        @click="askDelete(quiz)"
      >
        <Icon name="trash" />
      </button>
    </li>
  </ul>

  <ConfirmDialog
    :open="quizToDelete !== null"
    :title="t('home.deleteTitle')"
    :message="t('home.deleteMessage', { title: quizToDelete?.title ?? '' })"
    :confirm-label="deleting ? t('home.deleting') : t('home.deleteConfirm')"
    :cancel-label="t('home.deleteCancel')"
    :busy="deleting"
    :error="deleteError"
    @confirm="confirmDelete"
    @cancel="cancelDelete"
  />
</template>
