# 🚦 Ashlode Junction Signal Box

A website for a volunteer-run 1891 railway signal box where **the front page is the signal box**. There are fourteen levers and a live track diagram. Offer yourself a train, set the road and let it through. If a move is not safe the lever will not budge, and the page says exactly which other levers are in the way.

![The front page: a yellow page with a track diagram, a train on the level crossing and a row of coloured levers](docs/home.png)

| After dark | On a phone |
|---|---|
| ![The same page in its dark theme, with a stone train crossing the junction](docs/lamplight.png) | ![The page at phone width, with the levers in two rows of seven](docs/phone.png) |

Ashlode is made up. The rules of the frame are not: they follow British signalling practice.

## 🏛 Architecture

```mermaid
flowchart LR
    T[levers.js<br/>one table of needs] --> L[locking.js<br/>what may move, why not, shortest plan]
    G[line.js<br/>track, signals, what trains hold] --> R[trains.js<br/>pure tick of the clock]
    L --> R
    R --> H[useBox<br/>animation frame, levers]
    H --> B[Bench: diagram + frame]
    B --> P1[Home, state in the address] & P2[Shift, timetable and score]
    T --> P3[Locking table page]
```

Design decisions, trade-offs and limitations are in [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

**Role focus:** Front-End Engineer · **Stack:** React 19, JavaScript, SCSS, SVG, Web Audio, Vite, Vitest, Playwright + axe

## 🧩 The problem

A small heritage railway wants people to book a turn on its levers. "Interlocking" is the interesting part, and it is almost impossible to explain in a paragraph. It is obvious within ten seconds if you try to pull the wrong lever. So the site lets you.

## ✨ Features

* **A real interlocking.** Of the 16,384 ways fourteen levers can stand, 432 are safe. The frame can reach all of those and nothing else.
* **It explains itself.** "Lever 2 will not move. First pull 5 (Lock on points 6) and 14 (Crossing gates)."
* **Trains that behave.** They slow for a caution signal, stop at danger, hold the points and gates while they are on them, and put signals back to danger as they pass.
* **"Show me which lever is next"** finds the shortest safe sequence from wherever the levers stand now.
* **A morning shift:** six trains, a wall clock, a pause button, and a report on how long trains were kept waiting.
* **Bell codes.** Tap the bell and it reads your rhythm back, or let it ring one for you to guess.
* **Links that remember.** `/?frame=3-5-6-14` opens the frame set for the quarry. A link to an unsafe position is refused.
* **Booking form** with places left, errors you can jump to, and a ground-level option.
* **For everyone:** arrow keys walk along the frame, every refusal is announced, reduced motion moves trains in steps, and there are light and dark themes and a layout that works from 360px.

## 🚀 Quick start

```bash
cd ashlode-signal-box
npm ci
npm run dev
```

## 📟 Example output

The planner, asked for the road off the quarry branch with every lever back, gives seven moves:

```text
6 junction points → 5 lock → 7 crossover → 8 lock → 9 branch home → 14 gates → 11 up starter
```

The safety test plays 40 games of 6,000 steps each, with a signalman who is partly sensible and partly random. That is about 6½ hours of traffic and over 400 trains. No two trains touch, no points move under a train, and no train meets an open gate. While the site was being built this test found a real fault: a second train could run into one already standing at a signal. The fix was the one real railways use, which is not to accept a train until the one ahead is wholly past the first signal.

## 🏗 Project structure

```text
src/box/         levers, locking, line, trains, shift, bells: no React, all pure functions
src/visit/       opening days, places left, form checks
src/components/  diagram, frame, bench, page shell, bits/ (CountUp)
src/pages/       home, shift, locking, bells, visit
src/styles/      tokens, base, shell, bench, pages
tests/  e2e/     unit and browser tests
```

## 🎯 Skills demonstrated

* Turning a hard idea into an interface people understand by touching it
* Keeping a simulation out of React, so it can be proved right and tested quickly
* Accessible custom controls: real buttons, roving arrow keys, live messages, focus management
* Hand-drawn responsive SVG, and SCSS with design tokens for two themes
* State in the address, with untrusted links checked before use

## 🧪 Running tests

```bash
npm run lint
npm test          # 72 unit and component tests
npm run build
npm run e2e       # 14 browser runs: every page through axe in light and dark, desktop and phone
```

## 🙏 Credits

`CountUp` is adapted from [React Bits](https://github.com/DavidHDev/react-bits) (MIT + Commons Clause, © David Haz). Opening on the working product, with one flat strong colour behind it, was prompted by landing pages on [21st.dev](https://21st.dev) and heroes on [MotionSites](https://motionsites.ai); no code or design was copied. Fonts: League Gothic and Cabin (SIL Open Font License).

## 📄 License

MIT
