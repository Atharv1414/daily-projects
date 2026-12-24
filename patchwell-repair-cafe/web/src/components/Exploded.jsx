import { SIZE, drawings } from '../drawings/index.jsx'

/**
 * A drawing pulled apart by `open` (0 to 1). Clicking a part picks it, but that is a shortcut for
 * the mouse: the list of parts beside the drawing does the same job for everybody, so the drawing
 * itself is hidden from assistive technology.
 */
export default function Exploded({ item, open, picked, numbers, onPick, quick = false }) {
  const { axis, parts } = drawings[item]
  return (
    <svg
      className={`exploded${quick ? ' exploded--quick' : ''}${picked ? ' has-picked' : ''}`}
      viewBox={`0 0 ${SIZE.width} ${SIZE.height}`}
      aria-hidden="true"
      focusable="false"
    >
      <g className="exploded__axis" style={{ opacity: Math.min(1, open * 1.6) }}>
        {axis.map((line) => (
          <line key={line.join()} x1={line[0]} y1={line[1]} x2={line[2]} y2={line[3]} />
        ))}
      </g>
      {parts.map((part, index) => {
        const [x, y] = part.by.map((d) => d * open)
        const pick = part.id && onPick ? () => onPick(part.id) : undefined
        return (
          <g
            key={part.id ?? index}
            className={`part${part.id === picked && part.id ? ' is-picked' : ''}${pick ? ' part--live' : ''}`}
            data-part={part.id ?? undefined}
            onClick={pick}
          >
            {part.mirror && (
              <g style={{ transform: `translate(${SIZE.width - x}px, ${y}px) scale(-1, 1)` }}>{part.shape}</g>
            )}
            <g style={{ transform: `translate(${x}px, ${y}px)` }}>{part.shape}</g>
          </g>
        )
      })}
      {numbers &&
        parts
          .filter((part) => part.id)
          .map((part) => (
            <g
              key={part.id}
              className={`pin${part.id === picked ? ' is-picked' : ''}`}
              style={{
                transform: `translate(${part.pin[0] + part.by[0] * open}px, ${part.pin[1] + part.by[1] * open}px)`,
                opacity: part.id === picked ? 1 : Math.max(0, Math.min(1, (open - 0.25) * 4)),
              }}
              onClick={onPick ? () => onPick(part.id) : undefined}
            >
              <circle r="15" />
              <text dy="0.36em">{numbers[part.id]}</text>
            </g>
          ))}
    </svg>
  )
}
