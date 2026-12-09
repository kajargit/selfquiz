import { computed } from 'vue'
import { createI18n } from 'vue-i18n'
import { messagesEn, messagesEt, type Messages } from './messages'

export type Language = 'et' | 'en'

export const LANGUAGES: Language[] = ['et', 'en']
export const DEFAULT_LANGUAGE: Language = 'et'

const INTL_LOCALES: Record<Language, string> = { et: 'et-EE', en: 'en-GB' }
const STORAGE_KEY = 'selfquiz.language'

declare module 'vue-i18n' {
  export interface DefineLocaleMessage extends Messages {}
}

export function isLanguage(value: unknown): value is Language {
  return LANGUAGES.includes(value as Language)
}

function storedLanguage(): Language {
  const value = localStorage.getItem(STORAGE_KEY)
  return isLanguage(value) ? value : DEFAULT_LANGUAGE
}

export const i18n = createI18n<[Messages], Language, false>({
  legacy: false,
  locale: storedLanguage(),
  fallbackLocale: DEFAULT_LANGUAGE,
  messages: { et: messagesEt, en: messagesEn },
})

type Paths<T> = {
  [K in keyof T & string]: T[K] extends string ? K : `${K}.${Paths<T[K]>}`
}[keyof T & string]

export type MessageKey = Paths<Messages>

export function t(key: MessageKey, named: Record<string, unknown> = {}): string {
  return i18n.global.t(key, named)
}

export const language = computed(() => i18n.global.locale.value as Language)
export const intlLocale = computed(() => INTL_LOCALES[language.value])

export function applyLanguage(next: Language) {
  i18n.global.locale.value = next
  document.documentElement.lang = next
  localStorage.setItem(STORAGE_KEY, next)
}

export function fmtDateTime(value: string | number | Date, options: Intl.DateTimeFormatOptions) {
  return new Date(value).toLocaleString(intlLocale.value, options)
}

document.documentElement.lang = storedLanguage()
