import { describe, expect, it } from 'vitest'
import { base64DecodedSize, detectAvatarMime, toAvatarDataUrl } from '../utils/avatar'

describe('avatar utils', () => {
  it('sniffs png and jpeg signatures from base64', () => {
    expect(detectAvatarMime('iVBORw0KGgoAAAANSUhEUg')).toBe('image/png')
    expect(detectAvatarMime('/9j/4AAQSkZJRg')).toBe('image/jpeg')
    expect(detectAvatarMime('R0lGODlhAQABAIAAAP')).toBeNull()
  })

  it('computes decoded size of base64', () => {
    expect(base64DecodedSize('aGVsbG8=')).toBe(5)
    expect(base64DecodedSize('aGVsbG8h')).toBe(6)
    expect(base64DecodedSize('aGk=')).toBe(2)
  })

  it('builds a data url', () => {
    expect(toAvatarDataUrl({ content_type: 'image/png', data_base64: 'AAAA' })).toBe(
      'data:image/png;base64,AAAA',
    )
  })
})
