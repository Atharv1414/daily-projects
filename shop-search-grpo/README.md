# 🏔️ Larkrigg Search: Learning From What Shoppers Kept

An outdoor shop wants its search box to understand *"stompers anything but Kestrel for the rain"*. Staff labelled 400 searches, all in tidy everyday words. Nobody labelled the slang. But the shop has 8,000 searches where it knows **which products the shopper ended up happy with**. This project trains a tiny language model on that, with reinforcement learning (GRPO) written from scratch, and compares it fairly with simpler ways. Exactly right answers go from **33% to 88%**, and the best recipe is not the fashionable one on its own.

Larkrigg, its products and its shoppers are made up.

![Bar chart: phrase book 34%, labels only 33%, GRPO 78%, keep what worked 83%, keep then GRPO 88%, every search labelled 99%](reports/methods.png)

## 🏛 Architecture

```mermaid
flowchart LR
    LOG[8,000 searches] -->|read, no labels| M0[Tiny GPT<br/>245k parameters]
    LAB[400 labelled searches] --> M1[Starting model]
    M0 --> M1
    M1 --> TRY[Try 8 to 16 filters<br/>for each search]
    TRY --> SHOP[Run them on the shop]
    OUT[What the shopper<br/>was happy with] --> R[Reward]
    SHOP --> R
    R -->|copy the ones that worked| K[Keep what worked]
    K -->|better or worse than<br/>its own group?| G[GRPO]
    G --> N[NumPy model<br/>461 KB, 1.5 ms]
    N --> LIM[Limits: only typed prices,<br/>no guessing at unknown words]
```

