"""Detection for the Firestone research flow. Coordinates are client pixels at 1280x800."""

import re
from dataclasses import dataclass
from difflib import SequenceMatcher

import numpy as np
from PIL import Image

import notify
import ocr

# Circular notify badges, stacked on the far left (the yellow-box column).
NOTIFY_AREA = (0, 170, 100, 620)
NOTIFY_CENTER_X = (36, 52)  # click the disc middle, not the left grass
ICON_RADIUS = 26            # one stacked badge
ICON_INNER_RADIUS = 16
MIN_DISC_RIM = 90
DISC_NMS = 51               # merge offset hits on the same badge; keep the next stacked one
# Pixel floors at slider 5 (current default). Other settings scale as strictness / 5.
DEFAULT_STRICTNESS = 5
MIN_ICON_BLUE = 50
MIN_ICON_RED = 8
MIN_ICON_RING = 80
MIN_ICON_WHITE = 30

# Research screen.
CLAIM_AREA = (0, 640, 1280, 800)
TREE_AREA = (0, 100, 1140, 680)     # right of this are the Meteorite/Firestone tabs
OPEN_CLICK = (1200, 460)            # first click after the screen opens (right-side tab)
EMPTY_COLUMN_CLICK = (750, 90)      # after right-most column (move) finds nothing
POPUP_AREA = (250, 150, 1030, 720)
CLOSE_AREA = (1100, 0, 1280, 140)
SKY_AREA = (0, 0, 600, 120)
SLOT_PANEL_AREA = (0, 690, 940, 790)   # "Select a research" / "Unlock second slot" panels
SLOT_TIMER_AREA = (0, 690, 980, 800)   # running-research cards at the bottom
SLOT_SPLIT_X = 470
SLOT1_TIME_AREA = (155, 730, 260, 770)  # left card remaining-time digits
SLOT2_TIME_AREA = (620, 730, 700, 770)  # right card remaining-time digits
BAR_WIDTH = 195                         # level bar under a node name

GRID = 4                     # blob search works on GRID x GRID cells


def _rgb(img):
    a = np.asarray(img.convert("RGB"), dtype=np.int16)
    return a[..., 0], a[..., 1], a[..., 2]


def _crop(channels, area):
    x0, y0, x1, y1 = area
    return [c[y0:y1, x0:x1] for c in channels]


def _green(r, g, b):
    return (g > 120) & (r < 90) & (b < 90) & (g - r > 60)


def _node_blue(r, g, b):
    return (r < 50) & (g > 45) & (g < 100) & (b > 190) & (b - g > 100)


def _node_yellow(r, g, b):
    return (r > 200) & (g > 165) & (b < 175) & (r - b > 50)


def _node_grey(r, g, b):
    return (r > 110) & (np.abs(r - g) < 25) & (b - r >= 0) & (b - r < 50)


def _icon_blue(r, g, b):
    return (b > 170) & (b - r > 60) & (g > 80)


def _orange(r, g, b):
    return (r > 230) & (g > 60) & (g < 130) & (b < 70)


def _sky(r, g, b):
    # Navy research sky; the town's sea is cyan (green close to blue).
    return (b > 95) & (b - r > 70) & (b - g > 45)


def _slot_panel(r, g, b):
    return (np.abs(r - 45) < 15) & (np.abs(g - 88) < 15) & (np.abs(b - 135) < 15)


def blobs(mask, origin=(0, 0), min_w=1, min_h=1):
    """Connected regions of a boolean mask as (x0, y0, x1, y1) in image coords."""
    h, w = mask.shape
    gh, gw = h // GRID, w // GRID
    if gh == 0 or gw == 0:
        return []
    cells = mask[: gh * GRID, : gw * GRID].reshape(gh, GRID, gw, GRID).mean(axis=(1, 3)) > 0.4
    seen = np.zeros_like(cells)
    found = []
    for sy, sx in zip(*np.nonzero(cells)):
        if seen[sy, sx]:
            continue
        stack = [(sy, sx)]
        seen[sy, sx] = True
        y0 = y1 = sy
        x0 = x1 = sx
        while stack:
            cy, cx = stack.pop()
            y0, y1, x0, x1 = min(y0, cy), max(y1, cy), min(x0, cx), max(x1, cx)
            for ny, nx in ((cy + 1, cx), (cy - 1, cx), (cy, cx + 1), (cy, cx - 1)):
                if 0 <= ny < gh and 0 <= nx < gw and cells[ny, nx] and not seen[ny, nx]:
                    seen[ny, nx] = True
                    stack.append((ny, nx))
        box = (x0 * GRID + origin[0], y0 * GRID + origin[1],
               (x1 + 1) * GRID + origin[0], (y1 + 1) * GRID + origin[1])
        if box[2] - box[0] >= min_w and box[3] - box[1] >= min_h:
            found.append(box)
    return found


