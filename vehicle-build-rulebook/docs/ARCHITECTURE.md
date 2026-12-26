# Architecture

## The parts

```mermaid
flowchart TB
    subgraph Domain
      Parser --> Rulebook
      Rulebook --> Evaluator
    end
    subgraph Logic
      Encoder --> CNF[(Clauses)]
      CNF --> Solver
      CNF --> Counter
      Solver --> ProofLog --> Checker
      CNF --> Checker
    end
    subgraph Questions
      Analyser --> Report --> CLI
    end
    Rulebook --> Encoder
    Solver --> Analyser
    Checker --> Analyser
```

| Layer | Knows about | Does not know about |
|---|---|---|
| `rulebook`, `parser` | options, rules, dates | logic solving |
| `encoder` | both sides: turns rules into clauses | how clauses are solved |
| `solver`, `proof`, `counter` | variables and clauses | vans |
| `analysis`, `report` | the questions and how to word the answers | solver internals |

## Decisions

### One literal per rule
Each rule gets a literal that is true exactly when the rule holds. Assume it to enforce the rule, leave it out to drop the rule, assume its opposite to look for a vehicle that breaks it. Reasons, redundancy and date comparison are all that one idea used three ways, with no re-encoding.

*Rejected:* rebuilding the formula for each question. It is simpler, but it throws away everything the solver has learnt.

### Two encodings side by side
Live guidance never needs to know which rule is to blame, so it uses a formula where the rules are simply compulsory. Reasons use the labelled one. This costs memory and a second encoding pass (92 ms for both on the large book) and makes the common question faster.

### Mass limits as a decision diagram over families
"All options together weigh at most 760 kg" is not a natural clause. The encoder walks the families in order and creates a node for each remaining budget. Budgets that allow the same choices share one node. Working a family at a time, not an option at a time, uses the fact that only one engine is ever picked.

*Rejected:* an adder circuit, which is small but gives the solver almost nothing to propagate. Also a separate arithmetic check beside the solver, which would make proofs much harder to check.

### Say only as much as the question needs
A limit that is only ever enforced needs "node true, so its child is true" and not the reverse. Helper variables also never need a decision of their own, because the options settle them. Together these cut guidance from 104 ms to 14.5 ms and the median reason from 25.7 ms to 7.3 ms.

This is easy to get wrong. The counter needs the exact version, because a helper with two possible values counts every vehicle twice. The brute-force tests caught me breaking exactly that. The encoder now forces exact helpers in counting mode.

### Counting by mass
A mass limit connects every option to every other, so a counter that relies on splitting the problem has nothing to split. My first version was still running when I stopped it after six minutes.

The fix is to take the limits out. Each part returns a histogram of solutions by mass, and independent parts combine by convolution. The limits come back in as unknown yes-or-no values. They are nested, so k limits give only k + 1 cases, and each case keeps the slice of the histogram it applies to. The sample now takes 260 decisions.

Counts are 64-bit with overflow checks, so a range too big to count is an error and not a wrong number. Counting also has a ceiling in practice: it is instant on the sample, but I stopped it after a minute on the generated book of 343 options, whose random rules tie everything together.

### Minimal reasons by deletion
The solver returns a set of rules and picks that clash, usually with a few extras. Each member is dropped in turn and the question asked again. The result is minimal, meaning nothing can be left out. It is not always the smallest that exists: finding that is a much harder problem, and the reader mostly needs "nothing irrelevant".

### Repair counts families, not options
Swapping one engine for another is one change to a customer, although it touches two options. "No tow bar" is a choice too, so adding one counts. The search allows zero changes, then one, then two, so the first success is the fewest possible. When several repairs tie, the choice between them is arbitrary. A real system would then rank by price or lead time.

### A checker that shares no code
A bug in clause learning would show up as a confident wrong answer. The checker accepts a learnt clause only if assuming its opposite and following forced moves reaches a contradiction. It has its own clause store and propagation. It does trust the encoder, which is why the encoder is tested separately against the direct evaluator.

### The evaluator stays
Checking a complete order doesn't need a solver. The direct evaluator replays 100,000 orders in 2 s and defines what every rule means, which gives the encoder tests something independent to agree with.

## Testing

- The solver, cores, counter, guidance, reasons, repairs and redundancy are each compared with brute force on small random cases.
- Proof tests include forged steps and proofs presented for the wrong formula. Both must be rejected.
- Every solver setting (no restarts, no deletion, no minimisation) must give the same answers.
- The generator plants faults, so finding them can be measured.

## Known limits

- **One rule set per date.** Comparing dates looks at each rule on its own. If two rules start together and only their combination bites, each is reported by its own effect.
- **The health check is quadratic.** It asks one question per rule, each over all the others. 7.5 s for 1,500 rules suits a nightly check or a pull request, not a keystroke.
- **Whole kilograms, no negative masses.** Deleting a part that saves weight is modelled by choosing a lighter base.
- **No quantities.** An option is on or off; "three seats" needs three options.
- **Pigeonhole-shaped problems stay hard.** Ten into nine takes 3 s, as it does for any solver of this kind without special counting rules.

## Next steps

Rank tied repairs by price, serve guidance over HTTP with one solver per session, and check redundancy only for rules that share options with an edited one.
