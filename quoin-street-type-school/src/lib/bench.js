import { centre, rangeLeft, spread } from './justify.js'
import { emptyLines } from './forme.js'
import { hasType, isLoose, points, refusal, slackOf } from './type.js'

/* What happens at the bench, as a reducer: every action gives new lines and something to say about it. */

const UNDO = 60
export const start = (lines = emptyLines()) => ({ lines, at: 0, caret: lines[0].length, say: '', pied: null, past: [] })

const FILLS = { spread, centre, left: rangeLeft }

const change = (state, line, caret, say = '') => ({
  ...state,
  lines: state.lines.map((l, i) => (i === state.at ? line : l)),
  caret,
  say,
  past: [...state.past, { lines: state.lines, at: state.at, caret: state.caret }].slice(-UNDO),
})

export function bench(state, action) {
  const line = state.lines[state.at]
  switch (action.type) {
    case 'put': {
      const no = refusal(state.lines, state.at, action.token)
      if (no) return { ...state, say: no }
      return change(state, line.toSpliced(state.caret, 0, action.token), state.caret + 1)
    }
    case 'back':
      return state.caret === 0 ? state : change(state, line.toSpliced(state.caret - 1, 1), state.caret - 1)
    case 'delete':
      return state.caret === line.length ? state : change(state, line.toSpliced(state.caret, 1), state.caret)
    case 'move':
      return { ...state, caret: Math.min(line.length, Math.max(0, action.to ?? state.caret + action.by)), say: '' }
    case 'line': {
      const at = Math.min(state.lines.length - 1, Math.max(0, action.at))
      return at === state.at && action.caret === undefined ? state : { ...state, at, caret: action.caret ?? state.lines[at].length, say: '' }
    }
    case 'fill': {
      if (!hasType(line)) return { ...state, say: 'Set some letters first, then fill the line.' }
      const filled = FILLS[action.how](line)
      return change(state, filled, filled.length, 'Tight. Push the line with your thumb and nothing moves.')
    }
    case 'clear':
      return line.length ? change(state, [], 0, 'Line put back in the case.') : state
    case 'undo': {
      const last = state.past.at(-1)
      return last ? { ...state, ...last, past: state.past.slice(0, -1), say: 'Undone.', pied: null } : state
    }
    case 'load':
      return { ...start(action.lines), say: action.say ?? '' }
    case 'lift': {
      if (!state.lines.some(hasType)) return { ...state, say: 'There is nothing in the stick yet.' }
      const loose = state.lines.findIndex(isLoose)
      if (loose < 0) return state
      const short = points(slackOf(state.lines[loose]))
      return { ...state, at: loose, caret: state.lines[loose].length, pied: loose, say: `Line ${loose + 1} was ${short} short, so it fell out when you lifted it. Printers call that pie.` }
    }
    case 'pick-up':
      return { ...state, pied: null, say: 'All picked up. Fill the line before you lift it again.' }
    default:
      throw new Error(`Unknown action ${action.type}`)
  }
}

/** True when the type can be lifted and printed. */
export const holds = (lines) => lines.some(hasType) && !lines.some(isLoose)
