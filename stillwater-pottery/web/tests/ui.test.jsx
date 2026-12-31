// The parts of the site a member actually touches.

import { render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { beforeEach, describe, expect, it } from 'vitest'

import App from '../src/App.jsx'
import BookingForm, { validate } from '../src/components/BookingForm.jsx'
import GlazeMatrix from '../src/components/GlazeMatrix.jsx'
import { glazesForCone } from '../src/lib/glazes.js'

const firing = {
  id: 'walter-20270120',
  kiln_id: 'walter',
  kiln_name: 'Walter',
  type: 'glaze',
  cone: '6',
  status: 'open',
  starts_at: '2027-01-20T09:00:00Z',
  capacity_litres: 220,
  booked_litres: 100,
  remaining_litres: 120,
  bookings: 4,
}

beforeEach(() => {
  window.location.hash = ''
})

describe('the shell', () => {
  it('opens on the studio page with a skip link and a nav', () => {
    render(<App />)
    expect(screen.getByRole('heading', { level: 1 })).toHaveTextContent('A cone is not a temperature')
    expect(screen.getByRole('link', { name: /skip to the content/i })).toBeInTheDocument()
    expect(screen.getByRole('navigation', { name: 'Sections' })).toBeInTheDocument()
  })

  it('marks the current section for assistive technology', async () => {
    const user = userEvent.setup()
    render(<App />)
    await user.click(screen.getByRole('link', { name: 'Firing planner' }))
    expect(screen.getByRole('link', { name: 'Firing planner' })).toHaveAttribute(
      'aria-current',
      'page',
    )
    expect(screen.getByRole('heading', { level: 1 })).toHaveTextContent('Firing planner')
  })

  it('says plainly that the studio is not real', () => {
    render(<App />)
    expect(screen.getByText(/not a real organisation/i)).toBeInTheDocument()
  })

  it('opens the page named in the address', () => {
    window.location.hash = '#/diary'
    render(<App />)
    expect(screen.getByRole('heading', { level: 1 })).toHaveTextContent('Kiln diary')
  })
})

describe('the planner', () => {
  it('shows the cone the studio programme earns', async () => {
    const user = userEvent.setup()
    render(<App />)
    await user.click(screen.getByRole('link', { name: 'Firing planner' }))
    expect(screen.getByText('Cone 6')).toBeInTheDocument()
    expect(screen.getByText(/nothing to worry about/i)).toBeInTheDocument()
  })

  it('recalculates when a step is edited', async () => {
    const user = userEvent.setup()
    render(<App />)
    await user.click(screen.getByRole('link', { name: 'Firing planner' }))
    const rate = screen.getByLabelText(/step 2 rate/i)
    await user.clear(rate)
    await user.type(rate, '250')
    expect(await screen.findByText(/through the quartz inversion/i)).toBeInTheDocument()
  })

  it('refuses a programme that goes downwards, without crashing', async () => {
    const user = userEvent.setup()
    render(<App />)
    await user.click(screen.getByRole('link', { name: 'Firing planner' }))
    const climb = screen.getByLabelText(/step 4 climbs to/i)
    await user.clear(climb)
    await user.type(climb, '800')
    expect(await screen.findByText(/may not go downwards/i)).toBeInTheDocument()
  })

  it('can add and remove steps', async () => {
    const user = userEvent.setup()
    render(<App />)
    await user.click(screen.getByRole('link', { name: 'Firing planner' }))
    const before = screen.getAllByRole('row').length
    await user.click(screen.getByRole('button', { name: 'Add a step' }))
    expect(screen.getAllByRole('row')).toHaveLength(before + 1)
    await user.click(screen.getByRole('button', { name: /remove step 1/i }))
    expect(screen.getAllByRole('row')).toHaveLength(before)
  })

  it('puts the programme in the address bar', async () => {
    const user = userEvent.setup()
    render(<App />)
    await user.click(screen.getByRole('link', { name: 'Firing planner' }))
    await user.click(screen.getByRole('button', { name: /studio programme/i }))
    expect(window.location.hash).toContain('p=120-60-30')
  })
})

describe('the glaze wall', () => {
  it('offers a tile for every pair and names what it shows', async () => {
    const user = userEvent.setup()
    const glazes = glazesForCone('6').slice(0, 4)
    let chosen = null
    render(
      <GlazeMatrix glazes={glazes} cone="6" selected={null} onSelect={(pair) => { chosen = pair }} />,
    )
    const buttons = screen.getAllByRole('button')
    expect(buttons).toHaveLength(glazes.length * (glazes.length - 1))
    await user.click(buttons[0])
    expect(chosen).toEqual({ under: glazes[0].id, over: glazes[1].id })
  })

  it('explains the pair that was chosen', async () => {
    const user = userEvent.setup()
    window.location.hash = '#/glazes?cone=6'
    render(<App />)
    const wall = screen.getByRole('table')
    await user.click(within(wall).getAllByRole('button')[0])
    expect(await screen.findByText(/run risk/i)).toBeInTheDocument()
    expect(screen.getByRole('heading', { level: 2, name: / over / })).toBeInTheDocument()
  })

  it('says when nothing is rated for the cone chosen', () => {
    window.location.hash = '#/glazes?cone=08'
    render(<App />)
    expect(screen.getByText(/nothing in the library is rated/i)).toBeInTheDocument()
  })
})

describe('booking', () => {
  it('accepts a sensible request and shows a reference', async () => {
    const user = userEvent.setup()
    render(<BookingForm firing={firing} />)
    await user.type(screen.getByLabelText(/member reference/i), 'sw-0421')
    await user.click(screen.getByRole('button', { name: /hold this space/i }))
    expect(await screen.findByRole('status')).toHaveTextContent(/SF-/)
    expect(screen.getByText(/nothing was sent/i)).toBeInTheDocument()
  })

  it('lists every problem at the top of the form', async () => {
    const user = userEvent.setup()
    render(<BookingForm firing={firing} />)
    await user.type(screen.getByLabelText(/member reference/i), 'bob')
    await user.clear(screen.getByLabelText(/shelf space/i))
    await user.type(screen.getByLabelText(/shelf space/i), '99')
    await user.click(screen.getByRole('button', { name: /hold this space/i }))
    const summary = await screen.findByRole('alert')
    expect(summary).toHaveTextContent(/2 problems/i)
    expect(summary).toHaveTextContent(/SW-0421/)
    expect(summary).toHaveTextContent(/up to 25 litres/i)
  })

  it('only lists glazes rated for the firing', () => {
    render(<BookingForm firing={firing} />)
    const options = within(screen.getByLabelText(/main glaze/i)).getAllByRole('option')
    expect(options.length).toBe(glazesForCone('6').length + 1)
  })

  it('hides the glaze question for a bisque firing', () => {
    render(<BookingForm firing={{ ...firing, type: 'bisque', cone: '06' }} />)
    expect(screen.queryByLabelText(/main glaze/i)).not.toBeInTheDocument()
  })

  it.each([
    [{ member: 'SW-0421', litres: '6', pieces: '3', glaze: '', note: '' }, 0],
    [{ member: 'sw-0421', litres: '6', pieces: '3', glaze: '', note: '' }, 0],
    [{ member: '0421', litres: '6', pieces: '3', glaze: '', note: '' }, 1],
    [{ member: 'SW-0421', litres: '0', pieces: '3', glaze: '', note: '' }, 1],
    [{ member: 'SW-0421', litres: '200', pieces: '3', glaze: '', note: '' }, 1],
    [{ member: 'SW-0421', litres: '6', pieces: '0', glaze: '', note: '' }, 1],
    [{ member: 'SW-0421', litres: '6', pieces: '3', glaze: 'tenmoku-none', note: '' }, 1],
  ])('validates a request (%#)', (values, problems) => {
    expect(Object.keys(validate(values, firing))).toHaveLength(problems)
  })

  it('refuses more litres than the firing has left', () => {
    const nearlyFull = { ...firing, remaining_litres: 4 }
    const errors = validate(
      { member: 'SW-0421', litres: '10', pieces: '2', glaze: '', note: '' },
      nearlyFull,
    )
    expect(errors.litres).toMatch(/only 4 litres/i)
  })
})

describe('the diary', () => {
  it('lists firings and opens the booking form for one', async () => {
    const user = userEvent.setup()
    window.location.hash = '#/diary'
    render(<App />)
    const book = screen.getAllByRole('button', { name: /book space/i })
    expect(book.length).toBeGreaterThan(5)
    await user.click(book[0])
    expect(await screen.findByRole('heading', { name: /book shelf space/i })).toBeInTheDocument()
  })

  it('can be filtered to one kiln', async () => {
    const user = userEvent.setup()
    window.location.hash = '#/diary'
    render(<App />)
    await user.selectOptions(screen.getByLabelText('Kiln'), 'nook')
    expect(screen.getAllByText(/The Nook/).length).toBeGreaterThan(1)
    expect(screen.queryByText(/Beatrice ·/)).not.toBeInTheDocument()
  })
})
