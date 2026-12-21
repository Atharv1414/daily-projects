import { act, render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { beforeEach, expect, it, vi } from 'vitest'
import App from '../src/App.jsx'

beforeEach(() => {
  window.scrollTo = vi.fn()
  localStorage.clear()
})
async function open(hash) {
  window.location.hash = hash
  await act(async () => { render(<App />) })
}

it('sets a visitor’s name in metal and prints it', async () => {
  const user = userEvent.setup()
  await open('#/')
  const name = screen.getByLabelText('Try it with your name')
  await user.clear(name)
  await user.type(name, 'Zoë')
  expect(screen.getByRole('img', { name: 'Metal type, upside down: Zoe' })).toBeInTheDocument()
  await user.click(screen.getByRole('button', { name: 'Printed' }))
  expect(screen.getByRole('img', { name: 'Printed: Zoe' })).toBeInTheDocument()
  expect(screen.getByRole('link', { name: 'Take it to the bench' })).toHaveAttribute('href', expect.stringContaining('l=Zoe'))
})

it('sets a line by keyboard and from the case, and keeps it in the address', async () => {
  const user = userEvent.setup()
  await open('#/bench')
  await user.click(screen.getByRole('textbox', { name: /line 1 of 4/ }))
  await user.keyboard('to{Enter}be')
  expect(screen.getByRole('textbox', { name: /line 2 of 4/ })).toHaveTextContent('be')
  await user.click(screen.getByRole('button', { name: /^A\s*,\s*capital\s*,\s*3\s*left/ }))
  expect(screen.getByRole('button', { name: /^A\s*,\s*capital\s*,\s*2\s*left/ })).toBeInTheDocument()
  expect(decodeURIComponent(window.location.hash)).toContain('l=to|beA||')
})

it('refuses the fifteenth e', async () => {
  const user = userEvent.setup()
  await open(`#/bench?l=${'e'.repeat(14)}`)
  await user.click(screen.getByRole('button', { name: /^e\s*,\s*0\s*left/ }))
  expect(screen.getByRole('status')).toHaveTextContent('Out of sorts')
})

it('will not print a loose job, even from a link', async () => {
  await open('#/proof?l=loose')
  expect(screen.getByRole('heading', { level: 1 })).toHaveTextContent('Nothing on the press')
  expect(screen.getByRole('link', { name: 'Go to the bench' })).toHaveAttribute('href', expect.stringContaining('l=loose'))
})

it('marks the right box when the wrong one is chosen', async () => {
  const user = userEvent.setup()
  await open('#/practice?drill=flip')
  const answers = within(screen.getByRole('group', { name: 'Your answer' }))
  const looks = screen.getByRole('img', { name: /It looks like/ }).getAttribute('aria-label').at(-2)
  await user.click(answers.getByRole('button', { name: looks }))
  expect(screen.getByRole('status')).toHaveTextContent(/^No, that was .\. In the stick it looks like/)
})

it('says so when no class fits', async () => {
  await open('#/classes?when=evening&level=set')
  expect(screen.getByRole('heading', { name: 'Nothing fits that' })).toBeInTheDocument()
})

it('handles a class and a page that do not exist', async () => {
  await open('#/book?class=falconry')
  expect(screen.getByRole('heading', { level: 1 })).toHaveTextContent('Which class?')
  await act(async () => { window.location.hash = '#/nowhere'; window.dispatchEvent(new HashChangeEvent('hashchange')) })
  expect(screen.getByRole('heading', { level: 1 })).toHaveTextContent('distributed')
})
