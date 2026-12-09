<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'
import { fmtDateTime, t } from '../i18n'
import { scorePercent } from '../composables/useResults'
import type { AttemptSummary } from '../types'

const props = defineProps<{ attempts: AttemptSummary[] }>()
const emit = defineEmits<{ open: [id: number] }>()

const HEIGHT = 220
const PADDING = { top: 12, right: 16, bottom: 28, left: 44 }
const Y_TICKS = [0, 25, 50, 75, 100]
const DAY_MS = 24 * 60 * 60 * 1000

const container = ref<HTMLElement | null>(null)
const width = ref(640)
const activeId = ref<number | null>(null)
let observer: ResizeObserver | undefined

const plotWidth = computed(() => Math.max(width.value - PADDING.left - PADDING.right, 1))
const plotHeight = HEIGHT - PADDING.top - PADDING.bottom

const timeRange = computed(() => {
  const times = props.attempts.map(attempt => finishedTime(attempt))
  const min = Math.min(...times)
  const max = Math.max(...times)
  return min === max ? { min: min - DAY_MS, max: max + DAY_MS } : { min, max }
})

const points = computed(() =>
  props.attempts.map(attempt => {
    const percent = scorePercent(attempt)
    const time = finishedTime(attempt)
    return {
      attempt,
      percent,
      repeat: attempt.mode === 'wrong',
      x: PADDING.left + ((time - timeRange.value.min) / (timeRange.value.max - timeRange.value.min)) * plotWidth.value,
      y: PADDING.top + (1 - percent / 100) * plotHeight,
      date: fmtDateTime(attempt.finished_at!, { dateStyle: 'medium', timeStyle: 'short' }),
    }
  }),
)

const active = computed(() => points.value.find(point => point.attempt.id === activeId.value) ?? null)

const xLabels = computed(() => [
  { x: PADDING.left, anchor: 'start', text: fmtDateTime(timeRange.value.min, { dateStyle: 'medium' }) },
  { x: PADDING.left + plotWidth.value, anchor: 'end', text: fmtDateTime(timeRange.value.max, { dateStyle: 'medium' }) },
])

function finishedTime(attempt: AttemptSummary) {
  return new Date(attempt.finished_at!).getTime()
}

function yFor(percent: number) {
  return PADDING.top + (1 - percent / 100) * plotHeight
}

function onKeydown(event: KeyboardEvent, id: number) {
  if (event.key === 'Enter' || event.key === ' ') {
    event.preventDefault()
    emit('open', id)
  }
}

onMounted(() => {
  if (!container.value) return
  width.value = container.value.clientWidth
  observer = new ResizeObserver(([entry]) => {
    width.value = entry.contentRect.width
  })
  observer.observe(container.value)
})

onBeforeUnmount(() => observer?.disconnect())
</script>

<template>
  <div class="score-chart">
    <div class="score-chart-legend">
      <span class="score-chart-key"><span class="score-chart-swatch" aria-hidden="true"></span>{{ t('modes.all') }}</span>
      <span class="score-chart-key">
        <span class="score-chart-swatch score-chart-swatch--repeat" aria-hidden="true"></span>{{ t('modes.wrong') }}
      </span>
    </div>
    <div ref="container" class="score-chart-plot">
      <svg :width="width" :height="HEIGHT" :viewBox="`0 0 ${width} ${HEIGHT}`" role="group" :aria-label="t('results.chartTitle')">
        <g aria-hidden="true">
          <g v-for="tick in Y_TICKS" :key="tick">
            <line
              class="score-chart-grid"
              :x1="PADDING.left"
              :x2="PADDING.left + plotWidth"
              :y1="yFor(tick)"
              :y2="yFor(tick)"
            />
            <text class="score-chart-axis" :x="PADDING.left - 8" :y="yFor(tick)" text-anchor="end" dominant-baseline="middle">
              {{ tick }} %
            </text>
          </g>
          <text
            v-for="label in xLabels"
            :key="label.anchor"
            class="score-chart-axis"
            :x="label.x"
            :y="HEIGHT - 8"
            :text-anchor="label.anchor"
          >
            {{ label.text }}
          </text>
        </g>
        <g
          v-for="point in points"
          :key="point.attempt.id"
          class="score-chart-point"
          :class="{ 'score-chart-point--active': point.attempt.id === activeId }"
          tabindex="0"
          role="link"
          :aria-label="t('results.pointLabel', { title: point.attempt.quiz.title, date: point.date, percent: point.percent })"
          @pointerenter="activeId = point.attempt.id"
          @pointerleave="activeId = null"
          @focus="activeId = point.attempt.id"
          @blur="activeId = null"
          @click="emit('open', point.attempt.id)"
          @keydown="onKeydown($event, point.attempt.id)"
        >
          <circle class="score-chart-hit" :cx="point.x" :cy="point.y" r="12" />
          <circle
            class="score-chart-dot"
            :class="{ 'score-chart-dot--repeat': point.repeat }"
            :cx="point.x"
            :cy="point.y"
            :r="point.repeat ? 4 : 5"
          />
        </g>
      </svg>
      <div
        v-if="active"
        class="score-chart-tooltip"
        :style="{ left: `${active.x}px`, top: `${active.y}px` }"
        role="presentation"
      >
        <strong>{{ active.percent }} % · {{ active.attempt.correct }}/{{ active.attempt.total }}</strong>
        <span>{{ active.attempt.quiz.title }}</span>
        <span class="score-chart-tooltip-meta">{{ active.date }} · {{ t(`modes.${active.attempt.mode}`) }}</span>
      </div>
    </div>
  </div>
</template>
