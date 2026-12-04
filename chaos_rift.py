"""Chaos Rift: battle-icon portal, green Hit with orb as long as it stays green, then X."""

import notify
import ocr
from research import _crop, _rgb, blobs, center

TITLE_AREA = (200, 0, 900, 80)
HIT_AREA = (460, 540, 820, 740)      # green Hit 1 in the middle, orb row included
CLOSE_AREA = (1100, 0, 1280, 140)
ORB_PAD = 48


def _orange(r, g, b):
    return (r > 190) & (g < 140) & (b < 90) & (r - g > 70)


def _green(r, g, b):
    return (g > 110) & (g - r > 45) & (g - b > 45)


def find_chaos_rift_icon(img):
    """Click point of templates/chaos_rift.png in the left battle-icon column."""
    return notify.find_template(img, "chaos_rift", against_others=False)


def last_icon_score():
    return notify.last_score("chaos_rift")


def find_orb(img, area=HIT_AREA):
    """Center of the teal crescent/orb on the Hit button."""
    x0, y0, x1, y1 = area
    x0 = max(0, x0)
    y0 = max(0, y0)
    x1 = min(img.width, x1)
    y1 = min(img.height, y1)
    if x1 - x0 < 20 or y1 - y0 < 20:
        return None
    return notify.find_in_area(img, "chaos_rift_orb", (x0, y0, x1, y1), step=3)


def find_go_button(img):
    """Middle green Hit button that also has the Chaos Rift orb."""
    r, g, b = _crop(_rgb(img), HIT_AREA)
    found = blobs(_green(r, g, b), HIT_AREA[:2], min_w=80, min_h=28)
    if not found:
        return None
    found.sort(key=lambda bx: -((bx[2] - bx[0]) * (bx[3] - bx[1])))
    for box in found:
        area = (box[0] - ORB_PAD, box[1] - ORB_PAD, box[2] + ORB_PAD, box[3] + ORB_PAD)
        if find_orb(img, area):
            return center(box)
    return None


def is_chaos_rift_screen(img):
    if find_go_button(img):
        return True
    try:
        blob = " ".join(text.lower() for text, _ in ocr.read_lines(img, TITLE_AREA))
    except Exception:
        return False
    return "challenge" in blob or "chaos" in blob or "rift" in blob


def find_close_button(img):
    """Orange/red X in the top-right of the Chaos Rift challenge."""
    r, g, b = _crop(_rgb(img), CLOSE_AREA)
    found = blobs(_orange(r, g, b), CLOSE_AREA[:2], min_w=16, min_h=16)
    small = [bx for bx in found if bx[2] - bx[0] <= 80 and bx[3] - bx[1] <= 80]
    found = small or found
    # Orange lava along the right edge is a tall strip; the X is roughly square.
    square = [bx for bx in found
              if 0.6 <= (bx[2] - bx[0]) / max(1, bx[3] - bx[1]) <= 1.6]
    found = square or found
    if not found:
        return None
    return center(min(found, key=lambda bx: (bx[1], -bx[0])))
