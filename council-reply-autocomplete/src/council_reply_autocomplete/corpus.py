"""Synthetic replies from the contact centre of Ashby Fold Borough Council (fictional).

Advisers answer residents about bins, council tax, parking, repairs and so on. Real replies are a
mix of boilerplate (greetings, reference numbers, sign-offs) and case detail (dates, amounts,
addresses), which is exactly what makes autocomplete useful and speculative decoding effective:
the boilerplate is easy to guess, the detail is not. The generator is seeded and reproducible.
"""

from __future__ import annotations

import random
from dataclasses import dataclass

STREETS = [
    "Mill Lane",
    "Chandlers Yard",
    "Canal Street",
    "Station Road",
    "Wick Row",
    "Tallow Close",
    "Market Place",
    "Fold Road",
    "Beacon Avenue",
    "Hollins Terrace",
    "Kiln Street",
    "Weavers Walk",
    "Brook Side",
    "Chapel Hill",
    "Moss Bank",
    "Foundry Way",
    "Orchard Rise",
    "Vicarage Gardens",
]
WARDS = ["Ashby Central", "Fold Park", "Canal Basin", "Hollins", "Beacon", "Moss Side"]
DAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday"]
MONTHS = [
    "January",
    "February",
    "March",
    "April",
    "May",
    "June",
    "July",
    "August",
    "September",
    "October",
    "November",
    "December",
]
NAMES = [
    "Mrs Patel",
    "Mr Okafor",
    "Ms Hughes",
    "Mr Kowalski",
    "Mrs Ahmed",
    "Mr Byrne",
    "Ms Chen",
    "Mr Davies",
    "Mrs Roberts",
    "Ms O'Neill",
    "Mr Singh",
    "Mrs Evans",
    "Dr Mensah",
    "Ms Novak",
]
ADVISERS = ["Hannah", "Imran", "Gareth", "Zofia", "Callum", "Priya", "Tunde", "Megan"]
BINS = ["grey general waste", "blue recycling", "brown garden waste", "green food waste"]

GREETINGS = ["Dear {name},", "Dear {name},", "Hello {name},", "Good afternoon {name},"]
THANKS = [
    "Thank you for contacting Ashby Fold Borough Council.",
    "Thank you for getting in touch with us.",
    "Thank you for your email.",
    "Thank you for contacting the council about this.",
]
CLOSINGS = [
    "If you have any further questions, please reply to this email quoting your reference number.",
    "If you need anything else, please reply to this email and quote your reference number.",
    "Please quote your reference number if you contact us again about this.",
    "If you have any other questions, please do not hesitate to contact us.",
]
SIGNOFFS = [
    "Kind regards,\n{adviser}\nCustomer Services, Ashby Fold Borough Council",
    "Kind regards,\n{adviser}\nCustomer Services",
    "Yours sincerely,\n{adviser}\nCustomer Services, Ashby Fold Borough Council",
]


def _date(rng: random.Random) -> str:
    return f"{rng.choice(DAYS)} {rng.randint(1, 28)} {rng.choice(MONTHS)}"


def _money(rng: random.Random, low: int, high: int) -> str:
    return f"£{rng.randint(low, high)}.{rng.choice(['00', '50', '25', '75', '20', '40'])}"


def _ref(rng: random.Random, prefix: str) -> str:
    return f"{prefix}-{rng.randint(100000, 999999)}"


def _bins(rng: random.Random) -> list[str]:
    ref = _ref(rng, "WC")
    bin_ = rng.choice(BINS)
    street = rng.choice(STREETS)
    return [
        f"I am sorry to hear that your {bin_} bin was not collected from {street}.",
        rng.choice(
            [
                f"I have reported this to our waste team under reference {ref}.",
                f"I have logged a missed collection under reference {ref}.",
            ]
        ),
        rng.choice(
            [
                f"The crew will return to collect it by {_date(rng)}.",
                "The crew will return to collect it within two working days.",
                "Please leave the bin out and the crew will return within two working days.",
            ]
        ),
        rng.choice(
            [
                "Please make sure the bin is at the edge of your property by 7am on collection day.",
                "Please make sure the lid is closed and the bin is not overfilled.",
                "",
            ]
        ),
    ]


def _council_tax(rng: random.Random) -> list[str]:
    ref = _ref(rng, "CT")
    amount = _money(rng, 90, 260)
    return [
        f"I have looked at your council tax account, reference {ref}.",
        rng.choice(
            [
                f"Your next instalment of {amount} is due on {_date(rng)}.",
                f"There is an outstanding balance of {amount} on your account.",
                f"I have applied the single person discount and your new monthly instalment is {amount}.",
            ]
        ),
        rng.choice(
            [
                "You can pay online, by direct debit or by phone using our automated payment line.",
                "If you would like to set up a direct debit, you can do this online in a few minutes.",
                "If you are struggling to pay, please contact us as soon as possible so we can help.",
            ]
        ),
        rng.choice(["A revised bill will be sent to you by post within ten working days.", ""]),
    ]


def _parking(rng: random.Random) -> list[str]:
    ref = _ref(rng, "PP")
    return [
        f"I have processed your application for a resident parking permit for {rng.choice(STREETS)}.",
        f"Your permit reference is {ref} and it costs {_money(rng, 30, 95)} for twelve months.",
        rng.choice(
            [
                "The permit is digital, so you do not need to display anything in your vehicle.",
                "Your permit will be posted to you within five working days.",
            ]
        ),
        rng.choice(
            [
                f"It is valid from {_date(rng)} for the vehicle registered on your application.",
                "Please tell us if you change your vehicle so we can update the permit.",
            ]
        ),
    ]


