import { render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import App from '../src/App.jsx'
import { quote } from '../src/lib/loans.js'
import { pounds } from '../src/lib/money.js'
import Borrow, { readLoanQuery } from '../src/pages/Borrow.jsx'
import Help, { filterFaqs } from '../src/pages/Help.jsx'
import Join from '../src/pages/Join.jsx'
import Save, { defaultBy, readSaveQuery } from '../src/pages/Save.jsx'

beforeEach(() => {
  vi.useFakeTimers({ toFake: ['Date'] })
  vi.setSystemTime(new Date('2026-12-07T10:00:00Z'))
  window.location.hash = ''
})

afterEach(() => vi.useRealTimers())

describe('app shell', () => {
  it('routes by hash and marks the current page in the navigation', () => {
    window.location.hash = '#/borrow'
    render(<App />)
    expect(screen.getByRole('heading', { level: 1 })).toHaveTextContent(/what a loan costs/i)
    expect(screen.getByRole('link', { name: 'Borrow' })).toHaveAttribute('aria-current', 'page')
    expect(screen.getByText(/not a real organisation/i)).toBeInTheDocument()
  })

  it('shows a helpful page for unknown routes', () => {
    window.location.hash = '#/mortgages'
    render(<App />)
    expect(screen.getByRole('heading', { level: 1 })).toHaveTextContent(/not in our ledger/i)
  })
})

describe('borrow', () => {
  it('reads shareable state defensively', () => {
    expect(readLoanQuery({ amount: '99999', months: '6' })).toEqual({ amount: 15000, months: 6 })
    expect(readLoanQuery({ amount: 'lots', months: 'x' })).toEqual({ amount: 500, months: 6 })
  })

  it('quotes from the address and updates it when the term changes', async () => {
    const user = userEvent.setup()
    render(<Borrow query={{ amount: '1000', months: '12' }} />)
    expect(screen.getByText('Each month').nextElementSibling).toHaveTextContent('£94.56')
    await user.selectOptions(screen.getByLabelText('Over how long?'), '24')
    expect(window.location.hash).toBe('#/borrow?amount=1000&months=24')
  })

  it('shows an error for an amount outside the range and keeps the last good quote', async () => {
    const user = userEvent.setup()
    render(<Borrow query={{ amount: '500', months: '6' }} />)
    const input = screen.getByLabelText('How much?')
    await user.clear(input)
    await user.type(input, '20')
    expect(input).toHaveAttribute('aria-invalid', 'true')
    expect(screen.getByText(/Enter an amount from £100 to £15,000/)).toBeInTheDocument()
    expect(screen.getByText('Each month').nextElementSibling).toHaveTextContent(pounds(quote(500, 6).monthlyPayment))
  })

  it('compares four lenders and admits when a card is cheaper', () => {
    render(<Borrow query={{ amount: '500', months: '6' }} />)
    const table = screen.getByRole('table', { name: /exact figures/i })
    expect(within(table).getAllByRole('row')).toHaveLength(5)
    expect(screen.getByRole('note')).toHaveTextContent(/not the cheapest/i)
  })

  it('gives a rough affordability check only when both amounts are entered', async () => {
    const user = userEvent.setup()
    render(<Borrow query={{ amount: '500', months: '6' }} />)
    await user.type(screen.getByLabelText('Money in each month'), '1600')
    expect(screen.queryByRole('status')).not.toBeInTheDocument()
    await user.type(screen.getByLabelText('Bills and essentials each month'), '1550')
    expect(screen.getByRole('status')).toHaveTextContent(/stretched/i)
  })
})

describe('save', () => {
  it('picks sensible default dates for each goal', () => {
    expect(defaultBy('christmas', '2026-12-07')).toBe('2027-11-01')
    expect(defaultBy('christmas', '2026-03-01')).toBe('2026-11-01')
    expect(defaultBy('rainy', '2026-12-07')).toBe('2027-06-07')
    expect(readSaveQuery({ goal: 'nope', freq: 'daily' }, '2026-12-07')).toMatchObject({ goal: 'christmas', frequency: 'weekly' })
  })

  it('plans a weekly amount and switching goal resets target and date', async () => {
    const user = userEvent.setup()
    render(<Save query={{}} />)
    expect(screen.getByText(/a week/)).toBeInTheDocument()
    await user.click(screen.getByLabelText(/school uniform/i))
    expect(screen.getByLabelText('Goal')).toHaveValue('250')
    expect(window.location.hash).toContain('goal=uniform')
    expect(window.location.hash).toContain('by=2027-08-15')
  })

  it('explains what is missing when the goal is empty', async () => {
    const user = userEvent.setup()
    render(<Save query={{}} />)
    await user.clear(screen.getByLabelText('Goal'))
    expect(screen.getByText('Enter how much you want to save.')).toBeInTheDocument()
  })
})

describe('join', () => {
  it('lists every problem, links each to its field, and blocks progress', async () => {
    const user = userEvent.setup()
    render(<Join />)
    await user.click(screen.getByRole('button', { name: 'Continue' }))
    const alert = screen.getByRole('alert')
    expect(alert).toHaveTextContent('There are 4 problems')
    await user.click(within(alert).getByRole('link', { name: /first name/i }))
    expect(screen.getByLabelText('First name')).toHaveFocus()
  })

  it('completes the whole application without sending anything', async () => {
    const user = userEvent.setup()
    render(<Join />)
    await user.type(screen.getByLabelText('First name'), 'Amara')
    await user.type(screen.getByLabelText('Last name'), 'Okafor')
    await user.type(screen.getByLabelText(/date of birth/i), '1991-04-12')
    await user.type(screen.getByLabelText('Email'), 'amara@example.com')
    await user.click(screen.getByRole('button', { name: 'Continue' }))

    await user.click(screen.getByLabelText('I work or study here'))
    await user.type(screen.getByLabelText('Postcode'), 'el2 4xy')
    await user.type(screen.getByLabelText('Where you work or study'), 'Ellerdale Hospital')
    await user.click(screen.getByRole('button', { name: 'Continue' }))

    await user.click(screen.getByRole('button', { name: 'Continue' }))
    expect(screen.getByText(/Works at Ellerdale Hospital in EL2 4XY/)).toBeInTheDocument()
    await user.click(screen.getByRole('button', { name: 'Send application' }))
    expect(screen.getByRole('alert')).toHaveTextContent(/member rules/)
    await user.click(screen.getByRole('checkbox'))
    await user.click(screen.getByRole('button', { name: 'Send application' }))
    expect(screen.getByRole('heading', { level: 1 })).toHaveTextContent('Welcome aboard, Amara.')
    expect(screen.getByText(/nothing has been sent/i)).toBeInTheDocument()
  })

  it('quick postcode check answers in place', async () => {
    const user = userEvent.setup()
    render(<Join />)
    await user.type(screen.getByLabelText(/quick check/i), 'M1 1AE')
    await user.click(screen.getByRole('button', { name: 'Check' }))
    expect(screen.getByRole('status')).toHaveTextContent(/outside Brackenmoor/)
  })
})

describe('help', () => {
  it('filters answers by words and topic, with an empty state', async () => {
    expect(filterFaqs('dividend', 'all')).toHaveLength(1)
    expect(filterFaqs('', 'savings').every((f) => f.tags.includes('savings'))).toBe(true)
    const user = userEvent.setup()
    render(<Help />)
    await user.type(screen.getByLabelText('Search the answers'), 'zebra crossing')
    expect(screen.getByText(/Nothing matches that/)).toBeInTheDocument()
    await user.clear(screen.getByLabelText('Search the answers'))
    await user.click(screen.getByRole('button', { name: 'Money worries' }))
    expect(screen.getByRole('button', { name: 'Money worries' })).toHaveAttribute('aria-pressed', 'true')
    expect(screen.getAllByRole('group').length).toBeGreaterThan(0)
  })
})
