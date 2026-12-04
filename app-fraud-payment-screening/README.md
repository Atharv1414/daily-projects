# 🛡 APP Fraud Payment Screening

A .NET 10 service a UK bank could put in front of Faster Payments to catch **authorised push payment (APP) scams**
before the money leaves: the customer is tricked into sending it themselves, so card-style fraud checks don't help.
It checks the payee's name the way Confirmation of Payee does, scores each payment against the customer's own
habits and against what other customers are doing, holds the risky ones for an analyst with a four-eyes approval
step, feeds confirmed mule accounts back into screening, and works out refunds under the PSR's reimbursement rules.

## 🏛 Architecture

```mermaid
flowchart LR
    CH[Online banking] -->|POST /payments + Idempotency-Key| API[ASP.NET Core API]
    API --> INBOX[(Bounded Channel)]
    INBOX --> W[Single screening worker]
    W --> COP[Name check] & RULES[Risk rules]
    W <--> MEM[Behaviour store<br/>profiles · fan-in · mule list]
    W -->|batch commit| DB[(SQLite / EF Core)]
    AN[Analysts] --> CASES[Case API<br/>maker-checker] --> DB
    CASES -->|trust payee / mark mule| INBOX
    AN --> CLAIMS[Reimbursement claims] --> DB
```

Design decisions, trade-offs and limitations: [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md)

**Role focus:** Software Engineer · **Stack:** C# / .NET 10, ASP.NET Core minimal APIs, EF Core + SQLite (migrations,
optimistic concurrency, WAL), `System.Threading.Channels`, `BackgroundService`, API-key auth with role policies,
RFC 9457 problem details, OpenAPI, xUnit + `WebApplicationFactory`, Docker

## 🧩 The problem

APP scams cost UK customers hundreds of millions of pounds a year, and since October 2024 the sending and receiving
banks split the refund 50:50. The bank now pays for scams it lets through, but it can't hold every unusual payment:
each false alarm is a customer who can't pay their builder. The question this service answers for every payment, in
milliseconds: **is this one worth stopping, and can we explain why?**

## ✨ Features

- **Confirmation of Payee matching** — normalises titles, accents, punctuation and `Ltd`/`Limited`; returns Match,
  Close match (typo, initial, missing middle name, via Jaro-Winkler), Account-type mismatch, No match or Not found.
  Like the real scheme, it only reveals the holder's name on a close match.
