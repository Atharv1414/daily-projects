/**
 * The worktop engine: validation, cut list, board nesting and pricing. A line-for-line port
 * of the Python API (design.py, nesting.py, pricing.py) so the price on screen is the price
 * the workshop will quote. tests/engine.test.js replays every case in contract/contract.json.
 * Integer pence and millimetres throughout; no floating-point money.
 */
import { CATALOGUE as C } from './catalogue.js'

export const RUNS_FOR_SHAPE = { straight: 1, l: 2, u: 3 }
export const JOINTS_FOR_SHAPE = { straight: 0, l: 1, u: 2 }
const POSTCODE = /^([A-Z]{1,2})[0-9][0-9A-Z]?\s*[0-9][A-Z]{2}$/

export function roundDiv(numerator, denominator) {
  return Math.floor((2 * numerator + denominator) / (2 * denominator))
}

export function postcodeArea(postcode) {
  const match = POSTCODE.exec(String(postcode ?? '').trim().toUpperCase())
  return match ? match[1] : null
}

export function deliveryZone(postcode) {
  const area = postcodeArea(postcode)
  if (area === null || C.not_served.includes(area)) return null
  if (C.zone_a.includes(area)) return 'A'
  if (C.zone_c.includes(area)) return 'C'
  return 'B'
}

/** Returns butt into the back run, so they are shortened by its depth. */
export function pieces(design) {
  const a = design.runs[0]
  const out = [{ name: 'A', length: a.length, depth: a.depth }]
  design.runs.slice(1, 3).forEach((run, i) => {
    out.push({ name: 'BC'[i], length: run.length - a.depth, depth: run.depth })
  })
  return out
}

const problem = (code, field, message) => ({ code, field, message })

export function validate(design) {
  const problems = []
  const expected = RUNS_FOR_SHAPE[design.shape]
  if (design.runs.length !== expected) {
    problems.push(problem('wrong_run_count', 'runs', `A ${design.shape} worktop has ${expected} run(s)`))
    return problems
  }
  const cut = pieces(design)
  design.runs.forEach((run, i) => {
    const piece = cut[i]
    if (!(C.min_depth_mm <= run.depth && run.depth <= C.max_depth_mm)) {
      problems.push(problem('depth_out_of_range', `runs.${i}.depth`, `Depth must be ${C.min_depth_mm} to ${C.max_depth_mm} mm`))
    }
    if (piece.length < C.min_piece_mm) {
      problems.push(problem('piece_too_short', `runs.${i}.length`,
        `Piece ${piece.name} would be ${piece.length} mm; the minimum is ${C.min_piece_mm} mm`))
    } else if (piece.length > C.max_piece_mm) {
      problems.push(problem('piece_too_long', `runs.${i}.length`,
        `Piece ${piece.name} is ${piece.length} mm; the longest we can make in one piece is ${C.max_piece_mm} mm`))
    }
  })

  const placed = new Map()
  design.cutouts.forEach((c, i) => {
    const field = `cutouts.${i}`
    if (c.piece >= cut.length) {
      problems.push(problem('cutout_piece_missing', field, 'No such piece'))
      return
    }
    const piece = cut[c.piece]
    const width = C.cutouts[c.kind].width
    const left = c.offset - Math.floor(width / 2)
    const right = left + width
    if (left < C.end_margin_mm || right > piece.length - C.end_margin_mm) {
      problems.push(problem('cutout_too_close_to_end', field, `Keep cut-outs ${C.end_margin_mm} mm from the ends of piece ${piece.name}`))
    }
    if (c.kind !== 'tap' && piece.depth < C.cutout_min_depth_mm) {
      problems.push(problem('cutout_needs_depth', field, `A ${c.kind} needs a worktop at least ${C.cutout_min_depth_mm} mm deep`))
    }
    const others = placed.get(c.piece) ?? []
    if (others.some(([l, r]) => left < r + C.cutout_gap_mm && l < right + C.cutout_gap_mm)) {
      problems.push(problem('cutouts_overlap', field, `Leave ${C.cutout_gap_mm} mm between cut-outs`))
    }
    placed.set(c.piece, [...others, [left, right]])
  })

  const zone = deliveryZone(design.postcode)
  if (postcodeArea(design.postcode) === null) {
    problems.push(problem('postcode_invalid', 'postcode', 'That is not a UK postcode'))
  } else if (zone === null) {
    problems.push(problem('postcode_not_served', 'postcode', 'We cannot deliver to that postcode'))
  } else if (design.fitting && zone !== 'A') {
    problems.push(problem('fitting_not_available', 'fitting', 'Our fitters only cover delivery zone A; choose delivery only'))
  }
  return problems
}

export function widthClass(depth) {
  const widths = Object.keys(C.blanks).map(Number).sort((a, b) => a - b)
  const w = widths.find((x) => depth <= x)
  if (w === undefined) throw new Error(`no blank is ${depth} mm wide`)
  return w
}

const LENGTHS = Object.keys(C.blanks['620']).map(Number).sort((a, b) => a - b)

