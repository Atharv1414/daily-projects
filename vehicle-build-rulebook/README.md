# 🔩 Vehicle Build Rulebook: Which Vans Can Actually Be Built?

A C++20 checker for the option rules behind a vehicle configurator. It reads a rulebook ("the fridge needs a high roof and a steel bulkhead"), then answers the questions people ask of it: is this order buildable, why not, what is the smallest fix, what can still be chosen, and which options can nobody ever order. Underneath is a SAT solver written from scratch. When it says "impossible", a separate checker can confirm the proof.

## 🏛 Architecture

```mermaid
flowchart LR
    F[Rulebook file] --> P[Parser] --> M[Families, options,<br/>dated rules]
    M --> E[Encoder<br/>one literal per rule]
    E --> S[CDCL solver<br/>with assumptions]
    S --> A[Analysis<br/>why, repair, guide,<br/>faults, date changes]
    S -. learnt clauses .-> C[Independent<br/>proof checker]
    M --> N[Counter<br/>by total mass]
    M --> V[Direct evaluator<br/>bulk order replay]
    A --> R[Plain-English report]
    C --> R
```

The design decisions, what I rejected and the known limits are in [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

**Role focus:** Software Engineer · **Stack:** C++20, CMake presets, GoogleTest, AddressSanitizer + UBSan, clang-format; no other libraries

## 🧩 The problem

A van is sold as a list of options, and engineers write rules about which go together. The rules are written one at a time by different teams, and they interact.

1. **Orders fail late.** A dealer sells a combination that the factory finds out it can't build.
2. **Faults hide between rules.** No single rule says "the extra-long van with the large battery cannot be refrigerated", but three of them together do.
3. **Nobody dares delete a rule**, because nobody can show that it does nothing.
4. **Changes surprise people.** When a rule starts in March, which vehicles stop being buildable?

The sample rulebook is an invented van with 53 options and 51 rules. Those rules allow 27,712,236 different vehicles, so checking by hand is not an option.

## ✨ Features

- **Reasons with nothing spare in them.** Every "no" comes with the picks and rules that cause it, and removing any one of them would make it possible.
- **The fewest changes** that make a bad order buildable, found by proving that fewer is impossible.
- **Live guidance:** the status of every option after each pick (open, required or ruled out, and by which rule).
- **Rulebook faults:** options nobody can order, options on every vehicle, rules that contradict each other, and rules that already follow from others and can be deleted.
- **Dated rules.** Compare two dates and get, for each rule that starts or stops, an example vehicle that changes sides, or proof that none does.
- **Exact counts** of buildable vehicles, by mass.
- **Checked proofs.** The solver logs what it learns, and a checker that shares none of its code confirms each step.
- **A small rule language** with error messages that give the line and column and suggest the nearest option code.

## 🚀 Quick start

```bash
cmake --preset release && cmake --build --preset release
R=./build/release/rulebook; F=data/harrock_carrier.rules
$R check $F --prove                                  # faults, with checked proofs
$R choose $F "FRIDGE EV75"                           # what is left after two picks
$R changes $F --from 2027-01-15 --to 2027-07-01      # what the new rules break
$R count $F                                          # how many vans there are
$R bench
```

## 📟 Example output

An order with several mistakes in it:

```text
$ rulebook order data/harrock_carrier.rules "PANEL L2 H2 D150 FWD AUT8 SRW SD1 RD270 TOWH BAT2 ADAS1 AIRCON FRIDGE ROOFRACK"
NOT BUILDABLE
  T01  The heavy-duty jaw needs 180 hp and a driven rear axle
       (TOWH -> (D180 & (RWD | AWD)))
  T02  Towing 3.5 t brings the van under tachograph rules
       (TOWH -> TACHO)
  X01  The fridge is built into a high, closed load area
       (FRIDGE -> (PANEL & (H2 | H3) & BULKHEAD))
  X09  The 270 degree doors swing into a side-hung ladder
       (RD270 -> !ROOFRACK)
  X10  The refrigerated van cannot carry a roof rack
       (FRIDGE -> !ROOFRACK)

Fewest changes that make it buildable (3):
  Rear doors: RD270 (Doors opening to 270 degrees) -> RD180 (Doors opening to 180 degrees)
  Tow bar: remove TOWH (Heavy-duty jaw, 3.5 t)
  Equipment: remove FRIDGE (Refrigerated load area)
  235 kg of options (was 419), price down £8,100
```

After picking the fridge and the large battery (part of the output). The super-high roof is ruled out by weight, which no single rule says:

```text
Roof height
  no     H1 (Standard roof)  <- FRIDGE X01
  MUST   H2 (High roof)
  no     H3 (Super-high roof)  <- EV75 FRIDGE B05 P04 W02
```

Faults in the rulebook, and the size of the range:

```text
Rules that change nothing: 2
  T05  Electric vans are not approved for towing with twin wheels
       already follows from P04 P06
  X10  The refrigerated van cannot carry a roof rack
       already follows from X08 X09

27,712,236 different vehicles can be built
    0 to  79 kg           17,028
   80 to 159 kg          424,433  #
  160 to 239 kg        2,099,093  #####
  240 to 319 kg        4,755,513  ##########
  320 to 399 kg        6,734,903  ###############
  400 to 479 kg        6,471,142  ##############
  480 to 559 kg        4,611,893  ##########
  560 to 639 kg        2,221,191  #####
  640 to 719 kg          354,659  #
  720 to 799 kg           22,381
260 decisions, 290 parts reused, 3 ms
```

### Speed

Release build on an Apple M2 laptop. The large rulebook is generated: 60 families, 343 options, 1,500 rules, with 8 impossible options and 40 pointless rules planted in it.

| Question | Time |
|---|---|
| Status of all 343 options after a pick | 14.5 ms median, 19.1 ms at the 95th percentile |
| Minimal reason an order fails | 7.3 ms median |
| Fewest-changes repair | 20.5 ms median |
| Full health check | 7.5 s; finds 8 of 8 planted options and 40 of 40 planted rules |
| Proofs for the 8 impossible options | 0.8 s, all confirmed |
| Replay 100,000 orders | 2.0 s |

The health check reports 252 pointless rules, not 40: rules generated at random often imply each other by accident.

**Is learning worth it?** I compared the solver with the textbook search that has no learning, on random problems at the hardest density. Learning is slower on small ones (1.09 ms against 0.83 ms at 100 variables), and about level at 140 (8.5 against 9.3). Between those sizes the baseline's work grew tenfold and the solver's fivefold; I didn't run the baseline on anything larger. Random problems have no structure to learn from, so this is its worst case. Switching restarts off also made these problems about 5% faster, so I can't claim restarts help here.

## 🏗 Project structure

```
include/buildbook/, src/
  rulebook     families, options, dated rules, the direct evaluator
  parser       the rule language and its error messages
  encoder      rules to clauses; mass limits as a shared decision diagram
  solver       CDCL: watched literals, clause learning, restarts, assumptions
  proof        proof log and the independent checker
  analysis     reasons, repair, guidance, faults, date changes
  counter      exact counting by mass
  generator    large rulebooks with planted faults, and orders
  dimacs       the standard SAT file format and the no-learning baseline
  report       plain-English output
apps/          command line and benchmarks
data/          the sample rulebook
tests/         73 tests
```

## 🎯 Skills demonstrated

- **Algorithms from the literature, built and measured:** conflict-driven clause learning, minimal unsatisfiable subsets, decision-diagram encoding, component-caching model counting.
- **Correctness you can check:** thousands of random cases compared with brute force, plus machine-checked proofs.
- **Performance work with a cause:** encoding mass limits in one direction and skipping helper variables cut live guidance from 104 ms to 14.5 ms. Counting by mass turned a run I stopped after six minutes into 3 ms.
- **Modern C++:** value semantics, `std::span`, ranges, `std::stop_token`, no raw `new`, strict warnings as errors, sanitizers on every test run.
- **Domain modelling:** effective dates, families, and messages written for the person who placed the order.

## 🧪 Running tests

```bash
cmake --preset dev && cmake --build --preset dev && ctest --preset dev
```

This is a debug build with AddressSanitizer and UndefinedBehaviorSanitizer. CI runs it with GCC and Clang.

## 📄 License

MIT. The manufacturer, the van and all its figures are invented.
