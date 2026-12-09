import random

from hypothesis import given, settings
from hypothesis import strategies as st

from council_reply_autocomplete.corpus import TOPICS, build_corpus, make_reply
from council_reply_autocomplete.tokenizer import EOS, BPETokenizer


def test_corpus_is_reproducible_and_splits_do_not_overlap():
    a = build_corpus(n_train=200, n_val=20, n_test=20)
    b = build_corpus(n_train=200, n_val=20, n_test=20)
    assert [r.text for r in a["train"]] == [r.text for r in b["train"]]
    train = {r.text for r in a["train"]}
    assert not train & {r.text for r in a["test"]}
    assert {r.topic for r in a["train"]} == set(TOPICS)


def test_every_topic_produces_a_complete_reply():
    rng = random.Random(3)
    for topic in TOPICS:
        text = make_reply(rng, topic).text
        assert text.startswith(("Dear", "Hello", "Good afternoon"))
        assert "Customer Services" in text
        assert "  " not in text


def test_bpe_compresses_and_is_deterministic(corpus, tokenizer):
    again = BPETokenizer.train([r.text for r in corpus["train"]], 300)
    assert again.merges == tokenizer.merges
    text = corpus["test"][0].text
    assert len(tokenizer.encode(text)) < len(text.encode()) / 1.3  # only 43 merges at vocab 300
    assert tokenizer.encode(text, eos=True)[-1] == EOS


@settings(max_examples=60, deadline=None)
@given(st.text(max_size=80))
def test_bpe_round_trips_any_text(tokenizer, text):
    assert tokenizer.decode(tokenizer.encode(text)) == text


def test_tokenizer_save_and_load(tmp_path, tokenizer):
    tokenizer.save(tmp_path / "tok.json")
    loaded = BPETokenizer.load(tmp_path / "tok.json")
    assert loaded.encode("Council tax reference CT-123456") == tokenizer.encode(
        "Council tax reference CT-123456"
    )


def test_bpe_rejects_tiny_vocab():
    import pytest

    with pytest.raises(ValueError):
        BPETokenizer.train(["abc"], 200)
