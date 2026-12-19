# 💳 SaaS Subscription Billing API

[![tests](https://github.com/Atharv1414/daily-projects/actions/workflows/tests.yml/badge.svg)](https://github.com/Atharv1414/daily-projects/actions/workflows/tests.yml)
![Python](https://img.shields.io/badge/python-3.10%2B-blue)
![License: MIT](https://img.shields.io/badge/license-MIT-green)
![FastAPI](https://img.shields.io/badge/FastAPI-009688?logo=fastapi&logoColor=white)
![SQLAlchemy](https://img.shields.io/badge/SQLAlchemy-2.0-D71F00)
![Pydantic](https://img.shields.io/badge/Pydantic-v2-E92063)
![Coverage](https://img.shields.io/badge/coverage-99%25-brightgreen)

## Business problem

A small B2B software company sells three plans (Starter with a 14-day trial, Team and Business) and
bills customers by hand from a spreadsheet. Upgrades in the middle of a month are charged
inconsistently, UK customers are sometimes invoiced without VAT, and when a card is declined nobody
chases it, so failed payments quietly become lost revenue. This REST API takes over recurring
billing. It runs trials and anchored monthly or annual periods, prorates plan changes to the day,
adds UK VAT, collects payment automatically and retries declined cards on a dunning schedule
before cancelling. Every change is published as an HMAC-signed event that other systems can use.

## 🎯 Skills demonstrated

- **REST API design.** Resource-oriented routes, the right status codes (201, 401, 402, 404, 409, 422), one error envelope with machine-readable codes, and OpenAPI docs at `/docs`.
- **Domain modelling of money.** Integer pence, `Decimal` half-up rounding only where fractions appear, day-based proration, account credit and VAT that reconcile to the penny (enforced by a `CHECK` constraint).
- **Reliability patterns.** Idempotency keys with request hashing, a billing run that is safe to repeat and catches up in date order, and partial unique indexes as race backstops.
- **Business rules as a state machine.** Trial, active, past due and canceled, with dunning retries at days 3, 8 and 15 before an invoice is written off.
- **Security.** API-key auth with constant-time comparison and HMAC-SHA256 webhook signatures that receivers can verify.
- **Testing and clean architecture.** 43 pytest tests (99% coverage) through FastAPI's `TestClient`, with an injectable clock and a payment-gateway `Protocol` so time and card declines are deterministic.

## Features

| Area | What it does |
|---|---|
| Plans | Monthly or annual price points with optional free trials |
| Customers | Unique case-insensitive emails, country for VAT, stored payment method, account-credit balance |
| Subscriptions | Trial, or the first period invoiced in advance. One live subscription per customer |
| Billing periods | Anchored to the sign-up day: 31 Jan → 28 Feb → 31 Mar |
| Plan changes | Day-based proration. Upgrades are invoiced now; downgrades become credit on the next invoice |
| Tax | 20% UK VAT for `GB` customers, rounded half-up on the net after credit |
| Collection | Charges the card on issue. Declines retry after 3, 5 and 7 days, then the invoice is written off and the subscription cancelled |
| Recovery | `POST /invoices/{id}/pay` after the customer updates their card |
| Cancellation | At period end (default) or immediately |
| Events | Append-only, HMAC-signed `invoice.*` and `subscription.*` events; poll with `after_id` |
| Reporting | MRR, ARR, subscriptions by status, cash collected, VAT, outstanding, written off, dunning recoveries |
| Simulation | `subscription-billing demo` runs six months of a growing SaaS business through the real service layer |

## Architecture

```mermaid
flowchart LR
    C[Client / admin UI] -->|JSON + X-API-Key| R[FastAPI routers]
    S[Scheduler] -->|POST /billing/run daily| R
    R --> D[deps: API key, session,<br/>clock, idempotency]
    R --> B[services.Billing<br/>billing rules]
    B --> M[money.py · periods.py]
    B --> G[PaymentGateway<br/>FakeGateway in dev]
    B --> W[webhooks.py<br/>HMAC signing]
    B --> DB[(SQLite via<br/>SQLAlchemy 2.0)]
    DB --> E[GET /events] --> X[Downstream systems:<br/>CRM, email, finance]
```

The subscription state machine, every billing rule and the trade-offs are in
[docs/architecture.md](docs/architecture.md).

## Quick start

```bash
git clone https://github.com/Atharv1414/daily-projects.git && cd daily-projects/subscription-billing-api
pip install -e .
subscription-billing demo            # six-month simulation
subscription-billing serve           # API on http://127.0.0.1:8000, docs at /docs
```

Set `BILLING_API_KEY`, `BILLING_WEBHOOK_SECRET` and `BILLING_DATABASE_URL` for anything other than
local use. Test cards: `pm_card_ok`, `pm_card_declined`, `pm_card_insufficient_funds` (fails twice,
then succeeds).

## Example output

A real API session captured with `TestClient`. A UK customer joins Team (£49/month) on 1 March,
upgrades to Business (£129/month) on 17 March, and renews on 1 April:

```text
$ POST /subscriptions  {"customer_id": 1, "plan_code": "team"}
201  {
  "id": 1,
  "plan_code": "team",
  "status": "active",
  "current_period_start": "2026-03-01",
  "current_period_end": "2026-04-01"
}

$ POST /subscriptions/1/change-plan  {"plan_code": "business"}
200  {
  "number": "INV-2026-000002",
  "lines": [
    {
      "description": "Unused time on Team (15 of 31 days)",
      "amount_pence": -2371
    },
    {
      "description": "Remaining time on Business (15 of 31 days)",
      "amount_pence": 6242
    }
  ],
  "subtotal_pence": 3871,
  "vat_pence": 774,
  "total_pence": 4645,
  "status": "paid"
}

$ POST /billing/run
200  {
  "as_of": "2026-04-01",
  "actions": {
    "invoices_issued": 1,
    "payments_succeeded": 1,
    "renewals": 1
  }
}

$ GET /events?limit=2&type=invoice.paid
200  [
  {
    "id": 2,
    "type": "invoice.paid",
    "payload": "{\"invoice\": \"INV-2026-000001\", \"total_pence\": 5880}",
    "signature": "t=2,v1=fb1a5e5c4e78468fbe6e6e402ec19265af65ac4a73b79150252e33c4119a531d"
  }
]
```

The proration is exact: 15 of 31 days of Team is £23.71 credit, 15 days of Business is £62.42,
and the £38.71 net plus 20% VAT (£7.74) is charged straight away.

`subscription-billing demo` (seed 7): six months of a small SaaS business, 192 sign-ups,
with 12% of cards set to decline, billed by a daily run:

```text
Month     Sign-ups  Paying         MRR    Collected Declines Recovered Churn vol Churn invol
--------------------------------------------------------------------------------------------
Jan 2026        33      21   £1,089.00    £1,232.70        0         0         1           0
Feb 2026        28      44   £1,956.00    £2,189.20        8         2         3           0
Mar 2026        24      63   £2,867.00    £3,373.08       16         6         5           2
Apr 2026        29      83   £3,917.00    £4,239.87       15         4         6           1
May 2026        38     113   £5,197.00    £5,829.07       28        10         4           2
Jun 2026        40     144   £6,646.00    £7,740.60       21        10         8           0

Final MRR £6,646.00  |  ARR £79,752.00
Subscriptions: 141 active, 3 past due, 16 trialing, 32 canceled
Invoices issued 488  |  collected £24,604.52 (incl. VAT £3,015.25)
Failed invoices recovered: 32, written off: 5  |  outstanding £140.40  |  written off £182.20
```

## Key results

- **Retries and card updates recovered 32 of 37 failed invoices (86%).** Only 5 were written off (£182.20), against £24,604.52 collected over six months. With no dunning, all 37 would have gone unpaid.
- **MRR grew from £1,089 to £6,646** (ARR £79,752) as 192 customers signed up and 32 cancelled; 5 of the 32 cancellations were involuntary, caused by a final failed payment.
- **VAT reconciles to the penny.** £3,015.25 of VAT was collected on UK invoices only, and every invoice satisfies `total = subtotal - credit + VAT` at database level.
- **The billing run is idempotent.** Re-running a date does nothing, and a run after a gap catches up in the order a daily run would have (tested by billing 31 January to 31 March in one call).

## Usage

| Method and path | Purpose |
|---|---|
| `POST /plans`, `GET /plans` | Create and list plans |
| `POST /customers`, `GET/PATCH /customers/{id}` | Create a customer, read it, update the payment method |
| `GET /customers/{id}/invoices` | A customer's invoices with lines |
| `POST /subscriptions` | Subscribe (`Idempotency-Key` supported) |
| `GET /subscriptions/{id}` | Read a subscription |
| `POST /subscriptions/{id}/change-plan` | Prorated upgrade or downgrade (`Idempotency-Key` supported) |
| `POST /subscriptions/{id}/cancel?at_period_end=true` | Cancel at period end, or now with `false` |
| `GET /invoices/{id}`, `POST /invoices/{id}/pay` | Read an invoice; retry payment now |
| `POST /billing/run?as_of=YYYY-MM-DD` | Renewals, trial conversions and retries due up to the date |
| `GET /events?type=&after_id=&limit=` | Signed webhook events |
| `GET /reports/summary` | MRR, ARR and collections |
| `GET /health` | Liveness (no key needed) |

| Command | Purpose |
|---|---|
| `subscription-billing serve [--host --port]` | Run the API with uvicorn |
| `subscription-billing demo [--seed N --days N]` | Run the seeded simulation |

## Project structure

```text
subscription-billing-api/
├── src/subscription_billing/
│   ├── __init__.py          # package docstring, __version__
│   ├── __main__.py          # CLI: serve, demo
│   ├── main.py              # app factory
│   ├── config.py            # settings from BILLING_* env vars
│   ├── deps.py              # API key, session, clock, idempotency
│   ├── errors.py            # DomainError + JSON error envelope
│   ├── database.py          # engine and session factory
│   ├── models.py            # plans, customers, subscriptions, invoices, events
│   ├── schemas.py           # Pydantic v2 request and response models
│   ├── services.py          # billing rules and the billing run
│   ├── money.py             # pence, proration, VAT
│   ├── periods.py           # anchored month arithmetic
│   ├── gateway.py           # PaymentGateway protocol + FakeGateway
│   ├── webhooks.py          # HMAC signing and verification
│   ├── clock.py             # injectable clock
│   ├── demo.py              # six-month simulation
│   └── routers/             # catalogue, subscriptions, billing
├── tests/                   # 43 pytest tests
├── docs/architecture.md     # state machine, rules, trade-offs
├── pyproject.toml
├── LICENSE
└── README.md
```

## Development

```bash
pip install -e ".[dev]"
ruff check . && ruff format --check .
pytest                       # 43 tests, coverage report included
```

## License

MIT. See [LICENSE](LICENSE). The company, customers and data in the demo are synthetic.
