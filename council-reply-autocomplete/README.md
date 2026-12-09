# ⚡ Council Reply Autocomplete: Speculative Decoding on a Tiny GPT

Autocomplete for the advisers who answer residents' emails at **Ashby Fold Borough Council** (fictional): bins, council tax, parking permits, repairs and more. A 1.9M-parameter GPT and a 99k-parameter draft model are **trained from scratch** in PyTorch on 6,000 synthetic replies. They are then served by a **NumPy inference engine written for this project**, with a key-value cache that can be rolled back and four decoding strategies:

- plain greedy decoding;
- speculative decoding with a small draft model;
- speculative decoding with an n-gram drafter;
- prompt-lookup decoding.

The language model is measured against a non-LLM **4-gram baseline**, both for suggestion quality and as a drafter. The headline: speculative decoding produces **byte-identical** output to greedy decoding with **4.4 tokens per pass** of the big model and **1.9x to 2.3x** the throughput. The language model saves advisers **77.7%** of keystrokes against **74.8%** for the n-gram model: a real but modest win, reported as such.

## 🏛 Architecture

```mermaid
flowchart LR
    C[corpus.py<br/>seeded council replies] --> T[tokenizer.py<br/>byte-level BPE, 512]
    T --> NG[ngram.py<br/>4-gram, absolute discounting]
    T --> TR[train.py<br/>PyTorch, from scratch]
    TR -->|export .npz| E[engine.py<br/>NumPy GPT + KV cache with rollback]
    subgraph decode["decoding.py"]
        G[greedy]
        S[speculative greedy<br/>exact]
        SS[speculative sampling<br/>exact in distribution]
        D1[ModelDrafter]
        D2[NGramDrafter]
        D3[PromptLookupDrafter]
    end
    E --> decode
    NG --> D2
    decode --> EV[evaluate.py<br/>perplexity, typing simulation,<br/>speed + exactness]
    NG --> EV
    EV --> R[reports/metrics.json + charts]
```

The speculative loop, one round:

```mermaid
sequenceDiagram
    participant Dr as Drafter (cheap)
    participant Tg as Target GPT (expensive)
    participant KV as Target KV cache
    Dr->>Dr: guess k tokens after the committed text
    Tg->>KV: ONE forward pass over [pending, guess1..guessk]
    Tg->>Tg: compare each guess with the target's own choice
    Note over Tg: keep the longest agreeing prefix (j tokens)<br/>plus the target's token at the first disagreement
    Tg->>KV: truncate rejected guesses (rollback)
    Note over Dr,Tg: j+1 tokens per target pass instead of 1
```

