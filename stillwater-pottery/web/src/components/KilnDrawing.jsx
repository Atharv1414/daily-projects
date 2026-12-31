// A section through Walter, the front-loading kiln: shelves, props, the work on them
// and a cone pack by the spyhole. Drawn, not photographed, and labelled for screen
// readers as one picture.

export default function KilnDrawing() {
  const shelves = [0, 1, 2]
  return (
    <svg
      viewBox="0 0 420 320"
      role="img"
      aria-label="A cut-away drawing of a front-loading electric kiln: three shelves on props, bowls and a jug on the shelves, element grooves down both walls, and a pack of three cones by the spyhole, the first one bent over."
    >
      <rect x="18" y="14" width="384" height="292" rx="6" fill="var(--panel-sunk)" stroke="var(--line-strong)" />
      <rect x="40" y="34" width="340" height="252" rx="3" fill="var(--panel)" stroke="var(--line)" />

      {[0, 1, 2, 3, 4, 5, 6].map((row) => (
        <g key={row}>
          <path
            d={`M44,${48 + row * 34} q10,8 20,0 q10,-8 20,0`}
            fill="none"
            stroke="var(--ember)"
            strokeWidth="2"
            opacity="0.75"
          />
          <path
            d={`M336,${48 + row * 34} q10,8 20,0 q10,-8 20,0`}
            fill="none"
            stroke="var(--ember)"
            strokeWidth="2"
            opacity="0.75"
          />
        </g>
      ))}

      {shelves.map((shelf) => {
        const base = 252 - shelf * 72
        return (
          <g key={shelf}>
            <rect x="96" y={base} width="228" height="7" fill="var(--line-strong)" />
            <rect x="104" y={base + 7} width="8" height="18" fill="var(--line-strong)" />
            <rect x="308" y={base + 7} width="8" height="18" fill="var(--line-strong)" />
            <path
              d={`M128,${base} q4,-34 34,-34 q30,0 34,34 z`}
              fill="var(--celadon)"
              opacity={0.55 + shelf * 0.12}
              stroke="var(--kiln)"
            />
            <path
              d={`M214,${base} l6,-26 h34 l6,26 z`}
              fill="var(--kiln)"
              opacity={0.35 + shelf * 0.14}
              stroke="var(--kiln)"
            />
            <circle cx="288" cy={base - 11} r="11" fill="var(--panel-sunk)" stroke="var(--kiln)" />
          </g>
        )
      })}

      <circle cx="366" cy="150" r="13" fill="var(--paper)" stroke="var(--line-strong)" />
      <text x="366" y="176" fontSize="9" fill="var(--ink-soft)" textAnchor="middle">
        spyhole
      </text>

      <g transform="translate(330 232)">
        <path d="M0,0 l7,-30 l7,30 z" fill="var(--ink-soft)" transform="rotate(-62 7 0)" />
        <path d="M16,0 l7,-32 l7,32 z" fill="var(--ink-soft)" transform="rotate(-18 23 0)" />
        <path d="M32,0 l7,-34 l7,34 z" fill="var(--ink-soft)" />
        <rect x="-4" y="0" width="52" height="5" fill="var(--line-strong)" />
      </g>
      <text x="356" y="258" fontSize="9" fill="var(--ink-soft)" textAnchor="middle">
        cone pack
      </text>
    </svg>
  )
}
