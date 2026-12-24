"""Stakeholders, RACI, KPIs, backlog and risks, as data the tests can check."""

from __future__ import annotations

from dataclasses import dataclass

from .config import REASON

ROLES = (
    "Customer Ops Director",
    "Billing Product Owner",
    "Contact Centre Manager",
    "Data Lead",
    "Finance Partner",
    "Compliance Lead",
)


@dataclass(frozen=True)
class Stakeholder:
    name: str
    interest: str
    influence: str  # high or low
    concern: str
    approach: str


STAKEHOLDERS = (
    Stakeholder(
        "Customer Ops Director",
        "high",
        "high",
        "Has already promised the board a chatbot",
        "One-to-one before the paper goes out. Show the chatbot on the same basis as the rest",
    ),
    Stakeholder(
        "Billing Product Owner",
        "high",
        "high",
        "The work lands on their team, during a price-change quarter",
        "Agree the order of the four fixes together",
    ),
    Stakeholder(
        "Contact Centre Manager",
        "high",
        "high",
        "Losing advisers, and service while numbers fall",
        "Written promise: posts go as people leave, not before",
    ),
    Stakeholder(
        "Advisers and their union reps",
        "high",
        "low",
        "Whether this is a job cut",
        "Brief them the same day as the board. Ask for the ten calls they'd most like to stop",
    ),
    Stakeholder(
        "Finance Partner",
        "low",
        "high",
        "Savings that never reach the ledger",
        "Share the model. Agree how a released post is counted",
    ),
    Stakeholder(
        "Compliance Lead",
        "low",
        "high",
        "Billing accuracy and customers who need extra help",
        "Review the bill wording and the reading prompts before they go live",
    ),
    Stakeholder(
        "Customers",
        "high",
        "low",
        "Being estimated, ignored or passed round",
        "Test the new bill with 12 customers, four of them in debt",
    ),
)

# R does it, A answers for it, C is asked, I is told
RACI: dict[str, tuple[str, ...]] = {
    "Approve the funding": ("A", "C", "C", "I", "R", "I"),
    "Agree cause codes and how repeats are counted": ("I", "C", "R", "A", "C", "I"),
    "Ask for a reading before estimating": ("I", "A", "C", "R", "I", "C"),
    "Refund credit automatically": ("I", "A", "C", "R", "C", "C"),
    "Rewrite the bill": ("I", "A", "C", "I", "I", "R"),
    "Spot silent smart meters": ("I", "A", "C", "R", "I", "I"),
    "Run the longer ownership trial": ("I", "I", "A", "R", "I", "I"),
    "Release posts as people leave": ("A", "I", "R", "I", "C", "I"),
    "Report benefits each month": ("I", "I", "C", "R", "A", "I"),
}


@dataclass(frozen=True)
class Kpi:
    name: str
    definition: str
    owner: str
    target: str


KPIS = (
    Kpi(
        "Failure demand share",
        "Contacts that are a repeat, or whose cause is a failure code, divided by contacts with a known cause",
        "Billing Product Owner",
        "Below 62% by month 18",
    ),
    Kpi(
        "Settled first time",
        "First contacts with no linked contact within the repeat window. Never the adviser's own tick",
        "Contact Centre Manager",
        "Reported from month 1, no target until the trial ends",
    ),
    Kpi(
        "Estimated-bill contacts",
        "Problems per 1,000 customers a month with that cause",
        "Billing Product Owner",
        "Down 35% by month 18",
    ),
    Kpi(
        "Answered in 30 seconds",
        "Calls answered within 30 seconds, divided by all calls offered, including those that hang up",
        "Contact Centre Manager",
        "80%, every month",
    ),
    Kpi(
        "Posts released",
        "Adviser posts vacated and not refilled because of this work, agreed by Finance",
        "Finance Partner",
        "3 by month 12, 7 by month 24",
    ),
)


@dataclass(frozen=True)
class Story:
    id: str
    title: str
    priority: str  # Must, Should, Could, Won't
    role: str
    want: str
    benefit: str
    causes: tuple[str, ...]  # the demand it removes, or empty for enabling work
    criteria: tuple[tuple[str, str, str], ...]  # given, when, then


