"""Guild expeditions: pyramid notification, Claim, top Start, then the dialog X."""

import numpy as np

import ocr
import notify
from research import _crop, _rgb, blobs, center

TITLE_AREA = (300, 40, 980, 160)
CLAIM_AREA = (250, 120, 1050, 420)          # current-expedition row sits above the list
START_AREA = (250, 160, 1050, 680)
CLOSE_AREA = (720, 40, 1100, 200)           # orange X on the dialog title, not the game window


def _orange(r, g, b):
    return (r > 230) & (g > 60) & (g < 130) & (b < 70)


def _green(r, g, b):
    return (g > 110) & (g - r > 45) & (g - b > 45)


def find_expedition_icon(img):
    """Click point of the striped pyramid notify badge in the left column."""
    return notify.find_template(img, "expedition")


def is_expedition_screen(img):
    """The Guild expeditions dialog is open."""
    try:
        blob = " ".join(text.lower() for text, _ in ocr.read_lines(img, TITLE_AREA))
    except Exception:
        return False
    if "expedition" not in blob:
        return False
    return "guild" in blob or "pending" in blob or "renew" in blob


def is_temple_screen(img):
    """Temple of Eternals overlay (red Firestone crystal), not expeditions."""
    try:
        blob = " ".join(text.lower() for text, _ in ocr.read_lines(img, TITLE_AREA))
    except Exception:
        return False
    return "temple" in blob or "eternal" in blob or "empower" in blob


def wrong_overlay(img):
    """Name of a screen the expedition icon must not stay on, or None."""
    if is_temple_screen(img):
        return "Temple of Eternals"
    return None


def _green_enough(img, box, pad=8):
    x0, y0, x1, y1 = (int(v) for v in box)
    area = (max(0, x0 - pad), max(0, y0 - pad), min(img.width, x1 + pad), min(img.height, y1 + pad))
    a = np.asarray(img.crop(area).convert("RGB"), dtype=np.int16)
    return float(_green(a[..., 0], a[..., 1], a[..., 2]).mean()) > 0.12


def _start_boxes(img):
    try:
        return [box for text, box in ocr.read_lines(img, START_AREA) if "start" in text.lower()]
    except Exception:
        return []


def _overlaps(a, b, pad=24):
    return not (a[2] < b[0] - pad or b[2] < a[0] - pad or a[3] < b[1] - pad or b[3] < a[1] - pad)


def find_claim_button(img):
    """Green Claim on the current expedition row. Ignore Start buttons."""
    starts = _start_boxes(img)
    try:
        for text, box in ocr.read_lines(img, CLAIM_AREA):
            if "claim" in text.lower() and "start" not in text.lower() and _green_enough(img, box):
                return center(box)
    except Exception:
        pass
    r, g, b = _crop(_rgb(img), CLAIM_AREA)
    found = blobs(_green(r, g, b), CLAIM_AREA[:2], min_w=70, min_h=28)
    for box in sorted(found, key=lambda bx: bx[1]):
        if any(_overlaps(box, start) for start in starts):
            continue
        return center(box)
    return None


def find_start_button(img):
    """Top-most green Start expedition button. Grey Start rows are ignored."""
    starts = sorted(_start_boxes(img), key=lambda bx: bx[1])
    for box in starts:
        if _green_enough(img, box):
            return center(box)
    return None


def find_close_button(img):
    """Top-most orange X on the expeditions dialog."""
    r, g, b = _crop(_rgb(img), CLOSE_AREA)
    found = blobs(_orange(r, g, b), CLOSE_AREA[:2], min_w=18, min_h=18)
    if not found:
        return None
    return center(min(found, key=lambda bx: (bx[1], -bx[0])))
