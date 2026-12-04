"""Timed daily battle icons: Swords, Calendar, Daily gift, Oracle gift, Scarab Free Token, Scarab, Scarab Chest, Beer, Meteorite, Crystal."""

import numpy as np

import notify
import ocr
from research import _crop, _rgb, blobs, center

CLOSE_AREA = (1100, 0, 1280, 140)
CHECKIN_AREA = (160, 180, 1200, 790)   # green Check In, wherever it sits
GIFT_CLICK = (400, 640)                # designated Daily gift green / claim
FREE_AREA = (180, 360, 720, 740)       # green Free on Daily gift / Scarab cards
SCARAB_TOKEN_FREE_AREA = (300, 520, 580, 620)  # Pharaoh's token Free, not $4.99
SCARAB_TOKEN_FREE_CLICK = (446, 567)
PLAY_AREA = (520, 680, 760, 780)       # green Play 1; skip blue Manual
SCARAB_PLAY_TOKEN_AREA = (590, 720, 640, 760)  # purple token on the green Play button
CHEST_OPEN_AREA = (620, 680, 860, 790) # green Open 1; skip blue x1
TITLE_AREA = (250, 40, 1100, 200)
SCARAB_TEXT_AREA = (80, 40, 1100, 420)
SCARAB_TITLE_AREA = (0, 0, 280, 80)    # "Scarab level" top-left

FLOWS = (
    ("swords", "Swords"),
    ("calendar", "Calendar"),
    ("gift", "Daily gift"),
    ("oracle_gift", "Oracle gift"),
    ("scarab_token", "Scarab Free Token"),
    ("scarab", "Scarab"),
    ("chest", "Scarab Chest"),
    ("beer", "Beer"),
    ("meteorite", "Meteorite"),
    ("crystal", "Crystal"),
)


def _orange(r, g, b):
    return (r > 190) & (g < 140) & (b < 90) & (r - g > 70)


def _green(r, g, b):
    return (g > 110) & (g - r > 45) & (g - b > 45)


def _find_icon(img, name):
    return notify.find_template(
        img, name, min_score=0.80, scales=(0.9, 1.0, 1.1), against_others=False,
    )


def find_battle_icon(img):
    return _find_icon(img, "daily_battle")


def find_calendar_icon(img):
    return _find_icon(img, "daily_calendar")


def find_calendar_tab(img):
    """Calendar tab on the Daily Rewards header, not the left battle-icon column."""
    return notify.find_in_area(img, "daily_calendar", (700, 30, 1100, 170), min_score=0.72)


def find_gift_icon(img):
    return _find_icon(img, "daily_gift")


def find_scarab_icon(img):
    return _find_icon(img, "daily_scarab")


def find_chest_icon(img):
    return _find_icon(img, "daily_chest")


def find_scarab_token_icon(img):
    return _find_icon(img, "daily_scarab_token")


def find_beer_icon(img):
    return _find_icon(img, "daily_beer")


def find_meteorite_icon(img):
    return _find_icon(img, "daily_meteorite")


def find_crystal_icon(img):
    return _find_icon(img, "daily_crystal")


def last_icon_score(name):
    return notify.last_score(name)


def _green_enough(img, box, pad=8):
    x0, y0, x1, y1 = (int(v) for v in box)
    area = (max(0, x0 - pad), max(0, y0 - pad), min(img.width, x1 + pad), min(img.height, y1 + pad))
    a = np.asarray(img.crop(area).convert("RGB"), dtype=np.int16)
    return float(_green(a[..., 0], a[..., 1], a[..., 2]).mean()) > 0.12


def _green_labeled(img, area, *needles):
    try:
        for text, box in ocr.read_lines(img, area):
            name = text.lower().strip()
            if any(n in name for n in needles) and _green_enough(img, box):
                return center(box)
    except Exception:
        pass
    r, g, b = _crop(_rgb(img), area)
    found = blobs(_green(r, g, b), area[:2], min_w=70, min_h=28)
    if not found:
        return None
    return center(max(found, key=lambda bx: (bx[2] - bx[0]) * (bx[3] - bx[1])))


def _white_ink(img, box, minimum=12):
    """True when the label box holds white letter pixels."""
    x0, y0, x1, y1 = (int(v) for v in box)
    x0, y0 = max(0, x0), max(0, y0)
    x1 = min(img.width, max(x0 + 1, x1))
    y1 = min(img.height, max(y0 + 1, y1))
    a = np.asarray(img.crop((x0, y0, x1, y1)).convert("RGB"), dtype=np.int16)
    white = a.min(axis=2) > 190
    return int(white.sum()) >= minimum


def _is_check_in(text):
    compact = "".join(ch for ch in text.lower() if ch.isalpha())
    return "checkin" in compact and "checked" not in compact


def _boxes_overlap(a, b, pad=10):
    ax0, ay0, ax1, ay1 = a
    bx0, by0, bx1, by1 = b
    return ax0 - pad < bx1 and bx0 < ax1 + pad and ay0 - pad < by1 and by0 < ay1 + pad