Design decisions and trade-offs: [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

**Role focus:** Machine Learning Engineer · **Stack:** Python, PyTorch (training only), NumPy inference engine, byte-level BPE and n-gram model from scratch, speculative decoding and speculative sampling, pytest + Hypothesis, matplotlib

## 🧩 The problem

Advisers type hundreds of replies a day, and most of each one is boilerplate wrapped round case details. Autocomplete only helps if suggestions are both **good** (correct often enough to be worth pressing Tab) and **instant** (under the time it takes to type the next word). Big models give better suggestions but are slow, because generating text is one full pass of the model per token. The questions here:

1. Does a small transformer suggest better text than a cheap n-gram model?
2. How much faster can the same transformer go with speculative decoding, **without changing a single character** of its output?
3. Which drafter is worth it: a small neural model, the n-gram model, or no model at all (prompt lookup)?

## ✨ Features

- **Everything from scratch:** a seeded corpus generator (9 services, realistic reference numbers, dates and amounts), a byte-level BPE tokenizer (lossless on any Unicode text, which is property-tested), a 4-gram model with interpolated absolute discounting, and GPT-style models built from a config and trained on CPU. No weights are downloaded.
- **A NumPy inference engine** that matches PyTorch to 1e-3 (tested). Its KV cache supports **rollback**, which is what lets the target discard rejected guesses. Its call counter makes the cost of decoding visible.
- **Speculative greedy decoding** with any drafter. Output is identical to greedy decoding, which is checked on every benchmark reply and by a Hypothesis property test over random prompts, draft lengths and lengths.
- **Speculative sampling** (accept with probability min(1, p/q), otherwise resample from the normalised max(0, p − q)). The output distribution equals the target's: this is proved for every p and q by a property test, checked by Monte Carlo on 2-token sequences, and checked on the trained models at a high-entropy position.
- **Three drafters:** a 99k-parameter draft transformer (with its own cache kept in step), the n-gram baseline, and prompt-lookup decoding. **Adaptive draft length** grows k after a fully accepted round and shrinks it after a rejection.
- **Honest evaluation:** perplexity, a simulated adviser typing 60 held-out replies with autocomplete on (keystroke savings, next-word accuracy), and speed on 40 continuations of up to 120 tokens. There is also a draft-length sweep and a temperature-0.8 sampling benchmark.

## 🚀 Quick start

```bash
cd council-reply-autocomplete
pip install -e ".[dev,train]"      # torch is only needed for training
reply-autocomplete train           # about 3.6 minutes on a laptop CPU, writes artifacts/
reply-autocomplete evaluate        # about 90 seconds, writes reports/metrics.json and charts
reply-autocomplete demo
```

## 📊 Key insights

All numbers come from `reports/metrics.json`, produced by `reply-autocomplete evaluate` on an Apple M2 laptop.

**Training (from scratch, CPU):** target 1,927,296 parameters, 199 s, validation loss 0.232 nats/token. Draft 99,264 parameters, 16 s, validation loss 0.276.

| Held-out perplexity (150 replies) | |
|---|---:|
| Tiny GPT, target (1.9M params) | **1.239** |
| Tiny GPT, draft (99k params) | 1.285 |
| 4-gram baseline | 1.404 |

**Autocomplete for an adviser typing 60 held-out replies** (26,893 characters; the greeting is typed by hand, then a suggestion of up to 10 tokens appears at every word):

| Model | Keystroke savings | Next-word accuracy |
|---|---:|---:|
| Tiny GPT, target | **77.7%** | **51.9%** |
| Tiny GPT, draft | 76.9% | 50.9% |
| 4-gram baseline | 74.8% | 50.8% |

The transformer wins, but only by about 3 points of keystroke savings. Much of a council reply is boilerplate that a 4-gram model already gets right. What the transformer adds is longer-range consistency, such as remembering which service the email is about and the right reference prefix for it. The 20-times-smaller draft model gets most of the way. On data this templated, an n-gram model is a respectable product; the case for the transformer gets stronger as text becomes freer.

**Decoding speed** (40 held-out replies, the last three-quarters generated, up to 120 tokens each; *identical* = share of replies where the output matches greedy decoding byte for byte):

| Method | Tokens per target pass | Draft acceptance | Tokens/s | Identical |
|---|---:|---:|---:|---:|
| Greedy, no KV cache | 1.00 | – | 141 | 100% |
| Greedy, KV cache (reference) | 1.00 | – | 1,330 | – |
| Speculative, draft model, k=4 | 4.02 | 77.2% | 2,456 | 100% |
| Speculative, draft model, adaptive k | **4.40** | 81.4% | 2,572 | 100% |
| Speculative, n-gram drafter, k=4 | 3.55 | 64.9% | **3,057** | 100% |
| Speculative, prompt lookup, k=4 | 1.05 | 3.4% | 1,161 | 100% |

![Tokens per target pass and throughput by method](reports/speed.png)

- **The KV cache is worth 9.4x** before anything clever happens.
- **Speculative decoding cuts target passes by 4.4x** with the draft model and changes nothing in the output. In wall-clock terms that is 1.9x, because at this size the draft model's own forward passes are not free in NumPy.
- **The n-gram drafter is the fastest in wall-clock terms (2.3x):** it is accepted less often but costs almost nothing to run. The non-LLM baseline that loses on quality is the best helper for speed.
- **Prompt lookup does not help here.** It needs the output to repeat the input, as in code editing or summarising. A single short reply rarely repeats itself (3.4% acceptance), and it costs about 13% in throughput. This is a useful negative result.

![Draft length sweep](reports/draft_length.png)

Longer drafts give more tokens per pass (1.9 at k=1, 6.1 at k=8) but lower acceptance (90% down to 66%). Throughput peaks at k=6 (2,566 tokens/s) and falls back at k=8, because the drafter's work keeps growing while the gain shrinks.

**Speculative sampling at temperature 0.8** (20 replies): draft model 4.66 tokens per pass with 93.5% acceptance; n-gram drafter 3.97 per pass with 75.3%. **Exactness on the trained models:** at the highest-entropy position in a held-out reply (2.53 nats; the top token has probability 0.128), 3,000 speculative samples differ from the target distribution by total variation **0.027**. 3,000 samples drawn directly from the target differ by 0.023, so the difference is sampling noise.

![Autocomplete quality](reports/autocomplete.png)
![Training curves](reports/training.png)

## 📟 Example output

`reply-autocomplete demo` (real output). The bracketed figure is how many of the 4 guesses the target accepted in each round:

```text
Typed so far:
Good afternoon Mr Davies,

Thank you for contacting Ashby Fold Borough Council. I am sorry to hear that your green food waste bin was not collected from Chapel Hill.

Suggested continuation (speculative decoding, draft model, k=4):
 I have reported this to our waste team under reference WC-430248. The crew will return to collect it within two working days. Please make sure the

60 tokens in 16 target calls (3.75 tokens per call), draft acceptance 72%, accepted per round [4, 4, 4, 4, 3, 0, 0, 0, 0, 4, 4, 4, 4, 4, 4, 1]

What the adviser actually wrote next:
 I have reported this to our waste team under reference WC-888344. Please leave the bin out and the crew will return within two working days. Please make sure the lid is closed and the bin is not over
```

The four rejected rounds in the middle are where the reference number's digits start: random digits cannot be guessed, so the draft is wrong and the target writes them one at a time. Boilerplate goes through four tokens at a time. The suggested reference is also, correctly, a plausible format and not the real number: an autocomplete must never invent case details, so a product would mask digits in suggestions (see limitations).

## 🏗 Project structure

```text
council-reply-autocomplete/
├── src/council_reply_autocomplete/
│   ├── corpus.py       # seeded synthetic council replies, 9 services
│   ├── tokenizer.py    # byte-level BPE trained from scratch
│   ├── ngram.py        # 4-gram baseline (interpolated absolute discounting), also a drafter
│   ├── config.py       # model sizes and training settings
│   ├── train.py        # PyTorch model mirroring the engine, training loop, export to NumPy
│   ├── engine.py       # NumPy GPT inference with a rollback-capable KV cache
│   ├── decoding.py     # greedy, speculative greedy, speculative sampling, 3 drafters, adaptive k
│   ├── evaluate.py     # perplexity, typing simulation, speed + exactness, distribution check
│   ├── experiment.py   # pipeline: prepare, train, evaluate, demo
│   ├── report.py       # charts
│   └── cli.py          # reply-autocomplete train | evaluate | demo
├── tests/              # 35 tests: data, engine, decoding exactness, evaluation, CLI
├── reports/            # metrics.json and charts (committed; weights are not)
└── docs/ARCHITECTURE.md
```

## 🎯 Skills demonstrated

- **LLM inference engineering:** a transformer forward pass written by hand, KV caching with rollback, and speculative decoding implemented, not imported. That covers acceptance logic, bonus tokens, cache truncation and draft-cache synchronisation.
- **Correctness you can check:** a cache-vs-recompute equivalence test, a NumPy-vs-PyTorch parity test, a property test that speculative greedy equals greedy, and a proof-by-test that the accept/resample step reproduces p exactly for any p and q, plus Monte Carlo and real-model distribution checks.
- **Measuring what matters:** quality as keystrokes an adviser saves, not just perplexity; speed as both model passes (hardware-independent) and wall-clock time (what users feel); every LLM number set against a non-LLM baseline.
- **Honest reporting:** the transformer's quality win is small, prompt lookup is a loss here, and the cheapest drafter wins on wall-clock time. All three are reported plainly.
- **Training from scratch within budget:** byte-level BPE, AdamW with warm-up and cosine decay, tied embeddings, both models trained in under four minutes on a laptop CPU with seeded, reproducible runs.

## 🧪 Running tests

```bash
pip install -e ".[dev]"
ruff check . && ruff format --check .
pytest -q
```

35 tests, all passing locally with PyTorch installed. CI has no PyTorch, so the parity test is skipped there and the rest run on randomly initialised models: exactness does not depend on the weights being trained.

## 📄 License

MIT. Ashby Fold Borough Council, its residents and its replies are invented.
