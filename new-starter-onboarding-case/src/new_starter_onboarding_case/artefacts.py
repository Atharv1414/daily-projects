"""The analyst's written artefacts as data, so they can be validated and rendered: stakeholders,
RACI, the MoSCoW backlog with Gherkin acceptance criteria, and the risk register."""

from __future__ import annotations

from dataclasses import dataclass

STAKEHOLDERS = [
    # name, interest (1-5), influence (1-5), what they need
    ("HR Director (sponsor)", 5, 5, "Time to start and 90-day retention on the board pack"),
    ("HR administrators", 5, 2, "Less chasing and re-keying; no new system to babysit"),
    ("Regional operations managers", 4, 4, "Starters who can work, with kit, on the day promised"),
    ("Recruiters", 4, 3, "Fewer candidates lost between offer and start"),
    ("Payroll", 3, 3, "Clean starter data before the payroll cut-off"),
    ("IT service desk", 2, 2, "Requests early enough to build accounts"),
    (
        "Compliance and vetting",
        3,
        4,
        "Right-to-work and DBS evidence that survives a Home Office audit",
    ),
    ("Finance Director", 3, 5, "A payback inside two years and cash benefits, not just hours"),
    ("New starters", 5, 1, "To know what happens next and be paid on time"),
]

RACI_ACTIVITIES = [
    "Approve business case and budget",
    "Choose the onboarding platform",
    "Configure digital right-to-work (IDSP)",
    "Integrate with HRIS and payroll",
    "Redesign the onboarding process",
    "Train HR administrators and branches",
    "Measure benefits after go-live",
]
RACI_ROLES = [
    "HR Director",
    "HR Ops lead",
    "Business analyst",
    "IT",
    "Payroll",
    "Compliance",
    "Finance",
]
RACI = [
    "A R C I I C C",
    "A R C C I C I",
    "I A C R I C I",
    "I A C R R I I",
    "A R R C C C I",
    "I A R I I C I",
    "A R R I C I C",
]


def raci_rows() -> list[tuple[str, list[str]]]:
    return [(a, row.split()) for a, row in zip(RACI_ACTIVITIES, RACI, strict=True)]


@dataclass(frozen=True)
class Story:
    id: str
    priority: str  # Must, Should, Could, Won't
    title: str
    as_a: str
    i_want: str
    so_that: str
    gherkin: str


