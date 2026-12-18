# Architecture

```mermaid
flowchart TB
    URL[location.hash<br/>#/river?q=2.40] --> RT[useRoute<br/>useSyncExternalStore]
    RT --> APP[App: route table, titles, focus on navigation]
    APP --> PG[Page components]
    PG -->|setQuery: replaceState + hashchange| URL
    PG --> M[lib: pure model]
    M --> RV[river.js: seeded flows]
    M --> HY[hydro.js: weirState, yearlyYield]
    M --> SH[shares.js]
    M --> FT[fund.js / tours.js]
    PG --> VIEW[WeirScene and Charts: SVG from model output]
    VIEW --> CSS[SCSS tokens]
```

## Decisions and trade-offs

1. **One physical model behind everything.** `weirState(q)` applies the licence (hands-off flow 0.35 m³/s, fish pass 0.15 m³/s, start flow 0.5 m³/s, design flow 3.0 m³/s, flood stop at 18 m³/s), loses head as the tailwater rises, and uses a flat-topped screw efficiency curve. The drawing, the readout, the charts and the home-page figures all call it. *Rejected:* hard-coded figures, which would drift from the drawing and could not be tested.
2. **Seeded synthetic river.** Daily flows come from a seasonal baseflow plus random spates with exponential recession (mulberry32 seed per year). That gives realistic Q95/Q50/Q10 values and lets tests pin exact behaviour. *Trade-off:* it is not a real gauge record; the README says so.
3. **Hand-drawn SVG, not a chart library.** The weir is the subject, so it is drawn rather than charted; the three charts are small enough that a library would cost more than it saves. The screw's flights are a translating group clipped to the screw, timed to one flight pitch per third of a revolution, as on a three-start screw.
4. **Hash routing with state in the address.** No server is needed for static hosting, and every explorer and filter state can be shared. Sliders and filters use `history.replaceState` plus a synthetic `hashchange`, so dragging does not fill the back button with hundreds of entries.
5. **Theme: system first, explicit override second.** Tokens are SCSS mixins applied under `:root`, the `prefers-color-scheme` media query and `[data-theme]`. A stored choice wins; otherwise the system decides.
6. **Forms follow GOV.UK patterns.** Error summary first, focused on submit, linking to fields; errors also beside each field. Validation is in pure functions (`validateInterest`, `validateBooking`) so it is unit-tested apart from React.
7. **React Bits, sparingly.** CountUp for the headline figures and SpotlightCard for grant cards. Both are adapted to the tokens, respond to keyboard focus, and stand still under reduced motion.
8. **Bookings in `sessionStorage`.** Enough to show places going down after a booking without pretending to have a back end.

## Testing

* Vitest: the model (licence rules, mass balance, P = ρgQHη, flood stop, plausible annual yield), the share projection and limits, the fund filters and totals, the walk calendar and capacity checks, and page behaviour (address state, theme toggle, form errors and confirmations, booking end to end).
* Playwright on desktop Chrome and a Pixel 7 profile: axe on eight page states in light and dark, no sideways scrolling, theme override, booking a walk from the home page, river state surviving a reload, and the share form by keyboard.

## Limitations and next steps

* The river is synthetic; a real scheme would plot its own gauge data or the nearest Environment Agency station.
* The share projection ignores tax and assumes the target rate is paid every year; a "dry years" scenario would be more honest still.
* No back end: bookings and registrations go nowhere by design.
* The weir drawing is one fixed composition; on very narrow screens the labels get small, so a simplified phone version would read better.
