# 🧾 Shadow Electricity Settlement

An electricity supplier is billed for the same day up to six times: each day is settled again and again for 14 months while late meter reads come in. A central agent works out the bill, and it contains mistakes. This dbt project **works out the same bill independently, explains every pound of difference, and lists what to claim before the last correction date**. All logic, including the generated supplier with 800 customers, is SQL.

Larkrise Energy and its customers are fictional.

![Overcharges by cause](docs/overcharges_by_cause.png)

## 🏛 Architecture

```mermaid
flowchart LR
    A[Read files<br/>late, repeated, wrong unit] --> C[Checks<br/>keep or refuse]
    B[Customer book] --> S
    C --> S[Our version<br/>who, which read,<br/>which loss class]
    F[Loss factors, correction<br/>factors, prices] --> R[Rates per run]
    S & R --> M[fct_settlement<br/>our volume and theirs]
    D[Agent's detail report] --> X[Differences<br/>meter by meter]
    S --> X --> E[fct_difference<br/>split into causes]
    M & E --> Z{Unexplained?<br/>must be £0}
    E --> L[Claims with<br/>deadlines]
```

Model layers, the order of the split and limits: [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

**Role focus:** Data Analyst · **Stack:** SQL, dbt, DuckDB, SQLFluff, matplotlib

## 🧩 The problem

In Great Britain, a supplier pays for the energy its customers used, half-hour by half-hour. That volume is *metered energy × losses in the wires × a regional correction*. The gap to what was bought in advance is charged at a price that changes every half-hour, here from −£44 to £672 per MWh.

* Reads arrive late, so days are settled on estimates first and settled again later (runs II, SF, R1, R2, R3, RF).
* The agent's records can be wrong: a customer who left, a wrong voltage, a read in the wrong unit.
* After the final run, 292 working days on, the normal process can no longer correct a day.
* Two bills for the same day differ anyway, so a mistake is hard to tell from a normal change.

## 📊 Key insights

Eight weeks of supply (15 September to 9 November 2025), seen from 24 December 2026.

1. **The supplier is overcharged by £13,430** and undercharged by £174. The correct cost of the energy is about £359,000 at system prices, so the net error is 3.7%.
2. **Three quarters of it is too late.** The final run has passed for £10,018. Only £3,412 can still be corrected in a normal run, and the first of those deadlines is five days away.
3. **Seven reads make up half of the money.** Seven household files in watt-hours instead of kilowatt-hours cost £7,025. Comparing each file with the customer's usual use catches them.
4. **28 letters recover 99%.** There are 131 separate findings; 28 are overcharges worth £25 or more, and they add up to £13,251.
5. **The wrong voltage is small and never stops.** Ten factories are recorded at low voltage. That is £2,426 in eight weeks and would be about £15,800 a year.
6. **Waiting works only for a while.** On the 46 days that reached the final run, the overcharge fell from £25,619 to £9,887 by the second reconciliation, and then stayed there.

![Overcharge by run](docs/overcharge_by_run.png)

![Real reads by run](docs/real_reads_by_run.png)

**Recommendations:** refuse reads above a hundred times the usual use; send the 28 claims, those with a deadline first; compare the agent's list with the customer book at the *first* run, instead of after the last; visit the ten worst unread meters, which hold 71% of the energy still on estimates.

These mistakes were planted in generated data. The models find them without being told where they are. The money shows the method, not a real supplier.

## ✨ Features

* **Nothing unexplained**: causes are found per meter, the bill is per region, and over 326 bills (one per day and run) the two agree to £0.0001
* **Five causes of wrong energy and one of wrong losses**, split so that they add up exactly even when one meter has two problems
* **Working-day calendar** with bank holidays, for run dates and claim deadlines
* **Two time lines for loss factors**: the day one applies to and the day it was published. A late correction changes later runs only
* **Clock change**: 26 October has 50 half-hours, and no model needs a special case for it
* **Read checks** with a reason for every refusal
* **Claims as stretches of days** (gaps and islands), each with money still open, deadline and the evidence to send
* **Why a correct bill moves** from run to run: late reads, corrected reads, loss factors, regional correction
* **Incremental model** proven equal to a full rebuild

## 🚀 Quick start

```bash
make install   # Python 3.13 virtual environment with dbt, DuckDB, SQLFluff and matplotlib
make build     # generates the data, builds 35 models, runs all tests (under 10 seconds)
make claims    # the letters to write
make charts
```

## 📟 Example output

```text
$ make build
Done. PASS=92 WARN=0 ERROR=0 SKIP=0 NO-OP=1 REUSED=0 TOTAL=93

$ make incremental
in four steps: 244501 232126 2253057056984821742407811
all at once:   244501 232126 2253057056984821742407811
identical
```

`marts.mart_claims`, the five with the most money:

| meter | cause | from | to | overcharged | still open | deadline |
|---|---|---|---|---|---|---|
| 10000668 | Impossible read used | 29 Oct | 29 Oct | £2,875.66 | £0.00 | passed |
| 10000629 | Customer had left | 5 Oct | 22 Oct | £1,881.32 | £0.00 | passed |
| 10000494 | Customer had left | 2 Nov | 9 Nov | £1,377.96 | £1,377.96 | 29 Dec 2026 |
| 10000691 | Impossible read used | 22 Oct | 22 Oct | £1,054.89 | £0.00 | passed |
| 10000200 | Impossible read used | 9 Nov | 9 Nov | £886.04 | £886.04 | 5 Jan 2027 |

`marts.mart_run_movement`, why our own calculation changes between runs:

| | days | from | late reads | corrected reads | loss factors | regional correction | to |
|---|---|---|---|---|---|---|---|
| II to SF | 56 | £371,800 | −£438 | −£373 | £0 | −£5,399 | £365,591 |
| SF to R1 | 56 | £365,591 | +£439 | −£576 | −£1,911 | −£1,790 | £361,753 |
| R1 to R2 | 56 | £361,753 | −£45 | −£312 | −£1,027 | −£891 | £359,478 |
| R2 to R3 | 56 | £359,478 | +£605 | −£86 | £0 | −£535 | £359,462 |
| R3 to RF | 46 | £296,333 | +£127 | −£2 | £0 | −£295 | £296,164 |

## 🏗 Project structure

```text
seeds/                 runs, bank holidays, regions, loss classes, causes
macros/                settlement formula, loss bands, repeatable random numbers
models/generated/      the synthetic supplier, the agent and the agent's mistakes
models/staging/        checked reads, estimates
models/intermediate/   calendars, rates, our version, differences
models/marts/          settlement, causes, claims, run movement, read performance
tests/                 10 reconciliation and accuracy tests
analyses/              the claims query
scripts/               charts, incremental check
```

## 🎯 Skills demonstrated

* **Reconciliation**: an independent calculation, a complete explanation, and a test that nothing is left over
* **Advanced SQL**: gaps and islands, bitemporal lookups, additive decomposition, list columns, `QUALIFY`, `ROLLUP`, `IS NOT DISTINCT FROM`
* **Dates done properly**: working days, UK clock changes, data cut-offs
* **dbt practice**: layers, an incremental model, unit tests, a custom generic test, documentation
* **From finding to action**: money, deadline, evidence and a list short enough to work through

## 🧪 Running tests

```bash
make build   # 52 tests: 35 schema, 10 reconciliation and accuracy, 7 unit
make lint    # SQLFluff
```

## 📄 License

MIT. See [LICENSE](LICENSE).
