# Architecture

```mermaid
flowchart TB
    Q[Claims handler's question] --> D{Date of loss<br/>in the question?}
    D -- "yes" --> E[Edition in force on that date<br/>corpus.in_force]
    E -- "none: before 1 Apr 2023" --> R1[Refuse: no wording in force]
    E --> X[Expand lay words<br/>glossary]
    D -- "no" --> X
    X --> S["Retrieve top 5 clauses<br/>BM25 + LSA, fused by RRF<br/>(filtered to that edition)"]
    S --> G{Evidence ≥ threshold?<br/>summed IDF of matched terms}
    G -- "no" --> R2[Refuse: the wording doesn't cover this]
    G -- "yes, dated" --> RR[Reader re-rank of top 3:<br/>clause whose best sentence states an amount]
    RR --> A[Answer: one sentence + edition + clause citation]
    G -- "yes, undated" --> P[Best clause in every edition]
    P --> V{Same value in all?}
    V -- "yes" --> A
    V -- "no" --> C[Clarify: what each edition says, by period]
    A --> K[Citation check:<br/>real clause, right edition,<br/>every amount stated in it]
```

## The problem this design answers

A claims handler deciding a claim must apply the wording **in force on the date of loss**, not today's. Insurers
re-issue wordings every year or two, and most clauses are word-for-word the same across editions apart from a few
numbers. That is the worst case for ordinary RAG: every edition's version of a clause is equally relevant to the
question, so the retriever picks one more or less at random and the answer is confidently wrong. The evaluation
shows exactly that: naive RAG gets the right edition's value for 19% of unseen questions.

## Decisions and trade-offs

**Filter by edition before ranking, not after.** The date is parsed from the question (UK numeric order, ISO, written
dates and month-year) and only the edition that covers it is searched. Ranking everything and then preferring the
right version was the alternative; it fails when the right edition's clause ranks below the top k. Filtering first
costs nothing and makes version errors impossible once a date is found: in the evaluation, every answered dated
question cites the edition in force.

**When there is no date, show the difference rather than guess.** For a fact that changed, the system lists what each
edition says, with the period and a citation for each, and asks for the date. For a fact that never changed (the
bicycle limit), it answers. This turns a silent error into a useful answer.

**Clause chunks over fixed windows.** One chunk per numbered clause makes citations exact and checkable. Fixed
60-word windows actually ranked the right text first more often on unseen questions (72% vs 52% hit@1), because
small windows reward dense keyword matches, but their citations pass the checker far less often (35% vs 57%) because a
window straddles clauses. For a regulated answer the checkable citation wins.

**Hybrid retrieval, measured honestly.** BM25 and an LSA embedding (TF-IDF projected onto 48 singular vectors) are
fused with reciprocal rank fusion. On this corpus the dense half adds nothing: BM25 alone scores the same. With 39 to 41
clauses per edition LSA has too little text to learn useful co-occurrence; a pretrained embedding model would be the
next step, and the `Retriever` interface keeps the swap to one class.

**A glossary for lay words.** Policyholders say "bike", "leak" and "empty"; the wording says "bicycle", "escape of
water" and "unoccupied". A 40-entry glossary expands the query. It was written from general insurance vocabulary
before the test questions, and the test set deliberately uses words it lacks ("split", "gusts", "painting",
"rented flat"), which is where most remaining test errors are.

**Reader re-rank.** Short clauses that merely mention the right words (the voluntary excess clause names "escape of
water" and "subsidence") used to beat the clause that states the amount. Among the top three, the system now takes
the clause whose best sentence answers best, with a bonus for a sentence that states an amount. Together with a fix to amount parsing, this fixed all
"right clause, wrong sentence" errors on dev and took dev accuracy from 63% to 88%.

**Refusal: the first rule failed on unseen questions.** The first refusal signal was the *share* of question words
found in the top clause. Tuned on dev, where questions use policy language, it refused **99%** of the test questions,
which are long and chatty and use everyday words. It was replaced with the *summed IDF* of matched terms, which does
not punish extra words. The threshold is calibrated on dev only (a test checks this), maximising off-topic refused
minus twice the answerable refused. Because this second signal was chosen after seeing test results, the test set is
no longer fully blind for the refusal rule; the README says so.

**Extractive answers, checked citations.** The answer is a sentence copied from the clause, so it cannot invent an
amount. The citation checker still verifies that every cited clause exists, belongs to the edition in force, and
contains every amount in the answer. A generative model could be put behind the same checker; it is not needed here,
and a generator's fluency is not what claims handlers are short of.

## Evaluation design
- 510 questions: 13 facts × 4 editions × 2 dates × 2 templates per split, plus undated questions, losses before the
  first edition, and off-topic questions.
- **Dev and test share no template** and use different date formats (dev: "on 3 March 2025", ISO; test: "03/03/2025",
  "in March 2025", "March 3, 2025"). Test templates are written as a policyholder talks.
- Each dated question has a gold clause *in a specific edition*, so retrieval metrics (hit@k, MRR) measure the right
  edition, not just the right clause number.

## Known limitations
- 74% accuracy when it answers on unseen wording: the remaining errors are retrieval misses on paraphrases ("water came
  through the ceiling" retrieves trace and access) and over-refusal (23% of answerable test questions).
- Off-topic refusal looks perfect on test but rests on 8 questions; lexical evidence cannot reliably tell "my car" from
  "my contents" in general.
- One policy, one insurer, synthetic text. Real wordings add endorsements and schedules that override the wording.
- Mid-term adjustments (an endorsement added on a date inside a policy year) are not modelled.

## Next steps
- Pretrained sentence embeddings for the dense half, evaluated on the same split.
- Endorsements and schedule overrides as a second, higher-priority document layer.
- Ask a clarifying question instead of refusing when evidence is borderline.
