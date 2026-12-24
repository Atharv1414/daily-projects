# Architecture

```mermaid
sequenceDiagram
    participant V as Visitor
    participant W as Website
    participant A as API
    participant M as MongoDB
    V->>W: presses the lever on the drawing
    W->>A: POST /bookings (Idempotency-Key)
    A->>M: find_one_and_update an open bench with the skill,<br/>sorted by flexibility, then time
    alt a bench was open
        M-->>A: the bench, now booked
        A-->>W: ticket and code (shown once)
    else none left at that time
        A->>M: which times are still free?
        A-->>W: 409 with the free times
        W-->>V: buttons for each one
    end
    Note over W,A: Reply lost? The same key returns the same ticket.
```

## Decisions

### 1. The booking lives inside the bench

One document per volunteer per half hour, holding its booking or `null`. Taking a bench is therefore one atomic update. There's no second collection to disagree with, and no transaction, so it runs on a single MongoDB server. A validator refuses an open bench with somebody at it, or a booked one with nobody.

*Rejected:* a `bookings` collection beside the slots. It reads more naturally, but needs either a transaction (and a replica set) or code to clean up when the second write fails.

### 2. Least flexible first

Each slot stores how many skills its volunteer has. The query sorts on that, then on time. Equality fields come first in the index and the sort fields after them, so the first entry MongoDB reads is the answer. `patchwell report` compares this with first on the list and with the best arrangement possible.

*Rejected:* reshuffling existing bookings to fit a new one. It would serve more people, but the ticket says who you're seeing, and people come back for the same person.

### 3. Odds that admit how little they know

Each part's success rate is pulled towards its item's average, as if the item had already contributed eight attempts. The API sends the count and an 80% interval, and the page changes its wording under 20 attempts. The picture never shows 0 or 10 out of 10.

### 4. The ticket code comes from the idempotency key

A visitor who loses the first reply has to get their code on the retry, but the database should hold only hashes. So the code is derived from the request's random key. The browser still has the key, so the same code can be worked out again. The key is stored only as a hash too.

The code itself is short: ten birds and four characters, about 9 million combinations. A real deployment would need a limit on attempts.

### 5. Finishing a job is two writes, in a safe order

The ledger entry is written first, with the slot's id as its own id. If the server stops before closing the bench, the volunteer presses the button again, the second insert is refused as a duplicate, and the first outcome stands.

### 6. Drawings are data, and the list is the real control

Each drawing is a list of parts: a shape, how far it travels, and where its number goes. The component moves parts by `travel × open`, and CSS does the easing. A test checks that the ids match the API's and that no number leaves the frame.

The SVG is hidden from assistive technology on purpose. The parts are also a group of radio buttons written as symptoms, which is easier for everybody to answer. Pressing the drawing just picks one of them.

### 7. A native range input under the stretchy slider

The original React Bits slider rebuilds the control from `div`s. Here it is an `<input type="range">` that keeps its keyboard, touch and screen-reader behaviour, and only the rubber band at each end is added.

### 8. Search by word prefix

Notes are broken into words when they're written, and a search looks for words starting with what was typed, using the index. It works while typing and on mongomock.

*Rejected:* MongoDB's text index. It matches whole stems only, so "mot" finds nothing on the way to "moth".

## Tests

| Layer | What it holds |
|---|---|
| API (57) | Rules, properties, every endpoint, secrets never stored, contract up to date |
| Real MongoDB (10, in CI) | 40 visitors racing for 3 benches, one request sent 10 times at once, validators, index use |
| Web unit (46) | Drawings, wording, booking failures and retries, ticket, ledger, bench |
| Browser (12) | Axe on nine addresses in two themes, no sideways scroll at 320 px, the main journey, keyboard only |

## Known limitations

- **One shared bench code** for all volunteers, and no limit on wrong attempts.
- **Sessions are seeded.** There's no page for planning a team.
- **One job, one half hour.** A chair that needs a day in cramps is a conversation, not a booking.
- **The board doesn't update by itself** if two volunteers use it. An action on a stale job is refused and the board reloads.
- **Odds ignore who does the mending and how old the thing is.**

## Next steps

A page for planning teams, server-sent events for the board, and a waiting list for when a skill is full.
