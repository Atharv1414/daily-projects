import { clock, STAFF } from '../lib/diary.js'
import { Link } from '../router.jsx'

const DAYS = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat']
const ABOUT = {
  1: 'Opened the clinic in 2011 in what had been a wool sorter’s office. Tests hearing, fits aids and sees everyone who comes about tinnitus.',
  2: 'Came from a hospital department in Leeds. Works the late Thursday, for people who can’t leave work.',
  3: 'Does most of the wax removal and will show you the camera. Also the person who answers the phone.',
}

export default function Clinic() {
  return (
    <>
      <header className="page-head">
        <h1>Three people, one very quiet box</h1>
        <p>The booth has 90 mm walls and its own floor. With the door shut you can hear your sleeve move. There is only one, so it sets the pace of the day.</p>
      </header>
      <section className="people" aria-label="Who works here">
        {STAFF.map((s) => (
          <article key={s.id}>
            <h2>{s.name}</h2>
            <p className="people__role">{s.role}</p>
            <p>{ABOUT[s.id]}</p>
            <div className="rota" role="img" aria-label={`In on ${Object.entries(s.rota).map(([d, [a, b]]) => `${DAYS[d]} ${clock(a)} to ${clock(b)}`).join(', ')}`}>
              {DAYS.map((d, i) => {
                const hours = s.rota[i]
                return (
                  <div key={d}>
                    <span className="rota__track">{hours && <span style={{ top: `${((hours[0] - 32) / 48) * 100}%`, height: `${((hours[1] - hours[0]) / 48) * 100}%` }} />}</span>
                    <span>{d}</span>
                  </div>
                )
              })}
            </div>
            <Link to={`/book?service=${s.skills.includes('wax') ? 'wax' : 'check'}&with=${s.id}`}>Book with {s.name.split(' ')[0]}</Link>
          </article>
        ))}
      </section>
      <section className="aside">
        <h2>Getting here and getting in</h2>
        <p>Level from the street, with a door 95 cm wide. There is a hearing loop at the desk and a bell that flashes. Two parking spaces in the yard; the 42 bus stops outside the chapel. If phones are hard, book online and we will never ring you without a text first.</p>
      </section>
    </>
  )
}
