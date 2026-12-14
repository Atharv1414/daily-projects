# Ferncliffe Moor Observatory: architecture

```mermaid
flowchart TB
    subgraph Browser
        H[location.hash] -->|useSyncExternalStore| RT[router.js]
        RT --> APP[App: NowContext + Site]
        APP --> PAGES[pages/*]
        PAGES -->|replaceState| H
        PAGES --> CH[SkyChart / MoonGlyph]
        PAGES --> LS[(localStorage:<br/>bookings, theme)]
    end
    subgraph "Pure modules (unit tested)"
        A[astro.js] --> S[sky.js]
        C[catalogue.js] --> S
        T[time.js] --> S
        A --> SE[sessions.js]
        T --> SE
        TK[tickets.js]
    end
    PAGES --> S
    PAGES --> SE
    PAGES --> TK
```

## Layers

* **`lib/astro.js`** has no React and no DOM. It converts dates to Julian dates and sidereal time, and computes Sun and Moon positions (low-precision series), planets (Standish Keplerian elements plus Newton's method for Kepler's equation), the conversion to altitude and azimuth, and twilight times by bisection.
* **`lib/sky.js`** builds a *snapshot* for one instant (every object's altitude and azimuth, the Moon's phase, how dark it is), plus derived views: highlights, limiting magnitude, and a night summary.
* **`lib/sessions.js` and `lib/tickets.js`** hold the business rules: when evenings run, the theme chosen by the Moon, places left, the cheapest ticket mix, and the party and detail validation.
* **Pages** are thin. They read the query, keep it in the address with `history.replaceState`, and render.

## Decisions and trade-offs

**Compute the sky instead of shipping star-chart images.** *Chosen:* about 250 lines of astronomy code give a chart for any date and minute, a text description, and session themes that follow the real Moon. *Rejected:* an astronomy library (astronomy-engine and similar are very accurate, but add about 100 kB for precision a 500 px chart cannot show) and pre-rendered images (no interactivity, and no text alternative). *Accuracy:* the Moon to about 0.5°, the planets to arcminutes until 2050, checked in tests against known phases and solstice values.

**Stereographic, zenith-centred, east on the left.** This is how a planisphere and the real sky look when you face up with north at the top, so visitors can hold a phone overhead and match it. Stereographic preserves shapes, so the Plough looks like the Plough near the horizon, at the cost of stretching the outer ring. *Rejected:* an equirectangular projection (it distorts the constellations near the pole, which is exactly where the Plough and Cassiopeia are from Britain).

**UK time with `Intl`, not a date library.** `fromUk()` finds the instant for a UK wall-clock time with two offset lookups, which handles the BST changeover. Evening times are stored as "minutes after noon" so a slider can cross midnight without date arithmetic in the UI.

**State in the address.** The sky date, time and toggles, the visit filter and the ticket counts all live in the hash query, so links can be shared ("look at Jupiter at 22:00 on Friday"), the back button works, and the page survives a reload. `replaceState` keeps the history from filling up while the slider is dragged.

**An injected clock.** `NowContext` lets tests and screenshots pin "today", so the copy and data that depend on the date are deterministic in tests while the real site uses the real date.

**Red light as a theme, not a filter.** A CSS `filter: sepia() hue-rotate()` would be easier, but it breaks contrast and makes axe results meaningless. Instead each token has a red value chosen for contrast on near-black, and axe runs on every page in red mode as well.

**Motion is optional.** CountUp shows the final value straight away and FadeContent never hides anything under `prefers-reduced-motion`. Content is visible by default and is only hidden by the script that is about to animate it, so a script failure cannot leave a blank section. "Play the night" is not offered when motion is reduced.

## Limitations and next steps

* There is no atmospheric refraction or parallax, so the Moon can be up to a degree out near the horizon. The positions are fine for a chart, not for pointing a telescope.
* The star catalogue is the 80 brightest named stars. A real chart would load a fuller catalogue lazily (for example, Yale Bright Star to magnitude 5).
* Bookings are kept in `localStorage`, for the demo. A real site needs a booking API with server-side capacity checks (see the C# and FastAPI projects elsewhere in this repository for that side).
* There is no weather: a cloud forecast would let the site warn visitors before they drive up the moor.
