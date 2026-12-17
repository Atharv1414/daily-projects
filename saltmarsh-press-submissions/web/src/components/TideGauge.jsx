import { gaugeTicks, tideLevel, wavePath, windowSentence } from '../lib/tide.js'
import CountUp from './bits/CountUp.jsx'

/**
 * The submission window as a tide gauge: the water rises as places are taken. The numbers
 * are written out beside it, so the drawing is decoration for anyone who can't see it.
 */
export default function TideGauge({ window }) {
  const level = tideLevel(window.received, window.cap)
  const ticks = gaugeTicks(window.cap, window.cap > 300 ? 100 : 50)
  return (
    <figure className="gauge" aria-labelledby="gauge-caption">
      <svg className="gauge__art" viewBox="0 0 300 340" aria-hidden="true" focusable="false">
        <defs>
          <clipPath id="gauge-tube">
            <rect x="60" y="10" width="120" height="320" rx="6" />
          </clipPath>
        </defs>
        <rect className="gauge__tube" x="60" y="10" width="120" height="320" rx="6" />
        <g clipPath="url(#gauge-tube)">
          <path className="gauge__water" d={wavePath(level, 120, 320, 5, 2)} transform="translate(60 10)" />
          <path className="gauge__water gauge__water--back" d={wavePath(level, 120, 320, 4, 3)} transform="translate(60 6)" />
        </g>
        {ticks.map((t) => (
          <g key={t.value} transform={`translate(0 ${10 + t.at * 320})`}>
            <line className="gauge__tick" x1="180" x2="196" y1="0" y2="0" />
            <text className="gauge__label" x="202" y="4">
              {t.value}
            </text>
          </g>
        ))}
        <line className="gauge__line" x1="40" x2="190" y1={10 + (1 - level) * 320} y2={10 + (1 - level) * 320} />
      </svg>
      <figcaption id="gauge-caption" className="gauge__caption">
        <span className="gauge__big">
          <CountUp to={window.received} />
        </span>
        <span className="gauge__of">of {window.cap} places taken</span>
        <span className="gauge__note">{windowSentence(window)}</span>
      </figcaption>
    </figure>
  )
}
