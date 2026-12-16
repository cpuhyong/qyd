import { describe, expect, it } from 'vitest'
import { formatWeightDisplay, validateWeightInput } from '../utils/weight'

describe('weight utilities', () => {
  it('allows empty input to save without weighing', () => {
    expect(validateWeightInput('')).toEqual({ valid: true, normalized: null, error: null })
    expect(validateWeightInput('   ')).toEqual({ valid: true, normalized: null, error: null })
  })

  it('normalizes valid kg strings to 1 decimal place', () => {
    expect(validateWeightInput('62')).toEqual({ valid: true, normalized: '62.0', error: null })
    expect(validateWeightInput('62.5')).toEqual({ valid: true, normalized: '62.5', error: null })
    expect(validateWeightInput('20.0').valid).toBe(true)
    expect(validateWeightInput('300.0').valid).toBe(true)
  })

  it('rejects negative, extra decimals, out-of-range, and non-numeric inputs', () => {
    for (const bad of ['-60', '0', '19.9', '300.1', '62.55', 'NaN', 'Infinity', 'abc']) {
      expect(validateWeightInput(bad).valid).toBe(false)
    }
  })

  it('masks weight when privacy hiding is enabled', () => {
    expect(formatWeightDisplay('62.5', true)).toBe('*** kg')
    expect(formatWeightDisplay('62.5', false)).toBe('62.5 kg')
    expect(formatWeightDisplay(null, false)).toBe('未记录')
  })
})
