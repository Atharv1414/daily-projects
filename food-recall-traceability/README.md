# 🥫 Food Batch Traceability and Recall Database

A PostgreSQL 17 database for Oakbarrow Kitchens, an invented UK maker of chilled ready meals. It takes messages from factory scanners, works out which ingredient lot is in which meal, and answers the question every food maker is audited on: if this delivery is bad, where did it go? A recall across a year of data finds and freezes all 72 affected lots in 32 ms and lists which customers to call first. The messages arrive late, twice, out of order or wrong, and the stock still ends up right to the gram.

## 🏛 Architecture

```mermaid
flowchart LR
    S[Scanners and scales] --> I[(Inbox<br/>resends, conflicts)]
    I --> W[Worker<br/>apply, wait or quarantine]
    W --> L[(Stock ledger)]
    W --> G[(Family tree of lots)]
    L & G --> R[Recalls]
    L & G --> A[Allergen check]
    L & G --> Y[Yield and recall-size reports]
```

The design decisions, the alternatives I rejected and the known limitations are in [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

**Role focus:** Data Engineer · **Stack:** SQL / PostgreSQL 17 (PL/pgSQL, recursive CTEs, counted closure table, monthly partitions, `SKIP LOCKED` workers, advisory locks, append-only ledger, roles), SQLFluff, SQL assertion tests

## 🧩 The problem

A supplier phones: one delivery of onion powder may contain peanut. The powder went into tomato sauce. Some of that sauce went into tikka sauce, some into lasagne, and the leftovers into the next day's tomato sauce. Within hours the factory has to know every meal affected, stop what is still in the building, and phone the right customers.

That needs a complete family tree, built from scanner messages that are anything but complete:

- scanners lose signal and upload hours later, so a sale can arrive before the batch it sold;
- devices resend, sometimes after someone edited the message;
- people scan the pallet next to the right one, and notice the next day;
- stock counts disagree with the books.

## ✨ Features

- **Safe intake:** resends are ignored even across months, the same reference with different content is kept for a person, and nothing is lost.
- **Out-of-order messages wait** for exactly what they need and are woken when it arrives.
- **Late scans after a stock count** explain the count's gap instead of removing the goods a second time.
- **Corrections without rewriting history:** void an event, or say "it was lot B, not lot A" even after the batch has been used. Everything downstream follows.
- **Trace forward and back,** with the share of each lot in the final product, through sauces, meals and rework.
- **Recalls that keep up:** batches reported after a recall opens are held automatically. Nothing is released without a named person and a reason.
- **Undeclared allergens:** compares what is in each meal, through every step, with what its label says.
- **Recall size before anything goes wrong:** shows which ingredient would cause the biggest recall.

## 🚀 Quick start

You need the PostgreSQL 17 programs. No server has to be running: the scripts start a throwaway one.

```bash
PG_BIN=/path/to/postgresql/17/bin ./scripts/test.sh     # migrate, seed three weeks, run the tests
PG_BIN=/path/to/postgresql/17/bin ./scripts/bench.sh    # worker timings, a year of data, a mock recall
```

On your own database, apply `db/migrations/*.sql` in order, then `db/seed.sql`, then:

```sql
select seed_factory(60);
call drain_inbox();
select * from trace_forward('ONIONPWD-260601-1');
select open_recall(array['ONIONPWD-260601-1'], 'Peanut in onion powder', 'Supplier notice', 'me');
```

## 📟 Example output

Copied from `scripts/bench.sh` on an Apple M2 laptop: 365 days, 20,084 factory events.

### Mock recall

```text
== Mock recall: the supplier of ONIONPWD-270519-1 reports peanut
     sku      | allergen | lots | on_hand_kg
--------------+----------+------+------------
 MEAL-LASAGNE | peanut   |   18 |       1143
 MEAL-COTTAGE | peanut   |   16 |        386
 MEAL-TIKKA   | peanut   |   15 |        397

recall opened and every lot held in 32 ms

 lots | finished_lots | held_kg | despatched_kg | customers | finished_accounted_pct
------+---------------+---------+---------------+-----------+------------------------
   72 |            49 |  1926.5 |       17100.6 |         6 |                 100.00

 call_order |         customer          | orders | lots | sent_kg | still_in_date_kg
------------+---------------------------+--------+------+---------+------------------
          1 | Freshway Stores           |      8 |   44 |  4744.9 |           4563.3
          2 | Wardline Hospitals Supply |      7 |   28 |  2737.8 |           2737.8
          3 | Campus Catering           |      8 |   30 |  2639.2 |           2454.0
```

### Where a recall would hurt most

```text
 ingredient | lots | median_finished_lots | worst_finished_lots | median_kg | worst_kg | most_products
------------+------+----------------------+---------------------+-----------+----------+---------------
 ONIONPWD   |   25 |                   97 |                 125 |     37772 |    48753 |             3
 FLOUR      |   15 |                   89 |                 104 |     32010 |    37504 |             2
 TOMATO     |   43 |                   68 |                  92 |     26521 |    35878 |             3
```

Onion powder is 3% of a sauce, yet one bad delivery would typically mean recalling 38 tonnes of meals: a lot lasts about two weeks and touches three products. Ordering it in smaller lots would shrink that at almost no cost.

### The feed

```text
    feed     | messages | applied | cancelled | quarantined | arrived_early | resends_ignored | applied_pct
-------------+----------+---------+-----------+-------------+---------------+-----------------+-------------
 all sources |    20205 |   20058 |        26 |         121 |           865 |             338 |       99.27
```

865 messages arrived before something they depended on and were applied later without help. All 121 in quarantine are faults planted by the generator.

### Workers

| Workers | Seconds for 3,188 messages | Messages/s |
|---:|---:|---:|
| 1 | 2.11 | 1,514 |
| 2 | 1.38 | 2,306 |
| 4 | 1.04 | 3,077 |
| 8 | 1.61 | 1,978 |

The first version got more than 20 times *slower* with a second worker. The four causes, one of them a lock that clashes with foreign-key checks, are explained in the architecture notes.

## 🏗 Project structure

```
food-recall-traceability/
├── db/
│   ├── migrations/
│   │   ├── V001__foundation.sql       roles, products, recipes, allergens, error codes
│   │   ├── V002__event_inbox.sql      partitioned inbox, resends and conflicts
│   │   ├── V003__lots_and_stock.sql   lots, append-only ledger, edges, closure
│   │   ├── V004__genealogy.sql        counted closure, trace forward and back
│   │   ├── V005__recalls.sql          scope, holds, release, closing
│   │   ├── V006__apply_events.sql     one handler per kind of event
│   │   ├── V007__process_inbox.sql    the worker: claim, apply, wait, wake, quarantine
│   │   ├── V008__reports.sql          recall summary, allergens, yield, recall size
│   │   └── V009__access.sql           who may do what
│   └── seed.sql                       the factory and its faulty scanners
├── tests/                             145 assertions in eight files
├── scripts/test.sh, bench.sh
└── docs/ARCHITECTURE.md
```

## 🎯 Skills demonstrated

- **Data pipelines that survive reality:** idempotent intake, out-of-order handling, quarantine with reasons, and a check against ground truth: every lot's booked stock equals the physical stock.
- **Advanced SQL:** recursive queries with weights, a closure table that supports deletion, window functions over recent history, `ROLLUP`, ordered-set aggregates, lateral joins.
- **Concurrency diagnosed, not guessed:** lock types, deadlocks and queue design, with measurements before and after.
- **Data modelling:** append-only ledger, corrections that keep the original claim, constraints as the last line of defence.
- **Judgement:** the closure table is measured against a plain recursive query, and the notes say where it is not worth having.
- **Knowing the business:** mass balance, rework, use-by dates, call lists, and why software should never shrink a recall by itself.

## 🧪 Running tests

```bash
pip install -r requirements.txt && sqlfluff lint db tests
PG_BIN=/path/to/postgresql/17/bin ./scripts/test.sh
```

The script migrates a fresh database, seeds three weeks of traffic, drains it with four workers at once, then runs 145 assertions: intake, bad messages, waiting and waking, counts, genealogy, corrections, recalls, allergens, yields, permissions, and the whole factory against its ground truth.

## 📄 License

MIT. Oakbarrow Kitchens, its suppliers, customers and products are invented.
