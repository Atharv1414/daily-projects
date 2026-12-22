# 🥗 Saladoux: Online Ordering for a Salad Bar on Paris Street, Exeter

[![tests](https://github.com/Atharv1414/daily-projects/actions/workflows/tests.yml/badge.svg)](https://github.com/Atharv1414/daily-projects/actions/workflows/tests.yml)
![React 19](https://img.shields.io/badge/React-19-61dafb)
![Hono](https://img.shields.io/badge/Hono-5-e36002)
![SQLite](https://img.shields.io/badge/SQLite-built%20into%20Node-003b57)
![Stripe](https://img.shields.io/badge/Stripe-Checkout-635bff)
![Tests](https://img.shields.io/badge/tests-61%20unit%20%2B%2032%20browser-brightgreen)
![License: MIT](https://img.shields.io/badge/license-MIT-green)

A website and ordering system for **Saladoux**, a salad bar at 27 Paris Street, Exeter, built as a working demo to show the café. Customers fill a bowl from the counter, choose a collection time and pay. The order appears on a screen in the kitchen, and the customer watches it go from received to ready.

> **Not affiliated with Saladoux.** The café doesn't run this site. Prices are samples and the phone number is from Ofcom's range reserved for fiction. While it is a concept it says so on every page, hides from search engines and refuses to start with a live Stripe key.

![The home page: "We'll do the veg." in heavy type on sage green, above a row of cut-paper platters](docs/home.jpg)

| Building a bowl | The kitchen's screen | On a phone |
|---|---|---|
| ![The bowl fills with cut-paper pieces as salads are chosen](docs/build.jpg) | ![Paid orders grouped by collection time, with an allergy note highlighted](docs/staff.jpg) | <img src="docs/phone.jpg" width="200" alt="The builder on a phone, with the bowl along the bottom"> |

**Role focus:** Full-Stack Engineer · **Stack:** React 19 (server-rendered), JavaScript, Hono, SQLite, Stripe Checkout, Vite, SCSS, SVG, Vitest, Playwright + axe

## Run it

```bash
npm ci
npm run dev
```

Open http://localhost:5173, and http://localhost:5173/staff for the kitchen's screen. The demo password is in [.env.example](.env.example). Requires Node 22.13 or later. There is nothing else to install: the database is a file, and without a Stripe key a demo payment page stands in for Stripe.

| Command | What it does |
|---|---|
| `npm run dev` | Server with hot reload |
| `npm run build` then `npm start` | The production site (needs `STAFF_PASSWORD`, 12 characters or more) |
| `npm run lint` | ESLint and Stylelint |
| `npm test` | 61 tests of the ordering rules and the server |
| `npm run e2e` | 32 browser tests on desktop and phone. Needs `npx playwright install chromium`, or `PW_CHANNEL=chrome` to use Chrome |

## What it does

**For customers**
- Build a bowl of 2, 3 or 5 salads, with a drawing that fills up as they choose, and an offer to go up a size when it is full
- See the café's own (vg) and (gf) labels, and allergens for the whole order
- Choose from collection times that are open, far enough ahead and not full
- Pay, then follow the order on a page that updates by itself
- Turn back from paying without losing the order

**For the kitchen**, at `/staff`
- Paid orders grouped by collection time, with a sound for new ones and allergy notes highlighted
- One button to move an order on, and cancelling that refunds the card first
- Mark a dish as sold out, add a salad, change prices and allergens, or pause online orders

**For the owner**, at `/for-saladoux`
- What the demo does, what was taken from public posts, what was guessed, and what is still needed

## Going live

`SITE_STATUS=live` makes the server check everything on this list and refuse to start until it is done:

1. Allergens for every dish, and real prices: set on the staff screen
2. Phone, business name and email, holiday closing dates, and agreed terms: [src/lib/cafe.js](src/lib/cafe.js) and [src/lib/hours.js](src/lib/hours.js)
3. A live Stripe key and webhook secret

Saladoux would also need to say how many bowls it can make every 15 minutes (`BOWLS_PER_SLOT` in [src/lib/slots.js](src/lib/slots.js), a guess at 6).

### Hosting

Any host that runs a container and keeps a disk will do. Run **one** instance, because the database is a file.

```bash
docker build -t saladoux .
docker run -p 8080:8080 -v saladoux-data:/data -e STAFF_PASSWORD=... -e PUBLIC_URL=https://... saladoux
```

Set `TRUST_PROXY=1` behind a proxy that sets `X-Forwarded-For`. Point a Stripe webhook at `/api/stripe/webhook` for `checkout.session.completed` and `checkout.session.expired`. Back up `/data`: it holds the menu and every order. `/healthz` answers when the server and database are up.

## How it works

```mermaid
flowchart LR
    B[Browser<br/>React] -->|order| A[server/app.js<br/>Hono]
    A --> O[server/orders.js<br/>rules + transactions]
    O --> D[(SQLite)]
    O --> P[server/payments.js<br/>Stripe or demo]
    P -->|signed webhook| A
    K[Kitchen screen] <-->|every 8 s| A
    L[src/lib<br/>prices, times, checks] -.shared by.-> B
    L -.-> O
```

Design decisions and limits are in [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

```text
src/lib/       ordering rules in plain JavaScript, used by both the browser and the server
src/art/       cut-paper food drawn in code: pieces, recipes and how they are arranged
src/pages/     customer pages          src/staff/  kitchen screen
server/        web server, orders, payments, staff sign-in, page rendering
tests/  e2e/   Vitest                  Playwright + axe
```

## Credits

Fonts: [Bricolage Grotesque](https://github.com/ateliertriay/bricolage) and [Playwrite France Moderne](https://github.com/TypeTogether/Playwrite), through Fontsource. Saladoux's name, address, hours, salads, labels and sayings are the café's own. Its logo is not used.

MIT for the code.
