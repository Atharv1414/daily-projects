/** Invented covers, drawn rather than photographed: a horizon, a creek and a title band. */
const PALETTES = {
  samphire: ['#2f5d3a', '#a9c46c', '#f3efe2'],
  mudflat: ['#5a5148', '#c9b99a', '#f6f1e6'],
  lavender: ['#4b3f6b', '#b8a8d6', '#f4f0fa'],
}

export default function BookCover({ title, author, palette = 'samphire', creek = 0 }) {
  const [deep, mid, light] = PALETTES[palette]
  return (
    <svg className="cover" viewBox="0 0 120 180" role="img" aria-label={`Cover of ${title} by ${author}`}>
      <rect width="120" height="180" fill={deep} />
      <rect y="70" width="120" height="110" fill={mid} />
      <path
        d={`M ${10 + creek} 180 C ${40 + creek} 140, ${20 - creek} 120, ${70 + creek} 96 S 110 76, 120 74`}
        fill="none"
        stroke={deep}
        strokeWidth="5"
        strokeLinecap="round"
        opacity="0.8"
      />
      <circle cx={88 - creek} cy="40" r="12" fill={light} opacity="0.9" />
      <rect x="0" y="132" width="120" height="48" fill={light} />
      <text x="10" y="153" fontSize="11" fontWeight="700" fill={deep} fontFamily="Newsreader Variable, serif">
        {title}
      </text>
      <text x="10" y="169" fontSize="8" fill={deep} fontFamily="Public Sans Variable, sans-serif">
        {author}
      </text>
    </svg>
  )
}
