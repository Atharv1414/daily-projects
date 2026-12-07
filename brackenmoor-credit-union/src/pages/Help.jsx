import { useMemo, useState } from 'react'
import { RATE_BANDS, aprFromMonthly } from '../lib/loans.js'
import { percent } from '../lib/money.js'

export const FAQS = [
  {
    q: 'What does "2% a month on the reducing balance" mean?',
    a: 'Each month we charge 2% of what you still owe, not of what you first borrowed. As you pay the loan down, the interest shrinks. Over a year that works out at 26.8% APR, with no fees on top.',
    tags: ['loans', 'rates'],
  },
  {
    q: 'Will you do a credit check?',
    a: 'Yes, a soft search to see the full picture, which other lenders cannot see. A poor score does not mean no: we look at whether the repayments fit your budget.',
    tags: ['loans'],
  },
  {
    q: 'Can I pay off my loan early?',
    a: 'Any time, with no charge. You only pay interest up to the day you clear it.',
    tags: ['loans'],
  },
  {
    q: 'What is the dividend?',
    a: 'When the union makes a surplus, members vote at the AGM to share some of it out on savings. Last year it was 1.5%. It changes each year and is never guaranteed.',
    tags: ['savings'],
  },
  {
    q: 'Is my money safe?',
    a: 'British credit unions are authorised by the Prudential Regulation Authority and regulated by the Financial Conduct Authority, and savings are covered by the Financial Services Compensation Scheme in the same way as a bank.',
    tags: ['savings'],
  },
  {
    q: 'How does saving from my wages work?',
    a: 'Several local employers, including the council and the hospital trust, can send part of your pay straight to your savings or loan before it reaches your bank account. You choose the amount and can change it at any time.',
    tags: ['savings'],
  },
  {
    q: 'I am already struggling with debts. Can you help?',
    a: 'Talk to us first. We may be able to help with a loan to clear dearer debt, but sometimes free, independent debt advice is the better first step. MoneyHelper and StepChange both give it free of charge.',
    tags: ['help', 'loans'],
  },
]

const TOPICS = [['all', 'Everything'], ['loans', 'Loans'], ['savings', 'Savings'], ['help', 'Money worries']]

export function filterFaqs(text, topic) {
  const words = text.toLowerCase().split(/\s+/).filter(Boolean)
  return FAQS.filter((f) => (topic === 'all' || f.tags.includes(topic))
    && words.every((w) => `${f.q} ${f.a}`.toLowerCase().includes(w)))
}

export default function Help() {
  const [text, setText] = useState('')
  const [topic, setTopic] = useState('all')
  const shown = useMemo(() => filterFaqs(text, topic), [text, topic])

  return (
    <div className="page page--help">
      <header className="page__head">
        <p className="kicker">Help, rates and plain answers</p>
        <h1>Questions members ask us most.</h1>
      </header>

      <div className="faq">
        <div className="faq__filters">
          <label htmlFor="faq-search">Search the answers</label>
          <input id="faq-search" type="search" value={text} onChange={(e) => setText(e.target.value)} />
          <div className="faq__topics" role="group" aria-label="Topic">
            {TOPICS.map(([id, label]) => (
              <button key={id} type="button" className="chip" aria-pressed={topic === id} onClick={() => setTopic(id)}>{label}</button>
            ))}
          </div>
        </div>
        <p className="visually-hidden" role="status">{shown.length} answers shown</p>
        {shown.length === 0 && (
          <p className="notice">Nothing matches that. Try fewer words, or call us on 01632 960 418.</p>
        )}
        <div className="faq__list">
          {shown.map((f) => (
            <details key={f.q}>
              <summary>{f.q}</summary>
              <p>{f.a}</p>
            </details>
          ))}
        </div>
      </div>

      <section aria-labelledby="rates-title" className="rates">
        <h2 id="rates-title">Loan rates</h2>
        <div className="table-scroll" tabIndex={0} role="region" aria-label="Loan rates table">
          <table>
            <thead><tr><th scope="col">Amount</th><th scope="col">Monthly rate</th><th scope="col">APR</th></tr></thead>
            <tbody>
              {RATE_BANDS.map((b) => (
                <tr key={b.from}>
                  <th scope="row">£{b.from.toLocaleString('en-GB')} to £{b.to.toLocaleString('en-GB')}</th>
                  <td>{percent(b.monthlyRate, 2)}</td>
                  <td>{percent(aprFromMonthly(b.monthlyRate))}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>
    </div>
  )
}
