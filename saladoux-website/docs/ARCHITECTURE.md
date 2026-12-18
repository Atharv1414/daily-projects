# Architecture

## Layers

```mermaid
flowchart TB
    subgraph lib["src/lib (no React, unit-tested)"]
        cafe[cafe.js: content]
        bowl --> cafe
        plans --> hours
        slots --> hours
        basket --> bowl
        basket --> plans
        bowlArt
    end
    subgraph react["React"]
        store[store.js: useSyncExternalStore] --> basket
        pages[pages/*] --> store
        pages --> lib
        Bowl[components/Bowl] --> bowlArt
        bits[components/bits/*]
    end
    router[router.js: hash + query] --> App --> pages
```

Every rule a customer could argue with (what a bowl costs, which diets it suits, which collection times are possible, which dates a plan covers) is a plain function in `src/lib`. Pages only display what those functions return, so the builder, the order page and the confirmation cannot disagree, and most tests need no browser.

## Decisions

**Content separate from code, with its source marked.** This is a concept for a real café, so it must never pass off a guess as fact. `cafe.js` marks each value `CONFIRMED` (from Saladoux's Instagram or Google listing) or `SAMPLE`. Diet labels are exactly the café's own (vg) and (gf): the site never infers "vegetarian" or "dairy-free" from a dish's name. The notice at the top of every page is driven by an `UNOFFICIAL` flag as well as `SAMPLE_CONTENT`, so it cannot be switched off by confirming prices alone. Because the site is not run by the café, its phone number and WhatsApp link are placeholders from Ofcom's drama range, and a unit test fails if real-looking contact details come back.

**Pre-orders go where the café already takes them.** Saladoux's Instagram says "WhatsApp for pre-orders". Rather than invent an ordering backend, the site validates the order and writes one clear message (items, total, collection day and time, name, phone, notes) for the customer to copy and send through the café's own WhatsApp link. The café gets structured orders with no new system to run.

**The bowl is the product.** A bowl is `{ size, salads, proteins, sides }`; the salads come dressed, so there is no dressing step. `toggleSalad` refuses a salad past the size's limit, and `setSize` keeps the first salads that still fit when someone downsizes. A bowl carries a label only if every part carries it: adding harissa chicken visibly removes (vg).

**Drawn, not photographed.** The bowl is SVG, drawn as one of Saladoux's kraft takeaway bowls: one wedge per slot, filled in the salad's colour with seeded speckles for texture, empty slots dashed, and proteins as scattered pieces. It costs no image downloads, redraws instantly on every choice, and works in dark mode. The same component draws the hero, the order lines, the About page and the 404 page.

**Exeter time everywhere.** `hours.js` reads the date and minute in `Europe/London` with `Intl.DateTimeFormat`. The open-now label, the collection days (open days in the next week) and times (every 15 minutes, starting 20 minutes ahead on the day, last one 15 minutes before closing) and lunch-plan dates (two days' notice, chosen days, Tuesday to Saturday only) all use it, so a visitor in another time zone, or on the day the clocks change, sees the café's real times.

**Skipped weeks do not cost lunches.** `schedule()` walks forward day by day, collecting chosen weekdays and passing over skipped weeks and closed days until the paid number of lunches is reached.

**One order store outside React.** The order is a reducer wrapped in a small store that React reads through `useSyncExternalStore`, so every page shares it without a provider. It is saved to `localStorage` inside `try` blocks, because private windows and embedded previews can refuse storage.

**React Bits, adapted rather than copied.** Twelve components, each changed to respect `prefers-reduced-motion` with no hidden first frame, to keep one accessible name for split or circular text, and to avoid React state on pointer moves. `ClickSpark` uses one fixed canvas for the whole page and sparks from the middle of a button pressed by keyboard. `TiltedCard` only moves for a mouse, never for touch.

## Limitations

- There is no server. The customer sends the WhatsApp message, slots are not capacity-checked, and nothing is paid online.
- The counter changes daily; the site shows a recent one, not today's.
- Allergen information is a general notice, not a per-dish list. That must come from the kitchen.
- The map is a sketch, to avoid loading a third-party map service.
