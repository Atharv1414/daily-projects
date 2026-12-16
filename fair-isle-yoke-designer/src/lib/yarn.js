/** The shop's yarn: one jumper-weight wool in eighteen shades. */

export const BALL = { grams: 25, metres: 115, pence: 420 }

export const SHADES = [
  { id: 'fleece', name: 'Fleece', hex: '#f1eee2', dyed: false, note: 'The white ewes, washed and left alone.' },
  { id: 'haar', name: 'Haar', hex: '#c3cdcb', dyed: false, note: 'Grey as a sea fog. Our palest grey flock.' },
  { id: 'shale', name: 'Shale', hex: '#7d8687', dyed: false, note: 'A mid grey that gets along with everything.' },
  { id: 'moorit', name: 'Moorit', hex: '#7c5238', dyed: false, note: 'The red-brown sheep. No two fleeces match.' },
  { id: 'peat', name: 'Peat', hex: '#33261f', dyed: false, note: 'As near to black as a sheep gets.' },
  { id: 'gorse', name: 'Gorse', hex: '#f0c22f', dyed: true, note: 'Loud. Use a little.' },
  { id: 'lichen', name: 'Lichen', hex: '#c5c463', dyed: true, note: 'The yellow-green on the north side of the pier.' },
  { id: 'kelp', name: 'Kelp', hex: '#5d6b2c', dyed: true, note: 'Olive with some brown in it.' },
  { id: 'spruce', name: 'Spruce', hex: '#1f4a3d', dyed: true, note: 'Dark green, for grounds.' },
  { id: 'shallows', name: 'Shallows', hex: '#7cc0b6', dyed: true, note: 'Sand under two feet of water.' },
  { id: 'tideline', name: 'Tideline', hex: '#2f7f95', dyed: true, note: 'A clear, strong teal.' },
  { id: 'sound', name: 'The Sound', hex: '#28507f', dyed: true, note: 'Blue on a good day.' },
  { id: 'squall', name: 'Squall', hex: '#1c2b48', dyed: true, note: 'The same water, an hour later.' },
  { id: 'heather', name: 'Heather', hex: '#a383b5', dyed: true, note: 'Soft purple. Lovely beside Shale.' },
  { id: 'bilberry', name: 'Bilberry', hex: '#4d2752', dyed: true, note: 'Deep purple, a kinder dark than Peat.' },
  { id: 'thrift', name: 'Thrift', hex: '#e59aa8', dyed: true, note: 'Clifftop pink in June.' },
  { id: 'madder', name: 'Madder', hex: '#b5283a', dyed: true, note: 'Our red. It has been in the range since the start.' },
  { id: 'ember', name: 'Ember', hex: '#d9692b', dyed: true, note: 'Orange, for the last round before bed.' },
]

const BY_ID = new Map(SHADES.map((s) => [s.id, s]))

export const shade = (id) => BY_ID.get(id)

/** CIE L*, 0 (black) to 100 (white): how light a shade looks, whatever its hue. */
export function lightness(hex) {
  const [r, g, b] = [1, 3, 5].map((i) => {
    const c = parseInt(hex.slice(i, i + 2), 16) / 255
    return c <= 0.04045 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4
  })
  const y = 0.2126 * r + 0.7152 * g + 0.0722 * b
  return y > 0.008856 ? 116 * Math.cbrt(y) - 16 : 903.3 * y
}

/** "light", "mid" or "dark", for the shop's filter. */
export function tone(hex) {
  const l = lightness(hex)
  return l >= 68 ? 'light' : l >= 38 ? 'mid' : 'dark'
}

export const pounds = (pence) => `£${(pence / 100).toFixed(2)}`
