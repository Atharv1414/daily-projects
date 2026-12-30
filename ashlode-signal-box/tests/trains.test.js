import { describe, expect, it } from 'vitest'
import { DOWN, placeOn, ROUTES } from '../src/box/line.js'
import { frameOf, isPulled } from '../src/box/locking.js'
import { due, report, TIMETABLE, wallClock } from '../src/box/shift.js'
import { advise, armIsOff, heldByTrain, newBox, offer, SERVICES, tick, TRAIN_LENGTH, work } from '../src/box/trains.js'

const run = (box, seconds) => {
  for (let i = 0; i < seconds * 20; i++) box = tick(box, 0.05)
  return box
}
const pull = (box, ...numbers) => numbers.reduce((b, n) => {
  const result = work(b, n)
  expect(result.moved, `lever ${n}`).toBe(true)
  return result.box
}, box)
const seeded = (seed) => () => {
  seed = (seed * 1664525 + 1013904223) >>> 0
  return seed / 2 ** 32
}

describe('a train', () => {
  it('waits at a signal at danger, and goes when it clears', () => {
    let box = run(offer(newBox(), 'downMain'), 10)
    expect(box.trains[0].stoppedAt).toBe(2)
    expect(box.waited).toBeGreaterThan(3)
    box = run(pull(box, 14, 5, 2, 4), 14)
    expect(box.trains).toEqual([])
    expect(box.gone).toHaveLength(1)
  })

  it('puts the signal back to danger behind it, and the lever must follow before it is used again', () => {
    let box = run(offer(pull(newBox(), 14, 5, 2), 'downMain'), 6)
    expect([isPulled(box.frame, 2), armIsOff(box, 2)]).toEqual([true, false])
    box = pull(box, 2)
    expect(work(box, 2).held).toBe('there is still a train ahead')
  })

  it('holds the gates and the point lock until it is clear of them', () => {
    let box = pull(run(offer(pull(newBox(), 14, 5, 2), 'downMain'), 6.4), 2)
    expect(heldByTrain(box, 14)).toMatch(/crossing/)
    expect(work(box, 5)).toMatchObject({ moved: false, held: 'the train is on the junction' })
    box = run(box, 9)
    expect([heldByTrain(box, 14), heldByTrain(box, 5)]).toEqual([null, null])
  })

  it('runs faster under a clear distant', () => {
    const warned = run(offer(newBox(), 'downMain'), 2).trains[0].at
    const clear = run(offer(pull(newBox(), 14, 5, 2, 4, 1), 'downMain'), 2).trains[0].at
    expect(clear).toBeGreaterThan(warned * 1.5)
  })

  it('will not meet another on the single line: the staff is out', () => {
    const box = run(offer(newBox(), 'upBranch'), 3)
    expect(work(pull(box, 14, 6, 5), 3).held).toMatch(/staff/)
  })
})

describe('the advice', () => {
  it.each(Object.keys(SERVICES))('gets a train through by itself: %s', (route) => {
    let box = offer(newBox(), route)
    for (let i = 0; i < 2000 && box.trains.length > 0; i++) {
      const next = box.trains[0].at < ROUTES[route].stops[0].at ? advise(box, route)?.[0] : undefined
      if (next) box = pull(box, next)
      box = tick(box, 0.05)
    }
    expect(box.gone).toHaveLength(1)
    expect(box.waited).toBe(0)
  })

  it('starts by putting a used signal back', () => {
    const box = run(offer(pull(newBox(), 14, 5, 2, 4, 1), 'downMain'), 16)
    expect(box.trains).toEqual([])
    expect(advise(box, 'downMain')[0]).toBe(1) // the distant relies on 2, so it goes first
  })
})

it('keeps the next train back until the last one is past the home signal', () => {
  let box = run(offer(offer(newBox(), 'upMain', 'first'), 'upMain', 'second'), 12)
  expect([box.trains.length, box.queue.length]).toEqual([1, 1])
  box = run(pull(box, 12), 3)
  expect(box.trains.map((t) => t.label)).toEqual(['first', 'second'])
})

