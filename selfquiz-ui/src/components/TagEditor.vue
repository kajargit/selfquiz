<script setup lang="ts">
import { computed, nextTick, ref, useId, watch } from 'vue'
import Icon from './Icon.vue'
import { t } from '../i18n'
import { tagColorClass } from '../tagColors'

const TAG_MAX_LENGTH = 50
const MAX_TAGS = 10
const MAX_SUGGESTIONS = 8

interface TagOption {
  tag: string
  create: boolean
  before: string
  match: string
  after: string
}

const props = defineProps<{ tags: string[]; suggestions: string[]; disabled?: boolean }>()
const emit = defineEmits<{ change: [tags: string[]] }>()

const draft = ref('')
const listOpen = ref(false)
const activeIndex = ref(0)
const listId = useId()
const input = ref<HTMLInputElement | null>(null)
let refocusAfterSave = false

const query = computed(() => draft.value.trim())
const queryKey = computed(() => tagKey(query.value))
const tagKeys = computed(() => new Set(props.tags.map(tagKey)))
const full = computed(() => props.tags.length >= MAX_TAGS)

const options = computed<TagOption[]>(() => {
  if (!queryKey.value) return []
  const matching = props.suggestions
    .filter(tag => !tagKeys.value.has(tagKey(tag)) && tagKey(tag).includes(queryKey.value))
    .sort((a, b) => Number(!tagKey(a).startsWith(queryKey.value)) - Number(!tagKey(b).startsWith(queryKey.value)))
    .slice(0, MAX_SUGGESTIONS)
    .map(tag => highlighted(tag))
  const known = tagKeys.value.has(queryKey.value) || props.suggestions.some(tag => tagKey(tag) === queryKey.value)
  return known ? matching : [...matching, { tag: query.value, create: true, before: '', match: '', after: '' }]
})

const showList = computed(() => listOpen.value && options.value.length > 0)
const activeOptionId = computed(() => (showList.value ? optionId(activeIndex.value) : undefined))

function tagKey(tag: string) {
  return tag.toLocaleLowerCase()
}

function highlighted(tag: string): TagOption {
  const start = tagKey(tag).indexOf(queryKey.value)
  const end = start + queryKey.value.length
  return { tag, create: false, before: tag.slice(0, start), match: tag.slice(start, end), after: tag.slice(end) }
}

function optionId(index: number) {
  return `${listId}-${index}`
}

function existingSpelling(tag: string) {
  return props.suggestions.find(suggestion => tagKey(suggestion) === tagKey(tag)) ?? tag
}

function add(value: string) {
  const tag = value.trim()
  draft.value = ''
  listOpen.value = false
  if (!tag || full.value || tagKeys.value.has(tagKey(tag))) return
  refocusAfterSave = document.activeElement === input.value
  emit('change', [...props.tags, existingSpelling(tag)])
}

function remove(tag: string) {
  emit('change', props.tags.filter(existing => existing !== tag))
}

function onInput() {
  listOpen.value = true
  activeIndex.value = 0
}

function move(step: number) {
  if (!options.value.length) return
  listOpen.value = true
  activeIndex.value = (activeIndex.value + step + options.value.length) % options.value.length
}

function onEnter() {
  const option = showList.value ? options.value[activeIndex.value] : undefined
  if (option) add(option.tag)
}

function onKeydown(event: KeyboardEvent) {
  if (event.key !== ',') return
  event.preventDefault()
  add(query.value)
}

function onEscape() {
  if (showList.value) listOpen.value = false
  else draft.value = ''
}

watch(
  () => props.disabled,
  async disabled => {
    if (disabled || !refocusAfterSave) return
    refocusAfterSave = false
    await nextTick()
    input.value?.focus()
  },
)
</script>

<template>
  <div class="tag-editor" :aria-label="t('quiz.tags')" role="group">
    <span v-for="tag in tags" :key="tag" class="tag-pill" :class="tagColorClass(tag)">
      {{ tag }}
      <button
        type="button"
        class="tag-remove"
        :aria-label="t('quiz.removeTag', { tag })"
        :title="t('quiz.removeTag', { tag })"
        :disabled="disabled"
        @click="remove(tag)"
      >
        <Icon name="x" :size="12" />
      </button>
    </span>

    <div v-if="!full" class="tag-combobox">
      <input
        ref="input"
        v-model="draft"
        class="tag-input"
        type="text"
        role="combobox"
        autocomplete="off"
        aria-autocomplete="list"
        :aria-expanded="showList"
        :aria-controls="listId"
        :aria-activedescendant="activeOptionId"
        :maxlength="TAG_MAX_LENGTH"
        :placeholder="t('quiz.addTag')"
        :aria-label="t('quiz.addTag')"
        :disabled="disabled"
        @input="onInput"
        @blur="listOpen = false"
        @keydown.down.prevent="move(1)"
        @keydown.up.prevent="move(-1)"
        @keydown.enter.prevent="onEnter"
        @keydown.esc.prevent="onEscape"
        @keydown="onKeydown"
      />
      <ul v-show="showList" :id="listId" class="tag-suggestions" role="listbox">
        <li
          v-for="(option, index) in options"
          :id="optionId(index)"
          :key="`${option.create}-${option.tag}`"
          class="tag-suggestion"
          :class="{ 'tag-suggestion--active': index === activeIndex, 'tag-suggestion--create': option.create }"
          role="option"
          :aria-selected="index === activeIndex"
          @mousedown.prevent="add(option.tag)"
          @mouseenter="activeIndex = index"
        >
          <template v-if="option.create">{{ t('quiz.createTag', { tag: option.tag }) }}</template>
          <template v-else>{{ option.before }}<strong>{{ option.match }}</strong>{{ option.after }}</template>
        </li>
      </ul>
    </div>
    <span v-else class="hint tag-limit">{{ t('quiz.tagLimit', { max: MAX_TAGS }) }}</span>
  </div>
</template>
