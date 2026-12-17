"""Eighteen months of invented history: three windows, about 790 manuscripts, eight
readers with different (hidden) leniencies, two editors' worth of decisions.

Everything is drawn from one seeded generator, so the demo, the tests and the recorded
contract all see the same press. Each manuscript has a hidden quality; each reader scores
it as quality + their leniency + noise, which is what calibration has to undo.
"""

from __future__ import annotations

import random
from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta

from pymongo.database import Database

from . import rubric
from .auth import digest
from .config import (
    DEMO_EDITOR_TOKEN,
    DEMO_READER_TOKEN,
    DEMO_SECOND_READER_TOKEN,
    DEMO_STATUS_TOKEN,
    DEMO_TODAY,
)
from .models import word_count
from .press import title_key

GENRES = ["Literary fiction", "Nature writing", "Short stories", "Memoir"]
GENRE_WEIGHTS = [0.46, 0.27, 0.15, 0.12]


@dataclass(frozen=True)
class SeedReader:
    id: str
    name: str
    leniency: float  # hidden truth, in points out of 20
    token: str | None


READERS = [
    SeedReader("r-tern", "Nell Achterberg", -0.4, DEMO_READER_TOKEN),
    SeedReader("r-skua", "Tobias Fenn", 0.3, DEMO_SECOND_READER_TOKEN),
    SeedReader("r-knot", "Priya Madgwick", -2.6, None),
    SeedReader("r-dunlin", "Owen Treharne", 2.4, None),
    SeedReader("r-avocet", "Hester Quayle", -1.3, None),
    SeedReader("r-curlew", "Sam Okonedo", 1.1, None),
    SeedReader("r-plover", "Ruth Bellamy", 0.0, None),
    SeedReader("r-godwit", "Felix Marram", 1.7, None),
]
EDITORS = [("e-jo", "Jo Penhaligon", DEMO_EDITOR_TOKEN)]

WINDOWS = [
    {
        "_id": "autumn-2026",
        "name": "Autumn 2026 window",
        "opens": "2026-09-01",
        "closes": "2026-09-30",
        "cap": 650,
        "genres": GENRES,
        "count": 612,
    },
    {
        "_id": "spring-2027",
        "name": "Spring 2027 window",
        "opens": "2027-03-01",
        "closes": "2027-03-31",
        "cap": 450,
        "genres": GENRES,
        "count": 176,
    },
    {
        "_id": "autumn-2027",
        "name": "Autumn 2027 window",
        "opens": "2027-09-01",
        "closes": "2027-09-30",
        "cap": 500,
        "genres": GENRES,
        "count": 0,
    },
]

OPENINGS = [
    (
        "The tide went out of the creek the way it always did, without asking, and took the "
        "light with it. Ma said the marsh kept two clocks: the one on the church, which told "
        "you when to be sorry, and the one in the mud, which told you when you could cross. "
        "I learned the second before I learned to read. By the summer I was nine I could walk "
        "the Fleet path to Havergate with my eyes shut, counting the sluice gates by the sound "
        "the water made going under them. That was the summer the surveyor came with his red "
        "and white poles and his good boots, and asked my father where the old sea wall had "
        "been before the flood. My father pointed at the kitchen floor. The man laughed, and "
        "then he saw that nobody else was laughing, and he wrote something down."
    ),
    (
        "Every October the brent geese arrive from Siberia on the same week, and every October "
        "I fail to see the first skein. I have tried. I have stood on the sea wall at Bradwell "
        "at dawn with a flask and a notebook and the conviction that this year would be "
        "different, and gone home at noon with cold feet and an empty page, only to hear from "
        "the woman at the post office that they came in at teatime, hundreds of them, talking "
        "the whole way. This book is about that kind of missing. It is about the estuary I "
        "grew up beside and only learned to look at when I came back to it at forty, divorced "
        "and short of money, and about the people who have spent their lives watching it "
        "properly: a wildfowler, a sluice keeper, a woman who has counted waders for fifty-one "
        "winters and has never once been late."
    ),
    (
        "Dennis Corder bought the last oyster smack in Tollesbury for eleven pounds and a "
        "promise, and spent the next thirty years regretting the promise. It was not a large "
        "promise. He had said, to a dying man in a ward in Colchester, that he would keep her "
        "sailing. He had not said how well. So she sailed, badly, every August, from the "
        "hard to the Nass and back, with Dennis at the tiller and whichever of his "
        "grandchildren could be bribed into the bow, and every August something fell off "
        "her. The year this story begins it was the bowsprit. The year it ends it was Dennis, "
        "though not in the way his family had been expecting, and not before he had told "
        "the youngest of them the truth about where the eleven pounds came from."
    ),
    (
        "My mother kept her mother's recipes in a biscuit tin with a picture of the Queen on "
        "the lid, and when she died I found that half of them were not recipes at all. They "
        "were tide tables, cut from the East Anglian Daily Times and annotated in pencil: "
        "a date, a height, and sometimes a single word. Cockles. Pip. Never again. I am a "
        "careful person. I teach chemistry to fifteen-year-olds and I like a method. So I "
        "did what I would tell them to do: I laid the cuttings out in order on my kitchen "
        "table and looked for the pattern. It took me a winter to find it, and another two "
        "years to understand that it was not about the sea at all."
    ),
    (
        "The night the power went, the whole island came to the chapel because the chapel "
        "had a generator and Mrs Absalom had a key. There were forty-three of us and two "
        "dogs. Somebody had brought a ham. The wind was doing the thing it does on Mersea "
        "in January, pushing at the windows like it has forgotten something inside, and the "
        "radio said the causeway would be under by ten and stay under till morning. That was "
        "when Colin Peck stood up by the font, cleared his throat, and said he had something "
        "he needed to tell everybody before the water came, in case he didn't get another "
        "chance. We all thought it would be about the money. It was not about the money."
    ),
    (
        "Samphire grows where nothing else will bother: on the bare grey mud between the "
        "creeks, where the tide covers it twice a day and the salt would kill a lettuce in "
        "an afternoon. It is green and jointed and looks like a cactus that has given up "
        "pretending. You pick it in July with a knife and a bucket, standing in mud to your "
        "shins, and you eat it the same evening with butter, and it tastes of the place you "
        "picked it so exactly that I have known grown men go quiet over a plate of it. This "
        "is a book about eating the marsh, and about the eleven people I spent a year with "
        "who still do: a forager, a fisherman, two sisters who make salt, a chef who was "
        "nearly ruined by it, and others."
    ),
]

