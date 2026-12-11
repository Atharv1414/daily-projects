# 🎨 Fennick Paint Works: Colour Shop and Light Check

An online shop for an invented Cornish paint maker, built around the two questions people actually ask in a paint shop: **"what will this colour look like in my room?"** and **"how many tins do I need?"**. Every colour can be previewed in a drawn room whose light changes with the way the window faces, the time of day and the bulbs, using a small colour-science model (black-body light temperature, partial eye adaptation, light level). A calculator turns room measurements into litres and finds the **cheapest mix of tin sizes** by dynamic programming. There is a full basket and a demonstration checkout with UK delivery rules. Nothing is sent anywhere.

![Home page: a fan deck of colour cards beside the headline](docs/home-light.png)

| Colour page with the light check | Calculator (dark theme) |
|---|---|
| ![Pilot Cutter in a north-facing room in the evening, with the door contrast check](docs/colour-light.png) | ![The calculator recommending one 5 L and one 1 L tin](docs/calc-dark.png) |

## 🏛 Architecture

```mermaid
flowchart LR
    URL[Address bar<br/>hash route + query] --> R[router.js]
    R --> P[Pages: Home · Colours · Colour · Light check · Calculator · Basket · Checkout]
    P --> L1[colour.js<br/>LRV, contrast, light model]
    P --> L2[catalogue.js<br/>30 colours, finishes, prices]
    P --> L3[calculator.js<br/>areas, litres, tin DP]
    P --> L4[checkout.js<br/>postcodes, delivery, validation]
    P --> B[BasketProvider<br/>useReducer]
    B --> L5[basket.js<br/>reducer, totals]
    L5 <--> LS[(localStorage)]
    P --> C[Components: FanDeck · RoomPreview · TinStack · Chip · React Bits]
```

