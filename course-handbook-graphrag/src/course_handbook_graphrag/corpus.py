"""A synthetic course handbook for Northfold University (fictional), with ground truth.

The generator builds a small world first (departments, staff, modules with prerequisite chains,
programmes, assessment regulations) and then writes it out as handbook passages in deliberately
varied prose: the same fact is phrased several ways, prerequisites are sometimes named by code and
sometimes only by title, and staff are named in full in one place and by surname elsewhere. The
world is the answer key; the passages are all a retriever ever sees.
"""

from __future__ import annotations

import random
from dataclasses import dataclass, field

DEPARTMENTS = [
    ("CMP", "Computing", "Brackley Building"),
    ("MTH", "Mathematics", "Ashworth Building"),
    ("PHY", "Physics", "Kelsall Laboratories"),
    ("ECN", "Economics", "Marlow House"),
    ("HIS", "History", "Old Library"),
    ("LAW", "Law", "Chancery Court"),
    ("PSY", "Psychology", "Harrow Wing"),
    ("ENG", "Engineering", "Foundry Building"),
]

FIRST = [
    "Aisha",
    "Tom",
    "Priya",
    "Gareth",
    "Mei",
    "Oluwaseun",
    "Hannah",
    "Rhys",
    "Fatima",
    "Callum",
    "Ines",
    "Dev",
    "Siobhan",
    "Marek",
    "Leila",
    "Owen",
    "Chiara",
    "Kwame",
    "Ruth",
    "Arjun",
    "Niamh",
    "Joel",
    "Zara",
    "Ewan",
    "Sana",
    "Felix",
    "Imogen",
    "Tariq",
    "Beth",
    "Luca",
    "Anya",
    "Hamish",
    "Yusuf",
    "Freya",
    "Dominic",
    "Nadia",
]
LAST = [
    "Rahman",
    "Whitlock",
    "Natarajan",
    "Pryce",
    "Okafor",
    "Lindqvist",
    "Ashdown",
    "Mensah",
    "Kowalski",
    "Byrne",
    "Hollis",
    "Chaudhry",
    "Garside",
    "Fenwick",
    "Adeyemi",
    "Thornber",
    "Moreau",
    "Haddad",
    "Iqbal",
    "Sutcliffe",
    "Castellanos",
    "Ferris",
    "Dunmore",
    "Abernethy",
    "Varga",
    "Pennock",
    "Oyelaran",
    "Marchetti",
    "Kettle",
    "Rowntree",
    "Szabo",
    "Hargreaves",
    "Ellwood",
    "Quayle",
    "Bhatt",
    "Lowther",
]

TOPICS = {
    "CMP": [
        "Programming Fundamentals",
        "Discrete Structures",
        "Data Structures",
        "Algorithms",
        "Databases",
        "Operating Systems",
        "Computer Networks",
        "Software Engineering",
        "Machine Learning",
        "Compilers",
        "Distributed Systems",
        "Computer Security",
        "Human-Computer Interaction",
        "Deep Learning",
        "Cloud Computing",
    ],
    "MTH": [
        "Calculus",
        "Linear Algebra",
        "Probability",
        "Real Analysis",
        "Statistics",
        "Differential Equations",
        "Numerical Methods",
        "Abstract Algebra",
        "Complex Analysis",
        "Optimisation",
        "Stochastic Processes",
        "Topology",
        "Graph Theory",
        "Bayesian Inference",
        "Measure Theory",
    ],
    "PHY": [
        "Mechanics",
        "Waves and Optics",
        "Electromagnetism",
        "Thermodynamics",
        "Quantum Mechanics",
        "Solid State Physics",
        "Astrophysics",
        "Nuclear Physics",
        "Statistical Physics",
        "Particle Physics",
        "Condensed Matter",
        "Computational Physics",
        "Relativity",
        "Plasma Physics",
        "Photonics",
    ],
    "ECN": [
        "Microeconomics",
        "Macroeconomics",
        "Econometrics",
        "Game Theory",
        "Public Economics",
        "Labour Economics",
        "International Trade",
        "Development Economics",
        "Behavioural Economics",
        "Financial Economics",
        "Industrial Organisation",
        "Environmental Economics",
        "Monetary Economics",
        "Health Economics",
        "Economic History",
    ],
    "HIS": [
        "Medieval Britain",
        "Early Modern Europe",
        "The Industrial Revolution",
        "Empire and Decolonisation",
        "Modern Britain",
        "The Cold War",
        "Global History",
        "Public History",
        "Oral History",
        "Historical Methods",
        "Urban History",
        "Gender History",
        "Atlantic Slavery",
        "The Reformation",
        "Victorian Society",
    ],
    "LAW": [
        "Legal Method",
        "Contract Law",
        "Criminal Law",
        "Tort Law",
        "Public Law",
        "Land Law",
        "Equity and Trusts",
        "EU Law",
        "Company Law",
        "Evidence",
        "Family Law",
        "Employment Law",
        "Human Rights Law",
        "Jurisprudence",
        "Commercial Law",
    ],
    "PSY": [
        "Introduction to Psychology",
        "Research Methods",
        "Cognitive Psychology",
        "Developmental Psychology",
        "Social Psychology",
        "Biological Psychology",
        "Psychological Statistics",
        "Clinical Psychology",
        "Neuropsychology",
        "Personality",
        "Health Psychology",
        "Forensic Psychology",
        "Perception",
        "Language and Thought",
        "Occupational Psychology",
    ],
    "ENG": [
        "Engineering Mathematics",
        "Statics",
        "Materials",
        "Fluid Mechanics",
        "Circuit Analysis",
        "Control Systems",
        "Thermofluids",
        "Structural Analysis",
        "Signals and Systems",
        "Engineering Design",
        "Robotics",
        "Power Systems",
        "Manufacturing",
        "Embedded Systems",
        "Renewable Energy Systems",
    ],
}

