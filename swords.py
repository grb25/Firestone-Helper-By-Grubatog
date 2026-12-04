"""Arena of Kings as a Dailies flow: swords icon, right-most Fight once, red swords, OK, then X."""

import re

import numpy as np

import notify
import ocr
from research import _crop, _rgb, blobs, center

TITLE_AREA = (250, 40, 1000, 160)
TOKEN_AREA = (820, 80, 1040, 170)     # "5/5" sword tokens
FIGHT_AREA = (360, 420, 940, 530)     # green Fight on opponent cards
GO_AREA = (520, 340, 760, 560)        # red crossed-swords in the VS ring
OK_AREA = (500, 500, 780, 680)        # green OK on Congratulations
CLOSE_AREA = (1100, 0, 1280, 140)
FIVE_RE = re.compile(r"5\s*/\s*5")


def _orange(r, g, b):
    return (r > 190) & (g < 140) & (b < 90) & (r - g > 70)


def _green(r, g, b):
    return (g > 110) & (g - r > 45) & (g - b > 45)


def _red(r, g, b):
    return (r > 160) & (g < 90) & (b < 110) & (r - g > 70)


def find_swords_icon(img):
    """Click point of templates/swords.png in the left battle-icon column."""
    return notify.find_template(img, "swords", against_others=False)


def last_icon_score():
    return notify.last_score("swords")


def _green_enough(img, box, pad=8):
    x0, y0, x1, y1 = (int(v) for v in box)
    area = (max(0, x0 - pad), max(0, y0 - pad), min(img.width, x1 + pad), min(img.height, y1 + pad))
    a = np.asarray(img.crop(area).convert("RGB"), dtype=np.int16)
    return float(_green(a[..., 0], a[..., 1], a[..., 2]).mean()) > 0.12


def _blob(img, area):
    try:
        return " ".join(text.lower() for text, _ in ocr.read_lines(img, area))
    except Exception:
        return ""


def has_five_tokens(img):
    """True only when the arena token counter reads 5/5."""
    blob = _blob(img, TOKEN_AREA)
    return bool(FIVE_RE.search(blob) or FIVE_RE.search(blob.replace(" ", "")))


def is_arena_screen(img):
    blob = _blob(img, TITLE_AREA) + " " + _blob(img, TOKEN_AREA)
    if "arena" in blob or "opponents" in blob:
        return True
    return find_fight_button(img) is not None


def is_result_screen(img):
    if find_ok_button(img):
        return True
    blob = _blob(img, (400, 250, 900, 700))
    return "congratulat" in blob


def find_fight_button(img):
    """Right-most green Fight on the opponent cards."""
    hits = []
    try:
        for text, box in ocr.read_lines(img, FIGHT_AREA):
            name = text.lower().strip()
            if "fight" in name and _green_enough(img, box):
                hits.append(box)
    except Exception:
        pass
    if hits:
        return center(max(hits, key=lambda bx: (bx[0], bx[1])))
    r, g, b = _crop(_rgb(img), FIGHT_AREA)
    found = blobs(_green(r, g, b), FIGHT_AREA[:2], min_w=70, min_h=24)
    if not found:
        return None
    return center(max(found, key=lambda bx: (bx[0], bx[1])))


def find_go_button(img):
    """Red crossed-swords in the middle of the VS ring."""
    r, g, b = _crop(_rgb(img), GO_AREA)
    found = blobs(_red(r, g, b), GO_AREA[:2], min_w=60, min_h=50)
    if found:
        return center(max(found, key=lambda bx: (bx[2] - bx[0]) * (bx[3] - bx[1])))
    return None


def find_ok_button(img):
    """Green OK on the Congratulations popup. OCR often reads OK as 0K."""
    hits = []
    try:
        for text, box in ocr.read_lines(img, OK_AREA):
            name = text.lower().strip().replace("0", "o")
            if name in ("ok", "okay") and _green_enough(img, box):
                hits.append(box)
    except Exception:
        pass
    if hits:
        return center(min(hits, key=lambda bx: (bx[1], bx[0])))
    r, g, b = _crop(_rgb(img), OK_AREA)
    found = blobs(_green(r, g, b), OK_AREA[:2], min_w=80, min_h=28)
    if not found:
        return None
    return center(max(found, key=lambda bx: (bx[2] - bx[0]) * (bx[3] - bx[1])))


def find_close_button(img):
    """Orange/red X in the top-right of the arena panel."""
    r, g, b = _crop(_rgb(img), CLOSE_AREA)
    found = blobs(_orange(r, g, b), CLOSE_AREA[:2], min_w=16, min_h=16)
    small = [bx for bx in found if bx[2] - bx[0] <= 80 and bx[3] - bx[1] <= 80]
    found = small or found
    if not found:
        return None
    return center(min(found, key=lambda bx: (bx[1], -bx[0])))
