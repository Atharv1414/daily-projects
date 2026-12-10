import { useResource } from '../api.js'
import BasketButton from '../components/BasketButton.jsx'
import Calendar from '../components/Calendar.jsx'
import FamilyTree from '../components/FamilyTree.jsx'
import { Loading, Page, Problem, usePageHeading } from '../components/Layout.jsx'
import { cropClass } from '../components/Packet.jsx'
import SeedDrawing from '../components/SeedDrawing.jsx'
import SowingCalculator from '../components/SowingCalculator.jsx'
import NotFound from './NotFound.jsx'

const CARRIER = {
  self: 'Pollinates itself, so it rarely crosses.',
  insect: 'Insects carry its pollen, so it crosses easily.',
  wind: 'The wind carries its pollen a long way.',
}

function Details({ v, month }) {
  const heading = usePageHeading(v.name)
  return (
    <main id="main" className="variety">
      <div className={`variety__hero ${cropClass(v.crop)}`}>
        <div className="variety__words">
          <p className="variety__crop">
            {v.crop}, <i>{v.latin}</i>
          </p>
          <h1 ref={heading} tabIndex={-1}>
            {v.name}
          </h1>
          <p className="variety__blurb">{v.blurb}</p>
          <p>{v.story}</p>
          <div className="variety__borrow">
            <BasketButton variety={v} className="button--light" />
            <p>{v.packets === 1 ? 'The last packet' : `${v.packets} packets in the cabinet`}</p>
          </div>
        </div>
        <SeedDrawing look={v.look} name={v.slug} className="variety__seed" />
      </div>
      {v.at_risk && (
        <p className="variety__risk">
          <strong>This one needs growers.</strong> {v.risks.join('. ')}.
        </p>
      )}
      <div className="variety__grow">
        <section aria-labelledby="when">
          <h2 id="when">When to grow it</h2>
          <Calendar variety={v} month={month} />
          <h2>Saving the seed</h2>
          <p>{v.saving}</p>
          <p>
            {CARRIER[v.pollination]} Keep it {v.isolation_m} m from other varieties in flower, and save from at least{' '}
            {v.min_plants} plants.
          </p>
        </section>
        {v.shelf.length > 0 && <SowingCalculator shelf={v.shelf} />}
      </div>
      <FamilyTree tree={v.tree} look={v.look} name={v.name} />
    </main>
  )
}

export default function Variety({ slug }) {
  const { data, error, reload } = useResource(`/varieties/${slug}`)
  const stats = useResource('/stats')
  if (error?.status === 404) return <NotFound />
  if (error) {
    return (
      <Page title="Seed details">
        <Problem error={error} onRetry={reload} />
      </Page>
    )
  }
  if (!data) {
    return (
      <main id="main" className="page">
        <Loading label="Opening the drawer" />
      </main>
    )
  }
  return <Details v={data} month={stats.data ? Number(stats.data.today.slice(5, 7)) : 0} />
}
