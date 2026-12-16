import { describe, expect, it } from 'vitest'
import { buildPosterPreview, createDefaultSharePosterOptions, wrapPosterText } from '../utils/poster'

describe('share poster privacy and layout', () => {
  it('hides weight, goal, date, and nickname by default', () => {
    const opts = createDefaultSharePosterOptions()
    expect(opts.includeWeight).toBe(false)
    expect(opts.includeGoal).toBe(false)
    expect(opts.includeDate).toBe(false)
    expect(opts.includeNickname).toBe(false)

    const preview = buildPosterPreview({
      ...opts,
      text: '今天早睡半小时',
      nickname: '小轻',
      date: '2026-12-16',
      weightKg: '61.5',
      goalKg: '59.0',
    })
    expect(preview.metaLine).toBe('')
    expect(preview.optionalMetricLine).toBeNull()
  })

  it('includes optional metadata only when explicitly enabled', () => {
    const opts = createDefaultSharePosterOptions()
    const preview = buildPosterPreview({
      ...opts,
      text: '慢慢来',
      nickname: '小轻',
      date: '2026-12-16',
      weightKg: '61.5',
      goalKg: '59.0',
      includeNickname: true,
      includeDate: true,
      includeWeight: true,
      includeGoal: false,
    })
    expect(preview.metaLine).toBe('小轻 · 2026-12-16')
    expect(preview.optionalMetricLine).toBe('记录体重 61.5 kg')
  })

  it('wraps long text within max line limit', () => {
    const lines = wrapPosterText('一二三四五六七八九十甲乙丙丁戊己庚辛壬癸', 10, 5)
    expect(lines).toEqual(['一二三四五六七八九十', '甲乙丙丁戊己庚辛壬癸'])
  })
})
