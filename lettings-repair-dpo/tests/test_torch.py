"""Model and training tests. Skipped where PyTorch is not installed (CI installs only the dev extra)."""

import numpy as np
import pytest

torch = pytest.importorskip("torch")

from lettings_repair_dpo.data import build_history  # noqa: E402
from lettings_repair_dpo.dpo_math import dpo_loss as np_dpo_loss  # noqa: E402
from lettings_repair_dpo.dpo_math import sequence_logprob  # noqa: E402
from lettings_repair_dpo.model import GPTConfig, TinyGPT, reply_logprob  # noqa: E402
from lettings_repair_dpo.tokenizer import Tokenizer  # noqa: E402
from lettings_repair_dpo.train import (  # noqa: E402
    DPOConfig,
    SFTConfig,
    collate,
    dpo_loss,
    generate,
    sequence_logprobs,
    train_dpo,
    train_sft,
)


@pytest.fixture(scope="module")
def small():
    history = build_history(160, seed=2)
    tok = Tokenizer.fit(
        [e.report.text for e in history]
        + [e.sent for e in history]
        + [e.corrected for e in history if e.corrected]
    )
    cfg = GPTConfig(vocab_size=len(tok), d_model=32, n_layer=1, n_head=2, dropout=0.0)
    return history, tok, cfg


def test_model_is_causal(small):
    _, tok, cfg = small
    torch.manual_seed(0)
    model = TinyGPT(cfg).eval()
    ids = torch.randint(5, len(tok), (1, 12))
    changed = ids.clone()
    changed[0, -1] = 5 if ids[0, -1] != 5 else 6
    assert torch.allclose(model(ids)[0, :-1], model(changed)[0, :-1], atol=1e-6)


def test_padding_does_not_change_the_reply_logprob(small):
    history, tok, cfg = small
    torch.manual_seed(0)
    model = TinyGPT(cfg).eval()
    short = (history[0].report.text, "dear amira ,")
    long = (history[1].report.text + " extra words here", history[1].sent)
    alone = sequence_logprobs(model, tok, [short])
    batched = sequence_logprobs(model, tok, [short, long])
    assert torch.allclose(alone[0], batched[0], atol=1e-5)


def test_reply_logprob_matches_the_numpy_reference(small):
    history, tok, cfg = small
    torch.manual_seed(0)
    model = TinyGPT(cfg).eval()
    ids, reply, pad = collate(tok, [(e.report.text, e.sent) for e in history[:4]])
    ours = reply_logprob(model, ids, reply, pad).detach().numpy()
    logits = model(ids[:, :-1], pad[:, :-1]).detach().numpy()
    ref = sequence_logprob(logits, ids[:, 1:].numpy(), reply[:, 1:].numpy())
    assert np.allclose(ours, ref, atol=1e-4)


def test_torch_and_numpy_dpo_losses_agree():
    rng = np.random.default_rng(0)
    pw, pl, rw, rl = (rng.normal(-20, 3, size=8) for _ in range(4))
    loss, margin = dpo_loss(*(torch.tensor(x) for x in (pw, pl, rw, rl)), beta=0.2)
    ref_loss, ref_margin = np_dpo_loss(pw, pl, rw, rl, beta=0.2)
    assert float(loss) == pytest.approx(ref_loss, rel=1e-6)
    assert np.allclose(margin.numpy(), ref_margin)


def test_sft_learns_and_dpo_moves_probability_towards_the_chosen_reply(small):
    history, tok, cfg = small
    pairs = [(e.report.text, e.sent) for e in history]
    model, log = train_sft(tok, pairs, cfg, SFTConfig(epochs=8, batch_size=32, lr=3e-3))
    assert log.loss[-1] < log.loss[0]
    flawed = [e for e in history if e.corrected]
    prompts = [e.report.text for e in flawed]
    chosen = [e.corrected for e in flawed]
    rejected = [e.sent for e in flawed]
    before = sequence_logprobs(
        model, tok, list(zip(prompts, chosen, strict=True))
    ) - sequence_logprobs(model, tok, list(zip(prompts, rejected, strict=True)))
    policy, dlog = train_dpo(
        model,
        tok,
        prompts,
        chosen,
        rejected,
        DPOConfig(epochs=3, batch_size=16, lr=1e-3, nll_weight=1.0),
    )
    after = sequence_logprobs(
        policy, tok, list(zip(prompts, chosen, strict=True))
    ) - sequence_logprobs(policy, tok, list(zip(prompts, rejected, strict=True)))
    assert float(after.mean()) > float(before.mean())
    assert dlog.reward_accuracy[-1] > 0.5
    # The reference (SFT) model is not modified by DPO.
    again = sequence_logprobs(
        model, tok, list(zip(prompts, chosen, strict=True))
    ) - sequence_logprobs(model, tok, list(zip(prompts, rejected, strict=True)))
    assert torch.allclose(before, again)


def test_generation_is_deterministic_and_respects_the_context(small):
    history, tok, cfg = small
    torch.manual_seed(0)
    model = TinyGPT(cfg).eval()
    prompts = [e.report.text for e in history[:5]]
    first = generate(model, tok, prompts, temperature=0.8, seed=3, max_new=20)
    second = generate(model, tok, prompts, temperature=0.8, seed=3, max_new=20)
    assert first == second
    assert all(len(r.split()) <= 20 for r in first)


def test_dpo_rejects_mismatched_inputs(small):
    _, tok, cfg = small
    with pytest.raises(ValueError):
        train_dpo(TinyGPT(cfg), tok, ["a"], ["b"], [], DPOConfig())
