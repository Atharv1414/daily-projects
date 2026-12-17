# Backlog: digital onboarding (MoSCoW)

## ONB-01 · Must: Digital contract and e-signature

As a **new starter**, I want **to receive and sign my contract on my phone the day I accept**, so that **I can start the checks straight away**.

```gherkin
Feature: Digital contract and e-signature

  Scenario: Contract issued from the offer record
    Given an offer has been accepted in the recruitment system
    When the HR administrator approves the offer details
    Then the candidate receives a contract to sign within 1 hour
    And the contract shows the agreed site, hourly rate and start date

  Scenario: Reminder when the contract is not signed
    Given a contract was sent 48 hours ago and is unsigned
    Then the candidate receives a text reminder
    And the case shows as "waiting for candidate" on the HR dashboard
```

## ONB-02 · Must: Digital right-to-work check

As a **new starter with a British or Irish passport**, I want **to prove my right to work online through a certified identity service**, so that **I don't have to visit a branch during working hours**.

```gherkin
Feature: Digital right-to-work check

  Scenario: Passport verified by the identity service
    Given the candidate has a valid British or Irish passport
    When they complete the identity check in the onboarding journey
    Then the right-to-work evidence is stored against their record with the check date
    And no branch appointment is booked

  Scenario: Document the service cannot verify
    Given the candidate holds a document that IDVT does not cover
    Then they are offered a Home Office share-code check or a branch appointment
    And the HR administrator is told which route they chose
```

## ONB-03 · Must: Checks run in parallel

As a **HR administrator**, I want **references and DBS to start as soon as identity is verified**, so that **the slowest check is the only one we wait for**.

```gherkin
Feature: Checks run in parallel

  Scenario: References requested at offer
    Given an offer has been accepted with two referees
    Then both referees are emailed a request within 1 hour

  Scenario: DBS submitted after identity
    Given the role needs a DBS check
    When the right-to-work check passes
    Then a DBS application is submitted the same working day
```

## ONB-04 · Must: Day-one readiness checklist

As a **site manager**, I want **to see, 3 days before a start date, whether kit, pay and access are ready**, so that **nobody arrives to a site with nothing to wear and no way to be paid**.

```gherkin
Feature: Day-one readiness checklist

  Scenario: Start date at risk
    Given a starter is due in 3 days
    And their kit has not been dispatched
    Then the site manager and HR administrator are alerted
    And the start date is not confirmed to the candidate until it is resolved
```

## ONB-05 · Should: Automatic payroll and IT set-up

As a **payroll officer**, I want **starter records created from the onboarding data once checks clear**, so that **I don't re-key bank details and NI numbers**.

```gherkin
Feature: Automatic payroll and IT set-up

  Scenario: Payroll record created on clearance
    Given all pre-employment checks have passed
    Then a payroll starter record is created with the verified details
    And the record is flagged for payroll approval before the next cut-off
```

## ONB-06 · Should: Candidate progress page

As a **new starter**, I want **to see which checks are done and what I still need to do**, so that **I don't take another job while I'm left wondering**.

```gherkin
Feature: Candidate progress page

  Scenario: Candidate checks progress
    Given a candidate is waiting for their DBS result
    When they open their onboarding page
    Then they see each check with its status and the expected date
```

## ONB-07 · Could: Kit ordered at signature

As a **operations manager**, I want **uniform and PPE ordered when the contract is signed, delivered to the site**, so that **kit is there on day one even for quick starts**.

```gherkin
Feature: Kit ordered at signature

  Scenario: Kit ordered on signature
    Given a contract has been signed
    Then a kit order with the starter's sizes is raised to the supplier the same day
```

## ONB-08 · Won't (this phase): Automated reference scoring

As a **recruiter**, I want **references read and scored automatically**, so that **we save more time**.

```gherkin
Feature: Automated reference scoring

  Scenario: Out of scope
    Given the risk of bias in automated judgements about people
    Then references stay human-reviewed in this phase
```
