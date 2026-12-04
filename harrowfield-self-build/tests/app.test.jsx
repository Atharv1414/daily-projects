import { act, render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { beforeEach, describe, expect, it } from 'vitest'
import App from '../src/App.jsx'

const go = async (hash) => {
  await act(async () => {
    window.location.hash = hash
    window.dispatchEvent(new HashChangeEvent('hashchange'))
  })
}

beforeEach(async () => {
  window.localStorage.clear()
  await go('#/')
})

describe('site', () => {
  it('shows the overview with the cheapest available plot price', () => {
    render(<App />)
    expect(screen.getByRole('heading', { level: 1 })).toHaveTextContent('Fourteen plots')
    expect(screen.getByText('£97,500')).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'Overview' })).toHaveAttribute('aria-current', 'page')
  })

  it('filters plots from the address and shows an empty state', async () => {
    render(<App />)
    await go('#/plots?garden=south&status=available')
    expect(screen.getByRole('status')).toHaveTextContent('4 plots shown')
    await go('#/plots?garden=north&max=100000&status=reserved')
    expect(screen.getByRole('status')).toHaveTextContent('1 plot shown')
    await go('#/plots?garden=south&max=100000')
    expect(screen.getByText('No plots match these filters.')).toBeInTheDocument()
  })

  it('opens a plot from the site plan with the keyboard', async () => {
    const user = userEvent.setup()
    render(<App />)
    await go('#/plots')
    screen.getByRole('button', { name: /Plot 9, Available/ }).focus()
    await user.keyboard('{Enter}')
    await act(async () => window.dispatchEvent(new HashChangeEvent('hashchange')))
    expect(screen.getByRole('heading', { level: 1 })).toHaveTextContent('Plot 9')
  })

  it('updates the budget and the address when the design changes', async () => {
    const user = userEvent.setup()
    render(<App />)
    await go('#/plots/12')
    const total = () => screen.getByText('Estimated total').closest('tr').querySelector('td').textContent
    const before = total()
    await user.click(screen.getByRole('radio', { name: /Garden Studio/ }))
    expect(total()).not.toBe(before)
    expect(window.location.hash).toContain('d=studio')
    expect(screen.getByRole('radio', { name: /3 bed · 112/ })).toBeChecked()
  })

  it('warns when a layout breaks the design code', async () => {
    const user = userEvent.setup()
    render(<App />)
    await go('#/plots/5?d=gablepair&b=4')
    await user.click(screen.getByRole('radio', { name: /Long House/ }))
    await user.click(screen.getByRole('radio', { name: /4 bed/ }))
    expect(screen.getByRole('alert')).toHaveTextContent('Needs a 17.5 m frontage')
    await user.click(screen.getByRole('checkbox', { name: /gable-end/ }))
    expect(screen.queryByRole('alert')).not.toBeInTheDocument()
  })

  it('moves the sun study to a preset date', async () => {
    const user = userEvent.setup()
    render(<App />)
    await go('#/plots/3')
    await user.click(screen.getByRole('button', { name: '21 Dec' }))
    expect(screen.getByRole('button', { name: '21 Dec' })).toHaveAttribute('aria-pressed', 'true')
    expect(screen.getByText(/Garden, average sun on 21 December/)).toBeInTheDocument()
    expect(window.location.hash).toContain('day=355')
  })

  it('keeps a shortlist and offers it on the enquiry form', async () => {
    const user = userEvent.setup()
    render(<App />)
    await go('#/plots/4')
    await user.click(screen.getByRole('button', { name: 'Save to shortlist' }))
    expect(screen.getByRole('button', { name: 'Saved to shortlist' })).toHaveAttribute('aria-pressed', 'true')
    await go('#/enquire')
    expect(screen.getByRole('checkbox', { name: /Plot 4/ })).toBeChecked()
  })

  it('shows sold plots without an enquiry button', async () => {
    render(<App />)
    await go('#/plots/1')
    expect(screen.getByText(/Plot 1 is sold/)).toBeInTheDocument()
    expect(screen.queryByRole('link', { name: /Enquire about plot 1/ })).not.toBeInTheDocument()
  })

  it('lists every enquiry error, then thanks the visitor once it is fixed', async () => {
    const user = userEvent.setup()
    render(<App />)
    await go('#/enquire?plot=12&d=studio&b=2')
    expect(screen.getByRole('checkbox', { name: /Plot 12/ })).toBeChecked()
    expect(screen.getByLabelText(/Anything else/)).toHaveValue('Interested in a Garden Studio (2 bed) on plot 12.')
    await user.click(screen.getByRole('button', { name: 'Send enquiry' }))
    const summary = screen.getByRole('alert')
    await waitFor(() => expect(summary).toHaveFocus())
    expect(within(summary).getByText('Enter your name')).toBeInTheDocument()
    expect(within(summary).getAllByRole('link')).toHaveLength(4)
    await user.type(screen.getByLabelText('Full name'), 'Ada Okafor')
    await user.type(screen.getByLabelText('Email'), 'ada@example.com')
    await user.selectOptions(screen.getByLabelText(/Total budget/), '£450,000–£550,000')
    await user.click(screen.getByRole('radio', { name: 'Self-build mortgage' }))
    await user.click(screen.getByRole('button', { name: 'Send enquiry' }))
    expect(screen.getByRole('heading', { level: 1 })).toHaveTextContent('Thank you, Ada')
    expect(screen.getByText(/nothing was sent/)).toBeInTheDocument()
  })

  it('shows a not-found page for unknown plots and paths', async () => {
    render(<App />)
    await go('#/plots/99')
    expect(screen.getByRole('heading', { level: 1 })).toHaveTextContent('Sheet not found')
    await go('#/nowhere')
    expect(screen.getByRole('heading', { level: 1 })).toHaveTextContent('Sheet not found')
  })
})
