# 🎻 Loose Boards Ceilidh Band

A website for an invented ceilidh band, where every dance runs in front of you, seen from the ceiling. Press play and eight to eighteen dancers circle, swing and weave while the caller's words appear in time with the bars. Choose somebody to be and follow your own path. Then plan an evening that fits your hall and see the price.

![The front page: a grand chain in progress on a village hall floor](docs/home.png)

| One dance, following Robin 2 (dark) | Planning an evening | On a phone |
|---|---|---|
| ![Dance page](docs/dance-dark.png) | ![Evening planner](docs/evening.png) | ![Front page on a phone](docs/phone.png) |

## 🏛 Architecture

```mermaid
flowchart LR
    D[dances.js<br/>seven dances, written<br/>as a caller teaches them] --> P[perform.js<br/>where is everybody<br/>at bar 12.4?]
    M[moves.js<br/>circle, star, swing,<br/>chain, reel...] --> D
    P --> F[Dance floor<br/>60 times a second,<br/>outside React]
    P --> E[Emblems<br/>every path at once]
    P --> S[Size of a set]
    S --> V[Evening planner<br/>13,699 orders tried]
    V <--> U[(Address bar)]
    U --> B[Booking and price]
```

Design decisions, what I rejected and the known limits are in [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

**Role focus:** Front-End Engineer · **Stack:** React 19, JavaScript, SCSS, SVG, Vite, Vitest, Playwright + axe

## 🧩 The problem

1. **People are scared of looking silly.** "No experience needed" doesn't help. Watching the dance first does.
2. **Dance instructions are hard to read.** "Four hands round, star left, do-si-do and pass through" means nothing until you see it from above.
3. **The person booking has one question the band can't answer by email:** will it work with 70 people in *our* hall?

## ✨ Features

- **A choreography engine.** Each dance is a list of figures. Where people end up is worked out, never typed in, so a mistake shows.
- **Tested like a rehearsal.** For all seven dances: nobody comes within 44 cm of anybody else, nobody has to sprint, and everybody finishes where they should for the next time through. These tests caught two pairs walking into each other.
- **Every dance leaves a drawing.** Each dance's picture is the real path of its dancers, not an illustration.
- **An evening planner.** Give it the hall, the guests and the mood. It tries every order of every choice of dances in about 15 ms, avoids the same shape twice in a row and says how many people fit on the floor. Its caller comments on your changes.
- **Booking with the full price first,** nearby dates when yours is taken, and errors that say how to fix them.
- **Everything shareable is in the address:** the plan, the filter and who you are following.
- Works from 360 px, by keyboard, in light and dark. With reduced motion nothing starts by itself and the dance steps from bar to bar.

## 🚀 Quick start

```bash
npm ci
npm run dev
```

## 📟 Example output

What the engine reports about the dances (a bar lasts about a second):

| Dance | Bars | Dancers | Closest two people | Clear floor |
|---|---|---|---|---|
| Lamplighters | 16 | 14 | 0.68 m | 8.6 × 8.4 m |
| The Kettle's On | 32 | 8 | 0.46 m | 4.6 × 6.8 m |
| Lantern Square | 48 | 8 | 0.45 m | 4.8 × 4.8 m |
| Two Rivers | 32 | 16 | 0.48 m | 9.7 × 9.7 m |
| Magpie Threes | 32 | 18 | 0.46 m | 10.5 × 10.4 m |
| Barley Round | 32 | 16 | 0.62 m | 7.2 × 7.2 m |
| The Plaited Loaf | 32 | 16 | 0.62 m | 7.3 × 7.3 m |

For 70 guests, two hours and a floor of 10 by 16 metres it suggests Lamplighters, The Kettle's On, Barley Round, a break, Lantern Square and The Plaited Loaf: 92 minutes, with about 42 people dancing at once.

## 🏗 Project structure

```text
src/dance/       moves, the seven dances, positions at any moment
src/evening/     running order, floor space, advice, the address
src/booking/     dates, prices, form checks
src/components/  dance floor, caller's strip, energy curve; bits/ from React Bits
src/pages/       home, dances, one dance, evening, band, booking
src/styles/      tokens, then one file for each part
tests/ e2e/      81 unit and component tests, 12 browser tests
```

## 🎯 Skills demonstrated

- **Animation without waste**: positions go straight to the SVG in one frame loop, and React renders once a bar
- **Interactive graphics from geometry**, with no chart, animation-canvas or physics library
- **Accessible motion**: pause, step, scrub by keyboard, reduced motion, captions and more than colour to tell roles apart
- **State in the address**, with nonsense values handled
- **Testing what matters**: collisions, speed, progression, and a whole booking on desktop and phone
- **Design from the subject**: a hall floor with somebody else's badminton court on it, a curtain, a caller

## 🧪 Running tests

```bash
npm run lint && npm test && npm run build
npm run e2e        # PW_CHANNEL=chrome uses the Chrome you already have
```

One browser test found something axe did not. An `<output>` inside a `<label>` takes the label for itself, so the planner's sliders had no name for a screen reader.

## Credits

CountUp and AnimatedContent are adapted from [React Bits](https://github.com/DavidHDev/react-bits) (MIT + Commons Clause, © David Haz). The idea of a front page where the product itself is running came from browsing community heroes on 21st.dev and MotionSites; no code was used. Fonts: Sansita Swashed and Sofia Sans, both SIL Open Font Licence.

## 📄 License

MIT. The band, its people, its dances and Tarnbeck are made up. Nothing you type is sent anywhere.
