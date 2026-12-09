import { computed, toValue, type MaybeRefOrGetter } from 'vue'
import { useRoute, useRouter } from 'vue-router'

function tagKey(tag: string) {
  return tag.toLocaleLowerCase()
}

export function useTagFilter(tagLists: MaybeRefOrGetter<string[][]>) {
  const route = useRoute()
  const router = useRouter()

  const selectedTags = computed(() => {
    const value = route.query.tag
    const tags = Array.isArray(value) ? value : value ? [value] : []
    return tags.filter((tag): tag is string => typeof tag === 'string')
  })
  const selectedKeys = computed(() => new Set(selectedTags.value.map(tagKey)))

  const allTags = computed(() => {
    const byKey = new Map<string, string>()
    for (const tags of toValue(tagLists)) for (const tag of tags) if (!byKey.has(tagKey(tag))) byKey.set(tagKey(tag), tag)
    return [...byKey.entries()].sort(([a], [b]) => a.localeCompare(b)).map(([, tag]) => tag)
  })

  function matches(tags: string[]) {
    if (selectedKeys.value.size === 0) return true
    const keys = new Set(tags.map(tagKey))
    return [...selectedKeys.value].every(key => keys.has(key))
  }

  function isSelected(tag: string) {
    return selectedKeys.value.has(tagKey(tag))
  }

  function setSelectedTags(tags: string[]) {
    router.replace({ query: { ...route.query, tag: tags.length ? tags : undefined } })
  }

  function toggleTag(tag: string) {
    setSelectedTags(
      isSelected(tag)
        ? selectedTags.value.filter(selected => tagKey(selected) !== tagKey(tag))
        : [...selectedTags.value, tag],
    )
  }

  function clearFilter() {
    setSelectedTags([])
  }

  return { selectedTags, allTags, matches, isSelected, toggleTag, clearFilter }
}
