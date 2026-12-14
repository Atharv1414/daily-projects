import { useState } from 'react'
import MoonGlyph from '../components/MoonGlyph.jsx'
import { phaseName } from '../lib/astro.js'
import { starByName } from '../lib/catalogue.js'
import NotFound from './NotFound.jsx'

export const ARTICLES = [
  { slug: 'moon-phases', title: 'Why the Moon has phases', summary: 'Half of the Moon is always lit. What changes is how much of that half faces us.', minutes: 4 },
  { slug: 'pole-star', title: 'Find the Pole Star in two steps', summary: 'The Plough points the way, and Polaris tells you where north is and how far north you are.', minutes: 3 },
  { slug: 'dark-skies', title: 'How dark is your sky?', summary: 'From a city centre to the moor: how many stars you lose to streetlights, and why it matters.', minutes: 5 },
]

export default function Learn() {
  return (
    <div className="page learn">
      <header>
        <p className="eyebrow">Learn</p>
        <h1>Short guides to the night sky</h1>
        <p className="lede">Written by our volunteers for visitors, families and Key Stage 2 and 3 classes. Each has something to try.</p>
      </header>
      <ol className="articles">
        {ARTICLES.map((a) => (
          <li key={a.slug}>
            <a href={`#/learn/${a.slug}`} className="article-link">
              <span className="article-link__title">{a.title}</span>
              <span className="article-link__summary">{a.summary}</span>
              <span className="article-link__meta">{a.minutes} minute read</span>
            </a>
          </li>
        ))}
      </ol>
    </div>
  )
}

export function Article({ params }) {
  const article = ARTICLES.find((a) => a.slug === params.slug)
  if (!article) return <NotFound />
  const Body = { 'moon-phases': MoonPhases, 'pole-star': PoleStar, 'dark-skies': DarkSkies }[article.slug]
  return (
    <article className="page article">
      <a href="#/learn" className="back-link">All guides</a>
      <p className="eyebrow">{article.minutes} minute read</p>
      <h1>{article.title}</h1>
      <p className="lede">{article.summary}</p>
      <Body />
    </article>
  )
}

/** Day of the lunar month (0 to 29.5) to the Sun-Earth-Moon angle and what we see. */
export function phaseForDay(day) {
  const angle = (day / 29.53) * 360
  const illumination = (1 - Math.cos((angle * Math.PI) / 180)) / 2
  return { angle, illumination, waxing: angle < 180, name: phaseName(day / 29.53) }
}

function MoonPhases() {
  const [day, setDay] = useState(7)
  const p = phaseForDay(day)
  const a = (p.angle * Math.PI) / 180
  const mx = 110 * Math.cos(a + Math.PI)
  const my = -110 * Math.sin(a + Math.PI)
  return (
    <>
      <p>The Sun always lights half of the Moon, just as it lights half of the Earth: it is daytime on one side and night on the other. As the Moon goes round us once a month, we see different amounts of its lit half.</p>
      <div className="demo">
        <svg viewBox="-170 -150 340 300" className="demo__orbit" role="img" aria-label={`Diagram: the Moon ${Math.round(p.angle)} degrees round its orbit from new Moon, with sunlight coming from the left`}>
          {[-90, -30, 30, 90].map((y) => <path key={y} d={`M -165 ${y} h 40 l -8 -5 m 8 5 l -8 5`} className="demo__ray" />)}
          <text x="-165" y="-112" className="demo__note">Sunlight</text>
          <circle r="110" className="demo__path" />
          <circle r="22" className="demo__earth" />
          <text y="44" textAnchor="middle" className="demo__note">Earth</text>
          <g transform={`translate(${mx} ${my})`}>
            <circle r="12" className="demo__moon-dark" />
            <path d="M 0 -12 A 12 12 0 0 0 0 12 Z" className="demo__moon-lit" />
          </g>
        </svg>
        <div className="demo__result">
          <MoonGlyph illumination={p.illumination} waxing={p.waxing} size={120} label={`${p.name}, ${Math.round(p.illumination * 100)}% lit`} />
          <p className="demo__phase">{p.name}</p>
          <p>{Math.round(p.illumination * 100)}% of the disc lit</p>
        </div>
      </div>
      <div className="field">
        <label htmlFor="moon-day">Days since new Moon: <output htmlFor="moon-day">{day}</output></label>
        <input id="moon-day" type="range" min="0" max="29" step="1" value={day} onChange={(e) => setDay(Number(e.target.value))} />
      </div>
      <h2>Try it at home</h2>
      <p>In a dark room with one lamp, hold a ball at arm’s length and turn slowly on the spot. Facing the lamp you see the dark side (new Moon). With the lamp behind you, the whole face is lit (full Moon), as long as your head is not in the way. When it is, that is a lunar eclipse.</p>
      <p>Phases are not caused by the Earth’s shadow. The shadow only reaches the Moon at an eclipse, a few times a year.</p>
    </>
  )
}

