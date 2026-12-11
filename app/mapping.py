"""Detection for the Firestone map (missions) flow. Coordinates are client pixels at 1280x800."""

import re

import numpy as np
from PIL import Image

import ocr
import notify
from research import (
    _crop, _rgb, blobs, center, _gold_free, _timer_mask, _mask_components,
)

# Map screen.
CLOSE_AREA = (1100, 0, 1280, 140)
RANK_LIST_AREA = (1080, 720, 1280, 800)      # blue "Rank List" button
MISSION_AREA = (180, 100, 1170, 720)         # map pins
NAVAL_EXTRA_AREA = (0, 680, 840, 800)        # extra naval-icon strip along the bottom
MAP_UPPER_SEARCH = (180, 100, 1260, 300)     # map upper search box, after sliding up
MAP_LOWER_SEARCH = (160, 580, 1180, 720)     # map lower search box after 2x slide down
SQUAD_AREA = (740, 0, 880, 50)               # free squads "1/1"
POPUP_AREA = (250, 130, 1100, 720)
POPUP_CLOSE_AREA = (950, 110, 1100, 220)
BUSY_CLOSE_AREA = (1000, 160, 1040, 182)  # in-progress popup X
BUSY_CLOSE_CLICK = (1020, 171)
CLAIM_TEXT_AREA = (40, 120, 210, 340)    # left-card Claim word; a green pixel alone is not Claim
CLAIM_CLICK = (100, 166)                 # first left-card slot; no green Claim search
REFRESH_TIMER_AREA = (0, 750, 320, 800)  # "New missions in: mm:ss"
FREE_AREA = (40, 660, 250, 750)          # Refresh Now / yellow Free
MARKER_ABOVE_TIMER = 26      # the mission circle sits this far above its timer text

TIMER_RE = re.compile(r"(\d{1,2})[:.;,](\d\d)(?:[:.;,](\d\d))?")
DIGIT_FIXES = ocr.DIGIT_FIXES


def find_map_icon(img):
    """Click point of the map notify badge in the left column. Not the right-side Map button."""
    return notify.find_template(img, "map")


def find_naval_mission(img, area=None):
    """Ship-wheel naval mission pin on the open map, then the bottom extra strip."""
    found = notify.find_in_area(img, "map_naval", area or MISSION_AREA, min_score=0.80)
    if found:
        return found
    return notify.find_in_area(img, "map_naval", NAVAL_EXTRA_AREA, min_score=0.80)


def find_monster_mission(img, area=None):
    """Purple paw-print monster mission pin on the open map."""
    return notify.find_in_area(img, "map_monster", area or MISSION_AREA, min_score=0.80)


def find_guardian_mission(img, area=None):
    """Map guardian-hat pin, then the bottom extra strip like naval."""
    found = notify.find_in_area(img, "map_guardian", area or MISSION_AREA, min_score=0.80)
    if found:
        return found
    return notify.find_in_area(img, "map_guardian", NAVAL_EXTRA_AREA, min_score=0.80)


def find_titan_mission(img, area=None):
    """Volcano titan mission pin on the open map, then the bottom extra strip."""
    found = notify.find_in_area(img, "map_titan", area or MISSION_AREA, min_score=0.80)
    if found:
        return found
    return notify.find_in_area(img, "map_titan", NAVAL_EXTRA_AREA, min_score=0.80)


def find_shadow_mission(img, area=None):
    """Hooded shadow mission pin on the open map, then the bottom extra strip."""
    found = notify.find_in_area(img, "map_shadow", area or MISSION_AREA, min_score=0.80)
    if found:
        return found
    return notify.find_in_area(img, "map_shadow", NAVAL_EXTRA_AREA, min_score=0.80)


def find_sacred_mission(img, area=None):
    """Golden shrine sacred mission pin on the open map, then the bottom extra strip."""
    found = notify.find_in_area(img, "map_sacred", area or MISSION_AREA, min_score=0.80)
    if found:
        return found
    return notify.find_in_area(img, "map_sacred", NAVAL_EXTRA_AREA, min_score=0.80)


def find_custom_long_mission(img, path, area=None, name="map_custom"):
    """Uploaded titan, shadow, or sacred pin, then the bottom extra strip."""
    found = notify.find_file_in_area(img, path, area or MISSION_AREA, name=name, min_score=0.80)
    if found or area is not None:
        return found
    return notify.find_file_in_area(img, path, NAVAL_EXTRA_AREA, name=name, min_score=0.80)


SHORT_MISSION_TEMPLATES = {
    "swords": "map_swords",
    "treasure": "map_treasure",
    "scout": "map_scout",
}
TRIED_MASK_HALF = 26     # blank this far around an already-clicked pin so the next one wins


def find_short_mission(img, kind, area=None, tried=()):
    """Short-mission pin (swords / treasure map / scout), skipping pins already clicked."""
    name = SHORT_MISSION_TEMPLATES[kind]
    if tried:
        img = img.convert("RGB")
        a = np.array(img)
        for x, y in tried:
            a[max(0, y - TRIED_MASK_HALF):y + TRIED_MASK_HALF,
              max(0, x - TRIED_MASK_HALF):x + TRIED_MASK_HALF] = 0
        img = Image.fromarray(a)
    found = notify.find_in_area(img, name, area or MISSION_AREA, min_score=0.80)
    if found or area is not None:
        return found
    return notify.find_in_area(img, name, NAVAL_EXTRA_AREA, min_score=0.80)


def _orange(r, g, b):
    return (r > 230) & (g > 60) & (g < 130) & (b < 70)


def _claim_green(r, g, b):
    """Bright lime Claim pill (~50, 200, 40)."""
    return (g > 150) & (g - r > 50) & (g - b > 50) & (r < 140) & (b < 120)


