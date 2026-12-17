import { describe, expect, it } from 'vitest'
import { normaliseRef, normaliseToken, signed, longDate } from '../src/lib/format.js'
import { gaugeTicks, tideLevel, wavePath, windowSentence } from '../src/lib/tide.js'
import { LIMITS, countWords, lengthNote, stepErrors } from '../src/lib/words.js'
import { contract } from './mockApi.js'

const OPEN = contract.windows.filter((w) => w.state === 'open')
const good = {
  window: OPEN[0].id,
  title: 'The Long Wall',
  genre: 'Memoir',
  words: '84000',
  pitch: 'A sea wall is breached on purpose and a farming family has one week to decide what to do about it.',
}

describe('word counting agrees with the API', () => {
  it('counts words with apostrophes, hyphens and curly quotes as one', () => {
    expect(countWords("It's a sea-wall, isn’t it?  Yes.")).toBe(6)
    expect(countWords('')).toBe(0)
  })

  it('counts the recorded opening the way the API did', () => {
    const m = contract.claim.manuscript
    expect(countWords(m.opening)).toBe(m.opening_words)
  })

  it('describes length against limits', () => {
    expect(lengthNote('', LIMITS.pitch).tone).toBe('quiet')
    expect(lengthNote('one two', LIMITS.pitch)).toMatchObject({ tone: 'short', text: '2 words: 13 more to go' })
    expect(lengthNote(good.pitch, LIMITS.pitch).tone).toBe('ok')
    expect(lengthNote('w '.repeat(301), LIMITS.pitch).tone).toBe('long')
  })
})

describe('form steps', () => {
  it('passes a complete first step', () => {
    expect(stepErrors('book', good, OPEN)).toEqual({})
  })

  it.each([
    ['window', { window: '' }],
    ['title', { title: '  ' }],
    ['genre', { genre: '' }],
    ['genre', { genre: 'Poetry' }],
    ['words', { words: '900' }],
    ['words', { words: '84,000.5' }],
    ['pitch', { pitch: 'Too short.' }],
  ])('flags %s', (field, change) => {
    expect(Object.keys(stepErrors('book', { ...good, ...change }, OPEN))).toContain(field)
  })

  it('checks the opening and the author details', () => {
    expect(stepErrors('pages', { opening: 'short' }).opening).toMatch(/at least 150/)
    expect(stepErrors('pages', { opening: 'word '.repeat(3001) }).opening).toMatch(/no more than 3,000/)
    const e = stepErrors('check', { author_name: '', email: 'x', consent: false })
    expect(Object.keys(e).sort()).toEqual(['author_name', 'consent', 'email'])
  })
})

describe('formatting', () => {
  it('normalises references and tokens however they are typed', () => {
    expect(normaliseRef(' spring0172 ')).toBe('SPRING-0172')
    expect(normaliseRef('AUTUMN-0012')).toBe('AUTUMN-0012')
    expect(normaliseToken('k7qp m2xw')).toBe('K7QP-M2XW')
    expect(normaliseToken('k7q')).toBe('K7Q')
    expect(normaliseToken('k7qpm2xwzzzz')).toBe('K7QP-M2XW')
  })

  it('writes dates and signed numbers the British way', () => {
    expect(longDate('2027-03-12')).toBe('12 March 2027')
    expect(signed(1.234)).toBe('+1.2')
    expect(signed(-2.8)).toBe('−2.8')
    expect(signed(0)).toBe('0.0')
  })
})

describe('tide gauge', () => {
  it('fills with the share of places taken and never overflows', () => {
    expect(tideLevel(225, 450)).toBe(0.5)
    expect(tideLevel(900, 450)).toBe(1)
    expect(tideLevel(5, 0)).toBe(0)
    expect(wavePath(0.5)).toMatch(/^M 0 320 L 0 160\.0/)
    expect(gaugeTicks(450, 100).map((t) => t.value)).toEqual([0, 100, 200, 300, 400])
  })

  it('says what state the window is in', () => {
    const w = contract.stats.window
    expect(windowSentence(w)).toBe(`${w.remaining} places left · closes in ${w.days_left} days`)
    expect(windowSentence({ ...w, state: 'full' })).toMatch(/^Full/)
    expect(windowSentence({ ...w, state: 'upcoming' })).toBe('Not open yet')
  })
})
