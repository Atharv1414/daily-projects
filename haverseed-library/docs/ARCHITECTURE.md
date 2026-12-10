# Architecture

## Overview

```mermaid
flowchart TD
    subgraph web [web: React]
      P[Pages<br/>filters and chosen batch in the address] --> A[api.js]
      P --> R[Rules that answer while you type<br/>sowing.js, crossing.js]
      P --> D[Seed drawings and tree layout<br/>SVG from data]
    end
    subgraph api [api: FastAPI]
      H[app.py<br/>routes, cards, error format] --> C[catalogue.py<br/>stock, germination, risk]
      H --> L[lending.py<br/>borrow, return, review]
      C --> G[lineage.py<br/>$graphLookup]
      C & L --> S[science.py<br/>pure functions]
    end
    A -->|/api| H
    C & L & G --> M[(MongoDB 8)]
    K[contract/examples.json<br/>recorded from the API] -. replayed by .-> web
    K -. must match .-> api
```

## The data model

A **batch** is one harvest of seed from one garden. Its `parent` is the batch it was grown from, so the batches of a variety form a tree whose root is the original gift. Everything else hangs off that: stock is packets in a batch, a loan line names the batch the packet came from, and a return creates a child batch.

| Collection | One document is | Rules held by the database |
|---|---|---|
| `varieties` | a variety: calendar, isolation distance, how its seed looks | `$jsonSchema` |
| `batches` | a harvest, with its germination tests embedded | `packets >= 0`; a packet is returned once (unique on loan + variety) |
| `loans` | a member's packets, lines embedded | unique on member + idempotency key |
| `allowances` | a counter per member and season | `used >= 0` |
| `members` | a person and the hash of their card | unique card hash |

Tests and loan lines are embedded because they are never read without their parent and are few. Batches are not embedded in varieties: a tree grows without limit and stock changes are concurrent.

## Decisions and trade-offs

### `$graphLookup` with a parent pointer
Alternatives for a tree in MongoDB are an array of ancestors in each document, a materialised path, or nested sets. An ancestor array makes both directions a simple indexed query, but repeats the whole line in every batch and has to be rebuilt if a librarian corrects a parent. With a single `parent` field a correction is one update, and `$graphLookup` fetches a line or a whole family in one round trip using the `children` index. Trees here have tens of nodes and up to 16 generations. For thousands of nodes per variety the 100 MB limit of the stage would matter and an ancestor array would be the better choice.

### Atomic steps instead of a transaction
A single MongoDB server has no multi-document transactions; they need a replica set. Lending therefore uses updates that are each safe alone, in an order that fails safely:

1. reserve allowance: `{used: {$lte: limit - n}}` with `$inc`
2. take each packet: `{packets: {$gt: 0}}` with `$inc: -1`
3. insert the loan

A failure in step 2 or 3 gives back what was taken. A crash between steps can strand a reserved packet, which a stock check finds. It cannot lend a packet that is not there. On a replica set I would put the three steps in one transaction and keep the conditions.

CI runs 40 borrowers against 7 packets, 30 parallel requests from one member, and 20 copies of one request, on MongoDB 8.

### Idempotency keys belong to a basket
The website makes a key when the basket is first submitted and keeps it until the basket changes. Pressing the button again after a lost connection returns the first loan. Reusing a key for different seeds is refused, not silently answered.

### Two rules exist twice, on purpose
How many seeds to sow, and whether seed has crossed, are calculated in the browser too, because a form that answers while you type teaches the rule. The API's answer is the one that counts. Both implementations are tested on the same 29 cases in the contract file.

### One recorded contract
`haverseed export-contract` starts a seeded API and records its answers. The website's unit and browser tests replay that file, and an API test fails if the file is out of date. This catches a renamed field without running both halves together. It does not replace a test of the two deployed together.

### The catalogue is sent whole
Twenty-four varieties are a few kilobytes, so the browser filters them, instantly. The counts on the crop buttons need the full list anyway. At a few thousand varieties this would move to the server.

### Seed ages slowly, then quickly
Germination is carried forward from the last test as `rate * 2^-(t/h)^2`, where `h` is the half-life of the crop. Real viability curves are S-shaped; a plain exponential would write off good two-year-old seed. The half-lives are rounded typical values for seed kept dry indoors, not measurements. The page always shows the test behind the number, with the low end of its 95% Wilson interval.

### Cards
The card number is the only credential, as in a small library. Only its SHA-256 hash is stored, it is kept in session storage, and it never appears in logs or addresses. That is enough to borrow beans. Anything more valuable needs real accounts, rate limiting and a slow password hash.

## Front end

- **Seeds are drawn from data.** Shape, two colours and a pattern come from the API; the markings are generated from the variety's name, so each variety always looks the same.
- **Tree layout:** time is the horizontal axis. Each line that ends gets a row and a parent sits midway between its first and last child. That is simpler than a general tidy-tree algorithm and cannot overlap, because children are always later than parents.
- **Nodes are buttons** with a full text label, and the line of the chosen batch is also written out as a list, so the picture is not the only way to read it.
- **Address as state:** filters and the chosen batch are in the URL. The basket is in local storage and follows you between tabs.

## Known limitations

- No page creates members or varieties; they are seeded.
- The demo date is fixed at 13 March 2027 so that the recorded contract stays valid. Set `HAVERSEED_TODAY=real` for today's date.
- The in-memory database (mongomock) does not check validators or run real concurrency. Those tests need `MONGO_URL` and run in CI.
- Crossing is judged by distance and protection only. Flowering dates, hedges and wind direction matter too, which is why a librarian has the last word.

## Next steps

1. Reminders in September to members with seed still out.
2. Suggest a guardian for each variety at risk, from the gardens that have grown its crop well.
3. Move lending into a transaction when the database is a replica set.
