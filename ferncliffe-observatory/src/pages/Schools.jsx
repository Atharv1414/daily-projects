import { useEffect, useRef, useState } from 'react'

export const WORKSHOPS = [
  { id: 'moon-diaries', title: 'Moon Diaries', stage: 'Years 1 to 4', link: 'KS1 seasonal change; KS2 Year 3 light and shadows', minutes: 90, outline: 'Children keep a four-week Moon diary before the visit, then we work out together why the shape changes, using a lamp, a ball and their own heads.' },
  { id: 'earth-and-space', title: 'Earth and Space', stage: 'Year 5', link: 'KS2 Year 5 science: Earth and space', minutes: 120, outline: 'The full Year 5 unit in one morning: day and night, the Moon’s orbit, a scale model of the Solar System across the car park, and a solar telescope if the Sun is out.' },
  { id: 'light-years', title: 'Light Years and Lenses', stage: 'Years 7 to 9', link: 'KS3 physics: light, space physics', minutes: 120, outline: 'Pupils build a simple refracting telescope, measure its magnification and use it to read a chart across the field. We finish with how far light travels and what that means for looking back in time.' },
]

export const PER_PUPIL = 6
export const MINIMUM = 120

export function quote(pupils) {
  const n = Number(pupils)
  if (!Number.isInteger(n) || n <= 0) return null
  const adultsFree = Math.ceil(n / 6)
  return { pupils: n, total: Math.max(MINIMUM, n * PER_PUPIL), adultsFree }
}

export function checkEnquiry(e) {
  const errors = []
  if (!e.school.trim()) errors.push({ field: 'school', message: 'Enter the school’s name' })
  if (!/^[^\s@]+@[^\s@]+\.[^\s@]{2,}$/.test(e.email.trim())) errors.push({ field: 'email', message: 'Enter an email address in the format name@school.sch.uk' })
  if (!e.workshop) errors.push({ field: 'workshop', message: 'Choose a workshop' })
  const n = Number(e.pupils)
  if (!Number.isInteger(n) || n < 10 || n > 60) errors.push({ field: 'pupils', message: 'Number of pupils must be a whole number from 10 to 60 (two classes at most)' })
  return errors
}

export default function Schools() {
  const [form, setForm] = useState({ school: '', email: '', workshop: '', pupils: '30', notes: '' })
  const [errors, setErrors] = useState([])
  const [sent, setSent] = useState(false)
  const summary = useRef(null)
  const set = (k) => (ev) => setForm({ ...form, [k]: ev.target.value })
  const err = (k) => errors.find((x) => x.field === k)?.message
  const q = quote(form.pupils)

  useEffect(() => { if (errors.length) summary.current?.focus() }, [errors])

  const submit = (ev) => {
    ev.preventDefault()
    const errs = checkEnquiry(form)
    setErrors(errs)
    setSent(errs.length === 0)
  }

  return (
    <div className="page schools">
      <header>
        <p className="eyebrow">School visits</p>
        <h1>Bring your class to the observatory</h1>
        <p className="lede">Weekday workshops in the planetarium room, led by volunteers who are retired science teachers. Every workshop is written against the National Curriculum and ends at the telescope.</p>
      </header>

      <ol className="workshops">
        {WORKSHOPS.map((w, i) => (
          <li key={w.id} className="workshop">
            <span className="workshop__num" aria-hidden="true">{String(i + 1).padStart(2, '0')}</span>
            <div>
              <h2>{w.title}</h2>
              <p className="workshop__meta">{w.stage} · {w.minutes} minutes · {w.link}</p>
              <p>{w.outline}</p>
            </div>
          </li>
        ))}
      </ol>

      <section className="panel schools__form" aria-labelledby="enquire-title">
        <h2 id="enquire-title">Ask for a date</h2>
        <p>£{PER_PUPIL} a pupil, minimum £{MINIMUM}. One adult free for every six pupils.</p>
        {sent ? (
          <div className="confirmation" role="status">
            <h3>Thank you: enquiry ready (demo)</h3>
            <p>In real life our schools officer would reply within three working days. This is a demonstration site, so nothing has been sent.</p>
          </div>
        ) : (
          <form onSubmit={submit} noValidate>
            {errors.length > 0 && (
              <div className="error-summary" role="alert" tabIndex={-1} ref={summary}>
                <h3>There is a problem</h3>
                <ul>{errors.map((x) => <li key={x.field}><a href={`#${x.field}`} onClick={(ev) => { ev.preventDefault(); document.getElementById(x.field)?.focus() }}>{x.message}</a></li>)}</ul>
              </div>
            )}
            {[['school', 'School', 'text', 'organization'], ['email', 'Contact email', 'email', 'email']].map(([k, label, type, auto]) => (
              <div key={k} className={`field ${err(k) ? 'field--error' : ''}`}>
                <label htmlFor={k}>{label}</label>
                {err(k) && <p className="field__error" id={`${k}-error`}>{err(k)}</p>}
                <input id={k} type={type} autoComplete={auto} value={form[k]} onChange={set(k)} aria-describedby={err(k) ? `${k}-error` : undefined} />
              </div>
            ))}
            <div className={`field ${err('workshop') ? 'field--error' : ''}`}>
              <label htmlFor="workshop">Workshop</label>
              {err('workshop') && <p className="field__error" id="workshop-error">{err('workshop')}</p>}
              <select id="workshop" value={form.workshop} onChange={set('workshop')} aria-describedby={err('workshop') ? 'workshop-error' : undefined}>
                <option value="">Choose a workshop</option>
                {WORKSHOPS.map((w) => <option key={w.id} value={w.id}>{w.title} ({w.stage})</option>)}
              </select>
            </div>
            <div className={`field field--count ${err('pupils') ? 'field--error' : ''}`}>
              <label htmlFor="pupils">Number of pupils</label>
              {err('pupils') && <p className="field__error" id="pupils-error">{err('pupils')}</p>}
              <input id="pupils" type="number" inputMode="numeric" min="10" max="60" value={form.pupils} onChange={set('pupils')} aria-describedby={err('pupils') ? 'pupils-error' : 'pupils-quote'} />
              <p className="field__hint" id="pupils-quote" aria-live="polite">{q ? `Estimated cost £${q.total}, with ${q.adultsFree} adults free.` : 'Enter a number of pupils for a price.'}</p>
            </div>
            <div className="field">
              <label htmlFor="notes">Preferred dates or anything we should know (optional)</label>
              <textarea id="notes" rows="3" value={form.notes} onChange={set('notes')} />
            </div>
            <button type="submit" className="button button--primary">Send enquiry (demo)</button>
          </form>
        )}
      </section>
    </div>
  )
}
