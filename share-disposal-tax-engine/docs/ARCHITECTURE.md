# Architecture

## Shape

```mermaid
flowchart TB
    subgraph Domain["Cgt.Domain (no I/O, no dependencies)"]
        T[Trades and corporate actions] --> M[SecurityMatcher]
        M --> D[Disposals with matched parts]
        D --> Y[YearCalculator + ReliefAllocator]
        R[RateTable] --> Y
    end
    subgraph Application
        B[BrokerFormats] --> S[(SqliteStore)]
        S --> T
        Y --> V[TaxService: file, compare]
        V --> S
    end
    API --> V
    CLI --> Domain
```

Nothing derived is stored except what was filed. Every answer is worked out again from the trades, which takes about a tenth of a millisecond for a typical investor, so there is no cache to go stale when a late trade arrives.

## How matching works

1. Convert every quantity to *base shares*, as if no split had happened. A sale before a split and a purchase after it can then be compared directly.
2. Check that the running balance never goes below zero.
3. Pair each day's sales with the same day's purchases. This is done for **all** days first, because a day's own sales have first call on its purchases, even against an earlier sale looking 30 days ahead.
4. Walk the sales in date order. Each takes the earliest free purchase in the next 30 days.
5. Walk the days once more. Whatever was not paired joins the pool or leaves it at average cost.

## Decisions

| Decision | Instead of | Why |
|---|---|---|
| `Quantity` is an exact fraction (`BigInteger`) | `decimal` | Consolidations make thirds. Decimals leave dust that later looks like a tiny holding or a tiny short sale. It is slower, but still 288,000 trades a second. |
| Money is rounded to the penny each time cost leaves the pool, and the last share takes what is left | Keep unrounded averages | Every figure shown adds up, and the total cost used plus the cost left always equals what was paid. HMRC rounds to whole pounds; the return can still be rounded from these figures. |
| Distributions are paid on shares *really* held that morning | Shares in the pool | Between a sale and a matched rebuy the pool still counts the shares in law, but nobody was paid on them. |
| A negative balance is an error | Matching with later purchases, which the law allows for short sales | In a private investor's history it nearly always means a missing file. A wrong answer would look right. |
| Imports accept a file that leaves a gap; the statement reports it | Refuse the import | Brokers are loaded one at a time, so a gap may close with the next file. |
| Trades are append-only; mistakes are struck out with a reason | Edit in place | A filed figure must be explainable later. Triggers enforce it, so a bug in the service cannot get round it. |
| A year without published rates is refused | Reuse the last rates | 2024-25 showed that rates can change with no notice. |
| The planner runs the real engine twice | A quicker estimate | There is one version of the rules. The allowance search halves the range, about 40 runs. |
| Reliefs are allocated greedily | Linear programming | With two rate windows the greedy order is best; the tests compare it with every split on a small grid. |

## The 2024-25 split

Rates were 10/20% for gains to 29 October 2024 and 18/24% from the 30th. Losses and the exempt amount go against the 24% gains first. The unused basic-rate band is then worth 10p in the pound on earlier gains and 6p on later ones, so it goes to the earlier ones. HMRC's manual (CG10246) says losses and the exempt amount may be used in the most beneficial way. Using the band the same way is this project's reading, and a real adviser should confirm it.

## Security

Keys come from the environment; demo keys work only outside Production. Keys are compared as hashes in constant time. Another adviser's client returns the same 404 as one that does not exist. Request bodies are limited to 10 MB. Every SQL value is a parameter.

## Limitations

* Listed shares and funds only: no property, share options, crypto, gilts (which are exempt) or business reliefs.
* No takeovers, demergers, spouse transfers, probate values, equalisation on new fund units, or 1982 values. HMRC's Example 3 is tested with the 1982 value given as the cost.
* UK residents only. The 30-day rule is different for someone who was abroad when they bought.
* England, Wales and Northern Ireland income bands. For Scottish taxpayers the UK basic-rate limit still applies to gains, so enter income as for the rest of the UK.
* Tax years 2021-22 to 2026-27. Matching works for any date from 6 April 2008.
* Exchange rates come from the broker's file and are not checked.

## Next steps

Takeovers with part cash, a printable computation to attach to a tax return, and reading fund distributions from the published reports.
