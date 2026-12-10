<script setup lang="ts">
import { nextTick, onMounted, ref } from 'vue'
import { materialFileUrl } from '../api'
import { fmtDateTime, intlLocale, t, type MessageKey } from '../i18n'
import { MATERIAL_NAME_MAX_LENGTH, useMaterials, type MaterialSource } from '../composables/useMaterials'
import { RouterLink } from 'vue-router'
import AddMaterialDialog from '../components/AddMaterialDialog.vue'
import ConfirmDialog from '../components/ConfirmDialog.vue'
import Icon from '../components/Icon.vue'
import type { Material } from '../types'

const {
  materials,
  loading,
  loadError,
  saving,
  saveError,
  renameError,
  deleting,
  deleteError,
  load,
  add,
  rename,
  remove,
  clearErrors,
} = useMaterials()

const MAX_PDF_PAGES = 600

const addOpen = ref(false)
const materialToDelete = ref<Material | null>(null)
const editingId = ref<number | null>(null)
const draftName = ref('')
const nameInput = ref<HTMLInputElement[]>([])

function openAdd() {
  clearErrors()
  addOpen.value = true
}

function closeAdd() {
  if (!saving.value) addOpen.value = false
}

async function submitAdd(source: MaterialSource) {
  if (await add(source)) addOpen.value = false
}

async function startRename(material: Material) {
  editingId.value = material.id
  draftName.value = material.name
  await nextTick()
  nameInput.value[0]?.select()
}

function cancelRename() {
  editingId.value = null
}

async function saveRename(material: Material) {
  if (editingId.value !== material.id) return
  editingId.value = null
  const name = draftName.value.trim()
  if (name && name !== material.name) await rename(material.id, name)
}

function askDelete(material: Material) {
  clearErrors()
  materialToDelete.value = material
}

async function confirmDelete() {
  if (materialToDelete.value && (await remove(materialToDelete.value.id))) materialToDelete.value = null
}

function kindKey(material: Material): MessageKey {
  if (material.media_type === 'application/pdf') return 'materials.types.pdf'
  if (material.media_type.startsWith('text/markdown')) return 'materials.types.markdown'
  return material.original_filename ? 'materials.types.text' : 'materials.types.pasted'
}

function size(bytes: number) {
  const units: [number, string][] = [
    [1024 * 1024, 'megabyte'],
    [1024, 'kilobyte'],
  ]
  const [divisor, unit] = units.find(([limit]) => bytes >= limit) ?? [1, 'byte']
  return new Intl.NumberFormat(intlLocale.value, {
    style: 'unit',
    unit,
    unitDisplay: 'short',
    maximumFractionDigits: divisor === 1 ? 0 : 1,
  }).format(bytes / divisor)
}

function addedAt(value: string) {
  return fmtDateTime(value, { dateStyle: 'medium', timeStyle: 'short' })
}

onMounted(load)
</script>

<template>
  <header class="page-header">
    <h1>{{ t('materials.title') }}</h1>
    <button type="button" class="btn-primary btn-with-icon" @click="openAdd">
      <Icon name="plus" :size="16" /> {{ t('materials.add') }}
    </button>
  </header>

  <p class="hint materials-intro">{{ t('materials.intro') }}</p>

  <p v-if="loading" class="hint">{{ t('materials.loading') }}</p>
  <p v-else-if="loadError" class="error-text" role="alert">{{ loadError }}</p>
  <div v-else-if="materials.length === 0" class="empty-state">
    <p>{{ t('materials.empty') }}</p>
    <button type="button" class="btn-secondary" @click="openAdd">{{ t('materials.add') }}</button>
  </div>
  <template v-else>
    <p v-if="renameError" class="error-text" role="alert">{{ renameError }}</p>
    <ul class="material-list">
      <li v-for="material in materials" :key="material.id" class="card material-item">
        <Icon name="file" :size="22" class="material-icon" />
        <div class="material-main">
          <input
            v-if="editingId === material.id"
            ref="nameInput"
            v-model="draftName"
            class="input material-name-input"
            type="text"
            :maxlength="MATERIAL_NAME_MAX_LENGTH"
            :aria-label="t('materials.name')"
            @keydown.enter.prevent="saveRename(material)"
            @keydown.esc.prevent="cancelRename"
            @blur="saveRename(material)"
          />
          <a
            v-else
            class="material-name"
            :href="materialFileUrl(material.id)"
            target="_blank"
            rel="noopener"
          >
            {{ material.name }}
          </a>
          <span class="quiz-list-meta">
            {{ t(kindKey(material)) }}
            <template v-if="material.page_count">· {{ t('materials.pageCount', { count: material.page_count }) }}</template>
            · {{ size(material.size_bytes) }} · {{ addedAt(material.created_at) }}
            <template v-if="material.original_filename && material.original_filename !== material.name">
              · {{ material.original_filename }}
            </template>
          </span>
          <span v-if="(material.page_count ?? 0) > MAX_PDF_PAGES" class="material-warning">
            {{ t('materials.tooManyPages', { max: MAX_PDF_PAGES }) }}
          </span>
        </div>
        <div class="material-actions">
          <RouterLink
            :to="{ name: 'new-quiz', query: { material: material.id } }"
            class="btn-secondary material-create"
          >
            {{ t('materials.createQuiz') }}
          </RouterLink>
          <a
            class="btn-icon"
            :href="materialFileUrl(material.id, true)"
            :title="t('materials.download')"
            :aria-label="t('materials.downloadLabel', { name: material.name })"
          >
            <Icon name="download" />
          </a>
          <button
            type="button"
            class="btn-icon"
            :title="t('materials.rename')"
            :aria-label="t('materials.renameLabel', { name: material.name })"
            @click="startRename(material)"
          >
            <Icon name="pencil" />
          </button>
          <button
            type="button"
            class="btn-icon"
            :title="t('materials.delete')"
            :aria-label="t('materials.deleteLabel', { name: material.name })"
            @click="askDelete(material)"
          >
            <Icon name="trash" />
          </button>
        </div>
      </li>
    </ul>
  </template>

  <AddMaterialDialog :open="addOpen" :saving="saving" :error="saveError" @submit="submitAdd" @cancel="closeAdd" />

  <ConfirmDialog
    :open="materialToDelete !== null"
    :title="t('materials.deleteTitle')"
    :message="t('materials.deleteMessage', { name: materialToDelete?.name ?? '' })"
    :confirm-label="deleting ? t('materials.deleting') : t('materials.deleteConfirm')"
    :cancel-label="t('materials.cancel')"
    :busy="deleting"
    :error="deleteError"
    @confirm="confirmDelete"
    @cancel="materialToDelete = null"
  />
</template>
