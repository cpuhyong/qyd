const HK_OFFSET_MS = 8 * 60 * 60 * 1000
const WEEKDAY_SHORT = ['日', '一', '二', '三', '四', '五', '六']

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

export function getWeekdayShort(isoDate: string): string {
  const [y, m, d] = isoDate.split('-').map(Number)
  const dt = new Date(Date.UTC(y, m - 1, d))
  return WEEKDAY_SHORT[dt.getUTCDay()] || ''
}

export function formatMonthDayHeading(isoDate: string): string {
  const [, m, d] = isoDate.split('-').map(Number)
  return `${m} 月 ${d} 日`
}