def _claim_green_loose(r, g, b):
    """Wider lime for the one extra pass."""
    return (g > 120) & (g - r > 40) & (g - b > 40) & (r < 170) & (b < 150)


def find_close_button(img):
    r, g, b = _crop(_rgb(img), CLOSE_AREA)
    found = blobs(_orange(r, g, b), CLOSE_AREA[:2], min_w=20, min_h=20)
    return center(max(found, key=lambda bx: (bx[2] - bx[0]) * (bx[3] - bx[1]))) if found else None


def _rank_list_blue(r, g, b):
    return (b > 200) & (r < 80) & (g > 90) & (g < 170)


def read_refresh_clock(img):
    """(seconds or None, OCR text) for the bottom-left 'New missions in' clock."""
    try:
        lines = ocr.read_lines(img, REFRESH_TIMER_AREA)
    except Exception:
        return None, ""
    text = " ".join(part for part, _ in lines).strip()
    return _parse_seconds(text), text


def read_refresh_timer(img):
    """Seconds until new missions, from the bottom-left 'New missions in' clock."""
    seconds, _text = read_refresh_clock(img)
    return seconds


def find_accel_free(img):
    """Yellow Free on the bottom-left refresh slot. Never the gem Refresh Now."""
    try:
        for text, box in ocr.read_lines(img, FREE_AREA):
            name = text.lower().strip()
            if "free" not in name or "refresh" in name or len(name) > 10:
                continue
            x0, y0, x1, y1 = (int(v) for v in box)
            area = (max(0, x0 - 8), max(0, y0 - 8), min(img.width, x1 + 8), min(img.height, y1 + 8))
            a = np.asarray(img.crop(area).convert("RGB"), dtype=np.int16)
            if float(_gold_free(a[..., 0], a[..., 1], a[..., 2]).mean()) > 0.08:
                return center(box)
            return center(box)
    except Exception:
        pass
    return None


def is_map_screen(img):
    """Close X in the top-right and the blue "Rank List" button in the bottom-right."""
    if find_close_button(img) is None:
        return False
    r, g, b = _crop(_rgb(img), RANK_LIST_AREA)
    if blobs(_rank_list_blue(r, g, b), RANK_LIST_AREA[:2], min_w=80, min_h=20):
        return True
    try:
        for text, _ in ocr.read_lines(img, RANK_LIST_AREA):
            if "rank" in text.lower():
                return True
    except Exception:
        pass
    return False


def _box_has_claim_green(img, box, loose=False):
    x0, y0, x1, y1 = (int(v) for v in box)
    pad = 8
    area = (
        max(0, x0 - pad), max(0, y0 - pad),
        min(img.width, x1 + pad), min(img.height, y1 + pad),
    )
    a = np.asarray(img.crop(area).convert("RGB"), dtype=np.int16)
    green_fn = _claim_green_loose if loose else _claim_green
    return int(green_fn(a[..., 0], a[..., 1], a[..., 2]).sum()) >= 40


def find_claim_button(img, hard=False):
    """Green Claim on a left card. The word Claim is required; a lime pixel is not enough.

    hard=True: looser green on the same word.
    """
    try:
        hits = []
        for text, box in ocr.read_lines(img, CLAIM_TEXT_AREA):
            if "claim" not in text.lower():
                continue
            if _box_has_claim_green(img, box, loose=hard):
                hits.append(box)
        if not hits:
            return None
        return center(min(hits, key=lambda bx: (bx[1], bx[0])))
    except Exception:
        return None


def _okay_green(r, g, b):
    return (g > 110) & (g - r > 45) & (g - b > 45)


def _okay_green_enough(img, box, pad=8):
    x0, y0, x1, y1 = (int(v) for v in box)
    area = (max(0, x0 - pad), max(0, y0 - pad), min(img.width, x1 + pad), min(img.height, y1 + pad))
    a = np.asarray(img.crop(area).convert("RGB"), dtype=np.int16)
    return float(_okay_green(a[..., 0], a[..., 1], a[..., 2]).mean()) > 0.12


def _okay_boxes(img):
    try:
        boxes = []
        for text, box in ocr.read_lines(img, POPUP_AREA):
            name = text.lower().strip()
            if "okay" in name or name == "ok":
                boxes.append(box)
        return boxes
    except Exception:
        return []


def find_okay_button(img):
    """Green Okay on the Mission Rewards popup. Red/grey Okay is ignored."""
    for box in _okay_boxes(img):
        if _okay_green_enough(img, box):
            return center(box)
    return None


def find_claim_popup(img):
    """After Claim slot: ('green', point), ('red', True) for Cancel/in-progress, or None."""
    try:
        lines = ocr.read_lines(img, POPUP_AREA)
    except Exception:
        return None
    green = None
    cancel = False
    blob = []
    for text, box in lines:
        name = text.lower().strip()
        blob.append(name)
        if ("okay" in name or name == "ok") and _okay_green_enough(img, box):
            green = center(box)
        if "cancel" in name:
            cancel = True
    if green:
        return ("green", green)
    joined = " ".join(blob)
    if cancel or "in progress" in joined or "speed up" in joined:
        return ("red", True)
    return None


def _plain_word(text):
    return (text or "").lower().strip(".,!:;\"'`")


def _start_mission_pair(words):
    """(start box, mission box). Restart and Start time do not count."""
    for i, (text, box) in enumerate(words):
        if _plain_word(text) != "start":
            continue
        if i + 1 >= len(words) or not _plain_word(words[i + 1][0]).startswith("mission"):
            continue
        return box, words[i + 1][1]
    return None


def _start_mission_words(words):
    """Box around the words Start and mission. Restart and Start time do not count."""
    pair = _start_mission_pair(words)
    if not pair:
        return None
    start, mission = pair
    return (
        min(start[0], mission[0]), min(start[1], mission[1]),
        max(start[2], mission[2]), max(start[3], mission[3]),
    )


