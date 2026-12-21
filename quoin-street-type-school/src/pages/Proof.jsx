import { useState } from 'react'
import { Print } from '../components/Metal.jsx'
import { holds } from '../lib/bench.js'
import { INKS, ORNAMENTS, PAPERS, readJob, writeJob } from '../lib/forme.js'
import { buildHash, setQuery } from '../lib/router.js'
import { readLine } from '../lib/type.js'

function Choice({ legend, name, options, value, onChange, swatch }) {
  return (
    <fieldset className="choice">
      <legend>{legend}</legend>
      {Object.entries(options).map(([id, option]) => (
        <label key={id}>
          <input type="radio" name={name} value={id} checked={value === id} onChange={() => onChange(id)} />
          {swatch && <span className="choice__swatch" style={{ background: option.hex }} />}
          {option.name ?? option}
        </label>
      ))}
    </fieldset>
  )
}

export default function Proof({ query }) {
  const job = readJob(query)
  const [copied, setCopied] = useState('')
  const set = (key) => (value) => setQuery('/proof', writeJob({ ...job, [key]: value }))
  const back = buildHash('/bench', writeJob(job))
  const used = job.lines.filter((l) => l.length)
  const text = used.map(readLine).join(' / ')

  if (!holds(job.lines)) {
    return (
      <div className="page-head">
        <h1 tabIndex={-1}>Nothing on the press</h1>
        <p>{text ? 'A line in this job is loose, so it would fall out on the way to the press. Fill it at the bench first.' : 'Set a line or two at the bench, then come back and print them.'}</p>
        <a className="button" href={back}>Go to the bench</a>
      </div>
    )
  }

  async function copy() {
    try {
      await navigator.clipboard.writeText(window.location.href)
      setCopied('Link copied. Whoever opens it sees this print.')
    } catch {
      setCopied('Your browser would not let us copy. The address bar has the same link.')
    }
  }

  return (
    <div className="proof">
      <div className="proof__sheet" style={{ background: PAPERS[job.paper].hex }}>
        <Print id="proof" rise={460} lines={used} ink={INKS[job.ink].hex} second={INKS[job.second].hex} ornament={job.ornament} label={`Your print: ${text}`} />
      </div>
      <div className="proof__side">
        <h1 tabIndex={-1}>Your proof</h1>
        <p>It held. Try another ink, or run the sheet through again with a second colour and see where the two cross.</p>
        <Choice legend="Ink" name="ink" options={INKS} value={job.ink} onChange={set('ink')} swatch />
        <Choice legend="Paper" name="paper" options={PAPERS} value={job.paper} onChange={set('paper')} swatch />
        <Choice legend="Second forme" name="ornament" options={ORNAMENTS} value={job.ornament} onChange={set('ornament')} />
        {job.ornament !== 'none' && <Choice legend="Second ink" name="second" options={INKS} value={job.second} onChange={set('second')} swatch />}
        <div className="proof__go">
          <button type="button" className="button" onClick={copy}>Copy a link to this print</button>
          <a href={back}>Back to the bench</a>
          <a href="#/classes">Do it in metal</a>
        </div>
        <p role="status" className="say">{copied}</p>
      </div>
    </div>
  )
}
