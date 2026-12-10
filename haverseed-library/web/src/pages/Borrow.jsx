import { useRef, useState } from 'react'
import { request, useResource } from '../api.js'
import CardForm from '../components/CardForm.jsx'
import { Loading, Page, Problem } from '../components/Layout.jsx'
import SeedDrawing from '../components/SeedDrawing.jsx'
import { emptyBasket, removeFromBasket, useBasket } from '../lib/basket.js'
import { setCard, useCard } from '../lib/card.js'
import { Link } from '../router.jsx'

const newKey = () => `web-${Date.now().toString(36)}-${Math.random().toString(36).slice(2, 10)}`

function Receipt({ result }) {
  return (
    <div className="receipt" role="status">
      <h2>Your packets are set aside</h2>
      <p>
        Loan {result.loan.id}. Collect them on Saturday between 10:00 and 13:00. You have {result.allowance.left} of{' '}
        {result.allowance.limit} packets left this season.
      </p>
      <ul>
        {result.loan.lines.map((l) => (
          <li key={l.variety}>
            <Link to={`/seeds/${l.variety}?batch=${l.batch}`}>{l.name}</Link>
            <span>from batch {l.batch}</span>
          </li>
        ))}
      </ul>
      <p>Follow a packet to see every garden it has come through. Yours is next.</p>
    </div>
  )
}

function Confirm({ card, chosen, onDone }) {
  const me = useResource('/me', card)
  const [problem, setProblem] = useState(null)
  const [busy, setBusy] = useState(false)
  // One key per basket: pressing the button again after a lost connection cannot borrow twice.
  const attempt = useRef({ basket: '', key: '' })
  if (me.error) {
    return (
      <>
        <Problem error={me.error} onRetry={me.reload} />
        <button type="button" className="button button--line" onClick={() => setCard('')}>
          Use another card
        </button>
      </>
    )
  }
  if (!me.data) return <Loading label="Checking your card" />
  const { allowance, name } = me.data
  const over = chosen.length - allowance.left

  async function borrow() {
    const basket = chosen.map((v) => v.slug)
    if (attempt.current.basket !== basket.join()) attempt.current = { basket: basket.join(), key: newKey() }
    setBusy(true)
    setProblem(null)
    try {
      const result = await request('/loans', {
        method: 'POST',
        body: { varieties: basket },
        card,
        key: attempt.current.key,
      })
      emptyBasket()
      onDone(result)
    } catch (error) {
      setProblem(error)
      setBusy(false)
    }
  }

  return (
    <div className="confirm">
      <h2>Hello, {name}</h2>
      <p>
        You have {allowance.left} of {allowance.limit} packets left for {allowance.season}.
      </p>
      {over > 0 && (
        <p className="field__error" role="alert">
          Take {over} {over === 1 ? 'packet' : 'packets'} out of your basket to borrow the rest.
        </p>
      )}
      {problem && <Problem error={problem} />}
      <div className="form__actions">
        <button type="button" className="button" disabled={busy || over > 0} onClick={borrow}>
          {busy ? 'Setting them aside' : `Borrow ${chosen.length} ${chosen.length === 1 ? 'packet' : 'packets'}`}
        </button>
        <button type="button" className="button button--line" onClick={() => setCard('')}>
          Use another card
        </button>
      </div>
    </div>
  )
}

export default function Borrow() {
  const basket = useBasket()
  const card = useCard()
  const { data, error, reload } = useResource('/varieties')
  const [result, setResult] = useState(null)
  const chosen = data ? basket.map((slug) => data.find((v) => v.slug === slug)).filter(Boolean) : []
  return (
    <Page title={result ? 'Happy sowing' : 'Your basket'}>
      {result && <Receipt result={result} />}
      {!result && error && <Problem error={error} onRetry={reload} />}
      {!result && !data && !error && <Loading label="Finding your packets" />}
      {!result && data && chosen.length === 0 && (
        <div className="empty">
          <p>Your basket is empty. Start with something easy: climbing beans, peas and tomatoes come true by themselves.</p>
          <Link to="/seeds?easy=1" className="button">
            See the easy ones
          </Link>
        </div>
      )}
      {!result && chosen.length > 0 && (
        <div className="borrow">
          <ul className="borrow__list" aria-label="Packets in your basket">
            {chosen.map((v) => (
              <li key={v.slug}>
                <SeedDrawing look={v.look} name={v.slug} />
                <div>
                  <Link to={`/seeds/${v.slug}`}>{v.name}</Link>
                  <span>{v.packets === 0 ? 'The last packet has gone' : v.crop}</span>
                </div>
                <button type="button" className="link" onClick={() => removeFromBasket(v.slug)}>
                  Remove<span className="visually-hidden"> {v.name}</span>
                </button>
              </li>
            ))}
          </ul>
          <div className="borrow__side">
            {card ? (
              <Confirm card={card} chosen={chosen} onDone={setResult} />
            ) : (
              <CardForm>
                <h2>Who is borrowing?</h2>
              </CardForm>
            )}
          </div>
        </div>
      )}
    </Page>
  )
}
