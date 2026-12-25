# 🗜 Customs Model Quantisation

Shrinks a small language model that reads messy invoice lines and writes the **customs code and country of origin**, from 2.3 MB to **276 KB**, with no measurable loss of accuracy. The compression method (GPTQ), the bit packing and the engine that runs the result are all written from scratch in NumPy, and everything is compared with a simple baseline, **which wins**.

```text
floral print poly duvet cvoer made in china   →   630222, CN
```

The invoice lines are synthetic. The codes are real HS 2022 headings, but this is a demonstration and not customs advice.

## 🏛 Architecture

```mermaid
flowchart LR
    L[Messy invoice lines] --> T[Train a tiny GPT<br/>32 bits per weight]
    T --> Q[Pack it<br/>rounding or GPTQ, 2 to 8 bits]
    L -- example lines --> Q
    Q --> F[(276 KB model<br/>with checksum)]
    F --> A[Answer and confidence]
    A --> G{Known goods?<br/>Sure enough?}
    G -- yes --> OK[Accept]
    G -- no --> H[Send to a person]
```

Method, decisions and limits: [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

**Role focus:** Machine Learning Engineer · **Stack:** Python, NumPy (GPTQ, bit packing and GPT inference from scratch), PyTorch (training only), scikit-learn (baseline), pytest + Hypothesis

## 🧩 The problem

Goods crossing the UK border need a commodity code, and somebody has to get there from `24x womens merino wool trousers navy`. A depot wants help on a handheld scanner that may have no signal, so the model has to be small enough to send out and store.

Making a model smaller is easy. Knowing what broke is harder. Average accuracy can stand still while individual answers change, and those are the ones that come back as a query from customs.

## ✨ Features

* **GPTQ from scratch,** tested against the slow textbook definition.
* **Any width from 2 to 8 bits,** packed end to end, with a different width for each layer where that pays.
* **A width budget:** measure how far each layer drifts from the full model when squeezed, then cut where it costs least.
* **Scores that show harm:** answers changed, right answers broken, codes that do not exist, and how many lines can go through unchecked.
* **A model you can run now.** It is in the repository and runs on NumPy alone.
* **A way out.** Unsure answers, and goods it has never met, go to a person. Damaged files are refused.

## 🚀 Quick start

```bash
pip install -e ".[dev]"
customs-quant ask
customs-quant ask "12 pcs mens cotton chinos navy made in vietnam"
```

To rebuild everything (about five minutes to train, then ten or more for the comparison):

```bash
pip install -e ".[dev,torch]"
customs-quant train
customs-quant sweep
```

## 📊 Key insights

Measured on 4,000 tidy and 4,000 messy lines. Messy means more typos, more red herrings and brand names never seen in training.

| Model | Size | Exact, tidy | Exact, messy | Answers changed, messy |
|---|---|---|---|---|
| Full, 32 bits | 2,388 KB | 97.3% | 97.4% | |
| Rounded, 4 bits | 384 KB | 97.1% | 97.2% | 0.6% |
| GPTQ, 4 bits | 384 KB | 97.4% | 97.3% | 0.4% |
| Rounded, 3 bits | 312 KB | 97.0% | 97.0% | 1.6% |
| GPTQ, 3 bits | 312 KB | 97.1% | 97.3% | 1.1% |
| **GPTQ, mixed widths (shipped)** | **276 KB** | **97.2%** | **97.6%** | **1.0%** |
| Rounded, 2 bits | 240 KB | 95.0% | 93.0% | 6.2% |
| GPTQ, 2 bits | 240 KB | 96.6% | 96.7% | 2.5% |
| *Linear baseline, 8 bits* | *361 KB* | *99.8%* | *99.2%* | |
| *Linear baseline, 32 bits* | *5,781 KB* | *99.7%* | *99.4%* | |

Sizes are for the weights and the scales needed to read them. The shipped file is 290 KB on disk.

![Exact answers against size: the packed models sit level with the full model at a fraction of the size, and both linear baselines sit above them](docs/size-against-accuracy.png)

**1. For this job, do not ship the language model.** Counting runs of letters and fitting a linear model is 1.8 points better on messy lines than even the full model (95% interval 1.2 to 2.3), at a size close to the packed one. The deciding words here come from a short list, and that suits it perfectly. The compression results are the useful part.

**2. The shipped model is 8.6 times smaller and no worse.** The difference on messy lines is +0.1 points, with a 95% interval of −0.1 to +0.4.

**3. How you round matters most when bits are few.** At two bits, plain rounding loses 4.4 points on messy lines and GPTQ loses 0.8.

![Answers changed against bits: rounding and GPTQ are close at four bits, but at two bits rounding changes 6.2 percent and GPTQ 2.5 percent](docs/changed-answers.png)

**4. A sensible idea made things worse.** Choosing each group's range to give the smallest error in the *weights* took two-bit rounding from 93.0% down to 84.9%. Close weights are not the same thing as close answers.

**5. Layers are not equal.** At two bits the first attention layer drifts about 100 times as far as the least sensitive ones.

![Table of drift by layer and width: the first attention layer is the most sensitive, and the last layers barely move](docs/layer-drift.png)

**6. GPTQ needed very few examples.** Four lines did as well as 1,024 at three bits.

## 📟 Example output

From `customs-quant ask`, including a mistake:

```text
24x womens merino wool trousers navy made in italy
  620461  trousers (women, wool), origin IT, 99.8% sure: accept
lthr wallet black gift box coo in
  420232  wallet (textile), origin IN, 99.6% sure: accept
5kg sack green tea shipped via germany
  090220  tea (green, bulk), origin not stated, 98.5% sure: accept
floral print poly duvet cvoer made in china
  630222  duvet cover (printed, synthetic), origin CN, 94.1% sure: send to a person, not sure enough
assorted garden tools
  640411  trainers (textile), origin not stated, 98.9% sure: send to a person, goods not recognised
```

* **The wallet is wrong, and the model is sure of it.** `lthr` is leather, so it should be 420231. The full 32-bit model makes the same mistake, so compression did not cause it.
* **The garden tools show why there is a second check.** The model calls them trainers with 98.9% confidence. A plain search for a product name stops that. It caught 28 of 30 lines for goods outside the list, and sent back 0.8% of good tidy lines and 1.9% of good messy ones.

An answer takes about 3 ms on a laptop. Rebuilding the weights for every call, to save memory, takes 26 ms.

## 🏗 Project structure

```text
src/customs_model_quantisation/
  tariff.py  data.py  vocab.py     Goods, invoice lines, letters
  model.py  train.py               The GPT in NumPy, and its training in PyTorch
  quantise.py  packed.py           Rounding, GPTQ, bit packing
  compress.py  store.py            Whole models, width budget, files
  evaluate.py  baseline.py         Scores, intervals, the linear baseline
  experiment.py  charts.py         The comparison and its figures
  guard.py  cli.py                 Known-goods check, command line
artifacts/                         The shipped model and the measurements
```

## 🎯 Skills demonstrated

* **Model compression:** GPTQ, grouped scales, mixed widths and bit packing, understood well enough to write and test.
* **Honest evaluation:** a baseline of similar size, paired intervals, separate data for each choice, and a result that goes against the project.
* **Looking past accuracy:** changed answers, confidence thresholds and goods the model has never seen.
* **Deployment sense:** a small file with a checksum, no deep-learning library at run time, and a person for the doubtful cases.

## 🧪 Running tests

```bash
pytest -q
```

60 tests, including property tests that packing loses nothing, GPTQ against its slow definition, and damaged model files. One needs PyTorch and is skipped without it.

## 📄 License

[MIT](LICENSE)