function PoleStar() {
  const [step, setStep] = useState(1)
  // A flat projection centred near Polaris, good enough for a finder diagram.
  const pos = (name) => {
    const s = starByName.get(name)
    const r = (90 - s.dec) * 4.2
    const a = ((s.ra - 165) * Math.PI) / 180
    return { x: r * Math.sin(a), y: -r * Math.cos(a) }
  }
  const plough = ['Dubhe', 'Merak', 'Phecda', 'Megrez', 'Alioth', 'Mizar', 'Alkaid']
  const shape = [['Dubhe', 'Merak'], ['Merak', 'Phecda'], ['Phecda', 'Megrez'], ['Megrez', 'Dubhe'], ['Megrez', 'Alioth'], ['Alioth', 'Mizar'], ['Mizar', 'Alkaid']]
  const merak = pos('Merak')
  const dubhe = pos('Dubhe')
  const polaris = pos('Polaris')
  return (
    <>
      <p>Polaris is not especially bright: about the fiftieth brightest star. It matters because it sits almost exactly above the Earth’s North Pole, so it barely moves while everything else turns around it.</p>
      <svg viewBox="-200 -150 330 250" className="demo__finder" role="img" aria-label={step === 1 ? 'The seven stars of the Plough, with Merak and Dubhe marked as the pointers' : 'A line from Merak through Dubhe, extended about five times, reaches Polaris'}>
        {shape.map(([a, b]) => <line key={a + b} x1={pos(a).x} y1={pos(a).y} x2={pos(b).x} y2={pos(b).y} className="demo__line" />)}
        {plough.map((n) => <circle key={n} cx={pos(n).x} cy={pos(n).y} r={n === 'Merak' || n === 'Dubhe' ? 5 : 3.5} className={n === 'Merak' || n === 'Dubhe' ? 'demo__star demo__star--key' : 'demo__star'} />)}
        <text x={merak.x + 8} y={merak.y + 4} className="demo__note">Merak</text>
        <text x={dubhe.x + 8} y={dubhe.y + 4} className="demo__note">Dubhe</text>
        {step === 2 && (
          <>
            <line x1={merak.x} y1={merak.y} x2={polaris.x} y2={polaris.y} className="demo__pointer" />
            <circle cx={polaris.x} cy={polaris.y} r="5" className="demo__star demo__star--key" />
            <text x={polaris.x + 8} y={polaris.y + 4} className="demo__note">Polaris</text>
          </>
        )}
      </svg>
      <div className="controls__row">
        <button type="button" className="button" aria-pressed={step === 1} onClick={() => setStep(1)}>Step 1: find the Plough</button>
        <button type="button" className="button" aria-pressed={step === 2} onClick={() => setStep(2)}>Step 2: follow the pointers</button>
      </div>
      <h2>{step === 1 ? 'Step 1: the Plough' : 'Step 2: the pointers'}</h2>
      <p>{step === 1
        ? 'From Britain the Plough never sets. On autumn evenings it is low in the north, by spring it is almost overhead. Look for a saucepan of seven stars.'
        : 'Take the two stars at the end of the pan, Merak and Dubhe, and follow the line they make out of the pan for about five times the gap between them. The first moderately bright star you meet is Polaris.'}</p>
      <h2>Your latitude, for free</h2>
      <p>The height of Polaris above the horizon is the same as your latitude. From the moor it is about 54° up, a bit more than five fists at arm’s length. From Cornwall it is 50°, from Shetland 60°.</p>
    </>
  )
}

