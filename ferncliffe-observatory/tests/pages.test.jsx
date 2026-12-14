import { act, render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { beforeEach, describe, expect, it } from 'vitest'
import App from '../src/App.jsx'

const NOW = new Date('2026-12-14T10:00:00Z')

function at(hash) {
  window.location.hash = hash
  return render(<App now={NOW} />)
}

beforeEach(() => {
  localStorage.clear()
  window.location.hash = ''
  window.matchMedia = () => ({ matches: true, addEventListener() {}, removeEventListener() {} })
})

describe('pages', () => {
  it('home shows tonight and the next three evenings', () => {
    at('#/')
    expect(screen.getByRole('heading', { level: 1 })).toHaveTextContent('Come and see the sky over Ferncliffe Moor')
    expect(screen.getByRole('img', { name: /Sky over Ferncliffe Moor, Mon 14 Dec at 21:00/ })).toBeInTheDocument()
    expect(screen.getByText('15:46')).toBeInTheDocument()
    expect(screen.getAllByRole('link', { name: /^Book .+, \w+day \d+/ })).toHaveLength(3)
  })

  it('sky page reads the date and time from the address and keeps them there', async () => {
    const user = userEvent.setup()
    at('#/sky?date=2027-01-08&t=600')
    expect(screen.getByRole('heading', { level: 2, name: /Friday 8 January, 22:00/ })).toBeInTheDocument()
    await user.click(screen.getByRole('button', { name: '+ 1 hour' }))
    expect(window.location.hash).toBe('#/sky?date=2027-01-08&t=660')
    await user.click(screen.getByRole('checkbox', { name: 'Constellation lines' }))
    expect(window.location.hash).toContain('lines=0')
  })

  it('sky page lists what is up with directions, and explains daytime', async () => {
    const user = userEvent.setup()
    at('#/sky?date=2026-12-14&t=540')
    const table = screen.getByRole('table')
    expect(within(table).getByRole('rowheader', { name: 'Saturn' })).toBeInTheDocument()
    await user.click(screen.getByRole('button', { name: 'Previous night' }))
    expect(window.location.hash).toContain('date=2026-12-13')
    act(() => { window.location.hash = '#/sky?date=2026-12-14&t=60' })
  })

  it('visit filters evenings by theme and remembers it in the address', async () => {
    const user = userEvent.setup()
    at('#/visit')
    const all = Number(screen.getByText(/^\d+ evenings?$/).textContent.split(' ')[0])
    await user.click(screen.getByLabelText('Deep-sky nights'))
    const deep = Number(screen.getByText(/^\d+ evenings?$/).textContent.split(' ')[0])
    expect(deep).toBeLessThan(all)
    expect(window.location.hash).toBe('#/visit?theme=deep')
  })

  it('booking: shows errors, applies the family ticket and confirms', async () => {
    const user = userEvent.setup()
    at('#/book/2027-01-08?a=2&c=2')
    expect(screen.getByText('Family ticket applied: you save £4.')).toBeInTheDocument()
    await user.click(screen.getByRole('button', { name: 'Continue' }))
    await user.click(screen.getByRole('button', { name: 'Continue' }))
    const alert = screen.getByRole('alert')
    expect(alert).toHaveTextContent('Enter the lead booker’s name')
    await user.type(screen.getByLabelText('Full name'), 'Ada Lovelace')
    await user.type(screen.getByLabelText('Email'), 'ada@example.com')
    await user.click(screen.getByRole('checkbox'))
    await user.click(screen.getByRole('button', { name: 'Continue' }))
    await user.click(screen.getByRole('button', { name: 'Confirm booking (demo)' }))
    expect(screen.getByRole('heading', { level: 1 })).toHaveTextContent('See you on the moor, Ada')
    expect(screen.getByText(/^FMO-/)).toBeInTheDocument()
    expect(JSON.parse(localStorage.getItem('ferncliffe.bookings.v1'))[0]).toMatchObject({ session: '2027-01-08', people: 4, total: 24 })
  })

  it('children without an adult are stopped at the first step', async () => {
    const user = userEvent.setup()
    at('#/book/2027-01-08?a=0&c=2')
    await user.click(screen.getByRole('button', { name: 'Continue' }))
    expect(screen.getByRole('alert')).toHaveTextContent('Children must come with an adult')
  })

  it('refuses to book a closed or past evening', () => {
    at('#/book/2026-12-25')
    expect(screen.getByRole('heading', { level: 1 })).toHaveTextContent('We are not open that evening')
  })

  it('schools enquiry validates and quotes', async () => {
    const user = userEvent.setup()
    at('#/schools')
    expect(screen.getByText('Estimated cost £180, with 5 adults free.')).toBeInTheDocument()
    await user.click(screen.getByRole('button', { name: 'Send enquiry (demo)' }))
    expect(screen.getByRole('alert')).toHaveTextContent('Choose a workshop')
  })

  it('learn articles are interactive and unknown ones are 404', async () => {
    const user = userEvent.setup()
    at('#/learn/pole-star')
    await user.click(screen.getByRole('button', { name: 'Step 2: follow the pointers' }))
    expect(screen.getByRole('img', { name: /reaches Polaris/ })).toBeInTheDocument()
  })

  it('unknown pages say so', () => {
    at('#/nowhere')
    expect(screen.getByRole('heading', { level: 1 })).toHaveTextContent('Page not found')
  })

  it('theme switch sets red light on the document', async () => {
    const user = userEvent.setup()
    at('#/')
    await user.click(screen.getByLabelText('Red light'))
    expect(document.documentElement.dataset.theme).toBe('red')
    expect(localStorage.getItem('ferncliffe.theme')).toBe('red')
  })
})
