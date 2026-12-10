# 🫘 Haverseed: a Seed Lending Library

A website and API for an invented village seed library. Members borrow a packet of rare vegetable seed, grow it, and return some for the next person. Because every harvest remembers the packet it was grown from, each variety has a **family tree**: you can follow the beans in your hand back through every garden to the first gift in 2009.

![Home page: a cabinet of drawn seeds](docs/home.png)

| The family of one bean | On a phone, dark |
|---|---|
| ![Variety page with family tree](docs/family.png) | ![Phone](docs/phone-dark.png) |

**Role focus:** Front-End Engineer · **Stack:** React 19, JavaScript, SCSS, SVG, Vitest, Playwright + axe · Python, FastAPI, MongoDB 8 (PyMongo), Pydantic, pytest + Hypothesis

## 🏛 Architecture

```mermaid
flowchart LR
    W[React site<br/>drawn seeds, filters in the URL,<br/>family tree, return form] -->|JSON| A[FastAPI<br/>cards, lending, germination]
    A --> M[(MongoDB 8<br/>batches point to their parent)]
    K[contract/examples.json] -. tested on both sides .- W
    K -.- A
```

Data model, trade-offs and limitations: [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

## 🧩 The problem

Old vegetable varieties survive only while somebody grows them. A seed library depends on volunteers returning seed, and has four questions that a shelf of envelopes cannot answer. Will this packet still germinate? Has the returned seed crossed with the neighbour's? Which varieties are one bad summer from being lost? And who has kept this one going?

## ✨ Features

**Website**
- A cabinet of 24 varieties, each seed drawn in SVG from its data. Mottled beans grow their markings from their own name.
- A catalogue with search, month, crop and "needs growers" filters that live in the address, with live counts on every crop.
- A family tree of every harvest, usable by mouse, touch and keyboard. Choosing one traces its line and lists the gardens it came through.
- A sowing calculator: how many seeds for the plants you want, nine times out of ten, given the age and last test of the actual batch.
- A return form that explains, as you type, whether the seed will come true.
- A librarian's desk for germination tests and shelving.
- Light and dark, from 360 px wide, reduced motion respected, no accessibility violations found by axe on any page.

**API**
- Lineage in both directions with `$graphLookup`.
- Lending that cannot give out the last packet twice or exceed a member's allowance, using conditional updates, with everything given back if one variety has gone.
- Idempotency keys, schema validators, partial and unique indexes, versioned migrations, hashed card numbers, JSON logs with request ids.
- At-risk detection from stock, recent growers and seed age.
- Eighteen years of reproducible, invented history: 329 accepted harvests from 31 gardens.

## 🚀 Quick start

No database is needed: without `MONGO_URL` the API runs on an in-memory one.

```bash
make install
make api      # http://localhost:8000/docs
make web      # http://localhost:5173
```

Try the cards `HAV-FERN-2041` (member) and `HAV-DESK-0001` (librarian). For a real MongoDB, use `docker compose up`.

## 📟 Example output

`haverseed tree blue-ewe`, where `*` marks lines that still have seed on the shelf:

```text
Blue Ewe: 10 batches, 6 generations, 9 gardens, 4 packets on the shelf
* BLU14-01 2014  The donor's garden  shelf, 0 packets
*   BLU15-02 2015  Plot 38, Mill Hams  shelf, 0 packets
*     BLU16-03 2016  Plot 37, Upper Ferrow  shelf, 0 packets
*       BLU19-05 2019  Plot 16, Canal Side  shelf, 0 packets
*         BLU23-08 2023  Plot 28, The Brickyard  shelf, 0 packets
*           BLU24-09 2024  Plot 28, The Brickyard  shelf, 4 packets
              BLU25-10 2025  Plot 24, The Brickyard  rejected, 0 packets
      BLU17-04 2017  Plot 31, Upper Ferrow  shelf, 0 packets
        BLU20-06 2020  Plot 7, Nettle Row  shelf, 0 packets
          BLU21-07 2021  Plot 35, Upper Ferrow  rejected, 0 packets
```

Real figures from the seeded library:
- **10 of 24 varieties are at risk**, three of them with no packet left to lend.
- **The longest line is a leek** passed on 16 times. Leek seed has a half-life of about two years, so it only survives if someone grows it almost every year.
- **About a quarter of packets come back** (66 of 245 from 2024 to 2026), which is why returning has to be easy.

## 🏗 Project structure

```
haverseed-library/
├── api/src/haverseed_library/
│   ├── app.py          # routes, cards, error format
│   ├── lending.py      # borrow, return, test, review
│   ├── lineage.py      # family trees with $graphLookup
│   ├── catalogue.py    # stock, germination today, risk
│   ├── science.py      # Wilson interval, seed ageing, sowing, crossing
│   ├── db.py           # validators, indexes, migrations
│   └── varieties.py, seed.py, models.py, members.py, config.py, cli.py …
├── api/tests/          # 56 tests, 6 of them on a real MongoDB in CI
├── contract/           # API answers recorded for both test suites
├── web/src/
│   ├── pages/          # home, seeds, one variety, saving, basket, card
│   ├── components/     # SeedDrawing, FamilyTree, SowingCalculator, ReturnForm, Desk …
│   ├── lib/            # tree layout, filters, sowing, crossing, basket
│   └── styles/         # SCSS in layers with design tokens
├── web/tests/, web/e2e/
└── docs/
```

## 🎯 Skills demonstrated

- **Design with a point of view:** colour, type and the main picture all come from the subject, with no UI kit and no stock images.
- **Accessible interaction:** an SVG tree made of labelled buttons with a text equivalent, forms that focus the first error, results announced as they change.
- **React without ceremony:** small components, pure functions for every rule, URL and storage as state, retries that cannot borrow twice.
- **MongoDB used for what it is good at:** graph queries, embedded lines, conditional updates and partial indexes, with concurrency tested on a real server.
- **Contract testing:** one recorded file keeps the two halves honest.

## 🧪 Running tests

```bash
make test     # lint, API tests, web unit tests, build
make e2e      # Playwright: axe on every page in light and dark, desktop and phone, main tasks
```

56 API tests (6 need `MONGO_URL`), 52 web unit tests and 6 browser tests that run on desktop and phone.

## 🙏 Credits

The number counter is adapted from [React Bits](https://github.com/DavidHDev/react-bits) (MIT + Commons Clause, © David Haz). The crop buttons with counts were inspired by the category filter on [21st.dev](https://21st.dev). Fonts: Caprasimo and Hanken Grotesk (SIL Open Font License).

## 📄 License

MIT. Haverseed, its members and its varieties are invented. Growing advice is ordinary UK practice.
