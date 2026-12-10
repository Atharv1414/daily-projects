import { useState } from 'react'
import { useResource } from '../api.js'
import CardForm from '../components/CardForm.jsx'
import Desk from '../components/Desk.jsx'
import { Loading, Page, Problem } from '../components/Layout.jsx'
import ReturnForm from '../components/ReturnForm.jsx'
import { setCard, useCard } from '../lib/card.js'
import { VERDICTS } from '../lib/crossing.js'
import { longDate } from '../lib/months.js'
import { Link } from '../router.jsx'

function Loans({ me, card, onChange }) {
  const [open, setOpen] = useState(null)
  const [done, setDone] = useState(null)
  if (me.loans.length === 0) {
    return (
      <div className="empty">
        <p>You have not borrowed anything yet.</p>
        <Link to="/seeds" className="button">
          Choose your seed
        </Link>
      </div>
    )
  }
  return (
    <section className="loans" aria-labelledby="loans-title">
      <h2 id="loans-title">What you have borrowed</h2>
      <div role="status">
        {done && (
          <div className={`verdict verdict--${done.verdict}`}>
            <p>
              <strong>Thank you. {VERDICTS[done.verdict]}</strong>
            </p>
            <p>
              Your {done.name} is batch {done.id}, number {done.generation} in its line.
            </p>
          </div>
        )}
      </div>
      {me.loans.map((loan) => (
        <div key={loan.id} className="loan">
          <h3>
            {loan.season} season <span>borrowed {longDate(loan.lent_on)}</span>
          </h3>
          <ul>
            {loan.lines.map((line) => {
              const key = `${loan.id} ${line.variety}`
              return (
                <li key={key}>
                  <div className="loan__line">
                    <Link to={`/seeds/${line.variety}?batch=${line.batch}`}>{line.name}</Link>
                    {line.returned ? (
                      <span className="loan__back">Seed returned</span>
                    ) : (
                      <button type="button" className="button button--line" aria-expanded={open === key} onClick={() => setOpen(open === key ? null : key)}>
                        Return seed<span className="visually-hidden"> of {line.name}</span>
                      </button>
                    )}
                  </div>
                  {open === key && (
                    <ReturnForm
                      loan={loan}
                      line={line}
                      card={card}
                      onCancel={() => setOpen(null)}
                      onDone={(result) => {
                        setOpen(null)
                        setDone(result)
                        onChange()
                      }}
                    />
                  )}
                </li>
              )
            })}
          </ul>
        </div>
      ))}
    </section>
  )
}

function Member({ card }) {
  const { data: me, error, reload } = useResource('/me', card)
  const signOut = (
    <button type="button" className="button button--line" onClick={() => setCard('')}>
      Put this card away
    </button>
  )
  if (error) {
    return (
      <>
        <Problem error={error} onRetry={reload} />
        {signOut}
      </>
    )
  }
  if (!me) return <Loading label="Looking up your card" />
  return (
    <>
      <div className="member">
        <p className="member__name">{me.name}</p>
        <p>{me.garden}</p>
        {me.role === 'member' && (
          <>
            <div className="member__stamps" aria-hidden="true">
              {Array.from({ length: me.allowance.limit }, (_, i) => (
                <i key={i} className={i < me.allowance.used ? 'is-used' : undefined} />
              ))}
            </div>
            <p>
              {me.allowance.used} of {me.allowance.limit} packets borrowed for {me.allowance.season}
            </p>
          </>
        )}
        {signOut}
      </div>
      {me.role === 'librarian' ? <Desk card={card} /> : <Loans me={me} card={card} onChange={reload} />}
    </>
  )
}

export default function Card() {
  const card = useCard()
  return (
    <Page title="My card" className="page--card">
      {card ? <Member card={card} /> : <CardForm />}
    </Page>
  )
}
