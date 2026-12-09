# Architecture: Council Reply Autocomplete

## Pipeline

```mermaid
flowchart TB
    subgraph data
        A[corpus.py: 6,000 / 500 / 500 replies, seeded, test de-duplicated against train]
        B[tokenizer.py: byte-level BPE, 255 merges -> 512 tokens incl. end-of-reply]
    end
    subgraph models
        C[ngram.py: 4-gram baseline]
        D[train.py: target 4x192, draft 1x64, PyTorch, AdamW, cosine]
        E[engine.py: NumPy forward + KV cache]
    end
    subgraph serving
        F[decoding.py: greedy / speculative greedy / speculative sampling]
        G[drafters: model, n-gram, prompt lookup; adaptive k]
    end
    subgraph evaluation
        H[perplexity]
        I[typing simulation: keystroke savings]
        J[speed + exactness + k sweep + sampling + distribution check]
    end
    A --> B --> C & D
    D -- export npz --> E --> F
    C --> G --> F
    F --> I & J
    E --> H
```

## Speculative greedy decoding, precisely

The target's cache holds every committed token except the newest, the *pending* one. Each round:

1. The drafter proposes `d1..dk` given the committed text.
2. One target pass over `[pending, d1..dk]` returns k+1 rows of logits. Row 0 is the target's choice for the position of d1, row i for d(i+1), and row k for the token after dk.
3. Accept `d1..dj`, where j is the first index at which the draft disagrees with the target's argmax. Append the target's own token from row j: a correction if j < k, a free bonus token if j = k.
4. Truncate the cache to drop the k − j rejected positions. The appended target token becomes the new pending token.

Each round therefore yields between 1 and k+1 tokens for one target pass, and the tokens are exactly what greedy decoding produces. That is the invariant every benchmark checks.

Speculative sampling replaces step 3 with "accept di with probability min(1, p_i(di)/q_i(di)); on the first rejection sample from normalise(max(0, p_i − q_i)) and stop". This makes each emitted token distributed exactly as p, because q·min(1, p/q) + (1 − Σmin(p, q))·residual = p. `accept_reject_distribution` computes that expression, and a property test checks it equals p for arbitrary distributions.

## Decisions and trade-offs

| Decision | Chosen | Rejected | Why |
|---|---|---|---|
| Serving runtime | NumPy engine; PyTorch only for training | Serving from PyTorch | Makes the per-pass cost and the cache explicit, has no heavy dependency in production or CI, and mirrors real stacks where the training and serving runtimes differ. A parity test keeps the two honest. |
| Cache rollback | Length pointer; stale rows are overwritten later | Copying caches | Rollback is O(1). Speculative decoding rolls back nearly every round. |
| Pending-token trick | Feed `[pending, drafts]` together | Separate pass for the pending token | Saves one target pass per round, and gives the bonus token for free. |
| Draft model cache | Drafter keeps its own cache and re-syncs on the longest common prefix | Re-encode the context every round | The draft would otherwise pay a full prefill per round, wiping out the gain. |
| Adaptive k | +1 after a fully accepted round, otherwise accepted + 1, bounded 1..8 | Fixed k; learned policy | Simple, and it tracks the obvious structure (long boilerplate runs, then unpredictable details). Gives 4.40 tokens per pass against 4.02 at fixed k=4. |
| Baseline | 4-gram with interpolated absolute discounting | Unigram, or full modified Kneser-Ney | Strong enough to be a fair opponent, and simple enough to explain. Continuation counts would add a little. |
| Quality metric | Simulated keystroke savings with whole-word acceptance | BLEU or exact match only | It is what an adviser feels. Partial words never count, and the greeting is typed by hand. |
| Context | 256 tokens | 192 | The longest test reply is 216 tokens. |
| Tokenizer | Byte-level BPE, words carry their leading space | Characters; whitespace-split words | Lossless on any text, and short sequences. The leading-space convention means prompts must end at a word boundary, not on a bare space (the demo cuts accordingly). |

## Results summary

See the README for the tables. In short: the transformer is better than the 4-gram model (perplexity 1.24 against 1.40, keystroke savings 77.7% against 74.8%). Speculative decoding gives 4.4 tokens per target pass with identical output. In wall-clock terms the cheap n-gram drafter beats the neural draft model (2.3x against 1.9x), because at this scale the draft model's NumPy overhead is comparable to the target's.

## Known limitations and next steps

- **The corpus is synthetic and templated.** That flatters every model and narrows the gap between the transformer and the n-gram model. On real adviser emails both numbers would drop, and the gap would probably grow.
- **Case details:** the model happily suggests a plausible reference number or date. A product must mask digits, names and amounts in suggestions, or fill them from the case record. That is the next feature.
- **Wall-clock numbers are CPU and NumPy specific.** On a GPU the target pass is memory-bound and drafting is nearly free, so the target-pass reduction (4.4x) is the more portable number.
- **Batching:** one request at a time. Serving many advisers would batch requests, which interacts with speculative decoding, since each sequence accepts a different number of tokens.
- **Tree-structured drafts** (several candidates verified at once) and a draft model distilled from the target would raise acceptance further.