def _repairs(rng: random.Random) -> list[str]:
    ref = _ref(rng, "HR")
    issue = rng.choice(
        [
            "a leaking tap",
            "a broken boiler",
            "damp in the bedroom",
            "a faulty extractor fan",
            "a broken window",
        ]
    )
    return [
        f"I have raised a repair for {issue} at your home on {rng.choice(STREETS)}, reference {ref}.",
        rng.choice(
            [
                "This has been classed as an urgent repair and an operative will attend within 24 hours.",
                f"This has been classed as a routine repair and an operative will visit on {_date(rng)}.",
                "Our repairs team will contact you within three working days to arrange an appointment.",
            ]
        ),
        rng.choice(
            [
                "Please make sure someone over 18 is at home to let the operative in.",
                "The operative will show their council identity card when they arrive.",
                "",
            ]
        ),
    ]


def _noise(rng: random.Random) -> list[str]:
    ref = _ref(rng, "NC")
    return [
        f"I am sorry to hear about the noise you have been experiencing on {rng.choice(STREETS)}.",
        f"I have passed your complaint to the environmental protection team under reference {ref}.",
        rng.choice(
            [
                "An officer will contact you within five working days.",
                "We will send you diary sheets so you can record when the noise happens.",
            ]
        ),
        rng.choice(
            [
                "If the noise is happening now, you can call our out of hours line on Friday and Saturday nights.",
                "",
            ]
        ),
    ]


def _potholes(rng: random.Random) -> list[str]:
    ref = _ref(rng, "HW")
    return [
        f"Thank you for reporting the pothole on {rng.choice(STREETS)} in {rng.choice(WARDS)} ward.",
        f"A highways inspector will assess it by {_date(rng)}, reference {ref}.",
        rng.choice(
            [
                "If it meets our intervention level, it will be repaired within 28 days.",
                "If it is dangerous, it will be made safe within 24 hours of the inspection.",
            ]
        ),
    ]


def _blue_badge(rng: random.Random) -> list[str]:
    ref = _ref(rng, "BB")
    return [
        f"I can confirm we have received your blue badge application, reference {ref}.",
        rng.choice(
            [
                "Applications are currently taking around six weeks to assess.",
                "We need a copy of your proof of address before we can continue.",
                f"Your application has been approved and the badge will be posted by {_date(rng)}.",
            ]
        ),
        rng.choice(
            ["The badge costs £10.00 and you will be asked to pay once it is approved.", ""]
        ),
    ]


def _schools(rng: random.Random) -> list[str]:
    ref = _ref(rng, "SA")
    school = rng.choice(
        [
            "Fold Park Primary",
            "Canal Basin Academy",
            "St Anne's Primary",
            "Hollins High School",
            "Beacon Junior School",
        ]
    )
    return [
        f"Thank you for your school admission application for {school}, reference {ref}.",
        rng.choice(
            [
                f"Offers will be sent by email on {_date(rng)}.",
                "Your child has been placed on the waiting list and we will contact you if a place becomes available.",
                "Your child has been offered a place and the school will contact you about a start date.",
            ]
        ),
        rng.choice(
            [
                "You have the right to appeal if you are not offered a place at your preferred school.",
                "",
            ]
        ),
    ]


def _planning(rng: random.Random) -> list[str]:
    ref = f"{rng.randint(22, 26)}/{rng.randint(1000, 9999)}/{rng.choice(['FUL', 'HOU', 'LBC'])}"
    return [
        f"The planning application you asked about, {ref}, is for land at {rng.choice(STREETS)}.",
        rng.choice(
            [
                f"The consultation period ends on {_date(rng)} and you can comment online until then.",
                "A decision is expected within eight weeks of the application being validated.",
                "The application was approved with conditions and the decision notice is available online.",
            ]
        ),
    ]


TOPICS = {
    "bins": _bins,
    "council_tax": _council_tax,
    "parking": _parking,
    "repairs": _repairs,
    "noise": _noise,
    "potholes": _potholes,
    "blue_badge": _blue_badge,
    "schools": _schools,
    "planning": _planning,
}


@dataclass(frozen=True)
class Reply:
    topic: str
    text: str


def make_reply(rng: random.Random, topic: str | None = None) -> Reply:
    topic = topic or rng.choice(list(TOPICS))
    body = [s for s in TOPICS[topic](rng) if s]
    parts = [
        rng.choice(GREETINGS).format(name=rng.choice(NAMES)),
        rng.choice(THANKS) + " " + " ".join(body),
        rng.choice(CLOSINGS),
        rng.choice(SIGNOFFS).format(adviser=rng.choice(ADVISERS)),
    ]
    return Reply(topic, "\n\n".join(parts))


def build_corpus(
    n_train: int = 6000, n_val: int = 500, n_test: int = 500, seed: int = 7
) -> dict[str, list[Reply]]:
    """Train, validation and test splits from independent random streams, with exact duplicates removed from test."""
    splits = {}
    for i, (name, n) in enumerate([("train", n_train), ("val", n_val), ("test", n_test)]):
        rng = random.Random(seed * 1000 + i)
        splits[name] = [make_reply(rng) for _ in range(n)]
    seen = {r.text for r in splits["train"]}
    splits["test"] = [r for r in splits["test"] if r.text not in seen]
    splits["val"] = [r for r in splits["val"] if r.text not in seen]
    return splits
