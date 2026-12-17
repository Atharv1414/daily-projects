/** One radio group per criterion, 1–5, as a row of tide marks. */
const LABELS = { 1: 'not there', 2: 'weak', 3: 'promising', 4: 'strong', 5: 'exceptional' }

export default function Rubric({ rubric, scores, onChange, errors = {} }) {
  return (
    <div className="rubric">
      {rubric.map((c) => (
        <fieldset key={c.key} className={`rubric__row ${errors[c.key] ? 'rubric__row--error' : ''}`}>
          <legend className="rubric__legend">
            <span className="rubric__key">{c.key}</span>
            <span className="rubric__question">{c.question}</span>
          </legend>
          <div className="rubric__scale">
            {[1, 2, 3, 4, 5].map((n) => (
              <label key={n} className="rubric__option">
                <input
                  type="radio"
                  name={`score-${c.key}`}
                  value={n}
                  checked={scores[c.key] === n}
                  onChange={() => onChange({ ...scores, [c.key]: n })}
                />
                <span className="rubric__mark">
                  <span className="rubric__n">{n}</span>
                  <span className="rubric__word">{LABELS[n]}</span>
                </span>
              </label>
            ))}
          </div>
          {errors[c.key] && <p className="field__error">{errors[c.key]}</p>}
        </fieldset>
      ))}
    </div>
  )
}
