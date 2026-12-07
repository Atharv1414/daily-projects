import { HOURS, branchStatus, twelveHour } from '../lib/branch.js'
import { quote } from '../lib/loans.js'
import { pounds } from '../lib/money.js'

const QUICK = [300, 500, 1000]

function Passbook() {
  // The union's paper passbook, still issued to members who want one. Entries are stamped by the cashier.
  const lines = [
    ['03 NOV', 'Payroll saving', '+10.00', '214.50'],
    ['10 NOV', 'Payroll saving', '+10.00', '224.50'],
    ['14 NOV', 'Loan repayment', '−38.20', '186.30'],
    ['17 NOV', 'Payroll saving', '+10.00', '196.30'],
    ['24 NOV', 'Christmas club', '+5.00', '201.30'],
  ]
  return (
    <svg className="passbook-art" viewBox="0 0 360 300" role="img" aria-label="An open member passbook with weekly savings stamped in it">
      <rect x="10" y="22" width="340" height="262" rx="10" className="pb__cover" />
      <rect x="22" y="12" width="316" height="262" rx="6" className="pb__page" />
      <line x1="180" y1="12" x2="180" y2="274" className="pb__spine" />
      <text x="40" y="44" className="pb__title">MEMBER No. 03912</text>
      <text x="198" y="44" className="pb__title">SAVINGS · SHARE A/C</text>
      {Array.from({ length: 9 }, (_, i) => (
        <line key={i} x1="34" x2="326" y1={62 + i * 22} y2={62 + i * 22} className="pb__rule" />
      ))}
      {lines.map(([date, what, amt, bal], i) => (
        <g key={date} className="pb__entry" style={{ '--i': i }}>
          <text x="38" y={80 + i * 22} className="pb__date">{date}</text>
          <text x="86" y={80 + i * 22} className="pb__what">{what}</text>
          <text x="262" y={80 + i * 22} textAnchor="end" className="pb__amt">{amt}</text>
          <text x="318" y={80 + i * 22} textAnchor="end" className="pb__bal">{bal}</text>
        </g>
      ))}
      <g className="pb__stamp" transform="rotate(-12 270 222)">
        <rect x="200" y="194" width="140" height="54" rx="6" />
        <text x="270" y="218" textAnchor="middle">BRACKENMOOR CU</text>
        <text x="270" y="236" textAnchor="middle">PAID IN · NOV</text>
      </g>
    </svg>
  )
}

export default function Home() {
  const status = branchStatus()
  return (
    <div className="page page--home">
      <section className="hero">
        <div className="hero__words">
          <p className="kicker">Brackenmoor & Ellerdale Credit Union · since 1987</p>
          <h1>Money that stays in the valley.</h1>
          <p className="lede">We are a savings and loans co-operative owned by the 3,912 people who use it. Our profits go back to members as a dividend, and our loans cost a fraction of what doorstep and payday lenders charge.</p>
          <div className="hero__actions">
            <a className="button" href="#/borrow">See what a loan costs</a>
            <a className="button button--quiet" href="#/save">Start a savings jar</a>
          </div>
        </div>
        <Passbook />
      </section>

      <section className="figures" aria-label="Last year in numbers">
        <p><span className="figures__n">£2.4m</span> lent to members last year, mostly under £2,000</p>
        <p><span className="figures__n">1.5%</span> dividend paid on savings</p>
        <p><span className="figures__n">0</span> fees, ever: not for arranging, missing or paying off early</p>
      </section>

      <section className="quick" aria-labelledby="quick-title">
        <h2 id="quick-title">Short of money before payday?</h2>
        <p>Here is what a small loan from us costs over six months. Tap one to compare it with other lenders.</p>
        <ul className="quick__list">
          {QUICK.map((amount) => {
            const q = quote(amount, 6)
            return (
              <li key={amount}>
                <a href={`#/borrow?amount=${amount}&months=6`}>
                  <span className="quick__amount">£{amount.toLocaleString('en-GB')}</span>
                  <span className="quick__detail">{pounds(q.monthlyPayment)} a month · {pounds(q.totalInterest)} interest in total</span>
                </a>
              </li>
            )
          })}
        </ul>
      </section>

      <section className="ledger" aria-labelledby="ledger-title">
        <h2 id="ledger-title">How we are different from a bank</h2>
        <ol className="ledger__list">
          <li><strong>Members own it.</strong> No shareholders take a cut. Every member has one vote at the AGM, whether they save £1 or £10,000.</li>
          <li><strong>We look at you, not just a score.</strong> We will lend to people the banks turn away, as long as the repayments fit their budget.</li>
          <li><strong>Saving and borrowing go together.</strong> Many members save a few pounds a week alongside their loan, so next time they borrow less.</li>
          <li><strong>The money stays local.</strong> Savers in Ellerdale fund the loan that fixes a boiler in Brackenmoor.</li>
        </ol>
      </section>

      <section className="visit" aria-labelledby="visit-title">
        <div>
          <h2 id="visit-title">Pop in to Market Street</h2>
          <p className={status.open ? 'visit__status is-open' : 'visit__status'}>{status.text}</p>
          <p>14 Market Street, Brackenmoor BK1 4QA. Step-free, with a quiet room if you would rather talk in private.</p>
        </div>
        <table className="hours">
          <caption className="visually-hidden">Opening hours</caption>
          <tbody>
            {HOURS.map((h) => (
              <tr key={h.day}>
                <th scope="row">{h.day}</th>
                <td>{h.open ? `${twelveHour(h.open)} to ${twelveHour(h.close)}` : 'Closed'}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </section>
    </div>
  )
}
