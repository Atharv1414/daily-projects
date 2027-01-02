/** Vehicles seen from above, drawn to their real length. The bonnet points left, into the ship. */
const WIDTH = { motorbike: 80, lorry: 250, caravan: 220 }

function Glass({ x, w, h, inset = 22 }) {
  return <rect className="veh__glass" x={x} y={inset} width={w} height={h - inset * 2} rx="10" />
}

function Body({ type, length: l, h }) {
  if (type === 'motorbike') {
    return (
      <>
        <rect x="0" y={h / 2 - 16} width={l} height="32" rx="16" />
        <rect x={l * 0.22} y="0" width="18" height={h} rx="9" />
        <rect className="veh__glass" x={l * 0.45} y={h / 2 - 20} width={l * 0.3} height="40" rx="14" />
      </>
    )
  }
  if (type === 'lorry') {
    return (
      <>
        <rect x="0" y="8" width="215" height={h - 16} rx="24" />
        <Glass x={34} w={46} h={h} inset={28} />
        <rect x="235" y="0" width={l - 235} height={h} rx="8" />
        <path className="veh__line" d={`M255 20H${l - 20}M255 ${h - 20}H${l - 20}`} />
      </>
    )
  }
  if (type === 'caravan') {
    const car = Math.min(450, l * 0.42)
    return (
      <>
        <rect x="0" y="18" width={car} height={h - 36} rx="40" />
        <Glass x={car * 0.24} w={60} h={h} inset={42} />
        <Glass x={car * 0.8} w={36} h={h} inset={42} />
        <path className="veh__line" d={`M${car} ${h / 2}H${car + 90}`} />
        <rect x={car + 80} y="0" width={l - car - 80} height={h} rx="26" />
        <rect className="veh__glass" x={car + 80 + (l - car - 80) * 0.4} y={h / 2 - 32} width="64" height="64" rx="8" />
      </>
    )
  }
  const boxy = type === 'van' || type === 'camper'
  return (
    <>
      <rect x="0" y="0" width={l} height={h} rx={boxy ? 26 : 46} />
      <Glass x={boxy ? 70 : l * 0.25} w={boxy ? 50 : 66} h={h} />
      {!boxy && <Glass x={l * 0.8} w={40} h={h} />}
      {type === 'roofbox' && <rect className="veh__box" x={l * 0.42} y={h * 0.28} width={l * 0.34} height={h * 0.44} rx="18" />}
      {type === 'camper' && <rect className="veh__glass" x={l * 0.5} y={h / 2 - 36} width="90" height="72" rx="8" />}
    </>
  )
}

export function Vehicle({ type, length, lane = 260 }) {
  const h = WIDTH[type] ?? 185
  return (
    <g className="veh" transform={`translate(0 ${(lane - h) / 2})`}>
      <Body type={type} length={length} h={h} />
    </g>
  )
}
