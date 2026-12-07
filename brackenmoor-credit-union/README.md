# 🪙 Brackenmoor Credit Union: Fair Loans and Savings Jars

A website for a (fictional) community credit union in the Yorkshire-style valley of Brackenmoor and Ellerdale. It does the three things members come for: **see what a loan really costs**, **plan a savings jar** and **join**. The memorable idea is the **cost ladder**: the same loan drawn as stacks of £10 coins from four kinds of lender, including a short-term lender charging the maximum the FCA allows. The site is honest when it is *not* the cheapest option. It is built in React with hand-written SCSS and SVG, no UI kit, and works from 360px wide, by keyboard, and in light and dark.

| Home (light) | Cost ladder (dark) | Savings jar (phone) |
|---|---|---|
| ![Home page with an open member passbook](docs/home-light.png) | ![Coin stacks comparing four lenders in dark mode](docs/cost-ladder-dark.png) | ![Savings jar plan on a phone](docs/save-phone.png) |

## 🏛 Architecture

```mermaid
flowchart LR
    URL[Address bar<br/>#/borrow?amount=500&months=6] --> R[router.js<br/>useSyncExternalStore]
    R --> APP[App: focus + title on route change]
    APP --> H[Home] & B[Borrow] & S[Save] & J[Join] & HP[Help]
    B --> L[loans.js<br/>rate card, schedules, FCA cap, APR]
    B --> CL[CostLadder SVG + table]
    S --> SV[savings.js<br/>pay-days, 50p rounding, dividend]
    J --> M[membership.js<br/>postcode, common bond, step validation]
    H & HP --> BR[branch.js<br/>opening hours in UK time]
    B & S -- replaceState --> URL
```

Details and trade-offs: [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

**Role focus:** Front-End Engineer · **Stack:** React 19, JavaScript (JSX), SCSS (tokens + layers), hand-drawn SVG, Vite, Vitest + Testing Library, Playwright + axe-core, ESLint, Stylelint

## 🧩 The problem

People on low incomes pay the most to borrow. A family short of £500 before payday is often only a few taps away from a lender charging hundreds of pounds in interest, while the local credit union, which would lend the same £500 for about £36, is a website nobody can understand. The brief: make the true cost of borrowing obvious in seconds, make saving feel concrete, and make joining something you can finish on a phone at the bus stop.

## ✨ Features

- **Loan calculator** with the union's rate card (2%, 1.25% and 0.69% a month on the reducing balance), APR worked out from the monthly rate, a month-by-month schedule that reconciles to the penny, and a representative example checked by a test.
- **Cost ladder**: the same amount and term from four lenders: the union, a typical credit card (24.9% APR), an arranged overdraft (39.9% EAR) and a short-term lender **at the FCA price cap** (0.8% a day, total cost capped at 100% of the loan). Drawn as coin stacks in SVG, with a full table of exact figures for screen readers. When a card is cheaper, the site **says so** and explains who a credit-union loan still suits.
- **Affordability nudge**: optional income and outgoings, a plain-English "comfortable / tight / stretched" read-out, nothing stored.
- **Savings jars**: four goals (Christmas club, school uniform, rainy-day pot, holiday), weekly, fortnightly or monthly pay-days, amounts rounded up to the next 50p, a jar that fills with dashed progress marks, a passbook of milestones and an illustrative dividend.
- **Join**: a four-step application with an **error summary that links to each field**, inline errors tied with `aria-describedby`, focus moved to each step heading, a common-bond postcode check (fictional BK and EL postcode areas), age, email and UK phone validation, review step and a locally made reference. **No personal data ever goes in the address bar.**
- **Help**: searchable answers with topic filters and an empty state, and the rate table.
- **Live branch status** ("Open now until 4pm") worked out in UK time with `Intl`, correct across the clock change.
- **Shareable state**: loan and savings settings live in the address (`#/borrow?amount=1000&months=12`), read back defensively so a hand-edited link can never break the page.
- **Accessibility**: skip link, visible focus, landmarks, `aria-current` navigation, reduced motion honoured (the passbook "stamp" animation switches off), axe-clean on every page in light and dark.

## 🚀 Quick start

```bash
cd brackenmoor-credit-union
npm ci
npm run dev        # http://localhost:5173
npm test           # 51 unit and component tests
npm run build
PW_CHANNEL=chrome npm run e2e   # Playwright + axe, desktop and phone
```

## 📟 Example output

Real figures the site produces (from `npm test` and the running site):

| Borrow £500 over 6 months | Interest | Total repaid | Compared with the union |
|---|---:|---:|---:|
| Typical credit card (24.9% APR) | £33.22 | £533.22 | £2.36 less |
| **Brackenmoor Credit Union (2% a month)** | **£35.58** | **£535.58** | – |
| Arranged overdraft (39.9% EAR) | £50.81 | £550.81 | +£15.23 |
| Short-term lender at the FCA cap | £425.60 | £925.60 | +£390.02 |

- £1,000 over 12 months: 11 payments of £94.56 and a final £94.54, total £1,134.70 (26.8% APR).
- Over 12 months, £500 from a short-term lender at the cap hits the **100% total cost cap**: £500 of interest.
- Christmas club from 7 December 2026 with £60 saved: **£7.50 a week for 48 weeks** reaches £400 by 1 November 2027.

## 🏗 Project structure

```text
brackenmoor-credit-union/
├── src/
│   ├── App.jsx              # routes, page titles, focus management
│   ├── components/          # Layout (header, footer, logo), CostLadder
│   ├── pages/               # Home, Borrow, Save, Join, Help, NotFound
│   ├── lib/                 # loans, savings, membership, branch, money, router (pure JS)
│   └── styles/              # _tokens, _base, _layout, _components, _pages
├── tests/                   # Vitest unit + component tests
├── e2e/site.spec.js         # Playwright: axe on every page, light/dark, desktop/phone, main journeys
└── docs/                    # screenshots, ARCHITECTURE.md
```

## 🎯 Skills demonstrated

- **Product thinking:** a site built around one sharp idea (what borrowing really costs) and honest copy that builds trust.
- **Accessible forms:** GOV.UK-style error summary, field-level errors, focus management between steps, no data in URLs.
- **Data visualisation without a library:** an SVG coin chart with a text alternative and a responsive table that reflows on phones.
- **Correct money maths:** integer pence everywhere, schedules that reconcile to the penny, regulatory caps modelled and tested.
- **Design systems in SCSS:** tokens for colour and spacing, light and dark themes, two typefaces chosen for the audience (Atkinson Hyperlegible for reading, Bricolage Grotesque for headings).
- **Testing pyramid:** pure functions unit-tested, components tested through the DOM like a user, and real-browser journeys with axe on desktop and phone.

## 🧪 Running tests

```bash
npm run lint
npm test
npm run build
PW_CHANNEL=chrome npm run e2e
SHOTS=1 PW_CHANNEL=chrome npx playwright test -g screenshots   # refresh docs/*.png
```

## 📄 License

MIT. Brackenmoor Credit Union is not a real organisation and nothing typed on the site is sent anywhere. Other lenders' costs are illustrative calculations, not quotes.
