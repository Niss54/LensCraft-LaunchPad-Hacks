/**
 * Exposure triangle arithmetic: mirrors `backend/app/domain/exposure.py` on the
 * client so EXIF camera values turn into verifiable facts rather than guesses.
 */

export const SUNNY16_EV = 15.0
export const FREEZE_PEOPLE_S = 1 / 500
export const FREEZE_SPORT_S = 1 / 1000

const LIGHT_BANDS = [
  [15, 'full sun'],
  [13, 'hazy sun or bright overcast'],
  [11, 'open shade or heavy overcast'],
  [9, 'golden hour or a bright interior'],
  [7, 'deep shade, dusk or an ordinary interior'],
  [4, 'dim interior, blue hour or a lit street at night'],
  [-10, 'near darkness'],
]

function isPositiveFinite(value) {
  return typeof value === 'number' && Number.isFinite(value) && value > 0
}

function clamp01(value) {
  return Math.min(1, Math.max(0, value))
}

export function formatShutter(seconds) {
  if (!isPositiveFinite(seconds)) return ''
  if (seconds >= 1) {
    const rounded = Number(seconds.toFixed(2))
    return `${rounded} s`
  }
  return `1/${Math.max(1, Math.round(1 / seconds))} s`
}

export function formatAperture(fNumber) {
  if (!isPositiveFinite(fNumber)) return ''
  return `f/${Number(fNumber.toFixed(1))}`
}

export function formatIso(iso) {
  if (!isPositiveFinite(iso)) return ''
  return `ISO ${Math.round(iso)}`
}

export function computeEv100(shutterS, fNumber, iso) {
  if (!isPositiveFinite(shutterS) || !isPositiveFinite(fNumber) || !isPositiveFinite(iso)) {
    return null
  }
  return Math.log2((fNumber ** 2) / shutterS) - Math.log2(iso / 100)
}

export function lightBand(ev) {
  if (typeof ev !== 'number' || !Number.isFinite(ev)) return ''
  for (const [floor, label] of LIGHT_BANDS) {
    if (ev >= floor) return label
  }
  return LIGHT_BANDS[LIGHT_BANDS.length - 1][1]
}

export function handheldStatus(shutterS, focal35mm) {
  if (!isPositiveFinite(focal35mm)) return null
  const limitS = 1 / (2 * focal35mm)
  const limitText = formatShutter(limitS)
  if (!isPositiveFinite(shutterS)) {
    return {
      focal35mm: Math.round(focal35mm),
      limitS,
      limitText,
      ok: null,
      label: `1/(2×f) handheld limit is ${limitText} at ${Math.round(focal35mm)} mm`,
    }
  }
  const ok = shutterS <= limitS
  return {
    focal35mm: Math.round(focal35mm),
    limitS,
    limitText,
    ok,
    label: ok
      ? `Inside ${limitText} handheld limit at ${Math.round(focal35mm)} mm`
      : `Slower than ${limitText} handheld limit at ${Math.round(focal35mm)} mm`,
  }
}

export function motionCue(shutterS) {
  if (!isPositiveFinite(shutterS)) return 'Shutter not recorded'
  if (shutterS <= FREEZE_SPORT_S) return 'Freezes fast action (1/1000 s+)'
  if (shutterS <= FREEZE_PEOPLE_S) return 'Freezes walking motion (1/500 s+)'
  if (shutterS <= 1 / 60) return 'Steady for still subjects'
  return 'Longer exposure; brace or tripod needed'
}

export function apertureCue(fNumber) {
  if (!isPositiveFinite(fNumber)) return 'Aperture not recorded'
  if (fNumber <= 2.2) return 'Wide opening · shallow background blur'
  if (fNumber <= 5.6) return 'Balanced stop · subject and context stay legible'
  return 'Stopped down · deep front-to-back sharpness'
}

export function isoCue(iso) {
  if (!isPositiveFinite(iso)) return 'ISO not recorded'
  if (iso <= 200) return 'Base sensitivity · cleanest shadow detail'
  if (iso <= 800) return 'Moderate gain · minor grain in shadows'
  return 'High gain · prioritises brightness over noise'
}

