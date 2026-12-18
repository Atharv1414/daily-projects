# 🌊 Calderbrook Community Hydro

A website for a fictional community-owned hydro scheme: an Archimedes screw turbine beside an old mill weir on a Pennine river, owned by 412 people in the town of Hebbleford. The memorable idea is the **live weir**: an SVG drawing of the weir, the screw, the fish pass and the powerhouse, worked out from real hydro physics (P = ρgQHη) and the rules of an abstraction licence. Drag the river up and down, or step through a year of daily flows, and the pool rises, the sheet over the crest thickens, the screw's flights turn at their real speed and the powerhouse shows the kilowatts. Around it: a share offer calculator, a searchable record of community grants, and a booking flow for guided walks.

![Home page with the live weir](docs/home-desktop.png)

| River and power | Share offer (dark) | Booking a walk (phone) |
|---|---|---|
| ![River explorer](docs/river-desktop.png) | ![Share calculator in dark theme](docs/shares-dark-desktop.png) | ![Walk booking on a phone](docs/visit-phone.png) |

## 🏛 Architecture

```mermaid
flowchart LR
    H[Hash router<br/>state in the address] --> P[Pages: Home, River, Shares, Fund, Visit]
    P --> C[Components: WeirScene, Charts, Field, ErrorSummary]
    P --> B[React Bits: CountUp, SpotlightCard]
    P --> L[lib: pure functions]
    L --> R[river.js<br/>seeded daily flows,<br/>flow-duration curve]
    L --> Y[hydro.js<br/>licence rules + P = ρgQHη]
    L --> S[shares.js<br/>projection + validation]
    L --> F[fund.js, tours.js]
    C --> T[SCSS tokens<br/>light, dark, data-theme override]
```

Design decisions and trade-offs are in [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

**Role focus:** Front-End Engineer · **Stack:** React 19, JavaScript (JSX), SCSS (layered, design tokens, no framework), hand-drawn SVG, Vite, Vitest + Testing Library, Playwright + axe-core, ESLint, Stylelint

## 🧩 The problem

Community energy schemes have to explain something abstract (how a river becomes kilowatt hours, and why it sometimes does not), raise money from ordinary people without overselling, and show their town where the money went. Most do it with a PDF and a stock photo of a river. The brief here: make the physics visible and honest, make the share offer clear about risk, and make the everyday tasks (work out a holding, find a grant, book a walk) quick on a phone.

## ✨ Features

* **The live weir** (`WeirScene`): every shape is computed from the model. At a low flow the screw rests and everything goes over the weir and down the fish pass; at a high flow the screw is full and the surplus spills; above 18 m³/s it is lifted for the flood. The flights turn at the screw's real rpm (12 to 26) and stop under `prefers-reduced-motion`. The SVG has a full text alternative with the numbers.
* **River explorer**: a day slider over a seeded year of daily flows (wet winters, summer lows, spates and recessions), "day before / day after" buttons, and a log-scale "any flow" slider. Both write to the address, so `#/river?q=0.70` or `#/river?day=2026-02-11` can be shared. A readout shows the flow split, head, power, a day's energy and how often the flow is reached.
* **Flow-duration curve and monthly generation** charts drawn in SVG, with the band where the screw can turn shaded and the selected flow marked.
* **Share offer calculator**: amount in pounds with presets, validation of the £100 to £20,000 limits, a 20-year projection at the 4% target (no interest in year 1, capital back in equal parts from year 6), and an unmissable "capital at risk, not FSCS covered" panel.
* **Register-interest form**: GOV.UK-style error summary that takes focus and links to each field, inline errors wired with `aria-describedby`, and a confirmation that says plainly nothing was sent.
* **Community fund**: stacked bars by year and kind of grant, filters by kind, year and free text (all in the address), and an empty state with a way back.
* **Book a walk**: month tabs, slots with places left (full ones disabled), group size, validation against remaining places, a stable booking reference, and places deducted for the rest of the visit.
* **Light and dark** from the system, with a toggle that overrides and is remembered. Keyboard operable throughout, visible focus, skip link, works from 360 px wide.

## 🚀 Quick start

```bash
cd calderbrook-hydro
npm ci
npm run dev        # http://localhost:5173
```

## 📊 Key figures (from the model, as the site shows them)

These come from running the site's own model over seven seeded hydrological years (2019 to 2025):

| | |
|---|---|
| Peak output at design flow | 59 kW |
| Generation, Oct 2025 to Sep 2026 | 187 MWh, capacity factor 36% |
| Days the screw turned / ran flat out | 67% / 9% |
| Generated since 2019 | 1,438 MWh |
| Paid into the community fund (30% of income at £0.17/kWh) | £73,358 |
| Granted (26 grants) | £69,000 |

The numbers sit in the range of real small UK screw schemes, which is the point of building the model rather than typing figures in.

## 🏗 Project structure

```text
calderbrook-hydro/
├── src/
│   ├── App.jsx                 # routes and page titles
│   ├── components/
│   │   ├── Layout.jsx          # masthead, menu, theme toggle, footer, logo mark
│   │   ├── WeirScene.jsx       # the live weir drawing
│   │   ├── Charts.jsx          # flow-duration curve, monthly bars, fund bars
│   │   ├── Field.jsx           # field, checkbox, error summary
│   │   └── bits/               # CountUp, SpotlightCard (adapted from React Bits)
│   ├── lib/                    # pure logic: river, hydro, shares, fund, tours, records, router
│   ├── pages/                  # Home, River, Shares, Fund, Visit, NotFound
│   └── styles/                 # _tokens, _base, _layout, _components, _pages
├── tests/                      # Vitest: model + page behaviour (41 tests)
├── e2e/site.spec.js            # Playwright + axe, desktop and phone
└── docs/                       # screenshots, ARCHITECTURE.md
```

## 🎯 Skills demonstrated

* **Turning a domain model into an interface**: the drawing, charts and copy all read from one tested model, so they cannot disagree.
* **Data visualisation in raw SVG**: log axes, duration curves, stacked bars, text alternatives for every chart.
* **Accessible forms**: error summary with focus management, field-level errors, sensible autocomplete, keyboard-only booking and registration (tested in Playwright).
* **Shareable state**: sliders and filters live in the address without polluting history.
* **Design systems in SCSS**: tokens for two themes plus an override, layered partials, no CSS framework, no UI kit.
* **Testing**: 41 unit and component tests, and Playwright runs axe on eight page states in light and dark, checks for sideways scrolling, and does the main tasks end to end, on desktop and phone.

## 🧪 Running tests

```bash
npm run lint
npm test
npm run build
PW_CHANNEL=chrome npm run e2e     # or plain `npm run e2e` after `npx playwright install chromium`
```

## Credits

* `CountUp` and `SpotlightCard` adapted from [React Bits](https://github.com/DavidHDev/react-bits) (MIT + Commons Clause, © David Haz); changes are noted in each file's header.
* Split hero layout inspired by a 21st.dev community hero component ("Split Hero With Image Cards"), rebuilt in the project's own SCSS with an original drawing.
* Fonts: Familjen Grotesk and Public Sans via Fontsource.

## 📄 License

MIT. See [LICENSE](LICENSE). Calderbrook Community Hydro, Hebbleford and Hebble Weir are fictional; nothing on the site is an offer of shares and no form sends anything.
