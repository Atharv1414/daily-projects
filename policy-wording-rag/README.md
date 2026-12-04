# 📜 Point-in-Time Policy Wording RAG

A retrieval-augmented question-answering system for insurance claims handlers that answers from **the policy wording
in force on the date of loss**. Insurers re-issue wordings every year or so with the same clauses and different
numbers, and ordinary RAG picks whichever edition it happens to retrieve. This system reads the date from the
question, searches only that edition, cites the clause, checks the citation, asks for the date when editions disagree,
and refuses when the wording is silent. It is evaluated against naive RAG on held-out questions written in everyday
language.

## 🏛 Architecture

```mermaid
flowchart LR
    Q[Question] --> D[Date of loss → edition in force]
    D --> S[BM25 + LSA, fused, filtered to that edition]
    S --> G{Enough evidence?}
    G -- no --> R[Refuse]
    G -- yes --> A[Answer sentence + citation]
    A --> K[Citation check: real clause, right edition, amounts stated]
    Q -. no date .-> C[Compare editions → answer or ask for the date]
```

Full design, trade-offs and limitations: [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md)

**Role focus:** Machine Learning Engineer · **Stack:** Python, NumPy (BM25, LSA via SVD and reciprocal rank fusion
written from scratch), matplotlib, pytest + Hypothesis, Ruff

## 🧩 The problem

"My pipe burst on 14 June 2024: what's my excess?" The answer depends on which edition of the wording applied on
14 June 2024. Larkspur Home Insurance (fictional) has four editions; the escape-of-water excess went £350 → £500 →
£500 → £750, the storm definition dropped from 55 to 50 mph in 2026, the unoccupancy limit from 60 to 45 days in 2025.
Answering from the wrong edition means paying the wrong amount on a claim, and the Financial Ombudsman will apply the
wording that was actually in force.

## ✨ Features

- **Four dated editions** of a 39-to-41-clause UK home insurance wording (generated, also written out as Markdown in
  `data/wordings/` and parsed back with a round-trip test), with 13 facts that change or stay the same.
- **Date understanding**: 03/04/2025 (UK order), 2025-04-03, 3 April 2025, April 3rd, 2025, "in April 2025".
- **Edition routing**: only the wording in force is searched; losses before the first edition are refused.
- **Retrieval written out**: BM25, LSA (TF-IDF + SVD), reciprocal rank fusion, clause chunks vs fixed windows, a lay
  glossary, and a reader re-rank.
- **No date given**: answers if every edition agrees, otherwise lists each edition's answer by period and asks.
- **Refusal** when the wording is silent, with the threshold calibrated on dev questions only.
- **Citation checker**: every citation must exist, be from the edition in force, and contain every amount quoted.
- **Evaluation harness**: 510 questions, dev/test split by template, five systems, JSON + Markdown reports, charts.

## 🚀 Quick start

```bash
pip install -e ".[dev]"
policy-rag ask "A pipe under my sink split on 14/06/2024. How much do I have to pay towards the claim myself?"
policy-rag ask --naive "What wind speed counts as a storm on 01/02/2026?"
policy-rag eval          # writes reports/ and docs/*.png
policy-rag corpus        # writes the four wordings as Markdown
```

## 📟 Example output

Real output from `policy-rag ask`:

```
[answer] The excess for escape of water claims is £500. (wording LHI-HOME-2024, for losses from 1 Apr 2024 to 31 Dec 2024) [LHI-HOME-2024§3.2]
citations: LHI-HOME-2024§3.2 -> checked
```

No date, and the editions differ:

```
[clarify] It depends on when the loss happened. What was the date of loss?
- Losses from 1 Apr 2023 to 31 Mar 2024: The excess for escape of water claims is £350. [LHI-HOME-2023§3.2]
- Losses from 1 Apr 2024 to 31 Dec 2024: The excess for escape of water claims is £500. [LHI-HOME-2024§3.2]
- Losses from 1 Jan 2025 to 31 Jan 2026: The excess for escape of water claims is £500. [LHI-HOME-2025§3.2]
- Losses from 1 Feb 2026 to now: The excess for escape of water claims is £750. [LHI-HOME-2026§3.2]
```

The same storm question on 1 February 2026, point-in-time vs naive RAG:

```
[answer] Storm means a period of violent weather with wind speeds of at least 50 mph, ... [LHI-HOME-2026§1.6]
citations: LHI-HOME-2026§1.6 -> checked

[answer] Storm means a period of violent weather with wind speeds of at least 55 mph, ... [LHI-HOME-2023§1.5]
citations: LHI-HOME-2023§1.5 -> FAILED ... ungrounded=('55 mph', '25 mm', '30 cm', '24 hours')
```

