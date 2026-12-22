# Architecture

```mermaid
sequenceDiagram
    participant T as Trusts (12)
    participant S as Server
    S->>T: current model
    T->>T: train, or clip gradients and add a share of noise
    T->>S: two public keys each
    S->>T: everyone's keys
    T->>S: encrypted shares of two secrets
    S->>T: shares passed on (unreadable to the server)
    T->>S: update + own mask + pairwise masks
    Note over T,S: some trusts drop out
    S->>T: who stayed, who left
    T->>S: shares that remove the leftover masks
    S->>S: the sum, and nothing else
```

## Who is trusted with what

| Someone who sees... | could learn | stopped by |
|---|---|---|
| one trust's update | a patient's whole record | secure aggregation |
| the sum of all updates | traces of one patient, in principle | differential privacy |
| the finished model | who was in the training data | differential privacy |
| network traffic | nothing useful | masks and encrypted shares |

The server is assumed to follow the protocol while reading everything it can. A server that lies, for example by inventing trusts, is out of scope.

## Decisions

### 1. Send changes weighted by patients, inside the sum

Each trust sends `patients x change` and `patients` as one vector. The server divides one total by the other, so it learns neither a trust's model nor its size. With a single full-batch step this equals a step on pooled records exactly, and a test checks that.

FedProx, which holds local models near the shared one, is implemented but off. With one local pass per round the models hardly drift, and federated already matched pooled.

### 2. Secure aggregation written out, with dropouts

Pairwise masks alone fail the moment one trust loses its connection, because its masks no longer cancel. Each trust therefore splits its mask key into shares (Shamir) so that others can remove its masks. That creates a new danger: a trust that was only *slow* could then be unmasked. A second mask of its own closes the gap, and a client refuses to give up both secrets for the same trust, or to answer twice.

Values are 64-bit fixed-point integers. Sums wrap round exactly, so the secure path gives the *same bits* as adding in the open. Experiments use the open path for speed, and tests and `fedreadmit secure` prove that they match.

*Rejected:* homomorphic encryption. Someone has to hold the decryption key, and that party becomes the problem.

The threshold is two thirds. A round with fewer trusts is skipped.

### 3. Noise is added by the trusts, not the server

If the server added the noise, the server would see the sum without it. Each trust adds a slice, sized so that the *fewest* trusts that can finish a round (8) still add the full amount. With 12 online there is more noise than needed, which costs a little accuracy. The code refuses settings where a round could finish with too little.

### 4. An accountant from scratch, checked against the truth

Privacy loss is tracked with Rényi divergence at 70 orders and converted to epsilon. The dangerous kind of bug is one that *understates* epsilon, so tests compare it with the exact answer for the unsampled Gaussian (never below, within 15% above) and compare the subsampled formula with direct integration.

Delta is one in a million, well under one over the number of patients.

### 5. Clip each patient without storing each gradient

One gradient per patient would take 769 numbers each. For a layer, a patient's gradient is an outer product, so its length is the product of two short vectors' lengths. The clipping factor comes from those, and the clipped sum costs the same as an ordinary gradient.

### 6. Scale inputs with clinical ranges, not data

Means and spreads computed from patients would leak a little and would need their own privacy budget. Fixed ranges (age about 68, sodium about 138) are free. Cutting inputs off at four spreads also stops one freak value dominating.

### 7. One row for each patient

The data holds each patient's first emergency discharge only. Protecting a row therefore protects a person. With several rows each, the guarantee would weaken with every visit.

### 8. Attack it

- **Reconstruction** divides a hidden unit's weight gradient by its bias gradient, which returns the input exactly.
- **Membership guessing** compares each patient's loss with their loss under a model the attacker trained on other trusts (Watson et al., 2022). Without that comparison the attack scored below chance, because it was picking up how predictable patients are. Stronger attacks exist that train hundreds of models, so "it failed" is evidence, not proof. The proof is the epsilon.

## Evaluation

- Tuning used seeds 1 to 4 and validation data. Every reported number is from seeds 101 to 108.
- Each trust's test set is its latest quarter of discharges.
- Every trust counts equally, so the large ones can't hide a failure at the small ones.
- The points score is modelled on LACE. It is a familiar yardstick, not a validated implementation.

## Limitations

- **The data is simulated.** The differences between trusts are my assumptions, and real ones may be worse. Real records would also need agreed definitions first, which is often the harder job.
- **An AUROC of 0.68 is modest.** That is typical for readmission, and here the simulated noise caps it.
- **Numbers of patients are treated as public** when scaling the private updates.
- **Noise comes from ordinary floating-point Gaussians.** Strict guarantees need a discrete sampler (Kairouz et al., 2021).
- **Colluding trusts know their own noise.** With all 12 online, up to 4 could pool what they know before the total falls below the promised amount. In a round where only 8 stay, there is no such slack.
- **Everything runs in one process.** A real deployment needs a network, authenticated keys and an audited cryptography library in place of this one.
- **Neither the model nor the follow-up calls have been tested for fairness** between patient groups.
