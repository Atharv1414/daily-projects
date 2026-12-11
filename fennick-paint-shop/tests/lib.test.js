import { describe, expect, it } from 'vitest'
import { basketReducer, loadBasket, priceOf, saveBasket, totals } from '../src/lib/basket.js'
import { biggestTinsOnly, cheapestTins, DOOR_AREA, litresNeeded, readRoom, roomArea } from '../src/lib/calculator.js'
import { COLOURS, filterColours, finishById, FINISHES, money } from '../src/lib/catalogue.js'
import { deliveryCost, deliveryOptions, isRemote, nextDayArrival, normalisePostcode, orderReference, validateCheckout } from '../src/lib/checkout.js'
import { contrastRatio, hexToRgb, inkOn, kelvinToLinear, lrv, lrvContrast, rgbToHex, sceneLight, underLight } from '../src/lib/colour.js'
import { parseSelection } from '../src/pages/LightCheck.jsx'

describe('colour science', () => {
  it('round-trips hex and rejects junk', () => {
    expect(rgbToHex(hexToRgb('#3f6177'))).toBe('#3f6177')
    expect(() => hexToRgb('blue')).toThrow()
  })

  it('gives white an LRV of 100 and black 0', () => {
    expect(lrv('#ffffff')).toBe(100)
    expect(lrv('#000000')).toBe(0)
    expect(lrv('#777777')).toBeCloseTo(18.4, 1)
  })

  it('matches the WCAG contrast ratio for black on white', () => {
    expect(contrastRatio('#000000', '#ffffff')).toBeCloseTo(21, 5)
    expect(contrastRatio('#ffffff', '#ffffff')).toBe(1)
  })

  it('checks the BS 8300 30-point LRV difference', () => {
    expect(lrvContrast('#f3f1ea', '#253b4c').meetsGuidance).toBe(true)
    expect(lrvContrast('#d3d6d4', '#e9eaea').meetsGuidance).toBe(false)
  })

  it('picks whichever ink reads better on each colour', () => {
    for (const c of COLOURS) {
      const other = inkOn(c.hex) === '#ffffff' ? '#1b2330' : '#ffffff'
      expect(contrastRatio(c.hex, inkOn(c.hex))).toBeGreaterThanOrEqual(contrastRatio(c.hex, other))
    }
    // Some mid tones reach neither 4.5:1 with dark ink nor with white, which is why names are printed on the card, not on the paint.
    expect(COLOURS.some((c) => contrastRatio(c.hex, inkOn(c.hex)) < 4.5)).toBe(true)
  })

  it('treats 6500 K as neutral, warm light as red-heavy and north light as blue-heavy', () => {
    kelvinToLinear(6500).forEach((v) => expect(v).toBeCloseTo(1, 5))
    const [r, , b] = kelvinToLinear(2700)
    expect(r).toBeGreaterThan(b)
    const [r2, , b2] = kelvinToLinear(7500)
    expect(b2).toBeGreaterThan(r2)
  })

  it('makes a grey look bluer in a north room than a south one', () => {
    const north = hexToRgb(underLight('#a9b0ae', { aspect: 'north', time: 'midday' }))
    const south = hexToRgb(underLight('#a9b0ae', { aspect: 'south', time: 'midday' }))
    expect(north[2] - north[0]).toBeGreaterThan(south[2] - south[0])
  })

  it('uses the bulb in the evening, whichever way the room faces', () => {
    expect(sceneLight({ aspect: 'north', time: 'evening', bulb: 'warm' }).kelvin).toBe(2700)
    expect(sceneLight({ aspect: 'south', time: 'evening', bulb: 'cool' }).kelvin).toBe(4000)
  })
})

describe('catalogue', () => {
  it('has thirty colours with unique slugs and plausible LRVs', () => {
    expect(COLOURS).toHaveLength(30)
    expect(new Set(COLOURS.map((c) => c.slug)).size).toBe(30)
    COLOURS.forEach((c) => expect(c.lrv).toBeGreaterThan(0))
  })

  it('filters by family, lightness and words, and sorts', () => {
    expect(filterColours({ family: 'blues' }).every((c) => c.family === 'blues')).toBe(true)
    expect(filterColours({ lightness: 'dark' }).every((c) => c.lrv < 25)).toBe(true)
    expect(filterColours({ q: 'front door' }).map((c) => c.slug)).toContain('lugger-blue')
    const light = filterColours({ sort: 'light' })
    expect(light[0].lrv).toBeGreaterThanOrEqual(light.at(-1).lrv)
  })

  it('ignores unknown filter values instead of showing nothing', () => {
    expect(filterColours({ family: 'plaid', lightness: 'glow', sort: 'random' })).toHaveLength(30)
  })

  it('formats money in pounds', () => {
    expect(money(46)).toBe('£46.00')
  })
})

