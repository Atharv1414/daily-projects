// Colour science for the shop: sRGB conversions, light reflectance value (LRV), contrast,
// and the "Light check": how a paint looks under different daylight and bulbs.

export function hexToRgb(hex) {
  const m = /^#?([0-9a-f]{6})$/i.exec(hex.trim())
  if (!m) throw new Error(`not a colour: ${hex}`)
  const n = parseInt(m[1], 16)
  return [(n >> 16) & 255, (n >> 8) & 255, n & 255]
}

export function rgbToHex([r, g, b]) {
  const part = (v) => Math.round(Math.min(255, Math.max(0, v))).toString(16).padStart(2, '0')
  return `#${part(r)}${part(g)}${part(b)}`
}

/** sRGB channel (0-255) to linear light (0-1). */
export const toLinear = (v) => {
  const c = v / 255
  return c <= 0.04045 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4
}

/** Linear light (0-1) to an sRGB channel (0-255). */
export const fromLinear = (c) => {
  const v = c <= 0.0031308 ? 12.92 * c : 1.055 * c ** (1 / 2.4) - 0.055
  return Math.min(255, Math.max(0, v * 255))
}

/** Relative luminance Y (0-1), as used by WCAG. */
export function luminance(hex) {
  const [r, g, b] = hexToRgb(hex).map(toLinear)
  return 0.2126 * r + 0.7152 * g + 0.0722 * b
}

/** Light reflectance value: 0 is black, 100 a perfect white. Paint makers print it on the chart. */
export const lrv = (hex) => Math.round(luminance(hex) * 1000) / 10

/** WCAG contrast ratio between two colours (1 to 21). */
export function contrastRatio(a, b) {
  const [hi, lo] = [luminance(a), luminance(b)].sort((x, y) => y - x)
  return (hi + 0.05) / (lo + 0.05)
}

/**
 * BS 8300 asks for adjacent surfaces (a door and its wall, a wall and the floor) to differ by at least
 * 30 LRV points so that people with sight loss can tell them apart.
 */
export function lrvContrast(a, b) {
  const difference = Math.round(Math.abs(lrv(a) - lrv(b)) * 10) / 10
  return { difference, meetsGuidance: difference >= 30 }
}

/** Ink to put on top of a colour: whichever of the two gives more contrast. */
export const inkOn = (hex, dark = '#1b2330', light = '#ffffff') =>
  contrastRatio(hex, dark) >= contrastRatio(hex, light) ? dark : light

/**
 * Approximate RGB of a black-body light source at a colour temperature in kelvin
 * (Tanner Helland's fit to the CIE data), returned as linear multipliers normalised so that
 * 6500 K (overcast daylight) is neutral [1, 1, 1].
 */
export function kelvinToLinear(kelvin) {
  const raw = (k) => {
    const t = Math.min(40000, Math.max(1000, k)) / 100
    const r = t <= 66 ? 255 : 329.698727446 * (t - 60) ** -0.1332047592
    const g = t <= 66 ? 99.4708025861 * Math.log(t) - 161.1195681661 : 288.1221695283 * (t - 60) ** -0.0755148492
    const b = t >= 66 ? 255 : t <= 19 ? 0 : 138.5177312231 * Math.log(t - 10) - 305.0447927307
    return [r, g, b].map((v) => toLinear(Math.min(255, Math.max(0, v))))
  }
  const white = raw(6500)
  return raw(kelvin).map((v, i) => v / white[i])
}

// How the light in a room changes with the way its window faces and the time of day (UK, northern hemisphere).
export const ASPECTS = {
  north: { label: 'North-facing', kelvin: 7500, level: 0.72, note: 'Cool, even light all day. Greys and blues look colder; warm neutrals hold their warmth.' },
  east: { label: 'East-facing', kelvin: 5600, level: 0.9, note: 'Bright and warm in the morning, cooler and dimmer by afternoon.' },
  south: { label: 'South-facing', kelvin: 5200, level: 1.0, note: 'Warm, strong light for most of the day. Cool colours calm it down.' },
  west: { label: 'West-facing', kelvin: 6200, level: 0.85, note: 'Flat light in the morning, a warm glow in the evening.' },
}

export const TIMES = {
  morning: { label: 'Morning', shift: { east: -500, west: 600, north: 0, south: 300 }, level: { east: 1.05, west: 0.8, north: 0.95, south: 0.95 } },
  midday: { label: 'Midday', shift: { east: 400, west: 0, north: 0, south: 0 }, level: { east: 0.95, west: 0.95, north: 1, south: 1.05 } },
  evening: { label: 'Evening lamps on', shift: null, level: null },
}

export const BULBS = {
  warm: { label: 'Warm white bulb (2700 K)', kelvin: 2700 },
  cool: { label: 'Cool white bulb (4000 K)', kelvin: 4000 },
}

/** The colour temperature and brightness falling on a wall in a given scene. */
export function sceneLight({ aspect = 'south', time = 'midday', bulb = 'warm' } = {}) {
  const a = ASPECTS[aspect] ?? ASPECTS.south
  const t = TIMES[time] ?? TIMES.midday
  if (!t.shift) return { kelvin: BULBS[bulb]?.kelvin ?? 2700, level: 0.62 }
  return { kelvin: a.kelvin + (t.shift[aspect] ?? 0), level: a.level * (t.level[aspect] ?? 1) }
}

/**
 * A paint colour as it would appear in the scene: treat the sRGB value as the paint's reflectance
 * under neutral daylight, multiply by the light's colour and brightness in linear space, then adapt
 * only partly (the eye corrects for most, not all, of a colour cast).
 */
export function underLight(hex, scene, adaptation = 0.65, shade = 1) {
  const { kelvin, level } = sceneLight(scene)
  const light = kelvinToLinear(kelvin)
  const cast = light.map((v) => 1 + (v - 1) * (1 - adaptation))
  const lin = hexToRgb(hex).map(toLinear)
  return rgbToHex(lin.map((c, i) => fromLinear(c * cast[i] * level * shade)))
}
