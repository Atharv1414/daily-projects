import { render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import contract from '../../contract/contract.json'
import App from '../src/App.jsx'
import { makeReplay } from './replay.js'

let sent
function serve(change = (_m, _u, _b, usual) => usual()) {
  const replay = makeReplay(contract)
  sent = []
  globalThis.fetch = vi.fn((url, { method = 'GET', body, headers } = {}) => {
    const parsed = body && JSON.parse(body)
    sent.push({ method, url, body: parsed, headers })
    const answer = change(method, url, parsed, () => replay(method, url, parsed))
    if (!answer) return Promise.reject(new TypeError('offline'))
    return Promise.resolve({ ok: answer.status < 400, status: answer.status, json: () => Promise.resolve(answer.body) })
  })
}

function at(path) {
  window.history.pushState(null, '', path)
  return render(<App />)
}

const bookings = () => sent.filter((s) => s.url === '/api/bookings')
beforeEach(() => serve())

describe('front page', () => {
  it('opens on a lorry that does not fit, then a car that does', async () => {
    at('/')
    expect(await screen.findByText('It won’t fit')).toBeInTheDocument()
    await userEvent.click(screen.getByRole('radio', { name: 'Car' }))
    expect(await screen.findByText(/It fits, in lane/)).toBeInTheDocument()
    expect(window.location.search).toContain('vehicle=car')
    expect(screen.getByRole('img', { name: /Car deck from above.*yours/ })).toBeInTheDocument()
  })
  it('asks nothing until the measurements make sense', async () => {
    at('/?vehicle=car')
    await screen.findByText(/It fits/)
    const before = sent.length
    const length = screen.getByLabelText('Length')
    await userEvent.clear(length)
    await userEvent.type(length, '99')
    expect(screen.getByText(/Between 2.5 and 5.6 metres/)).toBeInTheDocument()
    expect(length).toBeInvalid()
    await new Promise((done) => setTimeout(done, 300))
    expect(sent.slice(before).filter((s) => s.body?.vehicle?.length_cm > 560)).toEqual([])
  })
  it('says so when the booking office cannot be reached', async () => {
    serve(() => null)
    at('/')
    expect(await screen.findByRole('alert')).toHaveTextContent('can’t reach the booking office')
  })
})

describe('sailings', () => {
  it('lists a day and links each sailing to booking', async () => {
    at('/sailings?day=2027-05-23')
    expect(await screen.findByRole('heading', { name: 'Sunday 23 May, Kilvarra to Hestray' })).toBeInTheDocument()
    const link = screen.getByRole('link', { name: /the 15:30 sailing/ })
    expect(link.getAttribute('href')).toContain('sailing=270523-3')
    expect(within(link.closest('li')).getByText('Lorry')).toHaveTextContent('no room')
  })
  it('keeps the day and route in the address', async () => {
    at('/sailings')
    await userEvent.click(await screen.findByRole('radio', { name: /Friday 14 May/ }))
    await userEvent.click(screen.getByRole('button', { name: 'Swap' }))
    expect(window.location.search).toBe('?day=2027-05-14&from=HES&to=KIL')
  })
  it('explains a day we do not sell', async () => {
    at('/sailings?day=2029-01-01')
    expect(await screen.findByRole('alert')).toHaveTextContent('60 days ahead')
  })
})

describe('booking', () => {
  async function fill() {
    await userEvent.type(screen.getByLabelText('Your name'), 'Sam Example')
    await userEvent.type(screen.getByLabelText('Email'), 'sam@example.org')
  }
  it('needs a sailing', async () => {
    at('/book')
    expect(await screen.findByText('Choose a sailing first.')).toBeInTheDocument()
  })
  it('points at the first mistake', async () => {
    at('/book?sailing=270513-3')
    await screen.findByText(/It fits/)
    await userEvent.click(screen.getByRole('button', { name: 'Book this place' }))
    expect(screen.getByText('Tell us who the booking is for')).toBeInTheDocument()
    await waitFor(() => expect(screen.getByLabelText('Your name')).toHaveFocus())
    expect(bookings()).toEqual([])
  })
  it('books and shows the reference and code', async () => {
    at('/book?sailing=270513-3&people=2')
    await screen.findByText(/It fits/)
    await fill()
    await userEvent.click(screen.getByRole('button', { name: 'Book this place' }))
    expect(await screen.findByText(contract.book_car.response.reference)).toBeInTheDocument()
    expect(screen.getByText(contract.book_car.response.code)).toBeInTheDocument()
    expect(bookings()[0].body).toEqual(contract.book_car.request)
  })
  it('offers standby when it does not fit', async () => {
    at('/book?sailing=270523-3&vehicle=lorry&people=2')
    await screen.findByText('It won’t fit')
    await fill()
    await userEvent.click(screen.getByRole('button', { name: 'Join standby' }))
    expect(await screen.findByText('You are on standby')).toBeInTheDocument()
    expect(bookings()[0].body).toEqual(contract.book_standby.request)
  })
  it('repeats the same key after a lost connection, and a new one after a refusal', async () => {
    let turn = 0
    serve((method, url, _body, usual) => {
      if (url !== '/api/bookings') return usual()
      turn += 1
      if (turn === 1) return null
      if (turn === 2) return { status: 409, body: contract.book_full.response }
      return usual()
    })
    at('/book?sailing=270513-3')
    await screen.findByText(/It fits/)
    await fill()
    for (const says of [/can’t reach/, /Somebody booked just before you/]) {
      await userEvent.click(screen.getByRole('button', { name: 'Book this place' }))
      expect(await screen.findByText(says)).toBeInTheDocument()
    }
    await userEvent.click(screen.getByRole('button', { name: 'Book this place' }))
    await screen.findByText('You have a place')
    const keys = bookings().map((b) => b.headers['Idempotency-Key'])
    expect(keys[0]).toBe(keys[1])
    expect(keys[2]).not.toBe(keys[1])
  })
  it('explains an unknown sailing', async () => {
    at('/book?sailing=nope')
    expect(await screen.findByRole('alert')).toHaveTextContent('There is no sailing with that number')
  })
  it('shows the other half of the crossing', async () => {
    at('/book?sailing=270513-3')
    await screen.findByText(/It fits/)
    expect(screen.getByRole('img', { name: /yours/ })).toBeInTheDocument()
    await userEvent.click(screen.getByRole('button', { name: 'Hestray to Outer Hesk' }))
    expect(screen.queryByRole('img', { name: /yours/ })).toBeNull()
  })
})

describe('your booking', () => {
  async function find({ reference, code }) {
    await userEvent.type(await screen.findByLabelText('Reference'), reference)
    await userEvent.type(screen.getByLabelText('Code'), code)
    await userEvent.click(screen.getByRole('button', { name: 'Find it' }))
  }
  it('cancels only after asking twice', async () => {
    at('/booking')
    await find(contract.book_car.response)
    await userEvent.click(await screen.findByRole('button', { name: 'Cancel this booking' }))
    expect(sent.some((s) => s.url.endsWith('/cancel'))).toBe(false)
    await userEvent.click(screen.getByRole('button', { name: 'Yes, cancel it' }))
    expect(await screen.findByRole('heading', { name: 'Cancelled' })).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Cancel this booking' })).toBeNull()
  })
  it('shows the place in the standby queue', async () => {
    at('/booking')
    await find(contract.book_standby.response)
    expect(await screen.findByText(/first in the queue/)).toBeInTheDocument()
  })
  it('does not say which half was wrong', async () => {
    at('/booking')
    await find({ reference: contract.book_car.response.reference, code: 'NOPE' })
    expect(await screen.findByText(/can't find a booking with that reference and code/)).toBeInTheDocument()
  })
})

it('has a page for addresses that do not exist', async () => {
  at('/nowhere')
  expect(screen.getByRole('heading', { level: 1 })).toHaveTextContent('Wrong pier')
  await waitFor(() => expect(document.title).toBe('Not found | Hestray Ferries'))
})