def center(box):
    return int(box[0] + box[2]) // 2, int(box[1] + box[3]) // 2


def _icon_red(r, g, b):
    return (r > 190) & (g < 90) & (b < 100)


def _icon_ring(r, g, b):
    # Older badges: bright orange rim. Current badges: pale peach / cream rim.
    orange = (r > 200) & (g > 80) & (g < 170) & (b < 110) & (r - g > 60)
    peach = (r > 190) & (g > 130) & (g < 230) & (b > 90) & (b < 200) & (r - g > 20) & (g - b > 10)
    return orange | peach


def _icon_white(r, g, b):
    return (r > 200) & (g > 200) & (b > 200)


def _icon_scroll(r, g, b):
    """Tan map-scroll wood. Research badges should not have this in the disc."""
    return (r > 150) & (r < 215) & (g > 95) & (g < 150) & (b > 25) & (b < 80) & (r - g > 45)


def _disc_masks():
    yy, xx = np.mgrid[-ICON_RADIUS:ICON_RADIUS + 1, -ICON_RADIUS:ICON_RADIUS + 1]
    d = np.hypot(xx, yy)
    return d <= ICON_INNER_RADIUS, (d > ICON_INNER_RADIUS) & (d <= ICON_RADIUS)


def _notify_rim(r, g, b):
    """White / peach / orange ring of a stacked notify button."""
    pale = (r > 185) & (g > 170) & (b > 155)
    orange = (r > 200) & (g > 45) & (g < 170) & (b < 110) & (r - g > 60)
    peach = (r > 190) & (g > 130) & (g < 230) & (b > 90) & (b < 200) & (r - g > 20)
    return pale | orange | peach


def find_notify_discs(img):
    """Centers of the stacked circular notify badges. One point per badge."""
    x0, y0, _, _ = NOTIFY_AREA
    r, g, b = _crop(_rgb(img), NOTIFY_AREA)
    rim = _notify_rim(r, g, b)
    _, outer = _disc_masks()
    rad = ICON_RADIUS
    h, w = rim.shape
    cx0 = max(rad, NOTIFY_CENTER_X[0] - x0)
    cx1 = min(w - rad, NOTIFY_CENTER_X[1] - x0)
    raw = []
    for cy in range(rad, h - rad, 2):
        for cx in range(cx0, cx1 + 1, 2):
            win = (slice(cy - rad, cy + rad + 1), slice(cx - rad, cx + rad + 1))
            rim_out = int(rim[win][outer].sum())
            if rim_out < MIN_DISC_RIM:
                continue
            raw.append((rim_out, cx + x0, cy + y0))
    raw.sort(reverse=True)
    kept = []
    limit = DISC_NMS * DISC_NMS
    for score, x, y in raw:
        if any((x - kx) ** 2 + (y - ky) ** 2 <= limit for _, kx, ky in kept):
            continue
        kept.append((score, x, y))
    return [(x, y) for _, x, y in kept]


def notify_channels_at(channels, point):
    """RGB window of one notify badge, or None if the disc sits on the edge."""
    r, g, b = channels
    x, y = point
    rad = ICON_RADIUS
    h, w = r.shape
    if not (rad <= x < w - rad and rad <= y < h - rad):
        return None
    sl = (slice(y - rad, y + rad + 1), slice(x - rad, x + rad + 1))
    return r[sl], g[sl], b[sl]


def icon_thresholds(strictness=DEFAULT_STRICTNESS):
    """Pixel floors for the research badge. Slider 5 is the current default."""
    factor = max(1, int(strictness)) / DEFAULT_STRICTNESS
    return {
        "blue": max(1, round(MIN_ICON_BLUE * factor)),
        "red": max(1, round(MIN_ICON_RED * factor)),
        "ring": max(1, round(MIN_ICON_RING * factor)),
        "white": max(1, round(MIN_ICON_WHITE * factor)),
    }


