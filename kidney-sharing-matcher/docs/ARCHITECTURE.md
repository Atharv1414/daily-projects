# Architecture

## The model

```mermaid
flowchart TB
    subgraph Domain
      P[Participant] --> CG[CompatibilityGraph]
      CG --> E[Exchange]
      E --> PO[Policy: goals in order]
      CE[Certificate]
    end
    subgraph Optimiser
      HM[HierarchicalMatcher] --> BB[BranchAndBound]
      BB --> SX[SimplexSolver]
      BB --> TR[TrioRules]
      BB --> EP[ExactPricing]
    end
    subgraph Verification
      CC[CertificateChecker]
    end
    HM --> CE --> CC
    SS[SchemeService] --> HM
    SS --> CC
    SS --> FP[FallbackPlanner]
    SS --> DB[(SQLite)]
```

Each pair, and each altruistic donor, is one entry in a graph. An arc means "this donor can give to this recipient". Every pair also has an arc to every altruist, which stands for "this donor gives to the waiting list". That one trick makes chains look like rings, so there is a single kind of exchange and a single optimiser.

The decision is a packing problem: choose exchanges, use nobody twice, and make the total as good as possible.

## Key decisions

### 1. Goals one at a time, not one weighted sum
The five goals could be folded into one by multiplying each by a large enough number. The multipliers would reach about 10¹⁵, which is at the limit of what a `double` can hold, and one rounding error could trade a transplant for a better age match. Instead each goal is solved alone and its result becomes a floor for the next. That costs five solves and is safe.

### 2. Floats suggest, integers decide
The simplex method works in floating point. Its answer includes a *price* for each person. If every possible exchange costs at least what it is worth, no set of exchanges can be worth more than all the prices added together. `ExactPricing` rounds the prices up to multiples of 2⁻²⁰, repairs any exchange that is still too cheap, and adds them up in 128-bit integers. Because values are whole numbers, a total below "best + 1" proves that the plan is best. A rounding error can therefore make the search longer, but cannot make the answer wrong.

*Rejected:* exact rational arithmetic throughout (slow, and the numbers grow without limit), and trusting a tolerance (no answer to "why not my patient?").

### 3. A checker that shares no code
`Kidney.Verification` has no reference to `Kidney.Optimiser`. It finds all exchanges again with three plain loops, recalculates what each is worth, and checks the inequalities. It is about 300 lines and has no clever parts. The service refuses to save a plan that fails.

*Limit:* both use `CompatibilityGraph`, so an error in the blood group or antibody rules would be in both. Those rules have their own tests.

### 4. Three things that made it fast
* **Trio rules.** Take three people who can all swap with each other. Half of each of the three swaps obeys "nobody is used more than once", yet adds up to one and a half exchanges. The rule "at most one chosen exchange has two or more of these three people" forbids it. These are known as subset-row cuts, and most pools now need no branching.
* **Tie-breaking.** Thousands of plans can be equally good, and the simplex method likes to land on a mixture of them. A tiny bonus per exchange, different at each attempt, nearly always leads to a whole plan. The bonuses add up to less than a quarter, so they cannot change a whole-number result.
* **Parity.** When the number of transplants T is settled, T = 2a + 3b fixes whether the number of three-ways b is odd or even. So "one fewer three-way" is impossible and need not be searched. One pool went from about 850 branches to one. The checker makes the same argument for itself.

### 5. Branch on a gift, not on an exchange
"Is this exchange used?" splits badly: *no* rules out almost nothing. "Does this donor give to this recipient?" splits evenly. An earlier version only barred what conflicted with the gift and did not insist on the gift itself. On one pool in the five-year simulation, an earlier goal held half an exchange in place, neither branch changed anything, and the search never ended. The gift is now a constraint with its own price, and that pool is a regression test.

### 6. Solve inside the write transaction
A run holds the database's write lock while it solves, normally well under a second. Nobody can be paused or withdrawn between being read and being matched. For a quarterly event this is a fair price for having no reconciliation logic.

### 7. Store the evidence
The run keeps the pool exactly as it was. A patient's record may change next week, and the proof must still be checkable next year. A trigger stops it being edited.

## Assumptions in the simulation

| Assumption | Value |
|---|---|
| New pairs / altruists each quarter | 45 / 6 |
| A chosen person cannot go ahead | 12% |
| A laboratory test rules out a match | 6%, plus up to 24% for the most sensitised |
| A waiting pair leaves for another reason | 10% a quarter |

These were set so that about half of the planned transplants are lost, as in the published history. Each random event depends only on who is involved and when, so all three policies meet the same luck. That makes the differences much more precise than comparing separate runs. The size of the gap between the UK order and "most transplants" depends on these values, so it is not evidence about the real scheme.

## Limitations

* Not for clinical use. There is no HLA-C, DQ or DP, no antibody strength, no donor kidney function, and no donor or hospital preference.
* One donor per patient, and rings of at most three.
* The scoring is the published 2013 version. The scheme has changed since.
* Made-up pools have more possible exchanges than the real ones did.
* Sensitisation is measured against 10,000 made-up donors.
* A single SQLite file suits one national service. Several servers would need PostgreSQL and an advisory lock for the run.

## Next steps

* Chains that continue after the operating day, with a donor who waits for the next run.
* Expected transplants as a goal, using each match's chance of failing.
* Several donors for one patient, which needs "at most one of these" as an extra rule and little else.
