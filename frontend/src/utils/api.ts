import { getApiBaseUrl, getRuntimePlatform } from './platform'

const TOKEN_STORAGE_KEY = 'qyd_mp_session_token'

export class ApiError extends Error {
  status: number
  code?: string
  current?: any
  isNetworkError: boolean

  constructor(
    message: string,
    options: { status?: number; code?: string; current?: any; isNetworkError?: boolean } = {},
  ) {
    super(message)
    this.name = 'ApiError'
    this.status = options.status ?? 0
    this.code = options.code
    this.current = options.current
    this.isNetworkError = Boolean(options.isNetworkError)
  }
}

let inMemoryCsrfToken = ''

export function setCsrfToken(token: string | null): void {
  inMemoryCsrfToken = token || ''
}

export function readCookieValue(name: string, cookieSource?: string): string {
  const raw =
    cookieSource ?? (typeof document !== 'undefined' && document.cookie ? document.cookie : '')
  if (!raw) return ''
  const parts = raw.split(';')
  for (const part of parts) {
    const idx = part.indexOf('=')
    if (idx === -1) continue
    const key = part.slice(0, idx).trim()
    if (key === name) {
      return decodeURIComponent(part.slice(idx + 1).trim())
    }
  }
  return ''
}

export function getCsrfToken(): string {
  return readCookieValue('qyd_csrf') || inMemoryCsrfToken
}

export function getStoredMpToken(): string {
  try {
    if (typeof uni !== 'undefined' && typeof uni.getStorageSync === 'function') {
      return String(uni.getStorageSync(TOKEN_STORAGE_KEY) || '')
    }
  } catch {
    return ''
  }
  return ''
}

export function setStoredMpToken(token: string | null): void {
  try {
    if (typeof uni !== 'undefined') {
      if (token) {
        uni.setStorageSync(TOKEN_STORAGE_KEY, token)
      } else {
        uni.removeStorageSync(TOKEN_STORAGE_KEY)
      }
    }
  } catch {
    // Ignore storage write errors in non-uni test environment
  }
}

export interface RequestOptions {
  method?: 'GET' | 'POST' | 'PUT' | 'PATCH' | 'DELETE'
  data?: Record<string, any>
  headers?: Record<string, string>
  responseType?: 'json' | 'text'
}

export async function apiRequest<T = any>(path: string, options: RequestOptions = {}): Promise<T> {
  const platform = getRuntimePlatform()
  const baseUrl = getApiBaseUrl(platform)
  const method = (options.method || 'GET').toUpperCase() as NonNullable<RequestOptions['method']>
  const headers: Record<string, string> = {
    ...(options.headers || {}),
  }

  if (options.data !== undefined && !headers['Content-Type']) {
    headers['Content-Type'] = 'application/json'
  }

  if (platform === 'mp-weixin') {
    const token = getStoredMpToken()
    if (token) {
      headers.Authorization = `Bearer ${token}`
    }
  } else if (method !== 'GET') {
    const csrf = getCsrfToken()
    if (csrf) {
      headers['X-CSRF-Token'] = csrf
    }
  }

  const url = `${baseUrl}${path.startsWith('/') ? path : `/${path}`}`

  if (platform === 'h5' && typeof fetch === 'function') {
    let response: Response
    try {
      response = await fetch(url, {
        method,
        headers,
        credentials: 'same-origin',
        body: options.data !== undefined ? JSON.stringify(options.data) : undefined,
      })
    } catch {
      throw new ApiError('网络异常，本次操作尚未保存，请检查网络后重试', {
        status: 0,
        isNetworkError: true,
      })
    }

    const text = await response.text()
    let parsed: any = null
    if (options.responseType === 'text') {
      parsed = text
    } else if (text) {
      try {
        parsed = JSON.parse(text)
      } catch {
        parsed = text
      }
    }

    if (!response.ok) {
      throw new ApiError(
        (parsed && typeof parsed === 'object' && parsed.detail) || `请求失败（${response.status}）`,
        {
          status: response.status,
          code: parsed && typeof parsed === 'object' ? parsed.code : undefined,
          current: parsed && typeof parsed === 'object' ? parsed.current : undefined,
        },
      )
    }

    return parsed as T
  }

  return new Promise<T>((resolve, reject) => {
    uni.request({
      url,
      method: method as any,
      data: options.data,
      header: headers,
      timeout: 10000,
      success: (res) => {
        const status = res.statusCode || 0
        const data: any = res.data
        if (status >= 200 && status < 300) {
          resolve(data as T)
          return
        }
        reject(
          new ApiError(
            (data && typeof data === 'object' && data.detail) || `请求失败（${status}）`,
            {
              status,
              code: data && typeof data === 'object' ? data.code : undefined,
              current: data && typeof data === 'object' ? data.current : undefined,
            },
          ),
        )
      },
      fail: () => {
        reject(
          new ApiError('网络异常，本次操作尚未保存，请检查网络后重试', {
            status: 0,
            isNetworkError: true,
          }),
        )
      },
    })
  })
}

export function generateIdempotencyKey(prefix = 'qyd'): string {
  const rand = Math.random().toString(36).slice(2, 10)
  return `${prefix}-${Date.now()}-${rand}`
}