More detail, including the trade-offs, in [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

**Role focus:** Front-End Engineer · **Stack:** React 19, JavaScript (JSX), SCSS with design tokens, Vite, hand-drawn SVG, React Bits (CountUp, AnimatedContent) with `motion` and GSAP, Vitest + Testing Library, Playwright + axe

## 🧩 The problem

Buying paint online goes wrong in two predictable ways. People pick a colour from a screen and find it looks completely different on their wall, because a north-facing room has cool sky light, a south-facing room has warm sun and the evening is lit by bulbs. And they buy the wrong amount: either too little, or a second 5 litre tin when a 1 litre tin would have done.

Fennick Paint Works (fictional) wanted a small shop that answers both before you pay, works well on a phone, and stays usable for people with sight loss (who need enough contrast between a door and its wall).

## ✨ Features

- **Fan-deck hero.** Thirteen colour cards drawn in SVG, pivoting on a brass rivet. Pointing at or tabbing to a card lifts it and names it; every card links to its colour.
- **Colour card** with 30 colours across 8 families: filter by family and by lightness (LRV band), sort, search the descriptions. Filters live in the address bar, so a filtered list can be shared or bookmarked. Clear empty state.
- **Colour pages** with LRV, story, finishes and pack sizes priced in pounds, a tester pot, quantity, and an "added" message announced to screen readers.
- **Light check (the signature feature).** A one-point-perspective room drawn in SVG: three walls in the paint, ceiling, floorboards, a door and skirting in a chosen trim colour, a window whose sky follows the light, and a lamp in the evening. Choose which way the window faces (north, east, south, west), the time of day and warm or cool bulbs. Every surface passes through the same light model:
  - colour temperature per aspect and time (for example north light about 7,500 K, evening warm bulbs 2,700 K);
  - black-body RGB from the kelvin value (Tanner Helland's fit), normalised so 6,500 K is neutral;
  - multiplication in **linear** light, then only **partial chromatic adaptation** (the eye cancels most, not all, of a colour cast) and a light level per scene.
- **Door contrast check (BS 8300).** UK accessibility guidance asks for at least 30 LRV points between adjacent surfaces. The colour page checks wall against trim and says plainly when the pair is too close; suggested pairings all pass.
- **Side-by-side light check page:** up to three colours, each shown in 4 aspects × 3 times of day, kept in the address bar (`#/light?c=fog-bell,thrift,deep-water`).
- **Paint calculator:** wall area minus doors (a standard 762 × 1981 mm door) and windows, optional ceiling, coats by surface (repaint, big colour change, new plaster with a heavier mist coat), 10% for losses. Then the **cheapest combination of tin sizes** by dynamic programming over quarter-litre units, compared with "just buy the biggest tins". One click adds the whole combination to the basket. Bad measurements get an error summary with links to the fields.
- **Basket** in `localStorage` that re-prices every line from the price list on load (a tampered price is ignored), quantity steppers capped at 20, a free-delivery progress bar.
- **Demo checkout:** UK postcode normalisation, courier surcharge for the Highlands and Islands, Northern Ireland and the Isles of Scilly, refusal for the Channel Islands and Isle of Man, letterbox post for tester-only baskets, free standard delivery from £60, next-working-day arrival computed in **UK time** (2pm cut-off, weekends skipped), VAT shown inside the total, an error summary that takes focus, and a confirmation with an order reference. Nothing is charged or sent.
- **Accessible and responsive:** works from 360 px, keyboard operable (including the fan deck), visible focus, skip link, focus moved to the page on navigation, reduced motion respected, light and dark themes, axe-clean on every page in both.

## 🚀 Quick start

```bash
cd fennick-paint-shop
npm ci
npm run dev          # http://localhost:5173
npm test             # 50 unit and component tests
npm run build
PW_CHANNEL=chrome npm run e2e   # Playwright + axe, desktop and phone (uses installed Chrome locally)
```

## 📟 Example output

Real results from the code (unit tests and the running site):

| Question | Answer |
|---|---|
| Room 4.2 × 3.6 m, 2.4 m high, one door, one 1.2 × 1.2 m window, repaint in Chalk Matt | 34.49 m² of wall after taking off 2.95 m² of openings → **5.84 litres** (2 coats + 10%) |
| Cheapest tins for 5.84 L of Chalk Matt (1 L £24, 2.5 L £46, 5 L £82) | **1 × 5 L + 1 × 1 L = £106.00**, 160 ml spare |
| "Only the biggest tins" for the same room | 2 × 5 L = £164.00, 4.16 L spare (the mix saves **£58.00**) |
| Fog Bell (#D3D6D4) at midday, north-facing room | appears as **#B0B4B8** (cooler and darker) |
| Fog Bell at midday, south-facing room | appears as **#D8D4CE** (warmer) |
| Fog Bell walls with Net Loft White woodwork | 21.2 LRV points apart: flagged as too close for BS 8300 |
| Next-day order placed Friday 11 December 2026, 3pm | arrives Tuesday 15 December |

The tin optimiser is checked against brute force for every finish and 20 quantities from 0.3 to 13.6 litres.

## 🏗 Project structure

```text
fennick-paint-shop/
├── index.html
├── src/
│   ├── App.jsx                 # routes, document titles, focus management
│   ├── lib/                    # pure logic, all unit-tested
│   │   ├── colour.js           # sRGB/linear, LRV, WCAG contrast, BS 8300 check, kelvin → RGB, light model
│   │   ├── catalogue.js        # 30 colours, 4 finishes, prices, filters, sorting
│   │   ├── calculator.js       # areas, litres, cheapest-tins DP, baseline
│   │   ├── basket.js           # reducer, totals, safe localStorage
│   │   ├── checkout.js         # postcodes, remote areas, delivery, UK-time arrival, validation
│   │   └── router.js           # hash routes with query state
│   ├── components/             # FanDeck, RoomPreview, TinStack, Chip, Layout, Basket context
│   │   └── bits/               # CountUp and AnimatedContent adapted from React Bits
│   ├── pages/                  # Home, Colours, Colour, LightCheck, Calculator, Basket, Checkout, NotFound
│   └── styles/                 # _tokens, _base, _layout, _components, _pages
├── tests/                      # Vitest: lib.test.js, pages.test.jsx
├── e2e/site.spec.js            # Playwright + axe
└── docs/                       # screenshots, ARCHITECTURE.md
```

## 🎯 Skills demonstrated

- **Product thinking on the front end:** the interface is built around the customer's two real doubts (colour in their light, quantity to buy), not around a product grid.
- **Applied maths in the browser:** colour science in linear light, an LRV/contrast model tied to a real accessibility standard, and a dynamic-programming optimiser with a brute-force check.
- **React architecture:** pure logic in `lib/` with no React, a reducer-based basket in context, shareable state in the URL, focus management on route changes, no UI kit.
- **Accessibility as a feature:** keyboard-operable SVG, error summaries that take focus, labels and live regions, reduced motion, colour contrast handled deliberately (names printed on the card because two mid tones fail 4.5:1 with both dark and white text), axe on every page in two themes.
- **Design from the subject:** cool paper, harbour-navy ink and one cobalt accent so the paint is the only loud thing; Bricolage Grotesque for display and Public Sans for text; paint chips and a fan deck instead of identical rounded cards.
- **Testing at three levels:** 50 Vitest unit and component tests and 10 Playwright runs (accessibility in light and dark, the full purchase on desktop and phone, URL state, keyboard use of the fan deck).

## 🧪 Running tests

```bash
npm run lint                     # ESLint + Stylelint
npm test                         # Vitest
npm run build
PW_CHANNEL=chrome npm run e2e    # Playwright; CI installs its own Chromium
```

## 🙏 Credits

CountUp and AnimatedContent are adapted from [React Bits](https://github.com/DavidHDev/react-bits) (MIT + Commons Clause, © David Haz). The split hero and the bento grid of feature tiles were inspired by 21st.dev community hero and feature components, rewritten in this project's own SCSS. Fonts: Bricolage Grotesque and Public Sans via Fontsource. Black-body colour approximation after Tanner Helland.

## 📄 License

MIT. See [LICENSE](LICENSE). Fennick Paint Works and Porthfennick are invented; no real company or product is depicted.
