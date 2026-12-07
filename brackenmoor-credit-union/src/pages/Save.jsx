import { useId, useMemo, useState } from 'react'
import { pounds, poundsRounded } from '../lib/money.js'
import { replaceQuery } from '../lib/router.js'
import { GOALS, LAST_DIVIDEND, isoDate, jarLevels, parseDate, plan } from '../lib/savings.js'

const FREQUENCIES = [
  { id: 'weekly', label: 'Every week', noun: 'week' },
  { id: 'fortnightly', label: 'Every fortnight', noun: 'fortnight' },
  { id: 'monthly', label: 'Every month', noun: 'month' },
]

export function today() {
  return isoDate(new Date(Date.UTC(new Date().getFullYear(), new Date().getMonth(), new Date().getDate())))
}

/** The default date for a goal: the Christmas club pays out on 1 November, the others six months away. */
export function defaultBy(goalId, fromIso) {
  const from = parseDate(fromIso)
  if (goalId === 'christmas') {
    const year = from.getUTCMonth() >= 10 ? from.getUTCFullYear() + 1 : from.getUTCFullYear()
    return `${year}-11-01`
  }
  if (goalId === 'uniform') {
    const year = from.getUTCMonth() >= 7 ? from.getUTCFullYear() + 1 : from.getUTCFullYear()
    return `${year}-08-15`
  }
  return isoDate(new Date(Date.UTC(from.getUTCFullYear(), from.getUTCMonth() + 6, from.getUTCDate())))
}

export function readSaveQuery(query, fromIso) {
  const goal = GOALS.find((g) => g.id === query.goal) ?? GOALS[0]
  const target = Number(query.target)
  const saved = Number(query.saved)
  return {
    goal: goal.id,
    target: Number.isFinite(target) && target > 0 ? String(target) : String(goal.defaultTarget),
    saved: Number.isFinite(saved) && saved >= 0 ? String(saved) : '0',
    by: parseDate(query.by) ? query.by : defaultBy(goal.id, fromIso),
    frequency: FREQUENCIES.some((f) => f.id === query.freq) ? query.freq : 'weekly',
  }
}

function Jar({ levels, label }) {
  // A preserving jar: the fill rises to today's savings; dashed lines mark where each sixth of the plan gets you.
  const top = 40
  const bottom = 236
  const y = (level) => bottom - (bottom - top) * level
  return (
    <svg viewBox="0 0 200 260" className="jar" role="img" aria-label={label}>
      <defs>
        <clipPath id="jar-inside"><path d="M48 44 Q40 52 40 70 V220 Q40 238 60 238 H140 Q160 238 160 220 V70 Q160 52 152 44 Z" /></clipPath>
      </defs>
      <rect x="56" y="14" width="88" height="22" rx="4" className="jar__lid" />
      <g clipPath="url(#jar-inside)">
        <rect x="30" y={y(1)} width="140" height={bottom - y(1) + 4} className="jar__goal" />
        <rect x="30" y={y(levels.now)} width="140" height={bottom - y(levels.now) + 4} className="jar__fill" />
        {levels.marks.map((m) => (
          <line key={m.k} x1="40" x2="160" y1={y(m.level)} y2={y(m.level)} className="jar__mark" />
        ))}
      </g>
      <path d="M48 44 Q40 52 40 70 V220 Q40 238 60 238 H140 Q160 238 160 220 V70 Q160 52 152 44 Z" className="jar__glass" />
      <path d="M58 70 V200" className="jar__shine" />
    </svg>
  )
}

