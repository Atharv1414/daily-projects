# Architecture

## Overview

```mermaid
flowchart TB
    subgraph Browser
        H[location.hash] --> RT[router.js: useRoute, replaceQuery]
        RT --> APP[App.jsx: route table, titles, focus]
        APP --> PAGES[pages/*]
        PAGES --> CTX[BasketProvider: useReducer]
        CTX <--> STORE[(localStorage<br/>slug, finish, size, qty only)]
    end
    subgraph Pure logic, no React
        COL[colour.js] --- CAT[catalogue.js]
        CALC[calculator.js] --- CHK[checkout.js]
        BSK[basket.js]
    end
    PAGES --> COL & CAT & CALC & CHK
    CTX --> BSK
    PAGES --> CMP[components: FanDeck, RoomPreview, TinStack, Chip, bits/*]
```

Everything that can be wrong in a number lives in `src/lib/` as plain functions with no React, which is where most of the tests point. Pages compose them; components draw.

## The light model

```mermaid
flowchart LR
    HEX[Paint hex] --> LIN[sRGB → linear]
    SCENE[aspect · time · bulb] --> K[kelvin + level]
    K --> BB[black-body RGB<br/>normalised to 6500 K]
    BB --> AD[partial adaptation<br/>35% of the cast remains]
    LIN --> MUL[multiply per channel × level × surface shade]
    AD --> MUL
    MUL --> OUT[linear → sRGB → hex]
```

- **Aspect and time** set a colour temperature and a light level (north 7,500 K at 72%, south 5,200 K at 100%, evening lamps 2,700 K or 4,000 K at 62%).
- **Black body**: Tanner Helland's curve fit from kelvin to RGB, converted to linear light and divided by the 6,500 K value, so overcast daylight is neutral.
- **Adaptation**: human vision corrects most of a colour cast. Applying the full cast looks absurd (orange rooms at night); applying none hides the effect the customer needs to see. 65% adaptation was chosen by eye so the shift is visible but plausible; it is a guide, which the page says.
- **Surfaces**: the three walls get different shade factors (the window wall and side wall are darker than the back wall), so the room reads as 3D without a renderer.

## Key decisions and trade-offs

| Decision | Chosen | Rejected | Why |
|---|---|---|---|
| Room preview | Hand-drawn SVG polygons recoloured by the light model | WebGL/three.js scene; photos with a colour overlay | SVG is light, accessible as one `role="img"` with a description, and deterministic for tests. Photos would be stock imagery (not allowed here) and overlays do not model light. |
| Colour maths | Linear-light multiply + partial adaptation | Full CIECAM02 appearance model | CAM02 is more accurate but far heavier to explain and test; the simple model gets the direction and rough size of the shift right, which is what helps a customer choose. |
| Tin choice | Exact unbounded-knapsack DP over quarter litres, ties to fewer tins | Greedy "largest first" | Greedy is wrong surprisingly often: for 4 L of Chalk Matt, "largest tin that fits, then fill up" buys 2.5 L + 1 L + 1 L for £94, while one 5 L tin costs £82. The DP is tiny (a few hundred cells) and is checked against brute force in tests. |
| State | URL for anything shareable (filters, room size, light settings, comparisons); `localStorage` for the basket | A global store library | Shareable state belongs in the address; the basket is private to the device. A reducer in context is enough for one basket. |
| Routing | Hash routes with `useSyncExternalStore` | React Router | No server rewrites needed on static hosting; about 50 lines. Query updates use `history.replaceState` so typing does not create history entries. |
| Prices | Re-derived from the catalogue every time a line is added or loaded | Trusting the stored price | A shop must never trust a client-side price. A tampered `localStorage` price is ignored (tested). |
| Text on colour | Names printed on the card under the swatch | Text on the paint with black or white ink | Some mid tones (Tidewrack at 4.05:1 and Slipway at 4.17:1 with the better ink) fail 4.5:1 with both inks. A real colour card prints names in the margin for the same reason. |
| Motion | Two React Bits components (CountUp on the litres, AnimatedContent on the feature tiles) and a CSS transition on the fan | Background effects, parallax | Motion only where it explains something (the litre figure changing as you type). Everything stops for `prefers-reduced-motion`, and nothing is hidden unless the script that will reveal it is running. |
| Delivery date | Computed from Europe/London wall-clock time via `Intl` | The visitor's local time | The 2pm cut-off is the warehouse's, not the visitor's; tested across GMT and BST. |

## Accessibility

- Skip link; focus moves to `<main>` after each navigation and `document.title` changes.
- The fan deck's blades are real links with accessible names; focus lifts a blade exactly as hover does, and a live caption names it.
- Segmented controls are radio groups styled as buttons, so arrow keys work natively.
- Forms: visible labels, inline errors tied with `aria-describedby`, `aria-invalid`, and an error summary that takes focus after a failed submit (in an effect, so it never steals focus mid-typing; a test caught exactly that bug when it used `requestAnimationFrame`).
- axe runs on nine routes in light and dark, on desktop and a phone viewport, in CI.

## Known limitations and next steps

- The light model is a teaching approximation; it ignores the colour of reflected light from floors and neighbouring walls, and sheen.
- Screen colours vary by device; the site says so and pushes tester pots.
- No real payment or stock; a real build would put prices, stock and order creation behind an API and verify totals on the server.
- Bank holidays are not modelled in the next-day date.
- The catalogue is static data; a CMS or API would feed it in production.
