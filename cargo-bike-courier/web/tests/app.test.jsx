import { act, render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it, vi } from 'vitest'
import contract from '../../contract/contract.json'
import App from '../src/App.jsx'

const R = contract.responses

/** Routes fetch('/api/...') to recorded responses from contract.json. */
function mockApi(overrides = {}) {
  const calls = []
  vi.spyOn(globalThis, 'fetch').mockImplementation(async (url, init = {}) => {
    const path = String(url).replace(/^\/api/, '').split('?')[0]
    const method = init.method ?? 'GET'
    calls.push({ path, method, init })
    const key = `${method} ${path}`
    let status = 200
    let body
    if (key in overrides) [status, body] = overrides[key]
    else if (path === '/slots') body = R.slots
    else if (key === 'POST /jobs') [status, body] = [201, R.booking]
    else if (path === `/jobs/${R.booking.code}`) body = R.booking
    else if (path === `/jobs/${contract.samples.on_its_way}`) body = R.track_on_its_way
    else if (path.startsWith('/jobs/') && method === 'GET') [status, body] = [404, R.track_not_found]
    else if (path === '/riders') body = R.riders
    else if (key === 'POST /riders/login') body = R.login
    else if (path === '/board') body = R.board_before
    else if (path === '/stats') body = R.stats
    else [status, body] = [500, { message: 'unexpected call' }]
    return new Response(JSON.stringify(body), { status, headers: { 'Content-Type': 'application/json' } })
  })
  return calls
}

function visit(path) {
  window.history.replaceState(null, '', path)
  return render(<App />)
}

describe('home', () => {
  it('leads with the hills and shows a real route', () => {
    visit('/')
    expect(screen.getByRole('heading', { level: 1 })).toHaveTextContent('Kelderby is steep')
    expect(screen.getByLabelText('Example route')).toHaveTextContent(/avoids Kirk Brow/)
    expect(screen.getByRole('link', { name: 'Send a parcel' })).toHaveAttribute('href', '/send')
    expect(screen.getByText(/neither is real/)).toBeInTheDocument()
  })

  it('navigates without a page load and marks the current page', async () => {
    visit('/')
    await userEvent.click(screen.getByRole('link', { name: 'Get a price' }))
    expect(window.location.pathname).toBe('/send')
    expect(screen.getByRole('link', { name: 'Send a parcel' })).toHaveAttribute('aria-current', 'page')
  })
})

describe('send a parcel', () => {
  it('prices the quote in the address and keeps it in sync', async () => {
    mockApi()
    visit('/send?from=station&to=heights&size=parcel&kg=4&speed=scheduled')
    const ticket = screen.getByRole('region', { name: 'Your price' })
    expect(ticket).toHaveTextContent('£19.82')
    await userEvent.click(screen.getByRole('radio', { name: /Express/ }))
    expect(window.location.search).toContain('speed=express')
    expect(ticket).not.toHaveTextContent('£19.82')
  })

  it('explains the detour it takes', () => {
    mockApi()
    visit('/send?from=station&to=brewery')
    expect(screen.getByText(/We avoid Kirk Brow/)).toBeInTheDocument()
  })

  it('lets the map set pickup then drop-off from the keyboard', async () => {
    mockApi()
    visit('/send')
    const map = screen.getByRole('group', { name: /Choose a place/ })
    within(map).getByRole('button', { name: /^Corn Market.*Set as pickup/ }).focus()
    await userEvent.keyboard('{Enter}')
    expect(window.location.search).toContain('from=market')
    within(map).getByRole('button', { name: /^Royal Infirmary.*Set as drop-off/ }).focus()
    await userEvent.keyboard('{Enter}')
    expect(window.location.search).toContain('to=infirmary')
  })

  it('shows an error summary instead of booking an incomplete form', async () => {
    const calls = mockApi()
    visit('/send')
    await userEvent.click(screen.getByRole('button', { name: 'Book this delivery' }))
    const summary = screen.getByRole('alert')
    expect(summary).toHaveTextContent('Choose a collection slot')
    expect(summary).toHaveTextContent('Enter who is sending it')
    expect(calls.some((c) => c.path === '/jobs')).toBe(false)
  })

  it('flags a weight that is too heavy for the size', async () => {
    mockApi()
    visit('/send?size=envelope&kg=1')
    const weight = screen.getByLabelText(/Weight in kg/)
    await userEvent.clear(weight)
    await userEvent.type(weight, '7')
    expect(weight).toHaveAttribute('aria-invalid', 'true')
    expect(screen.queryByRole('region', { name: 'Your price' })).toBeNull()
  })

  it('books with an idempotency key and opens the tracking page', async () => {
    vi.useFakeTimers({ toFake: ['Date'] })
    vi.setSystemTime(new Date(2026, 11, 12, 10, 40))
    const calls = mockApi()
    visit('/send?from=station&to=heights&size=parcel&kg=4&speed=scheduled')
    await userEvent.click(screen.getByRole('button', { name: /Mon 14 Dec/ }))
    await userEvent.click(await screen.findByRole('radio', { name: /08:00-10:00/ }))
    await userEvent.type(screen.getByLabelText('Sender'), 'Station Bike Hub')
    await userEvent.type(screen.getByLabelText('Recipient'), 'Nadia P.')
    await userEvent.click(screen.getByRole('button', { name: 'Book this delivery' }))
    await screen.findByText(/Keep this code/)
    const post = calls.find((c) => c.path === '/jobs' && c.method === 'POST')
    expect(post.init.headers['Idempotency-Key']).toMatch(/^web-[0-9a-f]{24}$/)
    expect(JSON.parse(post.init.body)).toMatchObject({ pickup: 'station', kg: 4, sender_name: 'Station Bike Hub' })
    expect(window.location.pathname).toBe(`/track/${R.booking.code}`)
    vi.useRealTimers()
  })

  it('reports a slot that filled up while the form was open', async () => {
    mockApi({ 'POST /jobs': [409, { error: 'slot_unavailable', message: 'that slot has just filled up; pick another' }] })
    visit('/send')
    const open = await screen.findAllByRole('radio', { name: /left/ })
    await userEvent.click(open[0])
    await userEvent.type(screen.getByLabelText('Sender'), 'Mills Florist')
    await userEvent.type(screen.getByLabelText('Recipient'), 'Ruth B.')
    await userEvent.click(screen.getByRole('button', { name: 'Book this delivery' }))
    expect(await screen.findByText(/just filled up/)).toBeInTheDocument()
  })
})

