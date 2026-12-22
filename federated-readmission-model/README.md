# 🏥 Federated Readmission Model

Twelve hospital trusts train one model that predicts which patients will be back in hospital within 30 days, and no patient record ever leaves its trust. The shared model is as good as one trained on everyone's records in one place (AUROC 0.680 against 0.679), and the smallest trusts gain most. Federated averaging, secure aggregation, differential privacy and its accountant are written from scratch in NumPy, and then attacked to see whether the privacy holds.

## 🏛 Architecture

```mermaid
flowchart LR
    subgraph each [Inside each trust]
        R[(Patient records)] --> L[Train locally]
        L --> C[Clip and add noise<br/>private mode]
        C --> M[Mask]
        L --> M
    end
    M -->|looks like noise| S[Server adds up<br/>12 masked updates]
    S -->|masks cancel:<br/>only the sum is visible| G[Shared model]
    G --> L
    G --> A[Attacks:<br/>rebuild a record,<br/>guess who was included]
```

The design decisions, the alternatives I rejected and the known limitations are in [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

**Role focus:** Machine Learning Engineer · **Stack:** Python, NumPy (neural network with per-patient gradients), SciPy, `cryptography` (X25519, ChaCha20-Poly1305), pandas, matplotlib, pytest, Hypothesis

## 🧩 The problem

Roughly one emergency patient in seven comes back within a month (nearer one in five in this simulation). A follow-up call helps, but nurses can only ring a few, so the calls should go to those most at risk.

A small trust has too few patients to learn that well. Pooling records from many trusts would fix it, but moving sensitive records out of each hospital is slow to approve, risky, and often refused.

**Federated learning** sends the model to the data instead. That raises two questions this project answers with numbers:

1. **Is it as good?** Trusts differ in size, patients and how carefully they record things.
2. **Is it really private?** An update from a trust is computed from its patients. What could someone read out of it?

## ✨ Features

- **Federated averaging,** weighted by patients, with trusts dropping out at random.
- **Secure aggregation** (Bonawitz et al., 2017): the server sees only the total, even when trusts vanish half-way. The result is identical, bit for bit, to adding up in the open.
- **Differential privacy** for every patient, with the noise shared out between trusts, and an accountant that never claims more privacy than there is (tested against the exact formula).
- **Three comparisons:** each trust alone, a bedside points score, and the pooled model that privacy rules out.
- **Two trusts that never took part,** to see how the model does somewhere new.
- **Real attacks** on the system: rebuilding a patient's record, and guessing who was in the training data.

## 🚀 Quick start

```bash
pip install -e ".[dev]"
fedreadmit compare --out reports    # every method, 8 simulated networks, about 20 s
fedreadmit attack                   # try to break the privacy
fedreadmit secure                   # train through the real protocol
fedreadmit check                    # gaps with confidence intervals
fedreadmit figures                  # redraw the charts
```

## 📊 Key insights

All patients are simulated. Results are averages over 8 simulated networks that were never used for tuning, and each trust is tested on its own latest patients.

### Sharing no records costs almost nothing

![Accuracy of each method](docs/methods.png)

On one network's 14,150 test patients, federated minus pooled was -0.0003 AUROC (95% interval -0.0014 to 0.0009). The two trusts that never took part got the same accuracy as members (0.688), so a new hospital could use the model from its first day.

### Small trusts gain the most

![Gain from joining, by trust](docs/gains.png)

The four smallest trusts gained 0.011 to 0.033. The largest gained 0.001: it brings the most data and gets the least back, which matters when asking it to join.

### Strong privacy is affordable, and there is a limit

![Accuracy against epsilon](docs/privacy.png)

| | AUROC | Returning patients in the top 10% by risk |
|---|---:|---:|
| Points score (LACE-style) | 0.642 | 20.8% |
| Each trust alone | 0.664 | 21.7% |
| Private, epsilon 1 | 0.674 | 23.2% |
| Federated | 0.680 | 23.5% |
| Pooled records | 0.679 | 23.5% |

At epsilon 1, a strong guarantee, the private model still beats training alone. At 0.3 it doesn't, and at 0.1 the points score wins.

The private models' predicted risks were also off by 8 percentage points on average, because clipping distorts the overall rate. Each trust can correct that using a tenth of its own patients, which brings the error to about 4 points, the same as the others.

### A bare update gives the patient away

```text
Rebuilding a patient's record from what a trust sends (1.0 is a perfect copy)
  bare gradient of one patient       1.000
    and whether they were readmitted 100% right
  the same, under secure aggregation 0.005
  the same, with the privacy noise   0.004

Guessing who was in the smallest trust's training data (0.5 is chance)
  model                       AUC  caught at 1% false alarms
  Careless local model      0.716                      13.2%
  Each trust alone          0.529                       2.0%
  Federated                 0.495                       2.1%
  Private, epsilon 1        0.509                       2.3%
```

![One patient's record, rebuilt](docs/reconstruction.png)

**"Only model updates are shared" is not a privacy guarantee.** From one patient's gradient, dividing two numbers returns their age, blood results and outcome exactly. Secure aggregation and noise each stop that.

The second attack fails against the shared model even without noise, because 37,000 patients are hard to memorise. It works on an overtrained model at one small trust. The noise is still worth having: it is the only protection here that also covers attacks nobody has thought of yet.

### The protocol costs little

```text
plain    0.44 s      114 KB sent by each trust  1 of 20 rounds skipped
secure   0.82 s      166 KB sent by each trust  1 of 20 rounds skipped
Identical models, bit for bit: yes
And with differential privacy:  yes
```

## 🏗 Project structure

```text
federated-readmission-model/
├── src/federated_readmission/
│   ├── data.py                # simulated trusts that differ as real ones do
│   ├── features.py            # fixed clinical ranges, missing flags, points score
│   ├── model.py               # neural network with per-patient gradients
│   ├── privacy.py             # differential privacy accountant
│   ├── secure_aggregation.py  # masks, secret sharing, dropout recovery
│   ├── federated.py           # training across trusts, public and private
│   ├── attacks.py             # record reconstruction, membership guessing
│   ├── evaluation.py          # ranking, calibration, intervals
│   ├── experiments.py         # the comparisons
│   ├── figures.py, cli.py
├── tests/                     # 71 tests
├── reports/                   # results behind the charts
└── docs/ARCHITECTURE.md
```

## 🎯 Skills demonstrated

- **Federated learning end to end:** training, dropouts, uneven trusts, local correction, and new sites.
- **Privacy engineering with proof and practice:** an accountant checked against exact results, a cryptographic protocol with its failure cases, and attacks that show what each layer stops.
- **Numerical work from first principles:** a fast way to clip each patient's gradient without storing it, checked against the slow way and against finite differences.
- **Honest evaluation:** later patients as the test set, tuning and reporting on separate networks, simple baselines, paired intervals, and the points where the method loses.
- **Communicating to decision makers:** who gains, what privacy costs, and what "we only share updates" leaves out.

## 🧪 Running tests

```bash
pytest -q
ruff check . && ruff format --check .
```

71 tests cover gradients, clipping sensitivity, the accountant, secret sharing (property-based), dropouts at every size, altered shares, refusal to unmask a trust, equality of the secure and plain paths, both attacks, and the command line.

## 📄 License

MIT. The trusts and patients are invented. This is a demonstration, not a medical device, and the cryptography has not been audited.
