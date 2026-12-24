# 📐 Swap Book Risk: Every Sensitivity in One Backwards Pass

A C++20 risk engine for a dealer's book of sterling interest rate swaps and swaptions. It fits a SONIA curve to 24 market quotes, values 20,000 trades, and works out how the book's value responds to all 66 market inputs with one forwards and one backwards pass per trade (adjoint automatic differentiation). That takes 5.5 ms on one core. Moving each input and revaluing takes 124 ms and gives the same answers. The differentiation tape, curve fitting, date rules and tail-risk measures are written from scratch on the standard library.

## 🏛 Architecture

```mermaid
flowchart LR
    Q[24 SONIA swap quotes<br/>42 swaption vols] --> C[Curve fit<br/>Newton, exact Jacobian]
    C --> D[Discount factor<br/>for every day]
    B[(Trades)] --> P[Pricing<br/>one template]
    D --> P --> V[Value]
    V -. backwards .-> P
    P -. adjoint per day .-> K[Curve knots]
    K -. one transposed solve .-> R[Delta by quote<br/>vega by expiry]
    R --> H[Hedge]
    R --> G[Gamma, vanna] --> E[P&L explain]
    G --> T[VaR and<br/>expected shortfall]
```

Solid arrows run forwards, dotted ones backwards. The design decisions, the alternatives I rejected and the known limitations are in [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

**Role focus:** Software Engineer · **Stack:** C++20, CMake presets, GoogleTest, AddressSanitizer + UBSan, ThreadSanitizer, clang-format, `std::chrono` calendars

## 🧩 The problem

A swaps desk needs to know, all day, how much it makes or loses if any one market rate moves by a hundredth of a percent (a basis point, bp). It hedges from those numbers, reports them as limits, and uses them to explain yesterday's profit.

1. **The usual method is slow.** Nudge one input, refit the curve, revalue everything, and repeat for every input. The cost grows with the number of inputs.
2. **One total isn't enough.** The sample book's total delta is GBP 83,000 per bp, which looks almost flat. Underneath, it loses GBP 1.5m per bp at 10 years and gains GBP 1.4m at 30 years.
3. **Someone has to be able to trust it.** Risk code goes wrong quietly, so each result here is checked in an independent way.

## ✨ Features

- **Adjoint differentiation from scratch.** Pricing is written once as a template. With `double` it values; with `Var` it records itself on a tape that runs backwards.
- **Curve fitting** to overnight indexed swap quotes from 1 week to 50 years, with a choice of flat or smooth forward rates. Every quote is matched to better than 1e-10 bp in 5 Newton steps.
- **Risk to market quotes, not model internals.** The implicit function theorem turns curve risk into quote risk with one linear solve, so nothing is refitted.
- **Sterling conventions:** London bank holidays by rule (Easter, substitute days, the 2020 to 2023 one-offs), modified following, ACT/365, SONIA compounded in arrears, and coupons part-way through using past fixings.
- **Swaptions** in the Bachelier model, so rates can be negative, with vega on a 7 by 6 grid.
- **A hedge you can check:** the par swaps that flatten every delta. The program adds them to the book and measures again.
- **P&L explain:** carry, delta, gamma, vega and vanna, with what is left over.
- **99% VaR and 97.5% expected shortfall** by historical simulation, with full revaluation next to the quick estimates.
- **The same answer on any number of threads,** to the last bit.

## 🚀 Quick start

```bash
cmake --preset release && cmake --build --preset release
./build/release/sbr risk          # delta ladder, vega grid and the hedge
./build/release/sbr explain       # where a day's profit came from
./build/release/sbr var           # VaR and expected shortfall
./build/release/sbr bench         # adjoint risk against bump and revalue
./build/release/sbr curve --curve linear
./build/release/sbr risk --book data/sample_book.csv   # your own trades
```

## 📟 Example output

Release build on an Apple M2 laptop. The quotes, trades and history are invented.

### Speed: 66 sensitivities, median of 5 runs

| Trades | Threads | Value once | **Adjoint risk** | Bump and revalue | Speed-up |
|---:|---:|---:|---:|---:|---:|
| 1,000 | 1 | 0.41 ms | **0.93 ms** | 54.5 ms | 59x |
| 20,000 | 1 | 0.94 ms | **5.54 ms** | 124.1 ms | 22x |
| 20,000 | 8 | | **2.21 ms** | 25.9 ms | 12x |
| 100,000 | 1 | 3.22 ms | **23.3 ms** | 427.7 ms | 18x |
| 100,000 | 8 | | **6.23 ms** | 87.3 ms | 14x |

- The two methods differ by at most 3 parts in 100,000. That gap belongs to the bumps: with a smaller one, the tests hold them to within one in a million.
- The bumping code gets the same fast pricing and the same threads. A slower baseline would have flattered the result.
- The speed-up is smaller on 8 threads because bumping splits perfectly across inputs, while the adjoint run still fits the curve and adds up on one thread.

### Risk ladder (some rows left out)

```text
20000 trades on 2026-12-23, value GBP -816,634,124

quote   delta, GBP per bp   par swap that hedges it
   2Y             700,595   receive fixed on GBP 3,660m
   5Y            -934,847   pay     fixed on GBP 2,069m
  10Y          -1,547,988   pay     fixed on GBP 1,878m
  30Y           1,423,901   receive fixed on GBP 839m
total              82,713

With those 24 hedges added, the largest delta is GBP 0.000000 per bp
```

### Where the profit came from

```text
day              carry        delta       gamma       vega       vanna unexplained       actual
5bp move      -225,099     -516,881     199,489    289,430      -1,258         991     -253,327
14bp move     -225,099   -1,550,642   1,795,402    868,290     -11,320      18,496      895,127
48bp move     -225,099   -5,168,806  19,948,908  2,894,300    -125,776     255,227   17,578,755
```

The rows scale up the same move. On an ordinary day the explanation is within GBP 1,000 on a 20,000-trade book. On a 48bp day, gamma turns a delta loss into a gain, and 1.5% is unexplained.

### Tail risk

```text
                                99% VaR       97.5% ES  worst day's error
full revaluation              5,588,189      5,646,026                  0
delta and vega                5,885,323      6,094,880         14,926,516
with gamma and vanna          5,598,528      5,651,961          1,257,294

Greeks 108 ms, full revaluation 98 ms on 8 threads
```

- **Delta alone overstates VaR by 5%, and on its worst day it is wrong by nearly three times the VaR.** Adding curvature brings VaR to within 0.2%.
- **Here the estimate isn't even faster.** Pricing is cheap enough that 500 full revaluations take as long as computing the second-order Greeks. For this book, full revaluation is the right choice. The Greeks earn their place in hedging and P&L explain.

## 🏗 Project structure

```text
swap-book-risk/
├── include/sbr/
│   ├── tape.hpp          # Var, Tape: reverse-mode differentiation
│   ├── date.hpp          # dates, London holidays, tenors, schedules
│   ├── curve.hpp         # discount curve for double or Var
│   ├── calibration.hpp   # Newton fit, risk to quotes
│   ├── market.hpp        # quotes, vol grid, SONIA index, sample history
│   ├── book.hpp          # trades, validation, CSV
│   ├── pricing.hpp       # swap and swaption formulas, value and adjoint views
│   ├── risk.hpp          # risk, curvature, hedge, explain, VaR
│   ├── parallel.hpp      # thread helper
│   └── linalg.hpp        # LU with a transposed solve
├── src/                  # implementations
├── apps/main.cpp         # the sbr command
├── tests/                # 113 GoogleTest cases
├── data/sample_book.csv  # 250 invented trades
└── docs/ARCHITECTURE.md
```

## 🎯 Skills demonstrated

- **Performance through design:** each stage passes back only what the next one needs, so the cost of risk stays the same however many inputs there are.
- **Generic modern C++:** one pricing template serves valuation and risk, with RAII tapes, `std::span`, value types, no raw `new`, and strict warnings as errors under GCC and Clang.
- **Numerical care:** exact Jacobians, a stated tolerance, and results that don't depend on thread timing.
- **Testing that could fail:** put-call parity, symmetric gamma, a par swap having risk only to its own quote, and a hedge that is traded and measured again.
- **Domain knowledge:** real sterling swap conventions, P&L attribution and tail risk.
- **Honest measurement:** a fair baseline, and the case where the clever method doesn't pay.

## 🧪 Running tests

```bash
cmake --preset dev && cmake --build --preset dev && ctest --preset dev -j 8   # Debug + ASan/UBSan
make tsan                                                                    # ThreadSanitizer
```

## 📄 License

MIT. The market data, trades and history are invented, and nothing here is investment advice.
