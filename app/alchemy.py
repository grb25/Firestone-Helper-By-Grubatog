"""Alchemy: battle-icon flask, Claim then Dragon blood on the left card, then X.

Also Claims the middle and right experiment cards when they show yellow
Completed and green Claim together. Never starts those two slots.
"""

import notify
import ocr
from research import _crop, _rgb, blobs, center

TITLE_AREA = (500, 80, 1180, 280)    # panel title "Experiments", not the HUD bar
GREEN_AREA = (540, 540, 710, 590)    # left experiment card: Claim / Dragon blood
LEFT_BUTTON = (
    (GREEN_AREA[0] + GREEN_AREA[2]) // 2,
    (GREEN_AREA[1] + GREEN_AREA[3]) // 2,
)
CLOSE_AREA = (1100, 0, 1280, 140)
# Middle and right cards: name + Completed + Claim (not the hex art).
# Lower band is the Claim/Start button; upper band is the Completed bar.
EXTRA_SLOTS = (
    ("middle", (720, 420, 990, 640)),
    ("right", (990, 420, 1260, 640)),
)
EXTRA_COMPLETED_Y1 = 545   # Completed bar sits above the button
EXTRA_BUTTON_Y0 = 545      # Claim / Start buttons


def _orange(r, g, b):
    return (r > 190) & (g < 140) & (b < 90) & (r - g > 70)


def _green(r, g, b):
    return (g > 110) & (g - r > 45) & (g - b > 45)


def _completed_yellow(r, g, b):
    """Yellow Completed bar, not grey coin buttons."""
    return (r > 170) & (g > 130) & (b < 110) & (r - b > 80) & (g - b > 40)


def find_alchemy_icon(img):
    """Click point of templates/alchemy.png in the left battle-icon column."""
    return notify.find_template(img, "alchemy", against_others=False)


def last_icon_score():
    return notify.last_score("alchemy")


def find_green_button(img):
    """Designated left-card click if Claim / Dragon blood green is in GREEN_AREA.

    Always returns LEFT_BUTTON so a no-claim start never wanders onto the
    middle or right cards.
    """
    r, g, b = _crop(_rgb(img), GREEN_AREA)
    found = blobs(_green(r, g, b), GREEN_AREA[:2], min_w=40, min_h=18)
    if not found:
        return None
    return LEFT_BUTTON


def _split_slot(area):
    x0, y0, x1, y1 = area
    completed = (x0, y0, x1, min(y1, EXTRA_COMPLETED_Y1))
    button = (x0, max(y0, EXTRA_BUTTON_Y0), x1, y1)
    return completed, button


def _completed_bar(r, g, b, area):
    """Wide short yellow Completed banner, not gold coins."""
    found = blobs(_completed_yellow(r, g, b), area[:2], min_w=50, min_h=8)
    bars = [bx for bx in found if (bx[2] - bx[0]) >= 50 and (bx[3] - bx[1]) <= 36]
    return bool(bars)


def _slot_words(img, area):
    try:
        lines = ocr.read_lines(img, area)
    except Exception:
        return []
    found = []
    for text, box in lines:
        word = (text or "").strip()
        if word:
            found.append((word, box))
    return found


def inspect_extra_slots(img):
    """Per extra slot: Claim only when Completed and Claim are both present.

    A lone green Start after a Claim must not be clicked. Yellow gold / name
    plus a green Start used to look like a Claim.
    """
    channels = _rgb(img)
    reports = []
    for label, area in EXTRA_SLOTS:
        completed_area, button_area = _split_slot(area)
        cr, cg, cb = _crop(channels, completed_area)
        br, bg, bb = _crop(channels, button_area)
        yellow = _completed_bar(cr, cg, cb, completed_area)
        greens = blobs(_green(br, bg, bb), button_area[:2], min_w=40, min_h=16)
        green = bool(greens)
        lines = _slot_words(img, area)
        words = [text for text, _ in lines]
        blob = " ".join(words).lower()
        has_completed = "complet" in blob
        has_claim = "claim" in blob
        click = None
        if words:
            claimable = has_claim and (has_completed or yellow)
        else:
            claimable = yellow and green
        if claimable:
            for text, box in lines:
                if "claim" in text.lower():
                    click = center(box)
                    break
            if click is None and greens:
                click = center(max(greens, key=lambda bx: (bx[2] - bx[0]) * (bx[3] - bx[1])))
        reports.append({
            "label": label,
            "yellow": yellow,
            "green": green,
            "words": words,
            "click": click,
        })
    return reports


def find_extra_claims(img):
    """Claim click points on middle/right cards that show Completed + Claim."""
    return [slot["click"] for slot in inspect_extra_slots(img) if slot["click"]]


def extra_slot_claimable(img):
    """True if a middle/right slot shows a Completed bar and a green Claim button."""
    channels = _rgb(img)
    for _label, area in EXTRA_SLOTS:
        completed_area, button_area = _split_slot(area)
        cr, cg, cb = _crop(channels, completed_area)
        br, bg, bb = _crop(channels, button_area)
        if _completed_bar(cr, cg, cb, completed_area) and blobs(
                _green(br, bg, bb), button_area[:2], min_w=40, min_h=16):
            return True
    return False


def is_alchemy_screen(img):
    if find_green_button(img) or extra_slot_claimable(img):
        return True
    try:
        blob = " ".join(text.lower() for text, _ in ocr.read_lines(img, TITLE_AREA))
    except Exception:
        return False
    return "experiment" in blob or "alchem" in blob


def find_close_button(img):
    """Orange/red X in the top-right of Experiments."""
    r, g, b = _crop(_rgb(img), CLOSE_AREA)
    found = blobs(_orange(r, g, b), CLOSE_AREA[:2], min_w=16, min_h=16)
    small = [bx for bx in found if bx[2] - bx[0] <= 80 and bx[3] - bx[1] <= 80]
    found = small or found
    if not found:
        return None
    return center(min(found, key=lambda bx: (bx[1], -bx[0])))
