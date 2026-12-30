/** One Saturday morning. Times are seconds of play; the clock on the wall runs six times faster than the visitor's. */
export const TIMETABLE = [
  { at: 4, route: 'downMain', label: '10.14 to Ashlode' },
  { at: 20, route: 'upMain', label: '10.17 to Merrow' },
  { at: 40, route: 'downBranch', label: '10.21 stone empties' },
  { at: 62, route: 'upMain', label: '10.25 to Merrow' },
  { at: 82, route: 'upBranch', label: '10.29 loaded stone' },
  { at: 96, route: 'downMain', label: '10.32 to Ashlode' },
]
const OPENS = 10 * 3600 + 13 * 60

export function wallClock(seconds) {
  const total = OPENS + Math.floor(seconds * 6)
  return `${Math.floor(total / 3600)}.${String(Math.floor(total / 60) % 60).padStart(2, '0')}`
}

/** Trains that should have been offered by now but have not been. */
export const due = (clock, offered) => TIMETABLE.slice(offered).filter((t) => t.at <= clock)

/** What the inspector writes in the book. */
export function report(box) {
  const waited = Math.round(box.waited)
  const road = Math.round(box.roadShut)
  let verdict = 'Every train got through and nothing met anything it should not have. That is the job.'
  if (waited === 0) verdict = 'A clear run for every train. The inspector has nothing to write down, and is disappointed.'
  else if (waited <= 20) verdict = 'A signalman would call that a quiet morning.'
  else if (waited > 90) verdict = 'The drivers have all had their tea. Nobody was in danger, though: the frame saw to that.'
  return { waited, road, moves: box.moves, trains: box.gone.length, verdict }
}
