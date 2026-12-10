<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'
import { RouterLink, useRoute } from 'vue-router'
import BrandMark from './BrandMark.vue'
import Icon from './Icon.vue'
import { t } from '../i18n'
import { logout } from '../composables/useAuth'

const props = defineProps<{ username: string }>()

const route = useRoute()
const menuOpen = ref(false)
const userArea = ref<HTMLElement | null>(null)

const quizzesActive = computed(() => route.name === 'home' || route.name === 'quiz' || route.name === 'new-quiz')
const materialsActive = computed(() => route.name === 'materials')
const resultsActive = computed(() => route.name === 'results' || route.name === 'attempt')
const settingsActive = computed(() => route.name === 'settings')
const initial = computed(() => props.username.charAt(0).toUpperCase())

function closeOnOutsideClick(event: PointerEvent) {
  if (menuOpen.value && !userArea.value?.contains(event.target as Node)) menuOpen.value = false
}

function closeOnEscape(event: KeyboardEvent) {
  if (event.key === 'Escape') menuOpen.value = false
}

onMounted(() => {
  document.addEventListener('pointerdown', closeOnOutsideClick)
  document.addEventListener('keydown', closeOnEscape)
})

onBeforeUnmount(() => {
  document.removeEventListener('pointerdown', closeOnOutsideClick)
  document.removeEventListener('keydown', closeOnEscape)
})
</script>

<template>
  <nav class="app-rail" :aria-label="t('nav.main')">
    <RouterLink to="/" class="rail-logo" :title="t('app.title')" :aria-label="t('app.title')">
      <BrandMark />
    </RouterLink>
    <RouterLink
      to="/"
      :class="['rail-item', { active: quizzesActive }]"
      :aria-current="quizzesActive ? 'page' : undefined"
    >
      <Icon name="list" />
      <span class="rail-label">{{ t('nav.quizzes') }}</span>
    </RouterLink>
    <RouterLink
      :to="{ name: 'materials' }"
      :class="['rail-item', { active: materialsActive }]"
      :aria-current="materialsActive ? 'page' : undefined"
    >
      <Icon name="file" />
      <span class="rail-label">{{ t('nav.materials') }}</span>
    </RouterLink>
    <RouterLink
      :to="{ name: 'results' }"
      :class="['rail-item', { active: resultsActive }]"
      :aria-current="resultsActive ? 'page' : undefined"
    >
      <Icon name="chart" />
      <span class="rail-label">{{ t('nav.results') }}</span>
    </RouterLink>

    <RouterLink
      :to="{ name: 'settings' }"
      :class="['rail-item', 'rail-item--bottom', { active: settingsActive }]"
      :aria-current="settingsActive ? 'page' : undefined"
    >
      <Icon name="settings" />
      <span class="rail-label">{{ t('nav.settings') }}</span>
    </RouterLink>

    <div ref="userArea" class="rail-user">
      <button
        type="button"
        class="rail-avatar"
        :aria-label="t('userMenu.open', { username })"
        :title="username"
        :aria-expanded="menuOpen"
        @click="menuOpen = !menuOpen"
      >
        {{ initial }}
      </button>
      <div v-if="menuOpen" class="rail-menu">
        <span class="rail-menu-user">{{ username }}</span>
        <button type="button" class="rail-menu-item" @click="logout">
          <Icon name="logout" :size="16" /> {{ t('userMenu.logout') }}
        </button>
      </div>
    </div>
  </nav>
</template>
