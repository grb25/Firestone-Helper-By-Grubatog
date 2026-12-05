"""Oracle gift: battle-icon teardrop, green Free, then X back to battle."""

import numpy as np

import notify
import ocr
from research import _crop, _rgb, blobs, center

FREE_AREA = (340, 545, 560, 640)     # green Free on the left Oracle's gift card
TITLE_AREA = (180, 60, 620, 200)
CLOSE_AREA = (1100, 0, 1280, 140)


def _orange(r, g, b):
    return (r > 190) & (g < 140) & (b < 90) & (r - g > 70)


def _green(r, g, b):
    return (g > 110) & (g - r > 45) & (g - b > 45)


def find_oracle_gift_icon(img):
    """Click point of templates/oracle_gift.png in the left battle-icon column."""
    return notify.find_template(img, "oracle_gift", against_others=False)


def last_icon_score():
    return notify.last_score("oracle_gift")


def _green_enough(img, box, pad=8):
    x0, y0, x1, y1 = (int(v) for v in box)
    area = (max(0, x0 - pad), max(0, y0 - pad), min(img.width, x1 + pad), min(img.height, y1 + pad))
    a = np.asarray(img.crop(area).convert("RGB"), dtype=np.int16)
    return float(_green(a[..., 0], a[..., 1], a[..., 2]).mean()) > 0.12


def find_free_button(img):
    """Green Free on the Oracle's gift card. The gem $4.99 buy is ignored."""
    try:
        for text, box in ocr.read_lines(img, FREE_AREA):
            name = text.lower().strip()
            if "free" in name and _green_enough(img, box):
                return center(box)
    except Exception:
        pass
    r, g, b = _crop(_rgb(img), FREE_AREA)
    found = blobs(_green(r, g, b), FREE_AREA[:2], min_w=70, min_h=28)
    if not found:
        return None
    return center(max(found, key=lambda bx: (bx[2] - bx[0]) * (bx[3] - bx[1])))


def is_oracle_gift_screen(img):
    if find_free_button(img):
        return True
    try:
        blob = " ".join(text.lower() for text, _ in ocr.read_lines(img, TITLE_AREA))
    except Exception:
        blob = ""
    if "oracle" in blob:
        return True
    try:
        card = " ".join(text.lower() for text, _ in ocr.read_lines(img, (180, 80, 620, 640)))
    except Exception:
        card = ""
    return "oracle" in card or ("gift" in card and "free" in card)


def find_close_button(img):
    """Orange/red X in the top-right of the shop or reward popup."""
    r, g, b = _crop(_rgb(img), CLOSE_AREA)
    found = blobs(_orange(r, g, b), CLOSE_AREA[:2], min_w=16, min_h=16)
    small = [bx for bx in found if bx[2] - bx[0] <= 80 and bx[3] - bx[1] <= 80]
    found = small or found
    if not found:
        return None
    return center(min(found, key=lambda bx: (bx[1], -bx[0])))
