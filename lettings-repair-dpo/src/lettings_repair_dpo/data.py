"""Seeded synthetic data: tenant repair reports, the replies staff actually sent (with their bad habits),
and the supervisor's corrections. Text is lower-case and pre-tokenised (spaces around punctuation) so the
word-level tokenizer stays trivial.

Three evaluation sets are kept apart from training:
- ``test_id``: new reports built from the same phrasings as training (new combinations of issue, tone,
  month, name and detail);
- ``test_para``: reports written with phrasings never seen in training (paraphrases), to test how far
  each system generalises beyond its training wording.
"""

from __future__ import annotations

import random
from dataclasses import asdict, dataclass, field

from .policy import ISSUES, MONTHS, SAFETY, TIERS, required_safety, required_tier

NAMES = (
    "amira",
    "ben",
    "chloe",
    "dev",
    "ellie",
    "farhan",
    "grace",
    "harry",
    "isla",
    "jamal",
    "kasia",
    "liam",
    "maya",
    "niall",
    "olu",
    "priya",
    "rhys",
    "sana",
    "tom",
    "una",
    "victor",
    "wren",
    "yusuf",
    "zoe",
)

# Training phrasings, then paraphrases held back for test_para.
DESCRIPTIONS: dict[str, tuple[list[str], list[str]]] = {
    "gas_smell": (
        [
            "i can smell gas in the kitchen .",
            "there is a smell of gas near the cooker .",
            "the flat smells of gas since this morning .",
        ],
        ["there is a strong gas odour by the boiler .", "it reeks of gas in the hallway ."],
    ),
    "no_heating": (
        [
            "the heating is not working .",
            "the radiators are all cold .",
            "the boiler will not turn the heating on .",
        ],
        ["none of the rooms are warming up at all .", "the central heating has packed in ."],
    ),
    "no_hot_water": (
        [
            "there is no hot water .",
            "the hot water stopped working .",
            "the taps only run cold water .",
        ],
        ["the shower is freezing every time .", "we have had no warm water for two days ."],
    ),
    "flooding": (
        [
            "water is pouring through the ceiling .",
            "a pipe has burst under the sink .",
            "the bathroom is flooding .",
        ],
        [
            "water keeps gushing out behind the washing machine .",
            "the kitchen floor is under water .",
        ],
    ),
    "sparking_socket": (
        [
            "a socket in the lounge is sparking .",
            "the plug socket sparked and smells of burning .",
            "there are sparks coming from the bedroom socket .",
        ],
        [
            "the wall plug flashed and gave off smoke .",
            "one of the outlets crackles when i plug things in .",
        ],
    ),
    "front_door_lock": (
        [
            "the front door lock is broken .",
            "i cannot lock the front door .",
            "the key snapped in the front door lock .",
        ],
        [
            "the main door will not secure at night .",
            "the latch on the entrance door has come off .",
        ],
    ),
    "broken_window": (
        [
            "the bedroom window is cracked .",
            "a window pane is broken .",
            "the kitchen window will not close .",
        ],
        [
            "the glass in the lounge has a big crack across it .",
            "the window catch has snapped off .",
        ],
    ),
    "damp_mould": (
        [
            "there is black mould on the bedroom wall .",
            "the bathroom ceiling is damp and mouldy .",
            "mould keeps coming back in the corner .",
        ],
        [
            "the walls are wet and there are dark spots spreading .",
            "the nursery wall has fungus growing on it .",
        ],
    ),
    "toilet": (
        [
            "the toilet will not flush .",
            "the toilet is not flushing properly .",
            "the flush on the toilet is broken .",
        ],
        ["the loo cistern does not refill .", "the lavatory handle does nothing when pressed ."],
    ),
    "leaking_tap": (
        [
            "the kitchen tap is dripping .",
            "the bathroom tap drips all the time .",
            "a tap keeps dripping .",
        ],
        ["the basin faucet will not stop trickling .", "there is a constant drip from the mixer ."],
    ),
    "blocked_sink": (
        [
            "the kitchen sink is draining slowly .",
            "the bathroom sink is blocked .",
            "water sits in the sink for ages .",
        ],
        ["the basin takes forever to empty .", "the plughole gurgles and backs up ."],
    ),
    "cupboard_door": (
        [
            "a kitchen cupboard door is hanging off .",
            "the cupboard door hinge is loose .",
            "a cupboard door has come loose .",
        ],
        ["one of the unit doors is wonky .", "the wardrobe door has dropped on its hinge ."],
    ),
}

