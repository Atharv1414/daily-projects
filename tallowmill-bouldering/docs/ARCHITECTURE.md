# Architecture: Tallowmill Climbing Centre

## Overview

```mermaid
flowchart TB
    subgraph Browser
        H[Hash router<br/>useSyncExternalStore on hashchange] --> P[Page components]
        P --> C[SVG components<br/>WallMap, WallProfile, GradePyramid]
        P --> L[Pure modules<br/>wall.js, logbook.js, booking.js]
        P -- replaceState --> H
        L <--> S[(localStorage: logbook only)]
    end
```

There is no back end. The wall data is generated from a fixed seed, booking availability is derived from a hash of date and time, and the logbook lives in `localStorage`. That makes the site honest about being a demo, and it keeps it static, so it can be hosted anywhere.

## Decisions and trade-offs

| Decision | Chosen | Rejected | Why |
|---|---|---|---|
| Routing | Hash routes with a 40-line router on `useSyncExternalStore` | React Router; history routes | Works on any static host with no rewrite rules. Filters use `replaceState`, so typing in the search box does not flood history. |
| Wall data | Seeded generator (mulberry32) producing holds with coordinates | Hand-placed JSON | 51 problems × 5 to 11 holds is too many to place by hand. A seed keeps the site, tests and screenshots identical. A real centre would export this from its setting app. |
| Wall map accessibility | SVG as a single `img` with a changing label; the problem list is the control | Making every hold focusable | Hundreds of focus stops would be useless. The list gives the same choice with keyboard and screen reader, while the picture shows where things are. Clicking holds still works for pointer users. |
| Shareable state | Filters and selected problem in the query | Component state only | "Try CV-08" is something climbers actually send each other. |
| Money | Integer pence, formatted at the edge | Floats | £13.50 × 3 must be £40.50 exactly. |
| Dates | Everything keyed to `Europe/London` through `Intl` | The visitor's local date | The centre's day is what matters. A test covers 23:30 UTC in June, which is already tomorrow in London. |
| Availability | Deterministic pseudo-occupancy per date and time | Random numbers | Stable between reloads and in tests; busier at peak, like a real wall. |
| Motion | Two React Bits components, adapted: SpotlightCard (pointer and focus spotlight on cards) and FadeContent (one-time reveal) | Animated backgrounds, WebGL | Motion should not compete with the wall map. Both skip animation entirely under `prefers-reduced-motion`, and content is never hidden when motion is off. |
| Styling | SCSS layers (tokens, base, layout, components, pages), custom properties for themes | CSS framework | A design specific to the subject; dark mode is just a token swap. |

## Testing strategy

- **Unit (Vitest):** data invariants (every hold inside its section, top above start, grades belong to their circuit), filtering, logbook rules (same-day replacement, best result, pyramid, CSV quoting, corrupt storage), booking rules (UK time, sessions, Christmas, pence maths, 10 parametrised validation failures, opening status).
- **Component (Testing Library):** URL-driven filters, choosing and logging a problem, empty states, the logbook clear confirmation, the error summary, and the 404 page.
- **End to end (Playwright, desktop and Pixel 7):** axe and no-sideways-scroll checks on 7 page states in both themes, plus two complete journeys.

## Known limitations and next steps

- Availability is simulated. A real version would read sessions from an API and hold a place while the form is filled in.
- The logbook does not sync between devices; an account would be needed for that.
- Hold shapes are ellipses. A setting app could export real hold outlines and photos.
- Hash URLs are less tidy than path URLs. A host with rewrite rules would allow `/wall?circuit=blue`.
