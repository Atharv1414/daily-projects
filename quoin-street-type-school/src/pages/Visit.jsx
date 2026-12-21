const HOURS = [['Tuesday', 'noon to 9pm'], ['Wednesday', '10am to 5pm'], ['Thursday', '10am to 5pm'], ['Saturday', '10am to 5pm'], ['Sunday', 'class days only']]

export default function Visit() {
  return (
    <>
      <header className="page-head">
        <h1 tabIndex={-1}>Find us</h1>
        <p>7 Quoin Street, Orrendale. Look for the yellow door, or listen for the press.</p>
      </header>
      <div className="visit">
        <svg className="map" viewBox="0 0 640 420" role="img" aria-label="Sketch map. From the station, walk up Mill Brow, cross the beck by the footbridge and turn right into Quoin Street. The school is the third door on the left.">
          <rect className="map__land" width="640" height="420" />
          <path className="map__beck" d="M-10 250 C120 210 190 300 330 262 S540 190 660 236" />
          <path className="map__road" d="M90 430 L170 300 L262 176 L262 -10 M262 176 L650 96 M170 300 L20 330" />
          <path className="map__rail" d="M-10 392 L650 366" />
          <path className="map__walk" d="M126 372 L170 300 L262 176 L452 137" />
          <rect className="map__station" x="92" y="370" width="74" height="24" />
          <rect className="map__school" x="438" y="80" width="42" height="42" />
          <text x="180" y="410">Station</text>
          <text transform="translate(192 246) rotate(-53)">Mill Brow</text>
          <text transform="translate(300 192) rotate(-11.7)">Quoin Street</text>
          <text x="492" y="88" className="map__here">No. 7</text>
          <text x="452" y="256">Orren Beck</text>
        </svg>
        <div className="visit__facts">
          <h2>Open for a look round</h2>
          <dl className="hours">{HOURS.map(([day, time]) => <div key={day}><dt>{day}</dt><dd>{time}</dd></div>)}</dl>
          <h2>Getting in</h2>
          <p>There is one step at the front and a ramp we put out for you: ring the bell or tell us when you book. Two benches go down to 70 cm, and the toilet is on the ground floor.</p>
          <p>The presses are loud on Saturdays. Tuesday afternoons are the quietest time to come. We keep ear defenders by the door.</p>
          <h2>On foot</h2>
          <p>Nine minutes from the station: up Mill Brow, over the footbridge, first right. Third door on the left.</p>
        </div>
      </div>
    </>
  )
}
