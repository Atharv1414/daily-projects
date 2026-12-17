import { render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { beforeEach, describe, expect, it } from 'vitest'
import App from '../src/App.jsx'
import { navigate } from '../src/router.jsx'
import { contract, mockApi } from './mockApi.js'

const OPENING = Array.from({ length: 20 }, () => 'The river ran grey and slow past the boatyard, and nobody looked.').join(' ')

function at(path) {
  window.history.replaceState(null, '', path)
  return render(<App />)
}

beforeEach(() => {
  mockApi()
})

describe('home', () => {
  it('shows the open window as a gauge with real numbers', async () => {
    at('/')
    const w = contract.stats.window
    expect(await screen.findByText(`of ${w.cap} places taken`)).toBeInTheDocument()
    expect(screen.getAllByText(String(w.received)).length).toBeGreaterThan(0)
    expect(screen.getByRole('heading', { level: 1 })).toHaveTextContent('Send us your opening pages.')
    expect(screen.getByText(/Half heard within/)).toHaveTextContent(String(contract.stats.median_days_to_answer))
  })

  it('says plainly that the press is invented and nothing is sent', () => {
    at('/')
    expect(screen.getByText(/not a real publisher/)).toBeInTheDocument()
  })

  it('shows a helpful error when the API is down', async () => {
    mockApi(() => [500, null])
    at('/')
    expect(await screen.findByText(/couldn’t load the window/)).toBeInTheDocument()
  })
})

describe('submitting', () => {
  it('walks the three steps, keeps the step in the address and shows the codes', async () => {
    const user = userEvent.setup()
    const fetch = mockApi()
    at('/submit')
    await screen.findByRole('option', { name: 'Spring 2027 window' })
    await user.type(screen.getByLabelText('Title'), 'The Long Wall')
    await user.click(screen.getByRole('radio', { name: 'Literary fiction' }))
    await user.type(screen.getByLabelText(/Length of the finished book/), '84000')
    await user.type(screen.getByLabelText('Pitch'), contract.submission.request.pitch)
    await user.click(screen.getByRole('button', { name: 'Continue' }))
    expect(window.location.search).toBe('?step=pages')
    await user.click(screen.getByLabelText('Your opening pages'))
    await user.paste(OPENING)
    expect(screen.getByText(/^240 words$/)).toBeInTheDocument()
    await user.click(screen.getByRole('button', { name: 'Continue' }))
    await user.type(screen.getByLabelText('Your name'), 'Morwenna Hale')
    await user.type(screen.getByLabelText('Email'), 'morwenna@example.com')
    await user.click(screen.getByLabelText(/my own work/))
    await user.click(screen.getByRole('button', { name: 'Send my submission' }))
    expect(await screen.findByRole('heading', { name: /Your pages are with us/ })).toBeInTheDocument()
    expect(screen.getByText(contract.submission.response.ref)).toBeInTheDocument()
    expect(screen.getByText(contract.submission.response.token)).toBeInTheDocument()
    const post = fetch.mock.calls.find(([, init]) => init?.method === 'POST')
    expect(post[1].headers['idempotency-key']).toBeTruthy()
    expect(JSON.parse(post[1].body).words).toBe(84000)
  })

  it('stops on a step with errors and focuses the first problem', async () => {
    const user = userEvent.setup()
    at('/submit')
    await screen.findByRole('option', { name: 'Spring 2027 window' })
    await user.click(screen.getByRole('button', { name: 'Continue' }))
    expect(screen.getByText('Give the book a title, even a working one.')).toBeInTheDocument()
    expect(screen.getByLabelText('Title')).toHaveFocus()
    expect(screen.getByLabelText('Title')).toHaveAttribute('aria-invalid', 'true')
    expect(window.location.search).toBe('')
  })

  it('shows the server’s refusal for a book already sent', async () => {
    const user = userEvent.setup()
    mockApi((path, { method }) => (method === 'POST' && path === '/submissions' ? [contract.duplicate.status, contract.duplicate.response] : undefined))
    window.sessionStorage.setItem(
      'saltmarsh.draft',
      JSON.stringify({ ...contract.submission.request, words: '84000', opening: OPENING, consent: true }),
    )
    at('/submit?step=check')
    await user.click(await screen.findByRole('button', { name: 'Send my submission' }))
    expect(await screen.findByRole('alert')).toHaveTextContent(contract.duplicate.response.error.message)
  })
})

describe('status', () => {
  it('finds a submission from its codes, however they are typed, and shows the timeline', async () => {
    const user = userEvent.setup()
    at('/status')
    const { ref, token } = contract.status_demo
    await user.type(screen.getByLabelText('Reference'), ref.toLowerCase().replace('-', ''))
    await user.type(screen.getByLabelText('Private token'), token.toLowerCase().replace('-', ''))
    await user.click(screen.getByRole('button', { name: 'Show its status' }))
    expect(await screen.findByRole('heading', { name: contract.status.title })).toBeInTheDocument()
    const steps = within(document.querySelector('.timeline')).getAllByRole('listitem')
    expect(steps.map((s) => s.textContent.split(/\d/)[0])).toEqual(contract.status.timeline.map((t) => t.label))
  })

  it('reports a wrong token without revealing anything', async () => {
    const user = userEvent.setup()
    at('/status')
    await user.type(screen.getByLabelText('Reference'), contract.status_demo.ref)
    await user.type(screen.getByLabelText('Private token'), 'AAAABBBB')
    await user.click(screen.getByRole('button', { name: 'Show its status' }))
    expect(await screen.findByRole('alert')).toHaveTextContent("don't match a submission")
  })
})

describe('reading desk', () => {
  it('signs in, claims a manuscript with no author on it, and needs every score', async () => {
    const user = userEvent.setup()
    at('/read')
    await user.type(screen.getByLabelText('Your token'), contract.tokens.reader)
    await user.click(screen.getByRole('button', { name: 'Sign in' }))
    await user.click(await screen.findByRole('button', { name: 'Claim the next manuscript' }))
    const m = contract.claim.manuscript
    expect(await screen.findByRole('heading', { name: m.title })).toBeInTheDocument()
    expect(document.body.textContent).not.toMatch(/Morwenna|@example\.com/)
    await user.click(screen.getByRole('button', { name: 'Send my scores' }))
    expect(screen.getAllByText('Choose a score.')).toHaveLength(4)
    for (const key of ['voice', 'premise', 'prose', 'fit']) {
      const group = screen.getByRole('group', { name: new RegExp(key, 'i') })
      await user.click(within(group).getByRole('radio', { name: /4/ }))
    }
    await user.click(screen.getByRole('button', { name: 'Send my scores' }))
    expect(await screen.findByRole('status')).toHaveTextContent(`your scores for ${contract.read.response.ref} are in`)
  })

  it('refuses an unknown token', async () => {
    const user = userEvent.setup()
    at('/read')
    await user.type(screen.getByLabelText('Your token'), 'nope')
    await user.click(screen.getByRole('button', { name: 'Sign in' }))
    expect(await screen.findByRole('alert')).toHaveTextContent("don't recognise")
  })
})

describe("editor's desk", () => {
  it('ranks by calibrated score, filters by genre through the address, and shows calibration', async () => {
    const user = userEvent.setup()
    window.sessionStorage.setItem('saltmarsh.token', contract.tokens.editor)
    at('/desk')
    expect(await screen.findByRole('heading', { name: contract.desk.items[0].title })).toBeInTheDocument()
    const agreement = screen.getByText((_, el) => el.tagName === 'DD' && / raw → .* calibrated$/.test(el.textContent))
    expect(agreement).toHaveTextContent(contract.calibration.agreement.calibrated_kappa.toFixed(2))
    const genre = contract.desk.genres[0]
    await user.click(screen.getByRole('button', { name: genre }))
    expect(new URLSearchParams(window.location.search).get('genre')).toBe(genre)
    await waitFor(() => expect(screen.getByRole('button', { name: genre })).toHaveAttribute('aria-pressed', 'true'))
  })

  it('tells a reader the desk is for editors', async () => {
    window.sessionStorage.setItem('saltmarsh.token', contract.tokens.reader)
    at('/desk')
    expect(await screen.findByRole('heading', { name: 'Editors only' })).toBeInTheDocument()
  })

  it('records a decision and says so', async () => {
    const user = userEvent.setup()
    window.sessionStorage.setItem('saltmarsh.token', contract.tokens.editor)
    at('/desk')
    const first = contract.desk.items[0]
    await screen.findByRole('heading', { name: first.title })
    await user.click(screen.getAllByRole('button').find((b) => b.textContent.startsWith('Reads')))
    await user.click(screen.getByRole('button', { name: 'Request the full manuscript' }))
    expect(await screen.findByRole('status')).toHaveTextContent('full manuscript requested')
  })
})

describe('routing', () => {
  it('shows a 404 and navigates without reloading', async () => {
    at('/nowhere')
    expect(screen.getByRole('heading', { name: /tide has covered/ })).toBeInTheDocument()
    navigate('/status')
    expect(await screen.findByRole('heading', { name: 'Check a submission' })).toBeInTheDocument()
    expect(document.title).toMatch(/Check a submission/)
  })
})
