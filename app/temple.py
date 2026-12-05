"""Temple of Eternals empower: left-column crystal, Empower now, Confirm, Start now."""

import numpy as np

import notify
import ocr
from research import center

TITLE_AREA = (300, 40, 1100, 180)
EMPOWER_AREA = (420, 180, 1180, 720)
CONFIRM_AREA = (400, 300, 1000, 680)
START_AREA = (400, 380, 900, 720)


def _green(r, g, b):
    return (g > 110) & (g - r > 45) & (g - b > 45)


def _green_enough(img, box, pad=8):
    x0, y0, x1, y1 = (int(v) for v in box)
    area = (max(0, x0 - pad), max(0, y0 - pad), min(img.width, x1 + pad), min(img.height, y1 + pad))
    a = np.asarray(img.crop(area).convert("RGB"), dtype=np.int16)
    return float(_green(a[..., 0], a[..., 1], a[..., 2]).mean()) > 0.22


def _blob(img, area):
    try:
        return " ".join(text.lower() for text, _ in ocr.read_lines(img, area))
    except Exception:
        return ""


def find_temple_icon(img):
    """Click point of the red Firestone crystal in the left notify column."""
    return notify.find_template(img, "temple")


def is_temple_screen(img):
    blob = _blob(img, TITLE_AREA)
    return "temple" in blob or "eternal" in blob


def is_empower_popup(img):
    blob = _blob(img, TITLE_AREA) + " " + _blob(img, EMPOWER_AREA)
    return "empower the temple" in blob or "to empower" in blob


def is_confirm_popup(img):
    blob = _blob(img, CONFIRM_AREA)
    return "are you sure" in blob and "empower" in blob


def is_empowered_screen(img):
    blob = _blob(img, TITLE_AREA) + " " + _blob(img, START_AREA)
    return "temple empowered" in blob or "congratulations" in blob or "start now" in blob


def _green_text(img, area, *needles):
    """Click the labelled button only when its box is actually green. No blob fallback."""
    hits = []
    try:
        for text, box in ocr.read_lines(img, area):
            name = text.lower()
            if any(n in name for n in needles) and _green_enough(img, box):
                hits.append(box)
    except Exception:
        pass
    if not hits:
        return None
    hits.sort(key=lambda bx: (bx[1], bx[0]))
    return center(hits[0])


def find_empower_now(img):
    """Top-most green Empower now (temple panel or the first popup button, not 2x)."""
    return _green_text(img, EMPOWER_AREA, "empower now")


def find_confirm(img):
    """Green Confirm on the sure-you-want-to-empower dialog."""
    return _green_text(img, CONFIRM_AREA, "confirm")


def find_start_now(img):
    """Green Start now after the temple is empowered. Grey/animating labels are ignored."""
    return _green_text(img, START_AREA, "start now")
