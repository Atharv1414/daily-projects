"""Training code. Skipped where PyTorch is not installed."""

import numpy as np
import pytest

torch = pytest.importorskip("torch")

from shop_search_grpo.batches import generate, pad_prompts, rows, token_log_probs  # noqa: E402
from shop_search_grpo.catalogue import build_catalogue  # noqa: E402
from shop_search_grpo.filters import Filter  # noqa: E402
from shop_search_grpo.network import Shape, TinyGPT  # noqa: E402
from shop_search_grpo.reinforce import (  # noqa: E402
    Feedback,
    GrpoSettings,
    advantages,
    grpo_loss,
    train_grpo,
)
from shop_search_grpo.rewards import Judge, strict  # noqa: E402
from shop_search_grpo.searches import draw_searches  # noqa: E402
from shop_search_grpo.serve import NumpyGPT, SearchService  # noqa: E402
from shop_search_grpo.supervised import learn_examples  # noqa: E402
from shop_search_grpo.tokens import Vocabulary  # noqa: E402

SHOP = build_catalogue()


@pytest.fixture()
def small():
    torch.manual_seed(0)
    searches = draw_searches(60, 1, SHOP, 0.2)
    words = Vocabulary.from_log((s.text for s in searches), least=1)
    return TinyGPT(Shape(len(words), width=32, layers=2, heads=2)), words, searches


def test_padding_does_not_change_the_answer(small):
    model, words, searches = small
    prompts = [words.prompt(s.text) for s in searches[:6]]
    together = model(pad_prompts(prompts))[:, -1]
    alone = torch.stack([model(torch.tensor([p]))[0, -1] for p in prompts])
    assert torch.allclose(together, alone, atol=1e-5)


def test_remembering_what_was_read_gives_the_same_programs(small):
    model, words, searches = small
    prompts = pad_prompts([words.prompt(s.text) for s in searches[:8]])
    quick = generate(model, prompts, words.index["<end>"])
    ids = prompts
    for step in range(quick.shape[1]):
        logits = model(ids)[:, -1]
        logits[:, 0] = -torch.inf
        going = quick[:, step] != 0
        assert torch.equal(logits.argmax(-1)[going], quick[going, step])
        ids = torch.cat([ids, quick[:, step : step + 1]], 1)


def test_numpy_and_pytorch_write_the_same_program(small):
    model, words, searches = small
    half = {k: v for k, v in model.to_arrays().items()}
    service = SearchService(NumpyGPT(half), words, SHOP)
    model.load_state_dict({k: torch.tensor(v).float() for k, v in half.items() if "shape" not in k})
    for s in searches[:10]:
        prompt = words.prompt(s.text)
        past = [{}, {}]
        ours = service.model.read(prompt, past)
        theirs = model(torch.tensor([prompt]))[0, -1].detach().numpy()
        assert np.allclose(ours, theirs, atol=1e-4)
        step = service.model.read([5], past)
        full = model(torch.tensor([[*prompt, 5]]))[0, -1].detach().numpy()
        assert np.allclose(step, full, atol=1e-4)


def test_advantages_sum_to_nothing_and_vanish_when_all_tries_tie():
    rewards = np.array([[1.0, 0.0, 0.5, 0.5], [0.7, 0.7, 0.7, 0.7]])
    for by_spread in (False, True):
        a = advantages(rewards, by_spread)
        assert np.allclose(a.sum(1), 0)
        assert (a[1] == 0).all()
        assert a[0, 0] > a[0, 2] > a[0, 1]


def test_the_loss_pushes_towards_good_tries_and_stops_at_the_clip():
    settings = GrpoSettings(leash=0.0)
    old = torch.log(torch.tensor([[0.5], [0.5]]))
    real = torch.ones(2, 1)
    signal = torch.tensor([1.0, -1.0])
    new = old.clone().requires_grad_()
    grpo_loss(new, old, old, signal, real, settings).backward()
    assert new.grad[0] < 0 < new.grad[1]  # a step downhill makes the good try likelier
    far = (old + torch.tensor([[1.0], [-1.0]])).requires_grad_()
    grpo_loss(far, old, old, signal, real, settings).backward()
    assert torch.equal(far.grad, torch.zeros(2, 1))  # both have already moved far enough


def test_the_leash_costs_nothing_at_the_start_and_more_further_away():
    settings = GrpoSettings(leash=1.0)
    old, real, none = torch.full((1, 1), -1.0), torch.ones(1, 1), torch.zeros(1)
    costs = [grpo_loss(old + d, old, old, none, real, settings).item() for d in (0, 0.5, 1, -1)]
    assert costs[0] == 0
    assert 0 < costs[1] < costs[2]
    assert costs[3] > 0


def test_log_probabilities_ignore_padding(small):
    model, words, _ = small
    prompts = pad_prompts([words.prompt("red tent")])
    short = torch.tensor([words.program(["type:tent"])])
    padded = torch.cat([short, torch.zeros(1, 4, dtype=torch.long)], 1)
    a = token_log_probs(model, prompts, short).sum()
    assert torch.allclose(a, token_log_probs(model, prompts, padded).sum(), atol=1e-5)


def test_it_can_learn_a_handful_of_examples_by_heart(small):
    model, words, searches = small
    pairs = [(words.prompt(s.text), words.program(s.meant.to_tokens())) for s in searches[:8]]
    learn_examples(model, pairs, 150, 0, lr=3e-3, batch=8)
    written = rows(generate(model, pad_prompts([p for p, _ in pairs]), words.index["<end>"]))
    assert written == [q for _, q in pairs]


def test_grpo_learns_a_word_from_outcomes_alone():
    """Nobody tells the model what 'stompers' means. It only sees which guesses brought boots."""
    torch.manual_seed(1)
    words = Vocabulary.from_log(["boots", "tent", "stompers"] * 3)
    model = TinyGPT(Shape(len(words), width=32, layers=1, heads=2))
    known = [(words.prompt(t), words.program([f"type:{t}"])) for t in ("boots", "tent")]
    learn_examples(model, known, 60, 0, lr=3e-3, batch=8)
    wanted = Judge(SHOP).results(Filter(type="boots"))
    feedback = [Feedback(words.prompt("stompers"), wanted)]
    settings = GrpoSettings(steps=60, searches=4, tries=16, lr=3e-3, temperature=2.0)
    train_grpo(model, feedback, known, words, Judge(SHOP, strict), settings, 0)
    end = words.index["<end>"]
    answers = rows(
        generate(model, pad_prompts([words.prompt(w) for w in ("stompers", "tent")]), end)
    )
    assert [words.decode(a) for a in answers] == [["type:boots"], ["type:tent"]]
