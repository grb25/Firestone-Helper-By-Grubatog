"""Detection for the Upgrades panel. Coordinates are client pixels at 1280x800."""

import numpy as np

import notify
import ocr

GAME_SIZE = (1280, 800)

# Area searched for the stack of "Upgrade: xN" buttons (panel open / brown).
SEARCH_X0, SEARCH_X1 = 1000, 1280
SEARCH_Y0, SEARCH_Y1 = 100, 780
# Buy greens only in this strip (far-right xN of the upgrade buttons).
GREEN_AREA = (1240, 146, 1258, 682)
MIN_GREEN_PER_ROW = 8

# Upgrades button (purple arrows) in the bottom bar; hidden while the panel is open.
# Tight box is 26px tall, same as the template — expand so a 1px shift still matches.
OPEN_BUTTON_AREA = (910, 700, 990, 760)
OPEN_BUTTON_TIGHT = (935, 720, 963, 746)
# Wider bottom-bar search used when sending U does not open the panel.
HARD_SEARCH_AREA = (800, 680, 1111, 787)
MILESTONE_AREA = (970, 705, 1133, 735)   # "Next milestone" on the x1 button

MIN_FILL_PER_ROW = 60    # buttons are ~160-175 px wide; text and coins break up the fill
MAX_ROW_GAP = 8
MIN_BUTTON_HEIGHT = 30   # real buttons are ~64 px tall
MIN_BUTTONS_FOR_PANEL = 2
SLOT1_Y_TOL = 36  # half of a ~64px button; slot 1 vs 2 must not mix

# Unaffordable buttons: dark top half and lighter bottom half.
BROWN_FILLS = [((80, 67, 52), 12), ((156, 131, 99), 10)]


def _channels(img, area):
    x0, y0, x1, y1 = area
    a = np.asarray(img.convert("RGB"), dtype=np.int16)[y0:y1, x0:x1]
    return a[..., 0], a[..., 1], a[..., 2]


def _is_green(r, g, b):
    return (g > 90) & (g - r > 45) & (g - b > 45)


def _is_brown(r, g, b):
    mask = np.zeros(r.shape, dtype=bool)
    for (tr, tg, tb), tol in BROWN_FILLS:
        mask |= (np.abs(r - tr) <= tol) & (np.abs(g - tg) <= tol) & (np.abs(b - tb) <= tol)
    return mask


def _is_purple(r, g, b):
    return (r > 150) & (b > 150) & (g < 140) & (r - g > 60)


def find_buttons(img):
    """Return [(x, y, is_green)] click points of every upgrade button, top first."""
    r, g, b = _channels(img, (SEARCH_X0, SEARCH_Y0, SEARCH_X1, SEARCH_Y1))
    green = _is_green(r, g, b)
    fill = green | _is_brown(r, g, b)
    green_count = green.sum(axis=1)
    fill_count = fill.sum(axis=1)

    rows = []
    for i in np.nonzero(fill_count >= MIN_FILL_PER_ROW)[0]:
        xs = np.nonzero(fill[i])[0]
        is_green = green_count[i] * 2 > fill_count[i]
        rows.append((int(i) + SEARCH_Y0, bool(is_green),
                     int(xs[0]) + SEARCH_X0, int(xs[-1]) + SEARCH_X0))

    buttons = []
    band = []
    for row in rows + [None]:
        if band and (row is None or row[0] - band[-1][0] > MAX_ROW_GAP):
            if band[-1][0] - band[0][0] + 1 >= MIN_BUTTON_HEIGHT:
                y = (band[0][0] + band[-1][0]) // 2
                lefts = sorted(r[2] for r in band)
                rights = sorted(r[3] for r in band)
                x = (lefts[len(lefts) // 2] + rights[len(rights) // 2]) // 2
                is_green = sum(r[1] for r in band) * 2 > len(band)
                buttons.append((x, y, is_green))
            band = []
        if row is not None:
            band.append(row)
    return buttons


def panel_open(buttons):
    return len(buttons) >= MIN_BUTTONS_FOR_PANEL


def green_buttons(buttons):
    return [(x, y) for x, y, is_green in buttons if is_green]


def upgrade_slots(img):
    """One click point per upgrade row, top first. Typically 7."""
    slots = []
    for x, y, _is_green in find_buttons(img):
        if slots and abs(y - slots[-1][1]) <= SLOT1_Y_TOL:
            continue
        slots.append((x, y))
    return slots


def pick_green_click(img, greens=None):
    """Click slot 1 only when that slot is green; otherwise the bottom-most green."""
    if greens is None:
        greens = find_green_upgrades(img)
    if not greens:
        return None
    slots = find_buttons(img)
    if slots and slots[0][2]:
        slot1_y = slots[0][1]
        for x, y in greens:
            if abs(y - slot1_y) <= SLOT1_Y_TOL:
                return (x, y)
        return (slots[0][0], slots[0][1])
    return greens[-1]


def find_green_upgrades(img):
    """Click points of green upgrade fills inside GREEN_AREA, top first."""
    x0, y0, x1, y1 = GREEN_AREA
    r, g, b = _channels(img, GREEN_AREA)
    green = _is_green(r, g, b)
    count = green.sum(axis=1)
    rows = []
    for i in np.nonzero(count >= MIN_GREEN_PER_ROW)[0]:
        xs = np.nonzero(green[i])[0]
        rows.append((int(i) + y0, int(xs[0]) + x0, int(xs[-1]) + x0))
    buttons = []
    band = []
    for row in rows + [None]:
        if band and (row is None or row[0] - band[-1][0] > MAX_ROW_GAP):
            if band[-1][0] - band[0][0] + 1 >= MIN_BUTTON_HEIGHT:
                y = (band[0][0] + band[-1][0]) // 2
                lefts = sorted(r[1] for r in band)
                rights = sorted(r[2] for r in band)
                x = (lefts[len(lefts) // 2] + rights[len(rights) // 2]) // 2
                buttons.append((x, y))
            band = []
        if row is not None:
            band.append(row)
    return buttons


def find_open_button(img, area=None):
    """Center of the upgrades-button picture inside area, or None."""
    if img is None or isinstance(img, str):
        return None
    return notify.find_in_area(
        img, "upgrades_arrow", area or HARD_SEARCH_AREA,
        min_score=0.38, scales=(0.7, 0.8, 0.9, 1.0, 1.1, 1.2), step=1,
    )


def open_button_visible(img):
    """True when the purple upgrade button is visible on the battle HUD."""
    if find_open_button(img, OPEN_BUTTON_AREA) is not None:
        return True
    r, g, b = _channels(img, OPEN_BUTTON_TIGHT)
    return float(_is_purple(r, g, b).mean()) > 0.10


def x1_label(img):
    """Lowercase text on the upgrade-amount button, or ""."""
    if img is None or isinstance(img, str):
        return ""
    try:
        return " ".join(text.lower() for text, _ in ocr.read_lines(img, MILESTONE_AREA))
    except Exception:
        return ""


def is_next_milestone(img):
    """True when the x1 slot reads Next milestone."""
    return "milestone" in x1_label(img)


def is_upgrade_max(img):
    """True when the x1 slot reads Upgrade max."""
    blob = x1_label(img)
    return "max" in blob and "milestone" not in blob