TITLE_A = ["Salt", "Low", "Ebb", "Brent", "Reed", "Spring", "Neap", "Grey", "Wader", "Slack"]
TITLE_B = ["Water", "Year", "Country", "Hours", "Tide", "Light", "Houses", "Ground", "Wall"]
TITLE_C = [
    "Where the Godwits Go",
    "A Short History of Mud",
    "The Sluice Keeper's Daughter",
    "What the Marsh Kept",
    "Counting Knot",
    "The Last Smack",
    "Four Hours After High Water",
    "A Field Guide to Leaving",
    "The Causeway at Night",
    "Samphire",
    "Under the Sea Wall",
    "The Wildfowler's Almanac",
]
FIRST = [
    "Ann",
    "Bryony",
    "Callum",
    "Deepa",
    "Eli",
    "Freya",
    "Gareth",
    "Hana",
    "Isaac",
    "Jess",
    "Kofi",
    "Lena",
    "Marcus",
    "Nia",
    "Oisin",
    "Pippa",
    "Rhys",
    "Sana",
    "Tom",
    "Una",
]
LAST = [
    "Abbott",
    "Brennan",
    "Carver",
    "Doyle",
    "Esterhuizen",
    "Frost",
    "Gill",
    "Hollis",
    "Iqbal",
    "Jarvis",
    "Kemp",
    "Lowe",
    "Mistry",
    "Nolan",
    "Osei",
    "Pryor",
    "Quinlan",
]
KIND = {
    "Literary fiction": "A novel",
    "Nature writing": "A work of nature writing",
    "Short stories": "A collection of stories",
    "Memoir": "A memoir",
}
PITCH = (
    "{kind} of about {words:,} words. {hook} It will sit alongside books that care "
    "about place and about people on the edge of it."
)
HOOKS = [
    "A family on the Blackwater has to decide whether to let the sea back in.",
    "Twelve months on one Essex creek, through the eyes of the people who work it.",
    "A retired lifeboatman starts writing letters to the men he couldn't save.",
    "Linked stories about one street in Harwich over a hundred years.",
    "A teenager runs away to an island bird reserve and is found by the wrong person.",
    "How a marsh is made, unmade and argued over, told through its plants.",
    "Two sisters inherit a failing salt works and each other's secrets.",
    "A grief memoir that becomes, without meaning to, a book about curlews.",
]


def _at(day: date, hour: int = 9) -> datetime:
    return datetime.combine(day, time(hour, 0), tzinfo=UTC)


def _score(rng: random.Random, quality: float, leniency: float) -> dict[str, int]:
    """Four criteria from one hidden quality, the reader's leniency and per-criterion noise."""
    centre = 3.0 + 0.9 * quality + leniency / 4.0
    return {c: max(1, min(5, round(centre + rng.gauss(0, 0.55)))) for c in rubric.CRITERIA}


def _title(rng: random.Random) -> str:
    if rng.random() < 0.45:
        return rng.choice(TITLE_C)
    return f"The {rng.choice(TITLE_A)} {rng.choice(TITLE_B)}"