describe('tracking', () => {
  it('validates the code before asking the server', async () => {
    const calls = mockApi()
    visit('/track')
    await userEvent.type(screen.getByLabelText(/Tracking code/), 'SS-12345')
    await userEvent.click(screen.getByRole('button', { name: 'Track' }))
    expect(screen.getByText(/check for a typo/)).toBeInTheDocument()
    expect(calls).toHaveLength(0)
  })

  it('shows progress for a parcel on its way', async () => {
    mockApi()
    visit(`/track/${contract.samples.on_its_way}`)
    expect(await screen.findByRole('heading', { level: 1 })).toHaveTextContent('On its way')
    const steps = screen.getAllByRole('listitem').filter((li) => li.className.includes('timeline__step'))
    expect(steps.map((s) => s.className.match(/--(\w+)/)[1])).toEqual(['done', 'done', 'current', 'todo'])
    expect(screen.getByText('Aisha')).toBeInTheDocument()
  })

  it('explains an unknown code', async () => {
    mockApi()
    visit('/track/SS-ZZZZZ0')
    expect(await screen.findByRole('alert')).toHaveTextContent('no delivery has that tracking code')
  })
})

describe('riders and co-op', () => {
  it('signs a rider in and shows the board', async () => {
    mockApi()
    visit('/riders')
    await userEvent.selectOptions(await screen.findByLabelText('Rider'), String(R.login.rider.id))
    await userEvent.type(screen.getByLabelText('PIN'), '2468')
    await userEvent.click(screen.getByRole('button', { name: 'Sign in' }))
    expect(await screen.findByRole('heading', { name: /Morning, Tom/ })).toBeInTheDocument()
    expect(screen.getByRole('heading', { name: /Open jobs you can carry/ })).toHaveTextContent(String(R.board_before.open.length))
  })

  it('shows a wrong PIN without signing in', async () => {
    mockApi({ 'POST /riders/login': [401, R.login_failed] })
    visit('/riders')
    await userEvent.selectOptions(await screen.findByLabelText('Rider'), String(R.riders[0].id))
    await userEvent.type(screen.getByLabelText('PIN'), '0000')
    await userEvent.click(screen.getByRole('button', { name: 'Sign in' }))
    expect(await screen.findByRole('alert')).toHaveTextContent('do not match')
  })

  it('lists the weekly table from the stats endpoint', async () => {
    mockApi()
    visit('/co-op')
    const [table] = await screen.findAllByRole('table')
    const first = R.stats.leaderboard[0]
    expect(within(table).getByRole('rowheader', { name: first.name })).toBeInTheDocument()
    await act(async () => {})
  })

  it('says so when the API is down', async () => {
    vi.spyOn(globalThis, 'fetch').mockRejectedValue(new TypeError('offline'))
    visit('/co-op')
    await waitFor(() => expect(screen.getByRole('alert')).toHaveTextContent('could not reach'))
  })
})

it('has a helpful 404', () => {
  visit('/nowhere')
  expect(screen.getByRole('heading', { level: 1 })).toHaveTextContent('not on our map')
})
