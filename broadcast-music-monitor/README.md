# 🎙 Broadcast Music Monitor

Listens to a radio station and writes down which recordings it played, from when to when, so that the licence fee reaches the right people. Written from scratch in C++20: the Fourier transform, the audio fingerprints, the search index and the play log. It recognises a song from a few seconds, at any point in it, under a presenter's voice, after heavy broadcast processing, and on stations that play everything 2% fast. An hour of audio takes about five seconds on one core.

On nine hours of synthetic radio that were not used to set the threshold, it found **234 of 234 plays with no false entries**, and 0.6% to 0.8% of the fee went to a different recording than a perfect log would have paid.

![Peaks of ten seconds of music, before and after a broadcast](docs/constellation.svg)

*How it works in one picture. Rings are the loudest points of a clean recording. Dots are the same ten seconds after station processing, a voice and noise. Half the points are still in the same place, and that is plenty.*

## 🏛 Architecture

```mermaid
flowchart LR
    C[Catalogue recordings] --> P1[Spectrogram peaks] --> L1[Pairs of peaks<br/>24-bit hash] --> I[(Immutable index<br/>5 bytes per landmark)]
    R[Station feed<br/>any chunk size] --> P2[Streaming peaks] --> L2[Pairs, 6 s window<br/>every 2 s] --> M[Matcher<br/>votes on one time offset,<br/>17 speeds]
    I --> M --> S[Station monitor<br/>join, trim, resolve overlaps]
    S --> O1[Play log CSV] & O2[Fee split to the penny]
```

