import axios from 'axios'
import { i18n, t, type MessageKey } from './i18n'

export interface ServerMessage {
  code: string
  params: Record<string, unknown>
}

export function isServerMessage(value: unknown): value is ServerMessage {
  return typeof value === 'object' && value !== null && typeof (value as ServerMessage).code === 'string'
}

export function messageText(message: ServerMessage): string {
  const key = `serverMessages.${message.code}`
  return i18n.global.te(key) ? t(key as MessageKey, message.params ?? {}) : message.code
}

export function errorText(error: unknown): string {
  if (!axios.isAxiosError(error)) return t('errors.unknown', { status: '—' })
  if (!error.response) return t('errors.network')
  const detail = (error.response.data as { detail?: unknown } | undefined)?.detail
  if (isServerMessage(detail)) return messageText(detail)
  if (error.response.status === 422) return t('errors.invalidRequest')
  return t('errors.unknown', { status: error.response.status })
}
