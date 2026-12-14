# 🔭 Ferncliffe Moor Observatory

A website for a fictional volunteer-run observatory on a Pennine moor. Its centrepiece is a **live planisphere**: the sky over the moor for any evening and time, worked out in the browser from orbital mechanics (sidereal time, the Sun, the Moon's phase, five planets and 80 bright stars), drawn in SVG and described in text for screen readers. Around it is a real site: public-evening booking where **the Moon picks the theme of each night**, a school-visit enquiry with a price quote, three interactive guides, and a **red-light mode** that turns the whole site red so it can be used at the telescope without losing night vision.

![Home page in light mode, with tonight's sky drawn as a planisphere inside a brass compass ring](docs/home-light.jpg)

| Sky page, dark mode | Visit page, red-light mode on a phone |
|---|---|
| ![The sky page in dark mode for 8 January 2027 at 22:00, with controls and a list of what is up](docs/sky-dark.jpg) | ![The visit page in red-light mode on a phone, listing public evenings with moon phases](docs/visit-red-phone.jpg) |

## 🏛 Architecture

```mermaid
flowchart LR
    URL["Address bar<br/>#/sky?date=…&t=…"] <--> R[Hash router<br/>useSyncExternalStore]
    R --> P[Pages: Home, Sky, Visit, Book, Schools, Learn]
    P --> SKY[lib/sky.js<br/>snapshot: alt/az of everything]
    SKY --> ASTRO[lib/astro.js<br/>GMST, Sun, Moon, Kepler planets,<br/>twilight by bisection]
    SKY --> CAT[lib/catalogue.js<br/>80 stars, 15 figures, 8 deep-sky]
    P --> SES[lib/sessions.js<br/>Fri/Sat evenings, dusk start,<br/>Moon-chosen theme]
    SES --> ASTRO
    P --> TIX[lib/tickets.js<br/>cheapest family mix, party rules]
    P --> BK[(localStorage<br/>demo bookings, theme)]
    P --> CH[SkyChart.jsx<br/>stereographic SVG + text description]
```

More detail, including the design decisions, is in [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

**Role focus:** Front-End Engineer · **Stack:** React 19, JavaScript (JSX), SCSS (design tokens, three themes), SVG, Vite, Vitest + Testing Library, Playwright + axe-core, React Bits (CountUp, FadeContent), motion

## 🧩 The problem

Small observatories run public evenings, but every visitor asks the same things: *what will I see that night, is it worth coming if the Moon is out, and can I bring the children?* The answers depend on the date. Sunset time, darkness, the Moon's phase and which planets are up all change from night to night, and most sites answer with a static FAQ. This site works the answers out for each evening and builds the visiting experience around them.

## ✨ Features

* **Planisphere for any evening** (`#/sky?date=2027-01-08&t=600`):
  * a zenith-centred stereographic projection with constellation figures, deep-sky targets and planets;
  * the Moon drawn at its true phase;
  * a disc tint for day, civil, nautical and astronomical twilight;
  * labels that avoid each other;
  * a time slider, a "Play the night" animation (removed under reduced motion), and shareable state in the address.
* **Text alternative:** every chart has a generated `<desc>` ("Dark sky. You can see Jupiter in the E, …"), and a "What's up" table gives the direction and height above the horizon, brightest first.
* **Evenings that follow the sky:** sessions run on Fridays and Saturdays, starting at the end of nautical twilight (no earlier than 18:30 and no later than 22:00). The theme comes from the Moon: a **deep-sky night** when it is down or thin, a **Moon and planets night** when it is bright and up, and **twilight and planets** in midsummer. The site is closed over Christmas and New Year.
* **Booking flow** (demo) with GOV.UK-style error summaries:
  * the cheapest ticket mix is worked out, so a family ticket is used only when it saves money;
  * party rules: children must come with an adult, at most four children per adult, groups of 8 or fewer, and no more people than places left;
  * a three-step stepper, a confirmation reference without look-alike characters, and bookings kept in `localStorage` that reduce the places shown and can be cancelled.
* **Schools:** three curriculum-linked workshops and an enquiry form with a live quote (£6 a pupil, £120 minimum, one adult free per six pupils).
* **Learn:** a moon-phase orbit demo, a step-through Pole Star finder drawn from the star catalogue, and a Bortle-scale slider that shows how many stars you lose to light pollution.
* **Three themes plus auto:** light (a printed star chart), dark (after sunset) and **red light**, which turns every token red to protect night vision. The theme is remembered.
* **UK time throughout:** BST and GMT are handled with `Intl` (`Europe/London`), including evenings that run past midnight into the next day.

## 🚀 Quick start

```bash
npm ci
npm run dev        # http://localhost:5173
npm run build && npx vite preview
```

## 📟 Example output

The ticket logic and the sky model (`npm test`) give:

```text
bestPrice({ adult: 2, child: 2 })                -> £24, 1 family ticket, saves £4
bestPrice({ adult: 2, child: 1 })                -> £23, no family ticket (it would cost more)
publicSessions('2026-12-14', 3)                  -> 18 Dec, 19 Dec, 2 Jan   (25-26 Dec closed)
sessionOn('2027-01-08').theme                    -> 'deep'  (Moon 1% lit)
sessionOn('2027-01-22').theme                    -> 'moon'  (Moon 100% lit and up)
sessionOn('2027-06-18') doors                    -> 22:00 BST, theme 'light' (never astronomically dark)
night(14 Dec 2026): sunset 15:46, 12.1 h of true darkness; 21 June 2026: 0 h
```

These are checked against known values: the June-solstice Sun at +23.4°, the new Moon of 9 December 2026 and the full Moon of 24 December 2026, Polaris staying within 1° of our latitude all night, and Venus never more than 47° from the Sun over 600 days.

## 🏗 Project structure

```text
ferncliffe-observatory/
├── src/
│   ├── lib/          astro.js, catalogue.js, sky.js, time.js, sessions.js, tickets.js, bookings.js, router.js, now.js
│   ├── components/   SkyChart.jsx, MoonGlyph.jsx, Layout.jsx, bits/CountUp.jsx, bits/FadeContent.jsx
│   ├── pages/        Home, Sky, Visit, Book, Schools, Learn (+ articles), NotFound
│   └── styles/       _tokens (light/dark/red), _base, _layout, _components, _pages
├── tests/            lib.test.js (28), pages.test.jsx (13)
├── e2e/site.spec.js  axe on 12 pages × light/dark/red, booking journey, keyboard sky chart; desktop + phone
└── docs/             ARCHITECTURE.md, screenshots
```

## 🎯 Skills demonstrated

* **Data visualisation from first principles:** coordinate transforms, a stereographic projection, label collision avoidance and SVG phase geometry, with no charting or astronomy library.
* **Accessible interactive graphics:** an SVG with a live text description, a table alternative, a keyboard-operable range slider with `aria-valuetext`, and axe-clean in three colour schemes on desktop and phone.
* **Product thinking:** the sky decides the session times and themes, and the copy answers the questions visitors actually ask.
* **Forms done properly:** a multi-step flow, an error summary that moves focus and links to each field, inline errors, autocomplete hints, and the state kept in the address.
* **Design systems in SCSS:** three complete token sets (including a functional red-light mode), BEM components, fluid type, and no UI kit.
* **Testing at every level:** pure-function tests against astronomical facts, Testing Library journeys with an injected clock, and Playwright with axe.

## 🧪 Running tests

```bash
npm run lint
npm test                              # 41 unit and page tests
PW_CHANNEL=chrome npm run e2e         # 10 Playwright tests (desktop + phone)
```

## Credits

CountUp and FadeContent are adapted from [React Bits](https://github.com/DavidHDev/react-bits) (MIT + Commons Clause, © David Haz). The hero layout, a disc inside a ring with ticks, is inspired by "Halo Ring" and "Orbit" hero components on [21st.dev](https://21st.dev), rewritten in this project's own SCSS. The planet elements are from E. M. Standish's "Keplerian Elements for Approximate Positions of the Major Planets" (JPL). Ferncliffe Moor Observatory is fictional, and nothing on the site is sent anywhere.

## 📄 License

MIT. See [LICENSE](LICENSE).
