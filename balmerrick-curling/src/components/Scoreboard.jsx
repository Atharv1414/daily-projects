import { board, TEAMS, total } from '../club/league.js'

const Row = ({ name, reach, highest, side }) => (
  <tr className={`board__row board__row--${side}`}>
    <th scope="row">{name}</th>
    {Array.from({ length: highest }, (_, i) => <td key={i}>{reach[i + 1] && <span className="board__card">{reach[i + 1]}</span>}</td>)}
  </tr>
)

/** The kind of board that hangs in curling clubs: scores are printed along the middle and end numbers hang from them. */
export default function Scoreboard({ game }) {
  const { a, b, highest, blanks } = board(game)
  const [na, nb] = [TEAMS[game.a], TEAMS[game.b]]
  return (
    <div className="board" role="region" aria-label={`Scoreboard: ${na} against ${nb}`} tabIndex={0}>
      <table>
        <caption>{na} {total(game, 'a')}, {nb} {total(game, 'b')}{blanks.length > 0 && <span>. Blank {blanks.length === 1 ? 'end' : 'ends'}: {blanks.join(', ')}</span>}</caption>
        <tbody>
          <Row name={na} reach={a} highest={highest} side="red" />
          <tr className="board__score"><th scope="row">Score</th>{Array.from({ length: highest }, (_, i) => <td key={i}>{i + 1}</td>)}</tr>
          <Row name={nb} reach={b} highest={highest} side="yellow" />
        </tbody>
      </table>
    </div>
  )
}