- **Behaviour-based risk rules** with named, readable reasons: new payee, unusual amount (z-score of log amount
  against the customer's own history), high value, velocity, rising payments to one payee (romance/investment),
  **mule fan-in** (many customers paying an account for the first time in 24 hours), scam wording in the reference,
  new device with a new payee, night-time in UK time (BST aware), confirmed-mule list.
- **Vulnerable customers** get a lower hold threshold and high-priority cases.
- **Single-writer pipeline:** bounded `Channel` with back-pressure (503 + `Retry-After` when full), one worker,
  batch commits, exact idempotency on `Idempotency-Key` (retry returns the original result; a reused key for a
  different payment is a 409).
- **Case management:** assign → propose → approve/reject, with **four-eyes control** in the domain (you can't approve
  your own proposal), optimistic concurrency on case versions, SLA due times (1 h high, 4 h normal), full history.
- **Feedback loop:** releasing a case trusts that payee for the customer; confirming fraud puts the account on the
  mule list, so every other customer paying it is blocked straight away.
- **PSR reimbursement calculator:** scope (FPS/CHAPS, not own account, after 7 Oct 2024, within 13 months), £85,000 cap,
  £100 excess (not for vulnerable customers), gross-negligence exception, 50:50 split with the receiving half shared
  pro rata across receiving banks, 5-business-day deadline.
- **Evaluation harness and benchmark** on a seeded synthetic bank with five scam typologies and labelled ground truth.

## 🚀 Quick start

```bash
dotnet test -c Release             # 83 tests
make bench                         # detection metrics + throughput (5,000 customers)
./scripts/demo.sh                  # starts the API with 500 synthetic customers and walks through a scam
dotnet run --project src/Screening.Api   # OpenAPI at /openapi/v1.json
```

API keys are configured as SHA-256 hashes (`Auth:Staff:<name>:KeySha256` and `Roles`), e.g. through environment
variables; `scripts/demo.sh` shows how. No key is stored in the repository.

## 📟 Example output

### Detection on 90 days of a synthetic 5,000-customer bank (`make bench`)

135,099 payments; scams start after a 30-day warm-up, so 90,166 payments are scored, 210 of them scam payments from
83 victims.

| Strategy                           | Precision | Recall | £ recall  | Victims  | Hold rate | FP/1000  | FP:TP  |
|------------------------------------|-----------|--------|-----------|----------|-----------|----------|--------|
| baseline: new payee >= £1,000      |     4.3 % | 13.8 % |    36.5 % |   34.9 % |    0.74 % |      7.1 |   22.1 |
| rules, no analyst feedback         |     8.5 % | 38.6 % |    83.1 % |   57.8 % |    1.06 % |      9.7 |   10.8 |
| rules (hold 40, block 75)          |    17.7 % | 76.7 % |    96.6 % |   83.1 % |    1.01 % |      8.3 |    4.6 |
| rules (hold 30, block 75)          |     6.6 % | 81.4 % |    97.9 % |   87.9 % |    2.86 % |     26.8 |   14.1 |
| rules (hold 50, block 75)          |    32.6 % | 66.2 % |    93.6 % |   67.5 % |    0.47 % |      3.2 |    2.1 |
| rules (hold 60, block 75)          |    39.1 % | 62.9 % |    92.5 % |   61.5 % |    0.37 % |      2.3 |    1.6 |

| Typology            | Payments | Caught | Victims | Protected |
|---------------------|----------|--------|---------|-----------|
| hmrc_impersonation  |       16 |     14 |      10 |         9 |
| investment          |       74 |     58 |      20 |        19 |
| purchase            |       14 |      7 |      14 |         7 |
| romance             |       66 |     42 |      20 |        15 |
| safe_account        |       40 |     40 |      19 |        19 |

What it shows:
- At the default thresholds the rules hold **1 in 100 payments** and stop **97% of scam money** (77% of scam
  payments), against 37% of the money for the common "new payee over £1,000" rule at a similar hold rate.
- **The analyst feedback loop doubles recall** (38.6% → 76.7%): once one victim's payment to a mule is confirmed,
  every later payment to that account is blocked. That row assumes analysts are always right, so treat the
  no-feedback row as the floor.
- **Purchase scams are the weak spot** (7 of 14): one modest payment to a correctly named account looks like normal
  life. Only fan-in catches them, and only after several victims.
- Holding at 50 instead of 40 halves friction (FP per 1,000 genuine 8.3 → 3.2) and protects 67.5% of victims rather
  than 83.1%. That is a business decision; the thresholds are configuration.

Why genuine customers get held (top signals on false positives): `UNUSUAL_AMOUNT` 91%, `NEW_PAYEE` 70%,
`COP_CLOSE_MATCH` 49%. An earlier version counted *all* senders for fan-in and held 15.8% of payments because
utility companies are paid by thousands of customers; the write-up is in [ARCHITECTURE.md](docs/ARCHITECTURE.md).

### Throughput (Apple Silicon laptop, Release build)

```
Engine only (CoP + rules + profile update): 260,803 payments/s, 3.8 µs each
SQLite pipeline, batch   1:   2,239 payments/s, p50 batch commit   0.37 ms, p99   1.55 ms
SQLite pipeline, batch  16:   6,938 payments/s, p50 batch commit   1.99 ms, p99   6.22 ms
SQLite pipeline, batch  64:   7,949 payments/s, p50 batch commit   7.47 ms, p99  37.09 ms
SQLite pipeline, batch 256:   8,709 payments/s, p50 batch commit  28.30 ms, p99  44.74 ms
```

Scoring is cheap; the database commit is the cost, which is why the worker batches.

### The API (`./scripts/demo.sh`, real responses, trimmed)

A "bank security" caller tells customer 7 to move £9,400 to a "safe account in your own name":

```json
{"status":"Blocked","score":100,"signals":[
  {"code":"COP_NO_MATCH","points":35,"detail":"Name check: no match (similarity 0.63)."},
  {"code":"NEW_PAYEE","points":15,"detail":"First payment to this account."},
  {"code":"NEW_DEVICE_NEW_PAYEE","points":15,"detail":"New payee set up from a device first seen today (Web)."},
  {"code":"UNUSUAL_AMOUNT","points":20,"detail":"£9,400.00 is 7.0 SD above this customer's usual payments."},
  {"code":"HIGH_VALUE","points":10,"detail":"£9,400.00 is at or above £5,000."},
  {"code":"SCAM_REFERENCE","points":35,"detail":"Reference mentions \"safe account\" (safe-account impersonation scam wording)."}],
 "cop":"NoMatch","copNameToShow":null,"caseId":1,"replayed":false}
```

The analyst who proposed "confirm fraud" tries to approve it: `approve as analyst -> HTTP 403`. A senior approves,
and then a different customer tries to pay the same account £60 for "tickets":

```json
{"status":"Blocked","score":100,"signals":[
  {"code":"CONFIRMED_MULE","points":100,"detail":"Receiving account is on the confirmed-mule list."}, ...]}
```

Customer 7's usual £45 to their letting agent, and a name check typed with an initial:

```json
{"status":"Released","score":0,"signals":[],"cop":"Match","copNameToShow":null,"caseId":null,"replayed":false}
{"outcome":"CloseMatch","nameToShow":"Kestrel Lettings Ltd"}
```

## 🏗 Project structure

```
app-fraud-payment-screening/
├── src/
│   ├── Screening.Domain/        # pure logic: Money, AccountRef, PayeeNameMatcher, CustomerProfile,
│   │                            # RiskEngine, ReviewCase (four-eyes), ReimbursementCalculator
│   ├── Screening.Application/
│   │   ├── Pipeline/            # ScreeningInbox (Channel), ScreeningWorker, ScreeningProcessor, ProfileStore
│   │   ├── Payments/ Cases/ Claims/ Reports/   # services used by the API
│   │   ├── Persistence/         # EF Core DbContext, rows, migrations, SQLite pragmas
│   │   └── Seeding/             # SyntheticBank generator, Evaluator, DatabaseSeeder
│   ├── Screening.Api/           # minimal API endpoints, API-key auth + role policies, problem details
│   └── Screening.Bench/         # detection metrics and throughput
├── tests/Screening.Tests/       # domain, pipeline (SQLite) and API (WebApplicationFactory) tests
├── scripts/demo.sh              # end-to-end walkthrough against the real API
├── docs/ARCHITECTURE.md
├── Dockerfile · Makefile · Screening.slnx
```

## 🎯 Skills demonstrated

- **Concurrency design:** single-writer actor over `System.Threading.Channels` with bounded back-pressure,
  `TaskCompletionSource` request/response, batching, and a deliberate recovery path when a commit fails.
- **Correctness under retries:** idempotency keys that are race-free by construction, with a database constraint as
  a backstop and a conflict for misuse.
- **Domain modelling:** money in pence, a case state machine that enforces separation of duties, and regulation
  (PSR reimbursement) turned into tested code.
- **Measuring, not guessing:** an evaluation harness with ground truth, a baseline, threshold sweeps and a
  false-positive breakdown that found and fixed a rule holding 15.8% of payments.
- **Production API habits:** role-based authorisation, RFC 9457 errors, optimistic concurrency (409s), pagination and
  filtering, EF Core migrations, health checks, metrics (`Meter`), options validation on start-up, Docker.
- **Testing:** 83 xUnit tests across domain rules, the batch processor on real SQLite, and the HTTP API end to end,
  including a 40-request concurrent burst with duplicate keys.

## 🧪 Running tests

```bash
dotnet restore
dotnet format --verify-no-changes --no-restore
dotnet build --no-restore -c Release -warnaserror
dotnet test --no-build -c Release
```

## 📄 License

MIT. Fernhill Bank and every customer, payee and bank name here are made up; all data is synthetic.