function apertureRatio(fNumber) {
  if (!isPositiveFinite(fNumber)) return 0
  const minLog = Math.log2(1.4)
  const maxLog = Math.log2(22)
  return Math.round((0.15 + 0.85 * (1 - clamp01((Math.log2(fNumber) - minLog) / (maxLog - minLog)))) * 100) / 100
}

function shutterRatio(shutterS) {
  if (!isPositiveFinite(shutterS)) return 0
  const slowLog = Math.log2(2)
  const fastLog = Math.log2(1 / 4000)
  return Math.round((0.15 + 0.85 * clamp01((slowLog - Math.log2(shutterS)) / (slowLog - fastLog))) * 100) / 100
}

function isoRatio(iso) {
  if (!isPositiveFinite(iso)) return 0
  const minLog = Math.log2(50)
  const maxLog = Math.log2(12800)
  return Math.round((0.15 + 0.85 * clamp01((Math.log2(iso) - minLog) / (maxLog - minLog))) * 100) / 100
}

export function exposureTriangle(exif) {
  const e = exif || {}
  const shutterS = isPositiveFinite(e.exposure_time_s) ? e.exposure_time_s : null
  const fNumber = isPositiveFinite(e.f_number) ? e.f_number : null
  const iso = isPositiveFinite(e.iso) ? e.iso : null
  const focal35mm = isPositiveFinite(e.focal_length_35mm) ? e.focal_length_35mm : null

  const ev = computeEv100(shutterS, fNumber, iso)
  const light = ev !== null ? lightBand(ev) : ''
  const stopsFromSunny16 = ev !== null ? Number((ev - SUNNY16_EV).toFixed(1)) : null
  const handheld = handheldStatus(shutterS, focal35mm)

  const shutterText = formatShutter(shutterS)
  const apertureText = formatAperture(fNumber)
  const isoText = formatIso(iso)
  const hasAny = Boolean(shutterText || apertureText || isoText || focal35mm)
  const complete = Boolean(shutterText && apertureText && isoText)

  const axes = [
    {
      id: 'aperture',
      label: 'Aperture',
      valueText: apertureText || 'Missing',
      subText: apertureCue(fNumber),
      ratio: apertureRatio(fNumber),
      recorded: Boolean(apertureText),
      explanation: apertureText
        ? `${apertureText} controls lens opening and depth of field (${apertureCue(fNumber).toLowerCase()}).`
        : 'The file did not include an f-number tag.',
    },
    {
      id: 'shutter',
      label: 'Shutter',
      valueText: shutterText || 'Missing',
      subText: motionCue(shutterS),
      ratio: shutterRatio(shutterS),
      recorded: Boolean(shutterText),
      explanation: shutterText
        ? `${shutterText} sets motion blur vs freeze.${handheld ? ` ${handheld.label}.` : ''}`
        : 'The file did not include an exposure-time tag.',
    },
    {
      id: 'iso',
      label: 'ISO',
      valueText: isoText || 'Missing',
      subText: isoCue(iso),
      ratio: isoRatio(iso),
      recorded: Boolean(isoText),
      explanation: isoText
        ? `${isoText} amplifies the sensor signal (${isoCue(iso).toLowerCase()}).`
        : 'The file did not include an ISO sensitivity tag.',
    },
  ]

  return {
    hasAny,
    complete,
    ev100: ev !== null ? Number(ev.toFixed(1)) : null,
    stopsFromSunny16,
    lightLabel: light,
    handheld,
    shutterText,
    apertureText,
    isoText,
    focal35mm: focal35mm ? Math.round(focal35mm) : null,
    cameraModel: e.model || '',
    lens: e.lens || '',
    summaryLine: [apertureText, shutterText, isoText, focal35mm ? `${Math.round(focal35mm)} mm` : '']
      .filter(Boolean)
      .join(' · '),
    axes,
  }
}
