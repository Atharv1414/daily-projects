# Architecture

```mermaid
flowchart TB
    URL["Address bar<br/>#/plots/3?d=longhouse&b=3&day=80&t=840"] --> R[router.js<br/>useSyncExternalStore on hashchange]
    R --> P[Pages: Home · Plots · PlotDetail · Guide · Enquire · NotFound]
    P --> C[config.js<br/>parse + repair query]
    C --> SS[sunStudy.js<br/>scene, shadows, day profile, BRE test]
    SS --> SUN[sun.js<br/>NOAA solar position, UK clock]
    SS --> G[geometry.js<br/>hull, point-in-polygon, box shadow]
    C --> CO[costs.js<br/>budget, SDLT, PV, stage payments]
    P --> SL[shortlist.js<br/>localStorage, try/catch]
    P --> EQ[enquiry.js<br/>validation, reference]
    D[(data/: plots, designs, site)] --> P & SS & CO
```

Everything is client-side: React 19 with plain JavaScript, SCSS and hand-drawn SVG. No UI kit, no chart library,
no network calls.

## Decisions and trade-offs

**Hash routing with state in the address.** A configured house on a plot (`d`, `b`, `s`, `turned`, `pv`, `day`, `t`)
is the thing people will want to send to a partner or a mortgage broker, so it lives in the URL. Filters on the plots
page do too. Hash routes work on any static host with no rewrite rules. The configurator writes the query with
`history.replaceState`, so dragging the time slider doesn't fill the back button with hundreds of entries. Anything
read from the address goes through `configFromQuery`, which repairs unknown designs, impossible bedroom counts and
out-of-range numbers instead of crashing.

**Real solar geometry, simple buildings.** The sun's position uses the NOAA low-precision formulas, checked in tests
against published London sunrise, sunset and midsummer elevation (within two minutes and 0.1°). UK clock time is
converted to UTC with `Intl` so British Summer Time is right. Buildings are boxes at an effective height halfway
between eaves and ridge, and shadows are the convex hull of each box's footprint and its displaced copy. That is the
usual simplification in early-stage sunlight studies; it overstates shadow slightly at the gable ends and ignores
roof shape. A ray-traced model would be more exact and far slower; this runs a full day (144 time steps × ~500 sample
points × ~8 shadow polygons) in under 10 ms.

**Measure what buyers feel.** The first version reported only the BRE garden test (half the garden with 2+ hours of
sun on 21 March). Every plot passed with every design, because the gardens are deep, so the number didn't help anyone
choose. The terrace metric (the 4 m strip behind the house) separates options clearly: on plot 3, a north-facing
garden, a 3-bed Long House across the plot leaves the terrace about 1.8 hours of sun on 21 March, and the same house
turned gable-on gives about 5.7. The BRE result is still shown because planners use it.

**Neighbours are assumed built.** Every adjacent plot is modelled with a typical two-storey house, whether it is sold
yet or not, because buyers should judge the garden they will have in five years, not the empty field next door.

**Costs as transparent arithmetic.** The budget is a list of named lines that add up to the total (a test checks this
for every design). Plot SDLT uses non-residential rates because a bare plot has no dwelling on it. The CIL self-build
exemption is shown as a saving rather than silently left out, because it is lost if the claim is late.

**Accessibility built in, then checked.** Plots on the site plan are focusable buttons with full names and hatching
as well as colour for status. Route changes move focus to the page heading. The enquiry form uses an error summary
with links to each field, `aria-invalid` and `aria-describedby`. Playwright runs axe on every page in light and dark,
on desktop and phone, and fails on any sideways scroll.

## Limitations
- Flat ground is assumed; plot 11's gentle fall is not modelled.
- Trees (the TPO ash on plot 7) and the hedge's seasonal leaf cover are not modelled; the hedge is a 2.2 m box.
- Build rates are single numbers per specification; a real quantity surveyor's estimate would vary by design detail.
- PV yield uses an orientation factor against a south-facing 35° roof and ignores shading of the roof itself.

## Next steps
- Export the configuration and sun study as a one-page PDF for a mortgage broker.
- Show the sun study as an animation through the day, respecting reduced motion.