describe('paint calculator', () => {
  it('takes doors and windows off the walls', () => {
    const area = roomArea({ length: 4, width: 3, height: 2.5, doors: 1, windows: 1, windowWidth: 1, windowHeight: 1 })
    expect(area.walls).toBe(35)
    expect(area.openings).toBeCloseTo(DOOR_AREA + 1, 2)
    expect(area.ceiling).toBe(0)
  })

  it('adds the ceiling when asked', () => {
    expect(roomArea({ length: 4, width: 3, height: 2.5, ceiling: true }).ceiling).toBe(12)
  })

  it('works out litres with coats, a mist coat and 10% wastage', () => {
    expect(litresNeeded({ area: 26, coverage: 13, coats: 2 })).toBeCloseTo(4.4, 2)
    expect(litresNeeded({ area: 26, coverage: 13, coats: 2, mist: true })).toBeCloseTo(7.04, 2)
    expect(litresNeeded({ area: 0, coverage: 13, coats: 2 })).toBe(0)
  })

  it('validates measurements with helpful messages', () => {
    const { errors } = readRoom({ length: '', width: '90', height: '2.4', doors: '1.5', windows: '0', windowWidth: '1', windowHeight: '1' })
    expect(errors.length).toBe('Enter a number')
    expect(errors.width).toMatch(/from 0.5 to 30/)
    expect(errors.doors).toBe('Enter a whole number')
    expect(errors.height).toBeUndefined()
  })

  it('finds the cheapest tins, beating "just buy big tins"', () => {
    const sizes = finishById('chalk-matt').sizes
    const best = cheapestTins(sizes, 5.84)
    expect(best.packs.map((p) => [p.litres, p.count])).toEqual([[5, 1], [1, 1]])
    expect(best.cost).toBe(106)
    expect(biggestTinsOnly(sizes, 5.84).cost).toBe(164)
    // "Largest tin that fits, then fill up" would buy 2.5 + 1 + 1 L for £94; one 5 L tin is cheaper.
    expect(cheapestTins(sizes, 4)).toMatchObject({ cost: 82, tins: 1 })
  })

  it('never buys less than needed and is optimal against brute force', () => {
    for (const finish of FINISHES) {
      for (let litres = 0.3; litres <= 14; litres += 0.7) {
        const best = cheapestTins(finish.sizes, litres)
        expect(best.litres).toBeGreaterThanOrEqual(litres - 1e-9)
        let brute = Infinity
        const [a, b = { litres: 0, price: 0 }, c = { litres: 0, price: 0 }] = finish.sizes
        for (let i = 0; i <= 15; i++) for (let j = 0; j <= 8; j++) for (let k = 0; k <= 4; k++) {
          if (i * a.litres + j * b.litres + k * c.litres >= litres - 1e-9) brute = Math.min(brute, i * a.price + j * b.price + k * c.price)
        }
        expect(best.cost).toBeCloseTo(brute, 2)
      }
    }
  })
})

describe('basket', () => {
  const add = (lines, slug, finishId, litres, qty = 1) => basketReducer(lines, { type: 'add', slug, finishId, litres, qty })

  it('takes prices from the price list and merges repeat adds', () => {
    let lines = add([], 'samphire', 'chalk-matt', 2.5)
    lines = add(lines, 'samphire', 'chalk-matt', 2.5, 2)
    expect(lines).toHaveLength(1)
    expect(lines[0]).toMatchObject({ price: 46, qty: 3 })
  })

  it('refuses unknown products and sizes', () => {
    expect(add([], 'no-such-colour', 'chalk-matt', 2.5)).toEqual([])
    expect(add([], 'samphire', 'chalk-matt', 3)).toEqual([])
    expect(priceOf('samphire', 'tester', 0.1)).toBe(4.5)
  })

  it('caps quantities at 20 and removes lines set to zero', () => {
    let lines = add([], 'thrift', 'eggshell', 0.75, 50)
    expect(lines[0].qty).toBe(20)
    lines = basketReducer(lines, { type: 'setQty', key: lines[0].key, qty: 0 })
    expect(lines).toEqual([])
  })

  it('totals with delivery and shows the VAT inside the price', () => {
    const lines = add([], 'gorse', 'chalk-matt', 1, 2)
    const t = totals(lines, 'standard', 'TR19 7AA')
    expect(t).toMatchObject({ subtotal: 48, shipping: 5.95, total: 53.95, items: 2 })
    expect(t.vat).toBeCloseTo(8.99, 2)
  })

  it('survives a corrupted or tampered saved basket', () => {
    const store = new Map()
    const storage = { getItem: (k) => store.get(k) ?? null, setItem: (k, v) => store.set(k, v) }
    saveBasket(add([], 'gorse', 'chalk-matt', 1), storage)
    expect(loadBasket(storage)).toHaveLength(1)
    store.set('fennick-basket-v1', JSON.stringify([{ slug: 'gorse', finishId: 'chalk-matt', litres: 1, qty: 1, price: 0.01 }, { slug: 'x' }]))
    expect(loadBasket(storage)[0].price).toBe(24)
    store.set('fennick-basket-v1', '{not json')
    expect(loadBasket(storage)).toEqual([])
  })
})

