# Architecture

```mermaid
flowchart TB
    T[tariff<br/>goods, facts, HS codes] --> D[data<br/>seeded messy invoice lines]
    D --> TR[train<br/>PyTorch, once]
    D --> C
    TR --> M[model<br/>GPT in NumPy]
    M --> C[compress<br/>per-layer statistics, method, widths]
    Q[quantise<br/>rounding and GPTQ] --> C
    P[packed<br/>bits end to end] --> C
    C --> S[store<br/>one file, SHA-256]
    C --> E[evaluate + experiment]
    B[baseline<br/>letter runs, linear] --> E
    S --> CLI[ask]
    G[guard<br/>are these goods we know?] --> CLI
```

PyTorch is only needed to train. Everything after that, including GPTQ and running the packed model, is NumPy.

## The model

A three-layer GPT, 128 wide, reading letters. The input is an invoice line padded to 72 letters, and the output is always
eight letters: a six-digit code and a two-letter country, or `--` when no country is stated. It has 611,000 weights,
trained from nothing in about four and a half minutes on a laptop processor.

Reading letters and not words is what lets it get past `lthr` and `cvoer`. The price is that it can write a code that does
not exist, so that is measured too.

## How a matrix is packed

1. Each row is cut into groups of 32. A group gets a scale (16 bits) and a zero point (8 bits), and each weight becomes a
   whole number of 2 to 8 bits. The scales add 0.75 bits per weight, and every size quoted includes them.
2. **Rounding** treats each weight alone.
3. **GPTQ** ([Frantar et al., 2022](https://arxiv.org/abs/2210.17323)) runs example lines through the model and records how
   the inputs to each matrix move together. It then rounds one column at a time and shifts the columns still to come so
   that the *output* stays close. The weights end up further from the originals, and the answers nearer.
4. Layers are done in the order data flows. Each one is fitted to inputs that already carry the errors of those before it.

A test checks the fast version, which uses a triangular factor of the inverse, against the slow textbook definition that
solves a new system of equations after every column.

## Decisions

| Decision | Instead of | Why |
|---|---|---|
| Write GPTQ in NumPy | A compression library | The point is to show how it works. At this size it takes ten seconds. |
| Count changed answers | Accuracy alone | At three bits, accuracy moved by 0.1 points while 1.1% of answers changed. Errors that cancel out in an average still reach a customer. |
| Choose widths by drift from the full model | By loss on the right answers | The first version used loss. Most layers showed no change at all, so it cut the wrong ones and changed more answers than three bits everywhere. |
| Rebuild weights on loading | On every call | 3 ms an answer against 26 ms. It saves disk and download, but not memory. The other mode is there for when memory matters more. |
| Group size 32 | One scale per matrix | At four bits, one scale is smaller (330 KB against 384 KB) but changes four times as many answers as GPTQ in groups. |
| Separate check for unknown goods | Trusting confidence | The model was over the threshold on 6 of 30 lines for goods it had never met. |

## Separate lines for separate jobs

Training, fitting GPTQ, choosing the confidence threshold and scoring each use their own seed. The brand names in the messy
test set are never in training, and a test makes sure of it.

## Limits

* The lines are synthetic. Both models have it easier than they would with real invoices, and the linear one most of all,
  because the deciding words come from a fixed list.
* One training run. The intervals cover the choice of test lines, not the luck of training.
* The threshold aims for 0.5% wrong among accepted lines. On tidy lines it was 0.8%, so it should be set again on real ones.
* The check for unknown goods was measured on 30 lines written for this project, and it still lets two through.
* A small model has less to lose than a large one. These results say how the method behaves, not what to expect at seven
  billion parameters.

## Next steps

* Train with a "none of these" answer, so that the model can say it does not know.
* Multiply packed numbers directly, to save memory without the wait.
* Repeat over several training seeds.
