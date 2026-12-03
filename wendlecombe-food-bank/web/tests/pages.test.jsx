import { render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it } from 'vitest'
import App from '../src/App.jsx'
import { contract, mockApi } from './mockApi.js'

function visit(path) {
  window.history.replaceState(null, '', path)
  return render(<App />)
}

async function signIn(user, token = contract.tokens.volunteer) {
  await user.type(screen.getByLabelText('Volunteer code'), token)
  await user.click(screen.getByRole('button', { name: 'Sign in' }))
  await screen.findByText(/Signed in as a/)
}

describe('public pages', () => {
  it('home shows ten shelf compartments and the needs list', async () => {
    mockApi()
    visit('/')
    const shelf = await screen.findByRole('list', { name: 'Stock on our shelves today' })
    expect(within(shelf).getAllByRole('listitem')).toHaveLength(10)
    const needs = contract.examples['/shelf'].needs
    for (const need of needs) expect(screen.getAllByText(need.label).length).toBeGreaterThan(0)
    expect(await screen.findByText(/emergency parcels in 12 weeks/)).toBeInTheDocument()
    expect(document.title).toBe('Home | Wendlecombe Food Bank')
  })

  it('shows a friendly error with a retry when the API is down', async () => {
    mockApi({ fail: true })
    visit('/')
    const alerts = await screen.findAllByRole('alert')
    expect(alerts[0]).toHaveTextContent(/could not reach/)
    expect(within(alerts[0]).getByRole('button', { name: 'Try again' })).toBeInTheDocument()
  })

  it('navigates between pages without a reload and marks the current link', async () => {
    mockApi()
    const user = userEvent.setup()
    visit('/')
    await user.click(screen.getByRole('link', { name: 'Get help' }))
    expect(window.location.pathname).toBe('/help')
    expect(screen.getByRole('heading', { level: 1 })).toHaveTextContent('Get help')
    expect(screen.getByRole('link', { name: 'Get help' })).toHaveAttribute('aria-current', 'page')
  })

  it('builds a shopping list that lives in the address bar', async () => {
    mockApi()
    const user = userEvent.setup()
    visit('/give')
    const boxes = await screen.findAllByRole('checkbox')
    await user.click(boxes[0])
    await user.click(boxes[1])
    expect(new URLSearchParams(window.location.search).get('list').split(',')).toHaveLength(2)
    const list = screen.getByRole('region', { name: 'Your shopping list' })
    expect(within(list).getAllByRole('listitem')).toHaveLength(2)
    await user.click(within(list).getAllByRole('button', { name: /Remove/ })[0])
    expect(within(list).getAllByRole('listitem')).toHaveLength(1)
  })

  it('restores a shared list and can show the full catalogue', async () => {
    mockApi()
    const user = userEvent.setup()
    visit('/give?list=tea,coffee,caviar')
    const list = await screen.findByRole('region', { name: 'Your shopping list' })
    expect(within(list).getAllByRole('listitem')).toHaveLength(2)
    await user.click(screen.getByRole('button', { name: 'Show everything we stock' }))
    expect(screen.getAllByRole('checkbox')).toHaveLength(contract.examples['/catalogue'].items.length)
  })

  it('parcel calculator scales with the household', async () => {
    const user = userEvent.setup()
    visit('/help')
    expect(screen.getByRole('row', { name: /Items in total/ })).toHaveTextContent('24')
    await user.click(screen.getByRole('button', { name: 'More children' }))
    expect(screen.getByRole('row', { name: /Items in total/ })).toHaveTextContent('30')
    await user.click(screen.getByRole('button', { name: 'Fewer adults' }))
    expect(screen.getByRole('button', { name: 'Fewer adults' })).toBeDisabled()
  })

  it('impact page draws charts and offers the numbers as a table', async () => {
    mockApi()
    visit('/impact')
    expect(await screen.findByRole('img', { name: 'Parcels packed per week' })).toBeInTheDocument()
    expect(screen.getByText('Show the numbers as a table')).toBeInTheDocument()
    expect(screen.getAllByRole('row')).toHaveLength(13)
  })

  it('unknown addresses get a helpful not-found page', () => {
    visit('/nowhere')
    expect(screen.getByRole('heading', { level: 1 })).toHaveTextContent('That shelf is empty')
  })
})

