"""Tokenising for retrieval: lower case, a small stop list, and a light suffix stemmer.

Written out rather than imported so every step of retrieval can be read and tested.
"""

from __future__ import annotations

import re

STOPWORDS = frozenset(
    [
        "a",
        "about",
        "above",
        "after",
        "again",
        "all",
        "also",
        "am",
        "an",
        "and",
        "any",
        "are",
        "as",
        "at",
        "be",
        "because",
        "been",
        "before",
        "being",
        "below",
        "between",
        "both",
        "but",
        "by",
        "can",
        "could",
        "did",
        "do",
        "does",
        "doing",
        "down",
        "during",
        "each",
        "few",
        "for",
        "from",
        "further",
        "had",
        "has",
        "have",
        "having",
        "he",
        "her",
        "here",
        "hers",
        "him",
        "his",
        "how",
        "i",
        "if",
        "in",
        "into",
        "is",
        "it",
        "its",
        "itself",
        "just",
        "me",
        "more",
        "most",
        "my",
        "myself",
        "no",
        "nor",
        "not",
        "now",
        "of",
        "off",
        "on",
        "once",
        "only",
        "or",
        "other",
        "our",
        "ours",
        "out",
        "over",
        "own",
        "same",
        "she",
        "should",
        "so",
        "some",
        "such",
        "than",
        "that",
        "the",
        "their",
        "theirs",
        "them",
        "then",
        "there",
        "these",
        "they",
        "this",
        "those",
        "through",
        "to",
        "too",
        "under",
        "until",
        "up",
        "very",
        "was",
        "we",
        "were",
        "what",
        "when",
        "where",
        "which",
        "while",
        "who",
        "whom",
        "why",
        "will",
        "with",
        "would",
        "you",
        "your",
        "yours",
        "yourself",
        "policy",
        "insurance",
        "cover",
        "covered",
        "pay",
        "paid",
        "we",
        "us",
        "our",
    ]
)

_TOKEN = re.compile(r"[a-z0-9]+(?:[.,][0-9]+)*")


def stem(word: str) -> str:
    """Strips common English endings: 'leaking' -> 'leak', 'claims' -> 'claim', 'damaged' ->
    'damag'."""
    if word.isdigit() or len(word) <= 3:
        return word
    for suffix in (
        "ational",
        "ations",
        "ation",
        "ingly",
        "ings",
        "ing",
        "edly",
        "ies",
        "ied",
        "ers",
        "ed",
        "es",
        "er",
        "s",
    ):
        if word.endswith(suffix) and len(word) - len(suffix) >= 3:
            word = word[: -len(suffix)] + ("y" if suffix in ("ies", "ied") else "")
            break
    return word


def tokens(text: str, keep_stopwords: bool = False) -> list[str]:
    words = _TOKEN.findall(text.lower().replace("£", " "))
    return [stem(w) for w in words if keep_stopwords or w not in STOPWORDS]


_SENTENCE = re.compile(r"(?<=[.!?])\s+(?=[A-Z])")


def sentences(text: str) -> list[str]:
    return [s.strip() for s in _SENTENCE.split(text) if s.strip()]


MONEY_OR_QUANTITY = re.compile(
    r"£\d{1,3}(?:,\d{3})*(?:\.\d+)?|\b\d+(?:\.\d+)?\s?(?:days?|mph|mm|cm|%|hours?)\b"
)


def quantities(text: str) -> list[str]:
    """Money amounts and measured quantities, normalised so '45 days' and '45 days' compare
    equal."""
    return [re.sub(r"\s+", " ", m.group(0)) for m in MONEY_OR_QUANTITY.finditer(text)]


# Lay words a policyholder uses, mapped to the wording's own terms. Written from general insurance
# vocabulary
# before the test questions were written; the test set deliberately uses some words that are not
# here.
GLOSSARY: dict[str, str] = {
    "bike": "bicycle",
    "bikes": "bicycle",
    "cycle": "bicycle",
    "ebike": "bicycle",
    "pipe": "escape water",
    "pipes": "escape water",
    "leak": "escape water",
    "leaking": "escape water",
    "burst": "escape water",
    "plumbing": "escape water",
    "empty": "unoccupied",
    "vacant": "unoccupied",
    "away": "unoccupied",
    "hotel": "alternative accommodation",
    "rehoused": "alternative accommodation",
    "temporary": "alternative accommodation",
    "food": "freezer",
    "defrosted": "freezer",
    "thawed": "freezer",
    "powercut": "freezer power",
    "plants": "garden",
    "shrubs": "garden",
    "lawn": "garden",
    "gale": "storm wind",
    "windy": "storm wind",
    "jewellery": "valuables single item",
    "ring": "valuables single item",
    "watch": "valuables single item",
    "cracks": "subsidence",
    "cracking": "subsidence",
    "sinking": "subsidence",
    "notify": "tell claim",
    "report": "tell claim",
    "deadline": "tell claim within",
    "deductible": "excess",
    "hacked": "cyber",
    "malware": "cyber",
    "possessions": "contents",
    "belongings": "contents",
    "stuff": "contents",
}


def expansion(token_text: str) -> list[str]:
    """Policy terms for one lay word, already tokenised; empty when the word is not in the
    glossary."""
    extra = GLOSSARY.get(token_text.lower())
    return tokens(extra) if extra else []


def expand(query: str) -> str:
    """The query plus the policy terms for any lay words in it."""
    words = re.findall(r"[a-z]+", query.lower())
    extra = [GLOSSARY[w] for w in words if w in GLOSSARY]
    return query + (" " + " ".join(extra) if extra else "")