describe('checkout rules', () => {
  it('normalises UK postcodes and rejects others', () => {
    expect(normalisePostcode(' tr19 7aa ')).toBe('TR19 7AA')
    expect(normalisePostcode('SW1A1AA')).toBe('SW1A 1AA')
    expect(normalisePostcode('12345')).toBeNull()
  })

  it.each([
    ['HS1 2AB', true],
    ['PA20 0AA', true],
    ['PA1 1AA', false],
    ['TR21 0AA', true],
    ['TR19 7AA', false],
    ['BT1 1AA', true],
    ['KA27 8AA', true],
  ])('treats %s as remote: %s', (postcode, remote) => {
    expect(isRemote(postcode)).toBe(remote)
  })

  it('offers letterbox post only for tester-only baskets', () => {
    expect(deliveryOptions([{ finishId: 'tester' }])).toEqual(['letterbox', 'standard'])
    expect(deliveryOptions([{ finishId: 'tester' }, { finishId: 'chalk-matt' }])).toEqual(['standard', 'nextDay'])
    expect(deliveryOptions([])).toEqual([])
  })

  it('gives free standard delivery from £60 but still charges the remote surcharge', () => {
    expect(deliveryCost('standard', 60, 'TR19 7AA')).toBe(0)
    expect(deliveryCost('standard', 59.99, 'TR19 7AA')).toBe(5.95)
    expect(deliveryCost('standard', 80, 'HS1 2AB')).toBe(8)
    expect(deliveryCost('letterbox', 9, 'HS1 2AB')).toBe(2.5)
  })

  it('works out next-day arrival in UK time, skipping weekends', () => {
    expect(nextDayArrival(new Date('2026-12-09T13:59:00Z'))).toBe('2026-12-10') // Wed before 2pm GMT
    expect(nextDayArrival(new Date('2026-12-09T14:01:00Z'))).toBe('2026-12-11') // Wed after 2pm
    expect(nextDayArrival(new Date('2026-12-11T15:00:00Z'))).toBe('2026-12-15') // Fri after 2pm → Tue
    expect(nextDayArrival(new Date('2026-06-10T13:30:00Z'))).toBe('2026-06-12') // 14:30 BST is after 2pm in the UK
  })

  it('validates the form and refuses Crown dependencies', () => {
    const lines = [{ key: 'a', finishId: 'chalk-matt', qty: 1 }]
    const bad = validateCheckout({ name: 'A', email: 'nope', phone: '12', line1: '', town: '', postcode: 'JE2 3AB', delivery: 'letterbox' }, lines)
    expect(Object.keys(bad.errors).sort()).toEqual(['delivery', 'email', 'line1', 'name', 'phone', 'postcode', 'town'])
    expect(bad.errors.postcode).toMatch(/Channel Islands/)
    const good = validateCheckout({ name: 'Morwenna Pascoe', email: 'm@example.com', phone: '01736 555 019', line1: '4 Quay Hill', town: 'Penzance', postcode: 'tr18 4aa', delivery: 'standard' }, lines)
    expect(good).toMatchObject({ ok: true, order: { postcode: 'TR18 4AA' } })
  })

  it('makes stable, readable order references', () => {
    const lines = [{ key: 'a|b|1', qty: 2 }]
    expect(orderReference(lines, 1)).toMatch(/^FPW-[0-9A-Z]{7}$/)
    expect(orderReference(lines, 1)).toBe(orderReference(lines, 1))
    expect(orderReference(lines, 2)).not.toBe(orderReference(lines, 1))
  })
})

describe('light check selection', () => {
  it('keeps known colours, drops duplicates and caps at three', () => {
    expect(parseSelection('fog-bell,nope,fog-bell,thrift,gorse,samphire')).toEqual(['fog-bell', 'thrift', 'gorse'])
    expect(parseSelection(undefined)).toEqual([])
  })
})
