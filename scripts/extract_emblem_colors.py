import json
import sys
from collections import Counter
from PIL import Image


def extract_colors(img_path: str):
    im = Image.open(img_path).convert("RGBA")
    im.thumbnail((96, 96))
    pixels = list(im.getdata())

    vibrant = Counter()
    all_opaque = Counter()
    for r, g, b, a in pixels:
        if a < 140:
            continue
        # Quantize to 24-step buckets so nearby shades group cleanly
        qr = min(255, (r // 24) * 24 + 12)
        qg = min(255, (g // 24) * 24 + 12)
        qb = min(255, (b // 24) * 24 + 12)
        all_opaque[(qr, qg, qb)] += 1
        mx, mn = max(r, g, b), min(r, g, b)
        sat = (mx - mn) / max(1, mx)
        if sat > 0.25 and mx > 55:
            vibrant[(qr, qg, qb)] += 1

    picked = []
    source = vibrant.most_common(12) if len(vibrant) >= 1 else all_opaque.most_common(12)
    for col, _ in source:
        if all(sum(abs(col[i] - p[i]) for i in range(3)) > 95 for p in picked):
            picked.append(list(col))
        if len(picked) >= 3:
            break

    # Fill secondary/accent from remaining opaque colors if needed
    for col, _ in all_opaque.most_common(12):
        if len(picked) >= 3:
            break
        if all(sum(abs(col[i] - p[i]) for i in range(3)) > 80 for p in picked):
            picked.append(list(col))

    while len(picked) < 3:
        picked.append([255, 255, 255] if len(picked) == 1 else [255, 208, 0])

    return {"primary": picked[0], "secondary": picked[1], "accent": picked[2]}


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print(json.dumps({"primary": [0, 229, 255], "secondary": [255, 255, 255], "accent": [255, 208, 0]}))
        sys.exit(0)
    try:
        print(json.dumps(extract_colors(sys.argv[1])))
    except Exception:
        print(json.dumps({"primary": [0, 229, 255], "secondary": [255, 255, 255], "accent": [255, 208, 0]}))