/** First-fit decreasing onto the longest blank, then shrink each blank to fit. */
export function nest(cut) {
  const needed = Object.fromEntries(cut.map((p) => [p.name, p.length + 2 * C.trim_mm]))
  const order = [...cut].sort((a, b) =>
    widthClass(b.depth) - widthClass(a.depth) || needed[b.name] - needed[a.name] || (a.name < b.name ? -1 : a.name > b.name ? 1 : 0))
  const blanks = []
  const used = (b) => (b.pieces.length ? b.pieces.at(-1).start + b.pieces.at(-1).length + C.trim_mm : 0)
  for (const piece of order) {
    const w = widthClass(piece.depth)
    let target = blanks.find((b) => b.width === w && used(b) + (b.pieces.length ? C.kerf_mm : 0) + needed[piece.name] <= b.length)
    if (!target) {
      target = { width: w, length: LENGTHS.at(-1), pieces: [] }
      blanks.push(target)
    }
    const start = target.pieces.length ? used(target) + C.kerf_mm + C.trim_mm : C.trim_mm
    target.pieces.push({ name: piece.name, start, length: piece.length, depth: piece.depth })
  }
  for (const b of blanks) b.length = LENGTHS.find((l) => l >= used(b))
  const pieceArea = cut.reduce((s, p) => s + p.length * p.depth, 0)
  const blankArea = blanks.reduce((s, b) => s + b.length * b.width, 0)
  return {
    blanks: blanks.map((b) => ({ width: b.width, length: b.length, used: used(b), offcut: b.length - used(b), pieces: b.pieces })),
    waste_permille: blankArea ? 1000 - Math.floor((pieceArea * 1000) / blankArea) : 0,
  }
}

export class DesignInvalid extends Error {
  constructor(problems) {
    super('The workshop cannot make this design as drawn')
    this.problems = problems
  }
}

/** Mirrors pricing.price(); throws DesignInvalid with every problem found. */
export function price(design) {
  const problems = validate(design)
  if (problems.length) throw new DesignInvalid(problems)
  const cut = pieces(design)
  const nesting = nest(cut)
  const timber = C.timbers[design.timber]
  const thickPct = C.thickness_percent[String(design.thickness)]
  const lines = []
  for (const b of nesting.blanks) {
    lines.push({
      code: 'blank',
      label: `${timber.name} blank ${b.length} x ${b.width} x ${design.thickness} mm`,
      quantity: 1,
      pence: roundDiv(C.blanks[String(b.width)][String(b.length)] * timber.percent * thickPct, 10000),
    })
  }
  const joints = JOINTS_FOR_SHAPE[design.shape]
  if (joints) lines.push({ code: 'joint', label: 'Corner joint, bolted and aligned', quantity: joints, pence: joints * C.joint_pence })
  const kinds = [...new Set(design.cutouts.map((c) => c.kind))].sort()
  for (const kind of kinds) {
    const n = design.cutouts.filter((c) => c.kind === kind).length
    lines.push({ code: `cutout:${kind}`, label: C.cutouts[kind].name, quantity: n, pence: n * C.cutouts[kind].pence })
  }
  const frontMm = cut.reduce((s, p) => s + p.length, 0)
  const edge = C.edges[design.edge]
  if (edge.pence_per_m) {
    lines.push({ code: 'edge', label: `${edge.name} edge, ${frontMm} mm`, quantity: frontMm, pence: roundDiv(frontMm * edge.pence_per_m, 1000) })
  }
  const area = cut.reduce((s, p) => s + p.length * p.depth, 0)
  const finish = C.finishes[design.finish]
  if (finish.pence_per_m2) {
    lines.push({ code: 'finish', label: finish.name, quantity: area, pence: roundDiv(area * finish.pence_per_m2, 1000000) })
  }
  const zone = deliveryZone(design.postcode)
  lines.push({ code: 'delivery', label: C.delivery[zone].name, quantity: 1, pence: C.delivery[zone].pence })
  if (design.fitting) {
    lines.push({
      code: 'fitting', label: 'Templating visit and fitting', quantity: cut.length,
      pence: C.fitting_base_pence + C.fitting_per_piece_pence * cut.length,
    })
  }
  const subtotal = lines.reduce((s, l) => s + l.pence, 0)
  const vat = roundDiv(subtotal * C.vat_percent, 100)
  const total = subtotal + vat
  const hours =
    nesting.blanks.length * C.blank_hours_tenths +
    joints * C.joint_hours_tenths +
    design.cutouts.reduce((s, c) => s + C.cutouts[c.kind].hours_tenths, 0) +
    cut.length * C.piece_hours_tenths +
    cut.length * finish.hours_per_piece_tenths
  return {
    pieces: cut,
    nesting,
    lines,
    subtotal_pence: subtotal,
    vat_pence: vat,
    total_pence: total,
    deposit_pence: roundDiv(total * C.deposit_percent, 100),
    area_mm2: area,
    workshop_hours_tenths: hours,
    delivery_zone: zone,
  }
}

/** Price or problems, never throws: what the designer screen renders. */
export function evaluate(design) {
  try {
    return { ok: true, price: price(design), problems: [] }
  } catch (err) {
    if (err instanceof DesignInvalid) return { ok: false, price: null, problems: err.problems }
    throw err
  }
}
