import { useResource } from '../api.js'
import BookCover from '../components/BookCover.jsx'
import FadeContent from '../components/bits/FadeContent.jsx'
import TideGauge from '../components/TideGauge.jsx'
import { longDate, thousands } from '../lib/format.js'
import { Link } from '../router.jsx'

const LIST = [
  { genre: 'Literary fiction', text: 'Novels with a strong sense of place. We like quiet books that keep going after the last page.' },
  { genre: 'Nature writing', text: 'Close attention to a particular piece of land or water, and the people who work it.' },
  { genre: 'Short stories', text: 'Linked collections especially: one street, one coast, one family across a century.' },
  { genre: 'Memoir', text: 'Lives lived at the edge of things. Not celebrity, not misery for its own sake.' },
]

const BOOKS = [
  { title: 'The Fleet Path', author: 'Imogen Sallis', palette: 'samphire', creek: 0, year: 2026, note: 'Shortlisted, East Anglian Book Awards' },
  { title: 'Counting Knot', author: 'Daniel Okafor', palette: 'mudflat', creek: 8, year: 2025, note: 'Fifty-one winters of a wader count' },
  { title: 'Sea Lavender', author: 'Ruth Abernethy', palette: 'lavender', creek: -6, year: 2025, note: 'Stories from one Harwich street' },
]

export default function Home() {
  const { status, data } = useResource('/stats')
  const window = data?.window
  return (
    <>
      <section className="hero">
        <div className="hero__words">
          <p className="eyebrow">Open submissions · {window ? window.name : 'Spring 2027'}</p>
          <h1 className="hero__title">
            <span>Send us</span> <em>your</em> <span>opening pages.</span>
          </h1>
          <p className="hero__lede">
            We are a small press on the Blackwater estuary. Twice a year we read every manuscript sent to us, with no
            agent needed. Two readers read each one blind, and we tell every author what happened.
          </p>
          <div className="hero__actions">
            <Link to="/submit" className="button button--primary">
              Start a submission
            </Link>
            <Link to="/status" className="button button--quiet">
              Check one you sent
            </Link>
          </div>
        </div>
        <div className="hero__gauge">
          {status === 'loading' && <p className="loading">Reading the tide…</p>}
          {status === 'error' && <p className="notice notice--error">We couldn&rsquo;t load the window just now.</p>}
          {window && <TideGauge window={window} />}
        </div>
      </section>

      {data && (
        <FadeContent as="section" className="band band--facts" aria-labelledby="facts">
          <h2 id="facts" className="band__title">
            What happens to a manuscript
          </h2>
          <ol className="process">
            <li>
              <span className="process__n">1</span>
              <h3>Two blind reads</h3>
              <p>
                Two of our {data.readers} readers score your opening pages on voice, premise, prose and fit. They never
                see your name.
              </p>
            </li>
            <li>
              <span className="process__n">2</span>
              <h3>A third if they disagree</h3>
              <p>If the two are five or more points apart, a third reader decides. One outlier can&rsquo;t sink a book.</p>
            </li>
            <li>
              <span className="process__n">3</span>
              <h3>Fair to every reader</h3>
              <p>
                Some readers are harsher than others. We measure it and correct for it, so your chances don&rsquo;t depend
                on who picked your pages up.
              </p>
            </li>
            <li>
              <span className="process__n">4</span>
              <h3>An answer, always</h3>
              <p>
                Last window we answered {thousands(data.answered)} authors. Half heard within {data.median_days_to_answer}{' '}
                days, and {Math.round(data.within_twelve_weeks * 100)}% within twelve weeks.
              </p>
            </li>
          </ol>
        </FadeContent>
      )}

      <FadeContent as="section" className="band band--list" aria-labelledby="list">
        <h2 id="list" className="band__title">
          What we publish
        </h2>
        <dl className="list">
          {LIST.map((item) => {
            const count = data?.genres.find((g) => g.genre === item.genre)?.count
            return (
              <div key={item.genre} className="list__item">
                <dt>
                  {item.genre}
                  {count !== undefined && <span className="list__count">{count} this window</span>}
                </dt>
                <dd>{item.text}</dd>
              </div>
            )
          })}
        </dl>
      </FadeContent>

      <FadeContent as="section" className="band band--books" aria-labelledby="books">
        <h2 id="books" className="band__title">
          Recent books
        </h2>
        <ul className="books">
          {BOOKS.map((b) => (
            <li key={b.title} className="book">
              <BookCover {...b} />
              <p className="book__title">{b.title}</p>
              <p className="book__meta">
                {b.author}, {b.year}
              </p>
              <p className="book__note">{b.note}</p>
            </li>
          ))}
        </ul>
      </FadeContent>

      {data && (
        <section className="band band--windows" aria-labelledby="windows">
          <h2 id="windows" className="band__title">
            Submission windows
          </h2>
          <ul className="windows">
            {data.windows.map((w) => (
              <li key={w.id} className={`windows__item windows__item--${w.state}`}>
                <span className="windows__name">{w.name}</span>
                <span className="windows__dates">
                  {longDate(w.opens)} to {longDate(w.closes)}
                </span>
                <span className="windows__state">{w.state}</span>
              </li>
            ))}
          </ul>
        </section>
      )}
    </>
  )
}