Design decisions, trade-offs and limitations are in [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

**Role focus:** Software Engineer · **Stack:** C++20, CMake presets, GoogleTest, AddressSanitizer + UBSan, `std::jthread`, `std::span`, clang-format; no third-party runtime dependencies.

## 🧩 The problem

Radio stations pay a yearly fee to play music. A collecting society shares it out by air time, so it needs to know what was played. Station logs are incomplete and sometimes wrong, and a wrong entry is worse than a missing one: it pays a stranger. Listening has to work on real broadcasts (compressed, noisy, talked over, cut short, crossfaded), must stay silent for music it does not know, and must tell a re-recording from the original, because different people own them.

## ✨ Features

- **Fingerprints that survive a broadcast:** only the positions of spectrogram peaks are kept, which noise, equalisers and compressors barely move.
- **Streaming analysis:** fixed memory for a feed of any length, and the same peaks whatever the chunk size (tested down to one sample at a time).
- **Speed search without re-analysis:** playing a song fast stretches the peak pattern by a constant factor, so the matcher undoes it on the peaks. Trying 17 speeds takes about 4 times as long as one, not 17.
- **Compact index:** sorted postings with a directory, 5 bytes per landmark, read by any number of threads without locks. The file has a version and a checksum and is replaced atomically.
- **Calibrated silence:** the score comes from a chance model that repetitive music breaks, so the threshold is measured on recordings outside the catalogue and tested on others.
- **Play log with judgement:** joins a song across a presenter's link, separates two plays in a row, handles crossfades, and never pays twice for one stretch of audio.
- **Exact money:** largest-remainder split in integer pence that always adds up to the fee.
- **Synthetic radio with known answers:** seeded songs (a tenth are re-recordings of another), voices, adverts with music beds, chart-weighted playlists and broadcast processing.
- **WAV import:** 16-bit PCM or float, any channels and sample rate, with an anti-aliased resampler written for the project.

## 🚀 Quick start

```bash
cmake --preset release && cmake --build --preset release
./build/release/bmm demo
```

With files:

```bash
./build/release/bmm generate --out data --tracks 20 --minutes 10
./build/release/bmm index --catalogue data/catalogue.csv --out data/catalogue.idx
./build/release/bmm monitor --index data/catalogue.idx --recording data/broadcast.wav --speeds --csv log.csv
./build/release/bmm eval --clips 200     # the accuracy table below, about 10 minutes
```

## 📟 Example output

Real output of `bmm demo` on an Apple M2 (three stations, one hour each):

```text
catalogue   300 recordings, 12.3 hours, 8232619 landmarks, 41.4 MB index (10.8 s)

Severn Sound FM
  start     end        secs  ISRC          title                          artist                speed
  00:00:01  00:01:33     93  GBZ072600007  Second Motorway                Copper Assembly       1.000
  00:04:28  00:06:22    113  GBZ072600222  Hollow Weather                 Marrow Lowe           1.000
  00:06:40  00:08:55    135  GBZ072600017  Midnight Shadows               Hessle Street         1.000
  00:08:54  00:11:31    157  GBZ072600006  Golden Arcade                  Copper Union          1.000
  00:11:32  00:12:50     78  GBZ072600012  Hollow Signals                 Low Lowe              1.000
  00:13:36  00:15:29    113  GBZ072600234  Broken Horizon                 Fenn Hart             1.000
  ... 19 more
  found 25 of 25 plays, 0 logged in error; start out by 0.4 s, end by 1.5 s (median)
  60 minutes of audio in 6.84 s on one core (526x real time)

Moorland Gold AM
  start     end        secs  ISRC          title                          artist                speed
  00:00:00  00:01:30     90  GBZ072600036  Northern Platform              Hessle Machine        1.000
  00:01:30  00:03:30    120  GBZ072600029  Amber Saturday (Re-recorded)   Pale Machine          1.000
  00:06:24  00:07:20     56  GBZ072600206  Northern Horizon               Marrow Foxes          1.000
  00:07:45  00:09:13     88  GBZ072600008  Quiet Signals                  Hessle Hart           1.000
  00:09:15  00:10:59    104  GBZ072600015  Silver Staircase               Ada Assembly          1.000
  00:11:00  00:13:35    154  GBZ072600206  Northern Horizon               Marrow Foxes          1.000
  ... 23 more
  found 29 of 29 plays, 0 logged in error; start out by 0.5 s, end by 1.7 s (median)
  60 minutes of audio in 5.58 s on one core (645x real time)

Pulse 103 (plays 2% fast)
  start     end        secs  ISRC          title                          artist                speed
  00:01:07  00:03:04    117  GBZ072600061  Quiet Arcade                   Tin Sisters           1.020
  00:03:52  00:05:27     95  GBZ072600051  Broken Harbour                 Copper Hart           1.020
  00:06:47  00:08:58    131  GBZ072600005  Amber Saturday                 Low Foxes             1.020
  00:08:58  00:10:53    116  GBZ072600053  Golden Lanterns (Re-recorded)  Fenn Parade           1.020
  00:10:56  00:12:31     95  GBZ072600005  Amber Saturday                 Low Foxes             1.020
  00:12:52  00:15:41    170  GBZ072600150  Midnight Weather               Saint Osric Hart      1.020
  ... 24 more
  found 30 of 30 plays, 0 logged in error; start out by 1.0 s, end by 1.5 s (median)
  60 minutes of audio in 3.71 s on one core (969x real time)

licence fee £2,500.00 shared over 54 recordings by seconds on air
   £193.33  4 plays   698 s  Quiet Letters, Juniper Street
   £163.86  6 plays   592 s  Amber Saturday, Low Foxes
   £149.09  4 plays   539 s  Golden Arcade, Copper Union
   £124.85  3 plays   451 s  Broken Rivers, Saint Osric Quarter
   £115.11  3 plays   416 s  Borrowed Arcade, The Calder Foxes
  paid to the wrong recording, against a perfect log: £19.10 (0.76%)
```

### 📊 Accuracy against a simple baseline

The baseline slides a 16-band loudness pattern of the clip along every recording and keeps the best correlation. Both methods get their threshold from 1,000 development clips that are not in the catalogue; the table uses other clips. "Wrong" means a confident answer naming the wrong recording. Output of `bmm eval --clips 200` (200 clips per row, times measured with all cores busy):

```text
300 recordings. Thresholds = highest score of 1000 development clips that are not in the catalogue:
  landmark score 39.6, with speed search 53.5, baseline correlation 0.844

                                           landmarks      + speed search    band correlation
test clips                        right  wrong    ms  right  wrong    ms  right  wrong    ms
clean, 10 s                       100.0%     0   8.0  100.0%     0  11.8   73.5%     0 279.0
clean, 3 s                        100.0%     0   3.2  100.0%     0   5.5   80.5%     0 130.3
station processing, 10 s          100.0%     0   7.2  100.0%     0  11.3   71.5%     0 270.1
white noise 10 dB, 10 s           100.0%     0   7.3  100.0%     0   9.7    2.5%     0 278.5
white noise 0 dB, 10 s             86.5%     0   5.9   78.5%     0   7.7    0.0%     0 265.8
white noise -5 dB, 10 s            13.5%     0   5.3    6.5%     0  10.7    0.0%     0 263.0
voice as loud as music, 10 s      100.0%     0   6.3  100.0%     0   8.8    0.0%     0 275.6
voice 6 dB louder, 10 s            99.0%     0   5.8   94.5%     0   7.3    0.0%     0 270.5
phone near a speaker, 10 s        100.0%     0   6.9  100.0%     0   9.3    0.0%     0 278.0
played 1% fast, 10 s               67.0%     0   7.3  100.0%     0  17.2   31.5%     0 336.5
played 2.3% fast, 10 s              0.0%     0   5.0  100.0%     0  15.7    0.0%     0 299.3
2.3% fast + processing + 5 dB       0.0%     0   5.6   97.0%     0  13.2    0.0%     0 292.9

false alarms on 1000 test clips not in the catalogue: 0, 0, 0
```

- **Noise is what separates them.** The baseline needs the quiet parts of the spectrum to stay quiet; at 10 dB of noise it is down to 2.5%. Peaks are unaffected until the noise is as loud as the music.
- **The speed search has a price.** Seventeen chances to be wrong need a stricter threshold (53.5 instead of 39.6), which costs 8 points in heavy noise. It is worth it: without it, a station playing 2.3% fast is invisible.
- **It fails at -5 dB**, where the noise is nearly twice as strong as the music. It then says nothing, which is the right failure.

These are synthetic songs. Expect lower figures on real music, especially orchestral or live recordings.

### ⏱ Benchmarks

`cmake --preset release -DBUILD_BENCHMARKS=ON && cmake --build --preset release && ./build/release/bmm_bench`:

```text
spectrogram + peaks         4388x real time on one core

    tracks    landmarks   index MB     6 s query ms  with 17 speeds ms
       100      2725789       13.9             0.41               1.77
       200      5440717       27.5             0.74               3.22
       400     11115618       55.8             1.43               6.14
```

Query time grows with the catalogue because common hashes get longer lists. At 400 recordings, a query every two seconds leaves room for hundreds of stations per core.

## 🏗 Project structure

```
broadcast-music-monitor/
├── include/bmm/, src/
│   ├── core            # Result<T>, formatting, CRC-32, parallel_for
│   ├── fft, dsp, wav   # real FFT, resampler, filters, WAV files
│   ├── constellation   # streaming peaks, landmarks, hashes
│   ├── index           # compact inverted index and its file format
│   ├── matcher         # offset voting, scoring, speed search
│   ├── monitor         # windows to plays, overlap rules, quality against the truth
│   ├── royalty         # fee split and misallocation
│   ├── synth, broadcast        # songs, voices and radio programmes
│   └── evaluation, band_baseline   # damaged clips, calibration, the baseline
├── apps/main.cpp       # the bmm command line tool
├── bench/              # timings
├── tests/              # 83 GoogleTest cases
└── docs/               # ARCHITECTURE.md, constellation.svg
```

## 🎯 Skills demonstrated

- **Turning a paper into a system:** landmark fingerprinting from the signal processing to a play log someone can be paid from.
- **Performance by design:** allocation-free FFT, an O(n) sliding maximum, cache-friendly sorted arrays instead of a hash map, with measurements.
- **Honest evaluation:** a baseline, thresholds set on separate recordings, held-out seeds, and a section on where it fails.
- **Modern, safe C++:** value types and RAII only, `Result<T>` for files and input, immutable sharing between threads, strict warnings as errors, clean ASan and UBSan runs.
- **Defensive file handling:** every truncation of a WAV file and damaged index files are part of the tests.
- **Business framing:** quality is reported as money paid to the wrong person, not only as accuracy.

## 🧪 Running tests

```bash
cmake --preset dev && cmake --build --preset dev && ctest --preset dev
```

83 tests under AddressSanitizer and UndefinedBehaviorSanitizer: the FFT against its definition, the index against a `std::map`, peaks for five chunk sizes, every catalogue track found at the right place, six kinds of damage, re-recordings told apart, silence for unknown music, play joining and splitting, damaged files, and fee splits that add up for 300 random cases.

## 📄 License

MIT. Songs, artists, stations and codes are invented and all audio is generated.
