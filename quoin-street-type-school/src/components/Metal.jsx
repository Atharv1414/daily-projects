import { EM, MEASURE, isSpace, widthOf } from '../lib/type.js'

/* Two views of the same lines. Metal is how the compositor sees them; Print is how the reader does. */

const LEAD = 14
const PITCH = EM + LEAD
const BASELINE = 88

/** Pieces of a line with their distance from the left edge. */
export function place(line) {
  let x = 0
  return line.map((token, i) => {
    const piece = { token, x, width: widthOf(token), key: i }
    x += piece.width
    return piece
  })
}

/** A fixed scatter for spilled type, so that a re-render never moves it again. */
const scatter = (i) => ({ '--dx': `${((i * 73) % 220) - 110}px`, '--dy': `${40 + ((i * 47) % 130)}px`, '--turn': `${((i * 97) % 300) - 150}deg` })

export function Metal({ lines, at = -1, caret = null, pied = null, plain = false, onPick, label, measure = MEASURE }) {
  const height = lines.length * PITCH + LEAD
  // The first line sits nearest the compositor, so in the stick it is at the bottom.
  const row = (i) => (plain ? i : lines.length - 1 - i) * PITCH + LEAD
  return (
    <svg className={`metal${pied === null ? '' : ' metal--pied'}`} viewBox={`0 0 ${measure} ${height}`} role="img" aria-label={label}>
      {lines.map((line, i) => (
        <g key={i} transform={`translate(0 ${row(i)})`} className={i === at ? 'metal__line is-at' : 'metal__line'} onClick={onPick && ((e) => onPick(i, e))}>
          <rect className="metal__bed" width={measure} height={EM} />
          {place(line).map(({ token, x, width, key }) => (
            <g key={key} transform={`translate(${x} 0)`}>
              <g className={pied === i ? 'sort is-pied' : 'sort'} style={pied === i ? scatter(key) : undefined}>
                <rect className={isSpace(token) ? 'sort__space' : 'sort__body'} x="1" y="1" width={Math.max(width - 2, 2)} height={EM - 2} />
                {!isSpace(token) && <text x={width / 2} y={BASELINE} textAnchor="middle" transform={plain ? undefined : `translate(0 ${EM}) scale(1 -1)`}>{token}</text>}
              </g>
            </g>
          ))}
          {i === at && caret !== null && <rect className="metal__caret" x={Math.min(measure - 8, line.slice(0, caret).reduce((s, t) => s + widthOf(t), 0) - 4)} y="-8" width="8" height={EM + 16} />}
        </g>
      ))}
    </svg>
  )
}

/** One sort, large, as it looks lying in the stick. */
export function Sort({ token, label }) {
  const width = widthOf(token)
  return (
    <svg className="metal metal--one" viewBox={`0 0 ${width} ${EM}`} role="img" aria-label={label}>
      <rect className="sort__body" width={width} height={EM} />
      <text x={width / 2} y={BASELINE} textAnchor="middle" transform={`translate(0 ${EM}) scale(1 -1)`}>{token}</text>
    </svg>
  )
}

const STAR = Array.from({ length: 10 }, (_, i) => {
  const r = i % 2 ? 0.42 : 1
  const a = (Math.PI * i) / 5 - Math.PI / 2
  return `${(r * Math.cos(a)).toFixed(4)},${(r * Math.sin(a)).toFixed(4)}`
}).join(' ')

/** What comes off the press. The roughened edge is the ink squeezing out as the type bites the paper. */
export function Print({ lines, ink, second, ornament = 'none', label, id, measure = MEASURE, pad = 200, rise = pad }) {
  const height = lines.length * PITCH + rise * 2
  const width = measure + pad * 2
  const size = height * 0.42
  return (
    <svg className="print" viewBox={`0 0 ${width} ${height}`} role="img" aria-label={label}>
      <filter id={`${id}-bite`} x="-2%" y="-2%" width="104%" height="104%">
        <feTurbulence type="fractalNoise" baseFrequency="0.05" numOctaves="2" seed="4" result="grain" />
        <feDisplacementMap in="SourceGraphic" in2="grain" scale="5" />
      </filter>
      {ornament !== 'none' && (
        <g className="print__second" fill={second} transform={`translate(${width / 2} ${height / 2})`} filter={`url(#${id}-bite)`}>
          {ornament === 'star' && <polygon points={STAR} transform={`scale(${size})`} />}
          {ornament === 'disc' && <circle r={size * 0.92} />}
          {ornament === 'ampersand' && <text textAnchor="middle" y={size * 0.72} fontSize={size * 2}>&amp;</text>}
        </g>
      )}
      <g className="print__type" fill={ink} filter={`url(#${id}-bite)`} transform={`translate(${pad} ${rise})`}>
        {lines.map((line, i) => (
          <g key={i} transform={`translate(0 ${i * PITCH + BASELINE + LEAD / 2})`}>
            {place(line).filter((p) => !isSpace(p.token)).map(({ token, x, width: w, key }) => <text key={key} x={x + w / 2} textAnchor="middle">{token}</text>)}
          </g>
        ))}
      </g>
    </svg>
  )
}
