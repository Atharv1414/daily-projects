import { act, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import App from '../src/App.jsx'

function visit(path) {
  window.history.pushState(null, '', path)
  return render(<App />)
}

beforeEach(() => {
  vi.useFakeTimers({ toFake: ['Date'] })
  vi.setSystemTime(new Date('2026-11-24T19:30:00Z')) // Tuesday 19:30 UK time: Folk Roots
  window.localStorage.clear()
})

afterEach(() => {
  vi.useRealTimers()
})

describe('listen page', () => {
  it('shows what is on air now, on UK time', () => {
    visit('/')
    expect(screen.getByRole('heading', { level: 1 })).toHaveTextContent('Run by the people you hear on it')
    const card = screen.getByRole('article')
    expect(within(card).getByText(/On air now/)).toBeInTheDocument()
    expect(within(card).getByRole('heading', { name: 'Folk Roots' })).toBeInTheDocument()
    expect(within(card).getByText('1 hr 30 min left')).toBeInTheDocument()
  })

  it('tunes with the keyboard and puts the position in the address', () => {
    visit('/')
    const dial = screen.getByRole('slider', { name: 'Tune through the week' })
    expect(dial).toHaveAttribute('aria-valuetext', 'Tuesday 19:30, Folk Roots')
    fireEvent.keyDown(dial, { key: 'PageUp' })
    fireEvent.keyDown(dial, { key: 'PageUp' })
    expect(dial).toHaveAttribute('aria-valuetext', 'Tuesday 21:30, Jazz at the Co-op')
    expect(window.location.search).toBe('?tune=tue-2130')
    fireEvent.keyDown(dial, { key: 'End' })
    expect(dial).toHaveAttribute('aria-valuetext', 'Wednesday 21:30, Awaaz')
    expect(screen.getByText(/Tuned to Wednesday 21:00–22:00/)).toBeInTheDocument()
  })

  it('opens a shared dial position and returns to live', async () => {
    visit('/?tune=sat-1300')
    expect(screen.getByRole('heading', { name: 'Terrace Talk' })).toBeInTheDocument()
    await userEvent.click(screen.getByRole('button', { name: 'Back to live' }))
    expect(window.location.search).toBe('')
    expect(screen.getByRole('heading', { name: 'Folk Roots' })).toBeInTheDocument()
  })

  it('wraps backwards from Monday into Sunday night', () => {
    visit('/?tune=mon-0000')
    const dial = screen.getByRole('slider')
    fireEvent.keyDown(dial, { key: 'ArrowLeft' })
    expect(dial).toHaveAttribute('aria-valuetext', 'Sunday 23:45, Slow Water')
  })
})

describe('schedule', () => {
  it('opens on today and keeps day and genre filters in the address', async () => {
    visit('/schedule')
    expect(screen.getByRole('heading', { level: 2, name: 'Tuesday' })).toBeInTheDocument()
    expect(screen.getByText('On now')).toBeInTheDocument()
    await userEvent.click(screen.getByRole('checkbox', { name: 'Folk' }))
    expect(window.location.search).toBe('?genre=folk')
    const list = screen.getAllByRole('list').find((l) => l.classList.contains('listing'))
    expect(within(list).getAllByRole('listitem')).toHaveLength(1)
    await userEvent.click(screen.getByRole('link', { name: /Saturday/ }))
    expect(screen.getByText(/Nothing in this genre on this day/)).toBeInTheDocument()
    expect(new URLSearchParams(window.location.search).get('day')).toBe('sat')
  })

  it('switches to the whole week grid', async () => {
    visit('/schedule?view=week&genre=sport,garden')
    expect(screen.getByRole('heading', { name: 'Saturday' })).toBeInTheDocument()
    expect(screen.getByRole('link', { name: /Terrace Talk/ })).toBeInTheDocument()
    expect(screen.queryByRole('link', { name: /Folk Roots/ })).not.toBeInTheDocument()
  })
})

describe('shows', () => {
  it('searches shows and offers a way out of an empty search', async () => {
    visit('/shows')
    await userEvent.type(screen.getByRole('searchbox'), 'marcia')
    expect(screen.getByText(/1 of \d+ shows match/)).toBeInTheDocument()
    await userEvent.clear(screen.getByRole('searchbox'))
    await userEvent.type(screen.getByRole('searchbox'), 'zzzz')
    await userEvent.click(screen.getByRole('button', { name: 'jazz' }))
    expect(screen.getByRole('link', { name: 'Jazz at the Co-op' })).toBeInTheDocument()
  })

  it('shows a programme page with its playlist archive', () => {
    visit('/shows/basement-tapes')
    expect(screen.getByRole('heading', { level: 1 })).toHaveTextContent('Basement Tapes')
    expect(screen.getByText('Thursday, 19:00–21:00')).toBeInTheDocument()
    expect(screen.getByText('Saturday, 22:00–00:00')).toBeInTheDocument()
    expect(screen.getByText('Indigo Hands')).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'Find it on the dial' })).toHaveAttribute('href', '/?tune=thu-1900')
  })

  it('says so when a show does not exist', () => {
    visit('/shows/no-such-show')
    expect(screen.getByRole('heading', { level: 1 })).toHaveTextContent('Static on this frequency')
  })
})

