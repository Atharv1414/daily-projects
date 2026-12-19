import { useState } from 'react'
import { api } from '../lib/api.js'
import { RULES } from '../lib/businessCase.js'
import { percent, pounds } from '../lib/format.js'

function Withdraw() {
  const [form, setForm] = useState({ reference: '', code: '' })
  const [state, setState] = useState({ status: 'idle', message: '' })
  return (
    <form
      className="withdraw"
      noValidate
      onSubmit={async (event) => {
        event.preventDefault()
        if (!/^BF-[0-9A-Z]{6}$/i.test(form.reference.trim()) || form.code.trim().length < 4) {
          setState({ status: 'error', message: 'Enter your reference (like BF-7K3M9Q) and the withdraw code.' })
          return
        }
        try {
          await api(`/pledges/${encodeURIComponent(form.reference.trim().toUpperCase())}/withdraw`, {
            method: 'POST',
            body: { code: form.code.trim() },
          })
          setState({ status: 'done', message: 'Your pledge has been withdrawn. Nothing else to do.' })
        } catch (e) {
          setState({ status: 'error', message: e.message })
        }
      }}
    >
      <h2 id="withdraw-title">Withdraw a pledge</h2>
      <div className="withdraw__fields">
        <div className="field">
          <label htmlFor="ref">Pledge reference</label>
          <input id="ref" value={form.reference} onChange={(e) => setForm({ ...form, reference: e.target.value })} autoComplete="off" />
        </div>
        <div className="field">
          <label htmlFor="code">Withdraw code</label>
          <input id="code" value={form.code} onChange={(e) => setForm({ ...form, code: e.target.value })} autoComplete="off" />
        </div>
      </div>
      <button className="button button--quiet" type="submit">
        Withdraw pledge
      </button>
      {state.status !== 'idle' && (
        <p className={`notice${state.status === 'error' ? ' notice--error' : ''}`} role={state.status === 'error' ? 'alert' : 'status'}>
          {state.message}
        </p>
      )}
    </form>
  )
}

const FAQ = [
  ['Does pledging cost anything?', 'No. A pledge is a promise to take a service for at least 24 months once your street is connected. You pay nothing until you are live.'],
  ['Why do rural areas need more pledges?', 'A farmhouse at the end of a lane can cost six times as much to reach as a terrace. Vouchers pay a lot of that, but rural areas still need more of their neighbours to sign up before the sums work.'],
  ['What happens if I move house?', 'The pledge belongs to the address, not to you. Withdraw it, or tell the new owners: they can keep it.'],
  ['What if people withdraw after the build is booked?', 'Once crews and wayleaves are booked, the build goes ahead. Withdrawals after that do not cancel it.'],
]

export default function HowItWorks() {
  return (
    <div className="how">
      <header className="page-head">
        <p className="eyebrow">How it works</p>
        <h1 tabIndex={-1}>Two lines to cross</h1>
        <p className="lede">An area is built when it crosses both of these, and the build is booked automatically the moment it does.</p>
      </header>
      <ol className="steps">
        <li>
          <h2>{percent(RULES.take_up_threshold)} of premises pledge</h2>
          <p>Enough neighbours to make the cabinet worth lighting. One pledge per address.</p>
        </li>
        <li>
          <h2>Pledges cover {percent(RULES.funding_threshold)} of the cost</h2>
          <p>
            Each pledge counts for 24 months of margin on its plan, plus a {pounds(150_000)} voucher for rural homes or{' '}
            {pounds(350_000)} for rural businesses. Community shares and a loan pay the rest.
          </p>
        </li>
        <li>
          <h2>The first free crew month is booked</h2>
          <p>Two areas a month. If a month is full, the next one with a free crew is taken.</p>
        </li>
      </ol>
      <section aria-labelledby="faq-title" className="faq">
        <h2 id="faq-title">Questions</h2>
        {FAQ.map(([q, a]) => (
          <details key={q}>
            <summary>{q}</summary>
            <p>{a}</p>
          </details>
        ))}
      </section>
      <section aria-labelledby="withdraw-title">
        <Withdraw />
      </section>
    </div>
  )
}
