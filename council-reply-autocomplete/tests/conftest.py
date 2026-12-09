import pytest

from council_reply_autocomplete.config import ModelConfig
from council_reply_autocomplete.corpus import build_corpus
from council_reply_autocomplete.engine import TinyGPT
from council_reply_autocomplete.ngram import NGramModel
from council_reply_autocomplete.tokenizer import BPETokenizer

SMALL = ModelConfig(vocab_size=300, context=64, d_model=32, n_layer=2, n_head=4)
TINY = ModelConfig(vocab_size=300, context=64, d_model=16, n_layer=1, n_head=2)


@pytest.fixture(scope="session")
def corpus():
    return build_corpus(n_train=400, n_val=50, n_test=50)


@pytest.fixture(scope="session")
def tokenizer(corpus):
    return BPETokenizer.train([r.text for r in corpus["train"]], 300)


@pytest.fixture(scope="session")
def encoded(corpus, tokenizer):
    return {k: [tokenizer.encode(r.text, eos=True) for r in v] for k, v in corpus.items()}


@pytest.fixture(scope="session")
def ngram(encoded, tokenizer):
    return NGramModel(tokenizer.vocab_size, order=4).fit(encoded["train"])


@pytest.fixture
def target():
    # Large weights make random models confident, so greedy decoding has clear winners.
    return TinyGPT.random(SMALL, seed=1, scale=0.5)


@pytest.fixture
def draft():
    return TinyGPT.random(TINY, seed=2, scale=0.5)