const COUNTS = [[1, 15], [2, 48], [3, 171], [4, 513], [5, 1602], [6, 4800], [7, 14000]]

/** Roughly how many stars are above the horizon at once down to a limiting magnitude (half the whole sky). */
export function starsVisible(limit) {
  if (limit <= COUNTS[0][0]) return Math.round(COUNTS[0][1] / 2)
  for (let i = 1; i < COUNTS.length; i += 1) {
    const [m1, n1] = COUNTS[i - 1]
    const [m2, n2] = COUNTS[i]
    if (limit <= m2) {
      const f = (limit - m1) / (m2 - m1)
      return Math.round(Math.exp(Math.log(n1) + f * (Math.log(n2) - Math.log(n1))) / 2)
    }
  }
  return COUNTS.at(-1)[1] / 2
}

const BORTLE = {
  1: 'Excellent dark site: the Milky Way casts shadows.',
  2: 'Truly dark: the Milky Way shows structure.',
  3: 'Rural (Ferncliffe Moor): the Milky Way is obvious, some glow on the horizon.',
  4: 'Rural to suburban: towns glow in several directions.',
  5: 'Suburban: the Milky Way is faint or gone.',
  6: 'Bright suburban: only the brightest constellations look complete.',
  7: 'Suburban to urban: the sky is grey.',
  8: 'City: a few dozen stars.',
  9: 'Inner city: the Moon, planets and the brightest stars only.',
}

function DarkSkies() {
  const [bortle, setBortle] = useState(3)
  const limit = 7.6 - 0.5 * bortle
  const count = starsVisible(limit)
  const dots = Array.from({ length: 220 }, (_, i) => {
    const x = (Math.sin(i * 12.9898) * 43758.5453) % 1
    const y = (Math.sin(i * 78.233) * 12345.6789) % 1
    const mag = 1 + ((i * 7919) % 600) / 100
    return { x: Math.abs(x) * 300, y: Math.abs(y) * 140, mag }
  })
  return (
    <>
      <p>Astronomers rate sky darkness on the 9-point Bortle scale. Moving from a town centre to the moor changes how many stars you can see by eye roughly a hundredfold.</p>
      <div className="field">
        <label htmlFor="bortle">Bortle class: <output htmlFor="bortle">{bortle}</output></label>
        <input id="bortle" type="range" min="1" max="9" step="1" value={bortle} onChange={(e) => setBortle(Number(e.target.value))} aria-valuetext={`Class ${bortle}: ${BORTLE[bortle]}`} />
      </div>
      <p className="demo__phase">{BORTLE[bortle]}</p>
      <svg viewBox="0 0 300 140" className={`demo__field demo__field--b${bortle}`} role="img" aria-label={`Sample patch of sky at Bortle ${bortle}: stars down to magnitude ${limit.toFixed(1)}`}>
        <rect width="300" height="140" className="demo__field-bg" style={{ opacity: 0.25 + bortle * 0.06 }} />
        {dots.filter((d) => d.mag <= limit).map((d, i) => <circle key={i} cx={d.x} cy={d.y} r={Math.max(0.5, 2.4 - d.mag * 0.3)} className="demo__dot" />)}
      </svg>
      <p>Faintest star: magnitude {limit.toFixed(1)}. About <strong>{count.toLocaleString('en-GB')}</strong> stars above the horizon at once.</p>
      <h2>What you can do</h2>
      <ul className="ticks">
        <li>Point outside lights down, and choose warm white (3,000 K or less) on a motion sensor.</li>
        <li>Give your eyes 20 minutes away from white light. A red torch, or this website’s red-light mode, keeps your night vision.</li>
        <li>Ask your council about part-night lighting: many switch off residential streetlights after midnight.</li>
      </ul>
    </>
  )
}
