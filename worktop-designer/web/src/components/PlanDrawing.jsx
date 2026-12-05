/**
 * Top-down shop drawing of a worktop: grain-filled pieces, cut-outs, joint lines, the
 * front edge, and dimension lines in "pencil blue". Pure SVG, drawn in millimetres.
 */
import { useId } from 'react'
import { CATALOGUE as C } from '../lib/catalogue.js'
import { pieces } from '../lib/engine.js'
import { GrainPattern } from './Grain.jsx'

const CUTOUT_DEPTH = { 'sink-undermount': 440, 'sink-inset': 500, hob: 490, tap: 40 }

/** Where each piece sits on the drawing, in mm. */
export function layout(design) {
  const cut = pieces(design)
  const [a] = design.runs
  const rects = [{ ...cut[0], x: 0, y: 0, w: a.length, h: a.depth, vertical: false }]
  if (design.shape === 'l' && cut[1]) {
    rects.push({ ...cut[1], x: a.length - cut[1].depth, y: a.depth, w: cut[1].depth, h: cut[1].length, vertical: true })
  }
  if (design.shape === 'u') {
    if (cut[1]) rects.push({ ...cut[1], x: 0, y: a.depth, w: cut[1].depth, h: cut[1].length, vertical: true })
    if (cut[2]) rects.push({ ...cut[2], x: a.length - cut[2].depth, y: a.depth, w: cut[2].depth, h: cut[2].length, vertical: true })
  }
  return rects
}

function Dim({ x1, y1, x2, y2, label, offset = 0, vertical = false }) {
  const tick = 60
  const mid = { x: (x1 + x2) / 2, y: (y1 + y2) / 2 }
  return (
    <g className="dim">
      <line x1={x1} y1={y1} x2={x2} y2={y2} />
      {vertical ? (
        <>
          <line x1={x1 - tick} y1={y1} x2={x1 + tick} y2={y1} />
          <line x1={x2 - tick} y1={y2} x2={x2 + tick} y2={y2} />
          <text x={mid.x + offset} y={mid.y} textAnchor="middle" transform={`rotate(-90 ${mid.x + offset} ${mid.y})`}>
            {label}
          </text>
        </>
      ) : (
        <>
          <line x1={x1} y1={y1 - tick} x2={x1} y2={y1 + tick} />
          <line x1={x2} y1={y2 - tick} x2={x2} y2={y2 + tick} />
          <text x={mid.x} y={mid.y + offset} textAnchor="middle">
            {label}
          </text>
        </>
      )}
    </g>
  )
}

export function describe(design) {
  const names = { straight: 'Straight worktop', l: 'L-shaped worktop', u: 'U-shaped worktop' }
  const parts = layout(design).map((p) => `piece ${p.name} ${p.length} by ${p.depth} millimetres`)
  const cuts = design.cutouts.map((c) => `${c.kind} in piece ${'ABC'[c.piece]} at ${c.offset} millimetres`)
  return `${names[design.shape]} in ${C.timbers[design.timber].name}: ${parts.join(', ')}.${cuts.length ? ` Cut-outs: ${cuts.join(', ')}.` : ''}`
}

export default function PlanDrawing({ design, highlight = [], title = 'Plan view' }) {
  const uid = useId().replace(/:/g, '')
  const rects = layout(design)
  const width = design.runs[0].length
  const height = Math.max(...rects.map((r) => r.y + r.h))
  const pad = 560
  const vb = `${-pad} ${-pad} ${width + pad * 2} ${height + pad * 2}`
  const fs = Math.max(110, Math.round((width + pad * 2) / 32))
  return (
    <svg className="plan" viewBox={vb} role="img" aria-labelledby={`t${uid} d${uid}`} style={{ '--dim-font': `${fs}px` }}>
      <title id={`t${uid}`}>{title}</title>
      <desc id={`d${uid}`}>{describe(design)}</desc>
      <defs>
        <GrainPattern id={`h${uid}`} timber={design.timber} />
        <GrainPattern id={`v${uid}`} timber={design.timber} vertical />
      </defs>
      {rects.map((r) => (
        <g key={r.name} className={highlight.includes(r.name) ? 'piece piece--problem' : 'piece'}>
          <rect x={r.x} y={r.y} width={r.w} height={r.h} fill={`url(#${r.vertical ? 'v' : 'h'}${uid})`} />
          {/* near the outer end, where cut-outs are not allowed (150 mm margin) */}
          <text className="piece__label" x={r.vertical ? r.x + r.w / 2 : r.x + Math.min(260, r.w / 2)}
            y={r.vertical ? r.y + r.h - Math.min(260, r.h / 2) : r.y + r.h / 2} textAnchor="middle" dominantBaseline="middle">
            {r.name}
          </text>
        </g>
      ))}
      {/* front edges: where the edge profile is visible */}
      {rects.map((r) =>
        r.vertical ? (
          <line key={`e${r.name}`} className="front" x1={r.x === 0 ? r.x + r.w : r.x} y1={r.y} x2={r.x === 0 ? r.x + r.w : r.x} y2={r.y + r.h} />
        ) : (
          <line key={`e${r.name}`} className="front" x1={r.x} y1={r.y + r.h} x2={r.x + r.w} y2={r.y + r.h} />
        ),
      )}
      {design.cutouts.map((c, i) => {
        const r = rects[c.piece]
        if (!r) return null
        const w = C.cutouts[c.kind]?.width ?? 0
        const d = CUTOUT_DEPTH[c.kind] ?? 300
        const key = `${c.kind}-${c.piece}-${c.offset}-${i}`
        if (c.kind === 'tap') {
          const cx = r.vertical ? r.x + r.w * 0.3 : r.x + c.offset
          const cy = r.vertical ? r.y + c.offset : r.y + r.h * 0.3
          return <circle key={key} className="cutout" cx={cx} cy={cy} r={w / 2 + 6} />
        }
        return r.vertical ? (
          <rect key={key} className={`cutout cutout--${c.kind}`} x={r.x + (r.w - d) / 2} y={r.y + c.offset - w / 2} width={d} height={w} rx="40" />
        ) : (
          <rect key={key} className={`cutout cutout--${c.kind}`} x={r.x + c.offset - w / 2} y={r.y + (r.h - d) / 2} width={w} height={d} rx="40" />
        )
      })}
      <Dim x1={0} y1={-220} x2={width} y2={-220} label={`${width.toLocaleString('en-GB')}`} offset={-60} />
      <Dim x1={-220} y1={0} x2={-220} y2={design.runs[0].depth} label={`${design.runs[0].depth}`} offset={-60} vertical />
      {design.runs.slice(1).map((run, i) => {
        const right = design.shape === 'l' || i === 1
        const x = right ? width + 220 : -400
        return <Dim key={run.length + i} x1={x} y1={0} x2={x} y2={run.length} label={`${run.length.toLocaleString('en-GB')}`} offset={right ? 150 : -60} vertical />
      })}
    </svg>
  )
}
