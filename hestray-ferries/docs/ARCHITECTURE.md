# Architecture

```mermaid
sequenceDiagram
    participant B as Browser
    participant A as API
    participant D as MySQL
    B->>A: POST /sailings/{code}/fit (nothing is saved)
    A-->>B: fits, lane, the whole deck to draw
    B->>A: POST /bookings + Idempotency-Key
    A->>D: SELECT sailing … FOR UPDATE
    A->>D: seen this key before?
    A->>D: read confirmed bookings
    A->>A: pack again
    alt fits
        A->>D: move lanes, insert booking, save answer under the key
        A-->>B: 201 with reference and code
    else taken meanwhile
        A-->>B: 409, the deck is drawn again
    end
```

## The packing problem

Each lane has a length and a ceiling. Each vehicle has a length, a height and one of three journeys: first leg, second leg or both. The ship has one ramp, so a lane is a stack.

**Why the loading order isn't a constraint.** Load through vehicles first, then those for the middle port. When the second group leaves, those joining take the same space. Nobody is ever blocked, whatever the lanes. So the order can be worked out afterwards, and the only question is which lane each vehicle goes in: on both legs, each lane's vehicles must fit its length. A property test checks the claim by looking for any vehicle with somebody between it and the ramp.

This holds for two legs. With three, a vehicle could join in the middle and leave after somebody deeper, and order would matter again.

**Three steps.**

1. Leave everybody where they are and try the new one. If that fails, deal everybody out again, biggest first. This answers most questions in microseconds.
2. Start from an arrangement that sticks out and make the swap that helps most, up to 1,200 times. This finds tight fits quickly but can't prove that none exists.
3. Search every arrangement, skipping dead ends. This can prove there is no place, within 4,000 steps.

I first wrote only 1 and 3. On nearly full decks the search ran out of steps in most of the cases that reached it, at about 120 ms each: looking systematically is a poor way to find a needle. Adding step 2 cut the 99th percentile by about half and settled most of them.

If all three fail without proof, the answer is `unsure`, and the customer is offered standby. It is never shown as a certain no in the data.

*Rejected:* a solver library (OR-Tools would do this well, but it is a large dependency for four lanes); rounding lengths to half metres (wastes about seven metres a sailing).

## Concurrency

Bookings for one sailing take turns by locking its row. Two sailings never wait for each other. The isolation level is `READ COMMITTED`, so after waiting for the lock a request sees what the previous one wrote. Under MySQL's default, `REPEATABLE READ`, a plain read could still show the deck as it was before.

The pack runs while holding the lock: normally well under a millisecond, 92 ms at worst. That is acceptable for a ferry. For a ticket rush I would pack outside the lock and check a version number.

An idempotency key is saved in the same transaction as the booking. Six identical requests at once give one booking and six equal answers.

## Database

- `CHECK` constraints repeat the rules that matter: get on before you get off, and only a confirmed vehicle has a lane.
- **A mistake a test caught:** `length_cm > 0` lets a missing length through, because comparing with NULL is *unknown* and a CHECK only rejects *false*. The constraint now says `is not null` as well.
- The index on sailing, status and id serves both the deck and the standby queue in order.
- "How full is each day" counts the fullest leg of each sailing with `ROW_NUMBER`, because a boat that is full for the first forty minutes is full.

## Front end

- **The browser never decides.** It sends measurements and draws the answer. The limits it checks for instant messages are compared with the API's in a test.
- **The last answer stays until the next one arrives,** so the deck doesn't blink while somebody types. The booking button is off during that moment.
- **A refusal and a lost connection are different.** After a lost connection the same key is sent again, because the booking may have gone through. After a refusal a new key is used.
- **The letter on each vehicle** repeats what its colour says.
- One front-page question looks at dozens of sailings to find an interesting one, so its answer is kept for five minutes.

## Known limits

- Vehicles all count as one lane wide, and weight and balance are ignored. A real ship needs both.
- A vehicle's lane can change until loading, so the site says so. A customer who wrote down "lane 3" may be told otherwise.
- There is no crew screen, no payment and no email.
- The booking code is the only key. Long codes make guessing impractical, but there is no limit on attempts.
- SQLite is for trying it out. The locks only mean something on MySQL.

## Next steps

1. Weight on each side of the ship as a second limit.
2. A loading list for the crew, in driving-on order.
3. Limits on failed code attempts.
