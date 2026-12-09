<script setup lang="ts">
import { computed, ref, useId } from 'vue'

defineOptions({ inheritAttrs: false })

const MAX_SUGGESTIONS = 8

interface TopicOption {
  topic: string
  before: string
  match: string
  after: string
}

const topic = defineModel<string>({ required: true })
const props = defineProps<{
  suggestions: string[]
  maxlength: number
  placeholder: string
  disabled?: boolean
}>()
const emit = defineEmits<{ submit: [] }>()

const listOpen = ref(false)
const activeIndex = ref(-1)
const listId = useId()
const input = ref<HTMLTextAreaElement | null>(null)

const queryKey = computed(() => topicKey(topic.value.trim()))

const options = computed<TopicOption[]>(() => {
  if (!queryKey.value) return []
  return props.suggestions
    .filter(suggestion => topicKey(suggestion) !== queryKey.value && topicKey(suggestion).includes(queryKey.value))
    .sort((a, b) => Number(!topicKey(a).startsWith(queryKey.value)) - Number(!topicKey(b).startsWith(queryKey.value)))
    .slice(0, MAX_SUGGESTIONS)
    .map(highlighted)
})

const showList = computed(() => listOpen.value && options.value.length > 0)
const activeOptionId = computed(() =>
  showList.value && activeIndex.value >= 0 ? optionId(activeIndex.value) : undefined,
)

function topicKey(value: string) {
  return value.toLocaleLowerCase()
}

function highlighted(suggestion: string): TopicOption {
  const start = topicKey(suggestion).indexOf(queryKey.value)
  const end = start + queryKey.value.length
  return {
    topic: suggestion,
    before: suggestion.slice(0, start),
    match: suggestion.slice(start, end),
    after: suggestion.slice(end),
  }
}

function optionId(index: number) {
  return `${listId}-${index}`
}

function choose(option: TopicOption) {
  topic.value = option.topic
  listOpen.value = false
  activeIndex.value = -1
}

function onInput() {
  if (/[\r\n]/.test(topic.value)) topic.value = topic.value.replace(/\s*[\r\n]+\s*/g, ' ')
  listOpen.value = true
  activeIndex.value = -1
}

function move(step: number) {
  if (!options.value.length) return
  listOpen.value = true
  const count = options.value.length
  activeIndex.value = activeIndex.value < 0 && step < 0 ? count - 1 : (activeIndex.value + step + count) % count
}

function onEnter(event: KeyboardEvent) {
  event.preventDefault()
  const option = showList.value ? options.value[activeIndex.value] : undefined
  if (option) choose(option)
  else emit('submit')
}

function onEscape(event: KeyboardEvent) {
  if (!showList.value) return
  event.preventDefault()
  event.stopPropagation()
  listOpen.value = false
}

function focus() {
  input.value?.focus()
}

defineExpose({ focus })
</script>

<template>
  <div class="topic-combobox">
    <textarea
      ref="input"
      v-model="topic"
      v-bind="$attrs"
      class="input topic-textarea"
      rows="2"
      role="combobox"
      autocomplete="off"
      aria-autocomplete="list"
      :aria-expanded="showList"
      :aria-controls="listId"
      :aria-activedescendant="activeOptionId"
      :maxlength="maxlength"
      :placeholder="placeholder"
      :disabled="disabled"
      @input="onInput"
      @blur="listOpen = false"
      @keydown.down.prevent="move(1)"
      @keydown.up.prevent="move(-1)"
      @keydown.enter="onEnter"
      @keydown.esc="onEscape"
    ></textarea>
    <ul v-show="showList" :id="listId" class="tag-suggestions topic-suggestions" role="listbox">
      <li
        v-for="(option, index) in options"
        :id="optionId(index)"
        :key="option.topic"
        class="tag-suggestion"
        :class="{ 'tag-suggestion--active': index === activeIndex }"
        role="option"
        :aria-selected="index === activeIndex"
        @mousedown.prevent="choose(option)"
        @mouseenter="activeIndex = index"
      >
        {{ option.before }}<strong>{{ option.match }}</strong>{{ option.after }}
      </li>
    </ul>
  </div>
</template>