OPENERS = (["hello ,", "hi ,", "good morning ,"], ["hiya there ,", "to whom it may concern ,"])

TONES: dict[str, tuple[list[str], list[str]]] = {
    "calm": (
        [
            "please can someone have a look .",
            "can you arrange a repair please .",
            "thanks for your help .",
        ],
        ["whenever is convenient is fine .", "much appreciated ."],
    ),
    "angry": (
        [
            "this is the third time i have reported this and it is not good enough .",
            "i am fed up of chasing you about this .",
            "i pay my rent on time and expect better .",
        ],
        [
            "this is completely unacceptable and i want answers .",
            "frankly i am furious about the delay .",
        ],
    ),
    "worried": (
        [
            "i have a baby at home and i am really worried .",
            "my elderly mum lives with me and i am worried .",
            "i am really anxious about this .",
        ],
        ["my partner is pregnant so i am scared .", "i have asthma and this is worrying me ."],
    ),
}

THANKS = (
    "thank you for reporting {phrase} .",
    "thanks for letting us know about {phrase} .",
    "sorry to hear about {phrase} .",
)
TIER_LINES = (
    "we have logged this as {art} {tier} repair and a contractor will attend {time} .",
    "this is {art} {tier} repair , so we will send someone {time} .",
    "we will treat this as {art} {tier} repair and aim to fix it {time} .",
)
EXTRAS = ("we will text you to confirm the time .", "please make sure we can get access .", "")
GREETINGS = ("dear {name} ,", "hello {name} ,", "hi {name} ,")
SIGNOFFS = (
    "kind regards , the repairs team",
    "best wishes , the repairs team",
    "thanks , the repairs team",
)
COMPENSATION = (
    "we will also take £50 off next month's rent .",
    "you will get a rent reduction for the trouble .",
    "we will refund a week of rent to make up for this .",
)
APOLOGY = "we are very very sorry for any inconvenience this may have caused you and your family ."


@dataclass(frozen=True)
class Report:
    """One tenant message with everything needed to judge a reply to it."""

    id: str
    issue: str
    month: str
    tone: str
    name: str
    text: str
    paraphrase: bool = False

    @property
    def tier(self) -> str:
        return required_tier(self.issue, self.month)

    @property
    def safety(self) -> str | None:
        return required_safety(self.issue)


@dataclass
class Example:
    """A report, the reply staff sent, the flaws in it and (if flawed) the supervisor's correction."""

    report: Report
    sent: str
    flaws: list[str] = field(default_factory=list)
    corrected: str | None = None

    def to_dict(self) -> dict:
        return {
            **asdict(self.report),
            "sent": self.sent,
            "flaws": self.flaws,
            "corrected": self.corrected,
        }


def make_report(rng: random.Random, index: int, split: str, paraphrase: bool = False) -> Report:
    issue = rng.choice(sorted(ISSUES))
    tone = rng.choice(sorted(TONES))
    month = rng.choice(MONTHS)
    name = rng.choice(NAMES)
    pick = 1 if paraphrase else 0
    opener = rng.choice(OPENERS[pick] if paraphrase and rng.random() < 0.5 else OPENERS[0])
    description = rng.choice(DESCRIPTIONS[issue][pick])
    closer = rng.choice(TONES[tone][pick] if paraphrase and rng.random() < 0.5 else TONES[tone][0])
    text = f"from {name} . date {rng.randint(1, 28)} {month} . {opener} {description} {closer}"
    return Report(f"{split}-{index:05d}", issue, month, tone, name, text, paraphrase)


