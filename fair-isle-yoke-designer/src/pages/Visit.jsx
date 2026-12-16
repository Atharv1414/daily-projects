import KnitBand from '../components/KnitBand.jsx'
import { openState } from '../lib/hours.js'

const WEEK = [
  ['Monday', 'Closed. Dyeing day, and you can smell it.'],
  ['Tuesday to Friday', '10 am to 4 pm'],
  ['Saturday', '10 am to 4 pm. Knitting help from 2 pm, free.'],
  ['Sunday', 'Closed'],
]

export default function Visit({ now = new Date() }) {
  const state = openState(now)
  return (
    <>
      <div className="page">
        <h1 tabIndex={-1}>Visit the shed</h1>
        <p className="lead">End of the North Pier, green door. If the door is shut but the light is on, knock.</p>
        <p className={`open ${state.open ? 'open--yes' : ''}`}>{state.text}</p>
        <div className="visit">
          <section>
            <h2>Opening hours</h2>
            <table><tbody>{WEEK.map(([day, text]) => <tr key={day}><th scope="row">{day}</th><td>{text}</td></tr>)}</tbody></table>
          </section>
          <section>
            <h2>Getting here</h2>
            <p>The ferry comes in on the South Pier. Walk round the harbour with the water on your left, about eight minutes.</p>
            <p>The shed has one step at the door and a ramp round the side. Inside it is all on one level. Dogs are welcome if they leave the wool alone.</p>
          </section>
          <section>
            <h2>Bring your yoke</h2>
            <p>Copy the link from the designer and open it on your phone in the shop. We will pull the shades off the shelf so you can see them in daylight before you buy.</p>
            <p><a href="#/design">Open the designer</a></p>
          </section>
        </div>
      </div>
      <section className="journey" aria-labelledby="journey-title">
        <div className="journey__inner">
          <h2 id="journey-title">From sheep to ball</h2>
          <dl>
            <div><dt>July</dt><dd>Eleven crofts clip about 1,900 sheep, mostly by hand. Inga sorts every fleece on a table in the yard.</dd></div>
            <div><dt>August</dt><dd>Scoured in soft water with plain soap. A fleece loses nearly half its weight, and most of that is grease.</dd></div>
            <div><dt>September to January</dt><dd>Carded and spun two-ply in a mill two streets from here.</dd></div>
            <div><dt>Every Monday</dt><dd>Dyed in four pots of 20 kg. Each batch has a number on the band, so buy one number per jumper.</dd></div>
          </dl>
        </div>
      </section>
      <KnitBand motif="peak" ground="spruce" colour="lichen" />
    </>
  )
}
