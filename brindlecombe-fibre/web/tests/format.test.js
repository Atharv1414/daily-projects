import { describe, expect, it } from 'vitest'
import { monthName, normalisePostcode, percent, pounds, shortDate } from '../src/lib/format.js'

describe('format', () => {
  it('formats pounds, whole or exact', () => {
    expect(pounds(9000000)).toBe('£90,000')
    expect(pounds(3300, { exact: true })).toBe('£33.00')
    expect(pounds(3350)).toBe('£33.50')
  })

  it('formats percentages and months', () => {
    expect(percent(0.3475, 1)).toBe('34.8%')
    expect(monthName('2027-01')).toBe('January 2027')
    expect(monthName(null)).toBe('to be scheduled')
    expect(shortDate('2026-12-14')).toBe('14 Dec')
    expect(shortDate('2027-02-01')).toBe('1 Feb 2027')
  })

  it.each([
    ['bc24tl', 'BC2 4TL'],
    [' BC2   4TL ', 'BC2 4TL'],
    ['ec1a1bb', 'EC1A 1BB'],
    ['BC2', null],
    ['12345', null],
    ['', null],
  ])('normalises postcode %j', (raw, expected) => {
    expect(normalisePostcode(raw)).toBe(expected)
  })
})
