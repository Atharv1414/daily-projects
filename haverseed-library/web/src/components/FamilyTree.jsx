import { useLayoutEffect, useMemo, useRef } from 'react'
import { longDate } from '../lib/months.js'
import { layoutTree, lineOf } from '../lib/tree.js'
import { setSearchParam, useSearchParam } from '../router.jsx'

const YEAR = 54
const ROW = 34
const LEFT = 34
const TOP = 40

const describe = (b) => {
  if (b.status === 'rejected') return 'crossed, not lent'
  if (b.status === 'quarantine') return 'waiting at the desk'
  return b.packets ? `${b.packets} ${b.packets === 1 ? 'packet' : 'packets'} left` : 'all lent'
}

export default function FamilyTree({ tree, look, name }) {
  const layout = useMemo(() => layoutTree(tree.batches), [tree])
  const newest = tree.batches.filter((b) => b.status === 'shelf' && b.packets > 0).at(-1) ?? tree.batches.at(-1)
  const asked = useSearchParam('batch')
  const chosen = tree.batches.find((b) => b.id === asked) ?? newest
  const line = lineOf(tree.batches, chosen.id)
  const onLine = new Set(line)
  const x = (n) => LEFT + (n.year - layout.firstYear) * YEAR
  const y = (n) => TOP + n.row * ROW
  const width = LEFT * 2 + (layout.lastYear - layout.firstYear) * YEAR
  const height = TOP + layout.rows * ROW
  const years = Array.from({ length: layout.lastYear - layout.firstYear + 1 }, (_, i) => layout.firstYear + i)
  const choose = (id) => setSearchParam('batch', id)

  // On a narrow screen, start at the chosen harvest and not at the founder.
  const scroller = useRef(null)
  const start = useRef(x({ year: Number(chosen.harvested.slice(0, 4)) }))
  useLayoutEffect(() => {
    const box = scroller.current
    box.scrollLeft = start.current - box.clientWidth + 2 * LEFT
  }, [])

  return (
    <section className="tree" aria-labelledby="tree-title">
      <h2 id="tree-title">The {name} family</h2>
      <p>
        {tree.batches.length} harvests from {tree.gardens} gardens, all from one gift in {layout.firstYear}. Filled seeds
        are lines we can still lend. Choose any harvest to follow it back.
      </p>
      {/* Focusable, so the tree can be scrolled with the arrow keys on a narrow screen. */}
      <div ref={scroller} className="tree__scroll" tabIndex={0} role="region" aria-label={`Family tree of ${name}, scrollable`}>
        <svg width={width} height={height} viewBox={`0 0 ${width} ${height}`} role="group" aria-label="Harvests by year">
          {years.map((year) => (
            <g key={year} className="tree__year" aria-hidden="true">
              <line x1={x({ year })} x2={x({ year })} y1={24} y2={height} />
              <text x={x({ year })} y={14} textAnchor="middle">
                {year}
              </text>
            </g>
          ))}
          {layout.links.map(({ from, to }) => {
            const bend = (x(from) + x(to)) / 2
            return (
              <path
                key={to.id}
                d={`M${x(from)} ${y(from)}C${bend} ${y(from)} ${bend} ${y(to)} ${x(to)} ${y(to)}`}
                className={`tree__link ${to.living ? 'is-living' : ''} ${onLine.has(to.id) ? 'is-line' : ''}`}
              />
            )
          })}
          {layout.nodes.map((n) => (
            <g
              key={n.id}
              role="button"
              tabIndex={0}
              aria-pressed={n.id === chosen.id}
              aria-label={`${n.year}, ${n.garden}, ${describe(n)}`}
              className={`tree__node ${n.living ? 'is-living' : ''} ${onLine.has(n.id) ? 'is-line' : ''} ${n.id === chosen.id ? 'is-chosen' : ''}`}
              transform={`translate(${x(n)} ${y(n)})`}
              onClick={() => choose(n.id)}
              onKeyDown={(e) => {
                if (e.key !== 'Enter' && e.key !== ' ') return
                e.preventDefault()
                choose(n.id)
              }}
            >
              <circle r="15" className="tree__hit" />
              {n.status === 'rejected' ? (
                <path d="M-5 -5 5 5M5 -5-5 5" className="tree__cross" />
              ) : (
                <ellipse rx={n.living ? 10 : 6} ry={n.living ? 7.5 : 4.5} style={n.living ? { fill: look.base } : undefined} />
              )}
            </g>
          ))}
        </svg>
      </div>
      <div className="tree__story" aria-live="polite">
        <h3>
          {chosen.garden}, {chosen.harvested.slice(0, 4)}
        </h3>
        <p>
          Batch {chosen.id}, harvested {longDate(chosen.harvested)}: {describe(chosen)}.{' '}
          {chosen.note && <q>{chosen.note}</q>}
        </p>
        <p>
          {line.length === 1
            ? 'This is where it all began.'
            : `Passed on ${line.length - 1} ${line.length === 2 ? 'time' : 'times'} since the first gift:`}
        </p>
        {line.length > 1 && (
          <ol className="tree__line">
            {line
              .map((id) => tree.batches.find((b) => b.id === id))
              .reverse()
              .map((b) => (
                <li key={b.id}>
                  <span>{b.harvested.slice(0, 4)}</span> {b.garden}
                </li>
              ))}
          </ol>
        )}
      </div>
    </section>
  )
}
