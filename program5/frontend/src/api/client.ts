export interface ApiEnvelope<T> {
  code: number
  message: string
  data: T
  trace_id: string
}

export interface PageResult<T> {
  items: T[]
  total: number
  page: number
  page_size: number
}

export class ApiError extends Error {
  constructor(
    readonly code: number,
    message: string,
    readonly data?: unknown,
    readonly traceId?: string,
  ) {
    super(message)
    this.name = 'ApiError'
  }
}

const BASE_URL = import.meta.env.VITE_API_BASE ?? '/api/v1'
const TOKEN_KEY = 'campus_access_token'
const REFRESH_KEY = 'campus_refresh_token'

export function getToken(): string {
  return localStorage.getItem(TOKEN_KEY) ?? ''
}

export function setToken(token: string): void {
  localStorage.setItem(TOKEN_KEY, token)
}

export function getRefreshToken(): string {
  return localStorage.getItem(REFRESH_KEY) ?? ''
}

export function setRefreshToken(token: string): void {
  localStorage.setItem(REFRESH_KEY, token)
}

export function clearToken(): void {
  localStorage.removeItem(TOKEN_KEY)
  localStorage.removeItem(REFRESH_KEY)
}

type Query = Record<string, string | number | boolean | undefined | null>

interface RequestOptions {
  method?: 'GET' | 'POST' | 'PATCH' | 'PUT' | 'DELETE'
  body?: unknown
  query?: Query
  headers?: Record<string, string>
}

function buildUrl(path: string, query?: Query): string {
  const url = `${BASE_URL}${path.startsWith('/') ? path : `/${path}`}`
  if (!query) return url
  const params = new URLSearchParams()
  Object.entries(query).forEach(([key, value]) => {
    if (value !== undefined && value !== null && value !== '') params.append(key, String(value))
  })
  const qs = params.toString()
  return qs ? `${url}?${qs}` : url
}

async function readEnvelope<T>(response: Response): Promise<T> {
  let envelope: ApiEnvelope<T> | null = null
  try {
    envelope = (await response.json()) as ApiEnvelope<T>
  } catch {
    throw new ApiError(response.status, '响应格式异常')
  }

  if (envelope.code !== 0) {
    if (envelope.code === 40101 || envelope.code === 40102) clearToken()
    throw new ApiError(envelope.code, envelope.message, envelope.data, envelope.trace_id)
  }
  return envelope.data
}

export async function request<T>(path: string, options: RequestOptions = {}): Promise<T> {
  const token = getToken()
  const headers: Record<string, string> = { ...options.headers }
  if (options.body !== undefined) headers['Content-Type'] = 'application/json'
  if (token) headers.Authorization = `Bearer ${token}`

  const response = await fetch(buildUrl(path, options.query), {
    method: options.method ?? 'GET',
    headers,
    body: options.body === undefined ? undefined : JSON.stringify(options.body),
  })
  return readEnvelope<T>(response)
}

/** 文件上传走 multipart，不设 Content-Type，交给浏览器补 boundary。 */
export async function upload<T>(path: string, form: FormData): Promise<T> {
  const token = getToken()
  const headers: Record<string, string> = {}
  if (token) headers.Authorization = `Bearer ${token}`
  const response = await fetch(buildUrl(path), { method: 'POST', headers, body: form })
  return readEnvelope<T>(response)
}

/** 文件流下载（如 CSV 导出）：失败时按统一响应体解析错误码。 */
export async function download(path: string, query?: Query): Promise<Blob> {
  const token = getToken()
  const headers: Record<string, string> = {}
  if (token) headers.Authorization = `Bearer ${token}`
  const response = await fetch(buildUrl(path, query), { headers })
  const contentType = response.headers.get('content-type') ?? ''
  if (!response.ok || contentType.includes('application/json')) {
    let envelope: ApiEnvelope<unknown> | null = null
    try {
      envelope = (await response.json()) as ApiEnvelope<unknown>
    } catch {
      throw new ApiError(response.status, '导出失败，请稍后再试')
    }
    if (envelope.code === 40101 || envelope.code === 40102) clearToken()
    throw new ApiError(envelope.code, envelope.message, envelope.data, envelope.trace_id)
  }
  return response.blob()
}

export const http = {
  get: <T>(path: string, query?: Query) => request<T>(path, { query }),
  post: <T>(path: string, body?: unknown) => request<T>(path, { method: 'POST', body }),
  patch: <T>(path: string, body?: unknown) => request<T>(path, { method: 'PATCH', body }),
  delete: <T>(path: string) => request<T>(path, { method: 'DELETE' }),
}
