import numpy as np
import pytest

from council_reply_autocomplete.config import ModelConfig
from council_reply_autocomplete.engine import ContextOverflow, TinyGPT, weight_shapes

from .conftest import SMALL


def test_parameter_count_matches_the_weights():
    model = TinyGPT.random(SMALL)
    assert sum(v.size for v in model.w.values()) == SMALL.parameter_count()
    assert set(weight_shapes(SMALL)) == set(model.w)


def test_incremental_cache_matches_full_recompute(target):
    seq = list(np.random.default_rng(0).integers(0, 300, 40))
    full = target.logits_full(seq)
    cache = target.new_cache()
    pieces = [
        target.forward(seq[:10], cache),
        target.forward(seq[10:11], cache),
        target.forward(seq[11:40], cache),
    ]
    np.testing.assert_allclose(np.concatenate(pieces), full, rtol=1e-4, atol=1e-4)


def test_truncating_the_cache_rolls_back_exactly(target):
    seq = list(range(1, 30))
    cache = target.new_cache()
    target.forward(seq[:20], cache)
    target.forward([7, 7, 7, 7], cache)  # a rejected draft
    cache.truncate(20)
    np.testing.assert_allclose(
        target.forward(seq[20:], cache), target.logits_full(seq)[20:], rtol=1e-4, atol=1e-4
    )
    with pytest.raises(ValueError):
        cache.truncate(99)


def test_context_overflow_and_empty_input(target):
    with pytest.raises(ContextOverflow):
        target.logits_full(list(range(65)))
    with pytest.raises(ValueError):
        target.forward([], target.new_cache())


def test_save_load_round_trip(tmp_path, target):
    target.save(tmp_path / "m.npz")
    loaded = TinyGPT.load(tmp_path / "m.npz")
    assert loaded.cfg == target.cfg
    np.testing.assert_array_equal(loaded.logits_full([1, 2, 3]), target.logits_full([1, 2, 3]))


def test_bad_configs_and_weights_are_rejected():
    with pytest.raises(ValueError):
        ModelConfig(d_model=30, n_head=4)
    with pytest.raises(ValueError):
        TinyGPT(SMALL, {"tok_emb": np.zeros((300, 32))})


def test_numpy_engine_matches_pytorch_after_export():
    torch = pytest.importorskip("torch")
    from council_reply_autocomplete.train import build_torch_model, export

    torch.manual_seed(0)
    module = build_torch_model(SMALL)
    for p in module.parameters():
        torch.nn.init.normal_(p, 0, 0.3)
    ids = list(range(5, 30))
    with torch.no_grad():
        expected = module(torch.tensor([ids]))[0].numpy()
    np.testing.assert_allclose(
        export(module, SMALL).logits_full(ids), expected, rtol=1e-3, atol=1e-3
    )
