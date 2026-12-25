# 🌿 Turnagain Maze

The website of a round yew maze whose **26 gates are moved every morning**. See any day's maze, walk it with the arrow keys, find out whether the old "hand on the hedge" trick works that day, and book the day that suits you, from *Gentle* to *Turnagain*.

Turnagain is not a real place. Nothing you type is sent anywhere.

![Front page: a green page with the headline "The hedges stay put. The gates don't.", a large round maze with red gates, and a strip of seven days below](docs/front-page.png)

| Finding your way by lantern light | Your walk against the shortest one |
|---|---|
| ![The maze in the dark theme, showing only the paths walked so far and a dotted hint](docs/walking-by-lantern.png) | ![A finished walk drawn in blue with the shortest way in yellow, and a table comparing them](docs/result.png) |

## 🏛 Architecture

```mermaid
flowchart LR
    DATE[A date] --> DAY[Which gates are shut]
    HEDGE[Hedges, planted once] --> DAY
    DAY --> SOLVE[Shortest way, right-hand rule,<br/>random walk]
    DAY --> WALK[Walk it in the browser]
    SOLVE --> SITE[Pages]
    WALK --> SITE
    CAL[Opening days, slots, prices] --> SITE
    SITE <--> URL[Address bar]
```

Decisions, trade-offs and limits: [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

**Role focus:** Front-End Engineer · **Stack:** React 19, JavaScript, SCSS, SVG, Vite, React Bits (CountUp), Vitest, Testing Library, Playwright + axe

## 🧩 The problem

A visitor attraction needs people to come back. A maze you have solved is a maze you have finished with, and a photo of the plan spoils it for everybody else. Moving the gates fixes that, but only if the website can show it: today is not yesterday, Sunday is harder than Wednesday, and *this* is the day for a four-year-old.

## ✨ Features

* **A real maze for every date.** No path is ever sealed off, midweek is gentle and Sundays are hard. Nothing is stored: the date itself decides.
* **Walk it.** Arrow keys, on-screen buttons or tapping. You see only where you have been, until you ask the keeper or look from above. Each move is also described in words.
* **Share a walk.** The whole route fits in the link and is checked against that day's hedges when it is opened.
* **Shut the gates yourself.** A slider shows how little most gates do, until one closes across the short way in.
* **Booking.** A calendar that shows how hard each day is, time slots, the cheapest mix of tickets worked out for you, helpful errors and a ticket with that day's maze on it.
* **Light and lantern themes,** from 360px wide, usable by keyboard, with motion switched off for people who ask for that.

## 🚀 Quick start

You need Node 22.12 or newer.

```bash
npm install
npm run dev
```

## 📊 Key insights

Worked out by the code for every day of 2026:

* The shortest way in runs from **23 steps to 97**. The middle Wednesday is 29 steps and the middle Sunday is 64.
* Keeping your right hand on the hedge **fails on 234 days out of 365**, because the mound's hedge is cut off from the outside one.
* On 27 December the shortest way is 70 steps. Somebody turning at random would need **7,907 on average**.
* Checking only the two sides of each gate, not the whole maze, cut the time to make a day from **12 ms to 0.7 ms**. A month in the calendar went from a visible pause to none.

## 🏗 Project structure

```text
src/maze/        Geometry, planting, daily gates, solvers, walking. Plain JavaScript.
src/visit/       Opening days in London time, slots, prices, booking checks
src/pages/       Home, Walk, Hedge, Visit, Book
src/components/  The plan, day strip, page shell, and bits/ from React Bits
src/styles/      Tokens for both themes, then one file per area
tests/, e2e/     Vitest and Playwright
```

## 🎯 Skills demonstrated

* **Interface built from the subject:** one drawing component serves the hero, thumbnails, the game, the booking summary and the ticket.
* **Algorithms in the browser:** maze generation, graph search, wall following and linear equations, all apart from React and tested alone.
* **Accessibility:** a visual game that is also described in words, focus moved to errors, zero axe violations on eight addresses in two themes.
* **State design:** shareable addresses, with bad values dropped.
* **Performance:** a slow step found by a test, measured and fixed.

## 🧪 Running tests

```bash
npm run lint
npm test
npm run e2e
```

86 unit and component tests, and 6 browser tests that each run on desktop and phone. One of them walks the whole maze with the arrow keys.

## 🙏 Credits

`CountUp` is adapted from [React Bits](https://github.com/DavidHDev/react-bits) (MIT + Commons Clause, © David Haz). The hero, with the object itself on show and a strip of variants beneath it, was inspired by product heroes in the [MotionSites](https://motionsites.ai) gallery and by the split heroes on [21st.dev](https://21st.dev). Both were written from scratch here. Fonts: Young Serif and Onest (SIL Open Font License).

## 📄 License

[MIT](LICENSE)
