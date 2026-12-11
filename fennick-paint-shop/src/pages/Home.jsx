import AnimatedContent from '../components/bits/AnimatedContent.jsx'
import Chip from '../components/Chip.jsx'
import FanDeck from '../components/FanDeck.jsx'
import RoomPreview from '../components/RoomPreview.jsx'
import { colourBySlug, TESTER, money } from '../lib/catalogue.js'

const FAN = ['net-loft-white', 'sail-canvas', 'shallows', 'sea-kale', 'harbour-light', 'thrift', 'crab-shell', 'pilot-cutter', 'samphire', 'lugger-blue', 'lobster-pot', 'chart-room-green', 'night-tide']
const SEASON = ['pilot-cutter', 'samphire', 'crab-shell', 'quay-stone', 'chart-room-green']

export default function Home() {
  const fogBell = colourBySlug('fog-bell')
  return (
    <>
      <section className="hero page">
        <div className="hero__copy">
          <p className="eyebrow">Paint makers in Porthfennick since 1921</p>
          <h1>Paint that knows which way your room faces.</h1>
          <p className="lede">
            Thirty colours mixed for the light we really live in: grey Atlantic mornings, low winter sun and the warm bulbs
            we switch on at four o’clock. See each one in your kind of room before you buy, and buy only the paint you need.
          </p>
          <div className="hero__actions">
            <a className="button" href="#/colours">Browse the colour card</a>
            <a className="button button--quiet" href="#/light">Try the light check</a>
          </div>
        </div>
        <FanDeck slugs={FAN} />
      </section>

      <AnimatedContent as="section" className="bento page" stagger={0.08} aria-label="Why buy from Fennick">
        <article className="bento__tile bento__tile--wide">
          <div>
            <h2>The same grey, two different rooms</h2>
            <p>
              A north-facing room gets cool, even sky light. A south-facing one gets warm sun. At night your bulbs take over.
              Our light check shows a colour in each, so <strong>Fog Bell</strong> doesn’t surprise you by turning blue in the hallway.
            </p>
            <a href="#/light?c=fog-bell,sail-canvas,pilot-cutter">Compare three colours</a>
          </div>
          <div className="bento__rooms">
            <RoomPreview wall={fogBell.hex} trim="#f3f1ea" scene={{ aspect: 'north', time: 'midday' }} title="Fog Bell in a north-facing room at midday" />
            <RoomPreview wall={fogBell.hex} trim="#f3f1ea" scene={{ aspect: 'south', time: 'midday' }} title="Fog Bell in a south-facing room at midday" />
          </div>
        </article>
        <article className="bento__tile">
          <h2>Buy the right amount</h2>
          <p>Tell us the room and the surface. We work out the litres and the cheapest mix of tins, so you’re not left with half a 5 litre tin in the shed.</p>
          <a href="#/calculator">Work it out</a>
        </article>
        <article className="bento__tile bento__tile--accent">
          <h2>Tester pots by post</h2>
          <p>Any colour, 100 ml, {money(TESTER.price)}. They fit through the letterbox, so you don’t have to be in.</p>
          <a href="#/colours">Pick testers</a>
        </article>
        <article className="bento__tile">
          <h2>Made down the lane</h2>
          <p>Water-based, low odour and mixed in small batches at the old net loft on Quay Hill. Every tin is stamped with its batch, so a top-up matches.</p>
        </article>
      </AnimatedContent>

      <section className="season page" aria-labelledby="season-title">
        <h2 id="season-title">Colours of the season</h2>
        <p className="lede">Picked from the harbour this winter: a weathered blue, sea samphire, a cooked-crab coral, wet granite and a deep chart-room green.</p>
        <ul className="chip-row">
          {SEASON.map((slug) => {
            const c = colourBySlug(slug)
            return <li key={slug}><Chip colour={c} href={`#/colour/${slug}`} /></li>
          })}
        </ul>
      </section>

      <section className="explainer page" aria-labelledby="lrv-title">
        <div>
          <h2 id="lrv-title">What the LRV number means</h2>
          <p>
            Every chip shows a <strong>light reflectance value</strong>: how much light the colour bounces back, from 0 (black) to 100 (a perfect white).
            Above 60 will brighten a dark room. Under 25 will make it cosier and smaller.
          </p>
          <p>
            It matters for safety too. Guidance for accessible buildings (BS 8300) asks for at least <strong>30 points</strong> between a door and its wall,
            or a wall and the floor, so people with sight loss can see where one ends and the next begins. Each colour page checks this for you.
          </p>
        </div>
        <ol className="lrv-scale" aria-label="Colours from darkest to lightest with their LRV">
          {['night-tide', 'lugger-blue', 'slipway', 'quay-stone', 'shallows', 'net-loft-white'].map((slug) => {
            const c = colourBySlug(slug)
            return (
              <li key={slug} style={{ '--h': `${Math.max(8, c.lrv)}%`, '--c': c.hex }}>
                <span className="lrv-scale__bar" aria-hidden="true" />
                <span className="lrv-scale__value">{c.lrv}</span>
                <span className="lrv-scale__name">{c.name}</span>
              </li>
            )
          })}
        </ol>
      </section>
    </>
  )
}
