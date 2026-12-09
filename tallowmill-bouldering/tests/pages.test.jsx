import { render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it } from 'vitest'
import App from '../src/App.jsx'
import GradePyramid from '../src/components/GradePyramid.jsx'
import { pyramid } from '../src/lib/logbook.js'

const go = (hash) => {
  window.location.hash = hash
  return render(<App />)
}

describe('site', () => {
  it('home leads with the mill and links each circuit to the wall', () => {
    go('#/')
    expect(screen.getByRole('heading', { level: 1 })).toHaveTextContent('Climb where they used to pour the candles.')
    expect(screen.getByRole('link', { name: /6 yellow problems/ })).toHaveAttribute('href', '#/wall?circuit=yellow')
    expect(screen.getByText(/not a real climbing centre/)).toBeInTheDocument()
  })

  it('wall filters from the address and keeps state in it', async () => {
    const user = userEvent.setup()
    go('#/wall?circuit=black')
    expect(screen.getByRole('status')).toHaveTextContent('5 problems shown.')
    await user.click(screen.getByLabelText(/Red/))
    expect(window.location.hash).toContain('circuit=red')
    await user.selectOptions(screen.getByLabelText('Section'), 'cave')
    expect(window.location.hash).toContain('section=cave')
  })

  it('choosing a problem describes it and lets you log it', async () => {
    const user = userEvent.setup()
    go('#/wall?problem=SL-01')
    expect(screen.getByRole('heading', { level: 2, name: /Wick and Wax/ })).toBeInTheDocument()
    expect(screen.getByRole('img', { name: /SL-01 Wick and Wax/ })).toBeInTheDocument()
    await user.click(screen.getByRole('button', { name: /Flash/ }))
    expect(screen.getByRole('button', { name: /Flash/ })).toHaveAttribute('aria-pressed', 'true')
    expect(JSON.parse(localStorage.getItem('tallowmill-logbook-v1'))[0]).toMatchObject({ problem: 'SL-01', kind: 'flash' })
  })

  it('shows an empty state and a clear button when nothing matches', async () => {
    const user = userEvent.setup()
    go('#/wall?q=zzzz')
    expect(screen.getByText(/No problems match/)).toBeInTheDocument()
    await user.click(screen.getByRole('button', { name: 'Clear filters' }))
    expect(screen.getByRole('status')).toHaveTextContent('51 problems shown.')
  })

  it('logbook is empty at first, then summarises ticks and can be cleared after confirming', async () => {
    const user = userEvent.setup()
    const { unmount } = go('#/logbook')
    expect(screen.getByRole('heading', { name: 'Nothing logged yet' })).toBeInTheDocument()
    unmount()
    localStorage.setItem('tallowmill-logbook-v1', JSON.stringify([{ problem: 'CV-08', kind: 'send', date: '2026-12-05' }, { problem: 'SL-01', kind: 'flash', date: '2026-12-08' }]))
    go('#/logbook')
    expect(screen.getByText('Hardest send').nextSibling).toHaveTextContent('6B')
    expect(screen.getByRole('link', { name: 'Download as CSV' })).toHaveAttribute('download', 'tallowmill-logbook.csv')
    await user.click(screen.getByRole('button', { name: 'Clear logbook' }))
    await user.click(screen.getByRole('button', { name: 'Yes, clear it' }))
    expect(screen.getByRole('heading', { name: 'Nothing logged yet' })).toBeInTheDocument()
  })

  it('booking lists every problem in an error summary', async () => {
    const user = userEvent.setup()
    go('#/book')
    await user.clear(screen.getByLabelText('Adults'))
    await user.click(screen.getByRole('button', { name: 'Confirm booking' }))
    const alert = screen.getByRole('alert')
    expect(alert).toHaveTextContent('There are 5 problems')
    expect(within(alert).getByRole('link', { name: /Choose a session time/ })).toBeInTheDocument()
  })

  it('pyramid caption reads out the counts for screen readers', () => {
    render(<GradePyramid rows={pyramid([{ problem: 'SL-01', kind: 'flash', date: '2026-12-05' }])} />)
    expect(screen.getByRole('img')).toHaveAccessibleName(/Sends per grade/)
  })

  it('unknown pages say so', () => {
    go('#/campus')
    expect(screen.getByRole('heading', { level: 1 })).toHaveTextContent('stripped from the wall')
  })
})
