import createClient, { type Middleware } from 'openapi-fetch'

import type { paths } from './schema'
import { ApiError, type ApiErrorBody } from '@/lib/errors'

const API_BASE =
  ((import.meta.env.VITE_API_BASE_URL as string | undefined) ?? '').replace(/\/$/, '')

let accessTokenGetter: () => string | null = () => null
let languageGetter: () => string = () => 'en'
let tokenRefresher: (() => Promise<string | null>) | null = null
let reauthPrompter: (() => Promise<boolean>) | null = null

export function configureApiAuth(hooks: {
  getAccessToken: () => string | null
  getLanguage: () => string
  refreshToken: () => Promise<string | null>
  promptReauth: () => Promise<boolean>
}): void {
  accessTokenGetter = hooks.getAccessToken
  languageGetter = hooks.getLanguage
  tokenRefresher = hooks.refreshToken
  reauthPrompter = hooks.promptReauth
}

const UNSAFE_METHODS = new Set(['POST', 'PUT', 'PATCH', 'DELETE'])

const apiMiddleware: Middleware = {
  onRequest({ request }) {
    const token = accessTokenGetter()
    if (token && !request.headers.has('Authorization')) {
      request.headers.set('Authorization', `Bearer ${token}`)
    }
    request.headers.set('Accept-Language', languageGetter() === 'am' ? 'am' : 'en')
    if (!request.headers.has('X-Request-ID')) {
      request.headers.set('X-Request-ID', crypto.randomUUID())
    }
    if (UNSAFE_METHODS.has(request.method.toUpperCase()) && !request.headers.has('Idempotency-Key')) {
      request.headers.set('Idempotency-Key', crypto.randomUUID())
    }
    return request
  },
  async onResponse({ response }) {
    if (response.ok || response.status === 204) {
      return response
    }
    return response
  },
}

export const openapiClient = createClient<paths>({
  baseUrl: API_BASE,
})
openapiClient.use(apiMiddleware)

export interface RequestOptions {
  body?: unknown
  formData?: FormData
  query?: Record<string, string | number | boolean | undefined | null>
  idempotencyKey?: string
  signal?: AbortSignal
  responseType?: 'json' | 'blob'
}

function buildUrl(
  path: string,
  query?: Record<string, string | number | boolean | undefined | null>,
): string {
  const fullPath = `${API_BASE}${path}`
  if (!query) return fullPath
  const params = new URLSearchParams()
  for (const [k, v] of Object.entries(query)) {
    if (v !== undefined && v !== null && v !== '') {
      params.set(k, String(v))
    }
  }
  const qs = params.toString()
  return qs ? `${fullPath}?${qs}` : fullPath
}

async function performFetch<T>(
  method: string,
  path: string,
  options: RequestOptions = {},
  attempt = 0,
): Promise<T> {
  const upper = method.toUpperCase()
  const headers = new Headers()
  const token = accessTokenGetter()
  if (token) {
    headers.set('Authorization', `Bearer ${token}`)
  }
  headers.set('Accept-Language', languageGetter() === 'am' ? 'am' : 'en')
  headers.set('X-Request-ID', crypto.randomUUID())
  if (UNSAFE_METHODS.has(upper)) {
    headers.set('Idempotency-Key', options.idempotencyKey ?? crypto.randomUUID())
  }

  let body: BodyInit | undefined
  if (options.formData) {
    body = options.formData
  } else if (options.body !== undefined) {
    headers.set('Content-Type', 'application/json')
    body = JSON.stringify(options.body)
  }

  const resp = await fetch(buildUrl(path, options.query), {
    method: upper,
    headers,
    body,
    signal: options.signal,
  })

  if (resp.ok) {
    if (resp.status === 204) {
      return undefined as T
    }
    if (options.responseType === 'blob') {
      return (await resp.blob()) as T
    }
    return (await resp.json()) as T
  }

  let errBody: Partial<ApiErrorBody> = {}
  try {
    errBody = (await resp.json()) as Partial<ApiErrorBody>
  } catch {
    errBody = { message: resp.statusText || 'Request failed' }
  }

  if (resp.status === 401 && attempt === 0 && tokenRefresher) {
    const newToken = await tokenRefresher()
    if (newToken) {
      return performFetch<T>(method, path, options, attempt + 1)
    }
  }

  if (
    resp.status === 403 &&
    errBody.code === 'AUTH_REAUTH_REQUIRED' &&
    attempt === 0 &&
    reauthPrompter
  ) {
    const ok = await reauthPrompter()
    if (ok) {
      return performFetch<T>(method, path, options, attempt + 1)
    }
  }

  throw new ApiError(resp.status, errBody)
}

export const apiClient = {
  get: <T>(path: string, opts?: Omit<RequestOptions, 'body' | 'formData'>) =>
    performFetch<T>('GET', path, opts),
  post: <T>(path: string, body?: unknown, opts?: Omit<RequestOptions, 'body'>) =>
    performFetch<T>('POST', path, { ...opts, body }),
  patch: <T>(path: string, body?: unknown, opts?: Omit<RequestOptions, 'body'>) =>
    performFetch<T>('PATCH', path, { ...opts, body }),
  put: <T>(path: string, body?: unknown, opts?: Omit<RequestOptions, 'body'>) =>
    performFetch<T>('PUT', path, { ...opts, body }),
  delete: <T = void>(path: string, opts?: Omit<RequestOptions, 'body'>) =>
    performFetch<T>('DELETE', path, opts),
  upload: <T>(path: string, formData: FormData, opts?: Omit<RequestOptions, 'formData' | 'body'>) =>
    performFetch<T>('POST', path, { ...opts, formData }),
}