LEVEL_OF = [4, 4, 4, 5, 5, 5, 5, 6, 6, 6, 6, 6, 7, 7, 7]
SEMESTERS = ["Autumn", "Spring", "Year-long"]
CREDITS = [10, 15, 20, 20, 20, 30, 40]
ROOMS = "ABCDEFG"

# The rules every question about pass marks depends on.
PASS_MARK = {4: 40, 5: 40, 6: 40, 7: 50}
LEVEL_NAMES = {
    4: "Level 4 (first year)",
    5: "Level 5 (second year)",
    6: "Level 6 (final year)",
    7: "Level 7 (taught postgraduate)",
}


@dataclass(frozen=True)
class Person:
    pid: str
    title: str
    first: str
    last: str
    role: str
    dept: str
    office: str

    @property
    def name(self) -> str:
        return f"{self.title} {self.first} {self.last}"


@dataclass(frozen=True)
class Department:
    code: str
    name: str
    building: str
    head: str  # pid


@dataclass(frozen=True)
class Module:
    code: str
    title: str
    dept: str
    level: int
    credits: int
    semester: str
    convenor: str  # pid
    exam_weight: int
    prereqs: tuple[str, ...]


@dataclass(frozen=True)
class Programme:
    pid: str
    name: str
    dept: str
    director: str  # pid
    compulsory: tuple[str, ...]


@dataclass(frozen=True)
class Passage:
    pid: str
    kind: str  # module | person | department | programme | regulation
    entity: str
    heading: str
    text: str


@dataclass
class World:
    seed: int
    people: dict[str, Person] = field(default_factory=dict)
    departments: dict[str, Department] = field(default_factory=dict)
    modules: dict[str, Module] = field(default_factory=dict)
    programmes: dict[str, Programme] = field(default_factory=dict)
    passages: list[Passage] = field(default_factory=list)

    def person_by_name(self, name: str) -> Person | None:
        return next((p for p in self.people.values() if p.name == name), None)

    def passage(self, pid: str) -> Passage:
        return next(p for p in self.passages if p.pid == pid)


