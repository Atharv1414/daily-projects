import { Page } from '../components/Layout.jsx'
import { Link } from '../router.jsx'

const YEAR = [
  ['February to April', 'Borrow', 'Choose up to six packets. One packet holds enough for a short row.'],
  ['Spring', 'Sow', 'Use the calculator on each seed page: older seed needs a few more in the pot.'],
  ['Summer', 'Choose your parents', 'Tie wool round your best plants before you start picking, and leave those alone.'],
  ['Autumn', 'Dry', 'Seed is ready when it is hard and the pod or head is brown. Dry it indoors for two weeks.'],
  ['October to March', 'Return', 'Bring back what you can spare and tell us what else was in flower nearby.'],
]

const GROUPS = [
  {
    title: 'They look after themselves',
    crops: 'Climbing beans, peas, tomatoes, lettuce',
    text: 'The flower pollinates itself before it opens. A few metres from the next variety is enough. Start here.',
    to: '/seeds?easy=1',
    link: 'Easy seeds',
    flower: 'self',
  },
  {
    title: 'Bees mix them up',
    crops: 'Runner beans, broad beans, kale, squash, leeks',
    text: 'A bee visits your neighbour first. Grow one variety, cover the plants with net, or tape a flower shut and pollinate it by hand.',
    to: '/seeds?crop=Squash',
    link: 'Try it with a squash',
    flower: 'insect',
  },
  {
    title: 'The wind mixes them up',
    crops: 'Beetroot and chard',
    text: 'The pollen is like dust and goes a kilometre. Work with your neighbours, so that only one variety flowers each year.',
    to: '/seeds?crop=Beetroot',
    link: 'Our beetroot',
    flower: 'wind',
  },
]

function Flower({ kind }) {
  const petals = kind === 'wind' ? [] : [0, 72, 144, 216, 288]
  return (
    <svg viewBox="0 0 160 100" className={`flower flower--${kind}`} aria-hidden="true">
      <path d={kind === 'wind' ? 'M50 100C52 70 48 50 50 16' : 'M50 100C52 80 48 70 50 52'} className="flower__stem" />
      {petals.map((a) => (
        <ellipse key={a} cx="50" cy="28" rx="10" ry="17" transform={`rotate(${a} 50 45)`} className="flower__petal" />
      ))}
      {kind === 'wind' && [20, 34, 48, 62].map((y, i) => <circle key={y} cx={i % 2 ? 56 : 44} cy={y} r="7" className="flower__petal" />)}
      {kind !== 'wind' && <circle cx="50" cy="45" r="8" className="flower__heart" />}
      {kind === 'self' && <path d="M50 37c14-14 22 8 4 10" className="flower__path" />}
      {kind === 'insect' && <path d="M58 42C80 10 96 70 112 40s24-8 34 6" className="flower__path" />}
      {kind === 'wind' && <path d="M66 24h74M66 42h88M66 60h62" className="flower__path" />}
    </svg>
  )
}

export default function Guide() {
  return (
    <Page title="Saving seed" lede="You need a few good plants, some patience and an old envelope. This is the whole year.">
      <ol className="year">
        {YEAR.map(([when, what, text]) => (
          <li key={what}>
            <p className="year__when">{when}</p>
            <h2>{what}</h2>
            <p>{text}</p>
          </li>
        ))}
      </ol>
      <section className="pollen" aria-labelledby="pollen-title">
        <h2 id="pollen-title">Will it come true?</h2>
        <p>
          Seed from a crossed flower grows into something new. That can be a nice surprise, and it is also how a variety
          is lost. It depends on how the pollen travels.
        </p>
        {GROUPS.map((g) => (
          <div key={g.title} className="pollen__row">
            <Flower kind={g.flower} />
            <div>
              <h3>{g.title}</h3>
              <p className="pollen__crops">{g.crops}</p>
              <p>{g.text}</p>
              <Link to={g.to}>{g.link}</Link>
            </div>
          </div>
        ))}
      </section>
    </Page>
  )
}
