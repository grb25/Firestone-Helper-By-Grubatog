"""Hero Awaken: battle-icon flame figure, Awaken button, then the screen X."""

import notify
import ocr
from research import _crop, _rgb, blobs, center

AWAKEN_AREA = (860, 200, 1260, 620)  # orange Awaken button; skip green Manual below
TITLE_AREA = (700, 40, 1260, 400)
CLOSE_AREA = (1100, 0, 1280, 140)   # red X in the top-right corner


def _orange(r, g, b):
    """Bright red/orange of the close X, not the gold Awaken button."""
    return (r > 230) & (g > 60) & (g < 130) & (b < 70)


def _gold_button(r, g, b):
    return (r > 160) & (g > 70) & (g < 190) & (b < 90) & (r - b > 80)


def find_awaken_icon(img):
    """Click point of templates/awaken.png in the left battle-icon column.

    Native size only. The flame figure must not stand in for the temple crystal.
    """
    return notify.find_template(
        img, "awaken", min_score=0.90, scales=(1.0,), against_others=False,
    )


def last_icon_score():
    return notify.last_score("awaken")


def find_awaken_button(img):
    """Orange Awaken on the right card. Not the title and not green Manual."""
    hits = []
    try:
        for text, box in ocr.read_lines(img, AWAKEN_AREA):
            name = text.lower().strip()
            if "awaken" not in name:
                continue
            if "random" in name or "hero" in name or "manual" in name:
                continue
            if len(name) <= 12:
                hits.append(box)
    except Exception:
        hits = []
    if hits:
        box = max(hits, key=lambda bx: bx[1])
        return center(box)
    r, g, b = _crop(_rgb(img), AWAKEN_AREA)
    found = blobs(_gold_button(r, g, b), AWAKEN_AREA[:2], min_w=90, min_h=28)
    wide = [bx for bx in found if bx[2] - bx[0] >= 90]
    found = wide or found
    if not found:
        return None
    return center(max(found, key=lambda bx: (bx[2] - bx[0]) * (bx[3] - bx[1])))


def is_awaken_screen(img):
    if find_awaken_button(img):
        return True
    try:
        blob = " ".join(text.lower() for text, _ in ocr.read_lines(img, TITLE_AREA))
    except Exception:
        return False
    return "awaken" in blob


def find_close_button(img):
    """Red X in the top-right of the Awaken screen. Ignore large gold UI."""
    r, g, b = _crop(_rgb(img), CLOSE_AREA)
    found = blobs(_orange(r, g, b), CLOSE_AREA[:2], min_w=16, min_h=16)
    found = [bx for bx in found if bx[2] - bx[0] <= 50 and bx[3] - bx[1] <= 50]
    if not found:
        return None
    return center(min(found, key=lambda bx: (bx[1], -bx[0])))
