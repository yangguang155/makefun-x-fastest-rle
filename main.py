import sys

# Fastest run-length encoder: sample the mean run length in C
# (big-int trick), then dispatch to the path that won local timing
# for that regime. Only sys is imported up front; re is imported
# lazily inside the two paths that need it, so short inputs never
# pay its ~7 ms import cost.


def _combo():
    dig = [str(i).encode() for i in range(64)]
    combo = [None] * 128
    for k in range(97, 123):
        c = bytes([k])
        combo[k] = [c + dig[n] for n in range(64)]
    return combo


def _manual(data):
    # Per-byte loop into a bytearray: fastest when runs are short.
    out = bytearray()
    ap = out.append
    ex = out.extend
    prev = data[0]
    n = 1
    for c in data[1:]:
        if c == prev:
            n += 1
        else:
            ap(prev)
            if n < 10:
                ap(48 + n)
            else:
                ex(str(n).encode())
            prev = c
            n = 1
    ap(prev)
    if n < 10:
        ap(48 + n)
    else:
        ex(str(n).encode())
    return bytes(out)


def _parts(data):
    # Per-byte loop, one prebuilt b"<char><count>" piece per run:
    # fastest for medium runs (avg roughly 3..16).
    combo = _combo()
    parts = []
    ap = parts.append
    prev = data[0]
    n = 1
    for c in data[1:]:
        if c == prev:
            n += 1
        else:
            try:
                ap(combo[prev][n])
            except (IndexError, TypeError):
                ap(bytes([prev]) + str(n).encode())
            prev = c
            n = 1
    try:
        ap(combo[prev][n])
    except (IndexError, TypeError):
        ap(bytes([prev]) + str(n).encode())
    return b"".join(parts)


def _regex_runs(data):
    # a+|b+|...|z+ findall: C scanner, one Python step per run.
    # Fastest for long-ish runs when the input is big enough to
    # amortise importing re (~7 ms CPU measured locally).
    import re

    combo = _combo()
    parts = []
    ap = parts.append
    pat = re.compile(
        rb"a+|b+|c+|d+|e+|f+|g+|h+|i+|j+|k+|l+|m+"
        rb"|n+|o+|p+|q+|r+|s+|t+|u+|v+|w+|x+|y+|z+"
    )
    for r in pat.findall(data):
        n = len(r)
        try:
            ap(combo[r[0]][n])
        except (IndexError, TypeError):
            ap(r[:1] + str(n).encode())
    return b"".join(parts)


def _chunk(data, max_chunk):
    # Per-run loop skipping whole blocks with bytes.startswith
    # (C memcmp): fastest when runs are very long.
    combo = _combo()
    cache = {}
    parts = []
    ap = parts.append
    i = 0
    length = len(data)
    while i < length:
        c = data[i]
        j = i + 1
        if j >= length or data[j] != c:
            ap(combo[c][1])
            i = j
            continue
        chunks = cache.get(c)
        if chunks is None:
            sizes = []
            s = max_chunk
            while s >= 1:
                sizes.append(s)
                s >>= 1
            chunks = cache[c] = [bytes([c]) * s for s in sizes]
        for ch in chunks:
            s = len(ch)
            while data.startswith(ch, j):
                j += s
        n = j - i
        try:
            ap(combo[c][n])
        except (IndexError, TypeError):
            ap(bytes([c]) + str(n).encode())
        i = j
    return b"".join(parts)


def _bulk_alt(data):
    # Near-pure alternating input (almost every run has length 1):
    # collapse runs and interleave with b"1"s in C, then patch the
    # few longer runs found by a second C scan.
    import re

    pat = re.compile(rb"(.)\1+")
    run_chars = pat.sub(rb"\1", data)
    digits = bytearray(b"1" * len(run_chars))
    extra = 0
    big = []
    for m in pat.finditer(data):
        start, end = m.span()
        n = end - start
        pos = start - extra
        if n < 10:
            digits[pos] = 48 + n
        else:
            ds = str(n).encode()
            digits[pos] = ds[0]
            big.append((pos, ds[1:]))
        extra += n - 1
    out = bytearray(2 * len(run_chars))
    out[0::2] = run_chars
    out[1::2] = digits
    for pos, rest in reversed(big):
        out[2 * pos + 2 : 2 * pos + 2] = rest
    return bytes(out)


def _avg_run(data):
    # Estimate mean run length from 8 windows spread over the input.
    # Adjacent-equal pairs in a window are the zero bytes of
    # x ^ (x >> 8) for x = int.from_bytes(window, "little"), so the
    # whole estimate is a few C big-int ops (~0.03 ms for 8 KiB).
    length = len(data)
    total = 8192 if length >= 100000 else 2048
    per = total // 8
    runs = 0
    sampled = 0
    for i in range(8):
        start = (length - per) * i // 7
        win = data[start : start + per]
        sampled += len(win)
        x = int.from_bytes(win, "little")
        y = (x ^ (x >> 8)).to_bytes(len(win), "little")
        runs += len(win) - y[:-1].count(0)
    return sampled / runs


# Dispatch thresholds, chosen from local timing of each path across
# mean run lengths: below _SHORT_LIMIT the sampling overhead is not
# worth paying; _BULK_ALT_* gates the alternating-input bulk path to
# inputs large enough to amortise importing re; the avg-run cutoffs
# mark where _manual / _parts / _regex_runs / _chunk each start
# winning; _REGEX_MIN_LEN keeps small inputs off the re import, and
# _CHUNK_BIG_AVG switches _chunk to 64 KiB skip blocks.
_SHORT_LIMIT = 4096
_BULK_ALT_MAX_AVG = 1.005
_BULK_ALT_MIN_LEN = 700000
_MANUAL_MAX_AVG = 3
_PARTS_MAX_AVG = 16
_REGEX_MAX_AVG = 120
_REGEX_MIN_LEN = 250000
_CHUNK_BIG_AVG = 1000


def solve(data):
    length = len(data)
    if length < _SHORT_LIMIT:
        return _manual(data) if length else b""
    avg = _avg_run(data)
    if avg <= _BULK_ALT_MAX_AVG and length >= _BULK_ALT_MIN_LEN:
        return _bulk_alt(data)
    if avg < _MANUAL_MAX_AVG:
        return _manual(data)
    if avg < _PARTS_MAX_AVG:
        return _parts(data)
    if avg < _REGEX_MAX_AVG:
        return _regex_runs(data) if length >= _REGEX_MIN_LEN else _parts(data)
    return _chunk(data, 65536 if avg >= _CHUNK_BIG_AVG else 512)


def main():
    data = sys.stdin.buffer.read().strip()
    out = solve(data)
    sys.stdout.buffer.write(out)
    try:
        with open("/output/entry.txt", "wb") as f:
            f.write(out)
    except Exception:
        pass


if __name__ == "__main__":
    main()
