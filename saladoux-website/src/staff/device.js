/**
 * Keeps the kitchen's tablet awake and able to make a sound. Browsers allow neither until someone
 * has touched the page, and an iPad takes both back after a call or another app, so wake() is
 * called on every touch and does only what is missing.
 */
let audio = null
let lock = null
let tell = () => {}

const hasSound = () => audio?.state === 'running'

/** Calls `fn` with true or false whenever sound starts or stops working. Returns a function that stops it. */
export function watchSound(fn) {
  tell = fn
  fn(hasSound())
  return () => { tell = () => {} }
}

async function startSound() {
  if (hasSound()) return
  try {
    if (!audio) {
      if (navigator.audioSession) navigator.audioSession.type = 'playback' // heard even when an iPad is set to silent
      audio = new AudioContext()
      audio.onstatechange = () => tell(hasSound())
    }
    await audio.resume()
  } catch {
    // No sound on this device. The screen says so.
  }
}

async function stayAwake() {
  if (lock?.released === false || document.visibilityState !== 'visible') return
  try {
    lock = await navigator.wakeLock.request('screen')
  } catch {
    // An older tablet, or a nearly flat battery. docs/KITCHEN.md says which setting to change.
  }
}

export const wake = () => Promise.all([startSound(), stayAwake()])

/** Four notes, loud enough for a kitchen. */
export function chime() {
  if (!hasSound()) return
  for (const [at, hz] of [[0, 660], [0.18, 880], [0.36, 660], [0.54, 880]]) {
    const start = audio.currentTime + at
    const note = audio.createOscillator()
    const volume = audio.createGain()
    note.frequency.value = hz
    volume.gain.setValueAtTime(0.5, start)
    volume.gain.exponentialRampToValueAtTime(0.001, start + 0.4)
    note.connect(volume).connect(audio.destination)
    note.start(start)
    note.stop(start + 0.4)
  }
}

/** Waits for the sound and nothing else, because a tablet may never answer about keeping its screen on. */
export async function testSound() {
  await startSound()
  chime()
}
