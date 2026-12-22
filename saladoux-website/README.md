# 🥗 Saladoux: Online Ordering for a Salad Bar on Paris Street, Exeter

[![tests](https://github.com/Atharv1414/daily-projects/actions/workflows/tests.yml/badge.svg)](https://github.com/Atharv1414/daily-projects/actions/workflows/tests.yml)
![React 19](https://img.shields.io/badge/React-19-61dafb)
![Hono](https://img.shields.io/badge/Hono-5-e36002)
![SQLite](https://img.shields.io/badge/SQLite-built%20into%20Node-003b57)
![Stripe](https://img.shields.io/badge/Stripe-Checkout-635bff)
![Tests](https://img.shields.io/badge/tests-121%20unit%20%2B%2043%20browser-brightgreen)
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
| `npm run build` then `npm start` | The production site (needs `PUBLIC_URL`, and a `STAFF_PASSWORD` of 12 characters or more) |
| `npm run lint` | ESLint, Stylelint, and a check of the payment and email code against those libraries' types |
| `npm test` | 121 tests of the ordering rules, the server, emails and backups |
| `npm run e2e` | 43 browser tests, including a rehearsal of the whole launch. Needs `npx playwright install chromium`, or `PW_CHANNEL=chrome` to use Chrome |
| `npm run preflight` | Tries the real Stripe account, mail server, disk and web address before a launch |

## What it does

**For customers**
- Build a bowl of 2, 3 or 5 salads, with a drawing that fills up as they choose, and an offer to go up a size when it is full
- See the café's own (vg) and (gf) labels, and allergens for the whole order
- Choose from collection times that are open, far enough ahead and not full
- Pay, get the order by email, and follow it on a page that updates by itself
- Turn back from paying without losing the order

**For the kitchen**, at `/staff`
- Paid orders grouped by collection time, with allergy notes highlighted and a sound for new orders and ones it's time to make
- One button to move an order on, and cancelling that refunds the card first
- Mark a dish as sold out for the day, add a salad, change prices and allergens, or pause online orders
- Set the café's own details, closing days and how many bowls it can make
- Clear warnings when the sound is off, the wi-fi drops or emails aren't getting through, and an email if nobody has the screen open

**For the owner**, at `/for-saladoux`
- What the demo does, what was taken from public posts, what was guessed, and what is still needed

## Going live

**[docs/LAUNCH.md](docs/LAUNCH.md) has every step**, and [docs/KITCHEN.md](docs/KITCHEN.md) is a page for the people making the food. The site can't go live by accident: with `SITE_STATUS=live` it refuses to start until all of this is settled.

| Settled by the café, on the staff screen | Set up with the hosting |
|---|---|
| Allergens for every dish, and real prices | The café's own Stripe account |
| Phone, email and the name of the business | An email account to send orders from |
| Bowls every 15 minutes, and closing days | |
| Agreeing the ordering terms and privacy notice | |

[fly.toml](fly.toml) runs it on Fly.io. Any host will do if it runs a container, keeps a disk and stays on, but run **one** instance, because the database is a file:

```bash
docker build -t saladoux .
docker run -p 8080:8080 -v saladoux-data:/data -e STAFF_PASSWORD=... -e PUBLIC_URL=http://localhost:8080 saladoux
```

## How it works

```mermaid
flowchart LR
    B[Browser<br/>React] -->|order| A[server/app.js<br/>Hono]
    A --> O[server/orders.js<br/>rules + transactions]
    O --> D[(SQLite)]
    O --> P[server/payments.js<br/>Stripe or demo]
    P -->|signed webhook| A
    O --> M[server/outbox.js<br/>emails]
    K[Kitchen screen] <-->|every 8 s| A
    L[src/lib<br/>prices, times, checks] -.shared by.-> B
    L -.-> O
```

Design decisions and limits are in [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

```text
src/lib/       ordering rules in plain JavaScript, used by both the browser and the server
src/art/       cut-paper food drawn in code: pieces, recipes and how they are arranged
src/pages/     customer pages          src/staff/  kitchen screen
server/        web server, orders, payments, emails, backups, staff sign-in, page rendering
tests/  e2e/   Vitest                  Playwright + axe
docs/          design decisions, launch guide, kitchen guide
```

## Credits

Fonts: [Bricolage Grotesque](https://github.com/ateliertriay/bricolage) and [Playwrite France Moderne](https://github.com/TypeTogether/Playwrite), through Fontsource. Saladoux's name, address, hours, salads, labels and sayings are the café's own. Its logo is not used.

MIT for the code.
