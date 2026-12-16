const WEIGHT_REGEX = /^\d{1,3}(\.\d)?$/

export const MIN_WEIGHT_KG = 20.0
export const MAX_WEIGHT_KG = 300.0

export interface WeightValidationResult {
  valid: boolean
  normalized: string | null
  error: string | null
}

/**
 * Validate user-entered weight string in kg (fixed-point decimal, max 1 decimal place).
 * Empty string is valid and represents "did not weigh today" (null).
 */
export function validateWeightInput(raw: string): WeightValidationResult {
  const trimmed = raw.trim()
  if (!trimmed) {
    return { valid: true, normalized: null, error: null }
  }
  if (!WEIGHT_REGEX.test(trimmed)) {
    return {
      valid: false,
      normalized: null,
      error: '请输入正数体重（单位 kg，最多一位小数，如 62.5）',
    }
  }
  const numeric = Number(trimmed)
  if (!Number.isFinite(numeric)) {
    return { valid: false, normalized: null, error: '体重数值无效' }
  }
  if (numeric < MIN_WEIGHT_KG || numeric > MAX_WEIGHT_KG) {
    return {
      valid: false,
      normalized: null,
      error: `体重范围须在 ${MIN_WEIGHT_KG.toFixed(1)} 至 ${MAX_WEIGHT_KG.toFixed(1)} kg 之间`,
    }
  }
  return {
    valid: true,
    normalized: numeric.toFixed(1),
    error: null,
  }
}

export function formatWeightDisplay(weightKg: string | null, hidden: boolean): string {
  if (!weightKg) return '未记录'
  if (hidden) return '*** kg'
  return `${weightKg} kg`
}
