"""Letters to numbers and back. Working in letters is what lets the model see through a typo."""

from __future__ import annotations

import string

import numpy as np

from .data import MAX_TEXT, Line

PAD = "\x00"
START = "\x01"
UNKNOWN = "\x02"
LETTERS = (
    PAD
    + START
    + UNKNOWN
    + string.ascii_lowercase
    + string.digits
    + " -'%/.:"
    + string.ascii_uppercase
)
INDEX = {letter: i for i, letter in enumerate(LETTERS)}
ANSWER_LENGTH = 8
PROMPT_LENGTH = MAX_TEXT + 1
SEQUENCE_LENGTH = PROMPT_LENGTH + ANSWER_LENGTH


def encode_prompt(text: str) -> list[int]:
    """Pad on the left so that the answer always starts in the same place."""
    text = text.lower()[:MAX_TEXT].rjust(MAX_TEXT, PAD)
    return [INDEX.get(letter, INDEX[UNKNOWN]) for letter in text] + [INDEX[START]]


def prompts(texts: list[str]) -> np.ndarray:
    return np.array([encode_prompt(t) for t in texts], dtype=np.int64).reshape(-1, PROMPT_LENGTH)


def sequences(lines: list[Line]) -> np.ndarray:
    """Prompt and answer together, for training and for collecting calibration statistics."""
    return np.array(
        [encode_prompt(x.text) + [INDEX[c] for c in x.answer] for x in lines], dtype=np.int64
    )


def decode(tokens: np.ndarray) -> list[str]:
    return ["".join(LETTERS[int(t)] for t in row) for row in tokens]
