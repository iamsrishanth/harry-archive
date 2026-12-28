"""Build messages.js for the local archive from the per-batch transcripts.

- stitches overlapping screenshots into one ordered conversation
- collapses messages that were cut at a slice boundary
- redacts phone numbers and identity-document details
- summarises shared media instead of embedding previews
"""
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from merge import REPLY_PREFIX as REPLY, build, norm  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
TRANSCRIPTS = ROOT / "transcripts"
OUT = ROOT / "messages.js"

PHONE = re.compile(r"(?:\+?\d[\d \-]{8,}\d)")
ID_DOC = re.compile(r"(adhaar|aadhaar|adhar)", re.IGNORECASE)
PERSON = re.compile(r"\b(harish babu|bongani harish babu)\b", re.IGNORECASE)
DOB = re.compile(r"\b(DOB|date of birth)\s*[:·]?\s*\d{2}/\d{2}/\d{4}", re.IGNORECASE)
# the account owner's name, as written in the chat (also inside reply quotes)
ACCOUNT_NAME = re.compile(r"\btanvi+\b", re.IGNORECASE)


def redact(text: str) -> str:
    if ID_DOC.search(text):
        detail = "photo" if re.search(r"\bphoto\b", text, re.IGNORECASE) else "number or details"
        return f"Identity document {detail} redacted."
    text = PERSON.sub("the person in the document", text)
    text = DOB.sub("date of birth redacted", text)
    text = ACCOUNT_NAME.sub("[name redacted]", text)

    def phone(m):
        digits = re.sub(r"\D", "", m.group(0))
        if len(digits) < 10:
            return m.group(0)
        return f"[phone number redacted, ends {digits[-2:]}]"

    return PHONE.sub(phone, text)


def slug(text: str) -> str:
    s = norm(text)[:40].strip().replace(" ", "-")
    return s or "mark"


def attach_media(merged: list) -> list:
    """Attach an extracted thumbnail to each shared-media message.

    Thumbnails were detected per screenshot in reading order, so the k-th media
    message of a screenshot gets its k-th crop.
    """
    manifest_path = ROOT / "media-manifest.json"
    if not manifest_path.exists():
        return merged
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    seen: dict = {}
    for m in merged:
        if m.get("kind") in ("text", "sticker", "time", "system", None):
            continue
        src = Path(m.get("source", "")).name
        crops = manifest.get(src) or []
        i = seen.get(src, 0)
        seen[src] = i + 1
        if i < len(crops):
            m["thumb"] = crops[i]["file"]
            m["thumbW"] = crops[i]["w"]
            m["thumbH"] = crops[i]["h"]
    return merged


def main() -> None:
    merged = attach_media(build(TRANSCRIPTS))
    messages, seen = [], set()
    for m in merged:
        text = redact(m.get("text", "")).strip()
        if m.get("kind") == "sticker":
            # transcriptions sometimes append a descriptor to the emoji
            text = re.sub(r"\s*emoji sticker$", "", text, flags=re.IGNORECASE).strip()
        if not text:
            continue
        speaker = m.get("speaker", "left")
        kind = m.get("kind", "text")
        # the same bubble captured twice in overlapping screenshots
        key = (speaker, norm(REPLY.sub("", text)))
        if messages and messages[-1]["key"] == key:
            continue
        if kind not in ("text", "sticker", "time", "system"):
            # media placeholders repeat across captures: keep one per speaker
            key = (speaker, "media", norm(text))
            if key in seen:
                continue
            seen.add(key)
        entry = {"speaker": speaker, "kind": kind, "text": text, "key": key}
        if m.get("thumb"):
            entry["thumb"] = m["thumb"]
            entry["thumbW"] = m.get("thumbW")
            entry["thumbH"] = m.get("thumbH")
        if m.get("timeLabel"):
            entry["timeLabel"] = m["timeLabel"]
        messages.append(entry)

    # stable time marks, used for the sidebar index
    counts, marks = {}, []
    for m in messages:
        if m["speaker"] == "time":
            counts[m["text"]] = counts.get(m["text"], 0) + 1
    for label, n in counts.items():
        marks.append({"text": label, "anchor": "mark-" + slug(label), "count": n})
    seen_labels = set()
    for m in messages:
        if m["speaker"] == "time":
            label = m["text"]
            m["anchor"] = "mark-" + slug(label) if label not in seen_labels else ""
            seen_labels.add(label)

    talk = [m for m in messages if m["speaker"] in ("left", "right")]
    left = sum(1 for m in talk if m["speaker"] == "left")
    right = len(talk) - left
    media = [m for m in talk if m["kind"] not in ("text", "sticker")]
    media_total = len(media)

    kinds = [("reel", "Reels", "▶", "Shared videos"), ("photo", "Photos", "◫", "Shared pictures"),
             ("system", "Calls & system notes", "⌁", "Call notices and contact cards")]
    gallery = []
    for kind, title, mark, note in kinds:
        items = [m for m in media if m["kind"] == kind]
        if items:
            thumbs = [{"src": m["thumb"], "caption": m["text"], "speaker": m["speaker"]}
                      for m in items if m.get("thumb")]
            gallery.append({"title": title, "mark": mark, "count": len(items), "note": note,
                            "thumbs": thumbs})

    data = {
        "title": "Harry & the account owner",
        "total": len(talk) + sum(1 for m in messages if m["speaker"] == "time"),
        "messageCount": len(talk),
        "speakers": {"left": left, "right": right},
        "mediaTotal": media_total,
        "marks": marks,
        "gallery": gallery,
        "messages": [{k: v for k, v in m.items() if k != "key"} for m in messages],
    }
    OUT.write_text("/* Local archive data. Generated by tools/build.py - do not edit by hand. */\nwindow.ARCHIVE = "
                   + json.dumps(data, ensure_ascii=False, indent=1) + ";\n", encoding="utf-8")
    print(f"{len(talk)} messages ({left} Harry / {right} account owner), {media_total} shared items, {len(marks)} time marks -> {OUT}")


if __name__ == "__main__":
    main()
