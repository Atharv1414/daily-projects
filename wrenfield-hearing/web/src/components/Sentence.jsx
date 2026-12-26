import { hear, plain } from '../lib/hearing.js'

/**
 * A sentence whose letters are as heavy as they are loud. Letters that can't be heard are gone, with
 * their space kept. Each letter reserves the width of its heaviest form, so lines never reflow.
 */
export default function Sentence({ words, charts, place, className = '' }) {
  const result = hear(words, charts, place)
  return (
    <figure className={`sentence ${className}`}>
      <p className="sentence__line" aria-hidden="true">
        {result.words.map((word, w) => (
          <span key={w} className="sentence__word">
            {word.map((part, i) => (
              <span key={i} className={part.weight === null ? 'letter letter--lost' : 'letter'} data-letters={part.letters}>
                {part.weight !== null && <span style={{ fontWeight: part.weight }}>{part.letters}</span>}
              </span>
            ))}
          </span>
        ))}
      </p>
      <figcaption>
        <span className="visually-hidden">The sentence is: “{plain(words)}.” </span>
        <span aria-live="polite">
          {result.missing.length === 0
            ? `All ${result.total} sounds get through.`
            : `${result.heard} of ${result.total} sounds get through. Missing: ${result.missing.join(', ')}.`}
        </span>
      </figcaption>
    </figure>
  )
}
