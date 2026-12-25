import { fireEvent, render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, beforeEach, expect, test, vi } from 'vitest'
import App from '../src/App.jsx'
import { mazeOn } from '../src/maze/day.js'
import { encodeWalk } from '../src/maze/walk.js'

beforeEach(() => {
  vi.useFakeTimers({ toFake: ['Date'], now: new Date('2026-12-25T09:00:00Z') })
  window.scrollTo = vi.fn()
  window.matchMedia = undefined
})
afterEach(() => vi.useRealTimers())

const open = (path) => {
  window.history.replaceState(null, '', path)
  return render(<App />)
}

test('on a closed day the front page shows the next open one', () => {
  open('/')
  expect(screen.getByText(/Closed for the holiday\. We open again on Sunday,? 27 December/)).toBeVisible()
  expect(screen.getByRole('list', { name: 'Choose a day' }).children).toHaveLength(7)
})

test('choosing a day changes the maze and the address', async () => {
  open('/')
  await userEvent.click(screen.getByRole('button', { name: /Sat 2 Jan/ }))
  expect(window.location.search).toBe('?date=2027-01-02')
  expect(screen.getByRole('img', { name: new RegExp(`with ${mazeOn('2027-01-02').shut.size} gates shut`) })).toBeVisible()
})

test('the way in is hidden until asked for', async () => {
  const { container } = open('/')
  expect(container.querySelector('.hero .plan__route')).toBeNull()
  await userEvent.click(screen.getByRole('button', { name: 'Show me the way in' }))
  expect(container.querySelector('.hero .plan__route--short')).not.toBeNull()
})

test('walking into a hedge says so and does not count as a step', () => {
  open('/walk?date=2026-12-27')
  const blocked = ['Up', 'Down', 'Left', 'Right'].filter((name) => !screen.getByText(/You can go/).textContent.includes(name.toLowerCase()))
  fireEvent.click(screen.getByRole('button', { name: blocked[0] }))
  expect(screen.getByText(/^Hedge/)).toBeVisible()
  expect(screen.getByText(/0 steps so far/)).toBeVisible()
})

test('a shared walk opens on its result', () => {
  const maze = mazeOn('2026-12-27')
  open(`/walk?date=2026-12-27&walk=${encodeWalk(maze.route)}`)
  expect(screen.getByRole('heading', { name: 'Somebody found the mound' })).toBeVisible()
  expect(screen.getByText(/Not one step wasted/)).toBeVisible()
})

test('a broken shared walk starts from the beginning', () => {
  open('/walk?date=2026-12-27&walk=123')
  expect(screen.getByText(/goes through a hedge/)).toBeVisible()
  expect(screen.getByText(/0 steps so far/)).toBeVisible()
})

test('shutting gates updates the figures', () => {
  open('/hedge')
  fireEvent.change(screen.getByRole('slider'), { target: { value: '20' } })
  expect(screen.getByRole('slider')).toHaveAttribute('aria-valuetext', expect.stringMatching(/^20 gates shut, \d+ steps/))
})

test('an empty booking lists what is missing, then a full one gives a ticket', async () => {
  const user = userEvent.setup()
  open('/book')
  await user.click(screen.getByRole('button', { name: 'Book this day' }))
  expect(within(screen.getByRole('alert')).getAllByRole('listitem')).toHaveLength(3)

  await user.click(screen.getByRole('button', { name: 'Month after' }))
  await user.click(screen.getByRole('button', { name: /Saturday,? 2 January/ }))
  await user.click(screen.getByRole('radio', { name: /10:00/ }))
  await user.click(screen.getByRole('button', { name: 'One more: Children, 4 to 15' }))
  await user.type(screen.getByLabelText('Name'), 'Ada')
  await user.type(screen.getByLabelText('Email'), 'ada@example.com')
  expect(screen.getByRole('complementary')).toHaveTextContent('£25.00')
  await user.click(screen.getByRole('button', { name: 'Book this day' }))
  expect(screen.getByRole('heading', { name: 'See you at the gate' })).toBeVisible()
  expect(screen.getByText('3 people')).toBeVisible()
})

test('a wrong address is a dead end with a way back', async () => {
  open('/nowhere')
  await userEvent.click(screen.getByRole('link', { name: 'Go back to the way in' }))
  expect(window.location.pathname).toBe('/')
  expect(document.title).toMatch(/^Turnagain:/)
})
