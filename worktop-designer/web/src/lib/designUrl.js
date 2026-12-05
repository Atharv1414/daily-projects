/**
 * Designs live in the address bar so a drawing can be bookmarked, shared or sent to the
 * workshop: ?shape=l&runs=3200x620,2100x620&timber=oak&t=40&edge=square&finish=oil
 *   &cut=sink-inset.0.1300,hob.1.800&pc=S11+8YA&fit=1
 */
import { RUNS_FOR_SHAPE } from './engine.js'
import { CATALOGUE as C } from './catalogue.js'

export const DEFAULT_RUNS = {
  straight: [{ length: 2400, depth: 620 }],
  l: [{ length: 3200, depth: 620 }, { length: 2100, depth: 620 }],
  u: [{ length: 3000, depth: 620 }, { length: 1800, depth: 620 }, { length: 1900, depth: 620 }],
}

export const DEFAULT_DESIGN = {
  shape: 'l',
  runs: DEFAULT_RUNS.l,
  timber: 'oak',
  thickness: 40,
  edge: 'square',
  finish: 'oil',
  cutouts: [{ kind: 'sink-inset', piece: 0, offset: 1300 }],
  postcode: 'S11 8YA',
  fitting: false,
}

const oneOf = (value, options, fallback) => (options.includes(value) ? value : fallback)
const int = (value, fallback) => {
  const n = Number.parseInt(value, 10)
  return Number.isFinite(n) && n >= 0 && n <= 10000 ? n : fallback
}

export function designFromSearch(search) {
  const p = new URLSearchParams(search)
  if (![...p.keys()].some((k) => ['shape', 'runs', 'timber', 'cut', 'pc'].includes(k))) return DEFAULT_DESIGN
  const shape = oneOf(p.get('shape'), Object.keys(RUNS_FOR_SHAPE), 'straight')
  const parsedRuns = (p.get('runs') ?? '')
    .split(',')
    .filter(Boolean)
    .map((r) => {
      const [length, depth] = r.split('x')
      return { length: int(length, 2400), depth: int(depth, 620) }
    })
  const runs = DEFAULT_RUNS[shape].map((fallback, i) => parsedRuns[i] ?? fallback)
  const cutouts = (p.get('cut') ?? '')
    .split(',')
    .filter(Boolean)
    .map((c) => {
      const [kind, piece, offset] = c.split('.')
      return { kind: oneOf(kind, Object.keys(C.cutouts), 'hob'), piece: int(piece, 0), offset: int(offset, 600) }
    })
    .slice(0, 8)
  return {
    shape,
    runs,
    timber: oneOf(p.get('timber'), Object.keys(C.timbers), 'oak'),
    thickness: p.get('t') === '30' ? 30 : 40,
    edge: oneOf(p.get('edge'), Object.keys(C.edges), 'square'),
    finish: oneOf(p.get('finish'), Object.keys(C.finishes), 'oil'),
    cutouts,
    postcode: (p.get('pc') ?? '').slice(0, 9),
    fitting: p.get('fit') === '1',
  }
}

export function searchFromDesign(design, extra = {}) {
  const p = new URLSearchParams()
  p.set('shape', design.shape)
  p.set('runs', design.runs.map((r) => `${r.length}x${r.depth}`).join(','))
  p.set('timber', design.timber)
  p.set('t', String(design.thickness))
  p.set('edge', design.edge)
  p.set('finish', design.finish)
  if (design.cutouts.length) p.set('cut', design.cutouts.map((c) => `${c.kind}.${c.piece}.${c.offset}`).join(','))
  p.set('pc', design.postcode)
  if (design.fitting) p.set('fit', '1')
  for (const [k, v] of Object.entries(extra)) if (v !== undefined && v !== null) p.set(k, String(v))
  return `?${p}`
}

/** Changing shape keeps the runs you already typed where they still make sense. */
export function withShape(design, shape) {
  const runs = DEFAULT_RUNS[shape].map((fallback, i) => design.runs[i] ?? fallback)
  const cutouts = design.cutouts.filter((c) => c.piece < runs.length)
  return { ...design, shape, runs, cutouts }
}
