"""Tome: battle-icon book, then the screen X back to battle."""

import notify
import ocr
from research import _crop, _rgb, blobs, center

TITLE_AREA = (250, 40, 1000, 160)
CLOSE_AREA = (1100, 0, 1280, 140)


def _orange(r, g, b):
    return (r > 190) & (g < 140) & (b < 90) & (r - g > 70)


def find_tome_icon(img):
    """Click point of templates/tome.png in the left battle-icon column."""
    return notify.find_template(img, "tome", against_others=False)


def last_icon_score():
    return notify.last_score("tome")


def is_tome_screen(img):
    try:
        blob = " ".join(text.lower() for text, _ in ocr.read_lines(img, TITLE_AREA))
    except Exception:
        return False
    return "tome" in blob


def find_close_button(img):
    """Orange/red X in the top-right of the Tome panel."""
    r, g, b = _crop(_rgb(img), CLOSE_AREA)
    found = blobs(_orange(r, g, b), CLOSE_AREA[:2], min_w=16, min_h=16)
    small = [bx for bx in found if bx[2] - bx[0] <= 80 and bx[3] - bx[1] <= 80]
    found = small or found
    if not found:
        return None
    return center(min(found, key=lambda bx: (bx[1], -bx[0])))
