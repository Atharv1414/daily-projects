# 🧗 Tallowmill Climbing Centre

A website for a fictional bouldering centre in a Victorian candle mill. Visitors can browse every problem on the wall on an interactive SVG wall map. Choosing a problem lights up its holds in climbing order, with S and T tape marks for the start and top. Climbers can log what they climb and get a grade pyramid, book a two-hour session with live prices and induction rules, and check prices, hours and how busy it usually gets. It is written in React and SCSS with no UI kit, and works in light and dark, from a 360px phone to a desktop. Every page is tested with axe.

![Home page in light mode: headline, side view of the four wall angles with holds, and the stat strip](docs/home-light.png)

| The wall, dark mode, with one problem chosen | Booking on a phone, dark mode |
|---|---|
| ![Wall map with a purple problem's holds numbered from S to T](docs/wall-dark.png) | ![Booking form on a phone with day buttons](docs/book-phone-dark.png) |

## 🏛 Architecture

```mermaid
flowchart LR
    URL["Address bar<br/>#/wall?circuit=blue&problem=CV-08"] --> Router[router.js<br/>hash routes + query]
    Router --> Pages
    subgraph Pages
        Home
        Wall
        Logbook
        Book
        Visit
    end
    Wall --> WallMap[WallMap.jsx<br/>SVG wall, holds, beta line]
    Home --> Profile[WallProfile.jsx<br/>side view by real angle]
    Logbook --> Pyramid[GradePyramid.jsx]
    subgraph lib["Pure logic (unit tested)"]
        wall[wall.js<br/>seeded problems + holds, filters]
        logbook[logbook.js<br/>ticks, best result, pyramid, CSV]
        booking[booking.js<br/>UK-time sessions, prices in pence, validation]
    end
    Wall --> wall
    Wall --> logbook
    Logbook --> logbook
    Book --> booking
    Visit --> booking
    logbook <--> LS[(localStorage<br/>this device only)]
```

More detail, decisions and trade-offs: [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

**Role focus:** Front-End Engineer · **Stack:** React 19, JavaScript, SCSS (tokens + layers), hand-drawn SVG, GSAP (one React Bits reveal), Vite, Vitest + Testing Library, Playwright + axe

## 🧩 The problem

Climbing-wall websites usually show a price list and a booking widget. What climbers actually want to know is what is on the wall right now. Which problems are new since the last reset? Where is that purple everyone is talking about, and how do you start it? Newcomers need to know whether they can just turn up. This site answers those questions for a made-up centre, Tallowmill. The memorable idea: the wall map draws each problem's holds where they really are. Picking a problem dims everything else, numbers the moves and taps a marching "beta line" between the holds, just as a friend would point it out from the mats.

## ✨ Features

- **Wall map:** 51 problems on four sections (slab 80°, wave 100°, prow 115°, cave 135°), drawn on plywood panels with the T-nut bolt grid. The steeper the section, the darker its panel. Choosing a problem dims the others, numbers its holds, tapes S and T, and draws the line between them. The line's animation stops under reduced motion.
- **Filters that live in the address:** circuit chips with counts, section, style, search (name, setter or id such as `SL-03`), and "new this week". Every combination is a shareable link. Unknown values in a link are ignored rather than emptying the page.
- **Logbook:** flash, send or project, at most one tick per problem per day, kept in `localStorage` only. It produces a grade pyramid (an SVG with a text caption for screen readers), counts by circuit and the hardest send. History can be downloaded as CSV, and clearing it needs a confirmation step. Corrupt or full storage is handled safely.
- **Booking:** the next seven open days in UK time (Christmas and Boxing Day skipped), two-hour sessions with places left and a fill meter, and peak or off-peak prices. Prices are kept in pence so they never drift. First-timers can only book sessions with an induction, and under-16s need an adult. Errors appear in a summary that takes focus, each linking to its field. The confirmation gives a booking reference derived from the booking, so nothing needs storing and nothing is sent.
- **Visit:** a price table, membership cards, a typical-busyness chart by hour for any of the next seven days, opening hours, and a live "open now" status in the header based on UK time.
- **Accessibility:** a skip link, focus moves to the page on navigation, visible focus everywhere (including the custom chips and slot cards), the wall map has a text alternative that changes with the selection, the sideways-scrolling map region can take focus, and axe passes on every page in light and dark.
- **Light and dark:** the palette comes from the subject (chalk white, birch plywood, painted steel, and the hold colours), with Anybody (expanded) for headings and Karla for text.

## 🚀 Quick start

```bash
cd tallowmill-bouldering
npm ci
npm run dev        # http://localhost:5173
```

## 📟 Example output

Real numbers from the test and build runs:

- `npm test`: **37 tests passed** in 4 files (wall data and filters, logbook, booking rules, page behaviour).
- `PW_CHANNEL=chrome npm run e2e`: **8 passed** on desktop and phone (Pixel 7). That is axe on 7 page states in light and dark with no sideways scrolling, plus two end-to-end journeys: find a problem, log it and see it in the logbook; and fail validation, fix it and book a session.
- `npm run build`: JS 377 kB (128 kB gzipped, about half of it GSAP and React), CSS 20 kB (5 kB gzipped).
- Prices from the booking rules, also checked in a test: two adults, one under-16, three pairs of shoes and one induction on a weekday 18:00 session come to **£53.00**.

## 🏗 Project structure

```text
tallowmill-bouldering/
├── src/
│   ├── lib/          wall.js (seeded problems, filters), logbook.js, booking.js, router.js
│   ├── components/   Layout, WallMap, WallProfile, GradePyramid, bits/ (React Bits adaptations)
│   ├── pages/        Home, Wall, Logbook, Book, Visit, NotFound
│   └── styles/       _tokens, _base, _layout, _components, _pages
├── tests/            Vitest + Testing Library (37 tests)
├── e2e/              Playwright + axe, desktop and phone
└── docs/             screenshots, ARCHITECTURE.md
```

## 🎯 Skills demonstrated

- **A real site, not a component demo:** five pages with an original concept and copy written for the subject, a memorable interactive centrepiece, and empty, error and success states.
- **Data visualisation in hand-written SVG:** the wall map, the angle profile drawn from real trigonometry, the grade pyramid and the busyness chart, each with a text alternative.
- **State design:** filters and selection in the URL so they can be shared, personal data on the device only, and money in integer pence. Booking rules are pure functions tested on their own (10 parametrised failure cases).
- **Accessibility as a test, not a hope:** axe in CI on every page in both themes on desktop and phone, focus management, an error summary pattern and keyboard-operable custom controls.
- **Time zones done properly:** "today", "open now" and the bookable days use `Europe/London`, so a visitor abroad sees the centre's day. That includes the BST midnight edge, which is tested.

## 🧪 Running tests

```bash
npm run lint                     # ESLint + Stylelint
npm test                         # Vitest
PW_CHANNEL=chrome npm run e2e    # Playwright + axe (uses installed Chrome; CI installs its own)
SHOTS=1 PW_CHANNEL=chrome npx playwright test -g screenshots   # refresh docs/ screenshots
```

## 🙏 Credits

- `SpotlightCard` and `FadeContent` are adapted from [React Bits](https://github.com/DavidHDev/react-bits) (MIT + Commons Clause, © David Haz). They were trimmed and restyled with the site's tokens, and both respect reduced motion.
- The hero on a visible bolt grid, the pill-shaped navigation with a filled current item, and the filter-chip row above the list were inspired by community component titles on [21st.dev](https://21st.dev) and the category chips on [MotionSites](https://motionsites.ai). They are written from scratch in this project's SCSS.
- Fonts: Anybody and Karla via Fontsource.

## 📄 License

MIT. Tallowmill Climbing Centre and Ashby Fold are invented. Nothing typed into the site is sent anywhere.