def seed(db: Database, *, today: date = DEMO_TODAY, rng_seed: int = 17) -> dict:
    rng = random.Random(rng_seed)
    for r in READERS:
        token = r.token or f"SALT-READ-{rng.randrange(10**8):08d}"
        db.readers.insert_one(
            {"_id": r.id, "name": r.name, "role": "reader", "token_hash": digest(token)}
        )
    for eid, name, token in EDITORS:
        db.readers.insert_one(
            {"_id": eid, "name": name, "role": "editor", "token_hash": digest(token)}
        )

    created = 0
    demo_ref = None
    for w in WINDOWS:
        count = w["count"]
        doc = {k: v for k, v in w.items() if k != "count"}
        doc.update({"received": count, "room": w["cap"] - count})
        db.windows.insert_one(doc)
        opens = date.fromisoformat(w["opens"])
        span = max(1, min((date.fromisoformat(w["closes"]) - opens).days, (today - opens).days))
        subs, authors = [], []
        for n in range(1, count + 1):
            ref = f"{w['_id'].upper().replace('-', '')[:6]}-{n:04d}"
            received = opens + timedelta(days=min(span, int(rng.random() ** 1.6 * span)))
            genre = rng.choices(GENRES, GENRE_WEIGHTS)[0]
            words = rng.randrange(52, 128) * 1000
            quality = rng.gauss(0, 1)
            title = _title(rng)
            opening = OPENINGS[n % len(OPENINGS)]
            sub = {
                "_id": ref,
                "window": w["_id"],
                "title": title,
                "genre": genre,
                "words": words,
                "pitch": PITCH.format(kind=KIND[genre], words=words, hook=rng.choice(HOOKS)),
                "opening": opening,
                "opening_words": word_count(opening),
                "status": "received",
                "priority": 1,
                "received_at": _at(received, 8 + n % 10),
                "reads": [],
                "read_by": [],
                "history": [{"status": "received", "at": _at(received, 8 + n % 10)}],
            }
            _history(rng, sub, quality, received, today, w["_id"])
            subs.append(sub)
            first, last = rng.choice(FIRST), rng.choice(LAST)
            authors.append(
                {
                    "_id": ref,
                    "window": w["_id"],
                    "name": f"{first} {last}",
                    "email": f"{first}.{last}.{n}@example.com".lower(),
                    "title_key": title_key(title),
                    "token_hash": digest(f"SEED-{rng.randrange(10**9)}"),
                }
            )
            if demo_ref is None and sub["status"] == "full_requested":
                demo_ref = ref
                authors[-1]["token_hash"] = digest(DEMO_STATUS_TOKEN)
            created += 1
        if subs:
            db.submissions.insert_many(subs)
            db.authors.insert_many(authors)
    return {"submissions": created, "demo_ref": demo_ref}


def _history(
    rng: random.Random, sub: dict, quality: float, received: date, today: date, window: str
) -> None:
    """Plays a manuscript forward from its arrival to `today`: reads, a tiebreak if the
    first two disagree, and for the older window an editor's decision."""
    age = (today - received).days
    if window == "spring-2027":
        reads_wanted = 0 if age < 3 else rng.choices([0, 1, 2], [0.45, 0.35, 0.2])[0]
    else:
        reads_wanted = 2
    readers = rng.sample(READERS, 3)
    day = received
    for i in range(reads_wanted):
        day = day + timedelta(days=rng.randrange(2, 9 if window == "spring-2027" else 25))
        if day >= today:
            break
        _add_read(rng, sub, readers[i], quality, day)
    totals = [r["total"] for r in sub["reads"]]
    if len(totals) == 2 and abs(totals[0] - totals[1]) >= 5:
        day = day + timedelta(days=rng.randrange(2, 12))
        if window == "spring-2027" or day >= today:
            _move(sub, "tiebreak", day if day < today else today - timedelta(days=1))
            sub["priority"] = 0
            return
        _add_read(rng, sub, readers[2], quality, day)
    if len(sub["reads"]) >= 2:
        totals = [r["total"] for r in sub["reads"]]
        consensus = sorted(totals)[1] if len(totals) == 3 else sum(totals) / 2
        sub["consensus"] = consensus
        sub["recommended"] = consensus >= 14
        _move(sub, "editor", day)
        if window != "autumn-2026":
            return
        decided = day + timedelta(days=rng.randrange(5, 60))
        # A backlog the editor hasn't reached: the strongest wait longest, as they get read in full.
        if decided >= today or (quality > 1.0 and rng.random() < 0.25):
            return
        if quality > 1.55:
            _move(sub, "full_requested", decided)
        else:
            _move(sub, "declined", decided)


def _add_read(rng: random.Random, sub: dict, reader: SeedReader, quality: float, day: date) -> None:
    scores = _score(rng, quality, reader.leniency)
    sub["reads"].append(
        {
            "reader": reader.id,
            "scores": scores,
            "total": rubric.total(scores),
            "note": "",
            "at": _at(day, 14),
        }
    )
    sub["read_by"].append(reader.id)
    if len(sub["reads"]) == 1:
        _move(sub, "reading", day)


def _move(sub: dict, status: str, day: date) -> None:
    sub["status"] = status
    sub["history"].append({"status": status, "at": _at(day, 16)})
