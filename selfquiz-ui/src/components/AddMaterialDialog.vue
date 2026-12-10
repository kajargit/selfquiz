<script setup lang="ts">
import { computed, nextTick, ref, useId, watch } from 'vue'
import Icon from './Icon.vue'
import { t, type MessageKey } from '../i18n'
import {
  MATERIAL_EXTENSIONS,
  MATERIAL_MAX_BYTES,
  MATERIAL_MAX_MB,
  MATERIAL_NAME_MAX_LENGTH,
  MATERIAL_TEXT_MAX_LENGTH,
  type MaterialSource,
} from '../composables/useMaterials'

type Kind = 'file' | 'text'
type Field = 'file' | 'name' | 'text'

const KINDS: Kind[] = ['file', 'text']
const TEXT_COUNTER_FROM = 900_000

const props = defineProps<{ open: boolean; saving: boolean; error: string }>()
const emit = defineEmits<{ submit: [source: MaterialSource]; cancel: [] }>()

const ids = { kind: useId(), file: useId(), name: useId(), text: useId() }
const dialog = ref<HTMLDialogElement | null>(null)
const fileInput = ref<HTMLInputElement | null>(null)
const nameInput = ref<HTMLInputElement | null>(null)
const textInput = ref<HTMLTextAreaElement | null>(null)

const kind = ref<Kind>('file')
const file = ref<File | null>(null)
const name = ref('')
const text = ref('')
const submitted = ref(false)

function extension(filename: string) {
  const dot = filename.lastIndexOf('.')
  return dot > 0 ? filename.slice(dot).toLowerCase() : ''
}

const errors = computed<Partial<Record<Field, MessageKey>>>(() => {
  const found: Partial<Record<Field, MessageKey>> = {}
  if (kind.value === 'file') {
    if (!file.value) found.file = 'materials.errors.fileRequired'
    else if (!MATERIAL_EXTENSIONS.includes(extension(file.value.name))) found.file = 'materials.errors.fileType'
    else if (file.value.size > MATERIAL_MAX_BYTES) found.file = 'materials.errors.fileTooLarge'
  } else {
    if (!name.value.trim()) found.name = 'materials.errors.nameRequired'
    if (!text.value.trim()) found.text = 'materials.errors.textRequired'
  }
  return found
})

const shownErrors = computed(() => (submitted.value ? errors.value : {}))

function describedBy(field: Field) {
  return shownErrors.value[field] ? `${ids[field]}-error` : `${ids[field]}-hint`
}

function onFileChange(event: Event) {
  file.value = (event.target as HTMLInputElement).files?.[0] ?? null
}

async function focusFirstField() {
  await nextTick()
  if (kind.value === 'file') fileInput.value?.focus()
  else nameInput.value?.focus()
}

function chooseKind(value: Kind) {
  kind.value = value
  submitted.value = false
}

watch(
  () => props.open,
  async open => {
    const element = dialog.value
    if (!element) return
    if (open && !element.open) {
      kind.value = 'file'
      file.value = null
      name.value = ''
      text.value = ''
      submitted.value = false
      element.showModal()
      await focusFirstField()
    }
    if (!open && element.open) element.close()
  },
)

function onCancel(event: Event) {
  event.preventDefault()
  if (!props.saving) emit('cancel')
}

function focusFirstError() {
  if (errors.value.file) fileInput.value?.focus()
  else if (errors.value.name) nameInput.value?.focus()
  else textInput.value?.focus()
}

function submit() {
  if (props.saving) return
  submitted.value = true
  if (Object.keys(errors.value).length) {
    focusFirstError()
    return
  }
  if (kind.value === 'file') emit('submit', { kind: 'file', file: file.value as File, name: name.value.trim() || null })
  else emit('submit', { kind: 'text', name: name.value.trim(), text: text.value })
}
</script>

