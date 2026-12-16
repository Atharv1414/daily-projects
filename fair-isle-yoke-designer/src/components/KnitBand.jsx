import { useId } from 'react'
import { resolveMotif } from '../lib/motifs.js'
import { shade } from '../lib/yarn.js'

const W = 8
const H = 7

/** A strip of real knitting, repeated across the page. Decoration only. */
export default function KnitBand({ motif, ground, colour, className = '' }) {
  const id = useId()
  const { rows, width, height } = resolveMotif(motif)
  const v = (x, y) => `M${x * W + 1.6} ${y * H + 0.6}l2.4 ${H}l2.4 -${H}`
  const path = (wanted) => rows.flatMap((row, y) => [...row].map((c, x) => (c === wanted ? v(x, y) : ''))).join('')
  return (
    <svg className={`knit-band ${className}`} height={(height + 2) * H} width="100%" aria-hidden="true" focusable="false">
      <defs>
        <pattern id={id} width={width * W} height={(height + 2) * H} patternUnits="userSpaceOnUse">
          <rect width="100%" height="100%" fill={shade(ground).hex} />
          <rect width="100%" height="100%" fill="#000" opacity="0.25" />
          <g transform={`translate(0 ${H})`} fill="none" strokeWidth="3.1" strokeLinecap="round">
            <path stroke={shade(ground).hex} d={path('.') + Array.from({ length: width }, (_, x) => v(x, -1) + v(x, height)).join('')} />
            <path stroke={shade(colour).hex} d={path('#')} />
          </g>
        </pattern>
      </defs>
      <rect width="100%" height="100%" fill={`url(#${id})`} />
    </svg>
  )
}
