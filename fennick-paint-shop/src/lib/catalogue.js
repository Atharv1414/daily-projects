// The colour card and the price list. Names and colours are invented for Fennick Paint Works.
import { lrv } from './colour.js'

export const FAMILIES = [
  { id: 'whites', label: 'Whites' },
  { id: 'neutrals', label: 'Neutrals' },
  { id: 'greys', label: 'Greys' },
  { id: 'blues', label: 'Blues' },
  { id: 'greens', label: 'Greens' },
  { id: 'yellows', label: 'Yellows' },
  { id: 'reds', label: 'Pinks and reds' },
  { id: 'darks', label: 'Darks' },
]

const RAW = [
  ['net-loft-white', 'Net Loft White', '#f3f1ea', 'whites', 'A clean white with a breath of grey, for ceilings and anywhere you want light bounced back.'],
  ['salt-crust', 'Salt Crust', '#ece6d8', 'whites', 'The white that sits on a harbour wall after a dry week. Soft beside old woodwork.'],
  ['gull-breast', 'Gull Breast', '#e9eaea', 'whites', 'Cool and crisp. Keeps its edge in south-facing rooms that turn other whites yellow.'],
  ['bread-oven', 'Bread Oven', '#efe2cc', 'whites', 'A warm white that stays friendly in north light.'],
  ['sail-canvas', 'Sail Canvas', '#ddd2bd', 'neutrals', 'Unbleached cloth. Our best seller for hallways and stairs.'],
  ['rope-store', 'Rope Store', '#c7b89c', 'neutrals', 'A mid stone with a hint of hemp. Good with oak floors.'],
  ['quay-stone', 'Quay Stone', '#b2a68f', 'neutrals', 'Granite setts in the rain: a grey-brown that works with almost anything.'],
  ['tidewrack', 'Tidewrack', '#8f7f63', 'neutrals', 'The line of dried weed along the high-water mark. Deep, earthy, calm.'],
  ['fog-bell', 'Fog Bell', '#d3d6d4', 'greys', 'A pale grey that reads as soft white in a sunny room.'],
  ['ebb-tide-grey', 'Ebb Tide Grey', '#a9b0ae', 'greys', 'Wet sand grey with a little green in it. Changes with the weather.'],
  ['slipway', 'Slipway', '#7d8582', 'greys', 'Concrete and lichen. Strong on a single wall, restful in a study.'],
  ['winch-house', 'Winch House', '#555c5c', 'greys', 'A deep working grey for doors, kitchen islands and garden walls.'],
  ['shallows', 'Shallows', '#c9dbdc', 'blues', 'Sea over white sand on a still morning. Fresh without being cold.'],
  ['pilot-cutter', 'Pilot Cutter', '#7f9fb0', 'blues', 'A weathered mid blue taken from a restored pilot boat.'],
  ['lugger-blue', 'Lugger Blue', '#3f6177', 'blues', 'A strong traditional blue for front doors and dressers.'],
  ['deep-water', 'Deep Water', '#253b4c', 'blues', 'Inky and enveloping. Wonderful in small rooms lit by lamps.'],
  ['sea-kale', 'Sea Kale', '#c3cdb8', 'greens', 'The silvery green of leaves on a shingle beach.'],
  ['samphire', 'Samphire', '#97a77a', 'greens', 'A lively yellow-green that brightens a north-facing kitchen.'],
  ['bladderwrack', 'Bladderwrack', '#5f6a3f', 'greens', 'Olive brown-green. Looks expensive on panelling.'],
  ['chart-room-green', 'Chart Room Green', '#2f4a3f', 'greens', 'A dark, old-fashioned green for libraries and boot rooms.'],
  ['harbour-light', 'Harbour Light', '#efe0a7', 'yellows', 'Soft lamp yellow. Warms a cold room without shouting.'],
  ['gorse', 'Gorse', '#e2c15a', 'yellows', 'Cliff-top gorse in May. Use it where you want cheer.'],
  ['chandlery-brass', 'Chandlery Brass', '#b9913f', 'yellows', 'Old ship fittings. Rich ochre for a feature wall.'],
  ['thrift', 'Thrift', '#e8c9c3', 'reds', 'Sea pink, the flower on the cliffs. A grown-up blush.'],
  ['crab-shell', 'Crab Shell', '#c98a73', 'reds', 'A cooked-crab coral that glows in evening light.'],
  ['lobster-pot', 'Lobster Pot', '#9c3f33', 'reds', 'Brick red of painted pot buoys. Traditional on doors and in dining rooms.'],
  ['tarred-net', 'Tarred Net', '#5a3a30', 'reds', 'Dark brown-red. Snug with brass and old wood.'],
  ['lamp-black', 'Lamp Black', '#24272a', 'darks', 'Our softest black, not quite neutral, for railings, frames and floors.'],
  ['bilge', 'Bilge', '#3a3b33', 'darks', 'Black with olive in it. Makes plants and wood look wonderful.'],
  ['night-tide', 'Night Tide', '#1f2a3a', 'darks', 'Midnight navy. A dark that still reads as colour.'],
]

