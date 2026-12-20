# 🧹 Loyalty Data Erasure

When a customer says "delete my data", a shop has one month to do it, and the data is in hundreds of files that cannot be edited, in backups, and in other people's support tickets. This pipeline loads a retail loyalty scheme into a data lake in a way that makes erasure possible from the first day, then carries it out: the person's data becomes unreadable **within milliseconds**, the rows are removed in a nightly sweep, every file is searched for leftovers, and a signed certificate goes on file. Data that arrives late, or comes back from a backup, is erased again.

The shop, **Pennywell Stores**, is fictional and all data is generated.

## 🏛 Architecture

```mermaid
flowchart LR
    L[Sign-ups, receipts,<br/>tickets, marketing] --> E[Load: encrypt with<br/>one key per person]
    E --> B[(Parquet)] --> W[(DuckDB<br/>silver, gold)]
    Q[Erasure request] --> F[Find all accounts<br/>of the person]
    F --> S[Shred the keys] --> R[Sweep: rewrite files] --> V{Search<br/>every file}
    V -- clean --> C[Signed certificate]
    V -- leftovers --> X[Stop, say where]
    S -- tombstones --> E
```

Design decisions, a comparison of the two ways to erase, and limits: [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

**Role focus:** Data Engineer · **Stack:** Python, PyArrow/Parquet, DuckDB, SQLite, `cryptography` (AES-256-GCM, HMAC, Ed25519), pytest + Hypothesis

## 🧩 The problem

Article 17 of the UK GDPR gives people the right to have their data erased. In a data lake that is harder than a `DELETE`:

* One person has several accounts under different emails and cards.
* Two people at one address share a phone number. Erase one, and the other must not notice.
* Parquet files cannot be changed, only written again.
* Sales records must be kept for tax, but not the person on them.
* A delayed file from before the request arrives a week after it.
* Somebody restores a backup.
* And at the end: how do you *know* it is gone, when you no longer know what to search for?

## ✨ Features

* **One encryption key per person.** Deleting 60 bytes makes every copy of their personal fields unreadable, backups included
* **Accounts joined by email and card**, through any chain of sign-ups, and never by phone number
* **Shred now, sweep later.** 5 ms per person on request; files are rewritten once for everybody who is waiting
* **A policy per dataset**: profiles, tickets and marketing are deleted, receipts are unlinked and lose their time of day
* **Mentions in other people's tickets** are found and edited, inside the encryption
* **Tombstones with a time**: older records are refused, while somebody who joins again is welcome
* **Verification that fails closed**: reads every file, decrypts what is left, and treats a file it cannot read as a failure
* **Restore drill**: `reconcile` erases everybody in the ledger again after a backup comes back
* **Crash-safe**: every step can be repeated, files appear by rename, and tests cut the power at three points
* **Deadlines**: one calendar month, moved on to a working day, with England's bank holidays
* **Legal holds**, subject access (the same person in readable form) and Ed25519-signed certificates with no personal data
* **Privacy by default for analysts**: no names in the warehouse, redacted tickets, groups under ten hidden

## 🚀 Quick start

```bash
pip install -e ".[dev]"
loyalty-erasure demo      # the story below, in a temporary folder
loyalty-erasure bench

# or step by step
loyalty-erasure generate && loyalty-erasure load
echo "some.email@mail.example" | loyalty-erasure receive email
loyalty-erasure shred 1 && loyalty-erasure sweep
loyalty-erasure check-certificate lake/certificates/request-000001.json
```

Identifiers are read from a prompt or a pipe, so they do not end up in the shell history.

## 📟 Example output

```text
$ loyalty-erasure demo
LOAD      187,194 records of 20,000 people
          {'profiles': 20959, 'receipts': 99025, 'tickets': 7198, 'marketing': 60012} in 2.6 s
          rejected {'profiles': 12}, no member {'receipts': 11778}

RECEIVE   request 1, due 19 February 2026
          3 linked accounts, holding {'profiles': 5, 'marketing': 6, 'tickets': 1, 'receipts': 2}
SHRED     3 keys deleted in 8 ms
          access now says: No live subject has this email
SWEEP     11 of 48 files in 0.7 s
          deleted {'profiles': 5, 'marketing': 6, 'tickets': 1}, unlinked {'receipts': 2}, edited {}
VERIFY    49 files, 92,300 values, 0 residues
          same household, same phone: untouched
          total sales £3,888,740.62: unchanged

LATE      an old sign-up again: 1 refused; a new one from February: 1 accepted
RESTORE   an old backup brings the person back: {'profiles': 5, 'marketing': 6, 'tickets': 1, 'receipts': 2}
RECONCILE erased again from the ledger in 0.9 s, 92,301 values checked, 0 residues
```

## 📊 Why sweep together?

`loyalty-erasure bench`: 531,639 records of 30,000 people over 24 months, in 96 files, on an Apple silicon laptop. The sweep includes rebuilding the warehouse and checking every file.

| People erased | Shred, each | Sweep | Sweep per person | Files rewritten |
|---|---|---|---|---|
| 1 | 6.8 ms | 1.48 s | 1.479 s | 15 of 96 |
| 10 | 5.2 ms | 1.63 s | 0.163 s | 55 of 96 |
| 100 | 5.2 ms | 1.82 s | 0.018 s | 95 of 96 |
| 500 | 5.1 ms | 2.39 s | 0.005 s | 96 of 96 |

One person already touches 15 files, and 100 people touch nearly all of them. Five hundred people cost 1.6 times as much as one. So the part that protects the person runs at once, and the part that costs money runs once a night.

## 🏗 Project structure

```text
src/loyalty_data_erasure/
  config.py        the lake's layout and the policy for each dataset
  identifiers.py   one spelling for each email, card and phone; finding and redacting them in text
  crypto.py        key wrapping, field encryption, keyed hashes, signatures
  keystore.py      who is who, account links, mentions, shredding
  ledger.py        requests, steps, tombstones, legal holds
  ingest.py        landing files to encrypted Parquet
  bronze.py        schemas and atomic file writes
  warehouse.py     silver and gold in DuckDB
  sweep.py         rewriting files: delete, unlink, edit mentions
  verify.py        the search for leftovers
  certificate.py   signed statements
  deadlines.py     due dates
  service.py       the workflow
  generate.py, demo.py, cli.py, lock.py
tests/             64 tests
```

## 🎯 Skills demonstrated

* Designing a data platform around a legal requirement, with the trade-offs written down
* Layered lake on Parquet and DuckDB with idempotent, crash-safe loads and late data
* Identity resolution, including when *not* to merge
* Applied cryptography with a standard library: envelope encryption, authenticated context, blind indexes
* Knowing where deleted data survives: free pages, old blocks, landing files, backups
* Verification that is itself tested with planted leftovers

## 🧪 Running tests

```bash
pytest -q        # 64 tests, about 5 seconds
ruff check . && ruff format --check .
```

Property tests check that redaction leaves nothing to find and that due dates are always working days. The verifier is tested by planting an export, an old database, a hidden mention and an unreadable file.

## 📄 License

MIT. See [LICENSE](LICENSE).
