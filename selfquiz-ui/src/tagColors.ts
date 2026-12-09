const TAG_COLOR_COUNT = 8

export function tagColorClass(tag: string): string {
  let hash = 0
  for (const char of tag.toLocaleLowerCase()) {
    hash = (hash * 31 + char.codePointAt(0)!) >>> 0
  }
  return `tag-color-${hash % TAG_COLOR_COUNT}`
}
