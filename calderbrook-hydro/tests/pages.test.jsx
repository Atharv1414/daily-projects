import { act, render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { beforeEach, describe, expect, it } from 'vitest'
import App from '../src/App.jsx'

function visit(hash) {
  window.location.hash = hash
  return render(<App />)
}

beforeEach(() => {
  sessionStorage.clear()
  localStorage.clear()
  window.matchMedia = window.matchMedia ?? ((q) => ({ matches: q.includes('reduce'), media: q, addEventListener() {}, removeEventListener() {} }))
  window.scrollTo = () => {}
})

describe('home', () => {
  it('leads with the promise and the live weir', () => {
    visit('#/')
    expect(screen.getByRole('heading', { level: 1 })).toHaveTextContent('The river pays the town back.')
    expect(screen.getByRole('img', { name: /Hebble Weir at/ })).toBeInTheDocument()
    expect(screen.getByText('Electricity generated since 2019')).toBeInTheDocument()
    expect(document.title).toBe('Calderbrook Community Hydro')
  })

  it('marks the current page in the navigation', () => {
    visit('#/fund')
    expect(screen.getByRole('link', { name: 'Community fund', current: 'page' })).toBeInTheDocument()
  })

  it('toggles the theme and remembers it', async () => {
    visit('#/')
    const button = screen.getByRole('button', { name: /Switch to (dark|light) theme/ })
    await userEvent.click(button)
    expect(['light', 'dark']).toContain(document.documentElement.dataset.theme)
    expect(localStorage.getItem('calderbrook-theme')).toBe(document.documentElement.dataset.theme)
  })

  it('shows a helpful page for unknown addresses', () => {
    visit('#/nowhere')
    expect(screen.getByRole('heading', { level: 1 })).toHaveTextContent('That page went over the weir')
  })
})

describe('river and power', () => {
  it('reads the day from the address and shows the weir state', () => {
    visit('#/river?day=2026-07-20')
    expect(screen.getByLabelText(/20 Jul 2026/)).toBeInTheDocument()
    expect(screen.getByRole('status')).toHaveTextContent(/Resting|Turning|Flat out/)
  })

  it('switches to a what-if flow and writes it to the address', async () => {
    visit('#/river?q=0.60')
    expect(screen.getByRole('status')).toHaveTextContent('Resting')
    act(() => {
      window.location.hash = '#/river?q=8.00'
      window.dispatchEvent(new HashChangeEvent('hashchange'))
    })
    expect(screen.getByRole('status')).toHaveTextContent('Flat out')
    expect(screen.getByText('Through the screw').nextSibling).toHaveTextContent('3.00')
  })

  it('steps a day at a time with the buttons', async () => {
    visit('#/river?day=2025-12-18')
    await userEvent.click(screen.getByRole('button', { name: 'Day after' }))
    expect(window.location.hash).toBe('#/river?day=2025-12-19')
  })
})

describe('share offer', () => {
  it('projects a holding and keeps the amount in the address', async () => {
    visit('#/shares?amount=2000')
    expect(screen.getByRole('table')).toBeInTheDocument()
    await userEvent.click(screen.getByRole('button', { name: '£5,000' }))
    expect(window.location.hash).toBe('#/shares?amount=5000')
    expect(screen.getByRole('button', { name: '£5,000' })).toHaveAttribute('aria-pressed', 'true')
  })

  it('explains an amount outside the limits instead of a table', async () => {
    visit('#/shares')
    const input = screen.getByLabelText('Amount to invest')
    await userEvent.clear(input)
    await userEvent.type(input, '50')
    expect(screen.getByText('The smallest holding is £100.')).toBeInTheDocument()
    expect(screen.queryByRole('table')).not.toBeInTheDocument()
  })

  it('lists every problem on submit, then thanks a valid registration', async () => {
    visit('#/shares?amount=500')
    await userEvent.click(screen.getByRole('button', { name: 'Register interest' }))
    const summary = screen.getByRole('alert')
    expect(within(summary).getByText(/There are 5 problems/)).toBeInTheDocument()
    await waitFor(() => expect(summary).toHaveFocus())

    await userEvent.type(screen.getByLabelText('Full name'), 'Ruth Akroyd')
    await userEvent.type(screen.getByLabelText('Email'), 'ruth@example.co.uk')
    await userEvent.type(screen.getByLabelText('Postcode', { exact: false }), 'HX7 8AD')
    await userEvent.click(screen.getByLabelText('I am 16 or over'))
    await userEvent.click(screen.getByLabelText(/I understand my capital is at risk/))
    await userEvent.click(screen.getByRole('button', { name: 'Register interest' }))
    expect(screen.getByRole('heading', { name: 'Thank you, Ruth Akroyd' })).toBeInTheDocument()
    expect(screen.getByText(/nothing has been sent or stored/)).toBeInTheDocument()
  })
})

describe('community fund', () => {
  it('filters grants from the address and shows an empty state', () => {
    visit('#/fund?category=river&year=2024')
    const cards = screen.getAllByRole('article')
    expect(cards).toHaveLength(1)
    expect(cards[0]).toHaveTextContent('Leaky dams')
  })

  it('offers a way back from no results', async () => {
    visit('#/fund?q=zzzz')
    expect(screen.getByText('No grants match.')).toBeInTheDocument()
    await userEvent.click(screen.getByRole('button', { name: 'Show every grant' }))
    expect(screen.getAllByRole('article').length).toBeGreaterThan(20)
  })
})

describe('visit', () => {
  it('books a walk end to end and takes the places off', async () => {
    visit('#/visit?month=2027-06')
    const first = screen.getAllByRole('radio').find((r) => !r.disabled)
    await userEvent.click(first)
    await userEvent.selectOptions(screen.getByLabelText('How many of you?'), '3')
    await userEvent.type(screen.getByLabelText('Lead name'), 'Imran Shah')
    await userEvent.type(screen.getByLabelText('Email for the reminder'), 'imran@example.co.uk')
    await userEvent.click(screen.getByRole('button', { name: /^Book / }))
    expect(screen.getByRole('heading', { name: 'You’re booked, Imran Shah' })).toBeInTheDocument()
    expect(screen.getByText(/^CB-/)).toBeInTheDocument()
    expect(JSON.parse(sessionStorage.getItem('calderbrook-bookings'))).toEqual({ [first.value]: 3 })
  })

  it('asks for a walk before anything else', async () => {
    visit('#/visit')
    await userEvent.click(screen.getByRole('button', { name: /^Book / }))
    const summary = screen.getByRole('alert')
    expect(within(summary).getByText('Choose a walk.')).toBeInTheDocument()
    await waitFor(() => expect(summary).toHaveFocus())
  })

  it('cannot pick a walk that is full', () => {
    visit('#/visit?month=2027-04')
    const full = screen.getAllByRole('radio').filter((r) => r.disabled)
    expect(full.length).toBeGreaterThan(0)
  })
})
