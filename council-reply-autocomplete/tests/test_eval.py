import numpy as np
import pytest

from council_reply_autocomplete.evaluate import (
    gpt_suggester,
    model_perplexity,
    ngram_perplexity,
    ngram_suggester,
    simulate_typing,
    speed_benchmark,
)
from council_reply_autocomplete.ngram import NGramModel
from council_reply_autocomplete.tokenizer import PATTERN


def test_ngram_distributions_are_proper_and_back_off(ngram):
    for ctx in ([], [5], [1, 2, 3], [299, 298, 297]):
        p = ngram.distribution(ctx)
        assert abs(p.sum() - 1) < 1e-9
        assert (p > 0).all()
    with pytest.raises(ValueError):
        NGramModel(10, order=0)


def test_ngram_beats_uniform_on_held_out_text(ngram, encoded, tokenizer):
    ppl = ngram_perplexity(ngram, encoded["test"][:10])
    assert 1 < ppl < tokenizer.vocab_size / 10


def test_perplexity_of_a_random_model_is_near_vocab_size(target, encoded):
    seqs = [[t % 300 for t in s[:60]] for s in encoded["test"][:3]]
    ppl = model_perplexity(target, seqs)
    assert ppl > 5


def test_typing_simulation_counts_keys_correctly(tokenizer):
    text = "Dear Mr Byrne, thank you for your email."
    chunks = PATTERN.findall(text)

    def oracle(prefix, max_tokens):
        typed = tokenizer.decode(prefix)
        rest = text[len(typed) :]
        return tokenizer.encode(rest) + tokenizer.encode(" extra")

    perfect = simulate_typing("oracle", tokenizer, [text], oracle, max_tokens=50)
    typed_first = sum(len(c) for c in chunks[:3])
    assert perfect.keystrokes == typed_first + 1  # greeting typed, then one Tab for the rest
    assert perfect.next_word_accuracy == 1.0
    silent = simulate_typing("none", tokenizer, [text], lambda p, m: [])
    assert silent.keystroke_savings == 0.0


def test_suggesters_return_tokens(target, ngram, tokenizer):
    prefix = tokenizer.encode("Dear Mrs Patel,")
    assert len(ngram_suggester(ngram)(prefix, 5)) == 5
    assert 0 < len(gpt_suggester(target)([t % 300 for t in prefix], 5)) <= 5
    assert gpt_suggester(target)([], 5) == []


def test_speed_benchmark_checks_exactness(target, draft, ngram):
    prompts = [[1, 2, 3, 4], [9, 8, 7]]
    rows, sweep = speed_benchmark(target, draft, ngram, prompts, max_new=12, include_no_cache=True)
    assert rows[0].method.startswith("greedy, KV cache")
    assert all(r.identical_to_greedy == 1.0 for r in rows[1:])
    assert all(r.tokens_per_target_call >= 1.0 for r in rows)
    assert set(sweep) == {1, 2, 3, 4, 6, 8}
    assert np.isfinite([r.tokens_per_second for r in rows]).all()