def build_world(seed: int = 2026) -> World:
    rng = random.Random(seed)
    world = World(seed=seed)
    names = [(f, la) for f in FIRST for la in LAST]
    rng.shuffle(names)
    used: set[str] = set()

    def new_person(dept: str, role: str) -> Person:
        while True:
            first, last = names.pop()
            if last not in used:  # surnames unique, so "Dr Okafor" is unambiguous
                used.add(last)
                break
        title = (
            rng.choice(["Dr", "Dr", "Dr", "Prof"])
            if role != "Professor and Head of Department"
            else "Prof"
        )
        building = next(b for c, _, b in DEPARTMENTS if c == dept)
        office = f"{building} {rng.randint(1, 4)}.{rng.randint(1, 40):02d}{rng.choice(ROOMS) if rng.random() < 0.2 else ''}"
        p = Person(f"staff-{len(world.people) + 1:03d}", title, first, last, role, dept, office)
        world.people[p.pid] = p
        return p

    for code, name, building in DEPARTMENTS:
        head = new_person(code, "Professor and Head of Department")
        world.departments[code] = Department(code, name, building, head.pid)
        staff = [head] + [
            new_person(code, rng.choice(["Lecturer", "Senior Lecturer", "Reader"]))
            for _ in range(3)
        ]
        for i, topic in enumerate(TOPICS[code]):
            level = LEVEL_OF[i]
            number = f"{level}{i + 1:02d}{rng.randint(0, 9)}"
            code_ = f"{code}{number}"
            # Prerequisites: one or two modules from the level below, mostly in the same department.
            lower = [m for m in world.modules.values() if m.dept == code and m.level == level - 1]
            prereqs: tuple[str, ...] = ()
            if lower and rng.random() < 0.85:
                k = 1 if rng.random() < 0.7 or len(lower) < 2 else 2
                prereqs = tuple(sorted(m.code for m in rng.sample(lower, k)))
            world.modules[code_] = Module(
                code=code_,
                title=topic,
                dept=code,
                level=level,
                credits=40 if level == 7 and i == 14 else rng.choice(CREDITS[:-1]),
                semester=rng.choice(SEMESTERS),
                convenor=rng.choice(staff).pid,
                exam_weight=rng.choice([0, 30, 40, 50, 60, 70, 100]),
                prereqs=prereqs,
            )

    for code, name, _ in DEPARTMENTS:
        mods = [m for m in world.modules.values() if m.dept == code]
        director = rng.choice(
            [p for p in world.people.values() if p.dept == code and "Head" not in p.role]
        )
        ug = tuple(m.code for m in mods if m.level < 7 and rng.random() < 0.6)
        world.programmes[f"prog-{code}-bsc"] = Programme(
            f"prog-{code}-bsc",
            f"BSc {name}"
            if code not in ("HIS", "LAW")
            else ("BA History" if code == "HIS" else "LLB Law"),
            code,
            director.pid,
            ug,
        )
        pg_director = rng.choice(
            [p for p in world.people.values() if p.dept == code and p.pid != director.pid]
        )
        pg = tuple(m.code for m in mods if m.level == 7)
        world.programmes[f"prog-{code}-msc"] = Programme(
            f"prog-{code}-msc",
            f"MSc {name}"
            if code not in ("HIS", "LAW")
            else ("MA History" if code == "HIS" else "LLM Law"),
            code,
            pg_director.pid,
            pg,
        )

    world.passages = write_passages(world, rng)
    return world


def _staff_ref(rng: random.Random, p: Person, full_first: bool = False) -> str:
    if full_first:
        return p.name
    r = rng.random()
    if r < 0.06 and p.title == "Prof":
        return f"Professor {p.last}"  # spelt out: another form the extractor does not expect
    return p.name if r < 0.6 else f"{p.title} {p.last}"


