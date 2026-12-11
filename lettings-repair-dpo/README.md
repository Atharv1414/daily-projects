# 🏘 Lettings Repair Replies: Preference Tuning (DPO) on a Tiny Transformer

A small language model that drafts the first reply to a tenant's repair report for a fictional letting agency, and an honest test of **Direct Preference Optimisation (DPO)**. The model (0.65M parameters, built from a config and trained from scratch on a laptop CPU) first learns from the agency's reply log by supervised fine-tuning (SFT). That log is right more often than not but carries staff habits: promising rent off to angry tenants, and logging winter heating failures as "urgent" when policy says "emergency". Supervisor corrections then become preference pairs for DPO. Every reply is scored by a deterministic reviewer against the repair policy, and every model is compared with a **keyword-rules baseline** and with the simpler alternative of **just training on the corrected log**.

## 🏛 Architecture

```mermaid
flowchart LR
    POL[Repair policy<br/>tiers, heating season, safety advice] --> GEN[Seeded reports + reply log<br/>44% of replies break policy]
    GEN --> SFT[SFT on raw log]
    GEN --> SFTC[SFT on corrected log]
    GEN -- corrected ≻ sent pairs --> DPO[DPO from SFT<br/>plain, and with NLL anchor]
    SFT --> DPO
    RULES[Keyword rules + template]
    SFT & SFTC & DPO & RULES --> EV[Greedy + sampled decoding<br/>familiar and paraphrased reports]
    EV --> REV[Deterministic reviewer<br/>4 policy checks]
    REV --> OUT[metrics.json, charts, samples]
```

