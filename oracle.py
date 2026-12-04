"""Oracle: battle-icon candle, one green Start on Rituals, then X back to battle."""

import numpy as np

import notify
import ocr
from research import _crop, _rgb, blobs, center

START_AREA = (680, 240, 1220, 680)   # parchment ritual cards
TITLE_AREA = (0, 0, 520, 90)         # "Oracle level"
CLOSE_AREA = (1100, 0, 1280, 140)


def _orange(r, g, b):
    return (r > 190) & (g < 140) & (b < 90) & (r - g > 70)


def _green(r, g, b):
    return (g > 110) & (g - r > 45) & (g - b > 45)


def find_oracle_icon(img):
    """Click point of templates/oracle.png in the left battle-icon column."""
    return notify.find_template(img, "oracle", against_others=False)


def last_icon_score():
    return notify.last_score("oracle")


def _green_enough(img, box, pad=8):
    x0, y0, x1, y1 = (int(v) for v in box)
    area = (max(0, x0 - pad), max(0, y0 - pad), min(img.width, x1 + pad), min(img.height, y1 + pad))
    a = np.asarray(img.crop(area).convert("RGB"), dtype=np.int16)
    return float(_green(a[..., 0], a[..., 1], a[..., 2]).mean()) > 0.12


def _claim_word(text):
    return "".join(ch for ch in text.lower() if ch.isalpha()) == "claim"


def _boxes_overlap(a, b, pad=8):
    ax0, ay0, ax1, ay1 = a
    bx0, by0, bx1, by1 = b
    return ax0 - pad < bx1 and bx0 < ax1 + pad and ay0 - pad < by1 and by0 < ay1 + pad


def _green_pills(img):
    """Solid green ritual buttons (~172x44). Claimed text and checkmarks are smaller."""
    r, g, b = _crop(_rgb(img), START_AREA)
    return blobs(_green(r, g, b), START_AREA[:2], min_w=120, min_h=32)


def _ritual_labels(img):
    try:
        return list(ocr.read_lines(img, START_AREA))
    except Exception:
        return []


def _top_green_label(img, word):
    try:
        boxes = [box for text, box in ocr.read_lines(img, START_AREA)
                 if word in text.lower()]
    except Exception:
        boxes = []
    for box in sorted(boxes, key=lambda bx: (bx[1], bx[0])):
        if _green_enough(img, box):
            return center(box)
    return None


def find_claim_button(img):
    """Green Claim pill with white Claim text. Grey Claimed labels are ignored."""
    pills = _green_pills(img)
    if not pills:
        return None
    labels = _ritual_labels(img)
    hits = [pill for pill in pills
            if any(_claim_word(text) and _boxes_overlap(box, pill) for text, box in labels)]
    if not hits:
        return None
    return center(min(hits, key=lambda bx: (bx[1], bx[0])))


def find_start_button(img):
    """Top-most green Start on a ritual card. Grey/locked cards are ignored."""
    found = _top_green_label(img, "start")
    if found:
        return found
    if find_claim_button(img):
        return None
    r, g, b = _crop(_rgb(img), START_AREA)
    blobs_found = blobs(_green(r, g, b), START_AREA[:2], min_w=70, min_h=28)
    if not blobs_found:
        return None
    return center(min(blobs_found, key=lambda bx: (bx[1], bx[0])))


def is_oracle_screen(img):
    # Do not use unlabeled green blobs (find_start_button fallback): the
    # upgrades panel's green buttons sit in START_AREA and look like Start.
    if find_claim_button(img) or _top_green_label(img, "start"):
        return True
    try:
        blob = " ".join(text.lower() for text, _ in ocr.read_lines(img, TITLE_AREA))
    except Exception:
        blob = ""
    if "oracle" in blob and "gift" not in blob:
        return True
    try:
        parchment = " ".join(text.lower() for text, _ in ocr.read_lines(img, START_AREA))
    except Exception:
        parchment = ""
    return "ritual" in parchment or "harmony" in parchment or "serenity" in parchment


def find_close_button(img):
    """Orange/red X in the top-right of the Oracle screen."""
    r, g, b = _crop(_rgb(img), CLOSE_AREA)
    found = blobs(_orange(r, g, b), CLOSE_AREA[:2], min_w=16, min_h=16)
    small = [bx for bx in found if bx[2] - bx[0] <= 80 and bx[3] - bx[1] <= 80]
    found = small or found
    if not found:
        return None
    return center(min(found, key=lambda bx: (bx[1], -bx[0])))
