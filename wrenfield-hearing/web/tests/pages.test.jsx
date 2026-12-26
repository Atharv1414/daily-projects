import { fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { beforeEach, expect, it, vi } from 'vitest'
import App from '../src/App.jsx'
import { checkDetails } from '../src/pages/Book.jsx'

const open = (address) => {
  window.history.pushState({}, '', address)
  render(<App />)
}

beforeEach(() => {
  localStorage.clear()
  sessionStorage.clear()
  vi.stubGlobal('fetch', vi.fn(() => Promise.reject(new Error('no server'))))
  window.scrollTo = vi.fn()
})

it('takes letters out of the front page as the age goes up', () => {
  open('/')
  const age = screen.getByRole('slider', { name: /Typical hearing/ })
  fireEvent.change(age, { target: { value: '20' } })
  expect(screen.getByText(/All \d+ sounds get through/)).toBeInTheDocument()
  fireEvent.change(age, { target: { value: '80' } })
  expect(screen.getByText(/Missing: .*th/)).toBeInTheDocument()
  expect(screen.getByText(/She said the fish shop shuts at six/)).toBeInTheDocument()
})

it('moves a point on the chart by keyboard and keeps it in the address', async () => {
  open('/listen#r=10.10.10.10.10.10&l=10.10.10.10.10.10')
  const point = screen.getByRole('slider', { name: 'Right ear, 4 kilohertz' })
  point.focus()
  await userEvent.keyboard('{ArrowDown}{PageDown}{ArrowUp}')
  expect(point).toHaveAttribute('aria-valuenow', '30')
  expect(window.location.hash).toBe('#r=10.10.10.10.30.10&l=10.10.10.10.10.10')
  await userEvent.keyboard('{End}')
  expect(point).toHaveAttribute('aria-valuetext', '110 decibels')
})

it('marks the example that is showing', async () => {
  open('/listen')
  expect(screen.getByRole('button', { name: 'Typical at 60' })).toHaveAttribute('aria-pressed', 'true')
  await userEvent.click(screen.getByRole('button', { name: 'Years of loud work' }))
  expect(screen.getByRole('button', { name: 'Typical at 60' })).toHaveAttribute('aria-pressed', 'false')
})

it('says so when the browser cannot play sounds', async () => {
  open('/listen')
  await userEvent.click(screen.getByRole('button', { name: 'Birdsong, through the chart' }))
  expect(screen.getByText(/can’t play the sounds/)).toBeInTheDocument()
})

it('offers only the people who do the visit asked for', () => {
  open('/book?service=tinnitus')
  const choices = within(screen.getByRole('combobox', { name: /Who with/ })).getAllByRole('option')
  expect(choices.map((o) => o.textContent)).toEqual(['Anyone who is free', 'Odile Fairweather'])
})

it('books a visit, then cancels it', async () => {
  const user = userEvent.setup()
  open('/book?service=check')
  const [time] = await screen.findAllByRole('radio', { name: /^\d\d:\d\d$/ })
  await user.click(time)
  await user.click(screen.getByRole('button', { name: 'Keep this time' }))
  await user.click(await screen.findByRole('button', { name: 'Book this visit' }))
  expect(screen.getByRole('alert')).toHaveTextContent('Please fix 3 things')
  await user.type(screen.getByLabelText('Your name'), 'Ada Finch')
  await user.type(screen.getByLabelText('Email'), 'ada@example.com')
  await user.type(screen.getByLabelText(/Mobile/), '07700 900123')
  await user.click(screen.getByRole('button', { name: 'Book this visit' }))
  expect(await screen.findByText(/You’re booked, Ada/)).toBeInTheDocument()
  expect(window.location.pathname).toMatch(/^\/visits\/WH/)
  await user.click(screen.getByRole('button', { name: 'Cancel it' }))
  await user.click(screen.getByRole('button', { name: 'Yes, cancel' }))
  await waitFor(() => expect(screen.getByRole('heading', { level: 1 })).toHaveTextContent('Cancelled'))
})

it('asks for the code when a visit is opened from another device', async () => {
  open('/visits/WHACDEFG')
  await userEvent.type(screen.getByLabelText('Code'), 'WRONG')
  await userEvent.click(screen.getByRole('button', { name: 'Find my visit' }))
  expect(await screen.findByRole('alert')).toHaveTextContent("We can't find a visit")
})

it('has a page for addresses that do not exist', () => {
  open('/nowhere')
  expect(screen.getByRole('heading', { level: 1 })).toHaveTextContent('Pardon?')
})

it('checks details as the API does', () => {
  expect(checkDetails({ name: ' ', email: 'a@b', phone: '123' })).toEqual({
    name: 'Enter your name', email: 'Enter an email address like name@example.com', phone: 'Enter a phone number with 10 to 13 digits',
  })
  expect(checkDetails({ name: 'Ada', email: 'a@b.uk', phone: '+44 (0)7700 900123' })).toEqual({})
})