export default function Save({ query }) {
  const from = today()
  const [state, setState] = useState(() => readSaveQuery(query, from))
  const ids = { target: useId(), saved: useId(), by: useId(), error: useId() }

  const set = (patch) => {
    const next = { ...state, ...patch }
    if (patch.goal && patch.goal !== state.goal) {
      const goal = GOALS.find((g) => g.id === patch.goal)
      next.target = String(goal.defaultTarget)
      next.by = defaultBy(goal.id, from)
    }
    setState(next)
    replaceQuery('/save', { goal: next.goal, target: next.target, saved: next.saved, by: next.by, freq: next.frequency })
  }

  const result = useMemo(
    () => plan({ target: Number(state.target), saved: Number(state.saved || 0), from, by: state.by, frequency: state.frequency }),
    [state, from],
  )
  const freq = FREQUENCIES.find((f) => f.id === state.frequency)
  const goal = GOALS.find((g) => g.id === state.goal)
  const levels = result.ok ? jarLevels(Number(state.target), Number(state.saved || 0), result.each, result.instalments) : null

  return (
    <div className="page page--save">
      <header className="page__head">
        <p className="kicker">Savings jars</p>
        <h1>Put a little by, for something you can name.</h1>
        <p className="lede">Pick a goal and a date. We work out a small, round amount to save each pay-day, straight from your wages or benefits if you like. Savers share in a yearly dividend when the union has a good year.</p>
      </header>

      <div className="saver">
        <form className="saver__form" onSubmit={(e) => e.preventDefault()} noValidate>
          <fieldset className="goals">
            <legend>What are you saving for?</legend>
            {GOALS.map((g) => (
              <label key={g.id} className={`goal ${state.goal === g.id ? 'is-chosen' : ''}`}>
                <input type="radio" name="goal" value={g.id} checked={state.goal === g.id} onChange={() => set({ goal: g.id })} />
                <span className="goal__name">{g.name}</span>
                <span className="goal__hint">{g.hint}</span>
              </label>
            ))}
          </fieldset>
          <div className="saver__row">
            <div className="field">
              <label htmlFor={ids.target}>Goal</label>
              <div className="field__money"><span aria-hidden="true">£</span>
                <input id={ids.target} inputMode="decimal" value={state.target} onChange={(e) => set({ target: e.target.value })}
                  aria-describedby={!result.ok ? ids.error : undefined} />
              </div>
            </div>
            <div className="field">
              <label htmlFor={ids.saved}>Already saved</label>
              <div className="field__money"><span aria-hidden="true">£</span>
                <input id={ids.saved} inputMode="decimal" value={state.saved} onChange={(e) => set({ saved: e.target.value })} />
              </div>
            </div>
            <div className="field">
              <label htmlFor={ids.by}>By</label>
              <input id={ids.by} type="date" value={state.by} min={from} onChange={(e) => set({ by: e.target.value })} />
            </div>
          </div>
          <fieldset className="freq">
            <legend>How often do you get paid?</legend>
            {FREQUENCIES.map((f) => (
              <label key={f.id}>
                <input type="radio" name="frequency" value={f.id} checked={state.frequency === f.id} onChange={() => set({ frequency: f.id })} /> {f.label}
              </label>
            ))}
          </fieldset>
        </form>

        <section className="saver__result" aria-live="polite" aria-labelledby="plan-title">
          <h2 id="plan-title" className="visually-hidden">Your plan</h2>
          {!result.ok && (
            <div className="notice notice--error" id={ids.error}>
              <p>We need a little more to work this out:</p>
              <ul>{result.errors.map((e) => <li key={e}>{e}</li>)}</ul>
            </div>
          )}
          {result.ok && result.reached && (
            <p className="plan__headline">You have already reached your {goal.name.toLowerCase()} goal. Well done.</p>
          )}
          {result.ok && !result.reached && (
            <>
              <p className="plan__headline">
                Save <strong>{pounds(result.each)}</strong> {freq.label.toLowerCase().replace('every ', 'a ')}
              </p>
              <p className="plan__sub">{result.instalments} {freq.noun}{result.instalments === 1 ? '' : 's'} to reach {poundsRounded(Number(state.target) * 100)} by {new Date(`${state.by}T12:00:00Z`).toLocaleDateString('en-GB', { day: 'numeric', month: 'long', year: 'numeric' })}.</p>
            </>
          )}
          {result.ok && (
            <div className="plan__visual">
              <Jar levels={levels} label={`Jar ${Math.round(levels.now * 100)}% full today; lines show progress at each sixth of the plan.`} />
              <ol className="passbook" aria-label="Planned passbook entries">
                {levels.marks.map((m) => (
                  <li key={m.k}>
                    <span className="passbook__when">After {m.k} {freq.noun}{m.k === 1 ? '' : 's'}</span>
                    <span className="passbook__amount">{poundsRounded(Math.min(Number(state.target) * 100, Number(state.saved || 0) * 100 + result.each * m.k))}</span>
                    <span className="passbook__stamp" aria-hidden="true">{Math.round(m.level * 100)}%</span>
                  </li>
                ))}
              </ol>
            </div>
          )}
          {result.ok && result.dividend > 0 && (
            <p className="small">If this year&apos;s dividend matched last year&apos;s {(LAST_DIVIDEND * 100).toFixed(1)}%, your jar would earn about {pounds(result.dividend)} on the way. Dividends are decided each year and are never guaranteed.</p>
          )}
        </section>
      </div>
    </div>
  )
}
