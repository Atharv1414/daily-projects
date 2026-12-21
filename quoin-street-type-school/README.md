# 🔤 Quoin Street Type School

The website of a small school that teaches people to print with metal type. Its centre is a **bench where you set real type by hand**: the letters are upside down, there are only fourteen of the letter e, and if you leave a line half a point short it falls on the floor when you lift it. Get every line tight and you pull a two-colour print that you can send to somebody as a link.

![The home page, with a visitor's name set in metal type](docs/home.jpg)

![The bench: three tight lines in the composing stick, above the type case](docs/bench.jpg)

![The proof page: blue type over a yellow star](docs/proof.jpg)

## 🏛 Architecture

```mermaid
flowchart LR
    URL["Web address<br/>#/bench?l=Good~3type"] <--> F[forme.js<br/>read and write a job]
    F --> B[bench.js<br/>reducer: put, fill, lift, undo]
    T[type.js<br/>widths, supply, refusals] --> B
    J[justify.js<br/>exact fills] --> B
    W[measure_type.py<br/>real font widths] -.-> T
    B --> M["Metal.jsx<br/>as the printer sees it"]
    F --> P["Print.jsx<br/>as the reader sees it"]
    L[lay.js<br/>where each box is] --> C[Case.jsx] --> B
    L --> D[practice.js<br/>two drills]
```

More in [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

**Role focus:** Front-End Engineer · **Stack:** React 19, JavaScript, SCSS, SVG, Vite, Vitest, Testing Library, Playwright + axe

## 🧩 The problem

People book a craft class when they can already feel what it is like. A photograph of a printing press does not do that. So the site lets visitors do the job first, with the rules that make it hard and satisfying: finite letters, exact widths, and everything the wrong way round. Then it offers them a class.

## ✨ Features

* **A bench that behaves like metal.** Every letter has its true width, measured from the typeface. Seven sizes of space, down to half a point of copper, fill what is left.
* **Lines that hold or fall.** Lift a loose line and it spills, with a note of how loose it was. Nothing is lost: pick it up and carry on.
* **Out of sorts.** Each box shows how many are left. The fifteenth e is refused, in words.
* **Three ways to fill a line** (at the end, both ends, between words), each exact to the unit and using the fewest pieces of metal.
* **Upside down, honestly.** The stick shows type as a compositor sees it, first line nearest. A button turns it the right way up.
* **A proof with two inks.** The second colour really overprints the first, so yellow under blue goes dark where they meet.
* **The address is the document.** A job, its ink and its paper live in the link. Anything in a link that could not have come from the bench is dropped.
* **Two drills:** find the box in an unlabelled case, and tell p from q upside down. Best scores stay in the browser.
* **Classes and booking.** Dates come from rules, skip Christmas and never go stale. The form explains every mistake and moves the keyboard to it.
* **Works without a mouse, in light and dark, and from 360px wide.** On a phone the case folds in half and the stick stays in view.

## 🚀 Quick start

```bash
cd quoin-street-type-school
npm ci
npm run dev
```

## 📟 Example output

Real output from `npm test`, `npm run e2e` and `npm run build`:

```text
Tests  44 passed (44)          unit and component tests
12 passed                      Playwright, desktop and phone, axe on 11 addresses in light and dark
346 kB of JavaScript           115 kB gzipped, including React and motion
```

## 🏗 Project structure

```
src/lib/          the rules, with no React in them
  type.js         units, widths, how many of each letter
  justify.js      filling a line exactly
  bench.js        what each action does, and what it says
  forme.js        a job to and from a web address
  lay.js          the layout of the case, for wide screens and phones
  practice.js     drills and best scores
  classes.js      dates, places, booking checks
src/components/   Metal and Print views, the case, form field, layout
src/pages/        home, bench, proof, practice, classes, booking, visit
scripts/          measure_type.py, which reads letter widths from the font
tests/  e2e/      Vitest and Playwright
```

## 🎯 Skills demonstrated

* **An interface built from the subject,** with its own layout, palette and behaviour, and no UI kit
* **State design:** a pure reducer with undo, and shareable, validated state in the address
* **SVG** for type, print texture, colour overprinting and a map
* **Accessibility:** a custom text control with keyboard support, spoken names that match what is visible, focus management, reduced motion, axe in both themes
* **Algorithms in the browser:** exact change-making to justify a line in the fewest pieces
* **Testing** of rules, components and whole tasks

## 🧪 Running tests

```bash
npm run lint
npm test
npx playwright install chromium   # once
npm run e2e
```

## Credits

* `CountUp` and `FadeContent` are adapted from [React Bits](https://github.com/DavidHDev/react-bits), MIT + Commons Clause, (c) David Haz.
* The full-width headline with one line reversed out of a solid block was inspired by hero sections on [21st.dev](https://21st.dev/community/components/s/hero) and [MotionSites](https://motionsites.ai). No code was taken from either.
* Typefaces: Besley and Schibsted Grotesk, both under the SIL Open Font Licence, from Fontsource.

Quoin Street and Orrendale are made up. Nothing is sent or charged.

## 📄 License

MIT, see [LICENSE](LICENSE).
