import { act, render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import App, { resolve } from '../src/App.jsx'
import { resetBasket } from '../src/lib/store.js'

async function visit(hash) {
  window.location.hash = hash
  await act(async () => {
    window.dispatchEvent(new HashChangeEvent('hashchange'))
  })
}

beforeEach(async () => {
  vi.useFakeTimers({ shouldAdvanceTime: true, toFake: ['Date'] })
  vi.setSystemTime(new Date('2026-12-18T12:07:00Z')) // a Friday lunchtime in Exeter
  resetBasket()
  await visit('#/')
})
afterEach(() => vi.useRealTimers())

describe('routing', () => {
  it('resolves routes and falls back to not found', () => {
    expect(resolve('/build')[1]).toBe('Build a bowl')
    expect(resolve('/menu/extra')[1]).toBe('Page not found')
  })

  it.each([
    ['#/', /Mediterranean salads, piled your way/],
    ['#/menu', 'Menu'],
    ['#/build', 'Build a bowl'],
    ['#/lunch-plans', 'Lunch plans'],
    ['#/visit', 'Find us'],
    ['#/about', 'About Saladoux'],
    ['#/basket', 'Your order is empty'],
    ['#/order', 'Your pre-order message'],
    ['#/nowhere', 'This bowl is empty'],
  ])('%s has one h1', async (hash, heading) => {
    render(<App />)
    await visit(hash)
    expect(screen.getAllByRole('heading', { level: 1 })).toHaveLength(1)
    expect(screen.getByRole('heading', { level: 1 })).toHaveAccessibleName(heading)
  })

  it('shows the address, placeholder phone link, open status and the unofficial notice', () => {
    render(<App />)
    const footer = screen.getByRole('contentinfo')
    expect(footer.querySelector('address')).toHaveTextContent('27 Paris StreetExeter EX1 2JB')
    expect(within(footer).getByRole('link', { name: '07700 900123' })).toHaveAttribute('href', 'tel:+447700900123')
    expect(screen.getAllByText('Open until 3pm').length).toBeGreaterThan(0)
    expect(within(footer).getByRole('link', { name: 'WhatsApp for pre-orders' })).toHaveAttribute('href', 'https://wa.me/447700900123')
    expect(screen.getByRole('complementary', { name: 'About this website' })).toHaveTextContent('Unofficial concept website, not run by Saladoux')
  })
})

describe('menu', () => {
  it('filters the counter by diet and keeps it in the address', async () => {
    const user = userEvent.setup()
    render(<App />)
    await visit('#/menu')
    expect(screen.getByText(/^12 salads/)).toBeInTheDocument()
    await user.click(screen.getByRole('radio', { name: 'Vegan' }))
    expect(screen.getByText(/labelled vegan/)).toHaveTextContent('4 salads labelled vegan')
    expect(screen.queryByRole('heading', { name: 'Roasted baby leeks and whipped feta' })).toBeNull()
    expect(screen.getByRole('heading', { name: 'Sumac tomatoes' })).toBeInTheDocument()
    expect(window.location.hash).toBe('#/menu?diet=vegan')
  })

  it('adds a popular side from the home page', async () => {
    const user = userEvent.setup()
    render(<App />)
    await user.click(screen.getByRole('button', { name: 'Add Sourdough pitta bread to order' }))
    expect(screen.getByLabelText('1 item')).toBeInTheDocument()
  })
})

describe('building a bowl', () => {
  it('needs enough salads, then adds the bowl', async () => {
    const user = userEvent.setup()
    render(<App />)
    await visit('#/build')
    await user.click(screen.getByRole('button', { name: 'Add bowl to order' }))
    expect(screen.getByRole('alert')).toHaveTextContent('Pick 3 more salads for a medium bowl.')
    await user.click(screen.getByRole('radio', { name: /Small/ }))
    for (const name of [/Sumac tomatoes/, /Peas and green beans/]) await user.click(screen.getByRole('checkbox', { name }))
    expect(screen.getByText('2 of 2 chosen')).toBeInTheDocument()
    expect(screen.getByRole('checkbox', { name: /Balsamic beetroot/ })).toBeDisabled()
    const summary = screen.getByRole('complementary', { name: 'Your bowl' })
    expect(within(summary).getByLabelText('Labelled')).toHaveTextContent(/Vegan.*Gluten-free/)
    await user.click(screen.getByRole('checkbox', { name: /Harissa roasted chicken/ }))
    expect(within(summary).getByText('£11.50')).toBeInTheDocument()
    expect(within(summary).queryByLabelText('Labelled')).toHaveTextContent('Gluten-free')
    await user.click(screen.getByRole('button', { name: 'Add bowl to order' }))
    expect(screen.getByRole('status')).toHaveTextContent('Bowl added to your order.')
    expect(screen.getByLabelText('1 item')).toBeInTheDocument()
  })

  it('surprise me fills the bowl with salads that carry the chosen label', async () => {
    const user = userEvent.setup()
    render(<App />)
    await visit('#/build')
    await user.click(screen.getByRole('radio', { name: 'Vegan' }))
    await user.click(screen.getByRole('button', { name: 'Surprise me' }))
    expect(screen.getByText('3 of 3 chosen')).toBeInTheDocument()
    const ticked = screen.getAllByRole('checkbox', { checked: true }).map((c) => c.closest('label').textContent)
    expect(ticked.every((t) => /Vegan/.test(t))).toBe(true)
  })
})

describe('lunch plans', () => {
  it('limits days to the plan and lists the lunch dates', async () => {
    const user = userEvent.setup()
    render(<App />)
    await visit('#/lunch-plans')
    await user.click(screen.getByRole('radio', { name: /Three lunches/ }))
    expect(screen.getByRole('checkbox', { name: 'Thu' })).toBeChecked()
    expect(screen.getByRole('checkbox', { name: 'Fri' })).toBeDisabled()
    await user.click(screen.getByRole('radio', { name: /2 weeks/ }))
    const summary = screen.getByRole('complementary', { name: 'Your plan' })
    expect(within(summary).getAllByRole('listitem').map((li) => li.textContent)).toEqual([
      'Tue 22 Dec', 'Wed 23 Dec', 'Thu 24 Dec', 'Tue 29 Dec', 'Wed 30 Dec', 'Thu 31 Dec',
    ])
    expect(within(summary).getAllByText('£57')).toHaveLength(2)
    await user.click(screen.getByRole('checkbox', { name: 'Wed' }))
    expect(within(summary).getByText('Choose 3 days to see your dates.')).toBeInTheDocument()
    await user.click(screen.getByRole('button', { name: 'Add plan to order' }))
    expect(within(summary).getByRole('alert')).toHaveTextContent('Choose 3 days for your lunches (2 chosen).')
    await user.click(screen.getByRole('checkbox', { name: 'Sat' }))
    await user.click(screen.getByRole('button', { name: 'Add plan to order' }))
    expect(screen.getByLabelText('1 item')).toBeInTheDocument()
  })
})

describe('ordering', () => {
  it('collects a pre-order and writes the WhatsApp message', async () => {
    const user = userEvent.setup()
    render(<App />)
    await visit('#/menu')
    await user.click(screen.getByRole('button', { name: 'Add Coffee' }))
    await user.click(screen.getByRole('button', { name: 'Add Sourdough pitta bread' }))
    await visit('#/basket')
    await user.click(screen.getByRole('button', { name: 'More: Quantity of Coffee' }))
    const submit = screen.getByRole('button', { name: 'Write my WhatsApp pre-order · £8.90' })
    await user.click(submit)
    expect(within(screen.getByRole('alert')).getAllByRole('link').map((a) => a.textContent)).toEqual([
      'Enter your name, so the café knows whose order it is.',
      'Enter a UK phone number, in case the café needs to reach you.',
      'Choose a collection day.',
    ])
    expect(screen.getByLabelText('Time')).toBeDisabled()
    await user.selectOptions(screen.getByLabelText('Collection day'), '2026-12-18')
    expect(within(screen.getByLabelText('Time')).getAllByRole('option')[1]).toHaveTextContent('12:30')
    await user.selectOptions(screen.getByLabelText('Time'), '13:00')
    await user.type(screen.getByLabelText('Name'), 'Jo Pascoe')
    await user.type(screen.getByLabelText('Phone'), '07700 900123')
    await user.click(submit)
    await act(async () => window.dispatchEvent(new HashChangeEvent('hashchange')))
    expect(screen.getByRole('heading', { level: 1 })).toHaveTextContent('Nearly there, Jo')
    const message = screen.getByLabelText('Your message')
    expect(message.value).toContain('• 2 × Coffee (£6.40)')
    expect(message.value).toContain('Collection: Friday 18 December at 13:00')
    expect(screen.getByRole('link', { name: 'Open WhatsApp' })).toHaveAttribute('href', 'https://wa.me/447700900123')
    expect(screen.getByLabelText('0 items')).toBeInTheDocument()
  })

  it('offers only open days, so not Sunday or Monday', async () => {
    vi.setSystemTime(new Date('2026-12-20T12:00:00Z')) // Sunday
    const user = userEvent.setup()
    render(<App />)
    await visit('#/menu')
    await user.click(screen.getByRole('button', { name: 'Add Pot of tea' }))
    await visit('#/basket')
    const days = within(screen.getByLabelText('Collection day')).getAllByRole('option').map((o) => o.textContent)
    expect(days[1]).toBe('Tuesday 22 December')
    expect(days.some((d) => /Monday|Sunday/.test(d))).toBe(false)
  })
})
