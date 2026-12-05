"""Pirate's Price: battle-icon chest, green Claim, then X back to battle.

No green Claim on the open screen means slide the prize row right and
look again, up to five times. One Claim is enough; do not slide back.
"""

import numpy as np

import notify
import ocr
from research import _crop, _rgb, blobs, center

# Bottom claim strip. Whole-screen search is the fallback.
CLAIM_BOX = (250, 600, 1265, 675)
SCREEN = (0, 0, 1280, 800)
TITLE_AREA = (250, 40, 1100, 200)
CLOSE_AREA = (1100, 0, 1280, 140)
# Drag left on the prize cards (slide right). Stay above the Claim strip.
SLIDE_GRAB = (1050, 450)
SLIDE_DX = -650
SLIDE_TIMES = 5


def _orange(r, g, b):
    return (r > 190) & (g < 140) & (b < 90) & (r - g > 70)


def _green(r, g, b):
    return (g > 110) & (g - r > 45) & (g - b > 45)


def find_pirates_price_icon(img):
    """Click point of templates/pirates_price.png in the left battle-icon column."""
    return notify.find_template(img, "pirates_price", against_others=False)


def last_icon_score():
    return notify.last_score("pirates_price")


def _green_enough(img, box, pad=6):
    x0, y0, x1, y1 = (int(v) for v in box)
    area = (max(0, x0 - pad), max(0, y0 - pad), min(img.width, x1 + pad), min(img.height, y1 + pad))
    a = np.asarray(img.crop(area).convert("RGB"), dtype=np.int16)
    return float(_green(a[..., 0], a[..., 1], a[..., 2]).mean()) > 0.12


def _claim_from_ocr(img, area):
    try:
        lines = ocr.read_lines(img, area)
    except Exception:
        return None
    hits = []
    for text, box in lines:
        name = text.lower().strip()
        if "claim" in name and len(name) <= 16 and _green_enough(img, box):
            hits.append(box)
    if not hits:
        return None
    return center(max(hits, key=lambda bx: (bx[2] - bx[0]) * (bx[3] - bx[1])))


def _claim_blob(img, area):
    r, g, b = _crop(_rgb(img), area)
    found = blobs(_green(r, g, b), area[:2], min_w=60, min_h=18)
    buttons = [
        bx for bx in found
        if 60 <= bx[2] - bx[0] <= 280 and 18 <= bx[3] - bx[1] <= 70
    ]
    if not buttons:
        return None
    return center(max(buttons, key=lambda bx: (bx[2] - bx[0]) * (bx[3] - bx[1])))


def find_claim_in_box(img):
    """Green Claim inside the bottom strip, or a claim-sized green button there."""
    return _claim_from_ocr(img, CLAIM_BOX) or _claim_blob(img, CLAIM_BOX)


def find_claim_on_screen(img):
    """Green Claim anywhere on the screen. Green pixels alone are not enough."""
    return _claim_from_ocr(img, SCREEN)


def is_pirates_price_screen(img):
    try:
        blob = " ".join(text.lower() for text, _ in ocr.read_lines(img, TITLE_AREA))
    except Exception:
        return False
    return "pirate" in blob or "prize" in blob or "price" in blob


def find_close_button(img):
    """Orange/red X in the top-right of the Pirate's Price panel."""
    r, g, b = _crop(_rgb(img), CLOSE_AREA)
    found = blobs(_orange(r, g, b), CLOSE_AREA[:2], min_w=16, min_h=16)
    small = [bx for bx in found if bx[2] - bx[0] <= 80 and bx[3] - bx[1] <= 80]
    found = small or found
    if not found:
        return None
    return center(min(found, key=lambda bx: (bx[1], -bx[0])))
