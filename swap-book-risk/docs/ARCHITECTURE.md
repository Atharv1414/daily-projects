# Architecture

```mermaid
flowchart TB
    subgraph forwards [Forwards]
        q[Quotes q] -->|Newton| y[Curve knots y]
        y -->|interpolate| d[Discount factor per day]
        d -->|price each trade| v[Book value V]
    end
    subgraph backwards [Backwards]
        vb[1] -->|tape, one trade at a time| db[dV/d discount, per day]
        db -->|tape, whole curve once| yb[dV/dy]
        yb -->|transposed solve| qb[dV/dq]
    end
    v -.-> vb
```

## Layers

| Module | Job |
|---|---|
| `date` | Dates, London holidays, tenors, coupon schedules |
| `tape` | `Var` and `Tape`: records arithmetic, runs it backwards |
| `linalg`, `curve`, `calibration` | Fit a discount curve to quotes, and map risk back to them |
| `market`, `book` | Inputs: quotes, vols, fixings, trades. Validation and CSV |
| `pricing` | Formulas as templates over a *view* of the market |
| `risk` | Threads, risk, curvature, hedge, P&L explain, tail risk |

## Decisions

### 1. The backwards pass is split at natural boundaries

One tape for everything from quotes to book value would be simple to write. It would also hold millions of nodes, and couldn't be shared between threads. Instead the chain is cut in three:

- **Trades to days.** Each trade is recorded, run backwards and forgotten. What survives is one number per calendar day: how much the book cares about that day's discount factor. The tape never holds more than one trade, so it stays in cache.
- **Days to knots.** One tape pass over the curve, done once for the whole book.
- **Knots to quotes.** One linear solve.

The second and third steps cost the same for 1,000 trades as for 100,000. They are also why the ratio of risk to value isn't constant in the benchmark: small books are dominated by the curve.

*Rejected:* hand-written derivatives. They would be faster still, but each new product would need its own, and those are the bugs that go unnoticed.

### 2. Quote risk comes from the implicit function theorem

The fitted knots satisfy `F(y, q) = 0`. Differentiating gives `dy/dq = -F_y⁻¹ F_q`, so `dV/dq` needs one solve with the transpose of `F_y`. Newton's last step already factorised that matrix. `F_q` is just the annuity of each quoted swap.

*Rejected:* recording the Newton iterations on the tape. That differentiates the path to the answer instead of the answer, and needs every step kept on the tape.

### 3. Discount factors are tabulated by day

Interpolating means a search and an `exp`. Twenty thousand trades use the same few thousand business days, so the context works out every day once and pricing becomes multiply and add. This speeds up bump and revalue just as much, which keeps the comparison fair but shrinks the headline.

### 4. Smooth forwards without waves

The log-linear curve has forward rates that jump by over 10bp at a knot. An ordinary cubic spline removes the jumps, but a move in the 2-year quote then changes 30-year risk, and forwards can go negative between sensible quotes. The default is a monotone cubic with Fritsch-Butland slopes. Forwards are continuous, they stay positive if the knots allow it, and each slope depends only on three knots.

The slope formula has a kink where the curve changes direction (discount factors stop falling and start rising). Derivatives there are one-sided.

### 5. Threads can't change the answer

Floating-point addition depends on order. Trades are split into fixed chunks of 512, each chunk keeps its own totals, and they are added in chunk order whatever order they finished in. A test compares 1, 2, 5 and 16 threads for exact equality. The cost is one array of daily totals per chunk.

### 6. Gamma by bumping the adjoint run

Second derivatives come from central differences of first derivatives, two adjoint runs per quote. Vanna (how vega moves with rates) falls out of the same runs. I left it out at first: a small book's unexplained P&L was larger than expected, and the cross term was the reason.

*Rejected:* a tape of tapes for exact second derivatives. It costs a lot of complexity for digits nobody uses.

### 7. Carry is measured, not modelled

`explain` revalues the book one day later with yesterday's quotes and the new SONIA fixing, and adds any cash that was paid. The difference is carry. Counting the cash matters: without it, a coupon landing in the bank looks like a loss.

## How it is checked

| Claim | Independent check |
|---|---|
| Derivatives are right | Finite differences, per operation and through a 400-step random chain |
| Book risk is right | Bump, refit and revalue every input, to one part in a million |
| Quote mapping is right | A par swap has risk to its own quote and exactly none to the other 23 |
| Gamma is right | Row *i* and column *i* come from different bumps and must agree |
| Vanna is right | Computed again the other way round, by moving a vol |
| Swaptions are right | Payer less receiver equals the forward swap at five strikes, and the at-the-money closed form |
| The hedge works | It is added to the book and the risk is measured again |

## Known limitations

- **One currency, one curve.** Collateral in other currencies would need more curves. The three-stage split still applies.
- **No smile.** Vol depends on expiry and swap length but not on strike, so options far from the money are approximate.
- **Volga is left out** of the P&L explain. It is part of what stays unexplained on the 48bp day.
- **Expired swaptions are treated as cash-settled** at their exercise value on expiry day.
- **The history is simulated,** with fat tails but no crisis in it. The VaR numbers show the method, not a real market.
- **No credit or funding adjustments** (XVA). That is where adjoint methods pay off most, because one valuation takes seconds, not milliseconds.

## Next steps

A vol smile (SABR) with its parameters as tape inputs, checkpointing for Monte Carlo products, and risk split by desk from the per-chunk totals.
