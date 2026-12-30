import { useState } from 'react'
import { lever } from '../box/levers.js'
import { isPulled } from '../box/locking.js'
import { useReducedMotion } from '../lib/useReducedMotion.js'
import Frame from './Frame.jsx'
import LineDiagram from './LineDiagram.jsx'

const list = (words) => new Intl.ListFormat('en-GB').format(words)

/** Says what a lever just did, or exactly why it would not. */
export function explain(answer, box) {
  if (!answer) return null
  const { n, moved, held, by } = answer
  if (moved) return `${n}, ${lever(n).name}: ${isPulled(box.frame, n) ? 'pulled' : 'back in the frame'}.`
  if (held) return `Lever ${n} will not move: ${held}.`
  const pulled = by.filter((b) => b.mustBe === 'pulled').map((b) => `${b.n} (${lever(b.n).name})`)
  const back = by.filter((b) => b.mustBe === 'back').map((b) => `${b.n} (${lever(b.n).name})`)
  const parts = [pulled.length && `pull ${list(pulled)}`, back.length && `put back ${list(back)}`].filter(Boolean)
  return `Lever ${n} will not move. First ${parts.join(', and ')}.`
}

export default function Bench({ box, answer, next, onPull, children }) {
  const [looking, setLooking] = useState(null)
  const [seen, setSeen] = useState(null)
  const stepped = useReducedMotion()
  const fresh = answer && seen !== answer
  const look = (n) => {
    setLooking(n)
    if (answer && n !== answer.n) setSeen(answer)
  }
  return (
    <div className="bench">
      <LineDiagram box={box} stepped={stepped} />
      <Frame box={box} answer={fresh ? answer : null} next={next} onPull={onPull} onLook={look} />
      <div className="bench__foot">
        <p className={`bench__says${fresh && !answer.moved ? ' bench__says--no' : ''}`}>
          <span role="status">{fresh ? explain(answer, box) : ''}</span>
          {!fresh && (looking ? <><b>{looking}, {lever(looking).name}.</b> {lever(looking).does}</> : 'Pull a lever. If it is not safe, it will not move, and this line will tell you why.')}
        </p>
        {children}
      </div>
    </div>
  )
}
