"""Quest log: battle-icon scroll and green Claim buttons. The runner leaves with ESC."""

import numpy as np

import notify
import ocr
from research import _crop, _rgb, blobs, center

CLAIM_AREA = (880, 180, 1100, 700)  # green Claim on Daily quests
TAB_AREA = (200, 40, 1100, 160)
CLOSE_AREA = (1100, 0, 1280, 140)


def _orange(r, g, b):
    return (r > 190) & (g < 140) & (b < 90) & (r - g > 70)


def _green(r, g, b):
    return (g > 110) & (g - r > 45) & (g - b > 45)


def find_quest_log_icon(img):
    """Click point of templates/quest_log.png in the left battle-icon column."""
    return notify.find_template(img, "quest_log", against_others=False)


def last_icon_score():
    return notify.last_score("quest_log")


def _green_enough(img, box, pad=8):
    x0, y0, x1, y1 = (int(v) for v in box)
    area = (max(0, x0 - pad), max(0, y0 - pad), min(img.width, x1 + pad), min(img.height, y1 + pad))
    a = np.asarray(img.crop(area).convert("RGB"), dtype=np.int16)
    return float(_green(a[..., 0], a[..., 1], a[..., 2]).mean()) > 0.12


def find_claim_button(img):
    """Top-most green Claim button. Grey Claim and green Claimed text are ignored."""
    hits = []
    try:
        for text, box in ocr.read_lines(img, CLAIM_AREA):
            if text.lower().strip() == "claim" and _green_enough(img, box):
                hits.append(box)
    except Exception:
        pass
    r, g, b = _crop(_rgb(img), CLAIM_AREA)
    # Real Claim buttons are ~172x44; Claimed text is ~112x24.
    hits.extend(blobs(_green(r, g, b), CLAIM_AREA[:2], min_w=140, min_h=36))
    if not hits:
        return None
    return center(min(hits, key=lambda bx: (bx[1], bx[0])))


def is_quest_log_screen(img):
    if find_claim_button(img):
        return True
    try:
        blob = " ".join(text.lower() for text, _ in ocr.read_lines(img, TAB_AREA))
    except Exception:
        return False
    return "quest" in blob and ("daily" in blob or "weekly" in blob or "quests" in blob)


def find_close_button(img):
    """Orange/red X in the top-right of the character / quests panel."""
    r, g, b = _crop(_rgb(img), CLOSE_AREA)
    found = blobs(_orange(r, g, b), CLOSE_AREA[:2], min_w=16, min_h=16)
    small = [bx for bx in found if bx[2] - bx[0] <= 80 and bx[3] - bx[1] <= 80]
    found = small or found
    if not found:
        return None
    return center(min(found, key=lambda bx: (bx[1], -bx[0])))
