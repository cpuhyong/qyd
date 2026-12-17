import { apiRequest } from './api'

export const AVATAR_MAX_BYTES = 512 * 1024

export type AvatarMime = 'image/jpeg' | 'image/png'

export interface AvatarPayload {
  content_type: AvatarMime
  data_base64: string
  updated_at: string
}

export function toAvatarDataUrl(avatar: Pick<AvatarPayload, 'content_type' | 'data_base64'>): string {
  return `data:${avatar.content_type};base64,${avatar.data_base64}`
}

/** Sniff the image type from the base64 file signature (PNG / JPEG only). */
export function detectAvatarMime(b64: string): AvatarMime | null {
  if (b64.startsWith('iVBORw0KGgo')) return 'image/png'
  if (b64.startsWith('/9j/')) return 'image/jpeg'
  return null
}

/** Estimated decoded size in bytes of a base64 string. */
export function base64DecodedSize(b64: string): number {
  const padding = b64.endsWith('==') ? 2 : b64.endsWith('=') ? 1 : 0
  return Math.floor((b64.length * 3) / 4) - padding
}

function readFileAsBase64(path: string): Promise<string> {
  // #ifdef MP-WEIXIN
  return new Promise((resolve, reject) => {
    uni.getFileSystemManager().readFile({
      filePath: path,
      encoding: 'base64',
      success: (res) => resolve(String(res.data)),
      fail: () => reject(new Error('读取头像图片失败，请重新选择')),
    })
  })
  // #endif
  // #ifndef MP-WEIXIN
  return fetch(path)
    .then((r) => r.blob())
    .then(
      (blob) =>
        new Promise<string>((resolve, reject) => {
          const reader = new FileReader()
          reader.onload = () => resolve(String(reader.result).split(',')[1] || '')
          reader.onerror = () => reject(new Error('读取头像图片失败，请重新选择'))
          reader.readAsDataURL(blob)
        }),
    )
  // #endif
}

export async function fetchAvatarDataUrl(): Promise<string> {
  const avatar = await apiRequest<AvatarPayload>('/me/avatar')
  return toAvatarDataUrl(avatar)
}

export async function uploadAvatarFromPath(path: string): Promise<void> {
  const dataBase64 = await readFileAsBase64(path)
  if (!dataBase64) {
    throw new Error('读取头像图片失败，请重新选择')
  }
  const mime = detectAvatarMime(dataBase64)
  if (!mime) {
    throw new Error('仅支持 JPEG 或 PNG 格式头像')
  }
  if (base64DecodedSize(dataBase64) > AVATAR_MAX_BYTES) {
    throw new Error('头像图片需小于 512KB，请换一张较小的图片')
  }
  await apiRequest('/me/avatar', {
    method: 'PUT',
    data: { content_type: mime, data_base64: dataBase64 },
  })
}

export function chooseAvatarFromAlbum(): Promise<string> {
  return new Promise((resolve, reject) => {
    uni.chooseImage({
      count: 1,
      sizeType: ['compressed'],
      sourceType: ['album', 'camera'],
      success: (res) => resolve(res.tempFilePaths[0]),
      fail: () => reject(new Error('已取消选择头像')),
    })
  })
}
