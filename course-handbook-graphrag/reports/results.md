# Results (seed 2026, k = 5 passages)

Held-out test: 192 questions about four departments never used for tuning.

| System | accuracy | answerable accuracy | wrong answer rate | false refusal rate | refusal recall | full support | citation precision | p50 ms |
|---|---|---|---|---|---|---|---|---|
| Flat BM25 | 44.3% | 36.3% | 0.0% | 63.7% | 100.0% | 36.9% | 100.0% | 0.05 |
| Iterative BM25 | 64.6% | 59.5% | 0.0% | 40.5% | 100.0% | 60.1% | 100.0% | 0.14 |
| Graph | 93.8% | 92.9% | 0.0% | 7.1% | 100.0% | 92.9% | 97.4% | 0.05 |

## Accuracy by passages needed

| System | 1 | 2 | 3 | 4 |
|---|---|---|---|---|
| Flat BM25 | 100% | 39% | 0% | 0% |
| Iterative BM25 | 100% | 69% | 28% | 0% |
| Graph | 100% | 92% | 94% | 83% |

## Accuracy by wording

| System | dev wording | paraphrase (held out) |
|---|---|---|
| Flat BM25 | 45% | 44% |
| Iterative BM25 | 67% | 62% |
| Graph | 97% | 91% |

Graph minus iterative BM25: +29.2% (95% CI +22.9% to +35.4%).
Graph minus flat BM25: +49.5% (95% CI +42.2% to +56.8%).

## Every graph failure on the test split

| Question | Expected | Got | Plan | Why |
|---|---|---|---|---|
| How many credits is the prerequisite of ENG6085 worth? | 15 | REFUSE | prereq → credits | The passages I found do not give the prereq of ENG6085. |
| Who leads the module required before ENG6085? | Dr Luca Moreau | REFUSE | prereq → convenor | The passages I found do not give the prereq of ENG6085. |
| Which room would I find the module leader of ENG6085 in? | Foundry Building 4.02G | REFUSE | convenor → office | The passages I found do not give the convenor of ENG6085. |
| In which room is the director of BA History based? | Old Library 1.01B | REFUSE | office → director → office | The passages I found do not give the office of BA History. |
| In which room is the director of MSc Engineering based? | Foundry Building 4.27 | REFUSE | office → director → office | The passages I found do not give the office of MSc Engineering. |
| In which room is the director of BSc Engineering based? | Foundry Building 1.08G | REFUSE | office → director → office | The passages I found do not give the office of BSc Engineering. |
| In which room is the director of LLB Law based? | Chancery Court 4.01 | REFUSE | office → director → office | The passages I found do not give the office of LLB Law. |
| In which room is the director of BSc Psychology based? | Harrow Wing 1.15 | REFUSE | office → director → office | The passages I found do not give the office of BSc Psychology. |
| In which room is the director of MSc Psychology based? | Harrow Wing 1.06 | REFUSE | office → director → office | The passages I found do not give the office of MSc Psychology. |
| Where is the office of the convenor of the prerequisite of LAW5056? | Chancery Court 2.20B | REFUSE | prereq → convenor → office | The passages I found do not give the prereq of LAW5056. |
| Who is the convenor of the prerequisite of the prerequisite of LAW6117? | Prof Luca Mensah | REFUSE | prereq → prereq → convenor | The passages I found do not give the prereq of LAW5056. |
| Who leads the module required before the module required before LAW6117? | Prof Luca Mensah | REFUSE | prereq → prereq → convenor | The passages I found do not give the prereq of LAW5056. |
