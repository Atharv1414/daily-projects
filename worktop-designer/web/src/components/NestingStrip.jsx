/** The boards we buy, drawn to scale, with your pieces laid out on them and the offcut hatched. */
import { useId } from 'react'
import { percent, mm } from '../lib/format.js'
import { GrainPattern } from './Grain.jsx'

const LONGEST = 4000

export default function NestingStrip({ nesting, timber }) {
  const uid = useId().replace(/:/g, '')
  return (
    <figure className="nesting">
      <figcaption>
        <strong>
          {nesting.blanks.length} board{nesting.blanks.length === 1 ? '' : 's'}
        </strong>{' '}
        · {percent(nesting.waste_permille)} of the timber becomes offcut
      </figcaption>
      <ol className="nesting__boards">
        {nesting.blanks.map((b, i) => (
          <li key={`${b.width}-${b.length}-${i}`} className="nesting__board">
            <span className="nesting__size">
              {mm(b.length)} × {b.width}
            </span>
            <svg viewBox={`0 0 ${LONGEST} ${b.width}`} preserveAspectRatio="xMinYMid meet" role="img"
              aria-label={`Board ${i + 1}, ${b.length} by ${b.width} millimetres: ${b.pieces.map((p) => `piece ${p.name} ${p.length} long`).join(', ')}; offcut ${b.offcut} millimetres`}>
              <defs>
                <GrainPattern id={`n${uid}-${i}`} timber={timber} />
                <pattern id={`x${uid}-${i}`} patternUnits="userSpaceOnUse" width="60" height="60" patternTransform="rotate(45)">
                  <line x1="0" y1="0" x2="0" y2="60" className="hatch" />
                </pattern>
              </defs>
              <rect className="nesting__blank" width={b.length} height={b.width} />
              <rect x={b.used} width={b.length - b.used} height={b.width} fill={`url(#x${uid}-${i})`} />
              {b.pieces.map((p, k) => (
                <g key={p.name} className="nesting__piece" style={{ '--delay': `${(i * 3 + k) * 120}ms` }}>
                  <rect x={p.start} y={(b.width - p.depth) / 2} width={p.length} height={p.depth} fill={`url(#n${uid}-${i})`} />
                  <text x={p.start + p.length / 2} y={b.width / 2} textAnchor="middle" dominantBaseline="middle">
                    {p.name} · {p.length.toLocaleString('en-GB')}
                  </text>
                </g>
              ))}
            </svg>
          </li>
        ))}
      </ol>
    </figure>
  )
}
