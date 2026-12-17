import { STEPS } from '../lib/words.js'

/** Numbered progress rail. Finished steps are links back; later ones are not reachable yet. */
export default function Stepper({ current, done, onGo }) {
  return (
    <ol className="stepper" aria-label="Your submission">
      {STEPS.map((step, i) => {
        const state = step.id === current ? 'current' : done.includes(step.id) ? 'done' : 'todo'
        return (
          <li key={step.id} className={`stepper__step stepper__step--${state}`}>
            {state === 'done' ? (
              <button type="button" className="stepper__button" onClick={() => onGo(step.id)}>
                <span className="stepper__number" aria-hidden="true">
                  {i + 1}
                </span>
                <span>
                  {step.label}
                  <span className="visually-hidden"> (done, go back)</span>
                </span>
              </button>
            ) : (
              <span className="stepper__button" aria-current={state === 'current' ? 'step' : undefined}>
                <span className="stepper__number" aria-hidden="true">
                  {i + 1}
                </span>
                <span>{step.label}</span>
              </span>
            )}
          </li>
        )
      })}
    </ol>
  )
}
