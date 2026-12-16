import { act, render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import App from '../src/App.jsx'
import { empty } from '../src/lib/basket.js'

const open = (hash) => {
  window.location.hash = hash
  return render(<App />)
}

beforeEach(() => {
  empty()
  window.scrollTo = vi.fn()
})

describe('designer', () => {
  it('describes the yoke in words for people who cannot see it', () => {
    open('#/design')
    expect(screen.getByRole('img', { name: /From chest to neck: Seeds in Haar on Squall, Sixern in Fleece/ })).toBeInTheDocument()
  })

  it('changes the motif of the selected band and updates the address', async () => {
    open('#/design')
    await userEvent.click(screen.getByRole('button', { name: /4. Harbour star/ }))
    await userEvent.click(screen.getByRole('radio', { name: /^Creel/ }))
    expect(screen.getByRole('button', { name: /4. Creel/ })).toHaveAttribute('aria-pressed', 'true')
    expect(window.location.hash).toContain('check-squall-fleece-madder')
    await userEvent.click(screen.getByRole('button', { name: 'Undo' }))
    expect(screen.getByRole('button', { name: /4. Harbour star/ })).toBeInTheDocument()
  })

  it('draws a motif from the keyboard', async () => {
    open('#/design')
    await userEvent.click(screen.getByRole('button', { name: 'Redraw this motif' }))
    const grid = screen.getByRole('grid')
    act(() => within(grid).getByRole('gridcell', { name: 'Round 3, stitch 1, pattern' }).focus())
    await userEvent.keyboard('{ArrowRight}{ArrowDown} ')
    expect(within(grid).getByRole('gridcell', { name: 'Round 2, stitch 2, pattern' })).toHaveFocus()
    expect(screen.getByRole('button', { name: /1. Your own/ })).toBeInTheDocument()
  })

  it('will not sell a kit that cannot be knitted', async () => {
    open(`#/design?b=${Array(5).fill('star-squall-fleece-madder').join('.')}`)
    expect(screen.getByText(/taller than the yoke/)).toBeInTheDocument()
    await userEvent.click(screen.getByRole('button', { name: 'Add kit to basket' }))
    expect(await screen.findByText(/can’t be knitted yet/)).toBeInTheDocument()
    expect(screen.getByRole('link', { name: /^Basket/ })).toHaveTextContent('0')
  })

  it('loads another design when the address changes', async () => {
    open('#/design')
    await act(async () => {
      window.location.hash = '#/design?s=1&t=24x30&y=moorit&b=dash-moorit-fleece-fleece'
      await new Promise((r) => setTimeout(r, 20))
    })
    expect(screen.getByRole('button', { name: /1. Stitching/ })).toBeInTheDocument()
    expect(screen.getByLabelText('Finished chest')).toHaveValue('1')
  })
})

describe('shop', () => {
  it('filters by address and adds balls', async () => {
    open('#/yarn?tone=dark&kind=undyed')
    expect(screen.getAllByRole('heading', { level: 2 }).map((h) => h.textContent)).toEqual(['Peat'])
    await userEvent.click(screen.getByRole('button', { name: 'Add a ball of Peat' }))
    expect(screen.getByRole('link', { name: /^Basket/ })).toHaveTextContent('1')
  })

  it('shows an unknown filter as an empty shelf with a way out', () => {
    open('#/yarn?tone=beige')
    expect(screen.getByRole('link', { name: 'See all eighteen' })).toBeInTheDocument()
  })

  it('explains a bad swatch beside the field', async () => {
    open('#/tension')
    const field = screen.getByLabelText('Stitches in that width')
    await userEvent.clear(field)
    expect(field).toHaveAccessibleDescription(/a number from 5 to 150/)
    expect(screen.getByText(/the answer appears here/)).toBeInTheDocument()
  })

  it('has a page for addresses that do not exist', () => {
    open('#/crochet')
    expect(screen.getByRole('heading', { level: 1 })).toHaveTextContent('Dropped a stitch')
  })
})