describe('whatever anybody does with the levers', () => {
  it('no trains touch, no points move under a train and no train meets an open gate', () => {
    let passages = 0
    for (let seed = 1; seed <= 40; seed++) {
      const random = seeded(seed * 97)
      let box = newBox()
      for (let step = 0; step < 6000; step++) {
        if (random() < 0.01 && box.queue.length < 3) box = offer(box, Object.keys(SERVICES)[Math.floor(random() * 4)])
        if (random() < 0.25) {
          // Mostly sensible, sometimes a monkey.
          const wanted = box.trains.length && random() < 0.8 ? advise(box, box.trains[Math.floor(random() * box.trains.length)].route)?.[0] : null
          const n = wanted ?? 1 + Math.floor(random() * 14)
          box = work(box, n).box
        }
        box = tick(box, 0.1)
        check(box, seed, step)
      }
      passages += box.gone.length
    }
    expect(passages).toBeGreaterThan(400)
  }, 30_000)

  function check(box, seed, step) {
    const where = `seed ${seed} step ${step}`
    const parts = box.trains.map((t) => Array.from({ length: 9 }, (_, i) => placeOn(ROUTES[t.route], Math.max(0, t.at - (TRAIN_LENGTH * i) / 8))).filter((p) => p.x > 0 && p.x < 1000))
    for (let a = 0; a < parts.length; a++) {
      for (let b = a + 1; b < parts.length; b++) {
        for (const p of parts[a]) for (const q of parts[b]) if (Math.hypot(p.x - q.x, p.y - q.y) < 9) throw new Error(`trains met, ${where} ${JSON.stringify(box.trains)} frame ${box.frame.toString(2)}`)
      }
    }
    box.trains.forEach((train, i) => {
      const xs = parts[i].map((p) => p.x)
      if (xs.length === 0) return
      const over = (x) => Math.min(...xs) < x && Math.max(...xs) > x
      const onDown = parts[i].some((p) => p.y === DOWN)
      if (over(250) && !isPulled(box.frame, 14)) throw new Error(`gates open under a train, ${where}`)
      const branch = train.route.endsWith('Branch')
      if (over(600) && (onDown || branch) && train.route !== 'upMain' && isPulled(box.frame, 6) !== branch) throw new Error(`points 6 wrong under a train, ${where}`)
      if (over(480) && train.route !== 'upMain' && isPulled(box.frame, 7) !== (train.route === 'upBranch')) throw new Error(`crossover wrong under a train, ${where}`)
    })
  }
})

describe('the shift', () => {
  it('can be worked perfectly', () => {
    let box = newBox()
    let offered = 0
    for (let i = 0; i < 20_000 && box.gone.length < TIMETABLE.length; i++) {
      for (const t of due(box.clock, offered)) {
        box = offer(box, t.route, t.label)
        offered++
      }
      // Attend to the train nearest its next signal, one lever every half second.
      if (i % 10 === 0) {
        const next = box.trains.map((t) => ({ t, stop: ROUTES[t.route].stops.find((s) => s.at > t.at) })).filter((x) => x.stop).sort((a, b) => a.stop.at - a.t.at - (b.stop.at - b.t.at))
        for (const { t } of next) {
          const move = advise(box, t.route)?.[0]
          if (move) {
            box = work(box, move).box
            break
          }
        }
      }
      box = tick(box, 0.05)
    }
    expect(box.gone).toHaveLength(TIMETABLE.length)
    expect(report(box).waited).toBeLessThan(20)
  })

  it('keeps the wall clock and offers trains when they are due', () => {
    expect([wallClock(0), wallClock(10), wallClock(290)]).toEqual(['10.13', '10.14', '10.42'])
    expect(due(21, 1).map((t) => t.label)).toEqual(['10.17 to Merrow'])
  })

  it('judges the morning by how long trains waited', () => {
    const box = { ...newBox(frameOf([])), gone: [1, 2] }
    expect(report({ ...box, waited: 0 }).verdict).toMatch(/clear run/)
    expect(report({ ...box, waited: 200 }).verdict).toMatch(/tea/)
  })
})
