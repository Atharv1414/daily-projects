# 📻 Wharrowdale Radio 97.1

A website for an invented community radio station in an invented Pennine valley. Its centrepiece is **the dial**: the whole week's schedule printed on a glass scale that slides behind a fixed red needle, like an old wireless. Drag it, click it or use the keyboard, and the "on air" card shows what's on at that hour; the position goes into the address so you can send someone "it's on at this time". Around it: a schedule shown as a 24-hour clock face or a week grid with genre filters, show pages with playlists, a "My week" list that exports a real calendar file, a page that works out the station's licence promises from the schedule itself, and a volunteer form.

![Home page: the headline "Run by the people you hear on it", the card for Basement Tapes, and the dial with the needle on Thursday 19:30](docs/home.jpg)

![Schedule in dark mode: a 24-hour clock face of Saturday's programmes beside the day's list](docs/schedule-dark.jpg)

<img src="docs/show-phone.jpg" alt="The Folk Roots show page on a phone" width="300">

## 🏛 Architecture

```mermaid
flowchart LR
    Data[Show data] --> Week[buildWeek<br/>minutes of the week] --> Pages
    Clock[UK station clock<br/>Intl, Europe/London] --> Pages
    URL[Address bar<br/>tune · day · view · genre · q] <--> Router[Small History API router] --> Pages
    Pages[Listen · Schedule · Shows · My week · Promises · Get involved] --> Store[(localStorage)]
    Pages --> ICS[.ics calendar file]
```

More detail and the trade-offs are in [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

**Role focus:** Front-End Engineer · **Stack:** React 19, JavaScript (JSX), SCSS with design tokens (light and dark), hand-drawn SVG, Vite, Vitest + Testing Library, Playwright + axe, ESLint, Stylelint

## 🧩 The problem

Community radio station sites are usually a list of show names and a PDF schedule. Listeners actually want to know three things: what's on now, when is the show I like, and how do I get involved. This site answers each one directly, and makes the schedule something you can play with.

## ✨ Features

- **The dial.** A slider for screen readers ("Tuesday 21:30, Jazz at the Co-op"), arrows for 15 minutes, Page Up/Down for an hour, Home/End for a day; pointer drag and click; wraps from Sunday night into Monday; respects reduced motion.
- **On UK time, wherever you are.** The station clock uses `Europe/London`, including British Summer Time.
- **Schedule two ways.** One day as a 24-hour clock face plus a list (the show on now is marked), or the whole week as a time-scaled grid. Genre filters, day and view are all in the address.
- **Shows.** Search by name, presenter or genre, with an empty state that offers a way out. Show pages list when it's on ("Monday to Friday, 06:00–09:00"), talk and local-music shares, playlists, and a link that tunes the dial to it.
- **My week.** Save shows (kept in this browser only), then download an iCalendar file with weekly repeating events in UK time.
- **Our promises.** Speech on weekday daytimes, music by valley artists and live hours, computed from the schedule and checked against the (fictional) licence targets.
- **Volunteer form** with an error summary that takes focus, inline messages, UK postcode and phone checks, and an age rule that points under-16s to the youth show.
- Works from 360px, keyboard operable, visible focus, light and dark designs, and a footer that says the station isn't real and nothing is sent.

## 🚀 Quick start

```bash
cd wharrowdale-radio
npm ci
npm run dev        # http://localhost:5173
```

## 📟 Example output

Real results from this repository's checks:

```text
$ npm test
 Test Files  2 passed (2)
      Tests  40 passed (40)

$ PW_CHANNEL=chrome npm run e2e
  2 skipped
  12 passed (20.8s)
```

The schedule test proves the week has no dead air and no overlaps (the broadcasts add up to exactly 10,080 minutes), and the promises page reports 41% speech on weekday daytimes, 30% music from valley artists and 124 live hours against targets of 30%, 25% and 120.

## 🏗 Project structure

```text
wharrowdale-radio/
├── src/
│   ├── data/        shows.js (28 programmes, genres, licence targets), station.js
│   ├── lib/         time.js, schedule.js, ics.js, volunteer.js, router.jsx, hooks.js
│   ├── components/  Layout, TuningScale, OnAir, DayWheel, SaveButton
│   ├── pages/       Home, Schedule, Shows + show page, My week, Promises, Get involved
│   └── styles/      _tokens, _base, _layout, _home, _schedule, _pages
├── tests/           Vitest: schedule maths, UK time, calendar format, form rules, page behaviour
├── e2e/             Playwright: axe on every page in light and dark, desktop and phone, main journeys
├── scripts/         screenshots.mjs
└── docs/            ARCHITECTURE.md, screenshots
```

## 🎯 Skills demonstrated

- **A custom interactive control done accessibly:** ARIA slider semantics, spoken values, keyboard and pointer input, reduced motion.
- **State design:** shareable state in the URL, persistent state in storage, derived figures computed rather than stored.
- **Time zones and standards:** `Intl` for UK time with BST, RFC 5545 calendar output with escaping and line folding.
- **Design system in SCSS:** tokens, a light and a dark theme, a colour language (music, talk, overnight) used consistently across SVG, lists and cards, two type faces, no UI kit.
- **Forms people can finish:** error summary pattern, helpful messages, sensible UK validation.
- **Testing at three levels:** pure functions, rendered pages with Testing Library, and real browsers with Playwright and axe.

## 🧪 Running tests

```bash
npm run lint
npm test
npm run build
PW_CHANNEL=chrome npm run e2e
```

## 📄 License

MIT. See [LICENSE](LICENSE). Wharrowdale Radio, its presenters, bands and tracks are fiction.
