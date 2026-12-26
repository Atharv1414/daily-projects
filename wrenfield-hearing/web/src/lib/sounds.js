/** Everyday sounds made with Web Audio, heard through a chart's worth of filters. */
import { PITCHES } from './hearing.js'

export const EVERYDAY = {
  birds: { name: 'Birdsong', where: 'High and thin. Often the first to go.' },
  bell: { name: 'A doorbell', where: 'Two notes in the middle of the chart.' },
  kettle: { name: 'A kettle', where: 'A hiss right across the high pitches.' },
}

/** Gain for each pitch, so that a 40 dB loss takes 40 dB away. Capped: filters are not ears. */
export const gainsFor = (chart) => chart.map((loss) => -Math.min(60, Math.max(0, loss)))

function tone(context, out, { from, to = from, start, length, volume = 0.2 }) {
  const oscillator = context.createOscillator()
  const envelope = context.createGain()
  oscillator.frequency.setValueAtTime(from, start)
  oscillator.frequency.exponentialRampToValueAtTime(to, start + length)
  envelope.gain.setValueAtTime(0.0001, start)
  envelope.gain.exponentialRampToValueAtTime(volume, start + Math.min(0.02, length / 4))
  envelope.gain.exponentialRampToValueAtTime(0.0001, start + length)
  oscillator.connect(envelope).connect(out)
  oscillator.start(start)
  oscillator.stop(start + length + 0.05)
}

const PLAY = {
  birds(context, out, t) {
    for (let i = 0; i < 9; i += 1) {
      tone(context, out, { from: 3800 + (i % 3) * 700, to: 5600 - (i % 2) * 1300, start: t + i * 0.21, length: 0.13, volume: 0.12 })
    }
  },
  bell(context, out, t) {
    for (const [pitch, at] of [[660, 0], [1320, 0], [523, 0.55], [1046, 0.55]]) {
      tone(context, out, { from: pitch, start: t + at, length: 1.2, volume: 0.14 })
    }
  },
  kettle(context, out, t) {
    const seconds = 2
    const buffer = context.createBuffer(1, context.sampleRate * seconds, context.sampleRate)
    const data = buffer.getChannelData(0)
    for (let i = 0; i < data.length; i += 1) data[i] = (Math.random() * 2 - 1) * 0.12 * (i / data.length)
    const noise = context.createBufferSource()
    const high = context.createBiquadFilter()
    high.type = 'highpass'
    high.frequency.value = 2500
    noise.buffer = buffer
    noise.connect(high).connect(out)
    noise.start(t)
  },
}

let shared
export function play(name, chart) {
  const Context = window.AudioContext ?? window.webkitAudioContext
  if (!Context) return false
  shared ??= new Context()
  shared.resume?.()
  let input = null
  let last = null
  gainsFor(chart).forEach((gain, i) => {
    const filter = shared.createBiquadFilter()
    filter.type = i === 0 ? 'lowshelf' : i === PITCHES.length - 1 ? 'highshelf' : 'peaking'
    filter.frequency.value = PITCHES[i]
    filter.Q.value = 1.4
    filter.gain.value = gain
    if (last) last.connect(filter)
    else input = filter
    last = filter
  })
  last.connect(shared.destination)
  PLAY[name](shared, input, shared.currentTime + 0.05)
  return true
}
