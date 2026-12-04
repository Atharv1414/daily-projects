# ☀️ Harrowfield Lane: Self-Build Plots and Sun Study

A website for a fictional community self-build site of fourteen serviced plots. Visitors pick a plot on a drawn-to-scale
site plan, try houses from a pattern book on it, watch the shadows of their house, the neighbours and the hedge move
across the garden on any date and time, and get a budget in pounds with stamp duty, fees, contingency and stage
payments, all in a shareable link.

![Plots page with the site plan](docs/plots-light.png)

| Sun study (dark mode) | Phone |
|---|---|
| ![Sun study on plot 3 in dark mode](docs/sun-study-dark.png) | ![Overview on a phone](docs/home-phone.png) |

## 🏛 Architecture

```mermaid
flowchart LR
    URL[Address: plot + house + date + time] --> Router --> Pages
    Pages --> Sun[Solar position + shadow geometry]
    Pages --> Costs[Budget, SDLT, PV, stages]
    Data[(Plots, designs, design code)] --> Pages
```

Details, trade-offs and limitations: [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md)

**Role focus:** Front-End Engineer · **Stack:** React 19, JavaScript (JSX), SCSS with design tokens, hand-drawn SVG,
Vite, Vitest + Testing Library, Playwright + axe-core, ESLint, Stylelint

## 🧩 The problem

Self-builders buy land before they have a house, and the questions that keep them awake are concrete: will the
terrace get any sun behind a two-storey house on a north-facing plot, does the design fit the plot under the design
code, and how much cash is needed before the mortgage pays each stage? Plot brochures answer none of these. This site
answers them per plot, with numbers.

## ✨ Features

- **Site plan** drawn to scale in SVG, north up: plots are keyboard-operable buttons, hatched when reserved or sold.
- **Filters in the address** (status, garden direction, price), synced with the plan and a table; empty state.
- **Configurator**: four pattern-book designs, bedrooms, three specifications, gable-on option, solar PV size, with a
  design-code check (side gaps, garden depth) that explains why a layout won't fit.
- **Sun study** from the sun's real position (NOAA formulas, UK clock with BST): shadows of the house, neighbours,
  fences and hedge, a square-metre grid of the garden in sun or shade, a daylight chart, sunrise and sunset, garden and
  terrace sun hours, and the **BRE 21 March garden test** used by English planners.
- **Budget**: plot, Stamp Duty Land Tax at non-residential rates, build cost by GIA, PV, fees, warranty, contingency,
  CIL self-build exemption saving, PV yield and savings, and stage payments by month.
- **Shortlist** kept in this browser only; carried into the enquiry form.
- **Enquiry form** with an error summary, inline errors and a reference number. Nothing is sent.
- Light and dark themes, works from 360 px, reduced motion respected, focus moved to each page's heading.

## 🚀 Quick start

```bash
npm ci
npm run dev          # http://localhost:5173
```

## 📟 Example output

Numbers from the running site (21 March, 14:00 unless stated):

| Plot 3 (garden faces north), 3-bed Long House | Across the plot | Turned gable-on |
|---|---|---|
| Terrace sun, 21 March | 1.8 h | 5.7 h |
| BRE garden test, 21 March | Passes: 76% gets 2 h+ | Passes |

Budget for plot 3 with a 3-bed Long House, enhanced fabric and 4 kWp PV: **£481,187** in total (£3,645 per m²),
including £0 SDLT on a £99,500 plot, £323,400 build, £32,880 contingency, and £12,540 of CIL saved by claiming the
self-build exemption. The PV gives about 3,920 kWh a year, worth about £737.

Sun position checks (unit tests): London midsummer noon elevation 61.9°; sunrise 04:44 and sunset 21:22 BST on
21 June; 08:04 and 15:54 GMT on 21 December.

## 🏗 Project structure

```
harrowfield-self-build/
├── src/
│   ├── App.jsx                 # routes, page titles, focus on navigation
│   ├── components/             # Layout, Masterplan (SVG), SunStudy + DayChart, Costs + StageChart
│   ├── pages/                  # Home, Plots, PlotDetail, Guide, Enquire, NotFound
│   ├── lib/                    # sun, geometry, sunStudy, costs, config, router, shortlist, enquiry
│   ├── data/                   # plots, pattern-book designs, site and design code
│   └── styles/                 # _tokens, _base, _layout, _components, _pages
├── tests/                      # Vitest: maths, costs, routing, components and journeys
├── e2e/                        # Playwright: axe light/dark, no sideways scroll, full journey, desktop + phone
└── docs/                       # ARCHITECTURE.md and screenshots
```

## 🎯 Skills demonstrated

- **A real product, not a component demo:** a multi-page site with a clear purpose, original copy and one idea
  only this subject would have (a live shadow study per plot).
- **Domain maths in the browser:** solar position, time zones, polygon geometry, sampling, all tested against known
  values, fast enough to recompute on every slider move.
- **State design:** shareable URL state with repair of bad input, `replaceState` for high-frequency updates,
  `useSyncExternalStore` for the router and the shortlist, storage that fails safely.
- **Accessibility:** keyboard-operable SVG, status not by colour alone, error summary pattern, focus management,
  axe clean on every page in both themes.
- **Design craft without a UI kit:** a drawing-sheet visual language (title block, sheet tabs, mono annotations),
  SCSS tokens, light and dark themes, layouts from 360 px up.
- **Testing:** 32 Vitest tests and 6 Playwright runs across desktop and phone.

## 🧪 Running tests

```bash
npm run lint
npm test
npm run build
PW_CHANNEL=chrome npm run e2e   # omit PW_CHANNEL to use Playwright's own Chromium
```

## 📄 License

MIT. Harrowfield Lane, Ashby Cottrell and its community land trust are fictional; nothing on the site is sent anywhere.