def find_check_in_button(img):
    """Green button with white Check In text. Returns that button's center."""
    try:
        labels = [(text, box) for text, box in ocr.read_lines(img, CHECKIN_AREA)
                  if _is_check_in(text) and _white_ink(img, box)]
    except Exception:
        return None
    if not labels:
        return None
    r, g, b = _crop(_rgb(img), CHECKIN_AREA)
    pills = blobs(_green(r, g, b), CHECKIN_AREA[:2], min_w=60, min_h=22)
    hits = [pill for pill in pills if any(_boxes_overlap(box, pill) for _, box in labels)]
    if hits:
        return center(max(hits, key=lambda bx: (bx[2] - bx[0]) * (bx[3] - bx[1])))
    for _, box in labels:
        if _green_enough(img, box):
            return center(box)
    return None


def find_free_button(img):
    """Green Free on the Daily gift or Scarab card. Not the paid gold button."""
    return _green_labeled(img, FREE_AREA, "free")


def find_scarab_token_free(img):
    """Green Free on the Pharaoh's token card. Not the orange $4.99 pass."""
    r, g, b = _crop(_rgb(img), SCARAB_TOKEN_FREE_AREA)
    found = blobs(_green(r, g, b), SCARAB_TOKEN_FREE_AREA[:2], min_w=50, min_h=18)
    if found:
        return SCARAB_TOKEN_FREE_CLICK
    return _green_labeled(img, SCARAB_TOKEN_FREE_AREA, "free")


def find_play_button(img):
    """Green Play 1 on the scarab slot. Grey Play and blue Manual are ignored."""
    return _green_labeled(img, PLAY_AREA, "play")


def find_scarab_play_token(img):
    """Purple scarab token on the green Play button, or None."""
    return notify.find_in_area(
        img, "scarab_play_token_purple", SCARAB_PLAY_TOKEN_AREA, step=2,
    )


def find_chest_open_button(img):
    """Green Open 1 on the chest screen. Grey Open and blue x1 are ignored."""
    return _green_labeled(img, CHEST_OPEN_AREA, "open")


def find_close_button(img):
    r, g, b = _crop(_rgb(img), CLOSE_AREA)
    found = blobs(_orange(r, g, b), CLOSE_AREA[:2], min_w=16, min_h=16)
    small = [bx for bx in found if bx[2] - bx[0] <= 80 and bx[3] - bx[1] <= 80]
    found = small or found
    if not found:
        return None
    return center(min(found, key=lambda bx: (bx[1], -bx[0])))


def is_daily_rewards_screen(img):
    try:
        blob = " ".join(text.lower() for text, _ in ocr.read_lines(img, TITLE_AREA))
    except Exception:
        return False
    return "daily reward" in blob or "check in" in blob


def is_gift_screen(img, *, include_free=True):
    try:
        blob = " ".join(text.lower() for text, _ in ocr.read_lines(img, TITLE_AREA))
    except Exception:
        blob = ""
    if "mystery" in blob or "extreme value" in blob:
        return True
    return include_free and find_free_button(img) is not None


def is_scarab_screen(img):
    try:
        title = " ".join(text.lower() for text, _ in ocr.read_lines(img, SCARAB_TITLE_AREA))
    except Exception:
        title = ""
    if "scarab" in title:
        return True
    try:
        blob = " ".join(text.lower() for text, _ in ocr.read_lines(img, SCARAB_TEXT_AREA))
    except Exception:
        blob = ""
    return "pharaoh" in blob or "scarab" in blob or "monthly pass" in blob or find_play_button(img) is not None


def is_scarab_token_screen(img):
    try:
        blob = " ".join(text.lower() for text, _ in ocr.read_lines(img, (80, 80, 1100, 620)))
    except Exception:
        blob = ""
    return "monthly pass" in blob or ("pharaoh" in blob and "token" in blob)


def is_chest_screen(img):
    if find_chest_open_button(img):
        return True
    try:
        blob = " ".join(text.lower() for text, _ in ocr.read_lines(img, (400, 680, 900, 800)))
    except Exception:
        blob = ""
    return "open 1" in blob or "open1" in blob


def is_beer_screen(img):
    try:
        blob = " ".join(text.lower() for text, _ in ocr.read_lines(img, TITLE_AREA))
    except Exception:
        blob = ""
    return "beer" in blob or "tavern" in blob or "alehouse" in blob


def is_meteorite_screen(img):
    try:
        blob = " ".join(text.lower() for text, _ in ocr.read_lines(img, TITLE_AREA))
    except Exception:
        blob = ""
    return "meteor" in blob


def is_crystal_screen(img):
    try:
        blob = " ".join(text.lower() for text, _ in ocr.read_lines(img, TITLE_AREA))
    except Exception:
        blob = ""
    return "crystal" in blob and "temple" not in blob
