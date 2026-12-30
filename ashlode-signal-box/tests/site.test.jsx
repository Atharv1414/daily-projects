import { act, render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import App from '../src/App.jsx'

const at = (path) => {
  window.history.replaceState(null, '', path)
  return render(<App />)
}
// jsdom has no layout, so it joins the words of a button's name without the spaces a browser gives them.
const lever = (n) => screen.getByRole('button', { name: new RegExp(`^Lever\\s*${n}(?!\\d)`) })

beforeEach(() => {
  window.scrollTo = vi.fn()
  window.localStorage.clear()
})

describe('the frame on the page', () => {
  it('explains a refusal in words, and moves nothing', async () => {
    at('/')
    await userEvent.click(lever(2))
    expect(lever(2)).toHaveAttribute('aria-pressed', 'false')
    expect(screen.getByText('Lever 2 will not move. First pull 5 (Lock on points 6) and 14 (Crossing gates).')).toBeInTheDocument()
  })

  it('moves a free lever and puts the frame in the address', async () => {
    at('/')
    for (const n of [14, 5, 2]) await userEvent.click(lever(n))
    expect(lever(2)).toHaveAttribute('aria-pressed', 'true')
    expect(window.location.search).toBe('?frame=2-5-14')
    expect(screen.getByRole('img', { name: /Clear: 2, Down home, main\. The crossing gates are shut/ })).toBeInTheDocument()
  })

  it('opens a shared frame, but not an unsafe one', () => {
    at('/?frame=3-5-6-14').unmount()
    at('/?frame=2-9')
    expect(lever(2)).toHaveAttribute('aria-pressed', 'false')
    expect(window.location.search).toBe('')
  })

  it('is walked with the arrow keys and worked with Enter', async () => {
    at('/')
    lever(9).focus()
    await userEvent.keyboard('{ArrowRight}{Enter}')
    expect(lever(10)).toHaveFocus()
    expect(lever(10)).toHaveAttribute('aria-pressed', 'true')
    await userEvent.keyboard('{End}')
    expect(lever(14)).toHaveFocus()
  })

  it('names the next lever when asked', async () => {
    at('/')
    await userEvent.click(screen.getByRole('checkbox', { name: /next/ }))
    await userEvent.click(screen.getByRole('button', { name: 'Empty wagons to the quarry' }))
    expect(screen.getByText(/Next lever: 6/)).toBeInTheDocument()
    await userEvent.click(lever(6))
    expect(screen.getByText(/Next lever: (5|14)/)).toBeInTheDocument()
  })
})

describe('the other pages', () => {
  it.each([['/shift', 'A Saturday morning'], ['/locking', 'What every lever needs'], ['/bells', 'Talking in bells'], ['/visit', 'Book a turn on the frame'], ['/nowhere', 'This line was lifted']])('%s', (path, title) => {
    at(path)
    expect(screen.getByRole('heading', { level: 1, name: title })).toBeInTheDocument()
  })

  it('shows every lever in the locking table with a working example', () => {
    at('/locking')
    const row = screen.getByRole('link', { name: /with lever 3 pulled$/ })
    expect(row).toHaveAttribute('href', '/?frame=3-5-6-14')
    expect(within(screen.getByRole('table')).getAllByRole('row')).toHaveLength(15)
  })

  it('reads a tapped bell code', async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true })
    at('/bells')
    const bell = screen.getByRole('button', { name: 'Tap the bell' })
    act(() => bell.click())
    act(() => vi.advanceTimersByTime(250))
    act(() => bell.click())
    act(() => vi.advanceTimersByTime(900))
    act(() => bell.click())
    act(() => vi.advanceTimersByTime(1600))
    expect(screen.getByText('2-1: Train out of section')).toBeInTheDocument()
    vi.useRealTimers()
  })

  it('sends focus to the mistakes on the booking form', async () => {
    at('/visit')
    await userEvent.click(screen.getByRole('button', { name: /^Book for/ }))
    expect(screen.getByRole('alert')).toHaveFocus()
    expect(screen.getByLabelText('Email')).toHaveAccessibleDescription('Enter an email address like jo@example.com.')
  })
})
