// The test-tile wall: every glaze over every other glaze at the chosen cone, with
// the prediction for the pair you pick. The tiles are buttons, so the whole wall is
// reachable from the keyboard, and each one says in words what it shows.

import { predictLayer, VERDICT_LABEL } from '../lib/glazes.js'

const MARK = { good: '', watch: '!', no: '×' }

export default function GlazeMatrix({ glazes, cone, selected, onSelect }) {
  return (
    <div className="matrix-wrap">
      <table className="matrix">
        <caption className="visually-hidden">
          Glaze layering at cone {cone}. Rows are the glaze underneath, columns the glaze poured
          over the top. Choose a tile to read the prediction.
        </caption>
        <thead>
          <tr>
            <th scope="col">Under ╲ over</th>
            {glazes.map((glaze) => (
              <th key={glaze.id} scope="col">
                {glaze.name}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {glazes.map((under) => (
            <tr key={under.id}>
              <th scope="row">{under.name}</th>
              {glazes.map((over) => {
                if (under.id === over.id) {
                  return (
                    <td key={over.id}>
                      <div
                        className="tile"
                        style={{ background: under.colour }}
                        aria-hidden="true"
                      />
                    </td>
                  )
                }
                const prediction = predictLayer(under, over, cone)
                const isSelected =
                  selected && selected.under === under.id && selected.over === over.id
                return (
                  <td key={over.id}>
                    <button
                      type="button"
                      className="tile"
                      style={{ background: prediction.colour }}
                      aria-pressed={Boolean(isSelected)}
                      onClick={() => onSelect({ under: under.id, over: over.id })}
                    >
                      <span className="visually-hidden">
                        {over.name} over {under.name}: {VERDICT_LABEL[prediction.verdict]}
                      </span>
                      <span className="tile__mark" aria-hidden="true">
                        {MARK[prediction.verdict]}
                      </span>
                    </button>
                  </td>
                )
              })}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}
