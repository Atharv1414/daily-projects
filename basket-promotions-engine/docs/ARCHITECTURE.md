# Architecture

## Shape

```mermaid
flowchart TB
    subgraph Core["Promotions.Core (no I/O, no packages, no clock)"]
        B[ProblemBuilder<br/>eligibility, law, group identical units] --> G[BundleGenerator<br/>every way to use each offer once]
        G --> O[OfferOptimiser<br/>one solve per basket offer]
        O --> C[ComponentSolver<br/>dynamic programme]
        O --> S[ConstrainedSearch<br/>branch and bound]
        O --> P[PennyAllocator<br/>exact split per item]
        P --> R[RefundCalculator]
    end
    API[Promotions.Api<br/>minimal API, API keys, two roles] --> Core
    CLI[Promotions.Cli<br/>demo, simulation] --> Core
    API --> DB[(SQLite<br/>catalogue versions, receipts, returns)]
```

The core takes a catalogue, a basket and a date and returns a priced basket. It never reads a clock or a database, so the
same inputs always give the same receipt. Refunds depend on that: they price old baskets again.

## How the best combination is found

Picking offers is a **packing problem**. Each unit can be used by one offer at most, offers overlap, and every use of an
offer is a "bundle" with a saving. In general this is NP-hard, so the design is about making real baskets easy.

1. **Group what cannot be told apart.** Two units with the same price, the same legal floor and access to the same offers
   are one class. Six yoghurts become "class 4, count 6", not six decisions.
2. **List the bundles.** Any that save nothing or break a price floor are dropped here, so the solver never sees them.
3. **Split into components.** Offers that share no items are solved apart. Toothpaste never makes lunch harder.
4. **Dynamic programme on remaining stock.** The state is how many of each class are left, packed into one 128-bit number
   with a spare guard bit above each field. Checking that a bundle fits is one subtraction and one mask. Classes are
   finished in order, so a state looks only at bundles that start at its lowest class.
5. **Usage limits are stock too.** "Once per basket" becomes a pretend item with a count of one. No special case.

### Offers on the whole basket

These pull against item offers: every penny a multibuy saves is a penny less towards "spend £20", and is itself worth less
under "10% off". The engine solves once per basket offer.

* **Percentage off.** The total saving is `D + floor(P% of (E - e))`, where `D` is the item saving, `e` the part of it on
  qualifying goods and `E` their shelf price. `D` is a whole number of pence, so this equals the floor of something linear
  in `D` and `e`. Giving each bundle the value `100 D - P e` and maximising is therefore exact, rounding included.
* **Minimum spend.** This adds a limit on `e`. The unlimited answer is tried first and is usually fine. If it breaks the
  limit, branch and bound runs, using the unlimited optimum of what is left as its bound. That bound is tight, so few
  nodes are visited.

## Decisions

| Decision | Instead of | Why |
|---|---|---|
| Own exact solver | An integer programming library | Baskets are small and the structure is known. A median of tens of microseconds, no native dependency, and it can be read in an afternoon. |
| Work limits with a stated gap | Running until done | A till cannot wait. When a limit is hit the answer is never worse than catalogue order, and the reply says how far off it could be. |
| Whole pence, `long` | `decimal` pounds | Every split must add up exactly. Largest-remainder allocation makes that a property, not a hope. |
| Law as dated tables | `if (nation == ...)` in each offer | Wales, Scotland and England changed on three different days. Old receipts must still be priced under the old rule. |
| Catalogue versions are append-only | Editing offers in place | A refund next month needs the offers from the day of sale. Going back means publishing the old one again. |
| `If-Match` on publish | Last write wins | Two people editing prices at once is normal. The second is told, not ignored. |
| Return written inside one `BEGIN IMMEDIATE` transaction | Read, work out, then write | Two tills can scan the same receipt together. A primary key on (receipt, item) backs it up. |
| SQLite | A server database | It runs from a clone with no setup. One writer at a time is the limit, and `Database` is the only class that would change much. |

## Refund rule

For a change of mind, the refund is what was paid, less what the kept items would have cost by themselves that day, less
anything already refunded, and never below zero. For faulty goods it is the share actually paid. The last return always
clears the balance, so bringing everything back pays back every penny in any order. A test walks 150 baskets through
random orders to check.

## Limits

* At about 40 items with many overlapping offers, a small share of baskets reach the work limit (figures in the README).
* Only one basket offer can apply. Stacking coupons would need a rule about order.
* The law is simplified: no small-shop exemption, no transition stock, no check on where goods are displayed.
* The demo API keys are public and only fit for a demo.
* Prices are in pounds, with VAT included and not itemised.

## Next steps

* Reuse solved components between basket offers when their weights match.
* Tighten the fallback bound with a linear relaxation.
* Sign receipts, so a return can be accepted by a shop that is offline.