describe('my week', () => {
  it('saves shows, survives a reload and downloads a calendar', async () => {
    visit('/shows/folk-roots')
    await userEvent.click(screen.getByRole('button', { name: 'Add to my week' }))
    expect(screen.getByRole('button', { name: 'In my week' })).toHaveAttribute('aria-pressed', 'true')
    expect(JSON.parse(window.localStorage.getItem('wharrowdale-radio:my-week'))).toEqual(['folk-roots'])

    const createObjectURL = vi.fn(() => 'blob:x')
    window.URL.createObjectURL = createObjectURL
    window.URL.revokeObjectURL = vi.fn()
    const click = vi.spyOn(HTMLAnchorElement.prototype, 'click').mockImplementation(() => {})
    await userEvent.click(screen.getByRole('link', { name: 'My week' }))
    expect(document.querySelector('.myweek__summary')).toHaveTextContent('1 show, 2 hours a week')
    await userEvent.click(screen.getByRole('button', { name: 'Download calendar (.ics)' }))
    expect(click).toHaveBeenCalled()
    const blob = createObjectURL.mock.calls[0][0]
    expect(blob.type).toBe('text/calendar')
    expect(await blob.text()).toContain('SUMMARY:Folk Roots on Wharrowdale Radio 97.1')
    expect(screen.getByRole('status')).toHaveTextContent('Downloaded 1 weekly reminders')
    click.mockRestore()
  })

  it('has a helpful empty state', () => {
    visit('/my-week')
    expect(screen.getByText(/Nothing saved yet/)).toBeInTheDocument()
  })
})

describe('get involved', () => {
  it('lists every problem, then thanks a valid applicant', async () => {
    visit('/get-involved')
    const user = userEvent.setup()
    await user.click(screen.getByRole('button', { name: 'Send my details' }))
    expect(screen.getByRole('alert')).toHaveTextContent('There are 7 problems with your answers')
    expect(screen.getByLabelText('Your name')).toHaveAttribute('aria-invalid', 'true')
    await waitFor(() => expect(screen.getByRole('alert')).toHaveFocus()) // the summary takes focus so it is read out

    await user.type(screen.getByLabelText('Your name'), 'Kit Ellison')
    await user.type(screen.getByLabelText('Email address'), 'kit@example.co.uk')
    await user.type(screen.getByLabelText('Postcode'), 'HX7 8AB')
    fireEvent.change(screen.getByLabelText('Date of birth'), { target: { value: '2001-03-04' } })
    await user.click(screen.getByRole('checkbox', { name: 'Studio engineering' }))
    await user.click(screen.getByRole('checkbox', { name: 'Weekends' }))
    await user.click(screen.getByRole('checkbox', { name: /Keep my details/ }))
    await act(() => user.click(screen.getByRole('button', { name: 'Send my details' })))
    expect(screen.getByRole('heading', { name: 'Thanks, Kit' })).toBeInTheDocument()
    expect(screen.getByText(/nothing has been sent/)).toBeInTheDocument()
  })
})

describe('promises and navigation', () => {
  it('shows each licence commitment as met', () => {
    visit('/promises')
    expect(screen.getAllByText(/Met this week/)).toHaveLength(3)
    expect(screen.getByRole('rowheader', { name: 'Overnight' })).toBeInTheDocument()
  })

  it('marks the current page in the navigation and handles unknown addresses', async () => {
    visit('/nowhere')
    expect(screen.getByRole('heading', { level: 1 })).toHaveTextContent('Static on this frequency')
    await userEvent.click(screen.getByRole('link', { name: 'Schedule' }))
    expect(screen.getByRole('link', { name: 'Schedule' })).toHaveAttribute('aria-current', 'page')
    expect(document.title).toBe('Schedule · Wharrowdale Radio 97.1')
  })
})
