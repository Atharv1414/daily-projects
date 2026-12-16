import { useEffect, useRef, useState } from 'react'
import { LIMITS, mirror, paint, resize } from '../lib/motifs.js'
import { shade } from '../lib/yarn.js'

const MOVES = { ArrowUp: [0, -1], ArrowDown: [0, 1], ArrowLeft: [-1, 0], ArrowRight: [1, 0] }

/**
 * Draw a motif stitch by stitch. Drag to paint, or use the arrow keys and Space.
 * `onChange(rows, merge)`: merge is true while a drag is under way, so undo takes back the whole stroke.
 */
export default function ChartEditor({ rows, band, onChange }) {
  const grid = useRef(null)
  const stroke = useRef(null)
  const [cursor, setCursor] = useState([0, 0])
  const width = rows[0].length
  const height = rows.length
  const at = [Math.min(cursor[0], width - 1), Math.min(cursor[1], height - 1)]

  useEffect(() => {
    const stop = () => { stroke.current = null }
    window.addEventListener('pointerup', stop)
    window.addEventListener('pointercancel', stop)
    return () => {
      window.removeEventListener('pointerup', stop)
      window.removeEventListener('pointercancel', stop)
    }
  }, [])

  const cellAt = (target) => {
    const cell = target?.closest?.('[data-x]')
    return cell && grid.current.contains(cell) ? [Number(cell.dataset.x), Number(cell.dataset.y)] : null
  }
  const down = (event) => {
    const cell = cellAt(event.target)
    if (!cell || event.button !== 0) return
    const on = rows[cell[1]][cell[0]] !== '#'
    stroke.current = { on }
    setCursor(cell)
    onChange(paint(rows, cell[0], cell[1], on), false)
  }
  const move = (event) => {
    if (!stroke.current) return
    // A touch keeps sending events to the cell it started on, so look up what is under the finger.
    const cell = cellAt(document.elementFromPoint(event.clientX, event.clientY))
    if (cell && (rows[cell[1]][cell[0]] === '#') !== stroke.current.on) {
      onChange(paint(rows, cell[0], cell[1], stroke.current.on), true)
    }
  }
  const key = (event) => {
    if (MOVES[event.key]) {
      event.preventDefault()
      const [dx, dy] = MOVES[event.key]
      const next = [Math.min(width - 1, Math.max(0, at[0] + dx)), Math.min(height - 1, Math.max(0, at[1] + dy))]
      setCursor(next)
      grid.current.querySelector(`[data-x="${next[0]}"][data-y="${next[1]}"]`).focus()
    } else if (event.key === ' ' || event.key === 'Enter') {
      event.preventDefault()
      onChange(paint(rows, at[0], at[1], rows[at[1]][at[0]] !== '#'), false)
    }
  }
  const stepper = (label, value, low, high, change) => (
    <div className="stepper">
      <span id={`${label}-label`}>{label}</span>
      <button type="button" aria-label={`Fewer ${label.toLowerCase()}`} disabled={value <= low} onClick={() => change(value - 1)}>−</button>
      <output aria-labelledby={`${label}-label`}>{value}</output>
      <button type="button" aria-label={`More ${label.toLowerCase()}`} disabled={value >= high} onClick={() => change(value + 1)}>+</button>
    </div>
  )

  return (
    <div className="chart-editor">
      <p className="hint" id="chart-help">Drag to draw. On a keyboard, move with the arrow keys and press Space to change a stitch. The top row is nearest the neck.</p>
      <div
        ref={grid} className="chart-editor__grid" role="grid" aria-label="Motif chart" aria-describedby="chart-help"
        style={{ '--across': width, '--ground': shade(band.ground).hex, '--ink': shade(band.colour).hex }}
        onPointerDown={down} onPointerMove={move} onKeyDown={key}
      >
        {rows.map((row, y) => (
          <div role="row" key={y} className="chart-editor__row">
            {[...row].map((c, x) => (
              <div
                key={x} role="gridcell" data-x={x} data-y={y} className={c === '#' ? 'is-on' : undefined}
                tabIndex={x === at[0] && y === at[1] ? 0 : -1} onFocus={() => setCursor([x, y])}
                aria-label={`Round ${height - y}, stitch ${x + 1}, ${c === '#' ? 'pattern' : 'ground'}`}
              />
            ))}
          </div>
        ))}
      </div>
      <div className="chart-editor__tools">
        {stepper('Stitches', width, LIMITS.minWidth, LIMITS.maxWidth, (n) => onChange(resize(rows, n, height), false))}
        {stepper('Rounds', height, LIMITS.minHeight, LIMITS.maxHeight, (n) => onChange(resize(rows, width, n), false))}
        <button type="button" className="button button--quiet" onClick={() => onChange(mirror(rows), false)}>Mirror left to right</button>
        <button type="button" className="button button--quiet" onClick={() => onChange(rows.map((r) => '.'.repeat(r.length)), false)}>Clear</button>
      </div>
    </div>
  )
}
