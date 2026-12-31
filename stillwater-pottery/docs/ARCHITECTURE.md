# Architecture

## The shape of it

```mermaid
flowchart TB
    subgraph web
      APP[App.jsx<br/>hash routing, state in the URL]
      PAGES[pages: studio, planner, glazes, diary]
      LIBF[lib/firing.js]
      LIBG[lib/glazes.js]
    end
    subgraph contract
      RULES[kiln-rules.json]
      CASES[firing-cases.json]
      LIB[glaze-library.json]
      DEMO[demo-diary.json]
    end
    subgraph api
      APPPY[app.py<br/>FastAPI routes]
      SVC[service.py<br/>studio rules]
      REPO[repository.py<br/>one conditional update per change]
      FIRE[firing.py]
      GLZ[glazes.py]
      DB[db.py<br/>validators, indexes, seed]
    end
    MONGO[(MongoDB 8)]
    APP --> PAGES --> LIBF & LIBG
    LIBF --> RULES
    FIRE --> RULES
    GLZ --> RULES
    FIRE -. generates .-> CASES
    GLZ -. generates .-> LIB
    DB -. generates .-> DEMO
    PAGES --> DEMO
    APPPY --> SVC --> REPO --> MONGO
    SVC --> FIRE & GLZ
    DB --> MONGO
```

## The heatwork model

A cone is a lump of ceramic that bends when it has absorbed enough heat *over time*.
Orton publish a table of bending temperatures, and every row of that table carries a
ramp rate, because the same cone bends lower when the climb is slower.

The model here is a single-Arrhenius integral over the programme:

```
phi = sum over minutes of exp(-Ea / (R * T))          T in kelvin, above a 500 C floor
```

Two choices make it useful rather than decorative:

1. **The activation energy is fitted, not physical.** `Ea = 1.44 MJ/mol` is far above
   any real bond energy. It is chosen so the model reproduces the rate dependence of
   the published tables: about 29 °C between a 15 °C/h and a 150 °C/h cone 6. Calling
   it an "apparent activation energy" and saying where the number came from is more
   honest than quoting a textbook figure that gives the wrong spread.
2. **Each cone's threshold is calibrated from the reference ramp**, not hard-coded. The
   model integrates a 60 °C/h climb to the cone's published temperature and records
   the heatwork that took. By construction, the standard ramp reaches exactly the
   published cone — and a test asserts that for all ten cones, so a change to the
   model that breaks the calibration cannot pass.

`cone_equivalent` then interpolates between bending points in log heatwork, which is
what gives the planner "6.59" rather than a bare "cone 6": the difference between a
glaze that has healed and one that has run.

**What the model does not know:** the kiln's thermal mass, the lag between the
thermocouple and the middle of a thick pot, element age, atmosphere, the cooling
curve (which matters a great deal for matt and crystalline glazes), and the fact that
cones from different makers bend differently. The footer of the site says so, in
those words, and tells members to pack a cone anyway.

## One rulebook, two implementations

The planner has to respond while a member drags a number, so the model runs in the
browser. The API has to be the authority for anything written down, so the model runs
there too. Two copies of a model is a liability.

The answer here is three files in `contract/`:

- `kiln-rules.json` — the only statement of cone temperatures, ramp limits, kiln sizes
  and booking rules. Neither codebase may hard-code a cone temperature.
- `firing-cases.json` and `glaze-library.json` — generated from the Python model, with
  expected results for six programmes and eight glaze pairs, plus every cone's
  calibrated threshold and the peak each ramp rate needs.
- Both test suites assert against those fixtures. If the JavaScript drifts, `npm test`
  fails; if the Python drifts, `pytest` fails on the committed fixture.

**Rejected:** generating the JavaScript from the Python (a build step nobody would run
and a file nobody would read), and calling the API from the planner on every keystroke
(a round trip per drag, and a site that stops working without a server).

## How a kiln cannot be overbooked

Each firing is one document holding `capacity_litres`, `booked_litres`,
`remaining_litres` and an array of bookings. A reservation is a single update:

