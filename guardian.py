"""Guardian dragon: notify badge, green Train, then the screen X."""

import numpy as np

import notify
import ocr
from research import _crop, _rgb, blobs, center

TRAIN_AREA = (480, 430, 980, 660)   # green Train; skip Enlightenment to the right
CLOSE_AREA = (700, 0, 1280, 220)    # dialog X, not only the game-window corner


def _orange(r, g, b):
    return (r > 190) & (g < 140) & (b < 90) & (r - g > 70)


def _green(r, g, b):
    return (g > 110) & (g - r > 45) & (g - b > 45)


def find_guardian_icon(img, mode="baby", custom_path=None):
    """Click point of the chosen guardian picture in the left notify column.

    baby uses templates/guardian.png. own uses the uploaded picture.
    Native size only, no other templates, so map/expedition/temple orange
    badges cannot stand in for the dragon. Neither choice means no search.
    """
    if mode == "own":
        if not custom_path:
            return None
        return notify.find_file(img, custom_path, name="guardian")
    if mode != "baby":
        return None
    return notify.find_template(img, "guardian", against_others=False)


def last_icon_score():
    return notify.last_score("guardian")


def _green_enough(img, box, pad=8):
    x0, y0, x1, y1 = (int(v) for v in box)
    area = (max(0, x0 - pad), max(0, y0 - pad), min(img.width, x1 + pad), min(img.height, y1 + pad))
    a = np.asarray(img.crop(area).convert("RGB"), dtype=np.int16)
    return float(_green(a[..., 0], a[..., 1], a[..., 2]).mean()) > 0.12


def find_train_button(img):
    """Green Train on the guardian panel. Not Enlightenment."""
    try:
        for text, box in ocr.read_lines(img, TRAIN_AREA):
            name = text.lower().strip()
            if "train" in name and "enlighten" not in name and "trainer" not in name:
                if len(name) <= 10 and _green_enough(img, box):
                    return center(box)
    except Exception:
        pass
    r, g, b = _crop(_rgb(img), TRAIN_AREA)
    found = blobs(_green(r, g, b), TRAIN_AREA[:2], min_w=70, min_h=28)
    if not found:
        return None
    return center(min(found, key=lambda bx: bx[0]))


def is_guardian_screen(img):
    if find_train_button(img):
        return True
    try:
        blob = " ".join(text.lower() for text, _ in ocr.read_lines(img, (400, 80, 1200, 400)))
    except Exception:
        return False
    return "guardian aura" in blob or "young dragon" in blob


def find_close_button(img):
    """Red/orange X on the guardian dialog (top-right of the panel)."""
    r, g, b = _crop(_rgb(img), CLOSE_AREA)
    found = blobs(_orange(r, g, b), CLOSE_AREA[:2], min_w=16, min_h=16)
    small = [bx for bx in found if bx[2] - bx[0] <= 80 and bx[3] - bx[1] <= 80]
    found = small or found
    if not found:
        return None
    return center(min(found, key=lambda bx: (bx[1], -bx[0])))
