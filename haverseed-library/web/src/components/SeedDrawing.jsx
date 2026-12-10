import { useId } from 'react'
import { blob, fuzz, mottle, randomFrom, splashes } from '../lib/seedArt.js'

const BEAN =
  'M16 51C12 29 33 15 54 17c23 2 37 19 33 40-3 18-21 24-31 16-8-6-14-5-20 1-9 7-18-5-20-23Z'
const BROAD = 'M19 42C20 18 47 12 68 20c21 8 24 38 11 55-13 16-39 13-50 0-8-9-11-20-10-33Z'
const SQUASH = 'M50 8C70 18 82 40 79 62 76 82 62 92 50 92S24 82 21 62C18 40 30 18 50 8Z'
const SLIVER = 'M50 8c7 14 9 60 0 84-9-24-7-70 0-84Z'
const CHIP = 'M30 22 62 14 82 42 74 76 42 86 18 58Z'

function Markings({ look, name }) {
  const { pattern, mark } = look
  switch (pattern) {
    case 'mottle':
      return mottle(name).map((d, i) => <path key={i} d={d} fill={mark} />)
    case 'splash':
      return splashes(name).map((d, i) => <path key={i} d={d} fill={mark} />)
    case 'half':
      return <path d={`M0 0H100V44C82 40 74 56 58 50S34 44 20 58L0 62Z`} fill={mark} />
    case 'eye':
      return look.shape === 'broad' ? (
        <path d="M24 34c-4 12-3 22 1 32" stroke={mark} strokeWidth="7" strokeLinecap="round" fill="none" />
      ) : (
        <path d={blob(46, 74, 15, randomFrom(name), 0.7, 9)} fill={mark} />
      )
    case 'wrinkle':
      return (
        <path
          d="M26 40q12-10 20 0t20-4M24 56q10 8 22 0t26 4M34 72q10-8 18 0t14-4M40 28q8 6 18-2"
          stroke={mark}
          strokeWidth="3"
          strokeLinecap="round"
          fill="none"
        />
      )
    default:
      return null
  }
}

/** One seed at [x, y], scaled: small seeds are drawn in threes. */
function Trio({ children }) {
  return (
    <>
      <g transform="translate(6 4) scale(.46) rotate(-14 50 50)">{children}</g>
      <g transform="translate(48 18) scale(.46) rotate(32 50 50)">{children}</g>
      <g transform="translate(20 50) scale(.46) rotate(-58 50 50)">{children}</g>
    </>
  )
}

function Body({ look, name, clip }) {
  const { shape, base, mark } = look
  const shade = <ellipse cx="64" cy="74" rx="46" ry="30" fill="#000" opacity=".08" />
  const shine = <path d="M30 34c6-9 16-12 26-11" stroke="#fff" strokeWidth="5" strokeLinecap="round" opacity=".5" fill="none" />
  if (shape === 'bean' || shape === 'broad' || shape === 'pea') {
    const outline =
      shape === 'pea' ? 'M50 16a34 34 0 1 0 0 68 34 34 0 1 0 0-68Z' : shape === 'bean' ? BEAN : BROAD
    return (
      <>
        <clipPath id={clip}>
          <path d={outline} />
        </clipPath>
        <g clipPath={`url(#${clip})`}>
          <rect width="100" height="100" fill={base} />
          <Markings look={look} name={name} />
          {shade}
          {shine}
        </g>
        {shape === 'bean' && <ellipse cx="46" cy="70" rx="5.5" ry="2.6" fill="#fff" stroke={mark} strokeWidth="1.5" />}
      </>
    )
  }
  if (shape === 'flat') {
    return (
      <>
        <path d={fuzz(name, 29, 35)} stroke={mark} strokeWidth="1.6" strokeLinecap="round" />
        <path d="M50 14c20 2 31 20 29 38-2 20-16 33-30 33S21 70 21 50 32 13 50 14Z" fill={base} />
        <path d="M50 28c12 2 18 12 17 24-2 12-9 20-18 20s-16-9-16-21 6-24 17-23Z" fill="none" stroke={mark} strokeWidth="2.4" />
      </>
    )
  }
  if (shape === 'squash') {
    return (
      <>
        <path d={SQUASH} fill={mark} />
        <path d="M50 17C66 26 74 43 72 61 70 76 60 85 50 85S30 76 28 61C26 43 34 26 50 17Z" fill={base} />
        <path d="M38 40c4-8 9-12 14-14" stroke="#fff" strokeWidth="4" strokeLinecap="round" opacity=".7" fill="none" />
      </>
    )
  }
  if (shape === 'cluster') {
    const random = randomFrom(name)
    return (
      <>
        {[
          [36, 38, 22],
          [63, 36, 20],
          [68, 62, 21],
          [42, 66, 23],
        ].map(([x, y, r]) => (
          <path key={x} d={blob(x, y, r, random, 1, 9)} fill={base} stroke={mark} strokeWidth="3" />
        ))}
        {[
          [38, 40],
          [62, 38],
          [66, 62],
          [44, 64],
        ].map(([x, y]) => (
          <path key={`${x}-${y}`} d={blob(x, y, 7, random)} fill={mark} />
        ))}
      </>
    )
  }
  if (shape === 'sliver') {
    return (
      <Trio>
        <path d={SLIVER} fill={base} transform="translate(-25 0) scale(1.5 1)" />
        <path d="M44 22c-2 20-2 40 0 58M56 22c2 20 2 40 0 58M50 14v74" stroke={mark} strokeWidth="2.4" fill="none" />
      </Trio>
    )
  }
  return (
    <Trio>
      {shape === 'chip' ? (
        <>
          <path d={CHIP} fill={base} stroke={mark} strokeWidth="3" strokeLinejoin="round" />
          <path d="M34 34 58 28 66 44M40 70 34 54" stroke="#fff" strokeWidth="4" opacity=".28" fill="none" />
        </>
      ) : (
        <>
          <circle cx="50" cy="50" r="38" fill={base} />
          <ellipse cx="60" cy="66" rx="30" ry="20" fill={mark} opacity=".45" />
          {shine}
        </>
      )}
    </Trio>
  )
}

/** Decorative: the variety's name is always next to it in text. */
export default function SeedDrawing({ look, name, className = '' }) {
  const clip = useId()
  return (
    <svg className={`seed ${className}`} viewBox="0 0 100 100" aria-hidden="true" focusable="false">
      <Body look={look} name={name} clip={clip} />
    </svg>
  )
}
