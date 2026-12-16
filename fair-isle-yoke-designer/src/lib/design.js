import { customMotif, resolveMotif } from './motifs.js'
import { MAX_BANDS, size, TENSION } from './yoke.js'
import { shade } from './yarn.js'

const band = (motif, ground, colour, centre = colour) => ({ motif, ground, colour, centre })

/** Four yokes to start from. Bands run from the chest up to the neck. */
export const PRESETS = [
  { id: 'north-pier', name: 'North Pier', blurb: 'Boats under a row of harbour stars.', design: {
    size: 4, stitches: 26, rounds: 32, main: 'squall',
    bands: [band('seed', 'squall', 'haar'), band('boat', 'squall', 'fleece', 'gorse'), band('wave', 'tideline', 'fleece', 'shallows'),
      band('star', 'squall', 'fleece', 'madder'), band('diamond', 'tideline', 'fleece', 'gorse')] } },
  { id: 'berry-hill', name: 'Berry Hill', blurb: 'Bracken and brambles in late September.', design: {
    size: 3, stitches: 26, rounds: 32, main: 'bilberry',
    bands: [band('dash', 'bilberry', 'thrift'), band('fern', 'bilberry', 'lichen', 'gorse'), band('diamond', 'madder', 'fleece', 'thrift'),
      band('star', 'bilberry', 'thrift', 'fleece'), band('wave', 'madder', 'fleece', 'gorse')] } },
  { id: 'lichen-wall', name: 'Lichen Wall', blurb: 'Undyed greys with one bright line.', design: {
    size: 5, stitches: 24, rounds: 30, main: 'haar',
    bands: [band('check', 'haar', 'peat'), band('diamond', 'shale', 'fleece', 'gorse'), band('peak', 'haar', 'peat', 'spruce'),
      band('star', 'shale', 'fleece'), band('seed', 'haar', 'peat')] } },
  { id: 'last-ferry', name: 'Last Ferry', blurb: 'Deck lights on dark water.', design: {
    size: 2, stitches: 28, rounds: 34, main: 'spruce',
    bands: [band('seed', 'spruce', 'lichen'), band('anchor', 'spruce', 'fleece', 'ember'), band('wave', 'peat', 'lichen', 'ember'),
      band('peak', 'spruce', 'lichen', 'fleece'), band('diamond', 'peat', 'ember', 'gorse'), band('dash', 'spruce', 'fleece')] } },
]

export const START = PRESETS[0].design

/** The whole design as query values, short enough to paste into a message. */
export function encode(design) {
  return {
    s: String(design.size),
    t: `${design.stitches}x${design.rounds}`,
    y: design.main,
    b: design.bands.map((b) => [b.motif, b.ground, b.colour, b.centre].join('-')).join('.'),
  }
}

/** Reads a design back. Anything missing or damaged falls back, so an old link still opens. */
export function decode(query = {}) {
  const [stitches, rounds] = (query.t ?? '').split('x').map(Number)
  const inRange = (n, low, high, otherwise) => (Number.isInteger(n) && n >= low && n <= high ? n : otherwise)
  const bands = query.b === undefined ? START.bands : query.b.split('.').map((text) => {
    const [m, ground, colour, centre] = text.split('-')
    return resolveMotif(m) && shade(ground) && shade(colour) && shade(centre) ? { motif: m, ground, colour, centre } : null
  }).filter(Boolean).slice(0, MAX_BANDS)
  return {
    size: size(Number(query.s)) ? Number(query.s) : START.size,
    stitches: inRange(stitches, TENSION.minStitches, TENSION.maxStitches, START.stitches),
    rounds: inRange(rounds, TENSION.minRounds, TENSION.maxRounds, START.rounds),
    main: shade(query.y) ? query.y : START.main,
    bands,
  }
}

export const initialState = (design) => ({ design, past: [], future: [], selected: design.bands.length ? 0 : -1 })

/** Designer state with undo. Painting a chart by dragging counts as one step. */
export function reduce(state, action) {
  const { design, selected } = state
  const step = (next, at = selected, merge = false) => ({
    design: next,
    past: merge ? state.past : [...state.past, design].slice(-100),
    future: [],
    selected: Math.min(at, next.bands.length - 1),
  })
  const withBands = (bands, at) => step({ ...design, bands }, at)
  switch (action.type) {
    case 'load':
      return step(action.design, 0)
    case 'set':
      return step({ ...design, ...action.values })
    case 'select':
      return { ...state, selected: action.index }
    case 'band':
      return step(
        { ...design, bands: design.bands.map((b, i) => (i === selected ? { ...b, ...action.values } : b)) }, selected, action.merge)
    case 'chart':
      return reduce(state, { type: 'band', values: { motif: customMotif(action.rows).id }, merge: action.merge })
    case 'add': {
      if (design.bands.length >= MAX_BANDS) return state
      const like = design.bands.at(-1)
      const added = { motif: action.motif, ground: like?.ground ?? design.main, colour: like?.colour ?? 'fleece', centre: like?.centre ?? 'fleece' }
      return withBands([...design.bands, added], design.bands.length)
    }
    case 'remove':
      return withBands(design.bands.filter((_, i) => i !== action.index), Math.max(0, action.index - 1))
    case 'move': {
      const to = action.index + action.by
      if (to < 0 || to >= design.bands.length) return state
      const bands = [...design.bands]
      ;[bands[action.index], bands[to]] = [bands[to], bands[action.index]]
      return withBands(bands, to)
    }
    case 'undo':
      return state.past.length
        ? { ...state, design: state.past.at(-1), past: state.past.slice(0, -1), future: [design, ...state.future], selected: Math.min(selected, state.past.at(-1).bands.length - 1) }
        : state
    case 'redo':
      return state.future.length
        ? { ...state, design: state.future[0], past: [...state.past, design], future: state.future.slice(1), selected: Math.min(selected, state.future[0].bands.length - 1) }
        : state
    default:
      throw new Error(`Unknown action ${action.type}`)
  }
}
