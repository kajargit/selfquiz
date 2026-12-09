<script setup lang="ts">
import { onMounted, ref, watch } from 'vue'

const props = defineProps<{
  open: boolean
  title: string
  message: string
  confirmLabel: string
  cancelLabel: string
  busy?: boolean
  error?: string
}>()

const emit = defineEmits<{ confirm: []; cancel: [] }>()

const dialog = ref<HTMLDialogElement | null>(null)

function sync(open: boolean) {
  const element = dialog.value
  if (!element) return
  if (open && !element.open) element.showModal()
  if (!open && element.open) element.close()
}

function onCancel(event: Event) {
  event.preventDefault()
  if (!props.busy) emit('cancel')
}

watch(() => props.open, sync)
onMounted(() => sync(props.open))
</script>

<template>
  <dialog ref="dialog" class="dialog" aria-labelledby="confirm-dialog-title" @cancel="onCancel">
    <h2 id="confirm-dialog-title" class="dialog-title">{{ title }}</h2>
    <p>{{ message }}</p>
    <p v-if="error" class="error-text" role="alert">{{ error }}</p>
    <div class="dialog-actions">
      <button type="button" class="btn-secondary" :disabled="busy" @click="emit('cancel')">{{ cancelLabel }}</button>
      <button type="button" class="btn-danger" :disabled="busy" @click="emit('confirm')">{{ confirmLabel }}</button>
    </div>
  </dialog>
</template>
