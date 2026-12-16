import { describe, expect, it } from 'vitest'
import { ApiError, readCookieValue } from '../utils/api'
import { getApiBaseUrl } from '../utils/platform'

describe('api & platform helpers', () => {
  it('uses same-origin relative /api/v1 on H5', () => {
    expect(getApiBaseUrl('h5')).toBe('/api/v1')
  })

  it('extracts CSRF token from cookie string', () => {
    expect(readCookieValue('qyd_csrf', 'foo=bar; qyd_csrf=abc123; baz=1')).toBe('abc123')
    expect(readCookieValue('qyd_csrf', 'foo=bar')).toBe('')
  })

  it('preserves conflict and network error metadata', () => {
    const conflict = new ApiError('冲突', { status: 409, code: 'VERSION_CONFLICT', current: { version: 2 } })
    expect(conflict.status).toBe(409)
    expect(conflict.code).toBe('VERSION_CONFLICT')
    expect(conflict.isNetworkError).toBe(false)

    const netErr = new ApiError('网络异常', { isNetworkError: true })
    expect(netErr.isNetworkError).toBe(true)
  })
})
