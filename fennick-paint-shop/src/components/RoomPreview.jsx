import { underLight } from '../lib/colour.js'

const CEILING = '#f3f1ea'
const FLOOR = '#9b7a55'

/**
 * A simple drawn room, one-point perspective: the paint on three walls, a door and skirting in the trim
 * colour, a window whose sky matches the light, and a lamp when the evening lamps are on. Every surface
 * is passed through the same light model, so the comparison is fair.
 */
export default function RoomPreview({ wall, trim, scene, title }) {
  const evening = scene.time === 'evening'
  const paint = (hex, shade) => underLight(hex, scene, 0.65, shade)
  const sky = evening ? '#1d2742' : underLight('#cfe0f2', scene, 0.2, 1.05)
  return (
    <svg viewBox="0 0 600 380" className="room" role="img" aria-label={title}>
      <polygon points="0,0 600,0 480,60 120,60" fill={paint(CEILING, 0.96)} />
      <rect x="120" y="60" width="360" height="220" fill={paint(wall, 1)} />
      <polygon points="0,0 120,60 120,280 0,380" fill={paint(wall, 0.74)} />
      <polygon points="600,0 480,60 480,280 600,380" fill={paint(wall, 0.86)} />
      <polygon points="0,380 120,280 480,280 600,380" fill={paint(FLOOR, 0.9)} />
      {[160, 200, 240, 300, 360, 420].map((x) => (
        <line key={x} x1={x} y1="280" x2={x + (x - 300) * 0.6} y2="380" stroke="rgb(0 0 0 / 12%)" />
      ))}
      {/* window on the right wall */}
      <polygon points="505,98 565,72 565,262 505,256" fill={sky} />
      <polygon points="505,98 565,72 565,262 505,256" fill="none" stroke={paint(trim, 0.95)} strokeWidth="7" />
      <line x1="535" y1="85" x2="535" y2="259" stroke={paint(trim, 0.95)} strokeWidth="4" />
      {/* door and skirting in the trim colour */}
      <polygon points="38,138 98,168 98,300 38,346" fill={paint(trim, 0.8)} />
      <circle cx="88" cy="238" r="3.5" fill="#b9913f" />
      <rect x="120" y="268" width="360" height="12" fill={paint(trim, 1)} />
      <polygon points="0,366 120,270 120,280 0,380" fill={paint(trim, 0.72)} />
      <polygon points="600,366 480,270 480,280 600,380" fill={paint(trim, 0.84)} />
      {evening && (
        <g>
          <radialGradient id="lamp-glow">
            <stop offset="0" stopColor="#ffd9a0" stopOpacity="0.55" />
            <stop offset="1" stopColor="#ffd9a0" stopOpacity="0" />
          </radialGradient>
          <circle cx="190" cy="215" r="90" fill="url(#lamp-glow)" />
          <rect x="187" y="215" width="6" height="65" fill="#2d2a26" />
          <polygon points="170,190 210,190 202,215 178,215" fill="#efe0a7" />
        </g>
      )}
    </svg>
  )
}
