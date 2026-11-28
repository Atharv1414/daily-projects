# Requirements: automating the monthly commercial pack

_Fictional company. This is the requirements work a business analyst does before anything is built._

## Problem statement

Each month the UK & Ireland business analyst builds the commercial performance pack by hand: download the
sales export, paste it into last month's workbook, fix the territory codes, convert Ireland's euros, rebuild
the pivot tables and write the commentary. It takes about two working days after month-end close, and in the
last year three packs went out with errors (a double-counted export, a wrong euro rate, a broken pivot range).
Regional managers say the pack arrives too late to act on.

**Goal:** the pack is ready on working day 2, with no manual copy-and-paste, a visible log of every data
fix, and the same layout every month.

## Stakeholders

| Stakeholder | Interest | Influence | Engagement |
|---|---|---|---|
| Commercial director | Headline vs budget, early warning | High | Sign off scope, monthly review |
| Brand leads (N, I, B) | Why their brand is ahead or behind | High | Requirements workshops, UAT |
| Regional sales managers (11 territories) | Their territory vs budget, ranked | Medium | Survey, UAT |
| Finance business partner | Numbers reconcile to the ledger; FX handled correctly | High | Define FX and reconciliation rules |
| Sales operations | Owns the CRM export and territory mapping | Medium | Fix data at source |
| Business analyst (owner) | Less manual work, fewer errors | Medium | Build and run |

## RACI: monthly pack

| Activity | BA | Sales ops | Finance | Brand leads | Commercial director |
|---|---|---|---|---|---|
| Provide the sales export | I | **R/A** | I | | |
| Data quality checks and fixes log | **R/A** | C | I | | |
| FX rates and reconciliation | R | | **A** | | I |
| Build the pack | **R/A** | | C | I | I |
| Brand commentary review | R | | | **A** | I |
| Sign-off and distribution | R | | C | C | **A** |

R responsible, A accountable, C consulted, I informed.

## User stories (MoSCoW)

| ID | Priority | Story |
|---|---|---|
| US1 | Must | As a **commercial director**, I want year-to-date sales vs budget and prior year on one page, so that I can see in a minute whether we are on track. |
| US2 | Must | As a **brand lead**, I want the gap to budget split into volume, mix, price and FX, so that I can explain it and act on the right lever. |
| US3 | Must | As a **finance partner**, I want Ireland converted at actual monthly rates and the FX effect shown separately, so that commercial performance is not blurred by currency. |
| US4 | Must | As the **analyst**, I want the export checked and every fix logged, so that errors are caught before the pack goes out. |
| US5 | Should | As a **regional manager**, I want territories ranked with a red/amber/green status, so that I know where to focus. |
| US6 | Should | As a **reviewer**, I want totals to be formulas over the data, so that I can trace any number. |
| US7 | Could | As a **brand lead**, I want a draft commentary written from the numbers, so that I start from facts, not a blank page. |
| US8 | Won't (this release) | Forecast to year end. Agreed to treat as a separate project (see the launch forecast project). |

## Acceptance criteria (Gherkin)

```gherkin
Feature: Monthly commercial pack

  Scenario: The bridge explains the whole gap
    Given actual and budget sales for the year to date
    When the pack is built
    Then budget + volume + mix + price + FX equals actual for every brand, to the penny

  Scenario: FX is only reported where there is foreign currency
    Given sales in Great Britain and Northern Ireland are in GBP
    When the bridge is calculated
    Then the FX effect is zero for every territory except Ireland

  Scenario: Duplicate rows in the export
    Given the export contains two identical rows
    When the data checks run
    Then one copy is removed
    And the data issues sheet lists "Exact duplicate rows" with 2 rows and the action "removed (double export)"

  Scenario: Returns are kept
    Given a row with negative units
    When the data checks run
    Then the row is kept, so the return reduces sales, and it is listed in the data issues sheet

  Scenario: RAG status
    Given a territory at 96% of budget
    Then its status is Amber
    And at 94.9% it is Red, and at 100% or more it is Green
```

Each scenario has a matching automated test in `tests/test_pack.py`.

## Non-functional requirements

- Runs in under a minute on a laptop; no database or server.
- Opens in Excel without macros; every total is a formula a reviewer can click on.
- Fictional data only in this repository; real exports stay inside the company.