Design decisions, trade-offs and limitations are in [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

**Role focus:** Machine Learning Engineer · **Stack:** Python, PyTorch (training only), NumPy (serving), matplotlib, pytest + Hypothesis

## 🧩 The problem

Turning a search into filters is easy to label badly and expensive to label well. The labels show how *staff* talk. Shoppers say "gents", "quid", "bivvy" and "that keeps the wet out". Results-based feedback is free, but it never says what the right filter was, only whether the products were right, and 10% of it is wrong because people leave with something else.

So: how far can a model get from outcomes alone, and which way of learning from them is best?

## ✨ Features

* **GRPO from scratch:** group-relative advantages, clipped updates, a KL leash and rehearsal of the labelled examples, in about 150 lines.
* **A fair fight.** Every method that learns from outcomes gets the same 204,800 tries. Settings were chosen on separate searches.
* **A strong baseline.** The hand-written phrase book is right on 100% of everyday wording.
* **Judged on results, not text.** Filters in a different order that show the same products count as right.
* **A reward-hacking experiment,** to show what a careless reward does.
* **Serving without PyTorch:** the model rewritten in NumPy, tested against the original, with the trained weights in the repository.
* **Limits the model cannot break:** it can only use a price the shopper typed, and it says so when most of the words are new to it.

## 🚀 Quick start

```bash
cd shop-search-grpo
pip install -e ".[dev]"
shop-search demo
shop-search search "scarlet anorak for my wife no more than 150"

pip install -e ".[train]"   # only to train again
shop-search study           # every method, three seeds: about 40 minutes on a laptop CPU
```

Training the best model once takes about 75 seconds.

## 📟 Example output

From `shop-search demo`:

```text
'scarlet anorak for my wife no more than 150'
  filters     type: jacket · colour: red · person: women · max: 150
  from        model, confidence 1.00
  phrase book nothing recognised
  products    5
     Quill red jacket (women), £145, 3.9 stars

'stompers anything but kestrel for the rain'
  filters     type: boots · not brand: kestrel · waterproof: True
  from        model, confidence 1.00
  phrase book brand:kestrel
  products    39
     Norrland green boots (men), £130, 3.6 stars, waterproof

'ultralight shelter less than 200 quid'
  filters     type: tent · max: 200 · light: True
  from        model, confidence 0.99
  phrase book nothing recognised
  products    16
     Brack orange tent, £200, 4.5 stars, light

'waterproof jacket under 120 pounds'
  filters     type: jacket · max: 120 · waterproof: True
  from        model, confidence 1.00
  phrase book type:jacket max 1 2 0 waterproof
  products    8
     Quill green jacket (women), £105, 3.8 stars, waterproof

'gents strides on a shoestring avoid vardy'
  filters     type: trousers · not brand: vardy · person: men
  from        model, confidence 1.00
  phrase book brand:vardy
  products    58
     Summerhowe grey trousers (men), £40, 3.8 stars, waterproof

'something nice for a picnic'
  filters     none
  from        not understood, confidence 0.00
  new words   something, nice, picnic
  phrase book nothing recognised
  products    0
```

The fifth answer is **wrong**: it missed "on a shoestring", and it was certain. That is a real weakness, described below.

## 📊 Key insights

3,000 test searches, average of three training runs. "Loose" searches, 72% of the total, have at least one phrase the staff never labelled.

| Method | Exactly right | Everyday words | Loose words | Training |
|---|---|---|---|---|
| Phrase book, no learning | 33.8% | **100%** | 8% | – |
| 400 labels | 33.0% | 77% | 16% | – |
| 400 labels, trained longer | 32.4% | 86% | 12% | 22 s |
| GRPO | 78.0% | 95% | 71% | 124 s |
| Keep what worked | 82.8% | 96% | 78% | 52 s |
| **Keep what worked, then GRPO** | **87.8%** | 96% | **84%** | 57 s |
| *All 8,000 searches labelled (the ceiling)* | *99.1%* | *100%* | *99%* | *22 s* |

1. **Outcomes teach words that nobody labelled.** GRPO gains 45.6 points over training longer on the labels (95% interval 43.1 to 48.5).
2. **The simple method beats GRPO on its own,** by 4.9 points (2.8 to 7.4) in less than half the time. It copies only tries that were *exactly* right, which also filters out most bad feedback.
3. **Together they are better than either,** by another 5.0 points (3.3 to 6.8). Copying finds the new words quickly. GRPO then learns from near misses, which copying throws away.
4. **Labels are still worth more.** If somebody will label 8,000 searches, do that.
5. **On everyday words the phrase book still wins.** A real shop should keep it for searches it fully recognises.

![Dot plot: every method is good at everyday words; only those that learn from outcomes are good at loose words](reports/wording.png)

**Bad feedback.** With half of the outcomes wrong, keeping what worked still gets 80% and GRPO falls to 70% (one training run at each level).

![Line chart: as feedback gets worse, keep what worked falls from 85% to 80% and GRPO from 78% to 70%](reports/noise.png)

**A bad reward.** Paid only for *including* the right products, GRPO learned to show nearly everything. Its reward rose from 0.64 to 0.86 and recall reached 98%, while exactly right answers fell from 32% to **0.5%** and a typical answer grew from 16 products to 157. The training curve looked excellent.

**Limits that help, and one that did not.** Allowing only typed prices lifts the shipped model from 86.8% to **88.9%**. Handing unsure answers to the phrase book did not help at any level. The model is over-confident: 93% of its answers claim more than 95% certainty, and 9% of those are wrong. Requests for well-reviewed products are its weakest spot, at 68%.

## 🏗 Project structure

```text
src/shop_search_grpo/
  catalogue.py  filters.py   the shop, and the small filter language
  searches.py   rules.py     made-up shoppers, and the phrase book
  tokens.py     network.py   words to numbers, and the GPT in PyTorch
  batches.py    supervised.py  sampling, and learning from labels
  reinforce.py  rewards.py   GRPO, keep what worked, and what counts as good
  evaluate.py   experiment.py  scores with intervals, and the whole study
  serve.py      weights/     the NumPy model and its limits
  charts.py     cli.py
reports/        results.json and the charts
tests/          53 tests
```

## 🎯 Skills demonstrated

* **Post-training language models:** GRPO, rejection sampling and supervised fine-tuning, implemented and compared.
* **Experiment design:** equal budgets, a validation set, three seeds, paired intervals that resample both seeds and searches, a ceiling and a strong baseline.
* **Reward design,** with a measured example of it going wrong.
* **Taking a model to production:** no PyTorch at run time, constrained decoding, and a clear "not understood".
* **Saying when the simple way wins.**

## 🧪 Running tests

```bash
pytest -q
```

53 tests. The nine that train are skipped if PyTorch is not installed. One of them teaches a small model what "stompers" means from outcomes alone.

## 📄 License

MIT. See [LICENSE](LICENSE).
