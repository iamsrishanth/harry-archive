"""Extract shared-media thumbnails (photos, reels, posts) from the chat screenshots.

The screenshots are dark Instagram DM threads: media cards are the only large
bright rectangles inside the thread. For each slice we find bright connected
regions, keep card-sized ones, cut them out of the full-resolution image, and
save them under media/. The build then attaches them to the matching messages.
"""
import hashlib
import json
import sys
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
SLICES = ROOT / "slices"
MEDIA = ROOT / "media"
MANIFEST = ROOT / "media-manifest.json"

MIN_W, MIN_H = 180, 160      # a card is at least this big
MAX_W, MAX_H = 1080, 2200    # and never wider than the screen
BRIGHT = 90                 # sum of RGB above the near-black thread background


def regions(im: Image.Image):
    """Coarse bright-region detection on a downscaled grid, merged into boxes."""
    small = im.convert("RGB").resize((im.width // 4, im.height // 4))
    px = small.load()
    w, h = small.size
    mask = [[sum(px[x, y]) > BRIGHT for x in range(w)] for y in range(h)]
    boxes = []
    for y in range(h):
        x = 0
        while x < w:
            if mask[y][x]:
                x0 = x
                while x < w and mask[y][x]:
                    x += 1
                boxes.append([x0, y, x, y + 1])
            else:
                x += 1
    # merge boxes that touch vertically and overlap horizontally
    merged = True
    while merged:
        merged = False
        out = []
        while boxes:
            a = boxes.pop()
            for b in boxes:
                if not (a[2] <= b[0] or b[2] <= a[0] or a[3] < b[1] - 1 or b[3] < a[1] - 1):
                    b[0], b[1], b[2], b[3] = min(a[0], b[0]), min(a[1], b[1]), max(a[2], b[2]), max(a[3], b[3])
                    merged = True
                    break
            else:
                out.append(a)
        boxes = out
    return [[x0 * 4, y0 * 4, x1 * 4, y1 * 4] for x0, y0, x1, y1 in boxes]


def tighten(crop: Image.Image, pad: int = 6) -> Image.Image:
    """Trim the dark thread background around a card."""
    px = crop.convert("RGB").load()
    w, h = crop.size
    xs, ys = [], []
    for y in range(0, h, 3):
        for x in range(0, w, 3):
            if sum(px[x, y]) > BRIGHT:
                xs.append(x)
                ys.append(y)
    if not xs:
        return crop
    x0, y0 = max(0, min(xs) - pad), max(0, min(ys) - pad)
    x1, y1 = min(w, max(xs) + pad), min(h, max(ys) + pad)
    if x1 - x0 < 80 or y1 - y0 < 80:
        return crop
    return crop.crop((x0, y0, x1, y1))


def is_card(box, size, stats) -> bool:
    x0, y0, x1, y1 = box
    w, h = x1 - x0, y1 - y0
    if w < MIN_W or h < MIN_H or w > MAX_W or h > MAX_H:
        return False
    # the header block (avatar, name, buttons) sits at the top of every slice
    if y1 < 420:
        return False
    # shared photos / reels / posts are cards: portrait reels are tall, photo
    # posts are wide, but nothing is a long thin strip
    if h < 150 or h > w * 2.6:
        return False
    # a thumbnail is a picture: many distinct colors. Text bubbles are flat
    # dark grey with a couple of text colors.
    distinct, colorful = stats
    if distinct < 120 or colorful < 0.25:
        return False
    return True


def is_bubble_color(r: int, g: int, b: int) -> bool:
    """Instagram DM bubble fills: purple (outgoing, any shade) or flat grey."""
    purple = b > 100 and b > g + 45 and r > 60 and r < b
    grey = abs(r - g) < 22 and abs(g - b) < 22 and 30 < r < 120
    return purple or grey


def thumbnail_stats(crop: Image.Image):
    """(distinct colors, fraction of colorful non-bubble pixels) for a crop."""
    small = crop.convert("RGB").resize((80, max(1, int(80 * crop.height / crop.width))))
    colors = small.getcolors(maxcolors=100000) or []
    total = small.width * small.height
    colorful = 0
    for count, (r, g, b) in colors:
        if is_bubble_color(r, g, b):
            continue
        if max(r, g, b) - min(r, g, b) > 28:
            colorful += count
    return len(colors), colorful / total


def main() -> None:
    MEDIA.mkdir(exist_ok=True)
    manifest = {}
    for path in sorted(SLICES.glob("*.png")):
        im = Image.open(path)
        found = []
        for box in regions(im):
            x0, y0, x1, y1 = box
            crop = tighten(im.crop((x0, y0, x1, y1)).convert("RGB"))
            if not is_card(box, im.size, thumbnail_stats(crop)):
                continue
            data = crop.tobytes()
            digest = hashlib.sha256(data).hexdigest()[:12]
            name = f"{path.stem}-{digest}.png"
            target = MEDIA / name
            if not target.exists():
                crop.save(target)
            found.append({"file": f"media/{name}", "box": box, "w": crop.width, "h": crop.height})
        manifest[path.name] = found
        print(path.name, len(found))
    MANIFEST.write_text(json.dumps(manifest, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()