def find_research_icon(img, strictness=DEFAULT_STRICTNESS):
    """Click point of the blue diamond + red gem notify badge in the left column."""
    return notify.find_template(img, "research")


def _close_box(channels):
    r, g, b = _crop(channels, CLOSE_AREA)
    found = blobs(_orange(r, g, b), CLOSE_AREA[:2], min_w=20, min_h=20)
    return max(found, key=lambda bx: (bx[2] - bx[0]) * (bx[3] - bx[1])) if found else None


def is_research_screen(img):
    channels = _rgb(img)
    if _close_box(channels) is None:
        return False
    if _sky(*_crop(channels, SKY_AREA)).mean() < 0.6:
        return False
    if _slot_panel(*_crop(channels, SLOT_PANEL_AREA)).mean() <= 0.25:
        return False
    return True


def find_close_button(img):
    box = _close_box(_rgb(img))
    return center(box) if box else None


def find_claim_buttons(img):
    r, g, b = _crop(_rgb(img), CLAIM_AREA)
    found = blobs(_green(r, g, b), CLAIM_AREA[:2], min_w=70, min_h=28)
    return [center(bx) for bx in sorted(found)]


def pick_tree_node(img, position="middle"):
    """Top, middle or bottom node of the right-most column of blue (available) nodes."""
    r, g, b = _crop(_rgb(img), TREE_AREA)
    nodes = blobs(_node_blue(r, g, b), TREE_AREA[:2], min_w=100, min_h=12)
    if not nodes:
        return None, 0
    right = max(n[0] for n in nodes)
    column = sorted((n for n in nodes if right - n[0] < 80), key=lambda n: n[1])
    index = {"top": 0, "bottom": len(column) - 1}.get(position, len(column) // 2)
    return center(column[index]), len(column)


def find_research_confirm(img):
    """The green "Research" button in the research popup."""
    r, g, b = _crop(_rgb(img), POPUP_AREA)
    found = blobs(_green(r, g, b), POPUP_AREA[:2], min_w=120, min_h=35)
    if not found:
        return None
    return center(max(found, key=lambda bx: (bx[2] - bx[0]) * (bx[3] - bx[1])))


DURATION_RE = re.compile(r"(\d{1,2})[:.;,$](\d{2})(?:[:.;,$](\d{2}))?")
SLOT_SEP_RE = re.compile(r"[:.;,$/\\|?!Il]")


def _parse_duration(text):
    m = DURATION_RE.search(text.replace(" ", ""))
    if not m:
        return None
    a, b, c = int(m.group(1)), int(m.group(2)), m.group(3)
    if c is not None:
        return a * 3600 + b * 60 + int(c)
    return a * 60 + b


def _hms(h, m, s, minute_cap=59):
    if m > minute_cap or s > 59:
        return None
    return h * 3600 + m * 60 + s


def _parse_slot_time(text):
    """Bottom timers: always :ss. Minutes are m:ss or mm:ss. Hours only as hh:mm:ss."""
    cleaned = SLOT_SEP_RE.sub(":", (text or "").replace(" ", "").translate(ocr.DIGIT_FIXES))
    cleaned = re.sub(r"[^0-9:]", "", cleaned)
    cleaned = re.sub(r":+", ":", cleaned).strip(":")
    parts = [p for p in cleaned.split(":") if p]

    if len(parts) == 3 and len(parts[0]) >= 2 and len(parts[1]) == 2 and len(parts[2]) == 2:
        parsed = _hms(int(parts[0][-2:]), int(parts[1]), int(parts[2]))
        if parsed is not None:
            return parsed
    if len(parts) == 2 and 1 <= len(parts[0]) <= 2 and len(parts[1]) == 2:
        parsed = _hms(0, int(parts[0]), int(parts[1]), minute_cap=99)
        if parsed is not None:
            return parsed

    digits = re.sub(r"\D", "", cleaned)
    if len(digits) >= 6:
        parsed = _hms(int(digits[0:2]), int(digits[2:4]), int(digits[4:6]))
        if parsed is not None:
            return parsed
    if len(digits) == 5:
        parsed = _hms(0, int(digits[0:2]), int(digits[2:4]), minute_cap=99)
        if parsed is not None:
            return parsed
    if len(digits) == 4:
        parsed = _hms(0, int(digits[0:2]), int(digits[2:4]), minute_cap=99)
        if parsed is not None:
            return parsed
    if len(digits) == 3:
        parsed = _hms(0, int(digits[0]), int(digits[1:3]), minute_cap=99)
        if parsed is not None:
            return parsed
    return None


def read_research_duration(img):
    """Seconds from the green Real time on the confirm popup, or None."""
    try:
        lines = list(ocr.read_lines(img, POPUP_AREA))
    except Exception:
        return None
    real = None
    times = []
    prev_real = False
    for text, _ in lines:
        low = text.lower()
        parsed = _parse_duration(text)
        if parsed is not None:
            times.append(parsed)
            if "real" in low or prev_real:
                real = parsed
        prev_real = "real" in low
    if real:
        return real
    return times[-1] if times else None


def _gold_free(r, g, b):
    return (r > 180) & (g > 90) & (g < 210) & (b < 90) & (r - b > 80)


def _timer_mask(img, area):
    a = np.asarray(img.crop(area).convert("RGB"))
    r, g, b = a[..., 0], a[..., 1], a[..., 2]
    return (r > 180) & (g > 180) & (b > 140)


def _bright_digit_image(img, area):
    """Black digits on white: pale timer text, not the saturated green bar fill."""
    mask = _timer_mask(img, area)
    out = np.full(mask.shape + (3,), 255, np.uint8)
    out[mask] = (0, 0, 0)
    return Image.fromarray(out)


def _mask_components(mask):
    h, w = mask.shape
    seen = np.zeros_like(mask, dtype=bool)
    boxes = []
    for y in range(h):
        for x in range(w):
            if not mask[y, x] or seen[y, x]:
                continue
            stack = [(y, x)]
            seen[y, x] = True
            xs, ys = [x], [y]
            while stack:
                cy, cx = stack.pop()
                for ny, nx in ((cy + 1, cx), (cy - 1, cx), (cy, cx + 1), (cy, cx - 1)):
                    if 0 <= ny < h and 0 <= nx < w and mask[ny, nx] and not seen[ny, nx]:
                        seen[ny, nx] = True
                        stack.append((ny, nx))
                        xs.append(nx)
                        ys.append(ny)
            boxes.append((min(xs), min(ys), max(xs) + 1, max(ys) + 1, len(xs)))
    boxes.sort()
    return boxes


def _timer_digit_groups(img, area, mask=None):
    """Digit boxes grouped by colon, same mm / ss pairs used on both slots."""
    boxes = _mask_components(mask if mask is not None else _timer_mask(img, area))
    digits, colon_x = [], []
    for x0, y0, x1, y1, area_px in boxes:
        bw, bh = x1 - x0, y1 - y0
        if bh <= 5 and bw <= 5 and area_px >= 3:
            colon_x.append((x0 + x1) / 2)
        elif bh >= 10 and area_px >= 20:
            digits.append((x0, y0, x1, y1))
    if not digits:
        return []
    cx = []
    for c in sorted(colon_x):
        if not cx or c - cx[-1] > 6:
            cx.append(c)
    groups, i = [[]], 0
    for d in digits:
        mid = (d[0] + d[2]) / 2
        while i < len(cx) and mid > cx[i] + 2:
            groups.append([])
            i += 1
        groups[-1].append(d)
    return [g for g in groups if g]


def _ocr_digit_group(img, area, group):
    x0 = min(d[0] for d in group)
    y0 = min(d[1] for d in group)
    x1 = max(d[2] for d in group)
    y1 = max(d[3] for d in group)
    pad = 10
    crop = img.crop((area[0] + x0, area[1] + y0, area[0] + x1, area[1] + y1)).convert("RGB")
    canvas = Image.new("RGB", (crop.width + pad * 2, crop.height + pad * 2), (24, 48, 72))
    canvas.paste(crop, (pad, pad))
    for scale in (4, 3, 2):
        try:
            lines = ocr.read_lines(canvas, (0, 0, canvas.width, canvas.height), scale=scale)
        except Exception:
            continue
        for text, _ in lines:
            digits = re.sub(r"\D", "", text.translate(ocr.DIGIT_FIXES))
            if 1 <= len(digits) <= 2:
                return digits
            if len(digits) > 2:
                return digits[-2:]
    return None


def _duration_from_lines(lines):
    remain = None
    for text, _ in lines:
        if "speed" in text.lower():
            continue
        parsed = _parse_slot_time(text)
        if parsed is not None:
            remain = parsed
    return remain


def read_grouped_timer(img, area, mask=None):
    """(seconds, joined text, group count). OCR each colon group so Windows
    never sees hh:mm:ss as a date.
    """
    groups = []
    try:
        groups = _timer_digit_groups(img, area, mask=mask)
        if 2 <= len(groups) <= 3:
            parts = [_ocr_digit_group(img, area, g) for g in groups]
            if all(parts):
                if len(parts) == 3:
                    text = ":".join(p.zfill(2)[-2:] for p in parts)
                else:
                    text = f"{parts[0]}:{parts[1].zfill(2)[-2:]}"
                parsed = _parse_slot_time(text)
                if parsed is not None:
                    return parsed, text, len(groups)
    except Exception:
        pass
    return None, "", len(groups)


def _read_duration(img, area):
    """Read mm:ss or hh:mm:ss as digit groups. Never send a 3-part date string to OCR."""
    remain, _, groups_n = read_grouped_timer(img, area)
    if remain is not None:
        return remain
    groups = [None] * groups_n if groups_n else None
    try:
        remain = _duration_from_lines(ocr.read_lines(img, area))
    except Exception:
        remain = None
    if remain is not None and (not groups or len(groups) != 2 or remain < 3600):
        return remain
    try:
        bright = _bright_digit_image(img, area)
        extra = list(ocr.read_lines(bright, (0, 0, bright.width, bright.height), scale=4))
        remain = _duration_from_lines(extra)
        if remain is not None and (not groups or len(groups) != 2 or remain < 3600):
            return remain
    except Exception:
        pass
    return None


def _read_one_slot(img, name_area, time_area):
    """(name, remaining_seconds) from one bottom research card, or None if empty/locked.

    The time box is required; a missing name is fine.
    """
    remain = _read_duration(img, time_area)
    if remain is None:
        return None
    try:
        lines = list(ocr.read_lines(img, name_area))
    except Exception:
        lines = []
    blob = " ".join(text.lower() for text, _ in lines)
    if "unlock" in blob:
        return None
    skip_exact = {
        "unlock", "speed", "speed up", "select", "claim", "free",
        "meteorite", "firestone", "tree",
    }
    skip_prefix = ("unlock", "select a", "speed")
    names = []
    for text, _ in lines:
        low = text.lower().strip()
        if _parse_duration(text) is not None:
            continue
        if low in skip_exact or any(low.startswith(bit) for bit in skip_prefix):
            continue
        cleaned = text.strip().lstrip("•·●▪■*-– ").strip()
        if sum(ch.isalpha() for ch in cleaned) < 4 or len(cleaned) > 36:
            continue
        names.append(cleaned)
    name = max(names, key=len) if names else None
    return (name or "research", remain)


def read_slot_timers(img):
    """Left then right bottom cards. Each entry is (name, remaining_seconds) or None."""
    x0, y0, x1, y1 = SLOT_TIMER_AREA
    mid = SLOT_SPLIT_X
    return [
        _read_one_slot(img, (x0, y0, mid, y1), SLOT1_TIME_AREA),
        _read_one_slot(img, (mid, y0, x1, y1), SLOT2_TIME_AREA),
    ]


def second_slot_open(img):
    """True when the second research slot is unlocked (not the Unlock card)."""
    x0, y0, x1, y1 = SLOT_TIMER_AREA
    try:
        blob = " ".join(
            text.lower() for text, _ in ocr.read_lines(img, (SLOT_SPLIT_X, y0, x1, y1)))
    except Exception:
        return False
    return "unlock" not in blob


def find_accel_free(img):
    """Yellow/orange Free on a research slot. Requires the word Free."""
    try:
        for text, box in ocr.read_lines(img, CLAIM_AREA):
            name = text.lower().strip()
            if "free" not in name or len(name) > 10:
                continue
            x0, y0, x1, y1 = (int(v) for v in box)
            area = (max(0, x0 - 8), max(0, y0 - 8), min(img.width, x1 + 8), min(img.height, y1 + 8))
            a = np.asarray(img.crop(area).convert("RGB"), dtype=np.int16)
            if float(_gold_free(a[..., 0], a[..., 1], a[..., 2]).mean()) > 0.08:
                return center(box)
    except Exception:
        pass
    return None


# Levels are always "<digits>/<digits>"; OCR often misreads the italic slash or a digit.
SLASH_LIKE = "/\\|lIi!17"
CHAR_FIXES = str.maketrans({"O": "0", "o": "0", "D": "0", "Q": "0", "U": "0", "S": "5", "s": "5",
                            "B": "8", "Z": "2", "z": "2", "A": "4", "b": "6", "G": "6", "T": "7"})
AS_DIGIT = {"l": "1", "I": "1", "i": "1", "|": "1", "!": "1", "\\": "1"}
LEVEL_LETTERS = set("lIiOoDQUSsBZzAbGT")
FILL_WEIGHT = 15            # how strongly the yellow bar length must agree with level/max
MAX_FILL_MISMATCH = 0.12    # beyond this the bar wins over the text
DEFAULT_MAX_LEVEL = 30
NOT_NODE_NAMES = {"tree i", "tree ii", "tree iii", "claim"}
RAINING_GOLD = "raining gold"
NAMED_RESEARCHES = {
    "raining_gold": "raining gold",
    "medal_of_honor": "medal of honor",
    "firestone_finder": "firestone finder",
    "trainer_skills": "train",
    "critical_loot_bonus": "critical loot bonus",
    "critical_loot_chance": "critical loot chance",
    "skip": "skip",
    "expeditioner": "expeditioner",
    "attribute_damage": "attribute damage",
}


@dataclass
class Node:
    name: str
    level: int | None
    max_level: int | None
    state: str          # "available", "locked", "active" or "unknown"
    center: tuple
    guessed: bool = False
    readings: tuple = ()
    fill: float | None = None   # yellow share of the level bar, None when no bar was seen

    def describe(self, show_readings=False):
        if self.level is not None:
            level = f"{self.level}/{self.max_level}"
            if self.guessed:
                level += "?"
            if self.level >= self.max_level:
                level += " (maxed)"
        else:
            level = "locked"
        extra = "" if self.state in ("available", "locked") else f", {self.state}"
        reads = ""
        if show_readings and self.readings:
            reads = "  [read: " + " | ".join(repr(t) for t in self.readings) + "]"
        return f"{self.name}: {level}{extra}{reads}"


def _looks_like_level(text):
    letters = [ch for ch in text if ch.isalpha() and ch not in LEVEL_LETTERS]
    return any(ch.isdigit() for ch in text) and len(letters) <= 1


def _level_guesses(text):
    """Every (level, max, bonus) reading of an OCR string; bonus rates the separator."""
    s = "".join(ch for ch in text.translate(CHAR_FIXES) if ch.isdigit() or ch in SLASH_LIKE)

    def digits(part):
        return "".join(AS_DIGIT.get(ch, ch) for ch in part if ch != "/")

    raw = []
    for i, ch in enumerate(s):
        if ch in SLASH_LIKE:
            bonus = 3 if ch == "/" else 1 if ch in "17" else 2
            raw.append((digits(s[:i]), digits(s[i + 1:]), bonus))
    plain = digits(s)
    for i in range(1, len(plain)):
        raw.append((plain[:i], plain[i:], 0))
    return [(int(a), int(b), bonus) for a, b, bonus in raw if a and b]


def _text_best(text, fill):
    """Best (score, level, max, has_slash) reading of one OCR string, or None."""
    best = None
    for level, max_level, bonus in _level_guesses(text):
        if max_level == 0 or level > max_level or max_level > 1000:
            continue
        score = bonus + (2 if max_level % 10 == 0 else 0)
        if fill is not None:
            score -= FILL_WEIGHT * abs(level / max_level - fill)
        if best is None or score > best[0]:
            best = (score, level, max_level, bonus == 3)
    return best


def _vote_level(texts, fill):
    """Let every OCR reading vote; return (level, max, confident) or None."""
    tallies = {}
    for text in texts:
        best = _text_best(text, fill)
        if best is None:
            continue
        score, level, max_level, has_slash = best
        entry = tallies.setdefault((level, max_level), [0.0, False])
        entry[0] += score + 2
        entry[1] = entry[1] or has_slash
    if not tallies:
        return None
    ranked = sorted(tallies.items(), key=lambda kv: kv[1][0], reverse=True)
    (level, max_level), (total, has_slash) = ranked[0]
    runner_up = ranked[1][1][0] if len(ranked) > 1 else 0.0
    return level, max_level, has_slash and total >= 1.5 * runner_up


def _bar_fill(channels, box):
    """Fraction of the level bar under a node name that is yellow, or None."""
    cx = (box[0] + box[2]) // 2
    area = (max(0, cx - 110), box[3] + 4, cx + 110, box[3] + 42)
    r, g, b = _crop(channels, area)
    yellow = (r > 200) & (g > 150) & (b < 90)
    columns = int((yellow.sum(axis=0) >= 3).sum())
    return min(1.0, columns / BAR_WIDTH) if columns else None


def _node_state(channels, box):
    x0, y0, x1, y1 = box
    area = (max(0, x0 - 12), max(0, y0 - 4), x1 + 12, y1 + 4)
    r, g, b = _crop(channels, area)
    scores = {
        "available": _node_blue(r, g, b).mean(),
        "active": _node_yellow(r, g, b).mean(),
        "locked": _node_grey(r, g, b).mean(),
    }
    state, score = max(scores.items(), key=lambda kv: kv[1])
    return state if score > 0.08 else "unknown"


def _keep_central_text(white, max_gap=5):
    """Keep the run of white columns around the strip centre (the level text), drop the rest."""
    cols = white.any(axis=0)
    mid = len(cols) // 2
    hits = np.nonzero(cols)[0]
    if hits.size == 0:
        return white
    start = int(hits[np.argmin(np.abs(hits - mid))])
    left = right = start
    gap = 0
    for x in range(start - 1, -1, -1):
        gap = 0 if cols[x] else gap + 1
        if gap > max_gap:
            break
        if cols[x]:
            left = x
    gap = 0
    for x in range(start + 1, len(cols)):
        gap = 0 if cols[x] else gap + 1
        if gap > max_gap:
            break
        if cols[x]:
            right = x
    kept = np.zeros_like(white)
    kept[:, left:right + 1] = white[:, left:right + 1]
    return kept


def _read_strip_texts(img, box):
    """OCR only the bar under a node name: once with just the white text kept, once as is."""
    cx = (box[0] + box[2]) // 2
    area = (max(0, cx - 90), box[3] + 4, min(img.width, cx + 90), min(img.height, box[3] + 42))
    strip = img.crop(area).convert("RGB")
    a = np.asarray(strip, dtype=np.int16)
    white = _keep_central_text(a.min(axis=2) > 190)
    clean = Image.fromarray(np.where(white[..., None], 0, 255).astype(np.uint8).repeat(3, axis=2))
    texts = []
    for candidate in (clean, strip):
        texts += [text for text, _ in ocr.read_lines(candidate, (0, 0, candidate.width, candidate.height))]
    return texts


def read_nodes(img):
    """Read every research node in the visible tree: name, level and state."""
    channels = _rgb(img)
    lines = ocr.read_lines(img, TREE_AREA)
    levels, names = [], []
    for text, box in lines:
        if "ocked" in text.lower() or _looks_like_level(text):
            levels.append((text, box))
        elif sum(ch.isalpha() for ch in text) >= 3 and text.strip().lower() not in NOT_NODE_NAMES:
            names.append((text.strip(), box))

    nodes, pending = [], []
    for name, box in names:
        name_cx = (box[0] + box[2]) / 2
        below = sorted(
            ((text, lb) for text, lb in levels
             if 5 <= lb[1] - box[3] <= 45 and abs((lb[0] + lb[2]) / 2 - name_cx) < 110),
            key=lambda item: item[1][1])
        node = Node(name, None, None, _node_state(channels, box),
                    ((box[0] + box[2]) // 2, (box[1] + box[3]) // 2))
        if below and "ocked" in below[0][0].lower():
            node.state = "locked"
        if node.state != "locked":
            # A yellow (active) node's gold glow looks like bar fill, so only trust blue bars.
            fill = _bar_fill(channels, box) if node.state == "available" else None
            node.fill = fill
            texts = [text for text, _ in below[:1]] + _read_strip_texts(img, box)
            node.readings = tuple(texts)
            level = _vote_level(texts, fill)
            if level:
                node.level, node.max_level, node.guessed = level[0], level[1], not level[2]
                if fill is not None and abs(node.level / node.max_level - fill) > MAX_FILL_MISMATCH:
                    node.level = round(fill * node.max_level)
                    node.guessed = True
            else:
                pending.append((node, fill))
        nodes.append(node)

    # Nothing readable at all: estimate from the bar using the tree's usual max level.
    maxes = [n.max_level for n in nodes if n.max_level and not n.guessed]
    usual_max = max(set(maxes), key=maxes.count) if maxes else DEFAULT_MAX_LEVEL
    for node, fill in pending:
        node.max_level = usual_max
        node.level = round((fill or 0) * usual_max)
        node.guessed = True

    nodes.sort(key=lambda n: (n.center[0] // 80, n.center[1]))
    return nodes


def wanted_name(key, custom=None):
    """OCR search string for a named or user-added research, or None."""
    if isinstance(key, str) and key.endswith("#2"):
        key = key[:-2]
    name = NAMED_RESEARCHES.get(key)
    if name:
        return name
    if custom:
        name = custom.get(key)
        if isinstance(name, str) and name.strip():
            return name.lower().strip()
    return None


def _norm_name(text):
    return " ".join((text or "").lower().split())


def name_score(name, wanted):
    """0..1 how well an OCR node name matches a research we are looking for."""
    name = _norm_name(name)
    wanted = _norm_name(wanted)
    if not name or not wanted:
        return 0.0
    if name == wanted:
        return 1.0
    if wanted in name:
        # "Firestone" inside "Firestone Finder" is a full hit; length then prefers the node.
        return 1.0
    # Short fragments like "damage" or "age" sit inside many titles; do not treat
    # them as a full match or a later research on-screen wins the list.
    if len(name) >= 6 and len(name) >= 0.7 * len(wanted) and name in wanted:
        return 1.0
    wt, nt = wanted.split(), name.split()
    matched = 0.0
    for w in wt:
        token_best = max((SequenceMatcher(None, w, n).ratio() for n in nt), default=0.0)
        if any(n.startswith(w) or (len(n) >= 4 and w.startswith(n)) for n in nt):
            token_best = max(token_best, 0.9)
        if w in name:
            token_best = max(token_best, 0.75)
        # 0.8 keeps one-letter OCR slips ("Enerqy") but rejects other words ("Enemy" is 0.73).
        if token_best >= 0.8:
            matched += token_best
    token_score = matched / len(wt) if wt else 0.0
    return max(token_score, SequenceMatcher(None, name, wanted).ratio())


def find_nodes(nodes, wanted, min_score=0.8):
    """Matching nodes, best name first."""
    wanted = _norm_name(wanted)
    scored = []
    for node in nodes:
        score = name_score(node.name, wanted)
        if score >= min_score:
            scored.append((score, len(_norm_name(node.name)), node))
    scored.sort(key=lambda item: (-item[0], -item[1]))
    return [node for _, _, node in scored]


def find_node(nodes, wanted):
    """Node whose name best matches wanted (OCR names can be slightly off), or None."""
    found = find_nodes(nodes, wanted)
    return found[0] if found else None


def node_in_order(node, order, custom=None):
    """True if this visible node is one of the named researches in the priority list."""
    for key in order:
        wanted = wanted_name(key, custom)
        if wanted and find_node([node], wanted) is not None:
            return True
    return False


def pick_rightmost_lowest(nodes, exclude=()):
    """Lowest-level available node within the right-most column of available nodes."""
    candidates = [n for n in nodes if n.state == "available" and n.level is not None
                  and n.level < n.max_level]
    if not candidates:
        return None
    right = max(n.center[0] for n in candidates)
    column = [n for n in candidates if right - n.center[0] < 80]
    return pick_lowest_level(column, exclude)


def pick_lowest_level(nodes, exclude=()):
    """Available node with the lowest level (ties: right-most), skipping maxed ones.

    exclude: click points already tried; nodes near them are skipped.
    """
    def excluded(node):
        return any(abs(node.center[0] - x) < 60 and abs(node.center[1] - y) < 40 for x, y in exclude)

    candidates = [n for n in nodes
                  if n.state == "available" and n.level is not None and n.level < n.max_level
                  and not excluded(n)]
    if not candidates:
        return None
    # No level text and no bar at all comes out as a made-up 0; use those only as a last resort.
    # Bar-corrected levels (guessed, but with a fill) are real readings and compete normally.
    known = [n for n in candidates if not (n.guessed and n.fill is None)]
    return min(known or candidates, key=lambda n: (n.level, -n.center[0]))


def find_popup_close(img):
    r, g, b = _crop(_rgb(img), POPUP_AREA)
    found = blobs(_orange(r, g, b), POPUP_AREA[:2], min_w=20, min_h=20)
    return center(found[0]) if found else None
