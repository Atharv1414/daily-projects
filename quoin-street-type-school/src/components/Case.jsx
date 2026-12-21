import { HALF, LOWER, UPPER } from '../lib/lay.js'
import { SPACES, isSpace, left } from '../lib/type.js'

const NAMES = { '.': 'full stop', ',': 'comma', ':': 'colon', ';': 'semicolon', "'": 'apostrophe', '-': 'hyphen', '–': 'dash', '!': 'exclamation mark', '?': 'question mark', '(': 'opening bracket', ')': 'closing bracket', '*': 'asterisk', '/': 'slash', '£': 'pound sign', '+': 'plus', '&': 'ampersand' }
export const nameOf = (token) => (isSpace(token) ? SPACES[token].name : /[A-Z]/.test(token) ? `capital ${token}` : NAMES[token] ?? token)

/** What to add after the visible letter, so that the spoken name always starts with what is on the box. */
const more = (token) => (isSpace(token) ? SPACES[token].name.split(' ').slice(1).join(' ') : /[A-Z]/.test(token) ? 'capital' : NAMES[token])

function Box({ token, lines, blind, mark, onPick, style }) {
  const count = left(lines, token)
  const shown = !blind || mark
  return (
    <button
      type="button"
      className={['box', isSpace(token) && 'box--space', count < 1 && 'is-empty', mark && `is-${mark}`].filter(Boolean).join(' ')}
      style={style}
      onClick={() => onPick(token)}
    >
      {shown ? <span className="box__face">{isSpace(token) ? SPACES[token].name.split(' ')[0] : token}</span> : <span className="visually-hidden">Box {style['--n']}</span>}
      {shown && more(token) && <span className="visually-hidden">, {more(token)}</span>}
      {!blind && Number.isFinite(count) && <><span className="visually-hidden">, </span><span className="box__count">{count}</span><span className="visually-hidden"> left</span></>}
    </button>
  )
}

/** The pair of cases. In a drill the lower case is drawn blind and only the boxes in `marks` show their letter. */
export default function Case({ lines = [], onPick, blind = false, marks = {}, upper = true }) {
  return (
    <div className="cases">
      {upper && (
        <div className="case case--upper" role="group" aria-label="Upper case">
          {UPPER.map((token) => <Box key={token} token={token} lines={lines} onPick={onPick} />)}
        </div>
      )}
      <div className="case case--lower" role="group" aria-label="Lower case">
        {LOWER.map((b, i) => {
          const right = b.column > HALF
          return (
            <Box
              key={b.token} token={b.token} lines={lines} blind={blind} mark={marks[b.token]} onPick={onPick}
              style={{ '--row': b.row, '--rows': b.rows, '--column': b.column, '--columns': b.columns, '--low-row': b.row + (right ? 7 : 0), '--low-column': right ? b.column - HALF : b.column, '--n': i + 1 }}
            />
          )
        })}
      </div>
    </div>
  )
}
