# 🎓 Course Handbook GraphRAG: Multi-Hop Answers with a Knowledge Graph

A retrieval-augmented question-answering system for a university course handbook, built to answer the questions plain RAG gets wrong: the ones that need more than one passage. "Where is the office of the convenor of the prerequisite of HIS6091?" needs the module page, the prerequisite's page and the staff directory, and none of those pages mentions the others' key words. The system extracts a **knowledge graph** from the handbook text, **plans** each question as a path of relations, **walks the graph** to collect exactly the passages behind each hop, and answers with **checked citations**, or refuses and says which link was missing. It is measured against flat BM25 and an IRCoT-style iterative BM25 on held-out questions about departments it was never tuned on.

## 🏛 Architecture

```mermaid
flowchart LR
    H[Handbook passages<br/>184, varied prose] --> X[Rule-based extractor<br/>1,204 facts]
    X --> G[(Knowledge graph<br/>387 nodes, 15 relations,<br/>staff alias table)]
    Q[Question] --> P[Planner<br/>nested cues → relation path]
    P --> GR[Graph retriever<br/>link entity, walk path,<br/>BM25 fills the budget]
    G --> GR
    GR --> R[Reader<br/>follows the path through<br/>retrieved passages only]
    R --> A[Answer + citations<br/>or a refusal with the missing link]
    A -.optional.-> L[Claude phrases it;<br/>citations re-checked]
```

