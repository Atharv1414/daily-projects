# 🥗 Saladoux: Salad Bar Website for Paris Street, Exeter

[![tests](https://github.com/Atharv1414/daily-projects/actions/workflows/tests.yml/badge.svg)](https://github.com/Atharv1414/daily-projects/actions/workflows/tests.yml)
![React 19](https://img.shields.io/badge/React-19-61dafb)
![Vite](https://img.shields.io/badge/Vite-8-646cff)
![SCSS](https://img.shields.io/badge/SCSS-tokens-cc6699)
![React Bits](https://img.shields.io/badge/React%20Bits-12%20components-111)
![Tests](https://img.shields.io/badge/tests-52%20unit%20%2B%2010%20browser-brightgreen)
![License: MIT](https://img.shields.io/badge/license-MIT-green)

An unofficial concept website for **Saladoux · Mediterranean Kitchen**, a salad bar at 27 Paris Street, Exeter, which opened on 10 November 2026 and has no website yet. The design follows the café's own Instagram, kept clean and understated: warm white and cream, with the sage green of its logo used as an accent, kraft-paper takeaway bowls, its handwritten lettering and an elegant serif. Customers can build a bowl from today's counter and watch it fill in, filter by the café's own (vg) and (gf) labels, choose a collection day and time, and get their pre-order written as a WhatsApp message, which is how Saladoux takes pre-orders.

> **Not affiliated with Saladoux.** This is a portfolio concept, not made by or for the café. The phone number and WhatsApp link are placeholders (Ofcom's 07700 900xxx range, reserved for fiction), prices are samples, and every page says so, so nothing written here can reach the real café. Its own logo is not copied.

![The home page: a clean cream hero with the handwritten Saladoux name, an animated headline and a drawn kraft bowl inside slowly circling text](docs/home.jpg)

| Building a bowl | Lunch plans, dark mode | Menu on a phone |
|---|---|---|
| ![The bowl builder: chosen salads fill wedges of the bowl, and the price and diet tags update](docs/build.jpg) | ![Lunch plans: choose days and length, and see every lunch date](docs/plans-dark.jpg) | <img src="docs/phone.jpg" width="200" alt="The menu page on a phone"> |

**Role focus:** Front-End Engineer · **Stack:** React 19, JavaScript, Vite, SCSS, GSAP, Motion, React Bits, SVG, Vitest, Testing Library, Playwright + axe

## 🧩 The problem

Saladoux sells pick-and-mix bowls: choose a size (2, 3 or 5 salads), then salads from the counter, then extras. That is easy at the counter and hard on most ordering platforms, which expect fixed dishes. Pre-orders arrive on WhatsApp as free text, so the café has to work out what each customer meant. This site models the bowl the way the counter works, carries the café's own vegan and gluten-free labels through to the whole bowl, only offers collection times inside opening hours (Tuesday to Saturday, 11am to 3pm), and turns the order into one clear WhatsApp message. It works on a phone at 360 px.

## 📋 What is real and what is sample

| Real, from Saladoux's Instagram and Google listing | Sample, until the café confirms it |
|---|---|
| Name, "Mediterranean Kitchen", 27 Paris Street, Exeter EX1 2JB | All prices |
| Open Tuesday to Saturday, 11am to 3pm; opened 10 November 2026 | Bank-holiday closures |
| That it takes pre-orders on WhatsApp (Instagram bio) | The tea and coffee list |
| Bowl sizes from the counter chalkboard: small 2, medium 3, large 5 salads | Lunch plans, which are a proposal |
| | Phone number and WhatsApp link (placeholders on purpose) |
| | The logo, a neutral bowl mark |
| Today's salads from a menu post, with the café's (vg) and (gf) labels | |
| Harissa roasted chicken thighs, sourdough pitta, tofu, teas and coffee | |
| Its sage colour (sampled from the logo), its sayings "We'll do the veg" and "Salads aren't just for summer" | |

All content lives in [`src/lib/cafe.js`](src/lib/cafe.js) and [`src/lib/hours.js`](src/lib/hours.js), with each value marked `CONFIRMED` or `SAMPLE`. The notice at the top of every page stays while `UNOFFICIAL` is true; set it to false, and swap in the real contact details, only if the café adopts the site. The site shows no reviews and names no reviewers. The logo is a neutral bowl mark rather than a copy of the café's; its own logo file can replace it.

## 🎯 Skills demonstrated

- **Modelling a real product in code:** a bowl is a size, a set of salads and extras, with rules (size limits) and derived values (price, labels) in tested plain JavaScript
- **Interactive SVG:** the bowl is drawn as a kraft takeaway bowl from the order, one wedge per salad in its own colour, with empty slots dashed and toppings scattered on top
- **Fitting an existing brand:** palette sampled from the café's logo colour, a handwritten font in the spirit of its lettering, and copy using its own sayings, without copying the logo itself
- **Time-aware UI:** opening status, collection days and times, and lunch-plan dates all worked out in Exeter time (GMT/BST), only on days the café opens
- **State management:** one order reducer shared through `useSyncExternalStore` and saved in `localStorage` with a fallback; filters kept in the address
- **Accessibility:** labelled controls, error summaries that link to fields, diets shown as text rather than colour alone, focus moved on navigation, axe checks on 10 pages in two colour schemes
- **Visual design system:** light and dark tokens for a cream and charcoal base with sage and kraft accents, ornaments drawn in SVG and CSS masks, a printed-menu layout with dotted leaders, all checked for contrast by axe
- **Animation with restraint:** twelve React Bits components adapted so they switch off under `prefers-reduced-motion` and never hide content

## ✨ Features

| Page | What it does |
|---|---|
| **Home** | Word-by-word headline (SplitText), a shimmer on the handwritten line (ShinyText), the bowl tilting with the pointer (TiltedCard) inside the café's sayings circling slowly (CircularText), magnetic buttons (Magnet), a ticker of the counter that speeds up with scrolling (ScrollVelocity), counters (CountUp), headings that come into focus (BlurText), cards that light up under the pointer (SpotlightCard), a quote whose words brighten as you scroll (ScrollReveal), sections that fade in (FadeContent) |
| **Menu** | Bowl sizes on a printed-menu layout, today's salads filtered by the café's (vg) and (gf) labels, proteins, sides, teas and coffee, and an allergy notice |
| **Build a bowl** | Three steps (size, salads, extras) with a live drawing, price and labels, a "Surprise me" button that respects the label filter, and a bottom bar on phones |
| **Lunch plans** | A proposal: three or five lunches a week for 2, 4 or 8 weeks on Tuesday to Saturday, longer-plan discounts, skipped weeks moved to the end, and every lunch date listed |
| **Pre-order** | Quantities, a collection day in the next week and a time every 15 minutes, name, phone and an allergies box. The result is a WhatsApp message to copy and send, with a button that opens Saladoux's WhatsApp |
| **Find us** | Hours with today highlighted, bank holidays, address and phone, sketch map, FAQ |
| **Everywhere** | Small sage sparks when you press a button (ClickSpark), light and dark themes, sticky header with a mobile menu, skip link, and a 404 page with an empty bowl |

## 🏛 Architecture

```mermaid
flowchart LR
    R[router.js<br/>hash routes + query] --> P[Pages]
    P --> C[Components<br/>Bowl · DietTags · Stepper]
    P --> B[React Bits<br/>SplitText · BlurText · ShinyText · ScrollReveal<br/>CircularText · TiltedCard · ClickSpark · CountUp<br/>FadeContent · SpotlightCard · ScrollVelocity · Magnet]
    P --> L[src/lib: plain JS, unit-tested]
    L --> D[cafe.js<br/>confirmed + sample content]
    L --> W[bowl.js<br/>rules, price, diets]
    L --> H[hours.js · slots.js<br/>Exeter time]
    L --> PL[plans.js<br/>prices + lunch dates]
    L --> O[basket.js reducer]
    O --> ST[store.js<br/>useSyncExternalStore + localStorage]
    C --> A[bowlArt.js<br/>wedges, speckles, toppings]
```

Design decisions and limitations are in [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

## 🚀 Quick start

```bash
git clone https://github.com/Atharv1414/daily-projects.git && cd daily-projects/saladoux-website
npm ci
npm run dev        # http://localhost:5173
```

Requires Node 22.12 or later.

## 🧪 Development

| Command | What it does |
|---|---|
| `npm run dev` | Development server with hot reload |
| `npm run build` | Production build to `dist/` |
| `npm run lint` | ESLint (with React hooks rules) and Stylelint |
| `npm test` | 52 Vitest unit and component tests |
| `npx playwright install chromium` then `npm run e2e` | 5 browser tests, each run on desktop Chrome and a Pixel 7 |

The browser tests fix the clock at a Friday lunchtime so opening hours and slots are the same on every run. They run axe on 10 pages in light and dark mode, check nothing scrolls sideways at 360 px, use the mobile menu, and complete a full pre-order: a large bowl, a coffee and a four-week plan, a reload in the middle, a missing collection day fixed from the error summary, and the WhatsApp message copied.

## 🚦 Before it could go live

1. Saladoux confirms or corrects everything marked `SAMPLE` in `src/lib/cafe.js` and `src/lib/hours.js`.
2. The counter list is kept up to date, ideally from the same source as the "today's salads" post.
3. If pre-orders outgrow WhatsApp, an ordering service or payment provider takes over, so slots and payment are handled on a server.
4. A full allergen list from the kitchen (the 14 UK allergens) is added for each dish.

## 📁 Project structure

```text
saladoux-website/
├── src/
│   ├── App.jsx              # routes, page titles, focus on navigation
│   ├── lib/
│   │   ├── cafe.js          # menu, sizes, plans: confirmed facts + sample content
│   │   ├── bowl.js          # bowl rules, price and diets
│   │   ├── bowlArt.js       # SVG geometry for the drawn bowl
│   │   ├── hours.js         # opening hours in Europe/London time
│   │   ├── slots.js         # collection days and times
│   │   ├── plans.js         # lunch-plan prices and dates
│   │   ├── basket.js        # order reducer, totals, checkout validation, WhatsApp message
│   │   ├── store.js · money.js · router.js
│   ├── components/          # Layout, Bowl, Logo, Ornament, DietTags, DietFilter, Stepper, AllergyNote
│   │   └── bits/            # React Bits components, adapted
│   ├── pages/               # 9 pages
│   └── styles/              # tokens (light + dark), base, components, layout, pages
├── tests/                   # Vitest: logic, pages and React Bits components
├── e2e/                     # Playwright + axe
├── docs/                    # screenshots, ARCHITECTURE.md
└── package.json · vite.config.js · playwright.config.js · LICENSE
```

## Credits

- `SplitText`, `BlurText`, `ShinyText`, `ScrollReveal`, `CircularText`, `TiltedCard`, `ClickSpark`, `CountUp`, `FadeContent`, `SpotlightCard`, `ScrollVelocity` and `Magnet` are adapted from [React Bits](https://github.com/DavidHDev/react-bits) by David Haz (MIT + Commons Clause). Each file says what changed.
- Fonts: Nothing You Could Do (close to Saladoux's handwriting), Cormorant Garamond and Jost, through Fontsource.
- Saladoux's name, address, phone, hours, salads and colours are the café's own. Nothing on this site sends an order or takes a payment.

## 📄 License

MIT for the code.
