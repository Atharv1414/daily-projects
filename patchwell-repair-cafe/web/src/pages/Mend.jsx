import { useState } from 'react'
import { useApi } from '../api.js'
import PullSlider from '../components/bits/PullSlider.jsx'
import Exploded from '../components/Exploded.jsx'
import Odds from '../components/Odds.jsx'
import Status from '../components/Status.jsx'
import { Link, navigate, useSearchParam } from '../router.jsx'

const lower = (text) => text[0].toLowerCase() + text.slice(1)

export default function Mend() {
  const { data, error, reload } = useApi('/items')
  const itemId = useSearchParam('item')
  const partId = useSearchParam('part')
  const [open, setOpen] = useState(78)
  const [grabbed, setGrabbed] = useState(false)

  if (!data) return <div className="page"><h1>What&rsquo;s broken?</h1><Status error={error} onRetry={reload} /></div>

  const item = data.items.find((i) => i.id === itemId) ?? data.items[0]
  const part = item.parts.find((p) => p.id === partId)
  const numbers = Object.fromEntries(item.parts.map((p, i) => [p.id, i + 1]))
  const pick = (id) => navigate(`/mend?item=${item.id}&part=${id}`, { replace: true })

  return (
    <div className="page mend">
      <h1>What&rsquo;s broken?</h1>
      <fieldset className="tabs">
        <legend>I&rsquo;ve got a broken</legend>
        {data.items.map((i) => (
          <label key={i.id}>
            <input
              type="radio"
              name="item"
              checked={i.id === item.id}
              onChange={() => navigate(`/mend?item=${i.id}`, { replace: true })}
            />
            <span>{lower(i.name)}</span>
          </label>
        ))}
      </fieldset>

      <div className="mend__work">
        <div className="mend__drawing">
          <Exploded item={item.id} open={open / 100} picked={part?.id} numbers={numbers} onPick={pick} quick={grabbed} />
          <PullSlider
            value={open}
            onChange={setOpen}
            onGrab={() => setGrabbed(true)}
            onLetGo={() => setGrabbed(false)}
            label={`Take the ${lower(item.name)} apart`}
            valueText={open === 0 ? 'In one piece' : `${open}% apart`}
            from="Together"
            to="Apart"
          />
        </div>

        <div className="mend__choose">
          <fieldset className="faults">
            <legend>What&rsquo;s it doing?</legend>
            {item.parts.map((p) => (
              <label key={p.id} className="fault">
                <input type="radio" name="part" checked={p.id === part?.id} onChange={() => pick(p.id)} />
                <span className="fault__number" aria-hidden="true">{numbers[p.id]}</span>
                <span>{p.symptom}</span>
              </label>
            ))}
          </fieldset>

          <div className="answer" aria-live="polite">
            {!part && <p className="answer__empty">Pick the line that sounds like yours, or press a part of the drawing.</p>}
            {part && (
              <>
                <h2>It sounds like the {lower(part.name)}</h2>
                <Odds odds={part.odds} />
                <dl>
                  <div><dt>What we&rsquo;d do</dt><dd>{part.mend}.</dd></div>
                  <div><dt>Bring</dt><dd>{part.bring}.</dd></div>
                  {item.mains && <div><dt>Safety</dt><dd>It plugs in, so we test it before you take it home. If it fails, we&rsquo;ll tell you why.</dd></div>}
                </dl>
                <p className="answer__actions">
                  <Link className="button" to={`/book?item=${item.id}&part=${part.id}`}>Book a bench</Link>
                  <Link to={`/ledger?item=${item.id}&part=${part.id}`}>See the {part.odds.tried} we&rsquo;ve tried</Link>
                </p>
              </>
            )}
          </div>
        </div>
      </div>
    </div>
  )
}