def _boxes_overlap(a, b, pad=8):
    return a[0] - pad < b[2] and b[0] < a[2] + pad and a[1] - pad < b[3] and b[1] < a[3] + pad


def _white_ink(img, box, minimum=12):
    """True when the box holds white letter pixels. Green lettering does not."""
    x0, y0, x1, y1 = (int(v) for v in box)
    x0, y0 = max(0, x0), max(0, y0)
    x1 = min(img.width, max(x0 + 1, x1))
    y1 = min(img.height, max(y0 + 1, y1))
    a = np.asarray(img.crop((x0, y0, x1, y1)).convert("RGB"), dtype=np.int16)
    return int((a.min(axis=2) > 190).sum()) >= minimum


def _green_pills(img, area, min_w=80, min_h=28, fill=0.55):
    """Solid green buttons. Sparse green lettering stays under the fill."""
    r, g, b = _crop(_rgb(img), area)
    mask = _okay_green(r, g, b)
    ox, oy = area[0], area[1]
    height, width = mask.shape
    pills = []
    for box in blobs(mask, (ox, oy), min_w=min_w, min_h=min_h):
        x0 = max(0, int(box[0]) - ox)
        y0 = max(0, int(box[1]) - oy)
        x1 = min(width, int(box[2]) - ox)
        y1 = min(height, int(box[3]) - oy)
        if x1 <= x0 or y1 <= y0:
            continue
        if float(mask[y0:y1, x0:x1].mean()) >= fill:
            pills.append(box)
    return pills


def find_start_button(img):
    """White Start mission on a solid green pill. Click the pill, not green lettering."""
    try:
        lines = ocr.read_word_lines(img, POPUP_AREA)
    except Exception:
        return None
    pairs = []
    for words in lines:
        pair = _start_mission_pair(words)
        if not pair:
            continue
        start_box, mission_box = pair
        if _white_ink(img, start_box) and _white_ink(img, mission_box):
            pairs.append(pair)
    if not pairs:
        return None
    hits = [
        pill for pill in _green_pills(img, POPUP_AREA)
        if _white_ink(img, pill, minimum=20) and any(
            _boxes_overlap(start_box, pill) and _boxes_overlap(mission_box, pill)
            for start_box, mission_box in pairs
        )
    ]
    if not hits:
        return None
    return center(max(hits, key=lambda bx: (bx[2] - bx[0]) * (bx[3] - bx[1])))


def is_busy_mission_popup(img):
    """True if the pin opened an in-progress popup (red Cancel, not green Start)."""
    try:
        lines = ocr.read_word_lines(img, POPUP_AREA)
    except Exception:
        return False
    if any(_start_mission_words(words) for words in lines):
        return False
    blob = " ".join(text.lower() for words in lines for text, _ in words)
    return "cancel" in blob or "in progress" in blob or "speed up" in blob


def find_busy_close(img):
    """X on the in-progress mission popup (1000,160)-(1040,182)."""
    r, g, b = _crop(_rgb(img), BUSY_CLOSE_AREA)
    found = blobs(_orange(r, g, b), BUSY_CLOSE_AREA[:2], min_w=8, min_h=8)
    small = [bx for bx in found if bx[2] - bx[0] <= 50 and bx[3] - bx[1] <= 50]
    found = small or found
    if found:
        return center(min(found, key=lambda bx: (bx[1], -bx[0])))
    return BUSY_CLOSE_CLICK


def find_popup_close(img):
    r, g, b = _crop(_rgb(img), POPUP_CLOSE_AREA)
    found = blobs(_orange(r, g, b), POPUP_CLOSE_AREA[:2], min_w=20, min_h=20)
    return center(found[0]) if found else None


def free_squads(img):
    """(free, total) from the squad counter at the top, or None when unreadable."""
    a = np.asarray(img.crop(SQUAD_AREA).convert("RGB"), dtype=np.int16)
    for threshold in (170, 190, 150):
        clean = Image.fromarray(np.where(a.min(axis=2) > threshold, 0, 255).astype(np.uint8))
        big = clean.convert("RGB").resize((clean.width * 3, clean.height * 3), Image.LANCZOS)
        padded = Image.new("RGB", (big.width + 40, big.height + 40), "white")
        padded.paste(big, (20, 20))
        for text, _ in ocr.read_lines(padded, (0, 0, padded.width, padded.height)):
            squads = _parse_squads(text)
            if squads:
                return squads
    return None


def _parse_squads(text):
    s = text.replace(" ", "").translate(DIGIT_FIXES)
    m = re.search(r"(\d+)[/\\](\d+)", s)
    if m:
        free, total = int(m.group(1)), int(m.group(2))
    elif re.fullmatch(r"\d1\d", s):         # the slash read as "1"
        free, total = int(s[0]), int(s[2])
    else:
        return None
    return (free, total) if 0 < total <= 20 and free <= total else None


def _dilate(mask, k):
    out = mask.copy()
    for dy in range(-k, k + 1):
        for dx in range(-k, k + 1):
            out |= np.roll(np.roll(mask, dy, 0), dx, 1)
    return out


