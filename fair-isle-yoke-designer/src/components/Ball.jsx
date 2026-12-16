import { darken } from '../lib/draw.js'

/** A ball of wool, wound by hand. */
export default function Ball({ hex }) {
  const line = darken(hex, 0.3)
  return (
    <svg className="ball" viewBox="0 0 100 100" aria-hidden="true">
      <path d="M62 88c14 8 24 2 36 6" fill="none" stroke={hex} strokeWidth="4" strokeLinecap="round" />
      <circle cx="48" cy="49" r="42" fill={hex} />
      <g fill="none" stroke={line} strokeWidth="1.6">
        {[0, 1, 2, 3, 4, 5].map((i) => <ellipse key={i} cx="48" cy="49" rx="41" ry={7 + i * 6.4} transform="rotate(-32 48 49)" />)}
        {[0, 1, 2, 3].map((i) => <path key={`b${i}`} d={`M${20 + i * 7} ${82 - i * 2}C${8 + i * 10} 52 ${26 + i * 10} 22 ${56 + i * 7} ${9 + i * 3}`} />)}
      </g>
    </svg>
  )
}
