import { act, render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import App from '../src/App.jsx'
import { weekLabel } from '../src/lib/format.js'
import { contract, mockApi } from './mockApi.js'

function visit(path) {
  window.history.replaceState({}, '', path)
  return render(<App />)
}

beforeEach(() => {
  window.scrollTo = vi.fn()
})
afterEach(() => vi.unstubAllGlobals())

describe('home', () => {
  it('explains board-based pricing with two live examples', () => {
    visit('/')
    expect(screen.getByRole('heading', { level: 1 })).toHaveTextContent('Draw it.')
    expect(screen.getByRole('heading', { name: /2,960 mm/ })).toBeInTheDocument()
    expect(screen.getByRole('heading', { name: /2,990 mm/ })).toBeInTheDocument()
    expect(screen.getByText(/invented for a portfolio project/)).toBeInTheDocument()
  })
})

describe('designer', () => {
  it('prices the sample drawing and keeps it in the address bar', async () => {
    visit('/design')
    expect(screen.getByText(/We can make this/)).toBeInTheDocument()
    expect(screen.getByTestId('total')).toHaveTextContent('£1,098.00')
    const user = userEvent.setup()
    await user.click(screen.getByRole('radio', { name: /American black walnut/ }))
    expect(window.location.search).toContain('timber=walnut')
    expect(screen.getByTestId('total')).not.toHaveTextContent('£1,098.00')
  })

  it('shows problems next to the field and blocks saving', async () => {
    visit('/design?shape=straight&runs=2400x620&cut=sink-inset.0.500&pc=S1+2HE')
    expect(screen.getByText('1 thing to fix')).toBeInTheDocument()
    const offset = screen.getByLabelText('Centre from left or corner end')
    expect(offset).toHaveAttribute('aria-invalid', 'true')
    expect(screen.getByRole('button', { name: 'Save quote' })).toBeDisabled()
    const user = userEvent.setup()
    await user.clear(offset)
    await user.type(offset, '1200')
    expect(screen.getByText(/We can make this/)).toBeInTheDocument()
  })

  it('refuses fitting outside zone A', async () => {
    visit('/design?shape=straight&runs=2400x620&pc=OX4+1AA')
    const user = userEvent.setup()
    await user.click(screen.getByRole('checkbox', { name: /Template and fit/ }))
    expect(screen.getAllByText(/fitters only cover delivery zone A/).length).toBeGreaterThan(0)
  })

  it('adds and removes cut-outs', async () => {
    visit('/design?shape=straight&runs=3000x620&pc=S1+2HE')
    const user = userEvent.setup()
    await user.click(screen.getByRole('button', { name: 'Add a cut-out' }))
    expect(screen.getByLabelText('Cut-out 1')).toHaveValue('hob')
    expect(window.location.search).toContain('cut=hob.0.1500')
    await user.click(screen.getByRole('button', { name: 'Remove cut-out 1' }))
    expect(screen.queryByLabelText('Cut-out 1')).not.toBeInTheDocument()
  })

  it('validates the save form, then saves and opens the quote', async () => {
    const fetch = mockApi()
    visit('/design')
    const user = userEvent.setup()
    await user.click(screen.getByRole('button', { name: 'Save quote' }))
    expect(screen.getByText('Tell us who the quote is for')).toBeInTheDocument()
    expect(fetch).not.toHaveBeenCalled()
    await user.type(screen.getByLabelText('Your name'), 'Priya Shah')
    await user.type(screen.getByLabelText('Email'), 'priya@example.com')
    await user.click(screen.getByRole('button', { name: 'Save quote' }))
    await waitFor(() => expect(window.location.pathname).toBe(`/quote/${contract.new_ref}`))
    const [, init] = fetch.mock.calls[0]
    expect(JSON.parse(init.body).customer).toEqual({ name: 'Priya Shah', email: 'priya@example.com' })
  })

  it('explains a stale revision instead of overwriting', async () => {
    mockApi()
    visit('/design?shape=l&runs=3200x620,2100x620&cut=sink-inset.0.1300&pc=S11+8YA&ref=AJ-N3WQ7E&rev=1')
    expect(screen.getByRole('heading', { name: 'Save as revision 2 of AJ-N3WQ7E' })).toBeInTheDocument()
    const user = userEvent.setup()
    await user.click(screen.getByRole('button', { name: 'Save revision' }))
    expect(await screen.findByRole('alert')).toHaveTextContent(/newer revision/)
  })
})

describe('quote and booking', () => {
  it('shows the saved quote with its revisions and the diary', async () => {
    mockApi()
    visit(`/quote/${contract.sample_ref}`)
    expect(await screen.findByRole('heading', { name: 'Your worktop, Sam' })).toBeInTheDocument()
    expect(screen.getByText(/revision 2/)).toBeInTheDocument()
    const history = screen.getByRole('region', { name: 'Revisions' })
    expect(within(history).getAllByRole('listitem')).toHaveLength(2)
    const diary = await screen.findByRole('group', { name: 'Choose your workshop week' })
    const radios = within(diary).getAllByRole('radio')
    expect(radios).toHaveLength(12)
    expect(radios.filter((r) => r.disabled).length).toBeGreaterThan(2)
  })

  it('books a week', async () => {
    mockApi()
    visit(`/quote/${contract.sample_ref}`)
    const user = userEvent.setup()
    const week = contract.booking.week_start
    const radio = await screen.findByRole('radio', { name: new RegExp(`^${weekLabel(week)}`) })
    await user.click(radio)
    await user.click(screen.getByRole('button', { name: /Book the week of/ }))
    expect(await screen.findByText(/booked for the week beginning/)).toBeInTheDocument()
  })

  it('recovers when the week fills up first', async () => {
    const fetch = mockApi({ bookingStatus: 409 })
    visit(`/quote/${contract.sample_ref}`)
    const user = userEvent.setup()
    const open = (await screen.findAllByRole('radio')).find((r) => !r.disabled)
    await user.click(open)
    await user.click(screen.getByRole('button', { name: /Book the week of/ }))
    expect(await screen.findByRole('alert')).toHaveTextContent(/just taken the last hours/)
    const posts = fetch.mock.calls.filter(([, init]) => init?.method === 'POST')
    expect(posts[0][1].headers['Idempotency-Key']).toMatch(/.{8,}/)
  })

  it('handles an unknown reference and a network failure', async () => {
    mockApi()
    const { unmount } = visit('/quote/AJ-NOPE99')
    expect(await screen.findByRole('heading', { name: 'We cannot find that quote' })).toBeInTheDocument()
    unmount()
    mockApi({ fail: true })
    visit('/workshop')
    expect(await screen.findByRole('alert')).toHaveTextContent(/could not reach the workshop/)
  })
})

describe('other pages', () => {
  it('lists the timbers with hardness', () => {
    visit('/timbers')
    expect(screen.getAllByRole('meter')).toHaveLength(4)
  })

  it('shows the diary on the lead-times page', async () => {
    mockApi()
    visit('/workshop')
    expect(await screen.findByText(/Earliest week we can start/)).toHaveTextContent('28 Dec')
  })

  it('has a helpful 404', async () => {
    visit('/no-such-page')
    await act(async () => {})
    expect(screen.getByRole('heading', { name: 'That page is an offcut' })).toBeInTheDocument()
    expect(document.title).toBe('Page not found · Ashgrove Joinery')
  })
})
