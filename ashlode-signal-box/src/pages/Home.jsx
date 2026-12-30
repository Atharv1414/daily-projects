import { useEffect, useMemo, useState } from 'react'
import { decodeFrame, encodeFrame, reachable } from '../box/locking.js'
import { advise, offer, SERVICES } from '../box/trains.js'
import Bench from '../components/Bench.jsx'
import CountUp from '../components/bits/CountUp.jsx'
import { Link, useRouter } from '../lib/router.jsx'
import { useBox } from '../lib/useBox.js'
import { openDays, longDate, PRICE, today } from '../visit/booking.js'

const TRAINS = [
  ['downMain', 'Stopping train to Ashlode'],
  ['downBranch', 'Empty wagons to the quarry'],
  ['upMain', 'Stopping train to Merrow'],
  ['upBranch', 'Stone from the quarry'],
]

export default function Home() {
  const { params, go } = useRouter()
  const [start] = useState(() => decodeFrame(params.get('frame')))
  const { box, answer, pull, change, reset } = useBox({ start })
  const [helping, setHelping] = useState(false)
  const [copied, setCopied] = useState(false)

  // The levers live in the address, so a link shows someone else the same frame.
  const shared = encodeFrame(box.frame)
  useEffect(() => {
    if ((new URLSearchParams(window.location.search).get('frame') ?? '') !== shared) go(shared ? `/?frame=${shared}` : '/', { replace: true })
  }, [shared, go])

  const waiting = box.trains.find((t) => t.stoppedAt) ?? box.trains[0]
  const route = waiting?.route
  const { frame, spent } = box
  // Worked out only when a lever or a train's place on the line matters, not on every animation frame.
  const heldNow = box.trains.map((t) => `${t.route}${Math.floor(t.at / 20)}`).join()
  const advice = useMemo(() => (helping && route ? advise(box, route) : undefined), [helping, route, frame, spent, heldNow]) // eslint-disable-line react-hooks/exhaustive-deps

  const copy = async () => {
    try {
      await navigator.clipboard.writeText(window.location.href)
      setCopied(true)
    } catch {
      setCopied(false) // The address bar has the same link.
    }
  }

  const [day] = openDays(today(), 1)
  return (
    <>
      <section className="hero">
        <div className="hero__words">
          <h1>Fourteen levers, and a frame that says no</h1>
          <p>This is the signal box at Ashlode Junction, built in 1891. Offer yourself a train, set the road, and try not to stop the 10.14.</p>
        </div>
        <div className="offers">
          <h2>Offer a train</h2>
          <div className="offers__row">
            {TRAINS.map(([key, name]) => (
              <button type="button" key={key} className="button button--train" onClick={() => change((b) => offer(b, key, name))} disabled={box.queue.length >= 3}>
                {name}
              </button>
            ))}
          </div>
          <label className="tick">
            <input type="checkbox" checked={helping} onChange={(e) => setHelping(e.target.checked)} />
            Show me which lever is next
          </label>
          <p className="offers__state" role="status">
            {waiting ? trainSays(waiting, helping, advice) : 'No train about. The kettle is on.'}
            {box.queue.length > 0 && ` ${box.queue.length} more held at the next box until there is room.`}
          </p>
        </div>
        <Bench box={box} answer={answer} next={advice?.[0]} onPull={(n) => { setCopied(false); pull(n) }}>
          <div className="bench__tools">
            <button type="button" className="button" onClick={copy}>{copied ? 'Link copied' : 'Copy a link to this frame'}</button>
            <button type="button" className="button" onClick={() => reset()}>Clear everything</button>
          </div>
        </Bench>
      </section>

      <section className="odds">
        <p className="odds__figure"><CountUp to={reachable().size} /> <span>of 16,384</span></p>
        <div>
          <h2>Most positions are impossible, on purpose</h2>
          <p>
            Fourteen levers can stand in 16,384 ways. Under the floor, a bed of steel bars with notches cut in them allows only
            these few. Nobody has to remember that the gates must be shut before a train is let over the road. The signal
            lever will not come until they are.
          </p>
          <p><Link to="/locking">See what every lever needs</Link></p>
        </div>
      </section>

      <section className="pair">
        <div>
          <h2>Work the Saturday morning</h2>
          <p>Six trains in half an hour, one single line, and a farmer who wants to use the crossing. A clear run for every train is possible. It has been done.</p>
          <p><Link to="/shift" className="button button--solid">Start the shift</Link></p>
        </div>
        <div>
          <h2>Then pull the real thing</h2>
          <p>The next open day is {longDate(day)}. A turn on the frame lasts 45 minutes, costs £{PRICE} each, and comes with someone at your elbow who has done it for thirty years.</p>
          <p><Link to="/visit" className="button button--solid">Book a turn</Link></p>
        </div>
      </section>

      <section className="history">
        <h2>How it is still here</h2>
        <dl>
          <div><dt>1891</dt><dd>The box opens with the quarry branch. Fourteen levers, one stove.</dd></div>
          <div><dt>1964</dt><dd>The cattle siding goes. Lever 10 is painted white and has done nothing since.</dd></div>
          <div><dt>1983</dt><dd>The line shuts. A retired signalman buys the box for £40 to stop it being burned.</dd></div>
          <div><dt>2004</dt><dd>Volunteers relay the track. All fourteen levers still move.</dd></div>
        </dl>
      </section>
    </>
  )
}

function trainSays(train, helping, advice) {
  const { from, to } = SERVICES[train.route]
  const where = train.stoppedAt ? `is waiting at signal ${train.stoppedAt}` : `is on its way from ${from} to ${to}`
  let help = ''
  if (helping && advice === null) help = ' Wait for the train ahead to clear.'
  else if (helping && advice?.length > 0) help = ` Next lever: ${advice[0]}.`
  return `${train.label} ${where}.${help}`
}