The naive answer is from the 2023 edition, and its fixed-size chunk started in the clause before, so the checker
rejects the citation.

## 📊 Key insights

![Value accuracy by system](docs/value_accuracy.png)

Held-out **test** questions (unseen templates and date formats, everyday wording), from `reports/evaluation.md`:

| System | Right value | Right when it answers | Citation checks pass | No-date handled | Off-topic refused | Pre-2023 refused | False refusals | Hit@1 | Hit@5 |
|---|---|---|---|---|---|---|---|---|---|
| naive RAG (windows, BM25, no dates) | 19% | 19% | 7% | 4% | 0% | 0% | 0% | 12% | 53% |
| hybrid, no dates | 27% | 35% | 12% | 4% | 100% | 31% | 23% | 12% | 60% |
| point-in-time, BM25 only | 57% | 74% | 57% | 54% | 100% | 100% | 23% | 54% | 94% |
| point-in-time, window chunks | 58% | 79% | 35% | 58% | 100% | 100% | 27% | 72% | 94% |
| point-in-time hybrid (full) | 57% | 74% | 57% | 54% | 100% | 100% | 23% | 52% | 93% |

On **dev** (the templates the refusal threshold was tuned on) the full system gets 88% right, 100% when it answers.

What the numbers say:
- **Edition routing is the whole game.** It takes the right-value rate on unseen questions from 19% to 57% and
  citation pass rate from 7% to 57%. Hit@5 for the right clause *in the right edition* goes from 53% to 93%.
- **When it answers a dated question, it never uses the wrong edition.** Every remaining error is either a retrieval
  miss on a paraphrase (42 of 208 test questions, e.g. "water came through the kitchen ceiling" retrieving trace and
  access) or a refusal (48 of 208).
- **The dense retriever adds nothing here**: BM25 alone scores the same as the hybrid. About 40 clauses per edition is too
  little text for LSA; that is a result, not a bug, and it is why the next step is a pretrained embedding model.
- **Fixed windows rank better but cite worse**: 72% vs 52% hit@1, but only 35% of their answers pass the citation
  checker against 57% for clause chunks.
- **Dev flatters**: 88% on dev vs 57% on test. The gap is everyday language, which is why the split exists.

**Honest caveat on refusals.** The first refusal rule (share of question words found in the clause) refused 99% of
test questions after tuning on dev. It was replaced by summed IDF of matched terms (still calibrated on dev only), so
the test set was not blind for that one design choice. The off-topic refusal rate rests on 8 test questions.

![Full system dev vs test](docs/full_system_dev_vs_test.png)

## 🏗 Project structure

```
policy-wording-rag/
├── src/policy_wording_rag/
│   ├── corpus.py       # editions, clauses, facts that change; Markdown write/read
│   ├── text.py         # tokeniser, stemmer, amounts, lay-word glossary
│   ├── chunking.py     # clause chunks and fixed windows
│   ├── retrieval.py    # BM25, LSA, reciprocal rank fusion, edition filter
│   ├── temporal.py     # date-of-loss parsing
│   ├── answer.py       # routing, evidence-based refusal, reader re-rank, clarify
│   ├── citations.py    # citation checker
│   ├── questions.py    # dev/test question generator with gold answers
│   ├── evaluate.py     # metrics, systems, dev-only calibration
│   ├── report.py       # JSON, Markdown and charts
│   └── cli.py          # policy-rag ask | eval | corpus
├── data/wordings/      # the four editions as Markdown
├── reports/            # metrics.json, evaluation.md
├── docs/               # ARCHITECTURE.md, charts
└── tests/              # 47 tests
```

## 🎯 Skills demonstrated

- **RAG engineering without a framework:** every retrieval step written out and tested (BM25, LSA, RRF, chunking,
  query expansion, re-ranking), so each can be measured and swapped.
- **Evaluation discipline:** a held-out split by template, retrieval metrics against edition-specific gold clauses,
  ablations, a naive baseline beside the system, and a calibration step that provably sees dev only.
- **Reporting failures:** a refusal rule that collapsed on unseen data, a dense retriever that didn't help, and a
  dev/test gap, all written up with numbers.
- **Safety for a regulated answer:** refusing out-of-scope questions and pre-cover dates, asking instead of guessing,
  and machine-checked citations that block ungrounded amounts.
- **Domain modelling:** UK home insurance wording, editions with effective dates, and how claims are decided.

## 🧪 Running tests

```bash
ruff check . && ruff format --check .
pytest -q
```

## 📄 License

MIT. Larkspur Home Insurance and its wording are fictional.
