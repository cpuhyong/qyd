export type PosterThemeId = 'sky' | 'paper' | 'sage' | 'apricot'

export interface PosterTheme {
  id: PosterThemeId
  name: string
  bg: string
  cardBg: string
  accent: string
  text: string
  muted: string
}

export const POSTER_THEMES: PosterTheme[] = [
  {
    id: 'sky',
    name: '晴空海风',
    bg: '#DCEBFF',
    cardBg: '#FFFFFF',
    accent: '#1E6BF1',
    text: '#1E293B',
    muted: '#64748B',
  },
  {
    id: 'paper',
    name: '清风白纸',
    bg: '#F4F1EA',
    cardBg: '#FFFFFF',
    accent: '#3F6F63',
    text: '#2A3531',
    muted: '#6C7874',
  },
  {
    id: 'sage',
    name: '晨露青苔',
    bg: '#E4EFEA',
    cardBg: '#FAFDFB',
    accent: '#2D5D51',
    text: '#23332E',
    muted: '#5D726B',
  },
  {
    id: 'apricot',
    name: '暖杏手札',
    bg: '#F6ECE2',
    cardBg: '#FFFDF9',
    accent: '#9E6246',
    text: '#382B24',
    muted: '#7B675D',
  },
]

export interface SharePosterOptions {
  text: string
  themeId: PosterThemeId
  nickname?: string | null
  date?: string | null
  weightKg?: string | null
  goalKg?: string | null
  includeNickname: boolean
  includeDate: boolean
  includeWeight: boolean
  includeGoal: boolean
}

export function createDefaultSharePosterOptions(): SharePosterOptions {
  // Privacy redline: weight, goal, and date are hidden by default.
  return {
    text: '',
    themeId: 'sky',
    nickname: null,
    date: null,
    weightKg: null,
    goalKg: null,
    includeNickname: false,
    includeDate: false,
    includeWeight: false,
    includeGoal: false,
  }
}

export interface PosterPreviewModel {
  theme: PosterTheme
  lines: string[]
  metaLine: string
  optionalMetricLine: string | null
  footerNotice: string
}

export function wrapPosterText(text: string, maxCharsPerLine = 18, maxLines = 10): string[] {
  const paragraphs = text.replace(/\r\n/g, '\n').split('\n')
  const lines: string[] = []
  for (const para of paragraphs) {
    const chars = Array.from(para)
    if (chars.length === 0) {
      lines.push('')
      continue
    }
    for (let i = 0; i < chars.length; i += maxCharsPerLine) {
      lines.push(chars.slice(i, i + maxCharsPerLine).join(''))
      if (lines.length >= maxLines) return lines
    }
    if (lines.length >= maxLines) return lines
  }
  return lines.slice(0, maxLines)
}

export function buildPosterPreview(options: SharePosterOptions): PosterPreviewModel {
  const theme = POSTER_THEMES.find((t) => t.id === options.themeId) || POSTER_THEMES[0]
  const body = options.text.trim() || '慢慢来，照自己的节奏生活。'
  const lines = wrapPosterText(body, 18, 10)

  const metaParts: string[] = []
  if (options.includeNickname && options.nickname && options.nickname.trim()) {
    metaParts.push(options.nickname.trim())
  }
  if (options.includeDate && options.date) {
    metaParts.push(options.date)
  }

  const metricParts: string[] = []
  if (options.includeWeight && options.weightKg) {
    metricParts.push(`记录体重 ${options.weightKg} kg`)
  }
  if (options.includeGoal && options.goalKg) {
    metricParts.push(`参考目标 ${options.goalKg} kg`)
  }

  return {
    theme,
    lines,
    metaLine: metaParts.join(' · '),
    optionalMetricLine: metricParts.length > 0 ? metricParts.join(' ｜ ') : null,
    footerNotice: '轻一点 · 当次静态分享快照',
  }
}

export function renderSharePosterToCanvas(
  ctx: CanvasRenderingContext2D,
  options: SharePosterOptions,
  width = 750,
  height = 1000,
): void {
  const preview = buildPosterPreview(options)
  const { theme } = preview

  // Background
  ctx.fillStyle = theme.bg
  ctx.fillRect(0, 0, width, height)

  // Main card
  const pad = 48
  ctx.fillStyle = theme.cardBg
  ctx.fillRect(pad, pad, width - pad * 2, height - pad * 2)

  // Accent bar
  ctx.fillStyle = theme.accent
  ctx.fillRect(pad + 36, pad + 44, 64, 8)

  // Brand title
  ctx.fillStyle = theme.accent
  ctx.font = '600 32px sans-serif'
  ctx.fillText('轻一点', pad + 36, pad + 104)

  // Body lines (plain text only)
  ctx.fillStyle = theme.text
  ctx.font = '400 34px sans-serif'
  let y = pad + 190
  for (const line of preview.lines) {
    ctx.fillText(line, pad + 36, y)
    y += 56
  }

  // Optional explicitly enabled metrics
  if (preview.optionalMetricLine) {
    ctx.fillStyle = theme.accent
    ctx.font = '500 26px sans-serif'
    ctx.fillText(preview.optionalMetricLine, pad + 36, height - pad - 150)
  }

  // Optional nickname / date
  if (preview.metaLine) {
    ctx.fillStyle = theme.muted
    ctx.font = '400 24px sans-serif'
    ctx.fillText(preview.metaLine, pad + 36, height - pad - 102)
  }

  // Footer
  ctx.fillStyle = theme.muted
  ctx.font = '400 22px sans-serif'
  ctx.fillText(preview.footerNotice, pad + 36, height - pad - 48)
}
