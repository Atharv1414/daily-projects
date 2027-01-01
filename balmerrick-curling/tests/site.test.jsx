import { fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import App from '../src/App.jsx'

const at = (path) => {
  window.history.replaceState(null, '', path)
  return render(<App />)
}

beforeEach(() => {
  window.localStorage.clear()
  window.scrollTo = vi.fn()
  window.matchMedia = (query) => ({ matches: query.includes('reduced-motion'), addEventListener() {}, removeEventListener() {} })
  vi.stubGlobal('IntersectionObserver', class { observe() {} unobserve() {} disconnect() {} })
})

describe('throwing', () => {
  it('tells you the result, and keeps the shot in the address', async () => {
    at('/')
    fireEvent.change(screen.getByRole('slider', { name: /Broom/ }), { target: { value: '-1.3' } })
    fireEvent.change(screen.getByRole('slider', { name: /Weight/ }), { target: { value: '2.15' } })
    expect(window.location.search).toContain('broom=-1.3')
    await userEvent.click(screen.getByRole('button', { name: 'Throw the stone' }))
    expect(screen.getByRole('status')).toHaveTextContent(/Made it\. Your stone stopped 0\.\d+ m from the middle\. Red scores 1\./)
  })

  it('puts the stones back when the shot is changed', async () => {
    at('/play?s=hit-and-stay')
    await userEvent.click(screen.getByRole('button', { name: 'Throw the stone' }))
    expect(screen.getByRole('button', { name: 'Throw again' })).toBeVisible()
    await userEvent.click(screen.getByRole('radio', { name: /Anticlockwise/ }))
    expect(screen.getByRole('status')).toHaveTextContent('As it stands: Yellow scores 1.')
  })

  it('ticks off a situation once it is made, and remembers', async () => {
    const page = at('/play?s=hit-and-stay&broom=-0.8&speed=2.275&turn=in&sweep=0')
    await userEvent.click(screen.getByRole('button', { name: 'Throw the stone' }))
    expect(screen.getByRole('link', { name: 'Hit and stay, made' })).toBeVisible()
    page.unmount()
    at('/play')
    expect(screen.getByRole('link', { name: 'Hit and stay, made' })).toBeVisible()
  })

  it('lets the skip set up a shot that works', async () => {
    at('/play?s=the-raise')
    await userEvent.click(screen.getByRole('button', { name: 'Ask the skip' }))
    await userEvent.click(await screen.findByRole('button', { name: 'Set up this shot' }, { timeout: 15_000 }))
    await userEvent.click(screen.getByRole('button', { name: 'Throw the stone' }))
    expect(screen.getByText('Made it.')).toBeVisible()
  }, 20_000)
})

describe('the other pages', () => {
  it('changes where the stone stops as the ice wears', () => {
    at('/ice?hours=0')
    const before = screen.getByRole('status').textContent
    fireEvent.change(screen.getByRole('slider'), { target: { value: '7' } })
    expect(screen.getByRole('status').textContent).not.toBe(before)
    expect(window.location.search).toBe('?hours=7')
  })

  it('shows one team at a time', async () => {
    at('/league')
    expect(screen.getAllByRole('article')).toHaveLength(12)
    await userEvent.click(within(screen.getByRole('region', { name: 'League table' })).getByRole('link', { name: 'Gow' }))
    expect(screen.getAllByRole('article')).toHaveLength(4)
    expect(screen.getByRole('heading', { name: 'Team Gow' })).toBeVisible()
  })

  it('lists what is missing from a booking and moves to it', async () => {
    at('/try')
    await userEvent.click(screen.getByRole('button', { name: /Book for/ }))
    const alert = await screen.findByRole('alert')
    await waitFor(() => expect(alert).toHaveFocus())
    expect(alert).toHaveTextContent('4 things need another look')
    await userEvent.click(within(alert).getByRole('link', { name: /look out for/ }))
    expect(screen.getByRole('textbox', { name: 'Name' })).toHaveFocus()
  })

  it('has somewhere to go from an address that does not exist', () => {
    at('/nowhere')
    expect(screen.getByRole('heading', { level: 1 })).toHaveTextContent('through the back')
  })
})
