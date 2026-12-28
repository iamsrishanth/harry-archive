"""Inspect what dedupe_repeats removes, with alignment offsets, for tuning."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import merge  # noqa: E402

files = sorted(Path(__file__).parents[1].joinpath("transcripts").glob("b*.json"))
seqs = [merge.load_screenshot(f) for f in files]
m = merge.collapse_partials(merge.merge_screenshots(seqs))
print("before", len(m))

DELTAS = (0, -1, 1, -2, 2, -3, 3, -4, 4, -5, 5)
out = list(m)
i = 0
removed = 0
while i < len(out):
    best, best_off, best_delta, best_j = 0, None, None, None
    for j in range(max(0, i - 200), i):
        if not merge.joinable(out[j], out[i]):
            continue
        for delta in DELTAS:
            k = 0
            while (i + k < len(out) and j + k < i and k <= 120
                   and 0 <= i + k + delta < len(out)
                   and merge.joinable(out[j + k], out[i + k + delta])):
                k += 1
            if k > best:
                best, best_off, best_delta, best_j = k, i - j, delta, j
    big = sum(1 for e in out[i:i + best] if len(merge.norm(e.get("text", ""))) >= 15)
    cross = sum(1 for a, b in zip(out[best_j:best_j + best], out[i:i + best])
                if a.get("source") != b.get("source")) if best_j is not None else 0
    decision = "REMOVE" if 4 <= best <= 120 and big * 2 >= best and cross * 2 >= best else "keep"
    if best >= 4:
        sample = " | ".join(x["text"][:22].encode("ascii", "replace").decode() for x in out[i:i + min(best, 4)])
        print(f"{i:4d} run={best:2d} off={best_off} delta={best_delta:+d} {decision:6s} {sample}")
    if decision == "REMOVE":
        removed += best
        del out[i:i + best]
        continue
    i += 1
print("after", len(out), "removed", removed)