describe('volunteer desk', () => {
  it('refuses an unknown code', async () => {
    mockApi()
    const user = userEvent.setup()
    visit('/volunteer')
    await user.type(screen.getByLabelText('Volunteer code'), 'guess')
    await user.click(screen.getByRole('button', { name: 'Sign in' }))
    expect(await screen.findByText('That code was not recognised.')).toBeInTheDocument()
    expect(screen.getByLabelText('Volunteer code')).toHaveAttribute('aria-invalid', 'true')
  })

  it('packs a parcel from a referral', async () => {
    const fetchSpy = mockApi()
    const user = userEvent.setup()
    visit('/volunteer')
    await signIn(user)
    const code = contract.plan.request.voucher
    await user.click(await screen.findByRole('button', { name: new RegExp(code) }))
    expect(await screen.findByText(new RegExp(`of ${contract.plan.response.items_wanted} items`))).toBeInTheDocument()
    await user.click(screen.getByRole('button', { name: 'Pack this parcel' }))
    expect(await screen.findByText(contract.pack.response.id)).toBeInTheDocument()
    const posted = fetchSpy.mock.calls.find(([url, init]) => url === '/api/parcels' && init.method === 'POST')
    expect(JSON.parse(posted[1].body)).toEqual({ voucher: code, override_review: false })
    await user.click(screen.getByRole('button', { name: 'Mark as collected' }))
    expect(await screen.findByText(/is collected/)).toBeInTheDocument()
  })

  it('holds a frequent household until a coordinator approves', async () => {
    mockApi()
    const user = userEvent.setup()
    visit(`/volunteer?voucher=${contract.needs_review.request.voucher}`)
    await signIn(user, contract.tokens.coordinator)
    const alert = await screen.findByRole('alert')
    expect(alert).toHaveTextContent(/coordinator should talk to them/)
    await user.click(within(alert).getByRole('checkbox'))
    expect(await screen.findByRole('button', { name: 'Pack this parcel' })).toBeInTheDocument()
  })

  it('weigh-in sends an idempotency key and shows rejected lines', async () => {
    const fetchSpy = mockApi()
    const user = userEvent.setup()
    visit('/volunteer?tab=weigh')
    await signIn(user)
    await user.selectOptions(await screen.findByLabelText('Where it came from'), 'public')
    await user.type(screen.getByLabelText('Donor or collection point'), 'Drop-in donation')
    await user.selectOptions(screen.getByLabelText('Item 1'), 'uht-milk')
    await user.clear(screen.getByLabelText('How many'))
    await user.type(screen.getByLabelText('How many'), '6')
    await user.type(screen.getByLabelText('Best before'), '2027-02-14')
    await user.click(screen.getByRole('button', { name: 'Add to stock' }))
    expect(await screen.findByText(contract.donation.response.id)).toBeInTheDocument()
    const [, init] = fetchSpy.mock.calls.find(([url]) => url === '/api/donations')
    expect(init.headers['Idempotency-Key']).toMatch(/^web-/)
    expect(screen.getByText(/Not added to stock/)).toBeInTheDocument()
  })

  it('stock tab lists batches in date order with filters in the URL', async () => {
    mockApi()
    const user = userEvent.setup()
    visit('/volunteer?tab=stock')
    await signIn(user)
    const table = await screen.findByRole('table', { name: 'Batches in date order' })
    const first = contract.examples['/stock?expiring_within_days=30&page=1&page_size=25'].items[0]
    expect(within(table).getByText(first.id)).toBeInTheDocument()
    await user.click(screen.getByRole('tab', { name: 'Pack parcels' }))
    expect(window.location.search).toBe('')
    await waitFor(() => expect(screen.getByRole('tab', { name: 'Pack parcels' })).toHaveAttribute('aria-selected', 'true'))
  })
})