BACKLOG = (
    Story(
        "FD-01",
        "One list of cause codes",
        "Must",
        "contact centre manager",
        "advisers to choose from eleven causes, with no 'general enquiry'",
        "we can see what to fix",
        (),
        (
            (
                "a contact is ending",
                "the adviser closes it",
                "one of the eleven causes must be chosen",
            ),
            (
                "the customer came back about the same thing",
                "the adviser opens the contact",
                "the earlier cause is suggested first",
            ),
        ),
    ),
    Story(
        "FD-02",
        "Repeat contacts counted properly",
        "Must",
        "data lead",
        "repeats worked out from what customers do",
        "nobody relies on a tick box",
        (),
        (
            (
                "a customer contacts us twice inside the repeat window about the same family of causes",
                "the nightly job runs",
                "the second contact is linked to the first",
            ),
            (
                "a contact has no customer number",
                "the nightly job runs",
                "it is counted as unlinked, not as settled",
            ),
        ),
    ),
    Story(
        "FD-03",
        "Ask before estimating",
        "Must",
        "customer without a smart meter",
        "a message three days before my bill asking for a reading",
        "my bill is right",
        ("bill_estimated", "bill_high"),
        (
            (
                "no reading in the last 25 days and a bill due in three days",
                "the daily job runs",
                "the customer gets one message with a link that needs no password",
            ),
            (
                "a reading arrives before the bill is made",
                "the bill is made",
                "it uses that reading and doesn't say 'estimated'",
            ),
            (
                "the reading is more than twice the usual amount",
                "it is sent",
                "the customer is asked to check it before it is used",
            ),
        ),
    ),
    Story(
        "FD-04",
        "Refund credit without being asked",
        "Must",
        "customer who has left or overpaid",
        "my credit back within 14 days",
        "I don't have to chase it",
        ("refund_late",),
        (
            (
                "a final bill shows a credit and we hold bank details",
                "ten days have passed",
                "the refund is sent and the customer is told the date",
            ),
            (
                "we hold no bank details",
                "the final bill is made",
                "it says exactly how to claim the credit",
            ),
            ("the credit is over £1,500", "the refund is due", "a person approves it the same day"),
        ),
    ),
    Story(
        "FD-05",
        "A first page that answers the question",
        "Must",
        "customer opening a bill",
        "to see what I owe, why it changed and what to do",
        "I don't need to ring",
        ("bill_unclear", "bill_high"),
        (
            (
                "a bill is at least 20% higher than the last one",
                "it is made",
                "page one says how much is price, how much is use, and how much is a longer period",
            ),
            (
                "twelve customers test the page",
                "they're asked what they owe and why it changed",
                "at least ten answer both correctly",
            ),
        ),
    ),
    Story(
        "FD-06",
        "Notice silent smart meters first",
        "Should",
        "customer with a smart meter",
        "to be told when my meter stops sending readings, and what happens next",
        "I don't find out from an estimated bill",
        ("smart_fault", "bill_estimated"),
        (
            (
                "a meter has sent nothing for five days",
                "the daily check runs",
                "it is reset remotely, and the customer hears only if that fails",
            ),
            (
                "the reset fails",
                "the next working day starts",
                "the customer is offered a visit with a date",
            ),
        ),
    ),
    Story(
        "FD-07",
        "Explain Direct Debit changes",
        "Should",
        "customer paying by Direct Debit",
        "the sum behind a new amount",
        "I trust it",
        ("payment_wrong", "bill_high"),
        (
            (
                "a Direct Debit will change by more than 10%",
                "the notice is sent",
                "it shows the yearly cost, the balance and the sum",
            ),
        ),
    ),
    Story(
        "FD-08",
        "A longer trial of case ownership",
        "Should",
        "customer operations director",
        "a six-month trial with ordinary teams, measuring time and repeats",
        "we decide on evidence that will last",
        (),
        (
            (
                "twelve teams chosen at random",
                "the trial starts",
                "the measures and the stopping rule are already written down",
            ),
            (
                "the trial ends",
                "the results are reported",
                "repeats, handling time and posts are shown together",
            ),
        ),
    ),
    Story(
        "FD-09",
        "Benefits report",
        "Must",
        "finance partner",
        "released posts and contacts by cause every month",
        "savings reach the ledger",
        (),
        (
            (
                "a post is left empty because of this work",
                "the month closes",
                "it appears in the report with the leaving date",
            ),
            (
                "contacts fall but no posts are released",
                "the month closes",
                "the report says no money has been saved yet",
            ),
        ),
    ),
    Story(
        "FD-10",
        "Give a reading by text",
        "Could",
        "customer without a smart meter",
        "to text my reading",
        "it takes ten seconds",
        ("give_reading",),
        (
            (
                "a text holds a number of the right length",
                "it arrives",
                "the reading is accepted and confirmed",
            ),
        ),
    ),
    Story(
        "FD-11",
        "Chatbot",
        "Won't",
        "customer with a simple question",
        "an instant answer",
        "I don't wait",
        ("give_reading", "tariff"),
        (
            (
                "the causes have been fixed and simple questions still exceed 20% of contacts",
                "next year's plan is made",
                "the case is run again",
            ),
        ),
    ),
)


@dataclass(frozen=True)
class Risk:
    text: str
    likelihood: int  # 1 to 5
    impact: int
    response: str
    owner: str

    @property
    def score(self) -> int:
        return self.likelihood * self.impact


RISKS = (
    Risk(
        "Contacts fall but posts are refilled anyway, so nothing is saved",
        4,
        4,
        "Finance signs off each vacancy. The monthly report shows posts, not just contacts",
        "Finance Partner",
    ),
    Risk(
        "A price rise pushes up bill contacts and hides the effect",
        4,
        3,
        "Measure contacts per 1,000 bills by cause, against customers not yet switched over",
        "Data Lead",
    ),
    Risk(
        "Billing changes slip behind regulatory work",
        3,
        4,
        "Deliver in four separate parts. Refunds first, as they depend on nothing else",
        "Billing Product Owner",
    ),
    Risk(
        "Reading prompts reach people who can't get to their meter",
        3,
        3,
        "Leave out customers on the Priority Services Register and offer a visit instead",
        "Compliance Lead",
    ),
    Risk(
        "Service falls while numbers come down",
        2,
        4,
        "No post goes while calls answered in 30 seconds is under 80%",
        "Contact Centre Manager",
    ),
    Risk(
        "Linked repeats include coincidences",
        5,
        2,
        "Known and measured: about one in five. Trends matter more than the level",
        "Data Lead",
    ),
    Risk(
        "Automatic refunds go to the wrong account",
        1,
        5,
        "Only to the account the Direct Debit came from. A person approves large ones",
        "Compliance Lead",
    ),
)


def check() -> None:
    """Raises if an artefact breaks its own rules."""
    for activity, letters in RACI.items():
        if len(letters) != len(ROLES):
            raise ValueError(f"{activity}: one letter per role")
        if letters.count("A") != 1 or "R" not in letters:
            raise ValueError(f"{activity}: needs exactly one A and at least one R")
    for story in BACKLOG:
        if not story.criteria or any(cause not in REASON for cause in story.causes):
            raise ValueError(f"{story.id}: needs criteria and known causes")
