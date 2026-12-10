import { ref } from 'vue'
import { createTextMaterial, deleteMaterial, listMaterials, renameMaterial, uploadMaterial } from '../api'
import { errorText } from '../serverMessages'
import type { Material } from '../types'

export const MATERIAL_EXTENSIONS = ['.pdf', '.txt', '.md']
export const MATERIAL_MAX_MB = 20
export const MATERIAL_MAX_BYTES = MATERIAL_MAX_MB * 1024 * 1024
export const MATERIAL_NAME_MAX_LENGTH = 200
export const MATERIAL_TEXT_MAX_LENGTH = 1_000_000

export type MaterialSource = { kind: 'file'; file: File; name: string | null } | { kind: 'text'; name: string; text: string }

export function useMaterials() {
  const materials = ref<Material[]>([])
  const loading = ref(false)
  const loadError = ref('')
  const saving = ref(false)
  const saveError = ref('')
  const renameError = ref('')
  const deleting = ref(false)
  const deleteError = ref('')

  async function load() {
    loading.value = true
    loadError.value = ''
    try {
      materials.value = await listMaterials()
    } catch (error) {
      loadError.value = errorText(error)
    } finally {
      loading.value = false
    }
  }

  async function add(source: MaterialSource): Promise<boolean> {
    saving.value = true
    saveError.value = ''
    try {
      const material =
        source.kind === 'file'
          ? await uploadMaterial(source.file, source.name)
          : await createTextMaterial(source.name, source.text)
      materials.value = [material, ...materials.value]
      return true
    } catch (error) {
      saveError.value = errorText(error)
      return false
    } finally {
      saving.value = false
    }
  }

  async function rename(id: number, name: string) {
    renameError.value = ''
    try {
      const updated = await renameMaterial(id, name)
      materials.value = materials.value.map(material => (material.id === id ? updated : material))
    } catch (error) {
      renameError.value = errorText(error)
    }
  }

  async function remove(id: number): Promise<boolean> {
    deleting.value = true
    deleteError.value = ''
    try {
      await deleteMaterial(id)
      materials.value = materials.value.filter(material => material.id !== id)
      return true
    } catch (error) {
      deleteError.value = errorText(error)
      return false
    } finally {
      deleting.value = false
    }
  }

  function clearErrors() {
    saveError.value = ''
    deleteError.value = ''
  }

  return {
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
  }
}
