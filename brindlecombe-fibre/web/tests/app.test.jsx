import { render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import contract from '../../contract/contract.json'
import App from '../src/App.jsx'

const R = contract.responses
const S = contract.samples

function reply(body, status = 200) {
  return Promise.resolve({ ok: status < 400, status, json: () => Promise.resolve(body) })
}

/** Replays the responses recorded from the real API. */
function mockApi({ down = false, pledge = () => reply(R.pledge_created, 201) } = {}) {
  const calls = []
  globalThis.fetch = vi.fn((url, options = {}) => {
    calls.push({ url, options })
    if (down) return Promise.reject(new TypeError('offline'))
    const u = new URL(url, 'http://localhost')
    const path = u.pathname.replace(/^\/api/, '')
    if (path === '/town') return reply(R.town)
    if (path === '/plans') return reply(R.plans)
    if (path === '/areas/BC-03') return reply(R.area_station_hill)
    if (path === '/areas/BC-05') return reply(R.area_upper_brindle)
    if (path.startsWith('/areas/')) return reply({ error: 'not_found', message: 'There is no build area called BC-99.' }, 404)
    if (path === '/premises') {
      return u.searchParams.get('postcode') === S.postcode ? reply(R.premises_lookup) : reply(R.postcode_unknown, 404)
    }
    if (path === '/streets') return reply(R.street_search)
    if (path === '/schedule') return reply(R.schedule_before)
    if (path === '/timeline') return reply(R.timeline)
    if (path === '/pledges') return pledge(options)
    if (path.endsWith('/withdraw')) return reply({ error: 'unauthorised', message: 'That withdraw code does not match the pledge.' }, 401)
    return reply({ message: 'not mocked' }, 500)
  })
  return calls
}

function at(path) {
  window.history.pushState(null, '', path)
  return render(<App />)
}

beforeEach(() => {
  window.scrollTo = vi.fn()
  mockApi()
})

afterEach(() => {
  window.history.pushState(null, '', '/')
})

describe('home', () => {
  it('shows the headline, the map and the areas closest to building', async () => {
    at('/')
    expect(screen.getByRole('heading', { level: 1 })).toHaveTextContent('Your street decides')
    const map = await screen.findByRole('group', { name: /eight build areas/ })
    expect(within(map).getAllByRole('link')).toHaveLength(8)
    const league = screen.getByRole('heading', { name: 'Closest to the line' }).parentElement
    const rows = within(league).getAllByRole('listitem')
    expect(rows).toHaveLength(R.town.areas_detail.filter((a) => a.status === 'gathering').length)
    expect(rows[0]).toHaveTextContent('Station Hill')
    expect(rows[0]).toHaveTextContent('1 more pledge needed')
  })

  it('refuses a malformed postcode before calling the API', async () => {
    at('/')
    const user = userEvent.setup()
    await user.type(screen.getByLabelText('Your postcode'), 'BC2')
    await user.click(screen.getByRole('button', { name: 'Check my address' }))
    expect(screen.getByRole('alert')).toHaveTextContent('Enter a full postcode')
    expect(window.location.pathname).toBe('/')
  })

  it('puts the postcode in the address so a result can be shared', async () => {
    at('/')
    const user = userEvent.setup()
    await user.type(screen.getByLabelText('Your postcode'), S.postcode.replace(' ', '').toLowerCase())
    await user.click(screen.getByRole('button', { name: 'Check my address' }))
    expect(window.location.search).toBe(`?postcode=${encodeURIComponent(S.postcode)}`)
  })

  it('says so when the service cannot be reached', async () => {
    mockApi({ down: true })
    at('/')
    expect(await screen.findByRole('alert')).toHaveTextContent('could not reach the pledge service')
  })
})

describe('check and pledge', () => {
  const freePath = `/check?postcode=${encodeURIComponent(S.postcode)}&premise=${S.free_premise}`

  it('lists every address at the postcode and marks pledged ones', async () => {
    at(`/check?postcode=${encodeURIComponent(S.postcode)}`)
    const group = await screen.findByRole('group', { name: new RegExp(`Addresses at ${S.postcode}`) })
    expect(within(group).getAllByRole('radio')).toHaveLength(R.premises_lookup.premises.length)
    expect(within(group).getAllByText('Pledged').length).toBe(R.premises_lookup.premises.filter((p) => p.pledged).length)
  })

  it('explains an unknown postcode', async () => {
    at('/check?postcode=BC9%209ZZ')
    expect(await screen.findByRole('alert')).toHaveTextContent('not in the Brindlecombe build plan')
  })

  it('offers only home plans and previews that the pledge would trigger the build', async () => {
    at(freePath)
    const user = userEvent.setup()
    const plans = await screen.findByRole('group', { name: 'Which service would you take?' })
    expect(within(plans).getAllByRole('radio')).toHaveLength(3)
    await user.click(within(plans).getByLabelText(/Town 500/))
    expect(screen.getByRole('region', { name: 'What your pledge does' })).toHaveTextContent('tip Station Hill over both lines')
  })

  it('lists every problem when the form is incomplete', async () => {
    at(freePath)
    const user = userEvent.setup()
    await user.click(await screen.findByRole('button', { name: 'Pledge for this address' }))
    const summary = screen.getByRole('alert')
    expect(within(summary).getAllByRole('listitem')).toHaveLength(4)
    expect(screen.getByLabelText('Email')).toHaveAttribute('aria-invalid', 'true')
    expect(globalThis.fetch.mock.calls.some(([u]) => u === '/api/pledges')).toBe(false)
  })

  it('pledges with an idempotency key and shows the codes and the triggered build', async () => {
    const calls = mockApi()
    at(freePath)
    const user = userEvent.setup()
    await user.click(await screen.findByLabelText(/Town 500/))
    await user.type(screen.getByLabelText('Your name'), 'Sam Example')
    await user.type(screen.getByLabelText('Email'), 'sam@example.org')
    await user.click(screen.getByRole('checkbox'))
    await user.click(screen.getByRole('button', { name: 'Pledge for this address' }))
    const done = await screen.findByRole('status')
    expect(done).toHaveTextContent(R.pledge_created.reference)
    expect(done).toHaveTextContent(R.pledge_created.withdraw_code)
    expect(done).toHaveTextContent('booked for January 2027')
    const post = calls.find((c) => c.url === '/api/pledges')
    expect(post.options.headers['Idempotency-Key']).toMatch(/^web-[0-9a-f]{24}$/)
    expect(JSON.parse(post.options.body)).toMatchObject({ premise_id: S.free_premise, plan: 'town-500', consent: true })
  })

  it('shows the API message when someone has already pledged', async () => {
    mockApi({ pledge: () => reply(R.pledge_duplicate, 409) })
    at(freePath)
    const user = userEvent.setup()
    await user.click(await screen.findByLabelText(/Village 150/))
    await user.type(screen.getByLabelText('Your name'), 'Sam Example')
    await user.type(screen.getByLabelText('Email'), 'sam@example.org')
    await user.click(screen.getByRole('checkbox'))
    await user.click(screen.getByRole('button', { name: 'Pledge for this address' }))
    expect(await screen.findByRole('alert')).toHaveTextContent('already pledged')
  })

  it('does not offer a form for an address that has pledged', async () => {
    at(`/check?postcode=${encodeURIComponent(S.postcode)}&premise=${S.taken_premise}`)
    expect(await screen.findByText(/has already pledged/)).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Pledge for this address' })).toBeNull()
  })
})

describe('area, build plan and help pages', () => {
  it('shows both thresholds and one ribbon per street', async () => {
    at('/areas/BC-03')
    expect(await screen.findByRole('heading', { level: 1, name: 'Station Hill' })).toBeInTheDocument()
    const meters = screen.getAllByRole('meter')
    expect(meters).toHaveLength(2)
    expect(meters[0]).toHaveAttribute('aria-valuenow', String(Math.round(R.area_station_hill.take_up * 100)))
    const streets = screen.getByRole('heading', { name: 'Street by street' }).parentElement
    expect(within(streets).getAllByRole('listitem')).toHaveLength(R.area_station_hill.streets.length)
    expect(screen.getByText(/1 more needed/)).toBeInTheDocument()
  })

  it('handles an area that does not exist', async () => {
    at('/areas/BC-99')
    expect(await screen.findByRole('heading', { level: 1 })).toHaveTextContent('could not find that area')
  })

  it('lists booked months and draws the chosen area', async () => {
    at('/build?area=BC-05')
    const months = await screen.findByRole('heading', { name: 'Booked months' })
    expect(within(months.parentElement).getAllByRole('listitem')).toHaveLength(
      R.schedule_before.filter((m) => m.areas.length).length,
    )
    await waitFor(() => expect(screen.getByRole('img', { name: /Upper Brindle/ })).toBeInTheDocument())
    expect(screen.getByLabelText('Area')).toHaveValue('BC-05')
  })

  it('validates and reports withdrawals', async () => {
    at('/how-it-works')
    const user = userEvent.setup()
    await user.click(screen.getByRole('button', { name: 'Withdraw pledge' }))
    expect(screen.getByRole('alert')).toHaveTextContent('Enter your reference')
    await user.type(screen.getByLabelText('Pledge reference'), 'BF-7K3M9Q')
    await user.type(screen.getByLabelText('Withdraw code'), 'WRONG1')
    await user.click(screen.getByRole('button', { name: 'Withdraw pledge' }))
    expect(await screen.findByRole('alert')).toHaveTextContent('does not match')
  })

  it('has a page for wrong addresses', () => {
    at('/nowhere')
    expect(screen.getByRole('heading', { level: 1 })).toHaveTextContent('no signal')
  })
})
