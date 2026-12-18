import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it } from 'vitest'
import BlurText from '../src/components/bits/BlurText.jsx'
import CircularText from '../src/components/bits/CircularText.jsx'
import ClickSpark from '../src/components/bits/ClickSpark.jsx'
import ScrollReveal from '../src/components/bits/ScrollReveal.jsx'
import ShinyText from '../src/components/bits/ShinyText.jsx'
import TiltedCard from '../src/components/bits/TiltedCard.jsx'

// tests/setup.js reports prefers-reduced-motion, so these check the calm, readable version.
describe('React Bits components under reduced motion', () => {
  it('BlurText renders a plain heading with its full text', () => {
    render(<BlurText id="h" text="How a bowl works" />)
    const h = screen.getByRole('heading', { level: 2, name: 'How a bowl works' })
    expect(h).toHaveAttribute('id', 'h')
    expect(h.querySelector('span')).toBeNull()
  })

  it('ScrollReveal is read once as a sentence', () => {
    render(<ScrollReveal text="Salads aren't just for summer…" />)
    expect(screen.getByText("Salads aren't just for summer…", { selector: '.sr-only' })).toBeInTheDocument()
    expect(document.querySelectorAll('.scroll-reveal__word[aria-hidden="true"]')).toHaveLength(5)
  })

  it('CircularText is decorative text on a circular path', () => {
    const { container } = render(<CircularText text="We'll do the veg · " />)
    expect(container.querySelector('svg')).toHaveAttribute('aria-hidden', 'true')
    expect(container.querySelector('textPath')).toHaveTextContent("We'll do the veg ·")
  })

  it('ShinyText keeps its text', () => {
    render(<ShinyText as="p" text="We'll do the veg." />)
    expect(screen.getByText("We'll do the veg.")).toHaveClass('shiny-text')
  })

  it('ClickSpark draws nothing but still passes clicks through', async () => {
    let clicks = 0
    const { container } = render(<ClickSpark><button type="button" onClick={() => { clicks += 1 }}>Add</button></ClickSpark>)
    expect(container.querySelector('canvas')).toBeNull()
    await userEvent.click(screen.getByRole('button', { name: 'Add' }))
    expect(clicks).toBe(1)
  })

  it('TiltedCard renders its children without moving them', () => {
    render(<TiltedCard><p>Bowl</p></TiltedCard>)
    expect(screen.getByText('Bowl').parentElement).not.toHaveAttribute('style')
  })
})
