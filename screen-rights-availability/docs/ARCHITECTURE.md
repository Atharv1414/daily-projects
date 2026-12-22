# Architecture

```mermaid
flowchart TB
    subgraph trees [Trees, expanded to leaves by triggers]
        W[work<br/>film, series, season]
        T[territory<br/>world, region, country]
        M[media<br/>free TV, streaming, ...]
    end
    A[(acquisition<br/>rights in)] --> C{{computed_cells}}
    D[(deal, deal_line, holdback<br/>rights out)] --> P[proposed_claims]
    P --> X[explain_conflicts]
    P --> K[(claim<br/>exclusion constraint)]
    K --> C
    C --> G[(rights_cell<br/>owned, shared_free, exclusive_free<br/>GiST)]
    trees --> C & P
    G --> F[find_available<br/>availability_of<br/>next_window]
    R[Broadcasters' reports] --> S[(transmission<br/>partitioned by year)] --> U[licence_run, run_usage]
    K --> S
    Y[(receipt)] --> Z[receipt_share, producer_statement]
```

## Migrations

| File | Holds |
|---|---|
| `V001`, `V002` | Trees and their leaf tables, reference data |
| `V003` | Acquisitions, the availability grid, the lock |
| `V004`, `V005` | Deals, claims, the exclusion constraint, grid refresh |
| `V006` | Offer, sign, expire, terminate, extend, explain |
| `V007` | The sales team's questions |
| `V008`, `V009`, `V010` | Transmissions and runs, producers' share, reports and integrity checks |
| `V011` | Roles and row-level security |

## Decisions

### 1. Contracts name regions, conflicts happen in cells

"Nordics, all subscription services, three years" and "Sweden, pay television, one week" clash, though they share no key. Every contract is expanded to its leaves: one film or season, one country, one medium. Conflicts, availability and royalties then become equality joins plus date ranges.

*Rejected:* comparing trees at query time with `ltree`. "Excluding" clauses make that a set difference, and an exclusion constraint can't express it. The cost of expanding is rows: a worldwide all-media licence for one film is 304 claims.

### 2. The database refuses a double sale, whoever is asking

Shared licences may overlap each other. Exclusive ones may overlap nothing. Holdbacks may overlap each other but not a sale. That looks like more than one exclusion constraint can say, because a constraint compares columns with one operator each.

The trick is a generated column, `clash_group`: shared licences get 0, holdbacks get -1, an exclusive licence gets its own deal's number. Two claims clash if they overlap and their groups **differ**:

```sql
exclude using gist (
    work_id with =, country_id with =, media_id with =, period with &&, clash_group with <>
)
```

*Rejected:* checking in a function only. It is right until someone runs an `insert` by hand.

### 3. Holdbacks are claims

A holdback ("not on free television while we have it") takes days off sale exactly as a licence does. Storing it in the same table means there is one place to look. A deal isn't bound by its own holdback, so days it has licensed itself are subtracted with multirange arithmetic before the claims are written. Holdbacks are recorded even on rights the distributor doesn't own yet, so they bind it if it buys them later.

### 4. Availability is stored and recomputed, never adjusted

`rights_cell` keeps three multiranges per cell. A change recomputes the whole film from acquisitions and claims (at most 304 cells, about 1 ms) and writes only the cells that differ. Adding and subtracting ranges in place would be quicker and would drift the first time something was missed. `integrity_error` compares the grid with its sources and the tests expect it to be empty.

*Rejected:* a materialized view. Refreshing it recomputes every film for each deal, and until then sales would see rights that have gone.

### 5. One lock per film

Everything that changes a film's rights locks its `work` row first, in id order, with `for no key update` so that foreign keys on the film aren't blocked. Deals for one film queue for a few milliseconds and deals for different films don't meet. The exclusion constraint alone would keep the data right. The lock is what makes the *explanation* right, and the stored grid too.

`scripts/race.sh` runs 8 sessions through 40 attempts to buy 5 overlapping exclusive years, and 4 sweepers over 40 lapsed holds. It checks that exactly 5 are sold and each hold is swept once.

One path can still deadlock: signing over someone's lapsed hold that also covers *other* films takes those locks late. PostgreSQL would cancel one session, which can retry. The sweeper should run with a limit of 1 per transaction, as the script does.

### 6. Counting runs needs recursion

Television licences allow so many runs, where a run is one showing plus repeats within 7 days. Showings on days 0, 3, 6, 9 and 12 are two runs, starting on days 0 and 9. The usual window-function method splits where the gap to the *previous showing* exceeds 7 days, and would call that one run. Each run's end depends on where that run began, so a recursive query jumps from start to start through an index.

A broadcast day starts at 6am local time. That matters on the last night of a licence.

### 7. Producers are paid from running totals

Each quarter's payment is the change in `greatest(producer's share to date - advance, 0)`. Rounding can't build up, and a refund corrects itself. Receipts are split into whole pence by largest remainder, so shares always add up to the receipt.

### 8. Sales sees availability, not rivals' deals

Row-level security limits deals, lines, holdbacks and history to the caller's team, found from `session_user`, which a caller can't change. Availability is open to all, so a clash is still visible, but the error doesn't name the buyer.

## Limitations

- **No language or version rights.** Real contracts also split by dub and subtitle. That would be a fourth tree and many more cells.
- **Whole days only,** in the grid. Licences that start at a set hour aren't modelled.
- **One currency.** Fees and receipts are in pounds.
- **Several acquisitions behind one line share its money by number of cells,** not by market size.
- **Editing a tree doesn't rebuild the grid.** A new country needs `refresh_cells` for every film, on purpose, because it changes what existing worldwide contracts cover.
- **Reference tables need statistics.** Before `vacuum analyze`, a deal took five times as long (15 ms against 3 ms), because the planner guessed badly.
- The library is synthetic, and the shares of refused deals say nothing about a real distributor.