def write_passages(world: World, rng: random.Random) -> list[Passage]:
    out: list[Passage] = []

    def add(kind: str, entity: str, heading: str, text: str) -> None:
        out.append(Passage(f"P{len(out) + 1:03d}", kind, entity, heading, text))

    for m in world.modules.values():
        conv = world.people[m.convenor]
        dept = world.departments[m.dept]
        bits = [f"{m.code} {m.title}."]
        bits.append(
            rng.choice(
                [
                    f"A {m.credits}-credit module at level {m.level}, taught in the {m.semester} semester.",
                    f"Credits: {m.credits}. Level: {m.level}. Semester: {m.semester}.",
                    f"This level {m.level} module is worth {m.credits} credits and runs in the {m.semester} semester.",
                ]
            ).replace("the Year-long semester", "a year-long block")
        )
        bits.append(
            rng.choice(
                [
                    f"Offered by the Department of {dept.name}.",
                    f"Department: {dept.name}.",
                    f"It is run by the {dept.name} department.",
                ]
            )
        )
        bits.append(
            rng.choice(
                [
                    f"Module convenor: {_staff_ref(rng, conv)}.",
                    f"The module is convened by {_staff_ref(rng, conv)}.",
                    f"Module leader: {_staff_ref(rng, conv)}.",
                ]
            )
        )
        if m.prereqs:
            refs = []
            for c in m.prereqs:
                pre = world.modules[c]
                refs.append(rng.choice([c, c, f"{c} {pre.title}", pre.title]))
            joined = " and ".join(refs)
            # One phrasing in ten is one the extractor was never written for: real handbooks drift
            # like this.
            if rng.random() < 0.1:
                bits.append(f"Before enrolling, students should have completed {joined}.")
            else:
                bits.append(
                    rng.choice(
                        [
                            f"Prerequisite: {joined}.",
                            f"Students must have passed {joined} before taking this module.",
                            f"Requires {joined}.",
                        ]
                    )
                )
        else:
            bits.append(
                rng.choice(
                    [
                        "There are no prerequisites.",
                        "No prerequisite modules.",
                        "Open to all students at this level.",
                    ]
                )
            )
        if m.exam_weight == 100:
            bits.append("Assessment: 100% examination.")
        elif m.exam_weight == 0:
            bits.append("Assessment is entirely by coursework.")
        else:
            bits.append(
                rng.choice(
                    [
                        f"Assessment: {m.exam_weight}% examination, {100 - m.exam_weight}% coursework.",
                        f"The final examination counts for {m.exam_weight}% of the module mark.",
                    ]
                )
            )
        bits.append(
            rng.choice(
                [
                    f"Students study the core ideas of {m.title.lower()} through lectures and weekly workshops.",
                    f"Topics include the foundations of {m.title.lower()} and their applications.",
                    f"An introduction to current research and practice in {m.title.lower()}.",
                ]
            )
        )
        add("module", m.code, f"{m.code} {m.title}", " ".join(bits))

    for p in world.people.values():
        dept = world.departments[p.dept]
        add(
            "person",
            p.pid,
            p.name,
            rng.choice(
                [
                    f"{p.name}, {p.role} in {dept.name}. Office: {p.office}.",
                    f"{p.name} ({p.role}, Department of {dept.name}) can be found in {p.office}.",
                    f"Staff directory: {p.name}. Role: {p.role}. Department: {dept.name}. Office {p.office}.",
                ]
            )
            + " Office hours are posted on the department noticeboard.",
        )

    for d in world.departments.values():
        head = world.people[d.head]
        add(
            "department",
            d.code,
            f"Department of {d.name}",
            rng.choice(
                [
                    f"The Department of {d.name} is based in the {d.building}. Head of department: {head.name}.",
                    f"Department of {d.name}, {d.building}. The head of department is {head.name}.",
                ]
            )
            + " The departmental office is open from 9am to 4pm on weekdays.",
        )

    for g in world.programmes.values():
        director = world.people[g.director]
        level = (
            "taught postgraduate" if g.name.startswith(("MSc", "MA ", "LLM")) else "undergraduate"
        )
        mods = ", ".join(g.compulsory) if g.compulsory else "none; all modules are optional"
        add(
            "programme",
            g.pid,
            g.name,
            f"{g.name} is a {level} programme in the Department of {world.departments[g.dept].name}. Programme director: {_staff_ref(rng, director, full_first=True)}. Compulsory modules: {mods}.",
        )

    regulations = [
        (
            "R4.1",
            "Pass marks",
            " ".join(
                f"The pass mark for a module at {LEVEL_NAMES[lv]} is {mark}%."
                for lv, mark in PASS_MARK.items()
            ),
        ),
        (
            "R4.2",
            "Compensation",
            "At levels 4 to 6, up to 20 credits of failed modules may be compensated if the module mark is between 35% and 39% and the overall average for the year is at least 45%. Compensation is not available at level 7.",
        ),
        (
            "R4.3",
            "Resits",
            "A student who fails a module may resit once. The mark for a resit is capped at the pass mark for the level of the module.",
        ),
        (
            "R4.4",
            "Progression",
            "To progress to the next level a student must pass or be compensated in 120 credits.",
        ),
        (
            "R5.1",
            "Mitigating circumstances",
            "Claims for mitigating circumstances must be submitted within 7 days of the assessment deadline, with supporting evidence.",
        ),
        (
            "R5.2",
            "Late submission",
            "Coursework submitted up to 24 hours late loses 10 marks; after 24 hours it receives a mark of zero unless an extension was agreed.",
        ),
        (
            "R6.1",
            "Placement year",
            "Undergraduate students may take a placement year between levels 5 and 6. The placement year is assessed on a pass or fail basis and does not count towards the degree classification.",
        ),
        (
            "R6.2",
            "Credit load",
            "A full-time undergraduate takes 120 credits in each academic year; a taught postgraduate takes 180 credits.",
        ),
    ]
    for rid, title, text in regulations:
        add("regulation", rid, f"Regulation {rid}: {title}", f"Regulation {rid} ({title}). {text}")

    return out
