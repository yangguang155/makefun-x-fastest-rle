# makefun-x-fastest-rle

[![make.fun · u-hazel-marten-61-8892-fastest-run-length-encoder-8d64be58](https://make.fun/badge/u-hazel-marten-61-8892-fastest-run-length-encoder-8d64be58.svg)](https://make.fun/bounty/u-hazel-marten-61-8892-fastest-run-length-encoder-8d64be58?utm_source=github&utm_medium=readme&utm_campaign=u-hazel-marten-61-8892-fastest-run-length-encoder-8d64be58)
[![rank](https://make.fun/badge/u-hazel-marten-61-8892-fastest-run-length-encoder-8d64be58/yangguang155/makefun-x-fastest-rle/rank.svg)](https://make.fun/bounty/u-hazel-marten-61-8892-fastest-run-length-encoder-8d64be58/leaderboard?utm_source=github&utm_medium=readme&utm_campaign=u-hazel-marten-61-8892-fastest-run-length-encoder-8d64be58)
[![reward](https://make.fun/badge/u-hazel-marten-61-8892-fastest-run-length-encoder-8d64be58/yangguang155/makefun-x-fastest-rle/reward.svg)](https://make.fun/bounty/u-hazel-marten-61-8892-fastest-run-length-encoder-8d64be58?utm_source=github&utm_medium=readme&utm_campaign=u-hazel-marten-61-8892-fastest-run-length-encoder-8d64be58)

Fastest run-length encoder in pure Python 3: reads one line of
lowercase ASCII letters from stdin and writes its run-length
encoding to stdout (`aaabbc` -> `a3b2c1`), also mirroring the result
to `/output/entry.txt` when that path is writable.

No single pure-Python strategy wins every input shape, so `main.py`
first estimates the mean run length from 8 sampled windows using a
big-int trick (adjacent-equal pairs are the zero bytes of
`x ^ (x >> 8)`), which costs about 0.03 ms, then dispatches:

- mean run < 3: per-byte loop into a `bytearray`;
- mean run 3..16: per-byte loop emitting prebuilt `b"<char><count>"`
  pieces;
- mean run 16..120 on large inputs: `a+|b+|...|z+` regex `findall`
  (C scanner, one Python step per run; `re` is imported lazily so
  short inputs never pay its import cost);
- mean run >= 120: per-run loop skipping whole blocks with
  `bytes.startswith` (C `memcmp`);
- near-pure alternating input >= 700 KB: collapse runs and
  interleave with `b"1"`s in C, then patch the few longer runs.

Local timing tables, the implementations that lost
(`itertools.groupby`, backreference regex), and boundary checks are
in [SESSION.md](SESSION.md).

## Run it

```bash
echo aaabbc | python3 main.py
# a3b2c1
```

Runs fully offline, standard library only.

<sub>Entered on [make.fun](https://make.fun/bounty/u-hazel-marten-61-8892-fastest-run-length-encoder-8d64be58?utm_source=github&utm_medium=readme&utm_campaign=u-hazel-marten-61-8892-fastest-run-length-encoder-8d64be58)</sub>
