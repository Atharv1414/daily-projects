# 🥌 Balmerrick Curling Club

A website for a small Scottish curling club where **the front page is the last stone of the game**. Hold the broom, pick the weight, let go and sweep. The stone bends, slows and hits things the way a real one does. Get stuck and the skip will show you all 598 throws at once and call the one you are most likely to make.

![The front page: a stone has just stopped inside the yellow one, and the page says Made it](docs/home.png)

| Ask the skip | On a phone |
|---|---|
| ![The skip's call, 76 in 100, beside a map of every shot coloured by result](docs/skip.png) | ![The Round the corner problem at phone width](docs/phone.png) |

Balmerrick is made up. The sheet, the rules and the scoreboard are not.

## 🏛 Architecture

```mermaid
flowchart LR
    ST[stones.js<br/>friction, bend, collisions, scoring] --> SK[skip.js<br/>shot map, chances, the call]
    ST --> UT[useThrow<br/>animation frame, live sweeping]
    SI[situations.js] --> SK
    SF[surface.js<br/>how ice wears] --> ICE[The ice]
    SH[shot.js<br/>shot in the address] --> B
    UT --> B[Bench: ice + controls]
    B --> H[Home] & P[Last stone]
    SK --> P
    L[league.js<br/>table, last stone, club scoreboard] --> LG[League]
    SE[sessions.js] --> T[Come and try]
```

Design decisions, trade-offs and limitations are in [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

**Role focus:** Front-End Engineer · **Stack:** React 19, JavaScript, SCSS, SVG, Vite, React Bits (CountUp), Vitest, Playwright + axe

## 🧩 The problem

Curling clubs need new members, and people see the sport once every four years. They enjoy it, then wonder why anyone shouts at a stone. Text does not explain that. Missing a shot, sweeping the next one and seeing it creep two metres further does, and the button to book a place on real ice is right underneath.

## ✨ Features

* **Real behaviour.** A stone that stops in the middle takes 14 seconds between the hog lines and bends more than a metre. It bends most as it slows. Sweeping carries it two to three metres further and straightens it.
* **Six problems**, from a simple draw to a double take-out. Yours are ticked off and remembered on your device.
* **Ask the skip.** It throws 1,196 shots, draws the result of each as a map, and calls the one that still works when it is thrown slightly wrong. About a third of a second of work on a laptop.
* **Sweep while it moves**, or plan the sweeping first.
* **Every shot is a link.** `/play?s=the-double&broom=-0.4&speed=3.15&turn=in&sweep=0` is a made double.
* **The ice page:** the same perfect throw at any hour of the day. After seven hours it stops 4.2 m short.
* **A proper club scoreboard,** the kind that confuses visitors, with a line on how to read it. The league table works out steals and how well each team uses the last stone.
* **Booking** for three ways of throwing, including from a wheelchair, with errors you can jump to.
* **For everyone:** every control works from the keyboard, the position and the result are written out in words, red and yellow stones also differ in shape, reduced motion skips to the result, and there are light and dark themes from 360px up.

## 🚀 Quick start

```bash
cd balmerrick-curling
npm ci
npm run dev
```

## 📊 Key insights

What the skip finds for each problem, with no sweeping. "Made" is how often a club player would make it, given an ordinary error of 16 cm in line and 5 cm/s in speed:

| Problem | Needs | The call | Made |
|---|---|---|---|
| Draw for the win | 1 | Anticlockwise, back of the rings | 92% |
| Hit and stay | 2 | Clockwise, gentle take-out | 77% |
| Three to tie | 3 | Clockwise, gentle take-out | 76% |
| Round the corner | 1 | Anticlockwise, drawn in behind the guard | 58% |
| Promote your own | 1 | Anticlockwise, just through the rings | 57% |
| Two for one | 2 | Clockwise, hard take-out | 16% |

Looking for the best *result* gives bad advice. On several problems a shot that works perfectly sits alone on the map, surrounded by disasters. Judging each shot by its neighbours is what makes the calls sound like a real skip's.

## 🏗 Project structure

```text
src/ice/         stones (physics, scoring), skip, situations, surface, shot, words: no React
src/club/        league and sessions: no React
src/lib/         router, theme, reduced motion, useThrow, useSkip
src/components/  sheet, bench, shot map, scoreboard, page shell, bits/ (CountUp)
src/pages/       home, last stone, the ice, league, come and try
src/styles/      tokens, base, shell, sheet, bench, pages
tests/  e2e/     unit and browser tests
```

## 🎯 Skills demonstrated

* **React without waste:** a pure simulation outside React, one hook that runs it, and state in the address.
* **SVG and motion** driven by physics, drawn in metres, with a still version for people who prefer one.
* **Accessibility as design:** live results, pointer and keyboard doing the same job, axe run on every page in both themes.
* **SCSS architecture:** tokens, two themes and no framework.
* **Testing what matters:** momentum is conserved, no stones overlap after 300 mixed throws, and every puzzle can be solved.

## 🧪 Running tests

```bash
npm run lint
npm test                            # 64 unit and page tests
npx playwright install chromium     # once
npm run e2e                         # 16 browser tests, desktop and phone
```

## Credits

* The count-up figures are adapted from [React Bits](https://github.com/DavidHDev/react-bits) (MIT + Commons Clause, © David Haz).
* Putting the working product in the hero, in place of a picture of it, is a pattern seen in community heroes on [21st.dev](https://21st.dev). No code was used.
* Typefaces: Unbounded and Red Hat Text, from Fontsource.

## 📄 License

MIT. See [LICENSE](LICENSE). The React Bits component keeps its own licence.