BACKLOG = [
    Story(
        "ONB-01",
        "Must",
        "Digital contract and e-signature",
        "new starter",
        "to receive and sign my contract on my phone the day I accept",
        "I can start the checks straight away",
        """Scenario: Contract issued from the offer record
  Given an offer has been accepted in the recruitment system
  When the HR administrator approves the offer details
  Then the candidate receives a contract to sign within 1 hour
  And the contract shows the agreed site, hourly rate and start date

Scenario: Reminder when the contract is not signed
  Given a contract was sent 48 hours ago and is unsigned
  Then the candidate receives a text reminder
  And the case shows as "waiting for candidate" on the HR dashboard""",
    ),
    Story(
        "ONB-02",
        "Must",
        "Digital right-to-work check",
        "new starter with a British or Irish passport",
        "to prove my right to work online through a certified identity service",
        "I don't have to visit a branch during working hours",
        """Scenario: Passport verified by the identity service
  Given the candidate has a valid British or Irish passport
  When they complete the identity check in the onboarding journey
  Then the right-to-work evidence is stored against their record with the check date
  And no branch appointment is booked

Scenario: Document the service cannot verify
  Given the candidate holds a document that IDVT does not cover
  Then they are offered a Home Office share-code check or a branch appointment
  And the HR administrator is told which route they chose""",
    ),
    Story(
        "ONB-03",
        "Must",
        "Checks run in parallel",
        "HR administrator",
        "references and DBS to start as soon as identity is verified",
        "the slowest check is the only one we wait for",
        """Scenario: References requested at offer
  Given an offer has been accepted with two referees
  Then both referees are emailed a request within 1 hour

Scenario: DBS submitted after identity
  Given the role needs a DBS check
  When the right-to-work check passes
  Then a DBS application is submitted the same working day""",
    ),
    Story(
        "ONB-04",
        "Must",
        "Day-one readiness checklist",
        "site manager",
        "to see, 3 days before a start date, whether kit, pay and access are ready",
        "nobody arrives to a site with nothing to wear and no way to be paid",
        """Scenario: Start date at risk
  Given a starter is due in 3 days
  And their kit has not been dispatched
  Then the site manager and HR administrator are alerted
  And the start date is not confirmed to the candidate until it is resolved""",
    ),
    Story(
        "ONB-05",
        "Should",
        "Automatic payroll and IT set-up",
        "payroll officer",
        "starter records created from the onboarding data once checks clear",
        "I don't re-key bank details and NI numbers",
        """Scenario: Payroll record created on clearance
  Given all pre-employment checks have passed
  Then a payroll starter record is created with the verified details
  And the record is flagged for payroll approval before the next cut-off""",
    ),
    Story(
        "ONB-06",
        "Should",
        "Candidate progress page",
        "new starter",
        "to see which checks are done and what I still need to do",
        "I don't take another job while I'm left wondering",
        """Scenario: Candidate checks progress
  Given a candidate is waiting for their DBS result
  When they open their onboarding page
  Then they see each check with its status and the expected date""",
    ),
    Story(
        "ONB-07",
        "Could",
        "Kit ordered at signature",
        "operations manager",
        "uniform and PPE ordered when the contract is signed, delivered to the site",
        "kit is there on day one even for quick starts",
        """Scenario: Kit ordered on signature
  Given a contract has been signed
  Then a kit order with the starter's sizes is raised to the supplier the same day""",
    ),
    Story(
        "ONB-08",
        "Won't (this phase)",
        "Automated reference scoring",
        "recruiter",
        "references read and scored automatically",
        "we save more time",
        """Scenario: Out of scope
  Given the risk of bias in automated judgements about people
  Then references stay human-reviewed in this phase""",
    ),
]


@dataclass(frozen=True)
class Risk:
    id: str
    risk: str
    likelihood: int  # 1-5
    impact: int  # 1-5
    mitigation: str
    owner: str

    @property
    def score(self) -> int:
        return self.likelihood * self.impact

    @property
    def rating(self) -> str:
        return "High" if self.score >= 12 else "Medium" if self.score >= 6 else "Low"


RISKS = [
    Risk(
        "R1",
        "Digital right-to-work used for documents IDVT can't cover (Home Office breach)",
        2,
        5,
        "Document routing rules tested with Compliance; quarterly audit sample",
        "Compliance",
    ),
    Risk(
        "R2",
        "HR administrators keep the old spreadsheet alongside the new system",
        4,
        3,
        "Retire the tracker at go-live; dashboard replaces the weekly chase list",
        "HR Ops lead",
    ),
    Risk(
        "R3",
        "Payroll integration slips past the January hiring peak",
        3,
        4,
        "Go live in October with a manual payroll export as fallback",
        "IT",
    ),
    Risk(
        "R4",
        "Candidates without smartphones excluded",
        2,
        3,
        "Branch kiosk and assisted route; measure completion by age band",
        "HR Ops lead",
    ),
    Risk(
        "R5",
        "Benefits counted but not banked (released HR hours not redeployed)",
        4,
        3,
        "Cash case excludes HR hours; agency HR temp budget removed in year 2",
        "Finance",
    ),
    Risk(
        "R6",
        "DBS turnaround, outside our control, stays the critical path",
        4,
        2,
        "Book starts against DBS forecast; consider DBS Update Service for transfers",
        "Compliance",
    ),
    Risk(
        "R7",
        "Supplier kit lead time doesn't improve when ordered earlier",
        3,
        2,
        "Site-held size stock for the five most common items",
        "Operations",
    ),
]
