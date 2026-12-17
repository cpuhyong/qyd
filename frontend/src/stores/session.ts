import { reactive } from 'vue'
import { ApiError, apiRequest, setCsrfToken, setStoredMpToken } from '../utils/api'
import { getDefaultDeviceLabel, getRuntimePlatform } from '../utils/platform'

export interface UserProfile {
  id: string
  nickname: string | null
  has_avatar: boolean
  age_mode: 'unconfirmed' | 'minor' | 'adult'
  goals_enabled: boolean
  hide_weight_on_home: boolean
  hide_goal_line_on_trend: boolean
  reminder_enabled: boolean
  privacy_policy_version: string
  privacy_consented_version: string | null
  privacy_consented_at: string | null
  created_at: string
}

export interface PublicMeta {
  app_name: string
  timezone: string
  privacy_policy_version: string
  dev_auth_enabled: boolean
  wechat_configured: boolean
  weight_bounds_kg: { min: string; max: string }
}

const INVITE_SOURCE_KEY = 'qyd_invite_source'

export const sessionState = reactive<{
  initialized: boolean
  loading: boolean
  user: UserProfile | null
  meta: PublicMeta | null
  lastError: string | null
}>({
  initialized: false,
  loading: false,
  user: null,
  meta: null,
  lastError: null,
})

export function saveInviteSourceTag(source: string): void {
  const cleaned = source.trim()
  if (!/^[A-Za-z0-9_-]{1,48}$/.test(cleaned)) return
  try {
    uni.setStorageSync(INVITE_SOURCE_KEY, cleaned)
  } catch {
    // Ignore in non-uni contexts
  }
}

export function getInviteSourceTag(): string | null {
  try {
    const val = String(uni.getStorageSync(INVITE_SOURCE_KEY) || '').trim()
    return val || null
  } catch {
    return null
  }
}

export async function loadPublicMeta(): Promise<PublicMeta | null> {
  try {
    const meta = await apiRequest<PublicMeta>('/meta')
    sessionState.meta = meta
    return meta
  } catch {
    return sessionState.meta
  }
}

export async function refreshCurrentUser(): Promise<UserProfile | null> {
  try {
    const user = await apiRequest<UserProfile>('/me')
    sessionState.user = user
    sessionState.lastError = null
    return user
  } catch (err) {
    if (err instanceof ApiError && err.status === 401) {
      sessionState.user = null
      if (getRuntimePlatform() === 'mp-weixin') {
        setStoredMpToken(null)
      }
    }
    return null
  }
}

export async function bootstrapSession(): Promise<void> {
  sessionState.loading = true
  try {
    await loadPublicMeta()
    await refreshCurrentUser()
  } finally {
    sessionState.initialized = true
    sessionState.loading = false
  }
}

export async function loginWithWeChat(privacyConsentVersion: string): Promise<UserProfile> {
  const code = await new Promise<string>((resolve, reject) => {
    uni.login({
      provider: 'weixin',
      success: (res) => {
        if (res.code) {
          resolve(res.code)
        } else {
          reject(new Error('未能获取微信登录凭证'))
        }
      },
      fail: () => reject(new Error('微信登录调用失败，请在微信小程序真机或开发者工具中使用')),
    })
  })

  const data = await apiRequest<{
    session_token: string
    user: UserProfile
  }>('/auth/wechat', {
    method: 'POST',
    data: {
      code,
      device_label: getDefaultDeviceLabel('mp-weixin'),
      privacy_consent_version: privacyConsentVersion,
      invite_source: getInviteSourceTag(),
    },
  })

  setStoredMpToken(data.session_token)
  sessionState.user = data.user
  return data.user
}

export async function loginWithDevMock(
  devUserKey: string,
  privacyConsentVersion: string,
): Promise<UserProfile> {
  const platform = getRuntimePlatform()
  const data = await apiRequest<{
    session_token: string | null
    csrf_token: string | null
    user: UserProfile
  }>('/auth/dev-login', {
    method: 'POST',
    data: {
      dev_user_key: devUserKey,
      client_type: platform === 'mp-weixin' ? 'mp_weixin' : 'h5',
      device_label: `本地调试 (${platform})`,
      privacy_consent_version: privacyConsentVersion,
      invite_source: getInviteSourceTag(),
    },
  })

  if (platform === 'mp-weixin' && data.session_token) {
    setStoredMpToken(data.session_token)
  }
  if (data.csrf_token) {
    setCsrfToken(data.csrf_token)
  }
  sessionState.user = data.user
  return data.user
}

export async function logoutCurrentSession(): Promise<void> {
  try {
    await apiRequest('/auth/logout', { method: 'POST' })
  } finally {
    setStoredMpToken(null)
    setCsrfToken(null)
    sessionState.user = null
  }
}
