import { weirState } from '../lib/hydro.js'

const fmt = (n, d = 2) => n.toLocaleString('en-GB', { minimumFractionDigits: d, maximumFractionDigits: d })

/**
 * Side view of Hebble Weir drawn from the live numbers: the pool above the weir rises with the flow, the sheet
 * of water over the crest thickens with the spill, and the screw's flights turn at its real speed (one flight
 * pitch per revolution of a three-start screw). Under reduced motion the flights stand still.
 */
export default function WeirScene({ flow, caption, compact = false }) {
  const s = weirState(flow)
  const pool = 150 - Math.min(40, 6 + Math.log1p(s.flow) * 12) // upstream surface y
  const tail = 268 - Math.min(26, Math.log1p(Math.max(0, s.flow - 3)) * 11) // downstream surface y
  const sheet = s.spill <= 0.01 ? 0 : Math.min(26, 3 + Math.sqrt(s.spill) * 6)
  const secondsPerPitch = s.rpm > 0 ? 60 / s.rpm / 3 : 0
  const label = `Hebble Weir at ${fmt(s.flow)} cubic metres per second: ${fmt(s.screw)} through the screw, ${fmt(s.spill)} over the weir, ${fmt(s.fish)} down the fish pass, generating ${fmt(s.kw, 1)} kilowatts.`

  return (
    <figure className={`weir ${compact ? 'weir--compact' : ''}`}>
      <svg viewBox="0 0 640 360" role="img" aria-label={label} className="weir__svg">
        <defs>
          <linearGradient id="weir-water" x1="0" y1="0" x2="0" y2="1">
            <stop offset="0" className="weir__water-top" />
            <stop offset="1" className="weir__water-deep" />
          </linearGradient>
          <clipPath id="weir-screw-clip">
            <rect x="0" y="-22" width="380" height="44" rx="22" />
          </clipPath>
        </defs>

        {/* far bank and moor */}
        <path className="weir__moor" d="M0 96 C90 70 170 88 250 74 S420 46 520 66 640 58 640 58 V160 H0 Z" />
        <path className="weir__bank" d="M0 128 C120 112 220 124 330 118 S520 104 640 112 V320 H0 Z" />

        {/* water: upstream pool, spill sheet, downstream channel */}
        <path className="weir__water" fill="url(#weir-water)" d={`M0 ${pool} H346 V300 H0 Z`} />
        <path className="weir__water" fill="url(#weir-water)" d={`M360 ${tail} H640 V320 H360 Z`} />
        {sheet > 0 && (
          <path className="weir__sheet" d={`M344 ${pool} C ${372 + sheet} ${pool}, ${380 + sheet} ${tail - 40}, ${392 + sheet * 1.4} ${tail} L ${392} ${tail} C 374 ${tail - 46}, 364 ${pool + sheet}, 344 ${pool + sheet} Z`} />
        )}

        {/* weir and bed */}
        <path className="weir__stone" d="M330 152 H352 L408 300 H330 Z" />
        <path className="weir__bed" d="M0 300 H330 L408 300 L420 320 H640 V360 H0 Z" />

        {/* fish pass: pools stepping down behind the weir */}
        <g className="weir__fishpass" aria-hidden="true">
          {[0, 1, 2, 3, 4].map((i) => (
            <rect key={i} x={470 + i * 30} y={170 + i * 18} width="28" height="12" rx="2" />
          ))}
          <text x="626" y="160" textAnchor="end" className="weir__tag">Fish pass {fmt(s.fish)}</text>
        </g>

        {/* the screw in its trough, in front of the weir */}
        <g transform="translate(70 128) rotate(22)">
          <rect className="weir__trough" x="-6" y="-28" width="392" height="56" rx="26" />
          <g clipPath="url(#weir-screw-clip)">
            <rect className="weir__screw" x="0" y="-22" width="380" height="44" />
            <g
              className={`weir__flights ${s.rpm > 0 ? 'weir__flights--turning' : ''}`}
              style={{ '--pitch-seconds': `${secondsPerPitch.toFixed(3)}s` }}
            >
              {Array.from({ length: 22 }, (_, i) => (
                <path key={i} d={`M${i * 20 - 30} 22 L${i * 20 - 10} -22`} />
              ))}
            </g>
          </g>
          <rect className="weir__shaft" x="-14" y="-4" width="408" height="8" rx="4" />
        </g>

        {/* powerhouse at the foot of the screw */}
        <g transform="translate(398 258)">
          <rect className="weir__house" x="0" y="-62" width="78" height="62" rx="3" />
          <path className="weir__roof" d="M-6 -62 L39 -86 L84 -62 Z" />
          <text className="weir__kw" x="39" y="-28" textAnchor="middle">{fmt(s.kw, 1)}</text>
          <text className="weir__unit" x="39" y="-12" textAnchor="middle">kW</text>
        </g>

        <text x="16" y={pool - 10} className="weir__tag">River {fmt(s.flow)} m³/s</text>
        <text x="178" y="232" className="weir__tag weir__tag--on-screw">Screw {fmt(s.screw)}</text>
        {sheet > 0 && <text x="236" y={pool - 10} className="weir__tag">Over the weir {fmt(s.spill)}</text>}
        {!compact && <text x="16" y="346" className="weir__tag weir__tag--bed">Head {fmt(s.head, 2)} m · {Math.round(s.rpm)} rpm · {Math.round(s.efficiency * 100)}% water-to-wire</text>}
      </svg>
      {caption && <figcaption className="weir__caption">{caption}</figcaption>}
    </figure>
  )
}
