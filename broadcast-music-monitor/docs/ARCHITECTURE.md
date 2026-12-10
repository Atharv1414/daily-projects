# Architecture

## What the system has to do

A collecting society licenses radio stations and pays the fee out to the people behind each recording, in proportion to air time. For that it needs a log: which recording, from when to when. Stations' own logs are incomplete, so the society listens. The listener has to

1. recognise a recording from a few seconds, at any point in it, in a catalogue of thousands;
2. do so after the station has compressed, equalised, sped up and talked over it;
3. stay silent for music it does not know, because a confident wrong answer pays the wrong person;
4. tell two recordings of the same song apart.

Metadata cannot do this and neither can comparing files byte by byte. The method here is landmark fingerprinting, described by Avery Wang in 2003 and written from scratch.

## Pipeline

```mermaid
flowchart TD
    subgraph analysis [Analysis: one ConstellationStream per feed]
      A[Audio chunks<br/>8 kHz mono] --> B[Pre-emphasis, Hann window<br/>1,024-point real FFT every 32 ms]
      B --> C[Log magnitude, sliding maximum<br/>over frequency, O n]
      C --> D[Local maxima over +-6 frames x +-10 bins<br/>parabolic interpolation]
      D --> E[Keep the 32 strongest per second]
    end
    E --> F[Pair each peak with the next 6<br/>f1, f2, gap = 24-bit hash]
    F -->|catalogue| G[(FingerprintIndex<br/>directory + 5 bytes per landmark<br/>immutable, checksummed file)]
    F -->|query| H[Matcher<br/>votes by track and time offset]
    G --> H
    H --> I[StationMonitor<br/>6 s window every 2 s,<br/>join, trim, resolve overlaps]
    I --> J[Play log CSV]
    I --> K[Fee split to the penny]
```

| Module | Responsibility | Knows nothing about |
|---|---|---|
| `fft`, `dsp`, `wav` | signal processing and file formats | fingerprints |
| `constellation` | audio to peaks to landmarks, streaming | catalogues |
| `index` | landmark hash to postings, file format | audio |
| `matcher` | one query, ranked and scored | time of day, plays |
| `monitor` | a stream of queries to a play log | money |
| `royalty` | air time to pence | audio |
| `synth`, `broadcast`, `evaluation`, `band_baseline` | test material with known answers | |

## Decisions and trade-offs

### Peaks instead of whole spectra
Adding noise raises the floor of a spectrogram but rarely moves its tallest points. Equalisers and compressors change how tall they are, not where they are. So only positions are kept. The cost is that tonal, sustained or very dense music gives less distinctive peaks than rhythmic music.

Peaks are capped per second by strength. A fixed threshold would give a quiet ballad none and a loud track thousands. The cap is applied to one-second blocks counted from the start of the stream, so a clip and its source are cut into blocks at different places and disagree about a few weak peaks. A sliding quota would avoid that and need a longer look-ahead; the matcher has votes to spare.

### A speed change is a scaling, not a new analysis
A station that plays everything 2% fast moves every peak by a constant factor in frequency and time. Landmarks therefore keep **interpolated** frequencies, and the matcher maps them back for each candidate speed before rounding and hashing. Trying 17 speeds repeats the lookups but not the FFTs. The alternative, resampling the audio 17 times, costs 17 analyses. Storing speed-invariant ratios in the hash was rejected because ratios of small integers are far less specific, which makes every query slower to pay for the few stations that need it.

The monitor remembers the last speed that worked, so a fast station pays for the search once and not in every window.

### The index: sorted arrays, not a hash map
There are about 27,000 landmarks per recording. `unordered_map<uint32, vector<Posting>>` costs 60 to 100 bytes per entry with a pointer chase per lookup. Here postings are sorted by hash; the top 16 bits index a directory, the low 8 bits sit in a byte array searched by `equal_range`. An entry takes 5 bytes. The price is that the index cannot be changed in place: adding a recording means a rebuild. Immutability also means readers need no locks. A production system would hold a large nightly index and a small one for today's releases, and query both.

Postings pack track and frame in 16 + 16 bits: 65,536 recordings per index, 35 minutes each. Building refuses anything longer instead of wrapping round.

### Scoring: a probability model that is wrong, and calibration that is honest
If landmarks landed at random, the number agreeing on one offset would be Poisson, and the score (`-log10` of the expected number of chance alignments this good) would be a false alarm rate. They do not land at random. Music repeats, and a song in the same key and tempo shares whole bars of chords. On 1,000 clips of recordings outside the catalogue the score reaches 53, where the model promises that anything above three is a once-in-a-thousand event.

The score is still the right *ranking*: it adjusts for long recordings and for tracks full of common hashes, which a raw vote count does not. So the model ranks and measured data sets the threshold: `bmm eval` takes the highest score among development clips that are not in the catalogue, and reports results on other recordings and other seeds.

The default threshold is 54, just above the highest score in that calibration (53.5 with the speed search). With the original guess of 12, the three-station demo logged six plays that never happened.

### From matches to plays
- **Alignment, not identity, joins windows.** Two windows belong to the same play only if the position in the recording advanced by the time that passed. That is what separates "the presenter spoke over it for ten seconds" (one play) from "played twice in a row" (two plays).
- **Edges need density.** A single coincidental landmark before a song would move its start by seconds. The start is the first of four supporting landmarks within a second, and the end is the same rule in reverse.
- **Overlap rule.** Two tracks may overlap in a crossfade. A play that is mostly inside a stronger one is dropped: a stretch of audio is paid once.

### Streaming
`ConstellationStream` keeps 13 spectra and one second of candidates, and `StationMonitor` keeps a window of peaks. Peaks are identical for any chunk size, which is tested down to one sample at a time, so a live feed and a recorded file give the same log.

### Synthetic music
Real catalogues cannot be redistributed. The generator separates *composition* from *performance*, so that a tenth of the catalogue are re-recordings of another track: same key, chords, tune and beat, different tempo, timing and instruments. All tracks share twelve-tone tuning, two scales and six chords, so recordings do resemble each other.

## Testing

- The FFT is compared with the definition of the Fourier transform, the index with a `std::map`, the Poisson tail with direct summation.
- WAV parsing is run on every possible truncation of a file under AddressSanitizer.
- Index files with a flipped bit, a missing byte or a newer version are refused.
- Whole programmes are marked against the generator's record of what was played.

## Known limitations

- **Synthetic audio flatters the numbers.** Electronic timbres with stable pitch give cleaner peaks than a live orchestra. The method is known to work on commercial music, but the percentages here belong to this catalogue.
- **Identical audio under two codes** (an album track reissued on a compilation) cannot be separated by listening. The society's database has to decide who is paid.
- **Time-stretching without pitch change** breaks the link between the two scalings. It would need a second search dimension.
- **Plays under 5 seconds** are not logged.
- **End times are early by about 1.5 seconds** at the median, because songs end in a fade.
- Posting width limits one index to 65,536 recordings. Beyond that the catalogue must be split over several indexes.

## Next steps

1. Two-tier index (nightly base plus a small delta) so new releases are found within minutes.
2. Count votes by distinct query frames, to reduce the correlation that inflates scores in repetitive music.
3. Report unknown music that occurs on several stations, as a list of recordings missing from the catalogue.
