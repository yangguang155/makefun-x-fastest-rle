# Session notes — Fastest Run-Length Encoder

## Scoring

Brief: Python 3.13 reads one line of lowercase ASCII letters from
stdin, outputs run-length encoding (`aaabbc` -> `a3b2c1`). Among
entries passing all hidden tests, the one with the least CPU time
over repeated timing wins. So startup/import cost counts, and the
input shape (length, run-length distribution) is unknown — the
entry has to be fast across regimes, not just on one benchmark.

Local machine: Python 3.12.3, CPU-throttled VM (times inflated,
ratios are what matter). All times below are best-of-N
`time.process_time()` for the encode step alone unless marked e2e.

## Import costs (50 process starts, wall)

| import | extra vs bare interpreter |
|---|---|
| `import sys` / `import os` | ~0 ms (already loaded) |
| `from itertools import groupby` | ~0 ms here, ~1 ms with `-S` |
| `import re` | ~7 ms per start |

`re` is therefore imported lazily, only on paths where the input is
large enough to amortise it.

## Implementations timed (1M chars, ms)

Datasets: `single` = 1M x `a`; `alt` = `ab` x 500k;
`random` = uniform lowercase; `mixed<=20` = uniform run lengths
1..20 (mean ~10.5); `mixed<=100` mean ~50; `mixed<=1000` mean ~340.

| implementation | single | alt | random | mixed<=20 | mixed<=100 | mixed<=1000 |
|---|---:|---:|---:|---:|---:|---:|
| itertools.groupby + len(list(g)) | 13.0 | 363 | 359 | 49.5 | — | — |
| regex finditer `(.)\1*` | 62.7 | 612 | 591 | 78.7 | — | — |
| regex findall `((.)\2*)` | 73.2 | 530 | 508 | 70.1 | — | — |
| regex sub + callback `(.)\1*` | 61.4 | 644 | 633 | 82.3 | — | — |
| manual per-byte loop (parts+encode) | 34.8 | 266 | 259 | 44.1 | — | — |
| manual per-byte loop into bytearray | 34.6 | 77.7 | 77.0 | 33.0 | 27.5 | 30.4 |
| manual loop + prebuilt char+count pieces | 34.5 | 103 | 100 | 29.9 | 30.2 | 30.9 |
| regex findall `a+\|b+\|...\|z+` + pieces | 0.53 | 243 | 374 | 37.5 | 11.8 | 2.4 |
| chunk-skip per run (`bytes.startswith` blocks) | 0.05 | 199 | 183 | 255* | 63* | 8.1 |
| bulk collapse+interleave (backref) | 121 | 64.7 | 93.5 | 235 | 74.2 | 38.4 |

\* chunk-skip with 64 KiB max block; smaller blocks help medium
runs but it still loses to the regex/parts paths there, so it is
only dispatched for mean run >= 120.

Key findings:

- Backreference regex `(.)\1*` is slow everywhere (per-char
  backref matching); the alternation `a+|b+|...|z+` is ~100x
  faster on long runs.
- `groupby` materialises each group (`len(list(g))`; `sum(g)//k`
  was also tried, similar) and never wins a regime.
- Short runs are won by the plain per-byte `bytearray` loop;
  medium runs by emitting prebuilt `b"<char><count>"` pieces
  (table build ~0.11 ms, only built on those paths).
- Very long runs are won by `bytes.startswith` block skipping
  (C memcmp, no `re` import): 1M single char in 0.05 ms.
- Pure alternating input is won by bulk collapse + interleave,
  but only when almost every run has length 1 (random input,
  mean run 1.04, already loses), so it is gated on sampled
  mean run <= 1.005 and length >= 700k to cover the `re` import.

## Dispatch

Mean run length is estimated from 8 windows spread over the input
(8 KiB total for inputs >= 100k, else 2 KiB; ~0.03 ms): for a
window `w`, adjacent-equal pairs are the zero bytes of
`x ^ (x >> 8)` where `x = int.from_bytes(w, "little")`, so
runs = len(w) - zero_count. Inputs under 4 KiB skip sampling and
use the bytearray loop directly (startup dominates there anyway).

Thresholds: mean < 3 bytearray loop; 3..16 pieces loop;
16..120 regex findall if length >= 250k else pieces loop;
>= 120 chunk-skip (max block 64 KiB if the sampled mean saturates
the window, else 512).

## Boundary checks (all pass, every dispatch path forced)

- empty input -> empty output; lone newline -> empty output
- `aaabbc` with and without trailing newline -> `a3b2c1`
- single char `a` -> `a1`; `abc` -> `a1b1c1`
- run length >= 10: `a` x 12 -> `a12`; `a` x 100000 -> `a100000`
- random/mixed inputs up to 200k across run regimes 1..1000,
  each path compared against a reference implementation

## End-to-end (child CPU incl. interpreter startup, best of 5)

Local startup alone is ~29 ms on this throttled VM, so these are
upper bounds; the encode-step table above is the discriminator.

| input | child CPU |
|---|---:|
| `aaabbc` | 28.7 ms |
| alt 10k / mixed<=20 10k | 30.2 / 30.5 ms |
| single 1M | 32.7 ms |
| alt 1M | 110.9 ms |
| random 1M | 115.2 ms |
| mixed<=20 1M | 67.5 ms |
| mixed<=100 1M | 52.4 ms |
| mixed<=1000 1M | 37.8 ms |
