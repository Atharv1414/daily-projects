"""A slice of the GCSE (9-1) mathematics content, with a small bank of auto-marked questions.

Topic ids follow the DfE subject content strands: N number, A algebra, R ratio,
G geometry, P probability, S statistics. Questions are original.
"""

from __future__ import annotations

from dataclasses import dataclass
from fractions import Fraction


@dataclass(frozen=True)
class Topic:
    id: str
    name: str
    tier: str  # Foundation topics are also on the Higher paper
    keywords: tuple[str, ...]


@dataclass(frozen=True)
class Question:
    id: str
    topic_id: str
    prompt: str
    answer: str
    marks: int = 1


TOPICS: dict[str, Topic] = {
    t.id: t
    for t in [
        Topic("N1", "Fractions, decimals and percentages", "Foundation", ("fraction", "percent")),
        Topic("N2", "Indices and standard form", "Foundation", ("index", "power", "standard")),
        Topic("N3", "Surds", "Higher", ("surd", "root", "rationalise")),
        Topic("A1", "Expanding brackets", "Foundation", ("expand", "bracket", "multiply out")),
        Topic("A2", "Factorising", "Foundation", ("factorise", "factor", "quadratic")),
        Topic("A3", "Solving linear equations", "Foundation", ("solve", "equation", "linear")),
        Topic("A4", "Simultaneous equations", "Foundation", ("simultaneous", "elimination")),
        Topic("A5", "Quadratic formula", "Higher", ("quadratic formula", "discriminant")),
        Topic("A6", "Straight-line graphs", "Foundation", ("gradient", "intercept", "y = mx")),
        Topic("A7", "Sequences and nth term", "Foundation", ("sequence", "nth term")),
        Topic("R1", "Ratio and proportion", "Foundation", ("ratio", "proportion", "share")),
        Topic("R2", "Compound interest and growth", "Foundation", ("compound", "interest")),
        Topic("G1", "Pythagoras' theorem", "Foundation", ("pythagoras", "hypotenuse")),
        Topic("G2", "Right-angled trigonometry", "Foundation", ("sin", "cos", "tan", "soh")),
        Topic("G3", "Circle theorems", "Higher", ("circle theorem", "tangent", "chord")),
        Topic("G4", "Area and volume", "Foundation", ("area", "volume", "cylinder")),
        Topic("P1", "Probability and tree diagrams", "Foundation", ("probability", "tree")),
        Topic("S1", "Averages and spread", "Foundation", ("mean", "median", "range")),
    ]
}

QUESTIONS: dict[str, Question] = {
    q.id: q
    for q in [
        Question("N1-1", "N1", "Write 3/8 as a percentage.", "37.5"),
        Question("N1-2", "N1", "Increase £60 by 15%. Give the answer in pounds.", "69"),
        Question("N2-1", "N2", "Simplify 2^5 × 2^3 as a single power of 2. Give the index.", "8"),
        Question("N2-2", "N2", "Write 0.00042 in standard form as a × 10^n. Give n.", "-4"),
        Question("N3-1", "N3", "Simplify √50 as a√2. Give a.", "5"),
        Question("A1-1", "A1", "Expand (x + 3)^2. Give the coefficient of x.", "6"),
        Question("A1-2", "A1", "Expand 4(2x - 5). Give the constant term.", "-20"),
        Question("A1-3", "A1", "Expand (x + 2)(x - 7). Give the constant term.", "-14"),
        Question("A2-1", "A2", "Factorise x^2 + 5x + 6 = (x + a)(x + b). Give a × b.", "6"),
        Question("A2-2", "A2", "Factorise x^2 - 9 = (x - a)(x + a). Give a.", "3"),
        Question("A3-1", "A3", "Solve 3x + 7 = 22.", "5"),
        Question("A3-2", "A3", "Solve 5(x - 2) = 3x + 4.", "7"),
        Question("A4-1", "A4", "Solve x + y = 10 and x - y = 4. Give x.", "7"),
        Question("A5-1", "A5", "How many real roots has x^2 + 2x + 5 = 0?", "0"),
        Question("A6-1", "A6", "Find the gradient of the line through (1, 2) and (3, 10).", "4"),
        Question("A7-1", "A7", "Find the nth term of 5, 8, 11, 14 as an + b. Give a.", "3"),
        Question("R1-1", "R1", "Share £45 in the ratio 2:7. How much is the larger share?", "35"),
        Question(
            "R2-1", "R2", "£2000 at 3% compound interest for 2 years. Final amount?", "2121.8"
        ),
        Question("G1-1", "G1", "A right triangle has legs 6 cm and 8 cm. Hypotenuse?", "10"),
        Question(
            "G2-1", "G2", "In a right triangle, opposite 5, hypotenuse 10. Angle in degrees?", "30"
        ),
        Question("G4-1", "G4", "Area of a triangle with base 12 cm and height 5 cm?", "30"),
        Question("P1-1", "P1", "P(rain) = 0.3. What is P(not rain)?", "0.7"),
        Question("S1-1", "S1", "Find the median of 3, 9, 4, 1, 7.", "4"),
    ]
}


def normalise_answer(text: str) -> Fraction | str:
    """Accepts '37.5', '37.5%', '£69', '3/8', ' -4 '. Numbers compare exactly as fractions."""
    cleaned = text.strip().lower().replace("£", "").replace("%", "").replace(",", "")
    cleaned = cleaned.replace("−", "-").replace("cm", "").replace("°", "").strip()
    try:
        return Fraction(cleaned)
    except (ValueError, ZeroDivisionError):
        return cleaned


def mark(question: Question, given: str) -> bool:
    return normalise_answer(given) == normalise_answer(question.answer)


def topics_matching(text: str) -> list[str]:
    lowered = text.lower()
    return [t.id for t in TOPICS.values() if any(k in lowered for k in t.keywords)]
