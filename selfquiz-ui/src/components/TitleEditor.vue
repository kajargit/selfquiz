<script setup lang="ts">
import { nextTick, ref } from 'vue'
import Icon from './Icon.vue'
import { t } from '../i18n'

const TITLE_MAX_LENGTH = 200

const props = defineProps<{ title: string; topic: string | null; disabled?: boolean }>()
const emit = defineEmits<{ save: [title: string] }>()

const editing = ref(false)
const draft = ref('')
const input = ref<HTMLInputElement | null>(null)

async function start() {
  draft.value = props.title
  editing.value = true
  await nextTick()
  input.value?.select()
}

function cancel() {
  editing.value = false
}

function save() {
  if (!editing.value) return
  editing.value = false
  const title = draft.value.trim()
  if (title && title !== props.title) emit('save', title)
}
</script>

<template>
  <div class="title-editor">
    <input
      v-if="editing"
      ref="input"
      v-model="draft"
      class="input title-input"
      type="text"
      :maxlength="TITLE_MAX_LENGTH"
      :aria-label="t('quiz.title')"
      @keydown.enter.prevent="save"
      @keydown.esc.prevent="cancel"
      @blur="save"
    />
    <template v-else>
      <h1 class="title-heading">{{ title }}</h1>
      <button
        type="button"
        class="btn-icon"
        :title="t('quiz.rename')"
        :aria-label="t('quiz.rename')"
        :disabled="disabled"
        @click="start"
      >
        <Icon name="pencil" />
      </button>
    </template>
  </div>
  <p v-if="topic" class="quiz-topic">{{ topic }}</p>
</template>
