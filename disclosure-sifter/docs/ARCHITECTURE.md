# Architecture

```mermaid
flowchart TB
    subgraph parallel[In parallel, one slot for each email]
        parse[parse_email] --> sketch[one_permutation_signature] --> verify[jaccard]
    end
    subgraph single[On one thread]
        copies[drop_copies] --> threads[analyse_threads] --> lead[group_around_leads] --> conflicts[find_conflicts]
    end
    parse --> copies
    threads --> sketch
    verify --> lead
```

Each stage only sees what the one before it left. That order matters: removing copies first means a popular email isn't a "similar group" of five, and removing repeats first means quoted text never takes part in the similarity search.

## Decisions

### Hashes suggest, words decide
Every hash match is confirmed on the actual words, headers and attachments before an email is skipped. It costs a little time and means a hash collision can't hide a document. The same rule covers the sketches: they choose 30,831 pairs to look at and an exact comparison settles each one.

*Rejected:* a cryptographic hash and no check. It would be safe in practice, but "the words are the same" is easier to defend than "the digests are the same".

### An email is a trail of messages
An email becomes a list: the author's own text, then each quoted message. A rolling hash from the oldest end gives every suffix of the trail its own number, so "does a later email end with exactly this trail?" is one lookup for each quoted message rather than a search.

A trail must match to its very end. If a mail program cut off old messages, the earlier email stays in the review.

### Privilege goes one way
If a privileged email is quoted inside one marked for disclosure, disclosing the second gives the first away: reported. The reverse, an ordinary email quoted inside a letter to a solicitor, is normal: not reported.

### Groups around leads
Similarity isn't transitive. Version 1 is like 2, 2 is like 3, and by version 9 little is left of version 1. Union-find would put all nine together, and a reader told to check "only the changes" against version 1 would be misled. So the text with the most similar neighbours becomes a lead, takes its direct neighbours, and the rest try again.

*The cost:* more groups, so slightly more reading. That is the right side to be wrong on.

### One-permutation MinHash
The textbook method hashes each item 128 times. Hashing once and letting the top bits choose the slot is 11 times faster. Short texts leave slots empty, and filling them from a neighbour biases the estimate, so empty slots borrow along a fixed random walk. A test checks the estimate is unbiased with ten items in 128 slots.

### Banding chosen from a promise
Nobody should have to know what "32 bands of 4" means. `choose_banding` takes the threshold and the chance of catching a pair exactly on it (99.9%), and picks the strictest layout that keeps that promise.

### Legal notices by frequency
A 60-word confidentiality notice makes two one-line emails look alike. Any run of four words found in more than 5% of texts (and at least 50) is ignored. *Rejected:* a list of known notices, which would need maintaining for every company in the case.

If too few words remain, the email is read. "Agreed" means whatever it replies to.

### UK time
Quotations show a clock time without a zone. Each email is filed under UK time and, in summer, also under UTC. Two emails from one person exactly an hour apart can then collide, so a match under UTC only counts when the words agree. An early version got this wrong and called a missing email a changed quotation.

### Failing loudly
The load file reader refuses a file rather than skipping a bad line. A skipped document is exactly the kind of mistake this tool exists to prevent.

## Known limits

- Two email layouts, in English, plain text only. HTML would need converting first, and dates in other styles would leave a quotation attached to the author's text. That email would then be read, not skipped.
- Quoted times are matched as UK time or UTC. A sender in another zone would show up as a false missing email.
- Changed punctuation is not reported, so "£1,500" and "£1.500" count as the same words.
- Similarity is about wording. Two emails saying the same thing in different words are both read.
- The whole collection is held in memory: about 1.6 KB an email before parsing.

## Next steps

1. More quotation layouts, with a count of lines that looked like headers but couldn't be read.
2. Adding new mailboxes without redoing the work, which needs sketches kept on disk.
3. Running copies and threads in parallel, by splitting on the trail hash.