Details, decisions and trade-offs: [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

**Role focus:** Machine Learning Engineer · **Stack:** Python, NumPy (BM25 from scratch), rule-based information extraction, knowledge graph, question decomposition, paired bootstrap, matplotlib; optional Claude (Anthropic SDK) behind an `LLMClient` protocol

## 🧩 The problem

Students ask chained questions: who runs the module I need before this one, where is their office, what mark do I need to pass this level 7 module. A handbook answers all of them, but never in one place. Flat top-k retrieval finds the page that matches the question's words (the module page) and misses the pages one or two links away. Bigger k does not fix it, because the missing pages share no words with the question. The question for this project: **how much does graph-guided retrieval actually buy over a strong iterative baseline, measured honestly on questions it was not tuned on, and where does it still fail?**

## ✨ Features

* **A synthetic handbook with an answer key**: Northfold University (fictional), 8 departments, 120 modules with prerequisite chains, 32 staff, 16 programmes and 8 assessment regulations, written as 184 passages in deliberately varied prose: prerequisites named by code or only by title, staff named in full or as "Dr Surname", and two phrasings the extractor was **never written for** (about 1 in 10 prerequisite sentences and some "Professor X" mentions), so extraction is not perfect by construction.
* **Fact extraction with a measured error rate**: 1,204 facts at precision 1.000 and recall 0.993 against the world's ground truth. Every miss is one of the two drifted phrasings.
* **Knowledge graph and alias table**: module, person, department, programme and regulation nodes; "Dr Okafor" resolves to the full directory entry.
* **Planner**: turns nested English ("the office of the convenor of the prerequisite of X") into a relation path, with compound cues ("head of department" = department, then head; "pass mark" = level, then the pass-mark regulation) and comparison questions.
* **Three retrievers on the same budget** (k = 5): flat BM25, iterative BM25 (up to three rounds, re-querying with module codes and staff names mined from what it has so far, BM25 parameters tuned on dev for its best case), and the graph retriever.
* **A deterministic reader shared by all three**: it can only use facts from the retrieved passages, must confirm every person against a retrieved staff-directory entry, and refuses (with the missing link named) rather than guesses. Differences between systems are therefore down to retrieval alone.
* **Evaluation**: accuracy, wrong-answer rate versus false-refusal rate, refusal recall on 24 unanswerable test questions, support recall, full-support rate, citation precision, latency, accuracy by number of passages needed and by wording, a sweep over k, and a paired bootstrap interval for the difference.
* **Optional LLM phrasing**: `--live` asks Claude to phrase the reader's answer; the reply is rejected if it cites a passage it was not given, cites nothing, or drops the reader's answer. Tests use a `ScriptedLLM`; no key is needed for anything else.

## 🚀 Quick start

```bash
cd course-handbook-graphrag
python -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"

handbook-rag report                      # tune on dev, evaluate on test, write reports/ and docs/ charts
handbook-rag ask "Where is the office of the convenor of the prerequisite of HIS6091?"
handbook-rag ask "Who is the convenor of HIS6091?" --system flat-bm25
handbook-rag graph HIS6091               # every fact the graph holds about one entity
handbook-rag export                      # the handbook as JSON lines (data/handbook.jsonl)

pip install -e ".[llm]" && export ANTHROPIC_API_KEY=...   # optional
handbook-rag ask "What is the pass mark for PSY7134?" --live
```

## 📊 Key insights

Real output of `handbook-rag report` (seed 2026, k = 5). Held-out test: **192 questions about History, Law, Psychology and Engineering**, none of which were seen while tuning; half of them use paraphrased wordings written before the planner's lexicon and not changed afterwards.

| System | Accuracy | Answerable accuracy | Wrong answers | Refused when answerable | Refusal recall | Full support retrieved | Citation precision | p50 latency |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Flat BM25 | 44.3% | 36.3% | 0.0% | 63.7% | 100% | 36.9% | 100% | 0.04 ms |
| Iterative BM25 | 64.6% | 59.5% | 0.0% | 40.5% | 100% | 60.1% | 100% | 0.14 ms |
| **Graph** | **93.8%** | **92.9%** | 0.0% | **7.1%** | 100% | **92.9%** | 97.4% | 0.05 ms |

* **Graph minus iterative BM25: +29.2 points (95% paired bootstrap CI +22.9 to +35.4).** Graph minus flat BM25: +49.5 points (CI +42.2 to +56.8).
* **The gap is all in the multi-hop questions.** Everyone gets single-passage questions right. With 3 passages needed, flat BM25 gets 0%, iterative BM25 28% and the graph 94%; with 4, only the graph answers (83%).
* **A bigger budget does not rescue flat retrieval**: flat BM25 is at 44% from k = 2 to k = 8, because the missing pages share no words with the question. Iterative BM25 creeps from 44% to 66%; the graph reaches its ceiling of 94% at k = 4.
* **Paraphrases cost the graph 6 points** (97% on dev wordings, 91% on held-out paraphrases), all from one wording ("In which room is the director of X based?"), where two office cues fire and the planner builds the path office → director → office. It is left unpatched and reported here, because fixing it after seeing the test set would make the test set a dev set.
* **The other failures are extraction drift**: the 6 remaining graph failures are prerequisite sentences in the never-seen "Before enrolling…" phrasing and convenors written as "Professor X". The extractor misses the fact, the graph has no edge, and the reader **refuses rather than guesses**. That is the right failure: in all 576 test answers across three systems, no answer was wrong; every failure was a refusal.
* **Caveat**: zero wrong answers is a property of this strict reader, not of retrieval. An LLM reader given the same incomplete passages would sometimes guess; the 63.7% "refused when answerable" of flat BM25 is the share of questions where it would be tempted to.

![Accuracy by passages needed](docs/accuracy_by_hops.png)
![Accuracy against k](docs/accuracy_vs_k.png)

The complete table of graph failures is in [reports/results.md](reports/results.md) and all numbers are in [reports/metrics.json](reports/metrics.json).

## 📟 Example output

Real CLI output, offline (no API key was set for this run, so `--live` was not used):

```text
$ handbook-rag ask "Where is the office of the convenor of the prerequisite of HIS6091?"
plan: path start=['HIS6091'] path=prereq → convenor → office
retrieved (graph, k=5): P069, P064, P138, P169, P002
  retriever: HIS6091 --prereq--> HIS5045
  retriever: HIS5045 --convenor--> Dr Leila Chaudhry
  retriever: Dr Leila Chaudhry --office--> Old Library 1.20
  reader:    HIS6091 --prereq--> HIS5045
  reader:    HIS5045 --convenor--> Dr Leila Chaudhry
  reader:    Dr Leila Chaudhry --office--> Old Library 1.20
answer: Old Library 1.20 [P069] [P064] [P138]

$ handbook-rag ask "Where is the office of the convenor of the prerequisite of HIS6091?" --system iterative-bm25
plan: path start=['HIS6091'] path=prereq → convenor → office
retrieved (iterative-bm25, k=5): P069, P169, P062, P067, P068
  retriever: re-query: HIS4024 | HIS5077 | HIS6088 | HIS6115 | Dr Arjun Kettle
answer: The handbook does not tell me. The passages I found do not give the prereq of HIS6091.

$ handbook-rag ask "What is the email address of the convenor of LAW5056?"
plan: path start=['LAW5056'] path=convenor → email
retrieved (graph, k=5): P080, P144, P086, P034, P002
  retriever: LAW5056 --convenor--> Dr Niamh Lowther
  reader:    LAW5056 --convenor--> Dr Niamh Lowther
answer: The handbook does not tell me. The passages I found do not give an email address.
```

The iterative baseline shows the classic failure: its first round found the right module page and a neighbouring one, and it re-queried for every code it saw, spending its budget on the wrong neighbours.

## 🏗 Project structure

```text
course-handbook-graphrag/
├── src/course_handbook_graphrag/
│   ├── corpus.py        # the world (answer key) and the handbook prose generated from it
│   ├── questions.py     # 16 question kinds, dev/test split by department, paraphrase wordings
│   ├── text.py          # tokeniser, light stemmer, entity patterns
│   ├── bm25.py          # Okapi BM25 with NumPy
│   ├── extraction.py    # prose → facts, ground-truth facts, extraction precision/recall
│   ├── graph.py         # fact table, alias resolution, entity home passages
│   ├── planner.py       # question → relation path
│   ├── reader.py        # follows the path through retrieved passages; refuses on a missing hop
│   ├── retrievers.py    # flat BM25, iterative BM25, graph retriever
│   ├── llm.py           # LLMClient, ClaudeClient, ScriptedLLM, citation checks
│   ├── evaluate.py      # metrics, grouping, paired bootstrap, BM25 tuning
│   ├── report.py        # the experiment, results.md, charts
│   └── cli.py           # handbook-rag
├── tests/               # 40 pytest tests (incl. Hypothesis)
├── data/handbook.jsonl  # the generated handbook (also reproducible with `handbook-rag export`)
├── reports/             # metrics.json, results.md
└── docs/                # ARCHITECTURE.md, charts
```

## 🎯 Skills demonstrated

* **RAG beyond top-k**: question decomposition, entity linking, graph-guided multi-hop retrieval, and a fair iterative-retrieval baseline given its best-case tuning.
* **Evaluation discipline**: a held-out split by department, paraphrases written before the lexicon, separate wrong-answer and refusal rates, support recall, citation precision, a k sweep and paired bootstrap intervals. Failures are listed one by one, not hidden in an average.
* **Information extraction you can measure**: extraction precision and recall against ground truth, with realistic drift built into the corpus.
* **Safe LLM integration**: the model only phrases a decided answer, behind a protocol with a scripted test double, and every citation it writes is checked against what it was shown.
* **Engineering hygiene**: typed dataclasses, small modules with one job each, a CLI, seeded and reproducible end to end in about three seconds.

## 🧪 Running tests

```bash
pip install -e ".[dev]"
ruff check . && ruff format --check .
pytest -q
```

40 tests cover the corpus (determinism, prerequisite levels, unique surnames), extraction (precision 1.0, misses only the drifted phrasings, title-to-code linking, pass marks), the planner (nested paths, compound cues, comparisons, programmes, the documented paraphrase failure), the reader (multi-hop answers with citations, refusals on missing hops, staff confirmation, comparisons), BM25, all three retrievers' budgets, the graph walk, the evaluation and bootstrap, the LLM citation checks, and the CLI end to end.

## 📄 License

MIT. See [LICENSE](LICENSE). Northfold University and everyone in its handbook are fictional.
