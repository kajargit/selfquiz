<script setup lang="ts">
import { computed, ref } from 'vue'
import { t } from '../i18n'

defineOptions({ inheritAttrs: false })

const model = defineModel<string>({ required: true })
const visible = ref(false)
const toggleLabel = computed(() => (visible.value ? t('login.hidePassword') : t('login.showPassword')))
</script>

<template>
  <span class="password-field">
    <input v-model="model" class="input" :type="visible ? 'text' : 'password'" v-bind="$attrs" />
    <button
      type="button"
      class="password-toggle"
      :aria-label="toggleLabel"
      :aria-pressed="visible"
      :title="toggleLabel"
      @click="visible = !visible"
    >
      <svg v-if="visible" viewBox="0 0 24 24" aria-hidden="true">
        <path d="M3 3l18 18" />
        <path d="M10.6 5.1A10.4 10.4 0 0 1 12 5c6 0 9.5 7 9.5 7a17 17 0 0 1-3.1 4M6.6 6.6A17 17 0 0 0 2.5 12S6 19 12 19a9.8 9.8 0 0 0 5.4-1.6" />
        <path d="M9.9 9.9a3 3 0 0 0 4.2 4.2" />
      </svg>
      <svg v-else viewBox="0 0 24 24" aria-hidden="true">
        <path d="M2.5 12S6 5 12 5s9.5 7 9.5 7-3.5 7-9.5 7-9.5-7-9.5-7z" />
        <circle cx="12" cy="12" r="3" />
      </svg>
    </button>
  </span>
</template>
