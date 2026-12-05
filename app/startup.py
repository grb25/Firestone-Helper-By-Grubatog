"""Login startup battle-icons. Beer is the gate; the rest are claimed in order."""

import notify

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


def find_icon(img, name):
    """Click point of templates/<name>.png in the left battle-icon column."""
    return notify.find_template(img, name, min_score=0.80, against_others=False)
