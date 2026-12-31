import { useMemo, useState } from 'react'

import ScheduleGraph from '../components/ScheduleGraph.jsx'
import SegmentTable from '../components/SegmentTable.jsx'
import CountUp from '../components/bits/CountUp.jsx'
import { cones, evaluate, suggestedProgramme, temperatureForCone } from '../lib/firing.js'

export default function Planner({ programme, cone, onChange }) {
  const [glazeFiring, setGlazeFiring] = useState(true)
  const segments = programme ?? suggestedProgramme(cone)
  const assessment = useMemo(() => evaluate(segments, { glazeFiring }), [segments, glazeFiring])
  const [copied, setCopied] = useState(false)

  const setSegments = (next) => {
    setCopied(false)
    onChange({ programme: next, cone })
  }

  const share = async () => {
    try {
      await navigator.clipboard.writeText(window.location.href)
      setCopied(true)
    } catch {
      setCopied(false)
    }
  }

  return (
    <div className="wrap">
      <h1>Firing planner</h1>
      <p className="lede">
        Write the programme as the controller takes it. The graph and the verdict update as you
        type, and the whole programme lives in the address bar, so you can send it to a tutor.
      </p>

      <div className="planner">
        <div className="planner__graph">
          <ScheduleGraph assessment={assessment} coneTarget={cone} />
        </div>

        <div>
          <ul className="verdict" aria-label="What this programme does">
            <li>
              <div>
                {assessment.ok && assessment.coneReached ? `Cone ${assessment.coneReached}` : '—'}
              </div>
              <span>cone earned</span>
            </li>
            <li>
              <div>
                {assessment.ok ? <CountUp to={assessment.coneEquivalent} decimals={2} /> : '—'}
              </div>
              <span>on the cone scale</span>
            </li>
            <li>
              <div>{assessment.ok ? <CountUp to={assessment.totalHours} decimals={1} suffix=" h" /> : '—'}</div>
              <span>start to peak</span>
            </li>
            <li>
              <div>{assessment.ok ? `${assessment.peakC} °C` : '—'}</div>
              <span>peak</span>
            </li>
          </ul>

          <ul className="notices">
            {!assessment.ok && <li className="is-error">{assessment.error}</li>}
            {assessment.ok &&
              assessment.warnings.map((warning) => (
                <li key={warning.code}>
                  {warning.segment ? <strong>Step {warning.segment}: </strong> : null}
                  {warning.message}
                </li>
              ))}
            {assessment.ok && assessment.warnings.length === 0 && (
              <li style={{ borderLeftColor: 'var(--celadon)' }}>
                Nothing to worry about in this programme.
                {assessment.coneReached
                  ? ` At ${segments[segments.length - 1].rate} °C/h, cone ${assessment.coneReached} needs ${temperatureForCone(assessment.coneReached, segments[segments.length - 1].rate)} °C and you are ${assessment.coneMarginC >= 0 ? `${assessment.coneMarginC} °C above it` : `${Math.abs(assessment.coneMarginC)} °C below, earning it on time instead`}.`
                  : ''}
              </li>
            )}
          </ul>

          <SegmentTable
            segments={segments}
            onChange={setSegments}
            onRemove={(index) => setSegments(segments.filter((_, i) => i !== index))}
            onAdd={() =>
              setSegments([
                ...segments,
                {
                  to: Math.min(1280, segments[segments.length - 1].to + 60),
                  rate: 60,
                  hold: 10,
                },
              ])
            }
          />

          <div className="panel panel--sunk" style={{ marginTop: '1.5rem' }}>
            <label className="field" htmlFor="cone-target">
              <span>Cone you are aiming at</span>
              <select
                id="cone-target"
                value={cone}
                onChange={(event) => onChange({ programme: null, cone: event.target.value })}
              >
                {cones.map((entry) => (
                  <option key={entry.cone} value={entry.cone}>
                    Cone {entry.cone} — {entry.use} ({entry.temperature_c} °C)
                  </option>
                ))}
              </select>
            </label>
            <label className="field" htmlFor="glaze-firing">
              <span>
                Glaze firing
                <span className="field__hint"> — checks that the top is held long enough</span>
              </span>
              <input
                id="glaze-firing"
                type="checkbox"
                checked={glazeFiring}
                style={{ width: 'auto' }}
                onChange={(event) => setGlazeFiring(event.target.checked)}
              />
            </label>
            <div className="button-row">
              <button
                type="button"
                className="button button--quiet"
                onClick={() => onChange({ programme: suggestedProgramme(cone), cone })}
              >
                Use the studio programme
              </button>
              <button type="button" className="button button--quiet" onClick={share}>
                {copied ? 'Link copied' : 'Copy a link to this firing'}
              </button>
            </div>
          </div>
        </div>
      </div>
    </div>
  )
}
