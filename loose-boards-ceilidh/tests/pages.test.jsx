import { act, render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import App from '../src/App.jsx'
import { nearestFree, publicDances, today, addDays, longDate } from '../src/booking/booking.js'

function open(path) {
  window.history.replaceState({}, '', path)
  return render(<App />)
}

beforeEach(() => {
  window.scrollTo = vi.fn()
  // Motion and the clock both ask about this. Tests stay still.
  window.matchMedia = (query) => ({ matches: query.includes('reduce'), media: query, addEventListener() {}, removeEventListener() {}, addListener() {}, removeListener() {} })
  window.IntersectionObserver = class {
    observe() {}
    unobserve() {}
    disconnect() {}
  }
})

describe('a dance', () => {
  it('jumps to a figure and tells you what the caller says', async () => {
    open('/dances/lantern')
    await userEvent.click(screen.getByRole('button', { name: /Everybody swing your partner/ }))
    expect(screen.getByText('Bar 33 of 48')).toBeInTheDocument()
    expect(screen.getByRole('button', { name: /Everybody swing/ })).toHaveAttribute('aria-current', 'step')
    expect(screen.getByRole('img', { name: /Bar 33: Swing/ })).toBeInTheDocument()
  })

  it('remembers who you want to be in the address', async () => {
    const { container } = open('/dances/kettle')
    await userEvent.selectOptions(screen.getByLabelText('Be'), 'Robin 2')
    expect(window.location.search).toBe('?as=R1')
    expect(container.querySelectorAll('.dancer--you')).toHaveLength(1)
    expect(container.querySelectorAll('.trail')).toHaveLength(1)
    await userEvent.click(screen.getByLabelText('Chalk every shoe'))
    expect(container.querySelectorAll('.trail')).toHaveLength(8)
  })

  it('does not play by itself when motion is reduced', () => {
    open('/')
    expect(screen.getByRole('button', { name: 'Play' })).toBeInTheDocument()
  })

  it('an unknown dance is a page not found', () => {
    open('/dances/macarena')
    expect(screen.getByRole('heading', { level: 1 })).toHaveTextContent('wrong way')
  })
})

describe('the list of dances', () => {
  it('filters, and keeps the choice in the address', async () => {
    open('/dances')
    expect(screen.getAllByRole('heading', { level: 2 })).toHaveLength(7)
    await userEvent.click(screen.getByRole('button', { name: 'Out of breath' }))
    expect(window.location.search).toBe('?for=puff')
    expect(screen.getAllByRole('heading', { level: 2 }).map((h) => h.textContent)).toEqual(['Magpie Threes', 'Barley Round', 'The Plaited Loaf'])
  })
})

describe('the evening', () => {
  const order = () => within(screen.getAllByRole('list').find((l) => l.className === 'order')).getAllByRole('link').map((a) => a.textContent)

  it('reorders, removes, adds and goes back to the suggestion', async () => {
    open('/evening?dances=lamplighters.kettle')
    expect(order()).toEqual(['Lamplighters', 'The Kettle’s On'])
    await userEvent.click(screen.getByRole('button', { name: 'Move The Kettle’s On earlier' }))
    expect(order()).toEqual(['The Kettle’s On', 'Lamplighters'])
    expect(screen.getByText('The Kettle’s On is now number 1.')).toBeInTheDocument()
    await userEvent.click(screen.getByRole('button', { name: 'Take out Lamplighters' }))
    await userEvent.click(screen.getByRole('button', { name: '+ Two Rivers' }))
    expect(new URLSearchParams(window.location.search).get('dances')).toBe('kettle.rivers')
    await userEvent.click(screen.getByRole('button', { name: 'Suggest again' }))
    expect(screen.getByRole('heading', { name: 'What we suggest' })).toBeInTheDocument()
  })

  it('labels the sliders themselves, not the numbers beside them', () => {
    open('/evening')
    for (const name of [/^Dancing for/, /^Guests/, /^Clear floor, width/, /^Clear floor, length/]) {
      expect(screen.getByLabelText(name)).toHaveAttribute('type', 'range')
    }
  })

  it('has something to say when the list is empty', () => {
    open('/evening?dances=')
    expect(screen.getByText(/No dances yet/)).toBeInTheDocument()
  })
})

describe('booking', () => {
  it('explains what is missing and takes you there', async () => {
    open('/book')
    await userEvent.click(screen.getByRole('button', { name: 'Ask for this date' }))
    const summary = screen.getByRole('alert')
    expect(within(summary).getByRole('heading')).toHaveTextContent('5 things to fix')
    expect(summary).toHaveFocus()
    await userEvent.click(within(summary).getByRole('link', { name: /Your name/ }))
    expect(screen.getByLabelText('Your name')).toHaveFocus()
    expect(screen.getByLabelText('Your name')).toHaveAccessibleDescription('Enter your name.')
  })

  it('offers other dates when one is taken, shows the price and says nothing was sent', async () => {
    const taken = publicDances(addDays(today(), 20), 1)[0].date
    const other = nearestFree(taken, addDays(today(), 14))[0]
    open('/book?minutes=120&guests=70&dances=kettle.plait')
    const user = userEvent.setup()
    await user.type(screen.getByLabelText('Date of your event'), taken)
    await user.click(screen.getByRole('button', { name: longDate(other) }))
    await user.selectOptions(screen.getByLabelText('How far is it?'), '20 to 60 miles')
    expect(screen.getByRole('table')).toHaveTextContent('£890')
    await user.type(screen.getByLabelText('Name of the hall'), 'Drill Hall')
    await user.type(screen.getByLabelText('Your name'), 'Sam')
    await user.type(screen.getByLabelText('Email'), 'sam@example.com')
    await act(async () => user.click(screen.getByRole('button', { name: 'Ask for this date' })))
    expect(screen.getByRole('heading', { level: 1 })).toHaveTextContent('That would be a yes')
    expect(screen.getByText(/nothing was sent/)).toBeInTheDocument()
  })
})
