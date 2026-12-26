# 👂 Wrenfield Hearing: A Clinic Site Where Letters Go Missing

A full-stack site for an invented independent hearing clinic. The front page is one sentence, "She said the fish shop shuts at six", with each letter as heavy as it is loud. Drag the age slider and the s, f and th sounds thin out and vanish, which is what most hearing loss is like. Behind it is a real booking system on FastAPI and MySQL that cannot put a clinician, or the one soundproof booth, in two places at once.

![The front page at age 70: the quiet letters have gone](docs/home.png)

| Your own chart, with speech sounds on it (dark) | Booking | On a phone |
|---|---|---|
| ![Hearing chart page](docs/listen-dark.png) | ![Booking page](docs/book.png) | ![Front page on a phone](docs/home-phone.png) |

## 🏛 Architecture

```mermaid
flowchart LR
    subgraph Browser
      H[Hearing model<br/>chart, distance, noise] --> S[Sentence<br/>weight = loudness]
      B[Booking pages] --> A{API there?}
      A -- no --> D[In-browser demo diary]
    end
    A -- yes --> F[FastAPI]
    F --> K[Desk<br/>hold, confirm,<br/>move, cancel]
    K --> M[(MySQL 8.4<br/>claims: one row per<br/>quarter hour in use)]
    C[[contract.json<br/>worked examples]] -. tested by .- D
    C -. tested by .- K
```

Design decisions, what I rejected and the known limits are in [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

**Role focus:** Front-End Engineer (full stack) · **Stack:** React 19, JavaScript, SCSS, SVG, Web Audio, Vitest, Playwright + axe · FastAPI, SQLAlchemy, MySQL 8.4 (and SQLite), Hypothesis, pytest

## 🧩 The problem

1. **"I can hear you, I just can't make it out."** People put off a hearing test because sound still seems loud. A chart full of decibels doesn't explain why words blur. A sentence with holes in it does.
2. **A small clinic runs on one booth.** Three people share it. A visit needs the right person and the right room for the same minutes, and a hearing aid fitting needs a second visit two to four weeks later with the same person.
3. **Two people click the same time.** Checking "is it free?" and then booking is not enough when both checks pass.

## ✨ Features

**Site (`web/`)**
- **Letters by loudness.** A variable font carries the volume, from hairline to black. Each letter keeps the width of its heaviest form, so lines never jump.
- **A chart you can edit.** Twelve draggable points, each a proper slider for keyboard and screen reader, with speech sounds plotted where they sit. Change the room, the distance or the sentence and watch what drops out.
- **Everyday sounds** (birdsong, a doorbell, a kettle) made with Web Audio and played through a filter shaped by the chart. Nothing plays until asked.
- **Private by design.** The chart lives after the `#` in the address, which browsers don't send to a server. A visit's private code travels in a header, never in a link.
- **Booking** for one visit or a linked pair, with a ten-minute hold, a countdown, an error summary, and moving or cancelling later.
- Works from 360 px, by keyboard, in light and dark, and with reduced motion. axe finds nothing on any page.

**API (`api/`)**
- **The database refuses double bookings.** Each quarter hour of each person and room is a row, and the primary key allows one.
- **Holds that expire by themselves**, idempotent requests, moves that take the new time or keep the old one, and fittings that book both visits or neither.
- **Cancelling forgets you.** Name, email and phone are wiped, and a CHECK constraint makes sure of it.
- **Usage report** in SQL window functions: hours used, and "stranded" gaps too short to sell.
- Structured logs that never contain a reference, a code or a name.

## 🚀 Quick start

The site alone, with bookings kept in your browser:

```bash
cd web && npm ci && npm run dev
```

With the API as well (the site finds it by itself):

```bash
make install
make api      # in one terminal
make web      # in another
```

`docker compose up` runs the API on MySQL 8.4.

## 📟 Example output

`wrenfield report` on the seeded four weeks:

```text
                      visits   hours  stranded gaps
The booth                 62    46.5              3
Garden room               23    21.5              0
Treatment room            35    17.5              2
Odile Fairweather         31    26.8              1
Tomasz Greenhalgh         28    21.8              2
Bernadette Osei           61    37.0              6
```

The booth is the busiest room, so fittings use the garden room when it is free.

## 🏗 Project structure

```
api/src/wrenfield_hearing/
  clinic.py     visits, people, rota, rooms
  diary.py      which times are free (pure functions)
  booking.py    hold, confirm, move, cancel
  db.py         tables, constraints, migrations
  reports.py    usage in SQL
  app.py        HTTP, validation, logging
web/src/
  lib/          hearing model, diary rules, demo diary, sounds, API client
  components/   Sentence, Audiogram, SlotPicker
  pages/        front page, chart, prices, clinic, booking, visit
contract/       examples both sides are tested against
```

## 🎯 Skills demonstrated

- **Interface ideas from the subject:** the typography is the explanation, not decoration around it.
- **Accessible custom controls:** SVG sliders, focus management, live regions, error summaries. Tests caught an `<output>` stealing a slider's label.
- **Concurrency you can prove:** sixteen simultaneous requests for one time give one visit and fifteen clear refusals, tested on real MySQL.
- **Keeping two codebases honest:** the browser and the API run the same worked examples.
- **Privacy as a design input,** down to what goes in a log line.

## 🧪 Running tests

```bash
make test         # 45 API tests on SQLite, 44 site tests, lint and build
make test-mysql   # 54 API tests on a throwaway MySQL, with the race tests
make e2e          # Playwright and axe, desktop and phone
```

## Credits

Number count-up adapted from [React Bits](https://github.com/DavidHDev/react-bits) (MIT + Commons Clause, (c) David Haz). Opening with oversized type was prompted by browsing the "Texts" category on [21st.dev](https://21st.dev); no code or design was copied. Fonts are Epilogue and Literata.

## 📄 License

MIT. Wrenfield Hearing is invented. The hearing model uses round figures and explains charts; it is not a hearing test or medical advice.