export const COLOURS = RAW.map(([slug, name, hex, family, story], index) => ({
  slug,
  name,
  hex,
  family,
  story,
  number: `No. ${String(101 + index * 7)}`,
  lrv: lrv(hex),
}))

export const colourBySlug = (slug) => COLOURS.find((c) => c.slug === slug) ?? null

/**
 * Finishes and pack sizes. Prices are pounds including 20% VAT.
 * Coverage is square metres per litre per coat on a smooth, sealed surface.
 */
export const FINISHES = [
  {
    id: 'chalk-matt',
    name: 'Chalk Matt',
    use: 'Walls and ceilings',
    coverage: 13,
    sizes: [
      { litres: 1, price: 24 },
      { litres: 2.5, price: 46 },
      { litres: 5, price: 82 },
    ],
  },
  {
    id: 'scrubbable-matt',
    name: 'Scrubbable Matt',
    use: 'Kitchens, hallways and children’s rooms',
    coverage: 12,
    sizes: [
      { litres: 1, price: 27 },
      { litres: 2.5, price: 52 },
      { litres: 5, price: 92 },
    ],
  },
  {
    id: 'eggshell',
    name: 'Eggshell',
    use: 'Woodwork, doors and radiators',
    coverage: 14,
    sizes: [
      { litres: 0.75, price: 26 },
      { litres: 2.5, price: 68 },
    ],
  },
  {
    id: 'masonry',
    name: 'Masonry',
    use: 'Outside walls, rendered or brick',
    coverage: 7,
    sizes: [
      { litres: 5, price: 72 },
      { litres: 10, price: 128 },
    ],
  },
]

export const TESTER = { id: 'tester', name: 'Tester pot', litres: 0.1, price: 4.5 }

export const finishById = (id) => FINISHES.find((f) => f.id === id) ?? null

export const SORTS = {
  card: { label: 'Colour card order', compare: (a, b) => COLOURS.indexOf(a) - COLOURS.indexOf(b) },
  light: { label: 'Lightest first', compare: (a, b) => b.lrv - a.lrv },
  dark: { label: 'Darkest first', compare: (a, b) => a.lrv - b.lrv },
  name: { label: 'Name A to Z', compare: (a, b) => a.name.localeCompare(b.name, 'en-GB') },
}

export const LIGHTNESS = {
  any: { label: 'Any', test: () => true },
  light: { label: 'Light (LRV 60+)', test: (c) => c.lrv >= 60 },
  mid: { label: 'Mid (LRV 25-60)', test: (c) => c.lrv >= 25 && c.lrv < 60 },
  dark: { label: 'Dark (under 25)', test: (c) => c.lrv < 25 },
}

/** Filters the colour card from URL parameters, ignoring values it does not know. */
export function filterColours({ family = 'all', lightness = 'any', sort = 'card', q = '' } = {}) {
  const words = q.trim().toLowerCase()
  const test = (LIGHTNESS[lightness] ?? LIGHTNESS.any).test
  const compare = (SORTS[sort] ?? SORTS.card).compare
  return COLOURS.filter((c) => (family === 'all' || !FAMILIES.some((f) => f.id === family) || c.family === family))
    .filter(test)
    .filter((c) => !words || c.name.toLowerCase().includes(words) || c.story.toLowerCase().includes(words))
    .sort(compare)
}

export const money = (pounds) =>
  new Intl.NumberFormat('en-GB', { style: 'currency', currency: 'GBP' }).format(pounds)

export const litresLabel = (litres) => (litres < 1 ? `${Math.round(litres * 1000)} ml` : `${litres} L`)
