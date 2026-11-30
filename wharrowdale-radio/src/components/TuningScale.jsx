import { useEffect, useMemo, useRef, useState } from 'react'
import { toneOf } from '../data/station.js'
import { onAirAt } from '../lib/schedule.js'
import { usePrefersReducedMotion } from '../lib/hooks.js'
import { DAYS, DAY_NAMES, MINUTES_PER_DAY, MINUTES_PER_WEEK, describeWeekMinute, wrapWeek } from '../lib/time.js'

const PX_PER_HOUR = 56
const HEIGHT = 132
const WEEK_PX = (MINUTES_PER_WEEK / 60) * PX_PER_HOUR
const STEP = 15

/**
 * The tuner: a long scale of the whole week slides behind a fixed needle, like the glass dial of an old wireless.
 * It is a slider for assistive technology; arrows move 15 minutes, Page Up/Down an hour, Home/End a day.
 */
export default function TuningScale({ week, value, onChange }) {
  const frame = useRef(null)
  const drag = useRef(null)
  const [width, setWidth] = useState(640)
  const reduced = usePrefersReducedMotion()
  const current = onAirAt(week, value)

  useEffect(() => {
    const node = frame.current
    if (!node) return undefined
    const update = () => node.clientWidth && setWidth(node.clientWidth)
    update()
    if (typeof ResizeObserver === 'undefined') return undefined
    const observer = new ResizeObserver(update)
    observer.observe(node)
    return () => observer.disconnect()
  }, [])

  const set = (minute) => onChange(wrapWeek(Math.round(minute / 5) * 5))

  const onKeyDown = (event) => {
    const moves = {
      ArrowRight: STEP,
      ArrowUp: STEP,
      ArrowLeft: -STEP,
      ArrowDown: -STEP,
      PageUp: 60,
      PageDown: -60,
      End: MINUTES_PER_DAY,
      Home: -MINUTES_PER_DAY,
    }
    if (!(event.key in moves)) return
    event.preventDefault()
    onChange(wrapWeek(value + moves[event.key]))
  }

  const onPointerDown = (event) => {
    event.currentTarget.setPointerCapture?.(event.pointerId)
    drag.current = { x: event.clientX, value, moved: false }
  }
  const onPointerMove = (event) => {
    if (!drag.current) return
    const dx = event.clientX - drag.current.x
    if (Math.abs(dx) > 3) drag.current.moved = true
    if (drag.current.moved) set(drag.current.value - (dx / PX_PER_HOUR) * 60)
  }
  const onPointerUp = (event) => {
    if (drag.current && !drag.current.moved && frame.current) {
      const box = frame.current.getBoundingClientRect()
      set(value + ((event.clientX - box.left - box.width / 2) / PX_PER_HOUR) * 60)
    }
    drag.current = null
  }

  // The scale is drawn three times side by side so the ends wrap smoothly from Sunday night into Monday.
  const offset = width / 2 - (value / 60) * PX_PER_HOUR - WEEK_PX
  const ticks = useMemo(() => Array.from({ length: (MINUTES_PER_WEEK / 60) * 3 }, (_, i) => i), [])
  const blocks = useMemo(() => [0, 1, 2].flatMap((copy) => week.map((b) => ({ b, copy }))), [week])

  return (
    <div className="tuner">
      <div
        ref={frame}
        className="tuner__glass"
        role="slider"
        tabIndex={0}
        aria-label="Tune through the week"
        aria-valuemin={0}
        aria-valuemax={MINUTES_PER_WEEK - 1}
        aria-valuenow={value}
        aria-valuetext={`${describeWeekMinute(value)}, ${current?.show.name ?? 'off air'}`}
        onKeyDown={onKeyDown}
        onPointerDown={onPointerDown}
        onPointerMove={onPointerMove}
        onPointerUp={onPointerUp}
        onPointerCancel={() => (drag.current = null)}
      >
        <svg
          className={reduced ? 'tuner__scale' : 'tuner__scale tuner__scale--animated'}
          width={WEEK_PX * 3}
          height={HEIGHT}
          style={{ transform: `translateX(${offset}px)` }}
          aria-hidden="true"
        >
          {blocks.map(({ b, copy }) => {
            const x = copy * WEEK_PX + (b.start / 60) * PX_PER_HOUR
            const w = ((b.end - b.start) / 60) * PX_PER_HOUR
            return (
              <g key={`${copy}-${b.day}-${b.start}`} className={`tuner__block tone--${toneOf(b.show)}`}>
                <rect x={x + 1} y={70} width={w - 2} height={34} rx={3} />
                {w > 90 && (
                  <text x={x + 8} y={92}>
                    {b.show.name.length * 7.2 > w - 12 ? `${b.show.name.slice(0, Math.floor((w - 20) / 7.2))}…` : b.show.name}
                  </text>
                )}
              </g>
            )
          })}
          {ticks.map((i) => {
            const x = i * PX_PER_HOUR
            const hour = i % 24
            const dayStart = hour === 0
            return (
              <g key={i} className={dayStart ? 'tuner__tick tuner__tick--day' : 'tuner__tick'}>
                <line x1={x} x2={x} y1={dayStart ? 8 : hour % 3 === 0 ? 40 : 50} y2={62} />
                {dayStart && (
                  <text className="tuner__day" x={x + 6} y={24}>
                    {DAY_NAMES[DAYS[Math.floor(i / 24) % 7]]}
                  </text>
                )}
                {!dayStart && hour % 3 === 0 && (
                  <text className="tuner__hour" x={x + 4} y={36}>
                    {String(hour).padStart(2, '0')}
                  </text>
                )}
              </g>
            )
          })}
        </svg>
        <div className="tuner__needle" aria-hidden="true" />
      </div>
      <p className="tuner__help">
        Drag the scale, click a show, or focus it and use the arrow keys (15 minutes), Page Up and Down (an hour) or Home and End (a day).
      </p>
    </div>
  )
}
