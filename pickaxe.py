"""Pickaxe supplies: battle-icon pickaxe, green Claim on the free card, then the screen X."""

import numpy as np

import notify
import ocr
from research import _crop, _rgb, blobs, center

CLAIM_AREA = (200, 360, 580, 720)    # green Free pickaxes Claim; skip paid orange buttons
CARD_TEXT_AREA = (200, 280, 620, 700)
CLOSE_AREA = (1100, 0, 1280, 140)


def _orange(r, g, b):
    return (r > 190) & (g < 140) & (b < 90) & (r - g > 70)


def _green(r, g, b):
    return (g > 110) & (g - r > 45) & (g - b > 45)


def find_pickaxe_icon(img):
    """Click point of templates/pickaxe.png in the left battle-icon column.

    Native size only. The pickaxe must not stand in for other orange badges.
    """
    return notify.find_template(
        img, "pickaxe", min_score=0.90, scales=(1.0,), against_others=False,
    )


def last_icon_score():
    return notify.last_score("pickaxe")


def _green_enough(img, box, pad=8):
    x0, y0, x1, y1 = (int(v) for v in box)
    area = (max(0, x0 - pad), max(0, y0 - pad), min(img.width, x1 + pad), min(img.height, y1 + pad))
    a = np.asarray(img.crop(area).convert("RGB"), dtype=np.int16)
    return float(_green(a[..., 0], a[..., 1], a[..., 2]).mean()) > 0.12


def find_claim_button(img):
    """Green Claim on the Free pickaxes card. Not the paid pickaxe buttons."""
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


def is_pickaxe_screen(img):
    if find_claim_button(img):
        return True
    try:
        blob = " ".join(text.lower() for text, _ in ocr.read_lines(img, CARD_TEXT_AREA))
    except Exception:
        return False
    return "pickaxe" in blob or "free pickaxe" in blob


def find_close_button(img):
    """Orange/red X in the top-right of the supplies screen."""
    r, g, b = _crop(_rgb(img), CLOSE_AREA)
    found = blobs(_orange(r, g, b), CLOSE_AREA[:2], min_w=16, min_h=16)
    small = [bx for bx in found if bx[2] - bx[0] <= 80 and bx[3] - bx[1] <= 80]
    found = small or found
    if not found:
        return None
    return center(min(found, key=lambda bx: (bx[1], -bx[0])))
