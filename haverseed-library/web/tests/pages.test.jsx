import { act, render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { beforeEach, describe, expect, it } from 'vitest'
import App from '../src/App.jsx'
import { addToBasket } from '../src/lib/basket.js'
import { setCard } from '../src/lib/card.js'
import { contract, mockApi } from './mockApi.js'

const varieties = contract.examples['/varieties']
const { member, librarian } = contract.cards

function open(path) {
  window.history.replaceState(null, '', path)
  render(<App />)
  return userEvent.setup()
}

beforeEach(() => {
  mockApi()
})

describe('home', () => {
  it('has a drawer for every variety and says what to sow', async () => {
    open('/')
    const cabinet = await screen.findByRole('list', { name: /seed cabinet/ })
    expect(within(cabinet).getAllByRole('link')).toHaveLength(varieties.length)
    expect(await screen.findByRole('heading', { name: 'Sow in March' })).toBeInTheDocument()
    expect(screen.getByRole('heading', { name: /varieties need a grower/ })).toHaveTextContent(
      String(contract.examples['/stats'].at_risk),
    )
  })
  it('offers another try when the library is unreachable', async () => {
    let down = true
    mockApi(() => {
      if (down) throw new TypeError('offline')
    })
    const user = open('/')
    expect(await screen.findByRole('alert')).toHaveTextContent('could not reach the library')
    down = false
    await user.click(screen.getByRole('button', { name: 'Try again' }))
    expect(await screen.findByRole('list', { name: /seed cabinet/ })).toBeInTheDocument()
  })
})

describe('catalogue', () => {
  it('filters from the address and writes filters back to it', async () => {
    const user = open('/seeds?crop=Tomato')
    const tomatoes = varieties.filter((v) => v.crop === 'Tomato').length
    expect(await screen.findAllByRole('article')).toHaveLength(tomatoes)
    await user.click(screen.getByRole('checkbox', { name: 'Needs growers' }))
    expect(window.location.search).toBe('?crop=Tomato&risk=1')
    await user.click(screen.getByRole('button', { name: 'Clear filters' }))
    expect(screen.getAllByRole('article')).toHaveLength(varieties.length)
  })
  it('explains an empty result', async () => {
    open('/seeds?q=pineapple')
    expect(await screen.findByText(/Nothing in the cabinet matches/)).toBeInTheDocument()
  })
  it('does not offer a variety with no packets', async () => {
    const none = varieties.find((v) => v.packets === 0)
    open(`/seeds?q=${encodeURIComponent(none.name)}`)
    expect(await screen.findByText('None to lend this season')).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: /Borrow a packet/ })).not.toBeInTheDocument()
  })
})

describe('a variety', () => {
  it('works out how many seeds to sow', async () => {
    open('/seeds/bronze-ferry')
    expect(await screen.findByRole('heading', { level: 1, name: 'Bronze Ferry' })).toBeInTheDocument()
    expect(screen.getByText(/Sow/, { selector: '.sowing__answer' })).toHaveTextContent(/Sow 1[3-9] seeds/)
  })
  it('follows a harvest back through the family', async () => {
    const user = open('/seeds/magpie-nell')
    const { batches } = contract.examples['/varieties/magpie-nell'].tree
    const founder = batches[0]
    const button = await screen.findByRole('button', { name: new RegExp(`2009, ${founder.garden}`) })
    button.focus()
    await user.keyboard('{Enter}')
    expect(screen.getByText('This is where it all began.')).toBeInTheDocument()
    expect(window.location.search).toBe(`?batch=${founder.id}`)
  })
  it('shows a helpful page for an unknown variety', async () => {
    open('/seeds/giant-beanstalk')
    expect(await screen.findByRole('heading', { name: 'This drawer is empty' })).toBeInTheDocument()
  })
})

