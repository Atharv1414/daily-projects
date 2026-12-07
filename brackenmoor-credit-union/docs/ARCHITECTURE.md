# Architecture

```mermaid
flowchart TB
    subgraph Browser
        HASH[location.hash] -->|useSyncExternalStore| ROUTER[lib/router.js]
        ROUTER --> APP[App.jsx]
        APP --> PAGES[pages/*]
        PAGES --> LIB[lib/* pure functions]
        PAGES --> COMP[components/*]
        PAGES -->|history.replaceState| HASH
    end
    LIB -.->|tested by| UNIT[Vitest]
    PAGES -.->|tested by| RTL[Testing Library]
    Browser -.->|tested by| PW[Playwright + axe]
```

## Layers

| Layer | Files | Rule |
|---|---|---|
| Domain maths | `lib/loans.js`, `lib/savings.js`, `lib/membership.js`, `lib/branch.js`, `lib/money.js` | Pure functions, no React, money in integer pence. All business rules live here and are unit-tested. |
| Routing | `lib/router.js` | Hash routes read with `useSyncExternalStore`; shareable state written with `replaceState` so typing does not flood history. |
| Pages | `pages/*.jsx` | Own their form state, call the domain functions, never compute money themselves. |
| Components | `components/*.jsx` | Layout and the cost ladder SVG. |
| Styles | `styles/_tokens → _base → _layout → _components → _pages` | Tokens are CSS custom properties so dark mode is one media query. |

## Design decisions and trade-offs

| Decision | Chosen | Rejected | Why |
|---|---|---|---|
| Routing | Hash routes | History API paths, React Router | Works on any static host with no rewrite rules, and the site has five routes. |
| Money | Integer pence, round each month's interest, last payment clears the balance | Floating-point pounds | Schedules reconcile to the penny, which a test checks for six amount/term pairs. |
| Payday model | Equal capital repayments, 0.8% a day on the outstanding balance, capped at 100% | A single fixed "typical APR" | Ties the comparison to the real FCA rules a reader can look up, and shows the cap kicking in on longer terms. |
| Honesty | Cheapest-first ordering, with a note when a card beats the union | Always putting the union on top | A credit union's selling point is trust; hiding a cheaper card would undermine the whole page. |
| Chart | Hand-drawn SVG coins plus a table | A chart library | One chart, a very specific look, and the table carries the exact figures accessibly. |
| Personal data | Kept in component state only | Persisting the application in the URL or storage | Names, dates of birth and emails must never appear in addresses or logs. Loan and savings settings are not personal, so they are shareable. |
| Typefaces | Atkinson Hyperlegible (body), Bricolage Grotesque (headings) | A serif plus a sans | Hyperlegible was designed for low-vision readers, which suits an audience that includes older members. |

## Testing

- **Unit (Vitest):** APR maths, band edges and the legal cap, the representative example to the penny, schedule reconciliation (parametrised), payday cap, lender ranking, affordability bands, pounds parsing, pay-day counting, 50p rounding, jar levels, postcode normalising, common bond, step validation, branch hours across BST, router round trips.
- **Component (Testing Library):** routing and `aria-current`, unknown routes, address state read and written, invalid amount handling, the honesty note, the affordability check, goal switching, error summary links that move focus, a complete application, the postcode check, FAQ search and topics.
- **Browser (Playwright + axe):** every page in light and dark on desktop and a Pixel 7 profile with no axe violations, no sideways scroll and no page errors; loan comparison with reload from the address; a savings plan; the full application with a check that no personal data reaches the URL.

## Known limitations and next steps

- The rate card, dividend, membership numbers and the BK/EL postcode areas are invented.
- Other lenders' figures are simplified models (no card fees or promotional rates, overdraft daily compounding ignored).
- The application does not save progress; a real build would post each step to a back end with consent and resume links.
- No content management: copy lives in the components. A real union would want its staff to edit FAQs and rates.
- Welsh-language version and print styles for the repayment schedule are natural next steps.
