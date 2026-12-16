# 🧶 Skerravoe Wool Shed: Fair Isle Yoke Designer

A website for an invented island wool shop. Visitors design the patterned yoke of a round-necked jumper and see every stitch drawn. The site works out stitch counts, decreases, warnings, a written pattern and a kit of wool to buy.

![The home page, with a yoke of more than 21,000 stitches seen from above](docs/home.jpg)

| Designer, dark | On a phone |
|---|---|
| ![The designer with the yoke, the list of bands and the size panel](docs/designer.jpg) | <img src="docs/phone.jpg" width="220" alt="The jumper stays in view while bands are edited"> |

## 🏛 Architecture

```mermaid
flowchart LR
    URL[Address bar<br/>the whole design] <--> S[Design state<br/>reducer + undo]
    S --> P[planYoke<br/>rounds, repeats, decreases]
    P --> D[Canvas: from above,<br/>on the jumper]
    P --> C[checkYoke<br/>what would go wrong]
    P --> W[Written pattern]
    P --> Y[yarnNeeded<br/>metres and balls]
    Y --> B[Basket<br/>localStorage] --> O[Demo order form]
```

Design decisions and trade-offs: [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

**Role focus:** Front-End Engineer · **Stack:** React 19, JavaScript, SCSS, Canvas 2D, SVG, Vitest, Testing Library, Playwright + axe

## 🧩 The problem

A round yoke narrows from about 380 stitches at the chest to 118 at the neck. Each patterned band has to divide exactly into the stitches available at its height, or the last motif is cut in half. Changing one band moves everything above it. Doing that by hand is slow, so most knitters stick to published patterns, and a wool shop sells them single balls instead of a whole kit.

## ✨ Features

* **Every stitch drawn.** The canvas shows the yoke from above, or on the jumper.
* **Ten motifs, or your own.** The chart editor works by mouse, touch or keyboard, with mirroring, resizing and undo.
* **Exact repeats.** Each band gets the stitch count nearest to the shaping line that its motif divides into, plus the decrease round to reach it.
* **Useful warnings:** bands that don't fit, no room for the neck, strands too long to leave loose, and two shades too alike in lightness.
* **A pattern you can print,** round by round, with charts.
* **Links that hold the design,** including hand-drawn motifs. Damaged links still open.
* **A shop:** 18 shades with filters and a grey view, a basket that survives a reload, and a demo order form with proper error handling.
* **A tension calculator** that turns a swatch into a chest size and passes it to the designer.
* **Accessible:** axe passes on every page in light and dark. The design is described in words for screen readers, and reduced motion is respected.

## 🚀 Quick start

```bash
npm ci
npm run dev
```

Needs Node 22.12 or later (24 recommended).

## 📟 Example output

From the pattern written for the North Pier yoke (104 cm chest, 26 stitches and 32 rounds to 10 cm):

```text
Rounds 8 to 18    Sixern. 372 stitches, 31 repeats of 12. Ground Squall, pattern Fleece, middle rounds Gorse.
                  Knit 2 rounds in Squall. In the second: (k13, k2tog) 12 times, (k14, k2tog) 12 times. 348 stitches left.
Rounds 21 to 25   Lop. 348 stitches, 58 repeats of 6. Ground Tideline, pattern Fleece, middle rounds Shallows.
```

That yoke has 21,101 stitches in 77 rounds. The kit is 17 balls, £77.90 with the pattern.

## 🏗 Project structure

```text
src/lib/          the knitting maths, design state, canvas drawing, basket and forms
src/components/   yoke canvas, chart editor, shade picker, written pattern, knitted borders
src/pages/        home, designer, yarn, tension, visit, basket
src/styles/       tokens, base, components, layout, pages
tests/            96 unit and component tests
e2e/              5 browser tests, each run on desktop and phone
```

## 🎯 Skills demonstrated

* Turning a specialist problem into clear rules, kept apart from the interface and tested on their own
* React state design: one reducer, undo, derived data, and the address as the source for sharing
* Canvas drawing at device resolution, with an equivalent in words
* Accessible custom controls: a keyboard-driven grid, native radios as swatches, an error summary that takes focus
* A visual identity made for one subject, in light and dark, from 360 px wide

## 🧪 Running tests

```bash
npm run lint
npm test
npx playwright install chromium   # once
npm run e2e
```

One unit test follows each decrease instruction literally, for thousands of stitch counts, to check it uses and leaves the right number. Another runs 3,000 odd combinations of size, tension and bands. The tests caught a crash that happened when only a few rounds were left above the top band.

## Credits

* `CountUp` and `FadeContent` are adapted from [React Bits](https://github.com/DavidHDev/react-bits), MIT + Commons Clause, (c) David Haz.
* The hero, with its picture running off the edge, was inspired by community hero components on 21st.dev. No code was copied.
* Fonts: Hepta Slab and Instrument Sans, through Fontsource.

Skerravoe is not a real place and the shop is not real. Nothing you type is sent anywhere.

## 📄 License

MIT