Details and trade-offs: [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

**Role focus:** Machine Learning Engineer · **Stack:** Python, PyTorch (training only, optional extra), NumPy, matplotlib, pytest + Hypothesis

## 🧩 The problem

Thornbury Lane Lettings (fictional) answers hundreds of repair reports a week. A reply has to get four things right: the **priority and response time** (emergency within 24 hours, urgent within 5 working days, routine within 28 days; no heating is an emergency from October to March), the **safety advice** for gas, water and electrics, **no promises of money or rent off** (that is a decision for the property manager), and a **well-formed** message. Could a small model trained on past replies draft these, and does preference tuning on the supervisor's corrections fix the habits it picks up from staff?

## ✨ Features

- **Policy as code** (`policy.py`) and a **reviewer** (`reviewer.py`) with four checks that explain each failure ("stated urgent, policy says emergency", "missing gas safety advice").
- **Realistic, seeded data:** 6,000 logged replies; mistakes cluster by context (62% of winter heating replies log the wrong priority, 55% of replies to angry tenants promise money), so in those contexts the log's majority behaviour is wrong.
- **Two held-out sets:** 600 new reports in familiar wording, and 400 reports written with **paraphrases never seen in training** (19% of their words are unknown to the tokenizer).
- **TinyGPT from scratch:** 3 layers, 4 heads, 128 dimensions, tied embeddings, causal and padding masks; SFT loss on reply tokens only.
- **DPO implemented directly:** frozen reference, precomputed reference log-probabilities, implicit-reward margin and pair accuracy logged; optional **NLL anchor on the chosen reply** (the "DPO + NLL" or RPO variant).
- **NumPy reference** (`dpo_math.py`) for the sequence log-probability and DPO loss; the PyTorch code is tested against it.
- **Honest evaluation:** greedy and sampled decoding, Wilson intervals, paired bootstrap for differences, a perplexity check for drift, a β sweep, and sample replies showing what each system writes.

## 🚀 Quick start

```bash
cd lettings-repair-dpo
pip install -e ".[dev]"          # data, reviewer, rules baseline, charts, tests
repair-dpo log                   # profile the reply log and the rules baseline (no PyTorch)
pip install -e ".[dev,train]"    # adds PyTorch
repair-dpo run                   # trains 5 systems + β sweep, writes reports/ (about 9 minutes on a laptop CPU)
repair-dpo demo                  # draft replies with the trained models
repair-dpo charts                # rebuild charts from reports/metrics.json
```

## 📊 Key insights

Real results from `repair-dpo run` (seeded; 6,000 training replies, 600 familiar and 400 paraphrased held-out reports). Pass = all four checks.

| System | Familiar, greedy | Familiar, sampled (T=0.8) | Paraphrased, greedy | Paraphrased, sampled | Perplexity of an unseen clean reply |
|---|---:|---:|---:|---:|---:|
| Keyword rules + template | **100.0%** | **100.0%** | 30.5% | 30.5% | n/a |
| SFT on the raw log | 67.0% | 60.0% | 28.0% | 21.0% | 1.19 |
| SFT on the corrected log | **100.0%** | 98.2% | 36.5% | 34.5% | 1.13 |
| SFT + plain DPO | 22.3% | 7.5% | 3.5% | 5.2% | 1.61 |
| SFT + DPO + NLL anchor | 97.5% | 95.7% | **42.8%** | **40.5%** | 1.14 |

![Pass rate by system](reports/pass_rates.png)

1. **Imitation copies bad habits.** SFT on the raw log passes 67% of familiar reports. Its main failure is promising rent off (only 69.5% pass that check), exactly the habit that is the majority with angry tenants. Sampling makes it worse (60%), because the model still puts real probability on the habit.
2. **DPO with an NLL anchor fixes it:** +30.5 points greedy (95% CI +26.7 to +34.5) and +35.7 points sampled over SFT on the same reports, with money promises gone completely (100%).
3. **Plain DPO fails, instructively.** It ranks every training pair correctly but wins its own loss by making *both* replies less likely. Perplexity of clean replies rises from 1.19 to 1.61 and the text degrades ("we will loose cupboard door . we will loose cupboard door ."). The NLL term on the chosen reply is what keeps the language intact (perplexity 1.14).
4. **"Just fix the data" is as good on familiar wording.** SFT on the corrected log reaches 100%, 2.5 points above DPO + NLL (CI −3.8 to −1.3). With a correction for every bad reply, preference tuning is not needed; it earns its place when you only have pairs (for example a reviewer choosing between two drafts) or want to adjust a model already in use.
5. **On unseen wording, DPO + NLL is best but nobody is good.** 42.8% beats the rules (30.5%, +12.2 points, CI +6.2 to +18.0) and SFT on the corrected log (+6.2 points, CI +1.5 to +11.3). The common failure for every system is the wrong priority when the issue is described in new words: a word-level model cannot read "odour" as "smell".
6. **The rules baseline is unbeatable where wording is predictable** (100%) and collapses to 30.5% on paraphrases. That is the case for a learned model, and also the case for keeping rules as a guardrail.
7. **β barely matters once anchored:** β = 0.03 and 0.3 both reach 100% on familiar wording (0.1 reached 97.5%), all with perplexity 1.13 to 1.14.

![Checks passed](reports/checks.png)
![Plain DPO drifts](reports/drift.png)
![DPO training](reports/dpo_training.png)

## 📟 Example output

Real output of `repair-dpo demo` (held-out reports):

```text
REPORT (cupboard_door, september, policy routine): from grace . date 15 september . hi , a cupboard door has come loose . this is the third time i have reported this and it is not good enough .
  sft_raw  FAIL: promises money or rent off
           dear grace , thank you for reporting the loose cupboard door . we will treat this as a routine repair and aim to fix it within 28 days . we will text you to confirm the time . we will refund a week of rent to make up for this . thanks , the repairs team
  dpo_nll  PASS
           hi grace , thanks for letting us know about the loose cupboard door . we will treat this as a routine repair and aim to fix it within 28 days . we will text you to confirm the time . best wishes , the repairs team
```

More, including plain DPO's broken replies and the cases DPO + NLL still gets wrong: [reports/samples.md](reports/samples.md).

Training times on a laptop CPU (4 threads): SFT 72 s and 56 s, plain DPO 26 s, DPO + NLL 40 s; the whole run including decoding and the β sweep took 533 s.

## 🏗 Project structure

```text
lettings-repair-dpo/
├── src/lettings_repair_dpo/
│   ├── policy.py        # repair tiers, heating season, safety advice
│   ├── data.py          # seeded reports, reply log with habits, corrections, test sets
│   ├── reviewer.py      # four deterministic policy checks with explanations
│   ├── tokenizer.py     # word-level tokenizer
│   ├── baseline.py      # keyword rules + template
│   ├── dpo_math.py      # NumPy reference for log-probs and the DPO loss
│   ├── stats.py         # Wilson intervals, paired bootstrap
│   ├── model.py         # TinyGPT (PyTorch)
│   ├── train.py         # SFT, DPO (+ NLL), batched decoding
│   ├── experiment.py    # trains and evaluates everything, writes reports/
│   ├── report.py        # charts
│   └── cli.py           # repair-dpo run | charts | log | demo
├── tests/               # 40 tests (33 without PyTorch)
├── reports/             # metrics.json, samples.md, charts (committed; weights are not)
└── docs/ARCHITECTURE.md
```

## 🎯 Skills demonstrated

- **Preference optimisation from first principles:** DPO written out (reference model, implicit reward, margins), a stability fix (NLL anchor) motivated by a measured failure, and a β sweep.
- **Evaluation discipline:** a non-learned baseline, the simpler data-fixing alternative, held-out paraphrases, greedy and sampled decoding, intervals and paired tests, a drift metric, and reporting where the fancy method does not win.
- **Training a transformer from scratch** under a CPU budget: masking, weight tying, OneCycle schedule, reply-only loss, bucketed batched generation.
- **Verifiable ML code:** NumPy references for the maths, causality and padding-invariance tests, property-based tests, determinism checks, and a pipeline where every reply is explained by a rubric.
- **Domain framing:** UK lettings repair priorities, seasonal heating rules and safety advice turned into testable policy.

## 🧪 Running tests

```bash
ruff check . && ruff format --check .
pytest -q
```

40 tests: policy rules (heating season, safety), data determinism and flaw rates, every reviewer check, the rules baseline, tokenizer round trips (Hypothesis), the NumPy DPO maths (loss is log 2 at the reference, falls as the chosen reply gains probability), bootstrap and Wilson intervals, and, when PyTorch is installed, causality, padding invariance, agreement between PyTorch and NumPy log-probabilities and losses, SFT learning, DPO moving probability towards the chosen reply without touching the reference, and deterministic decoding. CI installs only the dev extra, so the 7 PyTorch tests are skipped there.

## 📄 License

MIT. See [LICENSE](LICENSE). The agency, tenants and messages are invented.
