const HK_OFFSET_MS = 8 * 60 * 60 * 1000
const WEEKDAY_SHORT = ['日', '一', '二', '三', '四', '五', '六']

export interface CalendarCell {
  iso: string
  day: number
  inCurrentMonth: boolean
}

/**
 * Returns today's date string (YYYY-MM-DD) in Asia/Hong_Kong (UTC+8, no DST).
 */
export function getHkToday(now: Date = new Date()): string {
  const hkMs = now.getTime() + HK_OFFSET_MS
  const hkDate = new Date(hkMs)
  const y = hkDate.getUTCFullYear()
  const m = String(hkDate.getUTCMonth() + 1).padStart(2, '0')
  const d = String(hkDate.getUTCDate()).padStart(2, '0')
  return `${y}-${m}-${d}`
}

export function shiftIsoDate(isoDate: string, deltaDays: number): string {
  const [y, m, d] = isoDate.split('-').map(Number)
  const dt = new Date(Date.UTC(y, m - 1, d))
  dt.setUTCDate(dt.getUTCDate() + deltaDays)
  const ny = dt.getUTCFullYear()
  const nm = String(dt.getUTCMonth() + 1).padStart(2, '0')
  const nd = String(dt.getUTCDate()).padStart(2, '0')
  return `${ny}-${nm}-${nd}`
}

export function isFutureHkDate(isoDate: string, now: Date = new Date()): boolean {
  return isoDate > getHkToday(now)
}

export function listRecentHkDates(days: number, endIso: string = getHkToday()): string[] {
  const result: string[] = []
  for (let i = 0; i < days; i += 1) {
    result.push(shiftIsoDate(endIso, -i))
  }
  return result
}

/**
 * Returns 7 consecutive calendar dates ending on endIso in left-to-right chronological order.
 */
export function listWeekStripDates(endIso: string = getHkToday()): string[] {
  const result: string[] = []
  for (let i = 6; i >= 0; i -= 1) {
    result.push(shiftIsoDate(endIso, -i))
  }
  return result
}

/**
 * Returns 7 consecutive calendar dates centered on centerIso:
 * 3 days before on the left, centerIso as the 4th day (index 3), and 3 days after on the right.
 */
export function listCenteredWeekStripDates(centerIso: string): string[] {
  const result: string[] = []
  for (let offset = -3; offset <= 3; offset += 1) {
    result.push(shiftIsoDate(centerIso, offset))
  }
  return result
}

export function getWeekdayShort(isoDate: string): string {
  const [y, m, d] = isoDate.split('-').map(Number)
  const dt = new Date(Date.UTC(y, m - 1, d))
  return WEEKDAY_SHORT[dt.getUTCDay()] || ''
}

export function formatMonthDayHeading(isoDate: string): string {
  const [, m, d] = isoDate.split('-').map(Number)
  return `${m} 月 ${d} 日`
}

export function getMonthDateRange(year: number, month: number): { from: string; to: string } {
  const mm = String(month).padStart(2, '0')
  const lastDay = new Date(Date.UTC(year, month, 0)).getUTCDate()
  return {
    from: `${year}-${mm}-01`,
    to: `${year}-${mm}-${String(lastDay).padStart(2, '0')}`,
  }
}

/**
 * Builds a Sunday-first monthly calendar grid (5 or 6 rows x 7 columns).
 */
export function buildMonthCalendarGrid(year: number, month: number): CalendarCell[] {
  const firstDayDate = new Date(Date.UTC(year, month - 1, 1))
  const startWeekday = firstDayDate.getUTCDay() // 0 = Sunday
  const daysInMonth = new Date(Date.UTC(year, month, 0)).getUTCDate()
  const totalCells = startWeekday + daysInMonth > 35 ? 42 : 35

  const firstIso = `${year}-${String(month).padStart(2, '0')}-01`
  const gridStartIso = shiftIsoDate(firstIso, -startWeekday)

  const cells: CalendarCell[] = []
  for (let i = 0; i < totalCells; i += 1) {
    const iso = shiftIsoDate(gridStartIso, i)
    const [cy, cm, cd] = iso.split('-').map(Number)
    cells.push({
      iso,
      day: cd,
      inCurrentMonth: cy === year && cm === month,
    })
  }
  return cells
}
