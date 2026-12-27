# Architecture

## Overview

```mermaid
flowchart TB
    subgraph Api
        K[ApiKeyHandler] --> EP[Endpoints]
    end
    subgraph Storage
        PS[PermissionService<br/>picks a revision] --> DC[DecisionCache]
        PS --> SR[SnapshotReader]
        RS[RelationshipStore<br/>writes, rules, history] --> DB[(SQLite)]
        SR --> DB
    end
    subgraph Core
        SC[Schema<br/>lexer, parser, validator]
        PC[PermissionChecker]
        SL[SubjectLister]
        RL[ResourceLister]
        IA[ImpactAnalyser]
    end
    EP --> PS & RS
    PS --> PC & SL & RL
    RS --> IA --> SL
    PC & SL & RL --> SC
    PC & SL & RL -. IRelationshipReader .-> SR
```

`Core` has no database, clock or network. It sees facts through `IRelationshipReader`, which has a SQLite implementation and an in-memory one.

## The model

A fact is `resource#relation@subject`. The subject is one object (`user:tess`) or everybody holding a relation on another (`group:maths#member`). A **relation** is written; a **permission** is worked out from relations by the rule book.

## Decisions

### Three evaluators, not one

| Question | Class | Direction | Method |
|---|---|---|---|
| May X do this to Y? | `PermissionChecker` | resource to subject | depth-first, stops at the first proof |
| Who may do this to Y? | `SubjectLister` | resource to subject | whole sets, union / intersection / difference |
| What may X do this to? | `ResourceLister` | subject to resource | reverse search for candidates, then a check of each |

One could be built from another, but slowly: listing a teacher's students by checking all 12,000 takes 368 ms, and the reverse search takes 2.8 ms at the median. Three implementations also test each other. The test suite adds a fourth, slow and obvious, and compares all of them on 300 random worlds.

### Groups that contain each other

Real group data has loops. When the checker meets a question it is already answering, it assumes "no".

* A **yes** found under that assumption is a real proof and can be remembered.
* A **no** may be wrong for the inner question. It is remembered only if the loop started at or below it. Each result carries how far up its assumption reaches (the same idea as the low-link in Tarjan's algorithm).

The set-based lister repeats its pass until loops stop adding people.

### Rules with "but not"

`view = reader - view` has no answer. The validator builds a graph of which name depends on which and refuses any loop that crosses the right-hand side of a minus (*stratified negation*). Recursion on the left-hand side is allowed: a folder may inherit from its parent and still block somebody at each level.

This is also what makes the evaluators correct. A "no" on the right becomes a "yes" for the whole rule, so it must be final. Because of the check, it never depends on a question still in progress. The lister solves the right-hand side completely before subtracting. A test covers the case where it would otherwise let a banned person in for good.

### Every write is a new revision

Rows are never changed. Ending a fact fills in `removed_in`. A reader at revision *n* takes rows with `added_in <= n < removed_in`.

* Every answer comes from one consistent state without holding a transaction.
* The cache key contains the revision, so nothing has to be invalidated.
* Questions about the past need no extra machinery.
* **Cost:** the table only grows. A college changes slowly enough for that; a busier system would move old revisions to an archive.

### How fresh is fresh enough?

| Caller sends | Revision used | For |
|---|---|---|
| nothing | at most 5 s old | page views, menus |
| a token | at least the token's | content written after a change of access |
| `latest` | the newest | downloads, exports |
| `asOf` | the one in force then | investigations |

Always reading the newest would be simplest, and with one SQLite file it costs little. The choice exists because the API should not have to change when the store has replicas. The calling system stores the token with the content it protects; without the token, up to five seconds of old access is the documented behaviour.

### End dates and the cache

"Valid at this revision" is not enough when facts end by themselves. Each decision reports the moment until which it holds: the earliest end date among the facts it rests on. A *no* can run out (a block ends), and so can a *yes* by way of an exception to a block. Tests move the clock to check both.

### Rule changes need the code from a preview

The impact is every (person, permission, resource) that differs between the two rule books. The approval code is a hash of the new rules and that list. Publishing works the impact out again **inside the write transaction**. If somebody enrolled in the meantime and the list changed, the code no longer matches.

* **Cost:** the write lock is held for the calculation, 1.3 s with 12,000 students. Rule changes are rare, so correctness was worth more than speed.
* **Rejected:** a "force" flag. It would be used every time.
* Removals from the list need the code too. Locking out every tutor on Monday morning is also an incident.

### Rejected alternatives

* **Roles and groups in the identity provider.** "Tutor of *this* student" becomes one group per student, and there is no exception for conflicts of interest.
* **A general policy language** such as Rego. It can answer "may X?" but cannot, in general, list who may.
* **An existing engine** (OpenFGA, SpiceDB). The right choice for a real college. Building one was the point here.
* **An ORM.** Evaluation needs four small queries, prepared once and answered from the indexes alone.

## Security notes

* API keys are compared by SHA-256 in constant time; only hashes are configured. The keys in `appsettings.Development.json` are for the demo.
* Endpoints without a policy still need a key (fallback policy).
* Ids cannot contain `:`, `#` or `@`, so nobody can write a name that reads as a different fact.
* Clients are trusted to say who the user is. This service decides what that user may do; it does not log them in.

## Limits and next steps

* One SQLite file means one writer and one machine. The store would move to PostgreSQL with the same row layout, and `HistoryAfter` could feed replicas.
* Decisions are not logged. For safeguarding notes, "who did look" matters as much as "who could".
* A facts-only change (such as adding 300 people to a trained group) is not previewed. The same analyser could compare two sets of facts.
* Facts cannot start in the future, only end.
* `/subjects` and `/resources` work out the whole list and then cut a page from it. Without a token or `asOf`, two pages can come from different revisions.
