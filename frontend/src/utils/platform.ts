export type RuntimePlatform = 'h5' | 'mp-weixin'

export function getRuntimePlatform(): RuntimePlatform {
  // #ifdef MP-WEIXIN
  return 'mp-weixin'
  // #endif
  // #ifndef MP-WEIXIN
  return 'h5'
  // #endif
}

export function getApiBaseUrl(platform: RuntimePlatform = getRuntimePlatform()): string {
  if (platform === 'h5') {
    // H5 always uses same-origin relative path /api/v1 (no arbitrary cross-origin)
    return '/api/v1'
  }
  const mpOrigin = (import.meta.env?.VITE_MP_API_ORIGIN || '').trim().replace(/\/+$/, '')
  return `${mpOrigin}/api/v1`
}

export function getDefaultDeviceLabel(platform: RuntimePlatform = getRuntimePlatform()): string {
  if (platform === 'mp-weixin') {
    return '微信小程序'
  }
  if (typeof navigator !== 'undefined' && navigator.userAgent) {
    const ua = navigator.userAgent
    if (/MicroMessenger/i.test(ua)) return '微信内置浏览器'
    if (/iPhone|iPad/i.test(ua)) return 'iOS 手机浏览器'
    if (/Android/i.test(ua)) return 'Android 手机浏览器'
    return '桌面浏览器'
  }
  return '手机浏览器'
}
