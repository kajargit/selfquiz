<script setup lang="ts">
import BrandMark from './BrandMark.vue'
import { t, type MessageKey } from '../i18n'
import { tagColorClass } from '../tagColors'

type TopicKey = 'history' | 'statistics' | 'photosynthesis' | 'kubernetes' | 'spanish'
  | 'chemistry' | 'musicTheory' | 'docker' | 'philosophy' | 'geography'

const CENTER = { x: 50, y: 44 }

const TOPICS: Record<TopicKey, { x: number; y: number }> = {
  history: { x: 24, y: 13 },
  statistics: { x: 52, y: 17 },
  photosynthesis: { x: 78, y: 12 },
  kubernetes: { x: 15, y: 35 },
  spanish: { x: 83, y: 33 },
  chemistry: { x: 27, y: 57 },
  musicTheory: { x: 72, y: 58 },
  docker: { x: 88, y: 48 },
  philosophy: { x: 14, y: 71 },
  geography: { x: 48, y: 72 },
}

const LINKED_TO_CENTER: TopicKey[] = [
  'history', 'statistics', 'photosynthesis', 'kubernetes', 'spanish', 'chemistry', 'musicTheory', 'geography',
]

const LINKS: [TopicKey, TopicKey][] = [
  ['history', 'kubernetes'],
  ['statistics', 'photosynthesis'],
  ['spanish', 'docker'],
  ['musicTheory', 'docker'],
  ['chemistry', 'philosophy'],
  ['chemistry', 'geography'],
  ['philosophy', 'kubernetes'],
  ['history', 'statistics'],
  ['musicTheory', 'geography'],
  ['photosynthesis', 'spanish'],
]

const STARS = [
  { x: 8, y: 8, opacity: 0.4 }, { x: 36, y: 6, opacity: 0.3 }, { x: 64, y: 6, opacity: 0.35 },
  { x: 94, y: 20, opacity: 0.3 }, { x: 6, y: 50, opacity: 0.35 }, { x: 40, y: 38, opacity: 0.25 },
  { x: 62, y: 34, opacity: 0.25 }, { x: 93, y: 68, opacity: 0.3 }, { x: 30, y: 80, opacity: 0.3 },
  { x: 66, y: 78, opacity: 0.3 }, { x: 58, y: 50, opacity: 0.2 }, { x: 36, y: 46, opacity: 0.2 },
]

const topicKeys = Object.keys(TOPICS) as TopicKey[]

function label(key: TopicKey) {
  return t(`login.topics.${key}` as MessageKey)
}

function at(point: { x: number; y: number }) {
  return { left: `${point.x}%`, top: `${point.y}%` }
}
</script>

<template>
  <aside class="login-scene">
    <svg class="login-scene-art" viewBox="0 0 100 100" preserveAspectRatio="none" aria-hidden="true">
      <line
        v-for="key in LINKED_TO_CENTER"
        :key="`center-${key}`"
        class="login-scene-link"
        :x1="CENTER.x"
        :y1="CENTER.y"
        :x2="TOPICS[key].x"
        :y2="TOPICS[key].y"
      />
      <line
        v-for="[from, to] in LINKS"
        :key="`${from}-${to}`"
        class="login-scene-link login-scene-link--faint"
        :x1="TOPICS[from].x"
        :y1="TOPICS[from].y"
        :x2="TOPICS[to].x"
        :y2="TOPICS[to].y"
      />
    </svg>
    <span
      v-for="(star, index) in STARS"
      :key="index"
      class="login-scene-star"
      :style="{ ...at(star), opacity: star.opacity }"
      aria-hidden="true"
    ></span>
    <div class="login-scene-center" :style="at(CENTER)" aria-hidden="true">
      <div class="login-scene-center-disc"><BrandMark /></div>
    </div>
    <span
      v-for="key in topicKeys"
      :key="key"
      class="tag-pill login-scene-topic"
      :class="tagColorClass(label(key))"
      :style="at(TOPICS[key])"
      aria-hidden="true"
    >
      {{ label(key) }}
    </span>
    <div class="login-scene-copy">
      <p class="login-scene-title">{{ t('login.sceneTitle') }}</p>
      <p class="login-scene-text">{{ t('login.sceneText') }}</p>
    </div>
  </aside>
</template>
