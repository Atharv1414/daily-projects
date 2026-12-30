/* Beats sent from one box to the next. A dash is a pause: 3-1 is three beats, a pause, one beat. */
export const CODES = [
  { code: '1', means: 'Call attention', when: 'Before anything else. Are you there?' },
  { code: '4', means: 'Is the line clear for an express?', when: 'Offering a fast passenger train.' },
  { code: '3-1', means: 'Is the line clear for a stopping train?', when: 'Offering an ordinary passenger train.' },
  { code: '3-2', means: 'Is the line clear for a heavy goods train?', when: 'Here, that means stone.' },
  { code: '2-3', means: 'Is the line clear for an engine on its own?', when: 'An engine going to fetch something.' },
  { code: '2', means: 'Train entering section', when: 'It has just passed my last signal. It is yours now.' },
  { code: '2-1', means: 'Train out of section', when: 'It has arrived whole, with its tail lamp. The line is free.' },
  { code: '6', means: 'Obstruction: danger', when: 'Stop everything. The only code sent without calling attention first.' },
  { code: '5-5-5', means: 'Opening the box', when: 'First thing in the morning.' },
  { code: '7-5-5', means: 'Closing the box', when: 'Last thing at night.' },
]
export const PAUSE = 620
export const FINISHED = 1500

export const beats = (code) => code.split('-').reduce((sum, n) => sum + Number(n), 0)

/** Turns the times of a visitor's taps (in milliseconds) into a code. */
export function readTaps(times) {
  if (times.length === 0) return ''
  const groups = [1]
  for (let i = 1; i < times.length; i++) {
    if (times[i] - times[i - 1] >= PAUSE) groups.push(1)
    else groups[groups.length - 1]++
  }
  return groups.join('-')
}

/** When each beat of a code should sound, in milliseconds from now. */
export function schedule(code) {
  const times = []
  let at = 0
  for (const group of code.split('-')) {
    for (let i = 0; i < Number(group); i++) {
      times.push(at)
      at += 270
    }
    at += 540
  }
  return times
}

export const meaning = (code) => CODES.find((c) => c.code === code)

/** One stroke on a block bell, made in the browser. Does nothing where there is no sound. */
export function createBell(Context = globalThis.AudioContext) {
  let context
  return {
    ring(delay = 0) {
      if (!Context) return
      context ??= new Context()
      void context.resume?.()
      const at = context.currentTime + delay / 1000
      for (const [ratio, gain, decay] of [[1, 0.22, 0.9], [2.76, 0.12, 0.5], [5.4, 0.06, 0.2]]) {
        const tone = context.createOscillator()
        const level = context.createGain()
        tone.frequency.value = 1180 * ratio
        level.gain.setValueAtTime(0.0001, at)
        level.gain.exponentialRampToValueAtTime(gain, at + 0.003)
        level.gain.exponentialRampToValueAtTime(0.0001, at + decay)
        tone.connect(level).connect(context.destination)
        tone.start(at)
        tone.stop(at + decay)
      }
    },
  }
}
