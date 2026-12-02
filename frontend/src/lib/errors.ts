import type { TFunction } from 'i18next'

/**
 * Standardized API error model & field error extraction (D03 §2, D04 §4).
 */

export interface ErrorDetail {
  field?: string | null
  issue_key: string
}

export interface ApiErrorBody {
  code: string
  message_key: string
  message: string
  details?: ErrorDetail[]
  request_id?: string
}

export class ApiError extends Error {
  readonly status: number
  readonly code: string
  readonly messageKey: string
  readonly details: ErrorDetail[]
  readonly requestId: string

  constructor(status: number, body: Partial<ApiErrorBody>) {
    const code = body.code ?? 'INTERNAL_ERROR'
    const messageKey = body.message_key ?? 'errors.common.internal'
    const message = body.message ?? 'Request failed.'
    super(message)
    this.name = 'ApiError'
    this.status = status
    this.code = code
    this.messageKey = messageKey
    this.details = body.details ?? []
    this.requestId = body.request_id ?? 'unknown'
  }
}

export function extractApiErrorMessage(err: unknown, t: TFunction): string {
  if (err instanceof ApiError) {
    return t(err.messageKey, { defaultValue: err.message })
  }
  if (err instanceof Error) {
    return err.message
  }
  return t('errors.common.internal', { defaultValue: 'Something went wrong.' })
}
