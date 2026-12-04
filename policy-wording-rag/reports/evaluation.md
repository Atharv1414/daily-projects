# Evaluation (seed 7, 510 questions, refusal threshold 3.9)

## dev

| System | Right value | Right when it answers | Citation checks pass | No-date handled | Off-topic refused | Pre-2023 refused | False refusals | Hit@1 | Hit@5 |
|---|---|---|---|---|---|---|---|---|---|
| naive RAG (windows, BM25, no dates) | 39% | 39% | 7% | 12% | 0% | 0% | 0% | 21% | 86% |
| hybrid, no dates | 42% | 47% | 19% | 8% | 88% | 8% | 12% | 21% | 89% |
| point-in-time, BM25 only | 88% | 100% | 88% | 88% | 88% | 100% | 12% | 88% | 100% |
| point-in-time, window chunks | 77% | 95% | 42% | 77% | 88% | 100% | 19% | 85% | 100% |
| point-in-time hybrid (full) | 88% | 100% | 88% | 88% | 88% | 100% | 12% | 87% | 100% |

## test

| System | Right value | Right when it answers | Citation checks pass | No-date handled | Off-topic refused | Pre-2023 refused | False refusals | Hit@1 | Hit@5 |
|---|---|---|---|---|---|---|---|---|---|
| naive RAG (windows, BM25, no dates) | 19% | 19% | 7% | 4% | 0% | 0% | 0% | 12% | 53% |
| hybrid, no dates | 27% | 35% | 12% | 4% | 100% | 31% | 23% | 12% | 60% |
| point-in-time, BM25 only | 57% | 74% | 57% | 54% | 100% | 100% | 23% | 54% | 94% |
| point-in-time, window chunks | 58% | 79% | 35% | 58% | 100% | 100% | 27% | 72% | 94% |
| point-in-time hybrid (full) | 57% | 74% | 57% | 54% | 100% | 100% | 23% | 52% | 93% |
