# Architecture

```mermaid
flowchart LR
    subgraph generated["data.py — the Westmoor Trust, seeded"]
      B[920 bids over four years]
      G[203 grants with their restrictions]
      C[1,968 monthly cost lines]
    end
    subgraph bids["the bid question"]
      P[pipeline.py<br/>features, time split, triage rules]
      L[logistic.py<br/>IRLS, odds ratios, AUC, calibration]
    end
    subgraph money["the allocation question"]
      A[allocation.py<br/>min-cost max-flow + greedy baselines]
    end
    subgraph case["the business case"]
      F[finance.py<br/>NPV, IRR, payback, tornado, Monte Carlo]
      R[report.py<br/>findings.md + eight charts]
    end
    B --> P --> L
    G --> A
    C --> A
    P --> R
    A --> R
    R --> F
```

Two questions, one case. They are deliberately not coupled: the bid model knows
nothing about grants, and the allocation engine knows nothing about bids. They meet
only in `report.py`, where the recovery gap becomes an assumption in the financial
appraisal.

## Why the allocation is a flow problem

The obvious approach is a loop: for each month, for each cost, find a grant that will
pay for it. That is what the charity does, and it is what `greedy_allocation`
implements, because a business case has to be scored against the real alternative
rather than a straw man.

It is wrong in a specific, demonstrable way. A grant closing in February that only
funds staff, and a grant running to December that funds anything: charge January's
sessions to the flexible grant and February's staff cost has nowhere to go. There is
a test with exactly that shape, and the greedy rule leaves £5,000 behind on it.

Written as a graph the problem is standard:

```
source --(cost of each month and category)--> cost nodes
cost nodes --(if the grant covers that month and category)--> [monthly cap] --> [overhead cap] --> grant nodes
grant nodes --(what was awarded)--> sink
```

Maximum flow is the most that can be claimed. Capacities encode every rule, so there
is nowhere for a constraint to be forgotten:

| Rule | Where it lives |
|---|---|
| A cost cannot be claimed twice | capacity of the source edge |
| A grant cannot pay more than it awarded | capacity of the sink edge |
| Only eligible categories, inside the window | whether the edge exists at all |
| Overheads capped at a share of the award | a node between the overhead costs and the grant |
| Some funders cap the monthly claim | a node per grant and month |

Among the maximum flows, edge costs prefer grants that expire soonest, which keeps
flexible money available for later months. That is a tie-break, not a constraint: it
never reduces the total.

**Implementation choices**

- **Successive shortest paths with SPFA**, written out in about sixty lines. Costs on
  residual edges go negative, so Dijkstra with potentials would need a first
  Bellman-Ford pass anyway; SPFA keeps it to one readable loop.
- **Whole pence, as integers.** Floating-point capacities in a flow solver are a
  classic way to get an algorithm that almost terminates. Pence are exact.
- **Costs are bucketed by (month, category)** before the graph is built. Eligibility
  depends on nothing else, so the aggregation is lossless, and it takes the graph from
  1,968 cost nodes to 336. The real ledger runs in about six seconds.
- **The answer is checked by a second method.** A Hypothesis test builds small random
  instances, writes the same problem as a linear programme, hands it to SciPy's
  `linprog`, and asserts the two agree to the penny. A hand-written solver with no
  independent check is a liability.

## Why the bid model is fitted by hand

`logistic.py` is iteratively reweighted least squares with a tiny ridge term. It is
about eighty lines, and it exists because the business case has to be defensible to
a finance committee: the odds ratios, their confidence intervals and the separation
guard are all things a trustee can be walked through, and all of them would be
opaque behind a library call.

The modelling decisions that matter more than the algorithm:

- **The split is by time, not at random.** The model will be used on next year's
  bids, so it is scored on a year it has never seen — 652 bids to train, 218 to test.
  A random split would leak the funder relationship trend and flatter the result.
- **Withdrawn bids are not outcomes.** They are kept in the frame and flagged, but
  excluded from fitting: a bid pulled before the deadline says nothing about whether
  a funder would have said yes.
- **Only features known before submitting.** Nothing about the decision, the award or
  anything that happened afterwards.
- **Calibration is reported beside AUC.** A model used to allocate officer time has to
  be honest about its own confidence, not just rank well. The held-out calibration
  table is in the paper and the chart.

AUC on the held-out year is 0.68 — modest, and reported as modest. The case does not
need a brilliant model; it needs a ranking good enough that a fixed budget of officer
days spent top-down beats the same budget spent in the order the post arrives.

## Why two benefit streams, held apart

Recovery and released time are believed to very different degrees:

- **Recovery** is computed from the charity's own ledger against its own grant terms.
  The uncertainty is behavioural — will a funder accept a cost recoded after the
  event? — so the Monte Carlo haircuts it hard, to between 15% and 95%.
- **Released officer time** is only worth anything if the time is used. It is valued
  at £850 a day against a portfolio average of £12,224 a day, because the marginal
  bid is nothing like the average one.

Keeping them separate means a trustee who disbelieves one can still read the other.
The tornado chart then shows what everybody suspected: the recovery rate is the only
driver that changes the recommendation, which is why the first recommended action is
a pilot against one closed year rather than a build.

## Known limitations

1. **The charity is generated, not real.** The win model has a true shape that the
   analysis then recovers; real bid data is messier and the signal would be weaker.
   The generator's parameters are visible in `data.py`, which is the honest way to
   present a synthetic case.
2. **Allocation is monthly and retrospective.** It decides where to charge costs that
   have already been incurred. It does not plan delivery onto the money about to
   expire, which is where the larger prize probably is.
3. **No funder would accept unlimited recoding.** The model assumes any eligible cost
   can be claimed from any eligible grant; in practice funders expect consistency
   between the budget they approved and the claim they receive. The simulation's
   haircut stands in for this, but the pilot is what would settle it.
4. **Officer days are estimates**, not timesheets. The case is not sensitive to them.
5. **The financial case ignores tax and VAT**, both of which a real charity's finance
   director would raise within a minute.
6. **The triage rule would change behaviour.** If the charity stops writing bids to a
   funder, the relationship decays and next year's model sees fewer observations from
   that funder. Nothing here models that feedback.
