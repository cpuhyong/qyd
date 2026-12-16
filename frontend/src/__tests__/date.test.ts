import { describe, expect, it } from 'vitest'
import {
  formatMonthDayHeading,
  getHkToday,
  getWeekdayShort,
  isFutureHkDate,
  listRecentHkDates,
  listWeekStripDates,
  shiftIsoDate,
} from '../utils/date'

describe('Asia/Hong_Kong date helpers', () => {
  it('calculates HK date across UTC day boundary', () => {
    // 2026-12-16 16:30:00Z is 2026-12-17 00:30:00+08:00
    const instant = new Date('2026-12-16T16:30:00Z')
    expect(getHkToday(instant)).toBe('2026-12-17')
    expect(isFutureHkDate('2026-12-17', instant)).toBe(false)
    expect(isFutureHkDate('2026-12-18', instant)).toBe(true)
  })

  it('shifts dates and lists recent days cleanly', () => {
    expect(shiftIsoDate('2026-03-01', -1)).toBe('2026-02-28')
    expect(listRecentHkDates(3, '2026-12-17')).toEqual([
      '2026-12-17',
      '2026-12-16',
      '2026-12-15',
    ])
  })

  it('builds 7-day chronological week strip and weekday labels', () => {
    const strip = listWeekStripDates('2026-12-16')
    expect(strip).toHaveLength(7)
    expect(strip[0]).toBe('2026-12-10')
    expect(strip[6]).toBe('2026-12-16')
    expect(getWeekdayShort('2026-12-16')).toBe('三')
    expect(formatMonthDayHeading('2026-12-16')).toBe('12 月 16 日')
  })
})
