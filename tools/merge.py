"""Merge per-batch Instagram DM transcriptions into one ordered message list.

The screenshots are overlapping captures of one long chat, so the same
message appears in several images. This module stitches the per-screenshot
sequences together by matching the tail of what we already have against the
head of the next screenshot.
"""
import json
import re
from difflib import SequenceMatcher
from pathlib import Path

REPLY_PREFIX = re.compile(r"^\[replying to:[^\]]*\]\s*", re.IGNORECASE)


def norm(text: str) -> str:
    text = REPLY_PREFIX.sub("", text or "")
    text = text.lower()
    text = re.sub(r"[^a-z0-9\u0c00-\u0c7f]+", " ", text)
    return re.sub(r"\s+", " ", text).strip()


def similar(a: str, b: str) -> bool:
    na, nb = norm(a), norm(b)
    if not na or not nb:
        return na == nb
    if na == nb:
        return True
    if len(na) > 12 and len(nb) > 12 and (na.startswith(nb) or nb.startswith(na)):
        return True
    return SequenceMatcher(None, na, nb).ratio() >= 0.88


def joinable(a: dict, b: dict) -> bool:
    """True when two entries are the same message, possibly cut mid-bubble."""
    if a.get("speaker") != b.get("speaker"):
        return False
    ta, tb = a.get("text", ""), b.get("text", "")
    ra, rb = REPLY_PREFIX.match(ta), REPLY_PREFIX.match(tb)
    if ra and rb:
        return True  # both are quote bubbles of the same quoted message
    if ra and not REPLY_PREFIX.sub("", ta).strip():
        return True  # quote bubble still waiting for its body
    if rb and not REPLY_PREFIX.sub("", tb).strip():
        return True
    na, nb = norm(ta), norm(tb)
    if not na or not nb:
        return True
    if na == nb:
        return True
    if len(na) > 12 and len(nb) > 12 and (na.startswith(nb) or nb.startswith(na)):
        return True
    return SequenceMatcher(None, na, nb).ratio() >= 0.88


def same_msg(a: dict, b: dict) -> bool:
    if a.get("speaker") != b.get("speaker"):
        # a message can be read as left/right inconsistently between slices
        if {a.get("speaker"), b.get("speaker")} == {"left", "right"}:
            return False
    return joinable(a, b)


def load_screenshot(path: Path) -> list:
    data = json.loads(path.read_text(encoding="utf-8"))
    out = []
    for sl in data.get("slices", []):
        for m in sl.get("messages", []):
            m = dict(m)
            m["source"] = sl.get("file", "")
            text = (m.get("text") or "").strip()
            if not text:
                continue
            m["text"] = text
            # overlapping slices of the same screenshot repeat bubbles, and a
            # bubble cut at a slice edge can appear twice: drop the repeat,
            # keep the longer reading of the two
            if out and joinable(out[-1], m):
                if len(norm(text)) > len(norm(out[-1]["text"])):
                    out[-1] = m
                continue
            out.append(m)
    return out


def overlap_len(merged: list, incoming: list) -> int:
    """Longest k where the last k merged messages match the first k incoming."""
    best = 0
    limit = min(len(merged), len(incoming), 40)
    for k in range(limit, 0, -1):
        tail = merged[-k:]
        head = incoming[:k]
        if all(joinable(a, b) for a, b in zip(tail, head)):
            best = k
            break
    return best


def merge_screenshots(sequences: list) -> list:
    merged = []
    for seq in sequences:
        k = 0
        if merged:
            # best alignment of the start of this capture inside the recent
            # merged run: overlap may be anchored on a later message, so a
            # plain tail match is not enough
            window = min(len(merged), 80)
            for j in range(len(merged) - window, len(merged)):
                m = 0
                while (j + m < len(merged) and m < len(seq) and m < 40
                       and joinable(merged[j + m], seq[m])):
                    m += 1
                if m >= 2 and m > k:
                    k = m
            # a capture that starts exactly where the thread already ends
            if k == 0:
                k = overlap_len(merged, seq)
        rest = seq[k:]
        if merged and rest:
            # stitch a message cut across the boundary
            last = merged[-1]
            nxt = rest[0]
            if last.get("speaker") == nxt.get("speaker") and norm(nxt["text"]).startswith(
                    norm(last["text"])[: max(12, len(norm(last["text"])) - 3)]):
                if len(norm(nxt["text"])) > len(norm(last["text"])):
                    merged[-1] = nxt
                    rest = rest[1:]
        merged.extend(rest)
    return merged


def collapse_partials(msgs: list) -> list:
    """Join messages that are the same bubble cut at a slice boundary."""
    out = []
    for m in msgs:
        if out:
            prev = out[-1]
            if prev.get("speaker") == m.get("speaker") and prev.get("kind") == m.get("kind", "text") == "text":
                raw_p, raw_m = prev["text"], m["text"]
                np_, nm = norm(raw_p), norm(raw_m)
                if np_ and nm and np_ != nm and (np_.startswith(nm) or nm.startswith(np_)):
                    longer = prev if len(np_) > len(nm) else m
                    shorter = m if longer is prev else prev
                    if len(norm(shorter["text"])) >= 12:
                        out[-1] = longer
                        continue
                # quote bubble with no body, followed by the body itself
                if REPLY_PREFIX.match(raw_p) and not REPLY_PREFIX.sub("", raw_p).strip() and not REPLY_PREFIX.match(raw_m):
                    m = dict(m)
                    m["text"] = raw_p.rstrip() + " " + raw_m
                    out[-1] = m
                    continue
        out.append(m)
    return out


def dedupe_repeats(msgs: list, min_run: int = 4, max_run: int = 120, window: int = 200) -> list:
    """Remove runs of messages that repeat an earlier run (overlapping captures).

    A run is removed only when it starts at the same relative alignment as an
    earlier match (`i - j` stays constant across the run), spans at least
    `min_run` consecutive matching messages, is no longer than `max_run`, and
    is mostly substantial text rather than one or two word turns.
    """
    out = list(msgs)

    def substantial(entries) -> bool:
        big = sum(1 for e in entries if len(norm(e.get("text", ""))) >= 15)
        return big * 2 >= len(entries)

    i = 0
    while i < len(out):
        best_len, best_off, best_j = 0, None, None
        for j in range(max(0, i - window), i):
            if not joinable(out[j], out[i]):
                continue
            # align with drift: a capture can start a few bubbles before or
            # after where the previous one ended
            for delta in (0, -1, 1, -2, 2, -3, 3, -4, 4, -5, 5):
                k = 0
                while (i + k < len(out) and j + k < i and k <= max_run
                       and joinable(out[j + k], out[i + k + delta] if 0 <= i + k + delta < len(out) else {"text": ""})):
                    k += 1
                if k > best_len:
                    best_len, best_off, best_j = k, i - j, j
        if min_run <= best_len <= max_run and substantial(out[i:i + best_len]):
            # a genuine repetition in the chat comes from the same capture;
            # an overlap artifact comes from a different screenshot
            cross = sum(1 for a, b in zip(out[best_j:best_j + best_len], out[i:i + best_len])
                        if a.get("source") != b.get("source"))
            if cross * 2 >= best_len:
                del out[i:i + best_len]
                continue
        i += 1
    return out


def build(transcript_dir: Path) -> list:
    files = sorted(transcript_dir.glob("b*.json"))
    sequences = [load_screenshot(f) for f in files]
    merged = merge_screenshots(sequences)
    merged = collapse_partials(merged)
    merged = dedupe_repeats(merged)
    return merged
