# Architecture: UK Payroll Engine

## Overview

```mermaid
flowchart TB
    subgraph Api[Payroll.Api]
        Auth[StaffKeyHandler<br/>SHA-256 key hashes → roles]
        Ep[Endpoints: employees, runs, reports, calculator]
        Err[ErrorHandler → problem details]
    end
    subgraph App[Payroll.Application]
        ES[EmployeeService]
        RS[PayrollRunService]
        Rep[ReportService]
        Db[(PayrollDbContext<br/>SQLite, WAL)]
    end
    subgraph Dom[Payroll.Domain: no I/O]
        PC[PayslipCalculator]
        PAYE[PayeCalculator]
        NI[NiCalculator]
        SL[StudentLoanCalculator]
        PEN[PensionCalculator]
        R[RuleBook → TaxYearRules]
    end
    Ep --> ES & RS & Rep
    RS --> PC
    PC --> PEN --> PAYE
    PC --> NI & SL
    PAYE & NI & SL & PEN --> R
    ES & RS & Rep --> Db
```

### The run lifecycle

```mermaid
stateDiagram-v2
    [*] --> Draft: POST /v1/runs (Idempotency-Key)
    Draft --> Calculated: calculate (clerk)
    Calculated --> Calculated: recalculate
    Calculated --> Draft: add adjustment
    Calculated --> Approved: approve (manager ≠ calculator)
    Approved --> Finalised: finalise (YTD moves, once)
    Finalised --> Finalised: finalise again = no-op
```

## Order of operations in a payslip

The calculator applies deductions in this order, because each kind of pension reduces a different figure:

1. Gross pay is the sum of the pay elements (pro-rated salary plus adjustments).
2. Pension assessment and contributions are worked out on gross pay.
3. A **salary sacrifice** comes off first. It reduces both NI-able and taxable pay, and it is capped at the National Minimum Wage floor.
4. A **net pay** pension comes off next. It reduces taxable pay only.
5. PAYE is cumulative on taxable pay, with P45 figures added for a starter. NI is per period, or on the annual basis for a director. Student loans use NI-able pay.
6. A **relief at source** pension is taken from net pay at 80% of the contribution.

`net = NI-able − tax − employee NI − loans − employee pension`. A randomised test checks that this holds for 2,000 generated employees.

## Key decisions and trade-offs

| Decision | Chosen | Rejected | Why |
|---|---|---|---|
| Tax method | Exact percentage, with HMRC's rounding at each step | HMRC's printed tables | Same results to within pennies and much less code. Tables would need about 10k rows of data. Each rounding rule is a named function in `Money` so it can be checked. |
| Rules storage | One immutable `TaxYearRules` per year, passed in | Static constants | Back-pay and tests can run against any year, and adding 2026/27 means adding one factory method. |
| Domain purity | Calculators have no I/O and no clock | Logic inside services or EF entities | Easy to test with known figures, and safe to run in parallel with PLINQ during a run. |
| Year to date | Stored per employee and year, and moved on **only** at finalisation | Summing past payslips every time | Reads are O(1) when calculating. A `LastPeriod` concurrency token stops a period being added twice, and summing would make every calculation slower as the year goes on. |
| Idempotency | A unique index on the key, re-read after a unique-violation race | An in-memory lock | Works across processes and restarts. Eight concurrent requests give one run (tested). |
| One run per period | A unique `(TaxYear, Frequency, Period)` index | A service-level check only | The database is the last defence when two people click at once. |
| Four-eyes | The approver must differ from the calculator, returning 403 if not | Role check only | Separation of duties is a real payroll audit control. A manager who calculates a run still can't approve it. |
| Sequential periods | Refuse to calculate period n before n−1 is finalised (configurable) | Allow any order | Cumulative PAYE is only right if year-to-date is complete. |
| Decimal storage | `decimal` stored as TEXT by EF Core's SQLite provider, totals summed in C# | Integer pence columns | No precision loss and simpler code. The cost is no SQL `SUM`, which is fine at thousands of rows. On PostgreSQL or SQL Server, use `numeric(12,2)` and aggregate in SQL. |
| Auth | Hashed API keys mapped to roles | JWT + identity provider | Payroll is a back-office system usually called by other services. Keys are hashed, compared in fixed time, and the policies are the same either way. |
| Payslip explainability | Each calculator returns `Workings` lines, stored with the payslip | A separate audit calculation | Payroll queries ("why is my tax £268?") are answered from the payslip itself. |

## Performance

From `make bench` on an 8-core Apple-silicon laptop: the calculator on its own runs at about 150k payslips a second on one core and about 290k a second with PLINQ. A run of 1,800 employees calculates in 120–300 ms, most of it SQLite inserts. Finalising takes about 100–200 ms. The whole year of 12 runs takes 4.7 s. Parallel speed-up is modest because each payslip allocates its workings strings. A batch mode that skips workings would be faster, but losing explainability is not worth it for payroll.

## Known limitations

- Only 2025/26 rates are loaded. Rates for 2026/27 have to be added from HMRC's published tables before use.
- No statutory payments (SSP, SMP and so on), benefits in kind, attachment of earnings, or payrolled benefits.
- Directors appointed during the year are not given a pro-rata annual earnings period.
- Auto-enrolment has no postponement, re-enrolment cycle or opt-out refund window, and assessment uses pre-sacrifice pay.
- The FPS preview is a JSON summary, not an HMRC RTI XML submission, and nothing is sent to HMRC.
- Week 53 is handled for PAYE. For NI, week 53 uses the normal weekly thresholds, which is correct.

## Next steps

- Add 2026/27 rules once HMRC publishes them, and check against HMRC's PAYE test scenarios.
- Add statutory payments, with Employment Allowance eligibility checks (connected companies).
- Export a BACS payment file and RTI XML, with schema validation.
- Move to PostgreSQL with numeric columns and do the P32 aggregation in SQL.