<template>
  <dialog ref="dialog" class="dialog dialog--wide" aria-labelledby="add-material-title" @cancel="onCancel">
    <div class="dialog-header">
      <h2 id="add-material-title" class="dialog-title">{{ t('materials.addTitle') }}</h2>
      <button
        type="button"
        class="btn-icon"
        :aria-label="t('materials.close')"
        :title="t('materials.close')"
        :disabled="saving"
        @click="emit('cancel')"
      >
        <Icon name="x" />
      </button>
    </div>

    <form class="new-quiz-form" novalidate @submit.prevent="submit">
      <div class="form-field">
        <span :id="ids.kind" class="field-label">{{ t('materials.kind') }}</span>
        <div class="segmented" role="group" :aria-labelledby="ids.kind">
          <button
            v-for="option in KINDS"
            :key="option"
            type="button"
            class="segmented-option"
            :class="{ 'segmented-option--active': option === kind }"
            :aria-pressed="option === kind"
            :disabled="saving"
            @click="chooseKind(option)"
          >
            {{ t(`materials.kinds.${option}`) }}
          </button>
        </div>
      </div>

      <div v-if="kind === 'file'" class="form-field">
        <label class="field-label" :for="ids.file">{{ t('materials.file') }}</label>
        <input
          :id="ids.file"
          ref="fileInput"
          class="input input--file"
          type="file"
          :accept="MATERIAL_EXTENSIONS.join(',')"
          :disabled="saving"
          :aria-invalid="Boolean(shownErrors.file)"
          :aria-describedby="describedBy('file')"
          @change="onFileChange"
        />
        <p v-if="shownErrors.file" :id="`${ids.file}-error`" class="field-error">
          {{ t(shownErrors.file, { max: MATERIAL_MAX_MB }) }}
        </p>
        <p v-else :id="`${ids.file}-hint`" class="field-hint">{{ t('materials.fileHint', { max: MATERIAL_MAX_MB }) }}</p>
      </div>

      <div class="form-field">
        <label class="field-label" :for="ids.name">
          {{ t('materials.name') }}
          <span v-if="kind === 'file'" class="field-optional">{{ t('newQuiz.optional') }}</span>
        </label>
        <input
          :id="ids.name"
          ref="nameInput"
          v-model="name"
          class="input"
          type="text"
          :maxlength="MATERIAL_NAME_MAX_LENGTH"
          :placeholder="t('materials.namePlaceholder')"
          :disabled="saving"
          :aria-invalid="Boolean(shownErrors.name)"
          :aria-describedby="describedBy('name')"
        />
        <p v-if="shownErrors.name" :id="`${ids.name}-error`" class="field-error">{{ t(shownErrors.name) }}</p>
        <p v-else :id="`${ids.name}-hint`" class="field-hint">
          {{ kind === 'file' ? t('materials.nameHintFile') : t('materials.nameHintText') }}
        </p>
      </div>

      <div v-if="kind === 'text'" class="form-field">
        <label class="field-label" :for="ids.text">{{ t('materials.text') }}</label>
        <textarea
          :id="ids.text"
          ref="textInput"
          v-model="text"
          class="input material-textarea"
          rows="10"
          :maxlength="MATERIAL_TEXT_MAX_LENGTH"
          :disabled="saving"
          :aria-invalid="Boolean(shownErrors.text)"
          :aria-describedby="describedBy('text')"
        ></textarea>
        <div class="field-footer">
          <p v-if="shownErrors.text" :id="`${ids.text}-error`" class="field-error">{{ t(shownErrors.text) }}</p>
          <p v-else :id="`${ids.text}-hint`" class="field-hint">{{ t('materials.textHint') }}</p>
          <span v-if="text.length >= TEXT_COUNTER_FROM" class="field-counter">
            {{ text.length }}/{{ MATERIAL_TEXT_MAX_LENGTH }}
          </span>
        </div>
      </div>

      <p v-if="error" class="form-error" role="alert">{{ error }}</p>

      <div class="dialog-actions">
        <button type="button" class="btn-secondary" :disabled="saving" @click="emit('cancel')">
          {{ t('materials.cancel') }}
        </button>
        <button class="btn-primary" type="submit" :disabled="saving">
          {{ saving ? t('materials.saving') : t('materials.save') }}
        </button>
      </div>
    </form>
  </dialog>
</template>
