import { describe, expect, it } from 'vitest'

import {
  SUNNY16_EV,
  computeEv100,
  exposureTriangle,
  formatAperture,
  formatIso,
  formatShutter,
  handheldStatus,
  lightBand,
} from '@/domain/exposure'

describe('exposure triangle domain telemetry', () => {
  it('formats standard shutter, aperture, and ISO tags accurately', () => {
    expect(formatShutter(1 / 250)).toBe('1/250 s')
    expect(formatShutter(1.5)).toBe('1.5 s')
    expect(formatShutter(0)).toBe('')
    expect(formatAperture(1.8)).toBe('f/1.8')
    expect(formatAperture(4.0)).toBe('f/4')
    expect(formatIso(100)).toBe('ISO 100')
    expect(formatIso(-10)).toBe('')
  })

  it('computes sunny-16 EV100 and light band consistently with backend arithmetic', () => {
    const ev = computeEv100(1 / 128, 16, 100)
    expect(ev).toBeCloseTo(SUNNY16_EV, 3)
    expect(lightBand(ev)).toBe('full sun')
    expect(lightBand(14.5)).toBe('hazy sun or bright overcast')
    expect(lightBand(5.2)).toBe('dim interior, blue hour or a lit street at night')
  })

  it('checks the 1/(2*f) handheld limit and reports camera shake risk cleanly', () => {
    const ok = handheldStatus(1 / 250, 50)
    expect(ok.ok).toBe(true)
    expect(ok.limitText).toBe('1/100 s')
    expect(ok.label).toContain('Inside 1/100 s handheld limit')

    const slow = handheldStatus(1 / 30, 50)
    expect(slow.ok).toBe(false)
    expect(slow.label).toContain('Slower than 1/100 s handheld limit')
  })

  it('builds a full Exposure Triangle payload without inventing missing tags', () => {
    const full = exposureTriangle({
      f_number: 1.8,
      exposure_time_s: 1 / 500,
      iso: 100,
      focal_length_35mm: 26,
      model: 'Pixel 8 Pro',
    })
    expect(full.hasAny).toBe(true)
    expect(full.complete).toBe(true)
    expect(full.ev100).toBe(10.7)
    expect(full.lightLabel).toBe('golden hour or a bright interior')
    expect(full.handheld.ok).toBe(true)
    expect(full.summaryLine).toBe('f/1.8 · 1/500 s · ISO 100 · 26 mm')
    expect(full.axes.map((axis) => axis.recorded)).toEqual([true, true, true])

    const partial = exposureTriangle({ iso: 800 })
    expect(partial.hasAny).toBe(true)
    expect(partial.complete).toBe(false)
    expect(partial.ev100).toBeNull()
    expect(partial.axes.find((a) => a.id === 'aperture').valueText).toBe('Missing')
    expect(partial.axes.find((a) => a.id === 'iso').valueText).toBe('ISO 800')

    const empty = exposureTriangle({})
    expect(empty.hasAny).toBe(false)
    expect(empty.complete).toBe(false)
  })
})
