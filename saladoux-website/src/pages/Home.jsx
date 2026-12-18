import Bowl from '../components/Bowl.jsx'
import Ornament from '../components/Ornament.jsx'
import { OpenStatus } from '../components/Layout.jsx'
import SpotlightCard from '../components/bits/SpotlightCard.jsx'
import CountUp from '../components/bits/CountUp.jsx'
import FadeContent from '../components/bits/FadeContent.jsx'
import Magnet from '../components/bits/Magnet.jsx'
import ScrollVelocity from '../components/bits/ScrollVelocity.jsx'
import SplitText from '../components/bits/SplitText.jsx'
import BlurText from '../components/bits/BlurText.jsx'
import CircularText from '../components/bits/CircularText.jsx'
import ScrollReveal from '../components/bits/ScrollReveal.jsx'
import ShinyText from '../components/bits/ShinyText.jsx'
import TiltedCard from '../components/bits/TiltedCard.jsx'
import { suits } from '../lib/bowl.js'
import { CAFE, PROTEINS, SALADS, SIDES, SIZES } from '../lib/cafe.js'
import { money } from '../lib/money.js'
import { dispatch } from '../lib/store.js'
import { useState } from 'react'

const HERO = ['carrots', 'beetroot', 'peas-beans', 'squash-orzo', 'sumac-tomatoes']
const STEPS = [
  ['Choose your size', `Small, medium or large: ${SIZES.map((s) => s.salads).join(', ')} salads from the counter.`],
  ['Pick your salads', 'Whatever is on the counter today, from sumac tomatoes to harissa aubergines.'],
  ['Add extras', 'Harissa roasted chicken thighs, tofu or a sourdough pitta.'],
]

export default function Home() {
  const [added, setAdded] = useState('')
  const popular = [...SIDES, ...PROTEINS].filter((x) => x.popular)
  const add = (item) => {
    dispatch({ type: 'addExtra', id: item.id })
    setAdded(`${item.name} added to your order.`)
  }
  return (
    <>
      <section className="hero">
        <div className="hero__inner">
        <div className="hero__text">
          <ShinyText as="p" className="hero__kicker" text={`${CAFE.sayings[1]}.`} />
          <SplitText text="Mediterranean salads, piled your way, on Paris Street." className="hero__title" />
          <p className="hero__lede">
            Saladoux is a Mediterranean kitchen and salad bar in the middle of Exeter. Choose a bowl, fill it from
            today&rsquo;s counter, add harissa chicken or a sourdough pitta, then eat in or take it away.
          </p>
          <div className="hero__actions">
            <Magnet><a className="button button--primary" href="#/build">Build a bowl</a></Magnet>
            <Magnet><a className="button" href="#/menu">See the menu</a></Magnet>
          </div>
          <div className="hero__meta">
            <OpenStatus />
            <span>{CAFE.services.join(' · ')}</span>
          </div>
        </div>
        <TiltedCard className="hero__art">
          <CircularText text={`${CAFE.sayings[1]} · ${CAFE.sayings[0]} · ${CAFE.tagline} · `} className="hero__ring" />
          <Bowl salads={HERO} toppings={['chicken']} className="hero__bowl" />
        </TiltedCard>
        </div>
      </section>

      <ScrollVelocity label="On the counter" items={SALADS.map((s) => s.name)} />

      <section className="band">
        <dl className="stats">
          <div><dt>salads on a recent counter</dt><dd><CountUp to={SALADS.length} /></dd></div>
          <div><dt>labelled vegan</dt><dd><CountUp to={SALADS.filter((s) => suits(s, 'vegan')).length} /></dd></div>
          <div><dt>bowl sizes, from {money(SIZES[0].price)}</dt><dd><CountUp to={SIZES.length} /></dd></div>
          <div><dt>days a week, Tue to Sat</dt><dd><CountUp to={5} /></dd></div>
        </dl>
      </section>

      <FadeContent as="section" className="section" aria-labelledby="how-heading">
        <div className="section__title">
          <Ornament />
          <BlurText id="how-heading" text="How a bowl works" />
        </div>
        <ol className="steps">
          {STEPS.map(([t, d]) => (
            <li key={t}><h3>{t}</h3><p>{d}</p></li>
          ))}
        </ol>
        <p className="section__cta"><a className="button button--primary" href="#/build">Start your bowl</a></p>
      </FadeContent>

      <FadeContent as="section" className="section section--tint" aria-labelledby="popular-heading">
        <div className="section__title">
          <Ornament />
          <BlurText id="popular-heading" text="Popular at Saladoux" />
          <a href="#/menu">See the full menu</a>
        </div>
        <div className="grid grid--2">
          {popular.map((p) => (
            <SpotlightCard key={p.id} className="popular-card">
              <p className="eyebrow">Popular</p>
              <h3>{p.name}</h3>
              <p className="price">{money(p.price)}</p>
              <button type="button" className="button button--small" onClick={() => add(p)}>Add{' '}<span className="sr-only">{p.name}</span>{' '}to order</button>
            </SpotlightCard>
          ))}
        </div>
        <p role="status" className="added">{added ? <>{added} <a href="#/basket">View your order</a></> : null}</p>
      </FadeContent>

      <FadeContent as="section" className="section quote-band" aria-label="Saladoux says">
        <ScrollReveal className="quote-band__text" text={`${CAFE.sayings[0]}…`} />
      </FadeContent>

      <FadeContent as="section" className="section split-panel">
        <div>
          <h2>Pre-order on WhatsApp</h2>
          <p>Build your order here and this site writes the WhatsApp message for you, with your collection time. Send it to Saladoux and skip the queue.</p>
          <a className="button" href="#/build">Start a pre-order</a>
        </div>
        <div>
          <h2>Find Saladoux</h2>
          <p>{CAFE.street}, a few minutes&rsquo; walk from Exeter bus station and the High Street. Open Tuesday to Saturday, 11am to 3pm. It&rsquo;s a small space, so lunchtimes get busy.</p>
          <a className="button" href="#/visit">Opening hours and directions</a>
        </div>
      </FadeContent>
    </>
  )
}