describe('borrowing', () => {
  it('goes from basket to receipt', async () => {
    const spy = mockApi()
    contract.loan.request.varieties.forEach(addToBasket)
    const user = open('/borrow')
    const card = await screen.findByLabelText('Library card number')
    await user.type(card, 'nonsense{Enter}')
    expect(screen.getByRole('alert')).toHaveTextContent('look like HAV-FERN-2041')
    expect(card).toHaveFocus()
    await user.clear(card)
    await user.type(card, `${member.toLowerCase()}{Enter}`)
    await user.click(await screen.findByRole('button', { name: 'Borrow 2 packets' }))
    expect(await screen.findByRole('heading', { name: 'Your packets are set aside' })).toBeInTheDocument()
    const post = spy.mock.calls.find(([, init]) => init.method === 'POST')[1]
    expect(JSON.parse(post.body)).toEqual(contract.loan.request)
    expect(post.headers['idempotency-key']).toMatch(/^web-/)
    expect(screen.getByRole('link', { name: 'Basket 0' })).toBeInTheDocument()
  })
  it('repeats the same key after a lost connection', async () => {
    const keys = []
    mockApi((path, { method, key }) => {
      if (method !== 'POST') return undefined
      keys.push(key)
      if (keys.length === 1) throw new TypeError('offline')
      return undefined
    })
    setCard(member)
    addToBasket('lamplighter')
    const user = open('/borrow')
    const borrow = await screen.findByRole('button', { name: 'Borrow 1 packet' })
    await user.click(borrow)
    expect(await screen.findByRole('alert')).toBeInTheDocument()
    await user.click(screen.getByRole('button', { name: 'Borrow 1 packet' }))
    await screen.findByRole('heading', { name: 'Your packets are set aside' })
    expect(keys[0]).toBe(keys[1])
  })
  it('stops before the season allowance is passed', async () => {
    setCard(member)
    contract.over_allowance.request.varieties.forEach(addToBasket)
    const user = open('/borrow')
    expect(await screen.findByText('Take 1 packet out of your basket to borrow the rest.')).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Borrow 5 packets' })).toBeDisabled()
    await user.click(screen.getAllByRole('button', { name: /^Remove/ })[0])
    expect(screen.getByRole('button', { name: 'Borrow 4 packets' })).toBeEnabled()
  })
})

describe('my card', () => {
  it('checks the return form and judges crossing while you type', async () => {
    setCard(member)
    const spy = mockApi()
    const user = open('/card')
    await user.click(await screen.findByRole('button', { name: /Return seed.*Painted Drum/ }))
    const form = await screen.findByRole('form', { name: 'Return Painted Drum' })
    await user.click(within(form).getByRole('button', { name: 'Record this harvest' }))
    expect(within(form).getByLabelText('Packets of seed')).toHaveFocus()
    expect(within(form).getByText('Tell us whether another variety flowered nearby.')).toBeInTheDocument()
    await user.type(within(form).getByLabelText('Packets of seed'), '4')
    await user.type(within(form).getByLabelText('Plants the seed came from'), '12')
    await user.click(within(form).getByLabelText('Yes'))
    await user.type(within(form).getByLabelText('How far away, in metres?'), '60')
    expect(within(form).getByText(/Insects will have carried pollen/)).toBeInTheDocument()
    await user.click(within(form).getByLabelText(/I bagged/))
    expect(within(form).getByText(/This seed should come true/)).toBeInTheDocument()
    await user.click(within(form).getByLabelText(/I bagged/))
    await user.click(within(form).getByRole('button', { name: 'Record this harvest' }))
    expect(await screen.findByText(/Your Painted Drum is batch B2027-EXAMPLE2/)).toBeInTheDocument()
    const post = spy.mock.calls.find(([, init]) => init.method === 'POST')
    expect(post[0]).toBe(`/api/loans/${contract.return_crossed.loan}/returns`)
    expect(JSON.parse(post[1].body)).toMatchObject(contract.return_crossed.request)
  })
  it('forgets the card on request', async () => {
    setCard(member)
    const user = open('/card')
    await user.click(await screen.findByRole('button', { name: 'Put this card away' }))
    expect(screen.getByLabelText('Library card number')).toBeInTheDocument()
    expect(window.sessionStorage).toHaveLength(0)
  })
  it('gives a librarian the desk, where untested seed cannot be shelved', async () => {
    act(() => setCard(librarian))
    const spy = mockApi()
    const user = open('/card')
    await screen.findByRole('heading', { name: 'Waiting at the desk' })
    const [tested, untested] = await screen.findAllByRole('listitem')
    expect(within(tested).getByRole('button', { name: 'Put on the shelf' })).toBeEnabled()
    expect(within(untested).getByRole('button', { name: 'Put on the shelf' })).toBeDisabled()
    await user.type(within(untested).getByLabelText('Came up'), '51')
    await user.click(within(untested).getByRole('button', { name: 'Record test' }))
    expect(within(untested).getByRole('alert')).toHaveTextContent('at least 10 seeds')
    await user.clear(within(untested).getByLabelText('Came up'))
    await user.type(within(untested).getByLabelText('Came up'), '46')
    await user.click(within(untested).getByRole('button', { name: 'Record test' }))
    await waitFor(() => expect(spy.mock.calls.some(([url]) => url === '/api/batches/W26-02/tests')).toBe(true))
  })
})
