export type PosterThemeId = 'sky' | 'paper' | 'sage' | 'apricot'

export interface PosterTheme {
  id: PosterThemeId
  name: string
  bg: string
  cardBg: string
  accent: string
  text: string
  muted: string
  imagePath: string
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
    imagePath: '/static/images/poster-sky.png',
  },
  {
    id: 'paper',
    name: '清风白纸',
    bg: '#F4F1EA',
    cardBg: '#FFFFFF',
    accent: '#3F6F63',
    text: '#2A3531',
    muted: '#6C7874',
    imagePath: '/static/images/poster-paper.png',
  },
  {
    id: 'sage',
    name: '晨露青苔',
    bg: '#E4EFEA',
    cardBg: '#FAFDFB',
    accent: '#2D5D51',
    text: '#23332E',
    muted: '#5D726B',
    imagePath: '/static/images/poster-sage.png',
  },
  {
    id: 'apricot',
    name: '暖杏手札',
    bg: '#F6ECE2',
    cardBg: '#FFFDF9',
    accent: '#9E6246',
    text: '#382B24',
    muted: '#7B675D',
    imagePath: '/static/images/poster-apricot.png',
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
    themeId: 'apricot',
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

export function wrapPosterText(text: string, maxCharsPerLine = 18, maxLines = 6): string[] {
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
  const lines = wrapPosterText(body, 18, 6)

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

function traceRoundedRect(
  ctx: CanvasRenderingContext2D,
  x: number,
  y: number,
  w: number,
  h: number,
  r: number,
): void {
  const radius = Math.min(r, w / 2, h / 2)
  ctx.beginPath()
  ctx.moveTo(x + radius, y)
  ctx.arcTo(x + w, y, x + w, y + h, radius)
  ctx.arcTo(x + w, y + h, x, y + h, radius)
  ctx.arcTo(x, y + h, x, y, radius)
  ctx.arcTo(x, y, x + w, y, radius)
  ctx.closePath()
}

export function renderSharePosterToCanvas(
  ctx: CanvasRenderingContext2D,
  options: SharePosterOptions,
  width = 750,
  height = 1080,
  themeImage?: CanvasImageSource | null,
): void {
  const preview = buildPosterPreview(options)
  const { theme } = preview

  // Outer theme backdrop
  ctx.fillStyle = theme.bg
  ctx.fillRect(0, 0, width, height)

  // Main rounded white/tinted card
  const pad = 44
  const cardX = pad
  const cardY = pad
  const cardW = width - pad * 2
  const cardH = height - pad * 2
  ctx.save()
  traceRoundedRect(ctx, cardX, cardY, cardW, cardH, 28)
  ctx.fillStyle = theme.cardBg
  ctx.fill()
  ctx.restore()

  // Accent bar
  const innerX = cardX + 40
  const innerW = cardW - 80
  ctx.fillStyle = theme.accent
  traceRoundedRect(ctx, innerX, cardY + 44, 68, 8, 4)
  ctx.fill()

  // Brand title
  ctx.fillStyle = theme.accent
  ctx.font = '600 32px sans-serif'
  ctx.fillText('轻一点', innerX, cardY + 102)

  // Body lines (plain text only)
  ctx.fillStyle = theme.text
  ctx.font = '400 33px sans-serif'
  let textY = cardY + 178
  for (const line of preview.lines) {
    ctx.fillText(line, innerX, textY)
    textY += 52
  }

  // Middle themed illustration placed right below text and above footer metadata
  const footerTop = cardY + cardH - 188
  const imgTop = Math.max(textY + 14, cardY + 360)
  const imgH = Math.max(220, Math.min(310, footerTop - imgTop - 24))
  const imgY = Math.min(imgTop, footerTop - imgH - 20)

  ctx.save()
  traceRoundedRect(ctx, innerX, imgY, innerW, imgH, 22)
  ctx.clip()
  if (themeImage) {
    ctx.drawImage(themeImage, innerX, imgY, innerW, imgH)
  } else {
    ctx.fillStyle = theme.bg
    ctx.fillRect(innerX, imgY, innerW, imgH)
  }
  ctx.restore()

  // Optional explicitly enabled metrics
  if (preview.optionalMetricLine) {
    ctx.fillStyle = theme.accent
    ctx.font = '500 26px sans-serif'
    ctx.fillText(preview.optionalMetricLine, innerX, cardY + cardH - 138)
  }

  // Optional nickname / date
  if (preview.metaLine) {
    ctx.fillStyle = theme.muted
    ctx.font = '400 24px sans-serif'
    ctx.fillText(preview.metaLine, innerX, cardY + cardH - 94)
  }

  // Footer
  ctx.fillStyle = theme.muted
  ctx.font = '400 22px sans-serif'
  ctx.fillText(preview.footerNotice, innerX, cardY + cardH - 46)
}
