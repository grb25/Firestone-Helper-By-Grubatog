"""Chaos Rift Market: battle-icon diamond, green left-card buy while green, then X."""

import notify
import ocr
from research import _crop, _rgb, blobs, center

TITLE_AREA = (250, 40, 1000, 200)
SIDE_AREA = (0, 120, 220, 420)
GREEN_AREA = (300, 520, 580, 650)   # left-card green price; skip orange cards and +
CLOSE_AREA = (1100, 0, 1280, 140)


def _orange(r, g, b):
    return (r > 190) & (g < 140) & (b < 90) & (r - g > 70)


def _green(r, g, b):
    return (g > 110) & (g - r > 45) & (g - b > 45)


def find_chaos_rift_market_icon(img):
    """Click point of templates/chaos_rift_market.png in the left battle-icon column."""
    return notify.find_template(img, "chaos_rift_market", against_others=False)


def last_icon_score():
    return notify.last_score("chaos_rift_market")


def find_green_button(img):
    """Green left-card buy button. Grey/orange prices are ignored."""
    r, g, b = _crop(_rgb(img), GREEN_AREA)
    found = blobs(_green(r, g, b), GREEN_AREA[:2], min_w=70, min_h=24)
    if not found:
        return None
    return center(max(found, key=lambda bx: (bx[2] - bx[0]) * (bx[3] - bx[1])))


def is_chaos_rift_market_screen(img):
    if find_green_button(img):
        return True
    try:
        blob = " ".join(text.lower() for text, _ in ocr.read_lines(img, TITLE_AREA))
        blob += " " + " ".join(text.lower() for text, _ in ocr.read_lines(img, SIDE_AREA))
    except Exception:
        return False
    return "eclipse" in blob or "monthly pass" in blob or "chaos" in blob or "rift" in blob


def find_close_button(img):
    """Orange/red X in the top-right of the Chaos Rift shop."""
    r, g, b = _crop(_rgb(img), CLOSE_AREA)
    found = blobs(_orange(r, g, b), CLOSE_AREA[:2], min_w=16, min_h=16)
    small = [bx for bx in found if bx[2] - bx[0] <= 80 and bx[3] - bx[1] <= 80]
    found = small or found
    if not found:
        return None
    return center(min(found, key=lambda bx: (bx[1], -bx[0])))
