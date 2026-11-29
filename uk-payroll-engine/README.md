# 💷 UK Payroll Engine

A payroll engine and API for a UK employer. It works out PAYE income tax, National Insurance, student loans and workplace pensions under the 2025/26 rules, then takes each pay run through calculation, a second person's approval, and finalising. Every payslip comes with a line-by-line explanation of how it was worked out. The demo employer is Ridgeway Recruitment Group, a fictional recruitment agency with about 2,000 staff across England, Scotland and Wales.

## 🏛 Architecture

```mermaid
flowchart LR
    Client[Payroll staff / HR system] -->|X-Api-Key, roles| Api[ASP.NET Core minimal API]
    Api --> Emp[EmployeeService<br/>validation, starter codes]
    Api --> Runs[PayrollRunService<br/>Draft → Calculated → Approved → Finalised]
    Api --> Rep[ReportService<br/>P32, FPS preview, payslips]
    Runs -->|pure, parallel| Domain[Domain calculators<br/>PAYE · NI · loans · pensions]
    Domain --> Rules[(TaxYearRules 2025/26)]
    Emp & Runs & Rep --> Db[(SQLite via EF Core<br/>migrations, concurrency tokens)]
```

The design write-up is in [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

**Role focus:** Software Engineer · **Stack:** C# / .NET 10, ASP.NET Core minimal APIs, EF Core 10 + SQLite (migrations, optimistic concurrency, unique-index idempotency), OpenAPI, API-key auth with role policies, PLINQ, xUnit + WebApplicationFactory

## 🧩 The problem

Payroll is easy to get roughly right and hard to get exactly right. Tax is cumulative over the year, NI is not. Scotland has six tax bands. K codes add pay instead of removing it, and they are capped at half of each period's pay. Directors pay NI on an annual basis. Some pension arrangements reduce taxable pay, some reduce NI as well, and some are taken after tax. Each figure has its own rounding rule. On top of the maths, a payroll department needs controls: one run per period, no approving your own work, and a retry that never counts the same pay twice.

This project answers one question: what should each person be paid this period, and how much does the employer owe HMRC? It gives an exact answer and shows the working for every figure.

## ✨ Features

- **PAYE by HMRC's exact-percentage method.** It parses every code shape HMRC issues: `1257L`, `S`/`C` prefixes, `K` codes, `BR`, `D0`–`D1`, `SD0`–`SD3`, `0T`, `NT` and the `W1`/`M1`/`X` emergency basis. It handles cumulative catch-up and refunds, the K-code regulatory limit, and the week 53 rule.
- **Class 1 NI** for categories A, B, C, H, J, M, Z and X, with the employer's relief up to the upper secondary threshold, the director's annual earnings method and the rule that half a penny rounds down.
- **Student and postgraduate loans** on Plans 1, 2, 4 and 5. Someone on two undergraduate plans has one deduction, at the lower threshold, and a postgraduate loan is deducted on top.
- **Pension auto-enrolment.** Every period it classes each worker as an eligible jobholder, a non-eligible jobholder or an entitled worker. It supports net pay, relief at source and salary sacrifice, and caps a salary sacrifice so pay never falls below the National Minimum Wage.
- **Starters and leavers.** A new starter's tax code comes from the starter checklist (A, B or C), and their P45 figures are carried in. Pay is pro-rated by calendar days in the month someone starts or leaves, and anything paid after leaving is taxed on `0T M1`.
- **Pay run lifecycle.** Creating a run is idempotent through an `Idempotency-Key` header, and a unique index allows only one run per period. A period can't be calculated until the previous one is finalised. Calculation can be repeated, adjustments send the run back to draft, approval needs a second person, and finalising can be retried safely. Every step is written to an audit trail.
- **Reports.** A P32 employer payment record that uses up the £10,500 Employment Allowance, an RTI-style FPS preview, and payslips one page at a time or singly with their workings.
- **A calculator endpoint** that works out a single payslip without saving anything, to compare against HMRC's own tools.

## 🚀 Quick start

```bash
cd uk-payroll-engine
make test                # restore, Release build with warnings as errors, 99 tests
make bench               # a whole tax year for 2,000 employees, printed below
make run                 # API on http://localhost:5090, OpenAPI at /openapi/v1.json
```

API keys are stored only as SHA-256 hashes. To run the API locally, give it one through an environment variable, for example `Auth__Staff__amara__KeySha256=<sha256 of your key>` and `Auth__Staff__amara__Roles__0=clerk`. Then send the key in the `X-Api-Key` header. There are three roles: `clerk` prepares runs, `manager` approves and finalises them, and `auditor` can only read.

```bash
curl -s -X POST localhost:5090/v1/runs -H "X-Api-Key: $KEY" -H "Idempotency-Key: 2025-M07" \
  -H "Content-Type: application/json" -d '{"taxYear":2025,"frequency":"Monthly","period":7,"payDate":"2025-10-28"}'
```

## 📟 Example output

This is real output from `make bench` on an Apple-silicon laptop. It runs 2,000 seeded employees through 12 monthly runs, each created, calculated, approved by a second person and finalised against a real SQLite file. In month 9, 40 senior recruiters get a £4,500 bonus.

```
UK payroll engine: 2025/26, 2,000 monthly employees, seed 42

Calculator: 153,569 payslips/s on one core, 293,523/s across 8 cores

Month  Payslips      Gross £        PAYE £      Emp NI £   Employer NI £       Net £   Calc ms  Final ms
    1      1770  4,781,575.40    673,540.82    209,082.74      554,753.68  3,711,064.56       306       170
    2      1797  4,838,859.53    681,638.31    211,407.75      563,589.52  3,755,694.30       215       179
  ...
    9      1883  5,257,415.93    750,436.92    230,529.28      623,659.19  4,066,790.16       129       105
   12      1872  5,072,851.62    704,439.04    224,196.23      595,943.38  3,945,581.41       118        94
Whole year: 4.7 s for 12 runs

P32 employer payment record (first three months and the year)
  month  1: PAYE £673,540.82, loans £35,682.00, NI £763,836.42, allowance -£10,500.00, due £1,462,559.24
  month  2: PAYE £681,638.31, loans £35,948.00, NI £774,997.27, allowance -£0.00, due £1,492,583.58
  year: due £18,539,956.15, Employment Allowance left £0.00

Payslip RR00005, 2025/26 month 12, code S1257L, net £2,017.68
  gross £2,395.58 from 1 element(s)
  auto-enrolment: EligibleJobholder
  opted out: no contributions
  S1257L on a cumulative basis, period 12 of 12
  pay to date £33,246.96 - free pay £12,579.00 + K addition £0.00 = taxable £20,667
  starter 19% on £2,827
  basic 20% on £12,094
  intermediate 21% on £5,746
  tax due to date £4,162.59 - paid £3,894.50 = £268.09
  NI A: £1,347.58 at 8% + £0.00 at 2% = £107.81
  employer: £1,978.58 at 15% + £0.00 at 15% = £296.79
  Plan2: (£2,395.58 - £2,372.50) x 9% = £2
  net £2,017.68
```

What the run shows:
- Headcount changes from month to month (1,770 paid in month 1 and 1,896 in month 10) because people start and leave during the year, and their salaries are pro-rated.
- Employment Allowance is gone in month 1, because employer NI for a firm this size is about £555k a month. A small employer would see it spread over several months, and a test checks that case.
- The month 9 bonuses push PAYE up by about £39k. The cumulative method then charges the bonus at each person's marginal rate, with no manual correction.
- Calculating 1,800 payslips takes about 120–300 ms, and most of that is the SQLite write rather than the tax arithmetic. The calculator on its own handles 150k payslips a second on one core.

## 🏗 Project structure

```
uk-payroll-engine/
├── Payroll.slnx, Directory.Build.props, global.json, .editorconfig, dotnet-tools.json (dotnet-ef)
├── src/
│   ├── Payroll.Domain/          # pure rules: TaxCode, Paye, NationalInsurance, StudentLoans, Pensions,
│   │                            # Payslips (orchestrator), PayPeriods, TaxYearRules (2025/26), Money (rounding)
│   ├── Payroll.Application/     # EF Core DbContext + migrations, EmployeeService, PayrollRunService,
│   │                            # ReportService (P32, FPS preview), WorkforceGenerator (seeded synthetic staff)
│   ├── Payroll.Api/             # minimal API endpoints, API-key auth, role policies, problem details
│   └── Payroll.Bench/           # whole-year simulation and throughput numbers
├── tests/Payroll.Tests/         # 99 xUnit tests: calculators, invariants, API + lifecycle integration
├── docs/ARCHITECTURE.md
├── Dockerfile, Makefile
```

## 🎯 Skills demonstrated

- **Turning complicated regulations into code that is correct to the penny.** The rules are data in `TaxYearRules`, calculators are pure functions, every rounding rule is named, and known HMRC-method figures are pinned in tests (for example £290.20 PAYE and £116.16 NI on £2,500).
- **A layered .NET service.** Domain, application, API and benchmark projects are separate. It uses dependency injection, the options pattern, `TimeProvider`, `LoggerMessage` source-generated logging and `CancellationToken` throughout.
- **Safety under concurrency and retries.** An idempotency key backed by a unique index, eight racing create requests that produce one run, optimistic concurrency tokens on employees, runs and year-to-date totals, and transactional finalising with a guard against folding the same period in twice.
- **Business controls in code.** No one can approve their own run (four-eyes), periods must be finalised in order, adjustments send a run back to draft, and an audit trail records who did what.
- **API design.** Role-based authorisation policies, RFC 9457 problem details with per-field validation errors, pagination, masked NI numbers, OpenAPI and health checks.
- **Testing.** Parametrised calculator tests, a property-style check that the payslip balances across 2,000 random employees, and integration tests through `WebApplicationFactory` against real SQLite files.

## 🧪 Running tests

```bash
dotnet restore
dotnet format --verify-no-changes --no-restore
dotnet build --no-restore -c Release -warnaserror
dotnet test --no-build -c Release     # 99 tests
```

## 📄 License

MIT. Ridgeway Recruitment Group is fictional and every employee is synthetic. NI numbers use HMRC's never-issued `QQ` example prefix. This is a portfolio project, not payroll software recognised by HMRC: it does not file anything with HMRC and it should not be used to pay real people.
