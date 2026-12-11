import { act, render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import App from '../src/App.jsx'

function visit(hash, basket = []) {
  window.location.hash = hash
  return render(<App initialBasket={basket} />)
}

beforeEach(() => {
  window.localStorage.clear()
  window.scrollTo = vi.fn()
  window.matchMedia = (query) => ({ matches: query.includes('reduce'), media: query, addEventListener() {}, removeEventListener() {}, addListener() {}, removeListener() {} })
  window.IntersectionObserver = class { observe() {} unobserve() {} disconnect() {} }
})

const line = (slug, finishId, litres, price, qty = 1) => ({ key: `${slug}|${finishId}|${litres}`, slug, finishId, litres, price, qty })

describe('site', () => {
  it('home leads with the promise and links into the shop', () => {
    visit('#/')
    expect(screen.getByRole('heading', { level: 1 })).toHaveTextContent('Paint that knows which way your room faces.')
    expect(screen.getByRole('link', { name: 'Browse the colour card' })).toHaveAttribute('href', '#/colours')
    expect(screen.getByRole('link', { name: /Night Tide/ })).toHaveAttribute('href', '#/colour/night-tide')
    expect(screen.getByText(/not a real company/)).toBeInTheDocument()
  })

  it('unknown pages say so', () => {
    visit('#/paint-by-numbers')
    expect(screen.getByRole('heading', { level: 1 })).toHaveTextContent('We can’t find that page')
  })

  it('the colour card filters from the address and shows an empty state', async () => {
    const user = userEvent.setup()
    visit('#/colours?family=greens')
    expect(screen.getByText('4 colours')).toBeInTheDocument()
    await user.type(screen.getByRole('searchbox'), 'zzz')
    expect(screen.getByRole('heading', { name: 'No colours match' })).toBeInTheDocument()
    await user.click(screen.getByRole('button', { name: 'Show every colour' }))
    expect(screen.getByText('30 colours')).toBeInTheDocument()
  })

  it('a colour page adds the chosen tin and a tester to the basket', async () => {
    const user = userEvent.setup()
    visit('#/colour/pilot-cutter')
    expect(screen.getByRole('heading', { level: 1 })).toHaveTextContent('Pilot Cutter')
    await user.click(screen.getByRole('radio', { name: /Eggshell/ }))
    await user.selectOptions(screen.getByRole('combobox', { name: 'Size' }), '0.75')
    await user.click(screen.getByRole('button', { name: 'Add to basket' }))
    await user.click(screen.getByRole('button', { name: /Tester pot/ }))
    expect(screen.getByLabelText('2 items')).toBeInTheDocument()
    expect(screen.getByText(/A Pilot Cutter tester pot was added/)).toBeInTheDocument()
  })

  it('the light check warns when door and wall are too close in LRV', async () => {
    const user = userEvent.setup()
    visit('#/colour/fog-bell')
    await user.selectOptions(screen.getByRole('combobox', { name: 'Door and skirting' }), 'net-loft-white')
    expect(screen.getByText(/differ by only/)).toBeInTheDocument()
    await user.selectOptions(screen.getByRole('combobox', { name: 'Door and skirting' }), 'lamp-black')
    expect(screen.getByText(/easy to tell apart/)).toBeInTheDocument()
  })

  it('evening light shows the bulb choice', async () => {
    const user = userEvent.setup()
    visit('#/colour/thrift')
    expect(screen.queryByRole('radio', { name: /Warm white bulb/ })).not.toBeInTheDocument()
    await user.click(screen.getByRole('radio', { name: 'Evening lamps on' }))
    expect(screen.getByRole('radio', { name: /Warm white bulb/ })).toBeChecked()
  })

  it('the light check compares up to three colours from the address', async () => {
    const user = userEvent.setup()
    visit('#/light?c=fog-bell,sail-canvas')
    expect(screen.getAllByRole('listitem')).toHaveLength(2)
    await user.selectOptions(screen.getByRole('combobox', { name: 'Add a colour' }), 'gorse')
    expect(screen.getAllByRole('listitem')).toHaveLength(3)
    expect(screen.getByRole('combobox', { name: 'Add a colour' })).toBeDisabled()
    await user.click(screen.getByRole('button', { name: 'Remove Gorse' }))
    expect(screen.getAllByRole('listitem')).toHaveLength(2)
  })

  it('the calculator explains bad measurements and recovers', async () => {
    const user = userEvent.setup()
    visit('#/calculator?colour=samphire')
    expect(screen.getByRole('button', { name: 'Add these tins of Samphire' })).toBeInTheDocument()
    const length = screen.getByRole('spinbutton', { name: /Room length/ })
    await user.clear(length)
    expect(screen.getByRole('alert')).toHaveTextContent('Room length: Enter a number')
    expect(length).toHaveAttribute('aria-invalid', 'true')
    await user.type(length, '5')
    expect(screen.queryByRole('alert')).not.toBeInTheDocument()
  })

  it('the calculator puts the cheapest mix of tins in the basket', async () => {
    const user = userEvent.setup()
    visit('#/calculator?colour=samphire')
    expect(screen.getByRole('row', { name: /1 × 5 L \+ 1 × 1 L/ })).toHaveTextContent('£106.00')
    expect(screen.getByText('The mix saves £58.00.')).toBeInTheDocument()
    await user.click(screen.getByRole('button', { name: 'Add these tins of Samphire' }))
    expect(screen.getByLabelText('2 items')).toBeInTheDocument()
  })

  it('the basket changes quantities, shows the free-delivery gap and empties', async () => {
    const user = userEvent.setup()
    visit('#/basket', [line('gorse', 'chalk-matt', 1, 24, 1)])
    expect(screen.getByText('Spend £36.00 more for free standard delivery.')).toBeInTheDocument()
    await user.click(screen.getByRole('button', { name: /One more Gorse/ }))
    await user.click(screen.getByRole('button', { name: /One more Gorse/ }))
    await user.click(screen.getByRole('button', { name: /One more Gorse/ }))
    expect(screen.getByText('Standard delivery is free.')).toBeInTheDocument()
    await user.click(screen.getByRole('button', { name: /Remove/ }))
    expect(screen.getByRole('heading', { level: 1 })).toHaveTextContent('Your basket is empty')
  })

  it('checkout lists every problem, then places a demo order and empties the basket', async () => {
    const user = userEvent.setup()
    visit('#/checkout', [line('lugger-blue', 'eggshell', 0.75, 26, 2)])
    await user.click(screen.getByRole('button', { name: 'Place order (demo)' }))
    const summary = screen.getByRole('alert')
    expect(within(summary).getAllByRole('link').length).toBeGreaterThanOrEqual(5)
    await user.type(screen.getByLabelText('Full name'), 'Morwenna Pascoe')
    await user.type(screen.getByLabelText('Email'), 'morwenna@example.com')
    await user.type(screen.getByLabelText('Address line 1'), '4 Quay Hill')
    await user.type(screen.getByLabelText('Town or city'), 'Penzance')
    await user.type(screen.getByLabelText('Postcode'), 'hs1 2ab')
    expect(screen.getByText(/cost £8.00 more/)).toBeInTheDocument()
    await user.click(screen.getByRole('button', { name: 'Place order (demo)' }))
    expect(screen.getByRole('heading', { level: 1 })).toHaveTextContent('Thank you, Morwenna')
    expect(screen.getByText(/FPW-/)).toBeInTheDocument()
    expect(screen.getByLabelText('0 items')).toBeInTheDocument()
  })

  it('tester-only baskets can go by letterbox', () => {
    visit('#/checkout', [line('thrift', 'tester', 0.1, 4.5, 3)])
    expect(screen.getByRole('radio', { name: /Letterbox post/ })).toBeChecked()
  })

  it('moves focus to the page on navigation', async () => {
    visit('#/')
    await act(async () => {
      window.location.hash = '#/colours'
      window.dispatchEvent(new HashChangeEvent('hashchange'))
    })
    expect(document.activeElement).toBe(document.getElementById('main'))
    expect(document.title).toBe('The colour card · Fennick Paint Works')
  })
})
