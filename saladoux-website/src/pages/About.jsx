import Bowl from '../components/Bowl.jsx'
import { CAFE } from '../lib/cafe.js'
import { longDate } from '../lib/basket.js'

const VALUES = [
  ["We'll do the veg", 'A counter of Mediterranean salads made fresh in the kitchen: harissa aubergines, sumac tomatoes, honey and orange roasted carrots with dukkah, squash and kale orzo.'],
  ["Salads aren't just for summer", 'Warm roasted vegetables, grains and pulses that make a proper lunch in December as much as in July.'],
  ['Labelled clearly', 'Every salad on the counter is marked (vg) for vegan or (gf) for gluten-free, so you can choose with confidence.'],
]

export default function About() {
  return (
    <div className="page">
      <header className="page__head about-head">
        <div>
          <h1 tabIndex={-1}>About Saladoux</h1>
          <p className="lede">
            Saladoux is a small Mediterranean kitchen and salad bar at {CAFE.street}, Exeter. It opened on {longDate(CAFE.opened)} 2026:
            a counter of fresh salads, warm sourdough pittas, teas and coffee, wooden shelves, candles and original framed salad art on the walls.
          </p>
          <p>{CAFE.services.join(' and ')}. Follow <a href={CAFE.instagram}>{CAFE.instagramHandle}</a> for today&rsquo;s salads.</p>
        </div>
        <Bowl salads={['sumac-tomatoes', 'peas-beans', 'cous-cous', 'beetroot', 'leeks-feta']} toppings={['tofu']} className="about-head__bowl" />
      </header>
      <section aria-labelledby="values-heading" className="section section--flush">
        <h2 id="values-heading">What Saladoux is about</h2>
        <dl className="values">
          {VALUES.map(([t, d]) => <div key={t}><dt>{t}</dt><dd>{d}</dd></div>)}
        </dl>
      </section>
    </div>
  )
}
