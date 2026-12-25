"""What the language model has to beat: counts of letter runs and two linear classifiers."""

from __future__ import annotations

import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression

from .data import Line
from .evaluate import CODE_LETTERS, Answers
from .quantise import Scheme, round_to_nearest


class LinearBaseline:
    def __init__(self, features: int = 20_000) -> None:
        self.letters = TfidfVectorizer(
            analyzer="char_wb",
            ngram_range=(2, 5),
            max_features=features,
            sublinear_tf=True,
            dtype=np.float32,
        )
        self.bits = 32
        self.code = LogisticRegression(C=30, max_iter=300)
        self.origin = LogisticRegression(C=30, max_iter=300)

    def fit(self, lines: list[Line]) -> LinearBaseline:
        x = self.letters.fit_transform([line.text for line in lines])
        self.code.fit(x, [line.answer[:CODE_LETTERS] for line in lines])
        self.origin.fit(x, [line.origin for line in lines])
        return self

    def pack(self, bits: int = 8) -> LinearBaseline:
        """Round the weights too, so that size is compared like with like."""
        for model in (self.code, self.origin):
            model.coef_ = round_to_nearest(model.coef_, Scheme(bits, None)).weights()
        self.bits = bits
        return self

    def ask(self, lines: list[Line]) -> Answers:
        x = self.letters.transform([line.text for line in lines])
        code, origin = self.code.predict_proba(x), self.origin.predict_proba(x)
        texts = [
            f"{c}{o}"
            for c, o in zip(
                self.code.classes_[code.argmax(1)],
                self.origin.classes_[origin.argmax(1)],
                strict=True,
            )
        ]
        return Answers(tuple(texts), code.max(1).astype(float) * origin.max(1))

    @property
    def nbytes(self) -> int:
        """Weights only. The list of letter runs would come on top."""
        return self.bits * (self.code.coef_.size + self.origin.coef_.size) // 8
