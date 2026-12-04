"""Engineer workshop: battle-icon hat, green Claim, then the screen X."""

import numpy as np

import notify
import ocr
from research import _crop, _rgb, blobs, center

CLAIM_AREA = (700, 360, 1200, 720)   # green Claim on the Engineer panel
TITLE_AREA = (480, 80, 1180, 320)
CLOSE_AREA = (1100, 0, 1280, 140)    # orange/red X, same corner as other full screens


def _orange(r, g, b):
    return (r > 190) & (g < 140) & (b < 90) & (r - g > 70)


def _green(r, g, b):
    return (g > 110) & (g - r > 45) & (g - b > 45)


def find_engineer_icon(img):
    """Click point of templates/engineer.png in the left battle-icon column.

    Same looseness as guardian/map: 0.80, three scales. Hat-only template so
    other orange badges must not stand in.
    """
    return notify.find_template(img, "engineer", against_others=False)


def last_icon_score():
    return notify.last_score("engineer")


def _green_enough(img, box, pad=8):
    x0, y0, x1, y1 = (int(v) for v in box)
    area = (max(0, x0 - pad), max(0, y0 - pad), min(img.width, x1 + pad), min(img.height, y1 + pad))
    a = np.asarray(img.crop(area).convert("RGB"), dtype=np.int16)
    return float(_green(a[..., 0], a[..., 1], a[..., 2]).mean()) > 0.12


def find_claim_button(img):
    """Green Claim on the Engineer panel."""
    try:
        for text, box in ocr.read_lines(img, CLAIM_AREA):
            name = text.lower().strip()
            if "claim" in name and len(name) <= 12 and _green_enough(img, box):
                return center(box)
    except Exception:
        pass
    r, g, b = _crop(_rgb(img), CLAIM_AREA)
    found = blobs(_green(r, g, b), CLAIM_AREA[:2], min_w=70, min_h=28)
    if not found:
        return None
    return center(max(found, key=lambda bx: (bx[2] - bx[0]) * (bx[3] - bx[1])))


def is_engineer_screen(img):
    try:
        blob = " ".join(text.lower() for text, _ in ocr.read_lines(img, TITLE_AREA))
    except Exception:
        blob = ""
    if "experiment" in blob or "alchem" in blob:
        return False
    if "engineer" in blob:
        return True
    return bool(find_claim_button(img))


def find_close_button(img):
    """Orange/red X in the top-right of the Engineer screen."""
    r, g, b = _crop(_rgb(img), CLOSE_AREA)
    found = blobs(_orange(r, g, b), CLOSE_AREA[:2], min_w=16, min_h=16)
    small = [bx for bx in found if bx[2] - bx[0] <= 80 and bx[3] - bx[1] <= 80]
    found = small or found
    if not found:
        return None
    return center(min(found, key=lambda bx: (bx[1], -bx[0])))
