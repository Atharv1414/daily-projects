# ⛴ Hestray Ferries: Will It Fit?

A website for an invented island ferry where you put your own vehicle on the deck before you book. Type in its length and height, and the ship is parked again around you, with everybody who has already booked. If the site says there is a place, there is one.

That sounds obvious. It isn't how decks are usually sold: counting metres looks simple, and in my tests **16% of full sailings sold that way could not be loaded**.

![The front page: a ferry deck from above with a yellow car added to lane 3](docs/home.png)

| Booking | On a phone |
|---|---|
| ![Booking page with the deck, vehicle choices and price](docs/book.png) | ![The same deck on a phone](docs/phone.png) |

## 🏛 Architecture

```mermaid
flowchart LR
    V[Visitor picks a vehicle] --> R[React site<br/>draws the deck]
    R -- will it fit? --> A[FastAPI]
    A --> P[Packing<br/>keep everybody → swap → search]
    R -- book --> L[Lock the sailing's row<br/>SELECT … FOR UPDATE]
    L --> P
    P -- fits --> M[(MySQL 8.4<br/>booking + new lanes)]
    P -- doesn't --> S[Standby queue]
    C[Somebody cancels] --> L
    S -. first who fits .-> M
    A -- recorded answers --> K[contract.json] --> T[Website tests]
```

Design decisions, what I rejected and the known limits are in [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

**Role focus:** Front-End Engineer · **Stack:** React 19, JavaScript, SCSS, Vite, SVG, Vitest, Playwright + axe · Python, FastAPI, SQLAlchemy, MySQL 8.4

## 🧩 The problem

The ferry calls at two islands and has one ramp. Whoever drives on first is the last to get off. The outer lanes have a low ceiling. Space freed at the first island can be sold again for the second leg. So thirteen free metres may still have no place for a ten-metre lorry, and the person who finds out is standing on the pier with a ticket.

## ✨ Features

- **The deck is the product.** It is drawn to scale from real answers, with a full description for screen readers ("Lane 3: 2 vehicles for Outer Hesk, then 3 vehicles for Hestray, then yours").
- **Answers explain themselves:** too few metres, or enough metres in the wrong pieces, or other vehicles moved to make room.
- **Both halves of the crossing.** Switch between legs and watch the near vehicles make way for others.
- **Standby that works.** When somebody cancels, the first person waiting whose vehicle fits gets the place. A lorry that can't fit doesn't hold up a motorbike.
- **No double bookings.** Ten simultaneous requests for the last four places give exactly four, tested on a real MySQL server. A double tap books once.
- **Every choice is in the address,** so a trip can be shared or reloaded.
- **Private by design.** The deck picture never includes names or references, and booking codes are stored only as keyed hashes.

## 🚀 Quick start

```bash
cd api && pip install -e ".[dev]"
hestray seed && hestray serve        # SQLite by default; set DATABASE_URL for MySQL
cd ../web && npm ci && npm run dev   # in a second terminal
```

Or `docker compose up` for the API on MySQL. `hestray measure` repeats the comparison below in about 40 seconds.

## 📊 Key insights

Four ways to sell the same deck to the same queue: 300 sailings, 45 vehicles asking for each, more than fit.

| Way of selling | Sailings that can't be loaded | Vehicles carried | Fares for each sailing |
|---|---|---|---|
| Count metres | 15.7% | 30.2 | £876 |
| Count metres, keep 15% back | 6.3% | 26.6 | £767 |
| Give every booking a fixed lane | 0% | 29.4 | £846 |
| **Park the ship again every time** | **0%** | **30.1** | **£869** |

- Keeping space back costs the most and still doesn't solve it.
- Fixed lanes are safe and simple. Parking again earns 2.7% more than that, which is a modest gain and not a dramatic one.
- An answer takes 0.02 ms in the middle case and 63 ms at the 99th percentile. The slowest was 92 ms.
- 531 of 13,500 answers (3.9%) were "couldn't find a way, and couldn't prove there isn't one". Those people are offered standby. When I gave a sample of such cases ten thousand swaps, 37 of 41 still had no answer, and the other four led me to raise the limit.

The bookings, prices and mix of vehicles are invented, so the percentages would differ for a real ferry.

## 🏗 Project structure

```text
api/src/hestray_api/
  ship.py       lanes, vehicles, ports and fares
  packing.py    does this set of vehicles fit, and where?
  bookings.py   booking, standby and cancelling under a lock
  db.py         tables, constraints, migrations
  stats.py      how full each day is, in SQL
  timetable.py  sailings as rules
  measure.py    the comparison above
  app.py        the HTTP API
contract/       answers recorded from the real API
web/src/
  components/   DeckPlan, Vehicle, Verdict, VehicleFields…
  pages/        Home, Sailings, Book, Deck, Islands, YourBooking
  lib/          address state, formats, the "will it fit" question
```

## 🎯 Skills demonstrated

- **Front-end design** from the subject up: deck paint, stencil lettering, SVG drawn to scale, light and dark
- **Accessibility**: axe on every page in both themes, keyboard use, pictures with real descriptions, no motion for those who ask
- **React without extra libraries**: small router, URL state, requests that never show a stale answer
- **Transactions**: row locks, idempotency keys, constraints as the last line of defence
- **Algorithms in a product**: two-leg bin packing, tested against trying every arrangement
- **Two sides, one contract**: the website's tests replay real API answers and fail if they go stale

## 🧪 Running tests

```bash
cd api && ruff check . && pytest -q            # 66 tests, 3 more on MySQL
./scripts/with-mysql.sh pytest -q              # all 69 on a throwaway MySQL server
cd ../web && npm run lint && npm test          # 40 tests
npx playwright install chromium && npm run e2e # desktop and phone
```

## Credits

- [CountUp](https://github.com/DavidHDev/react-bits) from React Bits (MIT + Commons Clause, © David Haz) for the metres left.
- Putting a working tool in the hero instead of a picture is a pattern I noticed while browsing 21st.dev. No code was used from there.
- Typefaces: Saira Stencil One and Mulish (Open Font License).

## 📄 License

MIT. The company, ship and islands are invented.