```python
update_one(
    {"_id": firing_id, "status": "open",
     "bookings.member": {"$ne": member},
     "remaining_litres": {"$gte": litres}},
    {"$inc": {"booked_litres": litres, "remaining_litres": -litres},
     "$push": {"bookings": booking}},
)
```

The business conditions are in the filter, so the database arbitrates. A matched count
of zero means somebody else got there first, and only then does the service read the
firing back — purely to decide which of the three conditions to explain. One round
trip in the happy case; the right error message in the unhappy one.

`remaining_litres` is stored rather than computed as `capacity - booked` because
mongomock does not implement `$expr` in an update filter, and a plain comparison keeps
the laptop path and the server path identical. The cost is a redundant field that must
be kept in step, which is why a test asserts `booked + remaining == capacity` after a
run of bookings and cancellations.

**Idempotency** is a separate collection, `receipts`, keyed by the `Idempotency-Key`
header. A unique `_id` means the second copy of a request loses the race and reads the
first one's booking back, with `replayed: true` in the response so a client can tell.

**Rejected:** a transaction across two collections (needs a replica set, which neither
a laptop nor the CI service container provides); optimistic locking with a version
field (a retry loop where a conditional update needs none); and a unique index on
`bookings.reference`, because an empty array indexes as `undefined` and the second
firing with no bookings would be rejected as a duplicate — a sharp edge worth knowing
about, and the reason references are generated from `secrets` instead.

## mongomock, and the tests that need a real server

There is no MongoDB on a laptop here, so `make_client` falls back to mongomock and 81
of the 88 tests run anywhere. Seven are marked `mongo` and skipped without
`MONGO_URL`; CI sets it and runs them. They cover exactly what mongomock cannot do:

- `$jsonSchema` validators rejecting a bad firing and a malformed member reference
- `explain()` proving the `open_by_cone` and `booking_reference` indexes are used
- 24 concurrent bookings against a 220 litre kiln from 12 threads: exactly 20 succeed,
  `booked_litres` lands on 220.0, and 20 bookings are in the array
- the `$dateTrunc` aggregation agreeing, row for row, with the Python fallback that
  mongomock forces the laptop path to use

That last one is the honest part: a fallback nobody compares is a second
implementation waiting to disagree.

## Front-end decisions

- **State in the address.** The whole programme encodes as `p=120-60-30_600-100-0…`,
  so a member can send a firing to a tutor. Anything pasted in is clamped to the
  rulebook's limits before it reaches the model.
- **No UI kit, no CSS framework.** SCSS with tokens, drawn SVG for the kiln section
  and the graph. The palette is slate and porcelain so that a warm colour anywhere on
  the site means a real glaze.
- **The entrance animation moves, it does not fade.** A heading at 40% opacity fails
  colour contrast while it is arriving, and axe is right to flag it. Translating the
  block gives the same feel with nothing to apologise for.
- **The glaze wall is a table of buttons.** 529 of them at cone 6, each with a
  sentence for screen readers. It is a deliberate scroller: the page itself never
  scrolls sideways, which the e2e tests check by trying to scroll the window.

## Known limitations and next steps

1. **The website does not call the API yet.** It ships with a generated demo diary so
   the site works from a static host, and the booking form confirms without posting.
   Wiring it up is a `fetch` with the `Idempotency-Key` header and an error path for
   each of the three 409 cases; the contract is already shared.
2. **No authentication.** Members are a reference string, and the only protected
   endpoint is the staff status change, behind a hashed key compared in constant time.
   A real studio needs sessions and a member record.
3. **Cooling is not modelled.** For matt, crystalline and shino glazes the way down
   matters as much as the way up. The model stops at the peak.
4. **The layering model is a rule of thumb**, derived from flux and opacity, not
   chemistry. It is calibrated against what a technician would say, which is useful
   and not the same as true. Real studios learn it from test tiles — the obvious next
   feature is recording what actually came out, and comparing.
5. **The diary has no capacity by shelf height.** Litres is a crude proxy: a tall vase
   and four mugs are not interchangeable even at equal volume.
