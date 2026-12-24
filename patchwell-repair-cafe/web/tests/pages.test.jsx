import { act, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { expect, it } from 'vitest'
import App from '../src/App.jsx'
import { navigate } from '../src/router.jsx'
import { contract, mockApi } from './mockApi.js'

const BOOK = '/book?item=toaster&part=lever&session=2027-01-23'

function open(path, override) {
  const api = mockApi(override)
  window.history.replaceState({}, '', path)
  render(<App />)
  return { api, user: userEvent.setup() }
}
const sent = (api, method) => api.mock.calls.filter(([, init]) => init.method === method)

it('the front page shows the record, the sessions and the next date', async () => {
  open('/')
  expect(screen.getByRole('heading', { level: 1 })).toHaveTextContent('Before you bin it, bring it.')
  expect(await screen.findByRole('row', { name: /Saturday 23 January/ })).toBeInTheDocument()
  expect(screen.getAllByText(contract.home.totals.fixed.toLocaleString('en-GB')).length).toBeGreaterThan(0)
  expect(screen.getByRole('link', { name: /Kettle: water gauge/ })).toHaveAttribute('href', '/mend?item=kettle&part=window')
})

it('the toaster comes apart with the slider', async () => {
  open('/')
  const slider = screen.getByRole('slider', { name: 'Take the toaster apart' })
  fireEvent.change(slider, { target: { value: '0' } })
  expect(slider).toHaveAttribute('aria-valuetext', 'In one piece')
  fireEvent.change(slider, { target: { value: '40' } })
  expect(slider).toHaveAttribute('aria-valuetext', '40% apart')
})

it('a server problem can be retried', async () => {
  let broken = true
  const { user } = open('/mend', () => (broken ? [500, { error: { message: 'The kettle tripped the hall' } }] : undefined))
  expect(await screen.findByRole('alert')).toHaveTextContent('The kettle tripped the hall')
  broken = false
  await user.click(screen.getByRole('button', { name: 'Try again' }))
  expect(await screen.findByRole('radio', { name: 'toaster' })).toBeChecked()
})

it('losing the network says so in plain words', async () => {
  open('/mend', () => { throw new TypeError('Failed to fetch') })
  expect(await screen.findByRole('alert')).toHaveTextContent("We can't reach the workshop")
})

it('picking a symptom gives odds, and keeps the choice in the address', async () => {
  const { user } = open('/mend?item=kettle')
  await user.click(await screen.findByRole('radio', { name: /hums but never boils/ }))
  expect(screen.getByRole('heading', { level: 2 })).toHaveTextContent('It sounds like the sealed element')
  expect(screen.getByText('Hardly ever.')).toBeInTheDocument()
  expect(window.location.search).toBe('?item=kettle&part=element')
  expect(screen.getByRole('link', { name: 'Book a bench' })).toHaveAttribute('href', '/book?item=kettle&part=element')
})

it('pressing a part of the drawing does the same', async () => {
  open('/mend?item=chair')
  await screen.findByRole('radio', { name: 'dining chair' })
  fireEvent.click(document.querySelector('[data-part="legs"]'))
  expect(screen.getByRole('radio', { name: 'It wobbles' })).toBeChecked()
})

it('only things that plug in mention the safety test', async () => {
  open('/mend?item=jumper&part=elbow')
  await screen.findByText(/It sounds like the elbow/)
  expect(screen.queryByText('Safety')).not.toBeInTheDocument()
})

it('an unknown item in the address falls back to the first', async () => {
  open('/mend?item=piano&part=lid')
  expect(await screen.findByRole('radio', { name: 'toaster' })).toBeChecked()
})

it('booking without a fault sends you to find one', async () => {
  open('/book')
  expect(await screen.findByRole('link', { name: /Show us what/ })).toHaveAttribute('href', '/mend')
})

it('booking asks for a name before it sends anything', async () => {
  const { api, user } = open(BOOK)
  await user.click(await screen.findByRole('button', { name: 'Book this bench' }))
  const name = screen.getByLabelText('Your first name')
  expect(name).toBeInvalid()
  expect(name).toHaveFocus()
  expect(name).toHaveAccessibleDescription(/what to call you/)
  expect(sent(api, 'POST')).toHaveLength(0)
})

it('a booking ends in a ticket with its code', async () => {
  const { api, user } = open(BOOK)
  await user.click(await screen.findByRole('radio', { name: '11am' }))
  await user.type(screen.getByLabelText('Your first name'), 'Marguerite')
  await user.click(screen.getByRole('button', { name: 'Book this bench' }))
  expect(await screen.findByRole('heading', { name: 'See you there, Marguerite' })).toBeInTheDocument()
  expect(screen.getByText(contract.booking.response.token)).toBeInTheDocument()
  const body = JSON.parse(sent(api, 'POST')[0][1].body)
  expect(body).toEqual({ session: '2027-01-23', item: 'toaster', part: 'lever', start: '11:00', name: 'Marguerite', note: '' })
  expect(window.location.search).toBe('')
})

it('sending again after a lost reply uses the same key, and a changed answer does not', async () => {
  let drop = true
  const { api, user } = open(BOOK, (path, { method }) => {
    if (method === 'POST' && drop) throw new TypeError('Failed to fetch')
    return undefined
  })
  await user.type(await screen.findByLabelText('Your first name'), 'Kit')
  const button = screen.getByRole('button', { name: 'Book this bench' })
  await user.click(button)
  await screen.findByRole('alert')
  await user.click(button)
  await waitFor(() => expect(sent(api, 'POST')).toHaveLength(2))
  await user.type(screen.getByLabelText('Your first name'), 'ty')
  drop = false
  await user.click(button)
  await screen.findByRole('heading', { name: 'See you there, Kitty' })
  const keys = sent(api, 'POST').map(([, init]) => init.headers['idempotency-key'])
  expect(keys[0]).toBe(keys[1])
  expect(keys[2]).not.toBe(keys[0])
})

it('when the time has just gone, the others are one press away', async () => {
  const { user } = open(`${BOOK}&start=11:00`)
  await user.type(await screen.findByLabelText('Your first name'), 'Too Late')
  await user.click(screen.getByRole('button', { name: 'Book this bench' }))
  const alert = await screen.findByRole('alert')
  expect(alert).toHaveFocus()
  await user.click(within(alert).getByRole('button', { name: '11.30am' }))
  expect(screen.getByRole('radio', { name: '11.30am' })).toBeChecked()
  expect(screen.queryByRole('alert')).not.toBeInTheDocument()
})

it('a ticket can be found, and a wrong code explains itself', async () => {
  const { user } = open('/ticket')
  await user.type(screen.getByLabelText('Ticket number'), 'pc-4417')
  await user.type(screen.getByLabelText('Code'), 'WREN-0000')
  await user.click(screen.getByRole('button', { name: 'Find my ticket' }))
  expect(await screen.findByRole('alert')).toHaveTextContent("don't match a booking")
  await user.clear(screen.getByLabelText('Code'))
  await user.type(screen.getByLabelText('Code'), 'wren-7k2m')
  await user.click(screen.getByRole('button', { name: 'Find my ticket' }))
  expect(await screen.findByText(/Desk lamp: springs and arm/)).toBeInTheDocument()
})

it('cancelling asks first, then forgets the ticket', async () => {
  sessionStorage.setItem('ticket', JSON.stringify({ ref: 'PC-4417', code: 'WREN-7K2M' }))
  const { api, user } = open('/ticket')
  await user.click(await screen.findByRole('button', { name: /I can.t come/ }))
  await user.click(screen.getByRole('button', { name: 'Keep it' }))
  expect(sent(api, 'DELETE')).toHaveLength(0)
  await user.click(screen.getByRole('button', { name: /I can.t come/ }))
  await user.click(screen.getByRole('button', { name: 'Cancel my booking' }))
  expect(await screen.findByRole('heading', { name: 'Cancelled' })).toBeInTheDocument()
  expect(sessionStorage.getItem('ticket')).toBeNull()
})

it('a remembered ticket that no longer exists goes back to the form', async () => {
  sessionStorage.setItem('ticket', JSON.stringify({ ref: 'PC-9999', code: 'WREN-7K2M' }))
  open('/ticket')
  expect(await screen.findByLabelText('Ticket number')).toBeInTheDocument()
})

it('the ledger searches as you type and follows links back', async () => {
  const { user } = open('/ledger')
  const box = screen.getByRole('searchbox', { name: 'Search the notes' })
  await screen.findByText(/entries, page 1/)
  await user.type(box, 'moth')
  await waitFor(() => expect(window.location.search).toBe('?q=moth'))
  expect(await screen.findByText(new RegExp(`^${contract.ledger_moth.total} entries`))).toBeInTheDocument()
  // The link in the header clears the search, and the box must not put it back.
  await act(async () => navigate('/ledger'))
  expect(box).toHaveValue('')
  await new Promise((done) => setTimeout(done, 350))
  expect(window.location.search).toBe('')
})

it('an empty search offers a way out', async () => {
  const { user } = open('/ledger?q=xylophone')
  expect(await screen.findByText('Nothing matches')).toBeInTheDocument()
  await user.click(screen.getByRole('button', { name: /start again/ }))
  expect(await screen.findByText(/entries, page 1/)).toBeInTheDocument()
})

it('choosing another thing clears the part', async () => {
  const { user } = open('/ledger?item=lamp&part=holder')
  await screen.findByRole('option', { name: 'Kettle' })
  await user.selectOptions(screen.getByLabelText('Thing'), 'kettle')
  expect(window.location.search).toBe('?item=kettle')
})

it('the bench needs the right code', async () => {
  const { user } = open('/bench')
  await user.type(screen.getByLabelText('Bench code'), 'wrong')
  await user.click(screen.getByRole('button', { name: 'Open the board' }))
  expect(await screen.findByRole('alert')).toHaveTextContent("isn't right")
  expect(screen.getByLabelText('Bench code')).toBeInvalid()
})

it('a job goes from waiting to the ledger', async () => {
  sessionStorage.setItem('bench', JSON.stringify(contract.bench_token))
  const { api, user } = open('/bench')
  const job = contract.board.people[0].slots.find((s) => s.job).job.name
  await user.click(await screen.findByRole('button', { name: new RegExp(`Start ${job}.s job at 10am`) }))
  await user.click(await screen.findByRole('button', { name: new RegExp(`Finish ${job}.s job`) }))
  await user.click(screen.getByRole('button', { name: 'Put it in the ledger' }))
  expect(screen.getByRole('alert')).toHaveTextContent('Choose how it went')
  await user.click(screen.getByRole('radio', { name: 'Mended' }))
  await user.type(screen.getByLabelText(/What was it/), 'Darned in green')
  await user.click(screen.getByRole('button', { name: 'Put it in the ledger' }))
  await waitFor(() => expect(screen.getByText(/1 done/)).toBeInTheDocument())
  expect(JSON.parse(sent(api, 'POST').at(-1)[1].body)).toEqual({ outcome: 'fixed', note: 'Darned in green' })
})

it('moving to another page moves focus to it', async () => {
  const { user } = open('/')
  await user.click(screen.getByRole('link', { name: 'Fix ledger' }))
  expect(screen.getByRole('main')).toHaveFocus()
  expect(document.title).toMatch(/^Fix ledger/)
})

it('an unknown address gets a helpful page', () => {
  open('/sewing')
  expect(screen.getByRole('heading', { level: 1 })).toHaveTextContent('a bit missing')
})