def _fine_blobs(mask, origin, min_w=12, min_h=12, max_w=80, max_h=60, fill=0.2):
    """Like research.blobs but on a 2x2 grid so small pins still count."""
    grid = 2
    h, w = mask.shape
    gh, gw = h // grid, w // grid
    if gh == 0 or gw == 0:
        return []
    cells = mask[: gh * grid, : gw * grid].reshape(gh, grid, gw, grid).mean(axis=(1, 3)) > fill
    seen = np.zeros_like(cells)
    found = []
    for sy, sx in zip(*np.nonzero(cells)):
        if seen[sy, sx]:
            continue
        stack = [(int(sy), int(sx))]
        seen[sy, sx] = True
        y0 = y1 = int(sy)
        x0 = x1 = int(sx)
        while stack:
            cy, cx = stack.pop()
            y0, y1, x0, x1 = min(y0, cy), max(y1, cy), min(x0, cx), max(x1, cx)
            for ny, nx in ((cy + 1, cx), (cy - 1, cx), (cy, cx + 1), (cy, cx - 1)):
                if 0 <= ny < gh and 0 <= nx < gw and cells[ny, nx] and not seen[ny, nx]:
                    seen[ny, nx] = True
                    stack.append((ny, nx))
        box = (x0 * grid + origin[0], y0 * grid + origin[1],
               (x1 + 1) * grid + origin[0], (y1 + 1) * grid + origin[1])
        if min_w <= box[2] - box[0] <= max_w and min_h <= box[3] - box[1] <= max_h:
            found.append(box)
    return found


def _run_width(cols):
    """Longest consecutive True run in a 1-D mask, or 0."""
    hits = np.flatnonzero(cols)
    if hits.size == 0:
        return 0
    best = cur = 1
    for i in range(1, hits.size):
        cur = cur + 1 if hits[i] == hits[i - 1] + 1 else 1
        best = max(best, cur)
    return int(best)


def _strip_array(img, box):
    x0, y0, x1, y1 = (int(v) for v in box)
    x0, y0 = max(0, x0), max(0, y0)
    x1, y1 = min(img.width, x1), min(img.height, y1)
    if x1 - x0 < 8 or y1 - y0 < 4:
        return None
    return np.asarray(img.crop((x0, y0, x1, y1)).convert("RGB"), dtype=np.int16)


def _timer_ink(a):
    """White or pink digit pixels on the timer plate."""
    return ((a.min(axis=2) > 155)
            | ((a[..., 0] > 175) & (a[..., 0] - a[..., 1] > 8)))


