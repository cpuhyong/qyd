import { describe, expect, it } from 'vitest'
import {
  buildMonthCalendarGrid,
  formatMonthDayHeading,
  getHkToday,
  getWeekdayShort,
  isFutureHkDate,
  listCenteredWeekStripDates,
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

  it('builds 7-day chronological week strip, centered strip, and weekday labels', () => {
    const strip = listWeekStripDates('2026-12-16')
    expect(strip).toHaveLength(7)
    expect(strip[0]).toBe('2026-12-10')
    expect(strip[6]).toBe('2026-12-16')
    expect(getWeekdayShort('2026-12-16')).toBe('三')
    expect(formatMonthDayHeading('2026-12-16')).toBe('12 月 16 日')

    const centered = listCenteredWeekStripDates('2026-12-16')
    expect(centered).toEqual([
      '2026-12-13',
      '2026-12-14',
      '2026-12-15',
      '2026-12-16',
      '2026-12-17',
      '2026-12-18',
      '2026-12-19',
    ])
    expect(centered[3]).toBe('2026-12-16')
  })

  it('builds Sunday-first monthly calendar grid matching Dec 2026 layout', () => {
    const grid = buildMonthCalendarGrid(2026, 12)
    expect(grid).toHaveLength(35)
    expect(grid[0]).toEqual({ iso: '2026-11-29', day: 29, inCurrentMonth: false })
    expect(grid[2]).toEqual({ iso: '2026-12-01', day: 1, inCurrentMonth: true })
    expect(grid[32]).toEqual({ iso: '2026-12-31', day: 31, inCurrentMonth: true })
    expect(grid[34]).toEqual({ iso: '2027-01-02', day: 2, inCurrentMonth: false })
  })
})