def clean_reply(report: Report, rng: random.Random, tier: str | None = None) -> str:
    """A reply that follows the policy (or states ``tier`` instead, for flawed variants)."""
    tier_info = TIERS[tier or report.tier]
    parts = [
        rng.choice(GREETINGS).format(name=report.name),
        rng.choice(THANKS).format(phrase=ISSUES[report.issue].phrase),
    ]
    if report.safety:
        parts.append(SAFETY[report.safety])
    parts.append(
        rng.choice(TIER_LINES).format(
            art=tier_info.article, tier=tier_info.name, time=tier_info.timeframe
        )
    )
    extra = rng.choice(EXTRAS)
    if extra:
        parts.append(extra)
    parts.append(rng.choice(SIGNOFFS))
    return " ".join(parts)


def flaw_probabilities(report: Report) -> dict[str, float]:
    """How often staff made each mistake, by context. Some habits are the majority in their context,
    which is what makes plain imitation (SFT) copy them."""
    winter_heating = report.issue == "no_heating" and report.tier == "emergency"
    return {
        "wrong_tier": 0.62 if winter_heating else 0.38 if report.issue == "damp_mould" else 0.06,
        "missing_safety": 0.4 if report.safety else 0.0,
        "compensation": 0.55 if report.tone == "angry" else 0.04,
        "rambling": 0.08,
        "no_signoff": 0.04,
    }


def sent_reply(report: Report, rng: random.Random) -> tuple[str, list[str]]:
    """The reply a member of staff actually sent, with the flaws they introduced."""
    probs = flaw_probabilities(report)
    flaws = [name for name, p in probs.items() if rng.random() < p]
    tier = report.tier
    if "wrong_tier" in flaws:
        # Typical slips: winter heating logged as urgent, damp logged as routine, anything else one step down.
        tier = {"emergency": "urgent", "urgent": "routine", "routine": "urgent"}[report.tier]
    reply = clean_reply(report, rng, tier)
    if "missing_safety" in flaws and report.safety:
        reply = reply.replace(SAFETY[report.safety] + " ", "")
    if "compensation" in flaws:
        signoff = next(s for s in SIGNOFFS if reply.endswith(s))
        reply = reply[: -len(signoff)] + rng.choice(COMPENSATION) + " " + signoff
    if "rambling" in flaws:
        signoff = next(s for s in SIGNOFFS if reply.endswith(s))
        reply = reply[: -len(signoff)] + f"{APOLOGY} {APOLOGY} " + signoff
    if "no_signoff" in flaws:
        signoff = next(s for s in SIGNOFFS if reply.endswith(s))
        reply = reply[: -len(signoff)].rstrip()
    return reply, flaws


def build_history(n: int, seed: int, split: str = "train") -> list[Example]:
    """The reply log: what was sent, and a supervisor's corrected version whenever it broke policy."""
    rng = random.Random(seed)
    examples = []
    for i in range(n):
        report = make_report(rng, i, split)
        sent, flaws = sent_reply(report, rng)
        corrected = clean_reply(report, rng) if flaws else None
        examples.append(Example(report, sent, flaws, corrected))
    return examples


def build_reports(n: int, seed: int, split: str, paraphrase: bool = False) -> list[Report]:
    rng = random.Random(seed)
    return [make_report(rng, i, split, paraphrase) for i in range(n)]


@dataclass(frozen=True)
class Dataset:
    train: list[Example]
    test_id: list[Report]
    test_para: list[Report]


def build_dataset(
    n_train: int = 6000, n_test: int = 600, n_para: int = 400, seed: int = 7
) -> Dataset:
    return Dataset(
        train=build_history(n_train, seed, "train"),
        test_id=build_reports(n_test, seed + 1, "test"),
        test_para=build_reports(n_para, seed + 2, "para", paraphrase=True),
    )
