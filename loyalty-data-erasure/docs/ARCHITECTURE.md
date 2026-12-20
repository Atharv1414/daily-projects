# Architecture

```mermaid
flowchart TB
    subgraph load[Load, per batch]
        L[landing/<br/>JSONL, CSV, Parquet in clear] --> LD[Loader]
        LD -- "who is this?" --> K
        LD -- "erased before?" --> G
        LD --> B[(bronze/*.parquet<br/>personal fields encrypted)]
        LD -. deletes .-> L
    end
    subgraph secrets[secrets/]
        K[(keystore.db<br/>one wrapped key per subject,<br/>keyed hashes of identifiers)]
        G[(ledger.db<br/>requests, steps, tombstones)]
    end
    B --> W[(warehouse.duckdb<br/>silver and gold, no personal fields)]
    subgraph erase[Erase]
        R[receive] --> S[shred: per person,<br/>milliseconds]
        S --> SW[sweep: everybody at once,<br/>rewrites files]
        SW --> V[verify every file] --> C[signed certificate]
    end
    S -- "1. tombstones" --> G
    S -- "2. delete key" --> K
    SW --> B
    SW -- rebuild and swap --> W
    V --> B & W
```

## States of a request

```mermaid
stateDiagram-v2
    [*] --> received
    received --> on_hold: legal hold
    on_hold --> shredded: hold released
    received --> shredded: keys deleted
    shredded --> erased: rows gone, check passed
    erased --> [*]
```

## The problem with deleting from a lake

Parquet files cannot be edited. Removing one row means writing the file again, and one person's rows are spread over many files, plus backups that nobody wants to open. There are two known answers, and each is incomplete.

| | Rewrite the files | Delete the key (crypto-shredding) |
|---|---|---|
| Time for one person | seconds here, hours in a large lake | milliseconds |
| Reaches backups | no | yes, for the encrypted fields |
| Removes the rows | yes | no: the subject id still ties a person's purchases together |
| Can be proven | yes, by reading the files | only as far as the key is really gone |

This project does both, at different times. Shredding happens on request. The sweep runs once for everybody who is waiting. The benchmark shows why: a sweep takes 1.5 seconds for one person and 2.4 seconds for five hundred, because the work is in reading the files.

## Decisions and trade-offs

**Only strong identifiers join accounts.** An email or a card belongs to one person. A phone number is often shared at home. Joining on it would find more duplicates and sooner or later erase a husband along with his wife. The cost is that two accounts with nothing but a phone in common stay separate, and a request may miss one.

**Keyed hashes, not plain hashes.** The keystore must find an email without storing it. A plain SHA-256 of an email can be reversed by trying a list of emails. An HMAC needs the key.

**Tombstones first, then the key.** If the process dies between the two, the next try still has the identifiers. In the other order they would be lost with the key, and old records could come back in.

**The time of erasure matters.** A record made before it is refused. A record made after it is a new relationship, so somebody who joins again is a customer again, with a new id and no link to the old one. A simple blocklist would lock them out for ever.

**The ledger is a separate file from the keystore.** Restoring yesterday's keystore brings yesterday's keys back. The ledger must not be restored with it, because it is what `reconcile` uses to erase those people again.

**Receipts stay, without the person.** Sales records are needed for tax. The subject id goes and so does the time of day: with a paper receipt in hand, the exact second would be enough to find the row. Daily totals do not change, and the demo checks that.

**Deleted is not gone.** Three places keep deleted data by default, and each needed a decision:

* SQLite leaves the bytes of a deleted row in the file. `secure_delete` overwrites them, and the code then looks for the key in the raw file before it goes on.
* A DuckDB file keeps old blocks after a delete. The warehouse is built as a new file and swapped in.
* Landing files hold everything in clear. They are deleted after the load, and a sweep refuses to run while any are waiting.

**Other people's records.** Cat's support ticket can quote Ann's email. It belongs to Cat and is encrypted with Cat's key. Mentions are indexed when the ticket is loaded, and the sweep decrypts, edits and encrypts only those tickets.

**The check does not know what it is looking for.** After shredding, nobody has the person's details any more. So the verifier extracts every email, card and phone from every file, hashes each one and compares it with the tombstones. It also decrypts other people's fields. A file type that it cannot read counts as a failure. The certificate is only written when nothing is found.

**Certificates are signed and empty of detail.** An Ed25519 signature over counts and dates. The counts are for the whole sweep, because how much one person bought is about that person.

## Limits

* Names in free text have no pattern. Only the greeting that the help desk form uses is recognised, in the analysts' copy. A name written in somebody else's ticket would not be found.
* On an SSD, an overwritten block may still exist in the drive's spare area. Full-disk encryption is the answer to that and is outside this project.
* Backups of the keystore hold old keys until they expire. They need a short life, stated in the privacy notice.
* The master key is a file in the demo, or an environment variable. In production it belongs in a key management service, where using it is logged.
* Comparing a published total before and after an erasure could reveal one person's share. Small groups are hidden, but this is not differential privacy.
* The lake has one writer, protected by a file lock. Several machines would need a lock service or a table format with transactions.
* Checking the identity of the person who asks happens before this system.
* This is an engineering example and not legal advice. Retention periods and deadlines need a data protection officer.
