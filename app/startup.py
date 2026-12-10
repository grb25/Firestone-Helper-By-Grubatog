"""Login startup battle-icons. Beer is the gate; the rest are claimed in order."""

import notify
from research import _crop, _rgb, blobs, center

# Orange circular X on a centered dialog (Save and Exit). Client pixels at 1280x800.
DIALOG_CLOSE_AREA = (960, 140, 1160, 340)

STEPS = (
    ("startup_beer", "Beer startup"),
    ("startup_swords", "startup swords"),
    ("startup_crystal", "startup crystal"),
    ("startup_guardian", "startup guardian"),
    ("startup_meteorite", "startup meteorite"),
    ("startup_alchemy", "startup alchemy"),
    ("scarab_chest", "Scarab Chest"),
    ("startup_moon", "startup moon"),
    ("startup_pharaoh", "startup pharaoh coin"),
)


def _orange(r, g, b):
    """Red-orange rim of the circular close button, not gold coins or armor."""
    return (r > 220) & (g > 40) & (g < 150) & (b < 80) & (r - g > 80)


def _white_x(r, g, b):
    return (r > 210) & (g > 190) & (b > 150)


def find_icon(img, name):
    """Click point of templates/<name>.png in the left battle-icon column."""
    return notify.find_template(img, name, min_score=0.80, against_others=False)


def find_dialog_close(img):
    """Click point of the red circular X on a popup, or None when it is not showing."""
    channels = _rgb(img)
    r, g, b = _crop(channels, DIALOG_CLOSE_AREA)
    found = blobs(_orange(r, g, b), DIALOG_CLOSE_AREA[:2], min_w=20, min_h=20)
    found = [bx for bx in found if bx[2] - bx[0] <= 90 and bx[3] - bx[1] <= 90]
    if not found:
        return None
    box = max(found, key=lambda bx: (bx[2] - bx[0]) * (bx[3] - bx[1]))
    x0, y0, x1, y1 = box
    wr, wg, wb = channels
    if int(_white_x(wr[y0:y1, x0:x1], wg[y0:y1, x0:x1], wb[y0:y1, x0:x1]).sum()) < 30:
        return None
    return center(box)
