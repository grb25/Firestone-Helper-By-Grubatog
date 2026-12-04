"""Scarab Chest screen. Startup and dailies click the icon and return to battle."""

import numpy as np

import notify
import ocr
from research import _crop, _rgb, blobs, center

OPEN_AREA = (620, 680, 860, 790)     # green Open 1; skip blue x1
TITLE_AREA = (250, 40, 1100, 200)
CLOSE_AREA = (1100, 0, 1280, 140)


def _orange(r, g, b):
    return (r > 190) & (g < 140) & (b < 90) & (r - g > 70)


def _green(r, g, b):
    return (g > 110) & (g - r > 45) & (g - b > 45)


def find_scarab_chest_icon(img):
    """Click point of templates/scarab_chest.png in the left battle-icon column."""
    return notify.find_template(img, "scarab_chest", against_others=False)


def last_icon_score():
    return notify.last_score("scarab_chest")


def _green_enough(img, box, pad=8):
    x0, y0, x1, y1 = (int(v) for v in box)
    area = (max(0, x0 - pad), max(0, y0 - pad), min(img.width, x1 + pad), min(img.height, y1 + pad))
    a = np.asarray(img.crop(area).convert("RGB"), dtype=np.int16)
    return float(_green(a[..., 0], a[..., 1], a[..., 2]).mean()) > 0.12


def find_open_button(img):
    """Green Open 1. Grey Open and blue x1 are ignored."""
    try:
        for text, box in ocr.read_lines(img, OPEN_AREA):
            name = text.lower().strip()
            if "open" in name and _green_enough(img, box):
                return center(box)
    except Exception:
        pass
    r, g, b = _crop(_rgb(img), OPEN_AREA)
    found = blobs(_green(r, g, b), OPEN_AREA[:2], min_w=70, min_h=28)
    if not found:
        return None
    return center(max(found, key=lambda bx: (bx[2] - bx[0]) * (bx[3] - bx[1])))


def is_scarab_chest_screen(img):
    if find_open_button(img):
        return True
    try:
        blob = " ".join(text.lower() for text, _ in ocr.read_lines(img, TITLE_AREA))
    except Exception:
        blob = ""
    if "chest" in blob or "sarcophag" in blob:
        return True
    try:
        bottom = " ".join(text.lower() for text, _ in ocr.read_lines(img, (400, 680, 900, 800)))
    except Exception:
        bottom = ""
    return "open 1" in bottom or "open1" in bottom


def find_close_button(img):
    """Orange/red X in the top-right of the chest or reward popup."""
    r, g, b = _crop(_rgb(img), CLOSE_AREA)
    found = blobs(_orange(r, g, b), CLOSE_AREA[:2], min_w=16, min_h=16)
    small = [bx for bx in found if bx[2] - bx[0] <= 80 and bx[3] - bx[1] <= 80]
    found = small or found
    if not found:
        return None
    return center(min(found, key=lambda bx: (bx[1], -bx[0])))
