import { Link } from '../lib/router.jsx'

/** Instruments drawn flat, the way you would cut them from coloured paper. */
const INSTRUMENTS = {
  fiddle: (
    <>
      <path className="i-a" d="M60 62c-16 0-24 10-22 22 1 8 6 10 6 16s-9 8-10 20c-1 16 11 24 26 24s27-8 26-24c-1-12-10-14-10-20s5-8 6-16c2-12-6-22-22-22Z" />
      <path className="i-b" d="M56 12h8v88h-8z" />
      <path className="i-c" d="M50 122h20v4H50zM52 6h16v10H52z" />
      <path className="i-line" d="M47 96c-3 5 3 8 0 14M73 96c3 5-3 8 0 14M94 30 104 134" />
    </>
  ),
  melodeon: (
    <>
      <path className="i-a" d="M14 44h26v72H14zM80 44h26v72H80z" />
      <path className="i-b" d="m40 50 7-6 7 6 6-6 6 6 7-6 7 6v60l-7 6-7-6-6 6-6-6-7 6-7-6Z" />
      <path className="i-line" d="M47 44v72M54 50v60M60 44v72M66 50v60M73 44v72" />
      <path className="i-c" d="M20 54h5v5h-5zM20 64h5v5h-5zM20 74h5v5h-5zM20 84h5v5h-5zM30 59h5v5h-5zM30 69h5v5h-5zM30 79h5v5h-5zM93 58h6v44h-6z" />
    </>
  ),
  guitar: (
    <>
      <path className="i-a" d="M60 60c-15 0-22 8-21 18 1 9 5 11 4 18-1 6-10 10-10 24 0 16 13 24 27 24s27-8 27-24c0-14-9-18-10-24-1-7 3-9 4-18 1-10-6-18-21-18Z" />
      <circle className="i-c" cx="60" cy="94" r="9" />
      <path className="i-b" d="M55 8h10v80H55zM46 124h28v5H46z" />
      <path className="i-line" d="M58 12v112M62 12v112" />
    </>
  ),
  drum: (
    <>
      <circle className="i-b" cx="56" cy="78" r="46" />
      <circle className="i-a" cx="56" cy="78" r="38" />
      <path className="i-line" d="M30 56c14 10 40 34 52 46" />
      <path className="i-c" d="m84 34 22-18 5 6-20 20c-3 3-10-5-7-8Z" />
    </>
  ),
  caller: (
    <>
      <path className="i-a" d="M44 58h32l-7 82H51z" />
      <circle className="i-b" cx="60" cy="40" r="24" />
      <path className="i-line" d="M40 30h40M37 40h46M40 50h40M52 17v46M68 17v46" />
      <path className="i-c" d="M56 78h8v12h-8z" />
    </>
  ),
}

const PEOPLE = [
  ['caller', 'Nell Garrick', 'Caller', 'Can explain left and right to two hundred people at once. Used to teach swimming.'],
  ['fiddle', 'Ansel Whitlow', 'Fiddle', 'Plays standing on a beer crate so that he can see when the last set has finished.'],
  ['melodeon', 'Ro Tibbetts', 'Melodeon', 'Writes most of our tunes, usually in the van and usually about the van.'],
  ['guitar', 'Dev Marlowe', 'Guitar and feet', 'Keeps the time that everybody else claims to be keeping.'],
  ['drum', 'Isla Penhallow', 'Drum', 'Hits it harder when you slow down. It works.'],
]

const QUESTIONS = [
  ['Do we need to know anything first?', 'No. Most people who dance with us have never done it before, and that is who we choose the dances for.'],
  ['What about people who can’t or don’t want to dance?', 'Leave chairs round the edge. For the gentler dances we can keep a set for wheelchair users and people who would rather walk than skip. Tell us before the day and Nell will plan for it.'],
  ['What should we wear?', 'Shoes that stay on. Heels come off by the second dance, and long trains get stood on.'],
  ['Does the hall need a stage?', 'No. We need a corner of 3 by 4 metres, two ordinary sockets, and to be able to see the floor.'],
  ['Why larks and robins?', 'The dances only care who starts on the left and who on the right. Larks are left, robins are right, and you can swap whenever you like.'],
]

export default function Band() {
  return (
    <div className="page band">
      <header className="page__head">
        <h1>Four players and a caller</h1>
        <p>We are named after the floor at Tarnbeck Village Hall, which answers back when you jump on it.</p>
      </header>
      <ul className="people">
        {PEOPLE.map(([key, name, part, words]) => (
          <li key={key}>
            <svg viewBox="0 0 120 150" aria-hidden="true">
              {INSTRUMENTS[key]}
            </svg>
            <h2>{name}</h2>
            <p className="people__part">{part}</p>
            <p>{words}</p>
          </li>
        ))}
      </ul>
      <section className="questions" aria-labelledby="questions">
        <h2 id="questions">Before you ask the hall</h2>
        {QUESTIONS.map(([question, answer]) => (
          <details key={question}>
            <summary>{question}</summary>
            <p>{answer}</p>
          </details>
        ))}
        <p>
          Not sure your floor is big enough? <Link to="/evening">Type in its size</Link> and see what fits.
        </p>
      </section>
    </div>
  )
}
