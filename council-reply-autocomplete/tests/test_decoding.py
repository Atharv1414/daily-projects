import numpy as np
import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from council_reply_autocomplete.decoding import (
    ModelDrafter,
    NGramDrafter,
    PromptLookupDrafter,
    accept_reject_distribution,
    greedy,
    greedy_no_cache,
    residual,
    speculative_greedy,
    speculative_sample,
)
from council_reply_autocomplete.engine import TinyGPT, softmax

from .conftest import SMALL

PROMPT = [5, 17, 42, 9, 100, 3]


def test_cache_and_no_cache_greedy_agree(target):
    a, sa = greedy(target, PROMPT, 20)
    b, sb = greedy_no_cache(target, PROMPT, 20)
    assert a == b
    assert sa.target_calls == sb.target_calls == 20


@pytest.mark.parametrize("k", [1, 2, 4, 7])
def test_speculative_greedy_is_exactly_greedy_with_a_model_drafter(target, draft, k):
    ref, plain = greedy(target, PROMPT, 30)
    out, stats = speculative_greedy(target, ModelDrafter(draft), PROMPT, 30, k=k)
    assert out == ref
    assert stats.target_calls <= plain.target_calls
    assert stats.accepted <= stats.proposed


def test_a_perfect_drafter_is_accepted_every_time(target):
    twin = TinyGPT(SMALL, target.w)
    out, stats = speculative_greedy(target, ModelDrafter(twin), PROMPT, 30, k=4)
    assert out == greedy(target, PROMPT, 30)[0]
    assert stats.acceptance == 1.0
    assert stats.target_calls == 6  # 5 tokens per call: four drafts plus the bonus


def test_other_drafters_keep_output_identical(target, ngram):
    ref = greedy(target, PROMPT, 25)[0]
    assert speculative_greedy(target, NGramDrafter(ngram), PROMPT, 25, k=3)[0] == ref
    assert speculative_greedy(target, PromptLookupDrafter(), PROMPT, 25, k=3)[0] == ref
    assert (
        speculative_greedy(
            target, ModelDrafter(TinyGPT(SMALL, target.w)), PROMPT, 25, k=3, adaptive=True
        )[0]
        == ref
    )


@settings(max_examples=15, deadline=None)
@given(
    prompt=st.lists(st.integers(0, 299), min_size=1, max_size=20),
    k=st.integers(1, 6),
    n=st.integers(1, 30),
)
def test_speculative_equals_greedy_for_any_prompt(prompt, k, n):
    target = TinyGPT.random(SMALL, seed=1, scale=0.5)
    draft = TinyGPT.random(SMALL, seed=3, scale=0.5)
    assert (
        speculative_greedy(target, ModelDrafter(draft), prompt, n, k=k)[0]
        == greedy(target, prompt, n)[0]
    )


def test_stops_at_eos_stop_tokens_and_context(target):
    ref = greedy(target, PROMPT, 20)[0]
    eos = ref[4]
    out, _ = speculative_greedy(
        target, ModelDrafter(TinyGPT(SMALL, target.w)), PROMPT, 20, k=4, eos=eos
    )
    assert out == ref[: ref.index(eos) + 1]
    long_prompt = list(range(1, 60))
    out, _ = speculative_greedy(target, PromptLookupDrafter(), long_prompt, 50, k=4)
    assert len(long_prompt) + len(out) <= SMALL.context + 1


def test_prompt_lookup_proposes_what_followed_last_time():
    d = PromptLookupDrafter(max_ngram=2)
    assert d.propose([1, 2, 3, 4, 9, 1, 2], 2) == [3, 4]
    assert d.propose([1, 2, 3], 3) == []


def test_invalid_arguments(target):
    with pytest.raises(ValueError):
        greedy(target, [], 5)
    with pytest.raises(ValueError):
        speculative_sample(target, ModelDrafter(target), PROMPT, 5, temperature=0)


@settings(max_examples=200, deadline=None)
@given(
    st.lists(st.floats(0.01, 5), min_size=2, max_size=8),
    st.lists(st.floats(0.01, 5), min_size=2, max_size=8),
)
def test_accept_reject_step_reproduces_the_target_distribution_exactly(a, b):
    n = min(len(a), len(b))
    p = np.array(a[:n]) / sum(a[:n])
    q = np.array(b[:n]) / sum(b[:n])
    np.testing.assert_allclose(accept_reject_distribution(p, q), p, atol=1e-12)
    np.testing.assert_allclose(residual(p, p), p)


def test_speculative_sampling_matches_target_sampling_empirically():
    """Two-token sequences from a 300-token random model: compare against the exact target law."""
    from council_reply_autocomplete.config import ModelConfig

    cfg = ModelConfig(vocab_size=6, context=16, d_model=16, n_layer=1, n_head=2)
    target = TinyGPT.random(cfg, seed=11, scale=0.6)
    draft = TinyGPT.random(cfg, seed=12, scale=0.6)
    prompt = [1, 2]
    p1 = softmax(target.logits_full(prompt)[-1])
    exact = np.array(
        [
            [p1[a] * softmax(target.logits_full([*prompt, a])[-1])[b] for b in range(6)]
            for a in range(6)
        ]
    )
    counts = np.zeros((6, 6))
    trials = 4000
    for s in range(trials):
        out, _ = speculative_sample(
            target, ModelDrafter(draft), prompt, 2, k=2, temperature=1.0, seed=s
        )
        counts[out[0], out[1]] += 1
    tv = 0.5 * np.abs(counts / trials - exact).sum()
    assert tv < 0.05


def test_ngram_drafter_sampling_returns_distributions(ngram):
    toks, qs = NGramDrafter(ngram).propose_sample([10, 20], 3, 0.8, np.random.default_rng(0))
    assert len(toks) == len(qs) == 3
    assert all(abs(q.sum() - 1) < 1e-9 for q in qs)
