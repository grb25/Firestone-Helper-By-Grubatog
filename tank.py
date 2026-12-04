"""Campaign tank: battle-icon tank, bottom-left green Claim, then the screen X."""

import numpy as np

import notify
import ocr
from research import _crop, _rgb, blobs, center

CLAIM_AREA = (0, 620, 280, 800)      # Next loot Claim; skip Daily missions on the right
LOOT_TEXT_AREA = (0, 560, 320, 800)
MAP_TEXT_AREA = (80, 500, 620, 760)
CLOSE_AREA = (1100, 0, 1280, 140)
DIALOG_CLOSE_AREA = (960, 20, 1280, 160)  # popup X then campaign X
DAILY_AREA = (1080, 700, 1280, 800)       # green Daily missions
BELL_AREA = (1220, 710, 1280, 760)        # red pip on that button
OPEN_AREA = (280, 520, 640, 660)          # Liberation Open
LIBERATE_AREA = (80, 500, 1140, 660)      # green Liberate cards, including 4th
LIBERATE_SLIDE_GRAB = (980, 340)          # drag left on the card row (slide right)
LIBERATE_SLIDE_DX = -420
LIBERATE_SLIDE_LEFT_GRAB = (240, 340)     # drag right on the card row (slide left)
LIBERATE_SLIDE_LEFT_DX = 420
LIBERATE_SLIDE_TIMES = 3                  # right slides while hunting Liberate; undo with the same number left
OK_AREA = (480, 480, 820, 640)            # rewards OK; skip x4 in the corner
POPUP_TITLE_AREA = (300, 50, 1000, 160)


def _orange(r, g, b):
    return (r > 190) & (g < 140) & (b < 90) & (r - g > 70)


def _green(r, g, b):
    return (g > 110) & (g - r > 45) & (g - b > 45)


def _red_pip(r, g, b):
    return (r > 180) & (g < 90) & (b < 90) & (r - g > 80)


def find_tank_icon(img):
    """Click point of templates/tank.png in the left battle-icon column."""
    return notify.find_template(img, "tank", against_others=False)


def last_icon_score():
    return notify.last_score("tank")


def _green_enough(img, box, pad=8):
    x0, y0, x1, y1 = (int(v) for v in box)
    area = (max(0, x0 - pad), max(0, y0 - pad), min(img.width, x1 + pad), min(img.height, y1 + pad))
    a = np.asarray(img.crop(area).convert("RGB"), dtype=np.int16)
    return float(_green(a[..., 0], a[..., 1], a[..., 2]).mean()) > 0.12


def find_claim_button(img):
    """Green Claim in the bottom-left Next loot panel. Not Daily missions."""
    try:
        for text, box in ocr.read_lines(img, CLAIM_AREA):
            name = text.lower().strip()
            if "claim" in name and "daily" not in name and len(name) <= 12 and _green_enough(img, box):
                return center(box)
    except Exception:
        pass
    r, g, b = _crop(_rgb(img), CLAIM_AREA)
    found = blobs(_green(r, g, b), CLAIM_AREA[:2], min_w=70, min_h=28)
    if not found:
        return None
    return center(max(found, key=lambda bx: (bx[2] - bx[0]) * (bx[3] - bx[1])))


def is_tank_screen(img):
    if find_claim_button(img):
        return True
    try:
        loot = " ".join(text.lower() for text, _ in ocr.read_lines(img, LOOT_TEXT_AREA))
        if "next loot" in loot or "nextloot" in loot:
            return True
        world = " ".join(text.lower() for text, _ in ocr.read_lines(img, MAP_TEXT_AREA))
        if "world of" in world:
            return True
    except Exception:
        return False
    return False


def _close_in(img, area):
    r, g, b = _crop(_rgb(img), area)
    found = blobs(_orange(r, g, b), area[:2], min_w=16, min_h=16)
    small = [bx for bx in found if bx[2] - bx[0] <= 80 and bx[3] - bx[1] <= 80]
    found = small or found
    if not found:
        return None
    return center(min(found, key=lambda bx: (bx[0], bx[1])))


def find_close_button(img):
    """Orange/red X in the top-right of the campaign map."""
    return _close_in(img, CLOSE_AREA)


def find_dialog_close(img):
    """Leftmost orange X: liberation popup, daily-missions popup, then campaign."""
    return _close_in(img, DIALOG_CLOSE_AREA) or find_close_button(img)


def _green_labeled(img, area, *needles):
    try:
        for text, box in ocr.read_lines(img, area):
            name = text.lower().strip()
            if any(n in name for n in needles) and _green_enough(img, box):
                return center(box)
    except Exception:
        pass
    return None


def find_daily_missions_button(img):
    """Green Daily missions in the bottom-right of the campaign map."""
    hit = _green_labeled(img, DAILY_AREA, "daily")
    if hit:
        return hit
    r, g, b = _crop(_rgb(img), DAILY_AREA)
    found = blobs(_green(r, g, b), DAILY_AREA[:2], min_w=70, min_h=24)
    if not found:
        return None
    return center(max(found, key=lambda bx: (bx[2] - bx[0]) * (bx[3] - bx[1])))


def has_daily_missions_bell(img):
    """True when Daily missions is present and the red pip is on it."""
    if find_daily_missions_button(img) is None:
        return False
    r, g, b = _crop(_rgb(img), BELL_AREA)
    found = blobs(_red_pip(r, g, b), BELL_AREA[:2], min_w=8, min_h=8)
    small = [bx for bx in found if bx[2] - bx[0] <= 40 and bx[3] - bx[1] <= 40]
    return bool(small)


def find_open_button(img):
    """Green Open on the Liberation card."""
    return _green_labeled(img, OPEN_AREA, "open")


def find_liberate_button(img):
    """Leftmost green Liberate. Locked 'Requires' cards are not green."""
    hits = []
    try:
        for text, box in ocr.read_lines(img, LIBERATE_AREA):
            name = text.lower().strip()
            if name == "liberate" or (name.startswith("liberate") and "area" not in name):
                if _green_enough(img, box):
                    hits.append(box)
    except Exception:
        pass
    if not hits:
        r, g, b = _crop(_rgb(img), LIBERATE_AREA)
        hits = blobs(_green(r, g, b), LIBERATE_AREA[:2], min_w=80, min_h=28)
    if not hits:
        return None
    return center(min(hits, key=lambda bx: bx[0]))


def find_ok_button(img):
    """Green OK on the liberation rewards popup. Not Liberate and not x4 skip."""
    try:
        for text, box in ocr.read_lines(img, OK_AREA):
            name = text.lower().strip().replace("0", "o")
            if name in ("ok", "okay") and _green_enough(img, box):
                return center(box)
    except Exception:
        return None
    return None


def is_daily_missions_popup(img):
    try:
        blob = " ".join(text.lower() for text, _ in ocr.read_lines(img, POPUP_TITLE_AREA))
    except Exception:
        return False
    return "daily mission" in blob


def is_liberation_screen(img):
    if find_liberate_button(img):
        return True
    try:
        blob = " ".join(text.lower() for text, _ in ocr.read_lines(img, POPUP_TITLE_AREA))
    except Exception:
        return False
    return "liberation" in blob