def _has_stem(img, pin):
    """True if the small yellow pointer sits under the icon."""
    x0, y0, x1, y1 = (int(v) for v in pin)
    cx = (x0 + x1) // 2
    area = (max(0, cx - 11), min(img.height, y1 + 10),
            min(img.width, cx + 11), min(img.height, y1 + 34))
    a = _strip_array(img, area)
    if a is None:
        return False
    yellow = ((a[..., 0] > 175) & (a[..., 1] > 150) & (a[..., 2] > 60) & (a[..., 2] < 200)
              & (a[..., 0] - a[..., 2] > 20) & (np.abs(a[..., 0] - a[..., 1]) < 50))
    n = int(yellow.sum())
    if n < 18 or n > 180:
        return False
    cols = yellow.sum(axis=0)
    mid = cols[len(cols) // 2 - 4: len(cols) // 2 + 4].sum()
    return mid >= 10


def _find_pins(img, area=None):
    """Round mission icons (scroll, sword, chest, …) that have a timer under them."""
    area = area or MISSION_AREA
    r, g, b = _crop(_rgb(img), area)
    origin = area[:2]
    masks = (
        (r > 180) & (g < 165) & (b < 165) & (r - g > 40),
        (r > 185) & (g > 140) & (g < 235) & (b > 50) & (b < 190) & (r - b > 20),
        (r > 200) & (g > 160) & (b < 150) & (r - b > 50),
    )
    kept = []
    for mask in masks:
        for box in _fine_blobs(mask, origin, min_w=34, min_h=28, max_w=52, max_h=44):
            w, h = box[2] - box[0], box[3] - box[1]
            if h > w * 1.3 or w > h * 1.55:
                continue
            region = mask[box[1] - origin[1]:box[3] - origin[1],
                          box[0] - origin[0]:box[2] - origin[0]]
            if region.size == 0 or float(region.mean()) < 0.22:
                continue
            if not _has_stem(img, box):
                continue
            cx, cy = (box[0] + box[2]) // 2, (box[1] + box[3]) // 2
            if any(abs(cx - (k[0] + k[2]) // 2) < 22 and abs(cy - (k[1] + k[3]) // 2) < 22 for k in kept):
                continue
            kept.append(box)
    return kept


def _timer_strip(pin):
    """Band between the round icon and the yellow stem, where the time sits."""
    x0, y0, x1, y1 = pin
    cx = (int(x0) + int(x1)) // 2
    bottom = int(y1)
    return (cx - 38, bottom - 2, cx + 38, bottom + 24)


def _timer_length(img, box):
    """Width of the timer plate or digit ink. None when that width is unclear."""
    a = _strip_array(img, box)
    if a is None:
        return None
    ink = _run_width(_timer_ink(a).sum(axis=0) >= 3)
    if 10 <= ink <= 55:
        return ink
    plate = (a.max(axis=2) < 110) & (a[..., 1] - a[..., 0] < 25)
    run = _run_width(plate.sum(axis=0) >= 4)
    if 10 <= run <= 70:
        return run
    return None


def _has_timer_plate(img, box):
    """True if a dark time underlay sits under the pin (not snow or an in-progress ring)."""
    a = _strip_array(img, box)
    if a is None:
        return False
    dark_run = _run_width((a.max(axis=2) < 110).sum(axis=0) >= 3)
    ink_run = _run_width(_timer_ink(a).sum(axis=0) >= 3)
    return dark_run >= 8 and ink_run <= 55


def _digits_in(text):
    return "".join(ch for ch in text.translate(DIGIT_FIXES) if ch.isdigit())


def _quest_hour(hours):
    """A lone 1 in the hour place is often read as 71, 10, or 11."""
    if hours in (71, 10, 11):
        return 1
    return hours


def _quest_field(value):
    """Minutes and seconds are a clock. A leading 7 is a thin 1: 70 -> 10, 74 -> 14.

    60 or more is not a minute or a second, so that read is dropped.
    """
    if 70 <= value <= 79:
        value -= 60
    if value >= 60:
        return None
    return value


def _quest_mmss(mm, ss):
    """(minutes, seconds) after the leading-7 fix, or None when either is past 59."""
    mm = _quest_field(mm)
    ss = _quest_field(ss)
    if mm is None or ss is None:
        return None
    return mm, ss


def _format_quest_clock(seconds):
    """h:mm:ss, or m:ss when the clock is under an hour."""
    seconds = int(seconds)
    hours, rem = divmod(seconds, 3600)
    mm, ss = divmod(rem, 60)
    if hours:
        return f"{hours}:{mm:02d}:{ss:02d}"
    return f"{mm}:{ss:02d}"


def _parse_clock_marks(text, quest=False):
    """h:mm:ss when the colons were misread.

    The mark before the last two digits is always ':' ('/55' is ':55').
    The mark before mm is the same, and a '1' there is that colon when an
    hour digit still stands in front of it ('•1107/55' is 1:07:55).
    """
    s = text.replace(" ", "").translate(DIGIT_FIXES)
    if any(ch.isalpha() for ch in s):
        return None
    i = len(s) - 1
    while i >= 0 and not s[i].isdigit():
        i -= 1
    if i < 1 or not s[i - 1].isdigit():
        return None
    ss = int(s[i - 1:i + 1])
    i -= 2
    if i < 0 or s[i].isdigit():
        return None
    while i >= 0 and not s[i].isdigit():
        i -= 1
    if i < 0 or not s[i].isdigit():
        return None
    if i >= 1 and s[i - 1].isdigit():
        mm = int(s[i - 1:i + 1])
        i -= 2
    else:
        mm = int(s[i])
        i -= 1
    if quest:
        pair = _quest_mmss(mm, ss)
        if pair is None:
            return None
        mm, ss = pair
    elif mm >= 60 or ss >= 60:
        return None
    if i >= 0 and not s[i].isdigit():
        while i >= 0 and not s[i].isdigit():
            i -= 1
    elif i >= 1 and s[i] == "1" and s[i - 1].isdigit():
        i -= 1
    hours_s = "".join(ch for ch in s[:i + 1] if ch.isdigit())
    if not hours_s:
        return mm * 60 + ss or None
    hours = int(hours_s)
    if quest:
        hours = _quest_hour(hours)
    if not 0 < hours <= 99:
        return None
    return hours * 3600 + mm * 60 + ss


def _parse_seconds(text, quest=False):
    """Read a timer. 5–6 digits are always h:mm:ss (up to 99:59:59), never discarded."""
    marked = _parse_clock_marks(text, quest=quest)
    if marked is not None:
        return marked
    leftover = sum(ch.isalpha() for ch in text.translate(DIGIT_FIXES))
    digits = _digits_in(text)
    if leftover and len(digits) < 5:
        return None
    if len(digits) >= 5:
        hours, mm, ss = int(digits[:-4]), int(digits[-4:-2]), int(digits[-2:])
        if quest:
            hours = _quest_hour(hours)
            pair = _quest_mmss(mm, ss)
        else:
            pair = (mm, ss) if mm < 60 and ss < 60 else None
        if pair is not None and 0 < hours <= 99:
            mm, ss = pair
            return hours * 3600 + mm * 60 + ss
    if len(digits) == 4:
        mm, ss = int(digits[:2]), int(digits[2:])
        if quest:
            pair = _quest_mmss(mm, ss)
        else:
            pair = (mm, ss) if mm < 60 and ss < 60 else None
        if pair is not None:
            mm, ss = pair
            return mm * 60 + ss or None
    m = TIMER_RE.search(text.replace(" ", "").translate(DIGIT_FIXES))
    if not m:
        return None
    parts = [int(p) for p in m.groups() if p is not None]
    if quest and len(parts) == 3:
        parts[0] = _quest_hour(parts[0])
    if quest and len(parts) >= 2:
        pair = _quest_mmss(parts[-2], parts[-1])
        if pair is None:
            return None
        parts[-2], parts[-1] = pair
    elif any(p >= 60 for p in parts[1:]):
        return None
    seconds = 0
    for p in parts:
        seconds = seconds * 60 + p
    return seconds or None


def _read_timer(img, box):
    """(text, seconds or None, digit_count). Hour-long readings are kept."""
    x0, y0, x1, y1 = box
    area = (max(0, x0 - 6), max(0, y0 - 4), min(img.width, x1 + 6), min(img.height, y1 + 4))
    a = np.asarray(img.crop(area).convert("RGB"), dtype=np.int16)
    texts = []
    inks = [a.min(axis=2) > t for t in (170, 185, 150)]
    inks.append(_timer_ink(a))
    for ink in inks:
        clean = Image.fromarray(np.where(ink, 0, 255).astype(np.uint8))
        big = clean.convert("RGB").resize((clean.width * 3, clean.height * 3), Image.LANCZOS)
        padded = Image.new("RGB", (big.width + 40, big.height + 40), "white")
        padded.paste(big, (20, 20))
        for text, _ in ocr.read_lines(padded, (0, 0, padded.width, padded.height)):
            texts.append(text)
            seconds = _parse_seconds(text)
            if seconds:
                return text, seconds, len(_digits_in(text))
    text = texts[0] if texts else ""
    return text, None, len(_digits_in(text))


LONG_BAR = 42       # 4-digit plates are long; 5-digit ones are short. Unclear → 5?


def _digit_rank(text, seconds, length):
    """(digits, guessed). Readable time is exact; else bar length; else 5?."""
    if seconds:
        digits = 5 if seconds >= 3600 or sum(ch in ":.;," for ch in text) >= 2 else 4
        if len(_digits_in(text)) >= 5:
            digits = 5
        return digits, False
    if length is None:
        return 5, True
    return (4 if length >= LONG_BAR else 5), True


def find_missions(img, area=None):
    """One mission per pin: [(point, seconds, text, digits, guessed)], longest first.

    Click the round icon. Time is read under it; if that fails, bar length;
    if that fails too, treat as 5 digits (logged as 5?). 5? beats a real 4.
    """
    area = area or MISSION_AREA
    missions = []
    for pin in _find_pins(img, area):
        strip = _timer_strip(pin)
        text, seconds, _ = _read_timer(img, strip)
        if not seconds and not _has_timer_plate(img, strip):
            continue
        length = None if seconds else _timer_length(img, strip)
        digits, guessed = _digit_rank(text, seconds, length)
        point = center(pin)
        missions.append((point, seconds, text, digits, guessed))
    # More digits first. Guessed 5? still beats a confirmed 4-digit time.
    missions.sort(key=lambda m: (m[3], m[1] or 0), reverse=True)
    unique = []
    for mission in missions:
        x, y = mission[0]
        if any(abs(x - u[0][0]) < 36 and abs(y - u[0][1]) < 36 for u in unique):
            continue
        unique.append(mission)
    return unique


def _unused(missions, exclude, dist=40):
    out = []
    for mission in missions:
        x, y = mission[0]
        if any(abs(x - ex) < dist and abs(y - ey) < dist for ex, ey in exclude):
            continue
        if any(abs(x - u[0][0]) < 28 and abs(y - u[0][1]) < 28 for u in out):
            continue
        out.append(mission)
    return out


def find_yellow_pin_missions(img, area=None):
    """World-map fallback: yellow/gold pin only, no timer required."""
    area = area or MISSION_AREA
    r, g, b = _crop(_rgb(img), area)
    origin = area[:2]
    yellow = ((r > 175) & (g > 145) & (b > 40) & (b < 210)
              & (r - b > 18) & (np.abs(r - g) < 55))
    missions = []
    for box in _fine_blobs(yellow, origin, min_w=8, min_h=8, max_w=30, max_h=28, fill=0.28):
        w, h = box[2] - box[0], box[3] - box[1]
        if w > h * 1.8 or h > w * 2.2:
            continue
        region = yellow[box[1] - origin[1]:box[3] - origin[1],
                        box[0] - origin[0]:box[2] - origin[0]]
        if region.size == 0:
            continue
        fill = float(region.mean())
        if fill < 0.32:
            continue
        cx = (box[0] + box[2]) // 2
        cy = max(area[1], (box[1] + box[3]) // 2 - 10)
        missions.append(((cx, cy), None, "yellow pin", 5, True, fill))
    missions.sort(key=lambda m: m[5], reverse=True)
    return [m[:5] for m in missions]


def _yellow_stem(a):
    r, g, b = a[..., 0], a[..., 1], a[..., 2]
    return ((r > 175) & (g > 150) & (b > 60) & (b < 200)
            & (r - b > 20) & (np.abs(r - g) < 50))


def _plate_has_stem(img, plate):
    """Yellow pointer under/around a timer plate."""
    x0, y0, x1, y1 = (int(v) for v in plate)
    cx = (x0 + x1) // 2
    band = (max(0, cx - 12), max(0, y0 - 6),
            min(img.width, cx + 12), min(img.height, y1 + 28))
    a = _strip_array(img, band)
    if a is None:
        return False
    yellow = _yellow_stem(a)
    n = int(yellow.sum())
    if n < 18 or n > 180:
        return False
    cols = yellow.sum(axis=0)
    mid = cols[max(0, len(cols) // 2 - 4): len(cols) // 2 + 4].sum()
    return int(mid) >= 10


def find_stem_plate_missions(img, area=None):
    """Primary: dark timer plate plus yellow stem. Click the icon above the plate.

    Time is used when OCR can read it; unread plates are still clicked.
    """
    area = area or MISSION_AREA
    r, g, b = _crop(_rgb(img), area)
    origin = area[:2]
    a = np.stack([r, g, b], axis=-1)
    dark = a.max(axis=2) < 115
    missions = []
    for box in _fine_blobs(dark, origin, min_w=20, min_h=10, max_w=58, max_h=24, fill=0.25):
        w, h = box[2] - box[0], box[3] - box[1]
        if w < h * 1.15:
            continue
        sub = a[box[1] - origin[1]:box[3] - origin[1],
                box[0] - origin[0]:box[2] - origin[0]]
        if sub.size == 0:
            continue
        ink = ((sub.min(axis=2) > 150)
               | ((sub[..., 0] > 175) & (sub[..., 0] - sub[..., 1] > 8)))
        ink_n = int(ink.sum())
        dfill = float((sub.max(axis=2) < 115).mean())
        if ink_n < 18 or ink_n > 240 or dfill < 0.26:
            continue
        if not _plate_has_stem(img, box):
            continue
        text, seconds, digit_n = _read_timer(img, box)
        if seconds:
            digits, guessed = _digit_rank(text, seconds, None)
        else:
            digits, guessed = 5, True
        cx = (box[0] + box[2]) // 2
        cy = max(area[1], box[1] - 20)
        missions.append(((cx, cy), seconds, text, digits, guessed))
    missions.sort(key=lambda m: (1 if m[1] else 0, m[3] or 0, m[1] or 0), reverse=True)
    unique = []
    for mission in missions:
        x, y = mission[0]
        if any(abs(x - u[0][0]) < 36 and abs(y - u[0][1]) < 36 for u in unique):
            continue
        unique.append(mission)
    return unique


def find_dark_plate_missions(img, area=None):
    """Last fallback: dark timer underlay with light digits. No pin required."""
    area = area or MISSION_AREA
    r, g, b = _crop(_rgb(img), area)
    origin = area[:2]
    a = np.stack([r, g, b], axis=-1)
    dark = a.max(axis=2) < 115
    scored = []
    for box in _fine_blobs(dark, origin, min_w=20, min_h=10, max_w=58, max_h=24, fill=0.25):
        w, h = box[2] - box[0], box[3] - box[1]
        if w < h * 1.15:
            continue
        sub = a[box[1] - origin[1]:box[3] - origin[1],
                box[0] - origin[0]:box[2] - origin[0]]
        if sub.size == 0:
            continue
        ink = ((sub.min(axis=2) > 150)
               | ((sub[..., 0] > 175) & (sub[..., 0] - sub[..., 1] > 8)))
        ink_n = int(ink.sum())
        dfill = float((sub.max(axis=2) < 115).mean())
        if ink_n < 18 or ink_n > 240 or dfill < 0.26:
            continue
        cx = (box[0] + box[2]) // 2
        cy = max(area[1], (box[1] + box[3]) // 2 - 16)
        scored.append(((cx, cy), None, "dark plate", 5, True, ink_n))
    scored.sort(key=lambda m: m[5], reverse=True)
    return [m[:5] for m in scored]


def point_in_area(point, area):
    x, y = point
    x0, y0, x1, y1 = area
    return x0 <= x <= x1 and y0 <= y <= y1


def find_mission_candidates(img, exclude=(), area=None):
    """Normal pin, yellow pin, dark plate. (missions, method)."""
    area = area or MISSION_AREA
    normal = _unused(find_missions(img, area), exclude)
    if normal:
        return normal, "normal"
    yellow = _unused(find_yellow_pin_missions(img, area), exclude)
    if yellow:
        return yellow, "yellow pin"
    plates = _unused(find_dark_plate_missions(img, area), exclude)
    if plates:
        return plates, "dark plate"
    return [], "none"


def describe_digits(digits, guessed):
    return f"{digits}?" if guessed else str(digits)


def describe_seconds(seconds):
    if seconds is None:
        return "unknown time"
    h, rest = divmod(seconds, 3600)
    m, s = divmod(rest, 60)
    return f"{h}:{m:02d}:{s:02d}" if h else f"{m}:{s:02d}"


# --- Top quest / popup timers --------------------------------------------
TOP_QUEST_CLICK = (100, 166)             # topmost left-panel map quest
TOP_QUEST_TIMER_AREA = (75, 200, 165, 225)  # accelerated map-mission timer
TOP_QUEST_POPUP_TIMER_AREA = (600, 440, 680, 465)  # timer on the opened quest popup
POPUP_FREE_AREA = (820, 470, 1060, 580)  # orange Free on the mission popup


def _column_stem(glyph):
    """Longest unbroken vertical ink run, as a fraction of the glyph height."""
    height = glyph.shape[0]
    if height < 1:
        return 0.0
    best = 0
    for col in range(glyph.shape[1]):
        run = cur = 0
        for on in glyph[:, col]:
            if on:
                cur += 1
                if cur > run:
                    run = cur
            else:
                cur = 0
        if run > best:
            best = run
    return best / height


# A 1's stem reaches this far down the glyph. On the quest-timer samples a 1
# is 0.94-1.0 and a 7 tops out near 0.62, so 0.80 sits between them.
_STEM_RUN = 0.80


def _glyph_one_or_seven(mask, box):
    """'1' when a column of ink runs from top to bottom, '7' when none does.

    The 7 is a top bar plus a diagonal, so no single column goes from the
    bottom to the top. That 7 is also about 40% wider than the 1
    (sample boxes 10px wide versus 7px). Both glyphs have a full-width top
    relative to themselves, so the stem is what separates them.
    """
    x0, y0, x1, y1 = box
    glyph = np.asarray(mask[y0:y1, x0:x1], dtype=bool)
    height, width = glyph.shape
    if height < 6 or width < 1 or int(glyph.sum()) < 6:
        return None
    ratio = width / height
    if _column_stem(glyph) >= _STEM_RUN and ratio <= 0.55:
        return "1"
    top_n = max(1, int(round(height * 0.28)))
    top_w = int(glyph[:top_n].any(axis=0).sum())
    if _column_stem(glyph) < _STEM_RUN and top_w >= width * 0.70 and ratio >= 0.52:
        return "7"
    return None


def _touching_one_seven_cut(glyph):
    """Column where a touching 1 and 7 (either order) should be split, or None.

    A 1px gap already separates them. When they share an edge the pair is one
    blob about as wide as the two glyphs together, with a thin valley between.
    """
    height, width = glyph.shape
    if height < 6 or width <= height * 0.78:
        return None
    counts = glyph.sum(axis=0)
    peak = int(counts.max()) if counts.size else 0
    if peak < 4:
        return None
    lo = max(3, int(round(height * 0.28)))
    hi = width - lo
    best = None
    for cut in range(lo, hi + 1):
        boundary = int(min(counts[cut - 1], counts[min(cut, width - 1)]))
        if boundary > peak * 0.45:
            continue
        left = glyph[:, :cut]
        right = glyph[:, cut:]
        left_kind = _glyph_one_or_seven(left, (0, 0, left.shape[1], left.shape[0]))
        right_kind = _glyph_one_or_seven(right, (0, 0, right.shape[1], right.shape[0]))
        if left_kind not in ("1", "7") or right_kind not in ("1", "7"):
            continue
        score = (peak - boundary, -abs(cut - width / 2))
        if best is None or score > best[0]:
            best = (score, cut)
    if best is None:
        return None
    return best[1]


def _quest_digit_boxes(mask):
    """Digit blobs on a timer ink mask, colon dots left out.

    A 1 touching a 7 is split on the valley between them. Each half is then
    its own digit.
    """
    if mask is None or getattr(mask, "size", 0) == 0:
        return []
    boxes = []
    for x0, y0, x1, y1, area_px in _mask_components(mask):
        bw, bh = x1 - x0, y1 - y0
        if bh <= 5 and bw <= 5:
            continue
        if bh < 6 or area_px < 8 or bw > bh * 2.2:
            continue
        glyph = np.asarray(mask[y0:y1, x0:x1], dtype=bool)
        cut = _touching_one_seven_cut(glyph)
        if cut is None:
            if bw > bh * 1.8:
                continue
            boxes.append((x0, y0, x1, y1))
            continue
        boxes.append((x0, y0, x0 + cut, y1))
        boxes.append((x0 + cut, y0, x1, y1))
    return boxes


def _fix_one_seven_mask(mask, translated):
    """Swap 1/7 when this mask lines up with the OCR digits. None if it does not."""
    positions = [i for i, ch in enumerate(translated) if ch.isdigit()]
    boxes = _quest_digit_boxes(mask)
    if not positions or len(positions) != len(boxes):
        return None
    out = list(translated)
    for i, box in zip(positions, boxes):
        if out[i] not in "17":
            continue
        kind = _glyph_one_or_seven(mask, box)
        if kind and kind != out[i]:
            out[i] = kind
    return "".join(out)


def _fix_one_seven(img, area, text, mask=None):
    """Override a 1/7 from the ink shape. Other digits stay as OCR read them."""
    if not text:
        return text
    translated = text.translate(DIGIT_FIXES)
    if "1" not in translated and "7" not in translated:
        return text
    masks = []
    if mask is not None:
        masks.append(np.asarray(mask, dtype=bool))
    try:
        crop = np.asarray(img.crop(area).convert("RGB"), dtype=np.int16)
        masks.append(_timer_ink(crop))
        masks.append(_timer_mask(img, area))
    except Exception:
        pass
    for item in masks:
        fixed = _fix_one_seven_mask(item, translated)
        if fixed is None:
            continue
        return fixed if fixed != translated else text
    return text


def _accept_quest_text(img, area, text, mask=None):
    fixed = _fix_one_seven(img, area, text, mask=mask)
    seconds = _parse_seconds(fixed, quest=True)
    if not seconds:
        return None, fixed
    return seconds, _format_quest_clock(seconds)


def _read_seconds_plain(img, area):
    """(seconds or None, raw OCR text). Whole-box OCR, then pin-timer ink pass."""
    seen = []
    try:
        for text, _ in ocr.read_lines(img, area):
            seconds, text = _accept_quest_text(img, area, text)
            if text:
                seen.append(text)
            if seconds:
                return seconds, text
    except Exception as exc:
        seen.append(f"(ocr error: {exc})")
    try:
        text, _, _ = _read_timer(img, area)
        seconds, text = _accept_quest_text(img, area, text)
        if text and text not in seen:
            seen.append(text)
        if seconds:
            return seconds, text
    except Exception as exc:
        seen.append(f"(ocr error: {exc})")
    return None, " | ".join(seen)


def _joined_clock(lines):
    return " ".join(text for text, _ in lines).strip()


def _read_seconds_enlarged(img, area):
    """(seconds or None, raw OCR text).

    Same box, drawn larger. The line is joined and parsed like the
    bottom-left 'New missions in' clock.
    """
    seen = []
    try:
        text = _joined_clock(ocr.read_lines(img, area, scale=4))
        if text:
            seen.append(text)
        text = _fix_one_seven(img, area, text) if text else text
        seconds = _parse_seconds(text, quest=True) if text else None
        if seconds:
            return seconds, text
    except Exception as exc:
        seen.append(f"(ocr error: {exc})")
    try:
        crop = np.asarray(img.crop(area).convert("RGB"), dtype=np.int16)
        ink = _timer_ink(crop)
        clean = Image.fromarray(np.where(ink, 0, 255).astype(np.uint8)).convert("RGB")
        text = _joined_clock(ocr.read_lines(clean, (0, 0, clean.width, clean.height), scale=4))
        if text:
            seen.append(text)
        text = _fix_one_seven(img, area, text, mask=ink) if text else text
        seconds = _parse_seconds(text, quest=True) if text else None
        if seconds:
            return seconds, text
    except Exception as exc:
        seen.append(f"(ocr error: {exc})")
    return None, " | ".join(seen)


def peek_quest_timer(img, popup=False, method=None):
    """(seconds or None, raw OCR text) from the left-panel or popup timer box."""
    area = TOP_QUEST_POPUP_TIMER_AREA if popup else TOP_QUEST_TIMER_AREA
    if method == "enlarged":
        return _read_seconds_enlarged(img, area)
    return _read_seconds_plain(img, area)


def read_top_quest_timer(img):
    """Seconds left on the topmost left-panel map quest, or None."""
    remain, _ = _read_seconds_plain(img, TOP_QUEST_TIMER_AREA)
    return remain


def read_top_quest_popup_timer(img):
    """Seconds left on the opened top-quest popup, or None."""
    remain, _ = _read_seconds_enlarged(img, TOP_QUEST_POPUP_TIMER_AREA)
    return remain


def _mission_free_text(img):
    """Click point of the word Free on the mission popup, or None."""
    try:
        for text, box in ocr.read_lines(img, POPUP_AREA):
            name = text.lower().strip()
            if "free" not in name or "refresh" in name:
                continue
            return center(box)
    except Exception:
        return None
    return None


def find_mission_free(img):
    """Orange Free on the in-progress mission popup. Not the yellow refresh Free."""
    found = notify.find_in_area(
        img, "map_mission_free", POPUP_FREE_AREA,
        min_score=0.65, scales=(0.85, 0.95, 1.0, 1.1), step=1,
    )
    if found:
        return found
    return _mission_free_text(img)


def find_mission_free_text(img):
    """Free only when the popup shows the word Free. A button picture alone is not enough."""
    return _mission_free_text(img)
