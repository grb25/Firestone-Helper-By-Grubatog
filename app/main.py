"""Firestone Helper - small always-on-top helper for the Firestone idle game."""

import colorsys
import ctypes
import io
import json
import os
import queue
import re
import struct
import sys
import threading
import time
import tkinter as tk
from ctypes import wintypes
from datetime import datetime, timedelta
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont, ImageGrab, ImageTk

import alchemy
import awaken
import blessing
import capture
import chaos_rift
import chaos_rift_market
import dailies
import engineer
import expedition
import guardian
import mapping
import notify
import oracle
import oracle_gift
import pickaxe
import pirates_price
import quest_log
import scarab_chest
import startup
import swords
import tank
import tome
import ocr
import research
import temple
import upgrades

APP_NAME = "Firestone Helper"
INTRO_TITLE = "Grubatogs Firestone Helper v1.07"
INTRO_TAGLINE = "The way idle games are meant to be played"
INTRO_MS = 5000
HERE = notify.HERE


def _dist_edition():
    """True only in the DIST exe, which bundles this marker. Dev and the normal exe do not."""
    return (HERE / "dist_edition.txt").is_file()


def _settings_file():
    """Dev: repo root, beside templates. Frozen EXE: %AppData%. DIST uses its own folder."""
    if getattr(sys, "frozen", False):
        root = Path(os.environ.get("APPDATA") or (Path.home() / "AppData" / "Roaming"))
        folder = root / ("FirestoneHelperDIST" if _dist_edition() else "FirestoneHelper")
        folder.mkdir(parents=True, exist_ok=True)
        return folder / "settings.json"
    return HERE / "settings.json"

POLL_SECONDS = 0.3
AFTER_CLICK_SECONDS = 0.6
NEXT_MILESTONE_CLICK_WAIT = 0.8  # before each x1 click while seeking Next milestone
INTELLIGENT_UPGRADE_SECONDS = 5.0  # buying greens this long in one go, then Upgrade max once
REPEAT_CLICK_SECONDS = 0.03
USER_MOUSE_PAUSE_SECONDS = 1.0
GRABBED_MOUSE_PAUSE_SECONDS = 3.0
OPEN_RETRY_SECONDS = 5.0
UPGRADE_HARD_FAIL_PAUSE = 120.0  # hard search 3 found no greens: skip buying
ICON_SCAN_SECONDS = 15.0     # fallback / level check, not the p1/p2 hunts
ICON_SCAN_P1_SECONDS = 5.0
ICON_SCAN_P2_SECONDS = 45.0
TANK_SKIP_NO_CLAIM_SECONDS = 1 * 60 * 60  # skip hunting tank when Claim was missing
PIRATE_PRICE_SKIP_SECONDS = 1 * 60 * 60      # no green Claim: ignore the icon
EMPOWER_SCAN_SECONDS = 60.0  # temple crystal
UPGRADE_IDLE_SECONDS = 15.5  # after a scan with no green upgrades
IDLE_SECONDS = 2.0           # screenshot cadence when nothing is due
BAD_ICON_SECONDS = 20.0      # skip an icon that just opened the wrong screen
MAX_MISSION_ATTEMPTS = 3
STEP_WAIT_SECONDS = 2.4
CLOSE_WAIT_SECONDS = 0.2     # after a red X click when the step has no other wait
STEP_CLICK_TIMEOUT = 10.0
MAX_LOG_LINES = 300
ADJUST_PIXELS = 20
ADJUST_HOLD_SECONDS = 0.3
SIZE_SLOP = 2                   # client size may be 1–2 px off after DPI rounding
BOUNCE_SIZE = (1820, 900)       # kick the game off a stuck size, then retry 1280x800

ALL_TOGGLES_KEY = 5
ALL_TOGGLES_NAME = "ON"
ALL_KEY = 9
ALL_NAME = "OFF"
MOD_NOREPEAT = 0x4000
WM_HOTKEY = 0x0312
WM_QUIT = 0x0012
VK_F = {f"F{i}": 0x6F + i for i in range(1, 13)}
F_KEY_NAMES = tuple(VK_F)
HOTKEY_VK = {
    **VK_F,
    **{f"F{i}": 0x6F + i for i in range(13, 25)},
    **{chr(c): c for c in range(ord("A"), ord("Z") + 1)},
    **{str(d): 0x30 + d for d in range(10)},
    "space": 0x20, "Space": 0x20,
    "Tab": 0x09,
    "Return": 0x0D, "KP_Enter": 0x0D,
    "BackSpace": 0x08,
    "Pause": 0x13, "Break": 0x13,
    "Caps_Lock": 0x14,
    "Scroll_Lock": 0x91,
    "Num_Lock": 0x90,
    "Print": 0x2C, "Sys_Req": 0x2C,
    "Insert": 0x2D,
    "Delete": 0x2E,
    "Home": 0x24,
    "End": 0x23,
    "Prior": 0x21, "Next": 0x22,
    "Left": 0x25, "Up": 0x26, "Right": 0x27, "Down": 0x28,
    "Shift_L": 0xA0, "Shift_R": 0xA1,
    "Control_L": 0xA2, "Control_R": 0xA3,
    "Alt_L": 0xA4, "Alt_R": 0xA5,
    "Super_L": 0x5B, "Super_R": 0x5C, "Win_L": 0x5B, "Win_R": 0x5C,
    "Apps": 0x5D, "Menu": 0x5D,
    **{f"KP_{d}": 0x60 + d for d in range(10)},
    "KP_Multiply": 0x6A, "KP_Add": 0x6B, "KP_Subtract": 0x6D,
    "KP_Decimal": 0x6E, "KP_Divide": 0x6F,
    "plus": 0xBB, "equal": 0xBB, "minus": 0xBD,
    "comma": 0xBC, "period": 0xBE, "slash": 0xBF, "backslash": 0xDC,
    "semicolon": 0xBA, "apostrophe": 0xDE, "grave": 0xC0,
    "bracketleft": 0xDB, "bracketright": 0xDD,
}
HOTKEY_DISPLAY = {
    "space": "Space", "Return": "Enter", "KP_Enter": "Enter",
    "BackSpace": "Back", "Prior": "PageUp", "Next": "PageDown",
    "Control_L": "LCtrl", "Control_R": "RCtrl",
    "Shift_L": "LShift", "Shift_R": "RShift",
    "Alt_L": "LAlt", "Alt_R": "RAlt",
    "Super_L": "Win", "Super_R": "Win", "Win_L": "Win", "Win_R": "Win",
    "Caps_Lock": "Caps", "Num_Lock": "NumLk", "Scroll_Lock": "ScrLk",
    "bracketleft": "[", "bracketright": "]", "backslash": "\\",
    "semicolon": ";", "apostrophe": "'", "grave": "`",
    "comma": ",", "period": ".", "slash": "/", "minus": "-",
    "plus": "+", "equal": "=",
    **{f"KP_{d}": f"Num{d}" for d in range(10)},
    "KP_Multiply": "Num*", "KP_Add": "Num+", "KP_Subtract": "Num-",
    "KP_Decimal": "Num.", "KP_Divide": "Num/",
}
for _sym, _label in list(HOTKEY_DISPLAY.items()):
    if _label not in HOTKEY_VK and _sym in HOTKEY_VK:
        HOTKEY_VK[_label] = HOTKEY_VK[_sym]


def _hotkey_vk(name):
    """Windows virtual-key code for a stored hotkey name, or None."""
    if not isinstance(name, str) or not name.strip():
        return None
    raw = name.strip()
    if len(raw) == 1:
        ch = raw.upper()
        if "A" <= ch <= "Z" or "0" <= ch <= "9":
            return ord(ch)
    return HOTKEY_VK.get(raw) or HOTKEY_VK.get(raw.upper()) or HOTKEY_VK.get(raw.lower())


def _hotkey_from_event(event):
    """Canonical (name, vk) for a key press. Escape is not a bindable hotkey."""
    sym = event.keysym or ""
    if sym in ("Escape", "??"):
        return None, None
    if len(sym) == 1 and (sym.isalpha() or sym.isdigit()):
        name = sym.upper()
        return name, ord(name)
    vk = _hotkey_vk(sym)
    if vk is None:
        code = int(getattr(event, "keycode", 0) or 0)
        if 0x08 <= code <= 0xFE and code not in (0x1B,):
            vk = code
    if vk is None:
        return None, None
    name = HOTKEY_DISPLAY.get(sym, sym if len(sym) != 1 else sym.upper())
    return name, vk


TOGGLE_DEFS = [
    (8, "Automatic Play"),
    (13, "Dailies"),
    (7, "Guardian"),
    (6, "Expedition"),
    (3, "Engineer"),
    (10, "Tank"),
    (11, "Awaken"),
    (12, "Pickaxe"),
    (14, "Quest log"),
    (17, "Blessing"),
    (20, "Chaos Rift"),
    (16, "Chaos Rift Market"),
    (18, "Tome"),
    (21, "Alchemy"),
    (25, "Oracle"),
    (26, "Pirate's Price"),
    (1, "Buy upgrades"),
    (4, "Map"),
    (2, "Research"),
]
AUTOPLAY_KEY = 8
MAP_KEY = 4
UPGRADES_KEY = 1
RESEARCH_KEY = 2
ENGINEER_KEY = 3
TANK_KEY = 10
AWAKEN_KEY = 11
PICKAXE_KEY = 12
QUEST_LOG_KEY = 14
SWORDS_KEY = 15
BLESSING_KEY = 17
CHAOS_RIFT_KEY = 20
CHAOS_RIFT_MARKET_KEY = 16
TOME_KEY = 18
ALCHEMY_KEY = 21
ORACLE_GIFT_KEY = 24
ORACLE_KEY = 25
PIRATE_PRICE_KEY = 26
DAILIES_KEY = 13
GUARDIAN_KEY = 7
BATTLE_ICON_KEYS = (2, 4, 6, 7, ENGINEER_KEY, TANK_KEY, AWAKEN_KEY, PICKAXE_KEY, QUEST_LOG_KEY, BLESSING_KEY, CHAOS_RIFT_KEY, CHAOS_RIFT_MARKET_KEY, TOME_KEY, ALCHEMY_KEY, ORACLE_KEY, PIRATE_PRICE_KEY)
BATTLE_ICON_FOLDER_KEYS = (DAILIES_KEY, GUARDIAN_KEY, 6, ENGINEER_KEY, TANK_KEY, AWAKEN_KEY, PICKAXE_KEY, QUEST_LOG_KEY, BLESSING_KEY, CHAOS_RIFT_KEY, CHAOS_RIFT_MARKET_KEY, TOME_KEY, ALCHEMY_KEY, ORACLE_KEY, PIRATE_PRICE_KEY)
BATTLE_ICON_PRIORITY_KEYS = (
    2, 4, 6, 7, ENGINEER_KEY, TANK_KEY, AWAKEN_KEY, PICKAXE_KEY, QUEST_LOG_KEY,
    BLESSING_KEY, CHAOS_RIFT_KEY, CHAOS_RIFT_MARKET_KEY, TOME_KEY,
    ALCHEMY_KEY, ORACLE_KEY, PIRATE_PRICE_KEY,
)
BATTLE_ICON_KIND_BY_KEY = {
    2: "research",
    4: "map",
    6: "expedition",
    7: "guardian",
    ENGINEER_KEY: "engineer",
    TANK_KEY: "tank",
    AWAKEN_KEY: "awaken",
    PICKAXE_KEY: "pickaxe",
    QUEST_LOG_KEY: "quest_log",
    BLESSING_KEY: "blessing",
    CHAOS_RIFT_KEY: "chaos_rift",
    CHAOS_RIFT_MARKET_KEY: "chaos_rift_market",
    TOME_KEY: "tome",
    ALCHEMY_KEY: "alchemy",
    ORACLE_KEY: "oracle",
    PIRATE_PRICE_KEY: "pirates_price",
}
ICON_PRIORITY_BALANCED_TIER2 = frozenset((
    "expedition", "awaken", "pickaxe", "quest_log", "blessing",
    "chaos_rift", "chaos_rift_market", "tome",
    "pirates_price",
))
DAILIES_CONTENTS = (
    "Swords", "Calendar", "Daily gift", "Oracle gift", "Scarab Free Token", "Scarab",
    "Scarab Chest", "Beer", "Meteorite", "Crystal",
)
DAILIES_LEFTOVER_WAIT = 1.5   # seconds for late icons to appear before a leftover check
GUARDIAN_SLOT_CLICK = {
    1: (500, 750),
    2: (580, 750),
    3: (700, 750),
    4: (800, 750),
}
GOLD_TOGGLE_KEYS = frozenset({AUTOPLAY_KEY, UPGRADES_KEY})
TOGGLE_NAMES = dict(TOGGLE_DEFS)
TOGGLE_ORDER = [key_id for key_id, _ in TOGGLE_DEFS]
HOTKEY_IDS = TOGGLE_ORDER + [ALL_TOGGLES_KEY, ALL_KEY]
HOTKEY_LABELS = {
    **TOGGLE_NAMES,
    ALL_TOGGLES_KEY: ALL_TOGGLES_NAME,
    ALL_KEY: ALL_NAME,
}
DEFAULT_HOTKEYS = {"1": "F8", "5": "F10"}

CLASSIC_PALETTE = {
    "bland": False,
    "GREEN": "#1f9d2b",
    "RED": "#b3261e",
    "ACCENT": "#00e676",
    "ACCENT_DIM": "#00a85a",
    "ACCENT_DARK": "#062010",
    "BG": "#000000",
    "FG": "#ffffff",
    "MUTED": "#c8c8c8",
    "PANEL_BG": "#161616",
    "PANEL_BTN": "#2a2a2a",
    "PANEL_BTN_ACTIVE": "#3a3a3a",
    "OPTIONS_BG": "#1f6b7a",
    "OPTIONS_BG_ACTIVE": "#2a8494",
    "PLAY_ON": "#ffe94a",
    "PLAY_OFF": "#7a6414",
    "BTN_FG": "#000000",
    "ENTRY_BG": "#2a2a2a",
    "LOG_BG": "#000000",
    "LOG_FG": "#00e676",
    "SCROLL_BG": "#141414",
    "SCROLL_TRACK": "#2a2a2a",
    "WINDOW_EDGE": "#00e676",
    "CLOSE_HOVER": "#5a1212",
    "CLOSE_RING": "#ff6b6b",
    "MIN_HOVER": "#1a3324",
    "SWITCH_ON": "#00a85a",
    "SWITCH_OFF": "#3a3a3a",
    "SWITCH_ON_TEXT": "#04140c",
    "SWITCH_OFF_TEXT": "#d0d0d0",
    "KNOB": "#ffffff",
    "KNOB_RING": "#e6e6e6",
    "DISABLED_FG": "#7a7a7a",
    "DISABLED_TICK": "#3f6b4c",
    "DISABLED_ENTRY": "#8a8a8a",
    "MARK_ON": "#1f9d2b",
    "MARK_OFF": "#b3261e",
    "STATUS_ON": "#1f9d2b",
    "DIVIDER": "#2a2a2a",
    "NOTE_FG": "#ff5252",
    "INFO_FILL": (0, 180, 80),
    "INFO_RING": (0, 230, 118),
}
IMPROVED_PALETTE = {
    "bland": True,
    "GREEN": "#1f9d2b",
    "RED": "#b3261e",
    "ACCENT": "#56b4e9",
    "ACCENT_DIM": "#3d7eae",
    "ACCENT_DARK": "#163044",
    "BG": "#14161c",
    "FG": "#f2f4f7",
    "MUTED": "#b7c0cc",
    "PANEL_BG": "#1e222b",
    "PANEL_BTN": "#2a3140",
    "PANEL_BTN_ACTIVE": "#384356",
    "OPTIONS_BG": "#2a3140",
    "OPTIONS_BG_ACTIVE": "#384356",
    "PLAY_ON": "#ffe94a",
    "PLAY_OFF": "#7a6414",
    "BTN_FG": "#f2f4f7",
    "ENTRY_BG": "#12151c",
    "LOG_BG": "#12151c",
    "LOG_FG": "#f2f4f7",
    "SCROLL_BG": "#14161c",
    "SCROLL_TRACK": "#2a3140",
    "WINDOW_EDGE": "#2a3140",
    "CLOSE_HOVER": "#3a2a2e",
    "CLOSE_RING": "#c47a4a",
    "MIN_HOVER": "#243044",
    "SWITCH_ON": "#56b4e9",
    "SWITCH_OFF": "#3a4250",
    "SWITCH_ON_TEXT": "#10202c",
    "SWITCH_OFF_TEXT": "#d5dbe3",
    "KNOB": "#f4f6f8",
    "KNOB_RING": "#d0d5dc",
    "DISABLED_FG": "#8b93a0",
    "DISABLED_TICK": "#3d5a73",
    "DISABLED_ENTRY": "#8b93a0",
    "MARK_ON": "#56b4e9",
    "MARK_OFF": "#c47a4a",
    "STATUS_ON": "#3ddc84",
    "DIVIDER": "#384356",
    "NOTE_FG": "#e07a5f",
    "INFO_FILL": (29, 95, 138),
    "INFO_RING": (86, 180, 233),
}
ACTIVE_PALETTE = dict(CLASSIC_PALETTE)


def apply_palette(improved):
    """Copy the classic or neutral palette into the colour globals."""
    global ACTIVE_PALETTE, GOLD
    src = IMPROVED_PALETTE if improved else CLASSIC_PALETTE
    ACTIVE_PALETTE = dict(src)
    g = globals()
    for key, value in src.items():
        if key == "bland":
            continue
        g[key] = value
    GOLD = g["PLAY_ON"]


apply_palette(True)
OPTION_HELP = {
    "accel_mapping": (
        "Accelerated mapping",
        "Skip the last 3 minutes of the map timer if possible.",
    ),
    "accel_map_missions": (
        "Accelerated map missions",
        "When the top map quest has 3 minutes or less left, claim it for free.",
    ),
    "map_placement": (
        "Map placement",
        "Shows how the world map should sit on screen so searches and slides line up. "
        "Drag the map in-game to roughly match the picture. "
        "Titan, Shadow and Sacred missions have not been tested.",
    ),
    "map_robust_search": (
        "Robust search",
        "Backup search for map missions if something is missed.",
    ),
    "start_mission_y_fix": (
        "Start Mission coordinate fixing Y",
        "Do not use this if everything works. If map Start Mission button is clicking "
        "to wrong place, use this value to adjust the click + or -",
    ),
    "show_level": (
        "Show current level",
        "Show the current campaign level on the Automatic Play button.",
    ),
    "empower_after": (
        "Empower after",
        "After empower battle-icon (red crystal) is found, wait this many minutes "
        "before empowering.",
    ),
    "stop_at_level": (
        "Stop at level",
        "Stay at this campaign level instead of pushing further.",
    ),
    "level_increase": (
        "Level increase after empower",
        "After empower, raise the farmed level by this amount.",
    ),
    "stop_when_stuck": (
        "Stop when stuck",
        "If the same level will not die, step back and farm there instead.",
    ),
    "push_attempts": (
        "Push attempts",
        "How many failed pushes on the same level count as stuck.",
    ),
    "push_more_after": (
        "Push more after",
        "After being stuck, try pushing further in levels.",
    ),
    "idle_pause": (
        "Pause after mouse or keyboard",
        "If you use the mouse or keyboard, wait this many seconds before the helper "
        "acts again.",
    ),
    "adjust_window": (
        "Adjust game window",
        "Nudge the game window after clicks so new screens paint. Off means the "
        "window is never moved. In some cases the game UI fits wrongly with "
        "resolution, no need to use if there are no issues.",
    ),
    "failsafe_stuck": (
        "Failsafe + Stuck timer",
        "If nothing useful happens for this many minutes, press ESC until battle "
        "is back. Failsafe returns to battle if loop is interrupted.",
    ),
    "park_cursor": (
        "Move mouse to safe location",
        "After X minutes, cursor will move to safe location in order to prevent "
        "wrong timer readings.",
    ),
    "use_vectoring": (
        "Use vectoring",
        "Lower CPU usage and faster execution, but potentially reduced accuracy.",
    ),
    "disable_intro": (
        "Disable intro",
        "Disables the program startup intro.",
    ),
    "log_skill_clicks": (
        "Log skill clicks",
        "Only affects logging",
    ),
    "next_milestone_upgrade": (
        "Intelligent buy upgrades",
        "Changes upgrade method to next milestone whenever upgrade panel is opened. "
        "Uses upgrade max at high levels temporarily.",
    ),
    "startup_check": (
        "Startup check",
        "After starting the game, just press ON button to clear empty icons.",
    ),
    "startup_esc": (
        "Send ESC",
        "Press ESC this many times to clear popups before startup check. "
        "If a red X dialog is still open afterwards, click it. Only runs "
        "if Startup check is ticked.",
    ),
    "startup_help_clicks": (
        "Startup help clicks",
        "Clears potential popups that sometimes appear",
    ),
    "slider": (
        "Scrollbar",
        "Shows a scrollbar on the right side of the program. Drag it to move through "
        "the program the same way as the mouse wheel.",
    ),
    "show_debug_buttons": (
        "Show debug buttons",
        "Shows the Debug buttons section on the main menu. Off hides it.",
    ),
    "simplified_view": (
        "Simplified view",
        "Shows only the essentials in the main program",
    ),
    "auto_resize": (
        "Auto resize",
        "If the game window is not 1280x800, resize it automatically. "
        "Off leaves the size alone. Fix window still resizes it when you press the button.",
    ),
    "misc_options": (
        "Miscellaneous options on/off",
        "When this switch is on, the program OFF button turns these options off "
        "until you press ON again. The ticks stay as they are. "
        "When this switch is off, these options stay in use all the time. "
        "Disable intro follows its own tick. "
        "Start the program if idle, under this switch, follows its own tick.",
    ),
    "idle_start": (
        "Start the program if idle",
        "If the mouse and keyboard stay unused for this many minutes, the ON button runs. "
        "The switch above does not turn this off. "
        "The helper moving the cursor does not count as use.",
    ),
    "guardian_slots": (
        "Guardian slot",
        "Choose which guardian is to be trained.",
    ),
    "guardian_baby_icon": (
        "Use baby guardian icon",
        "Search the battle-icon column for this baby dragon. "
        "Only one icon choice can be on. The one that is on is the picture that gets searched. "
        "Use dragon guardian + baby dragon skin in the game to use this one.",
    ),
    "guardian_own_icon": (
        "Use own icon",
        "Search the battle-icon column for your own picture. "
        "Upload reads an image from the clipboard. The largest size is 150 by 150 pixels. "
        "Only one icon choice can be on. The one that is on is the picture that gets searched. "
        "Use baby guardian image size as reference.",
    ),
    "long_pin_icon": (
        "Mission icon",
        "Use default icon searches the map for this mission's built-in picture. "
        "Use own icon reads an image from the clipboard and searches the map for that picture instead. "
        "The largest size is 150 by 150 pixels. "
        "Use naval, monster and guardian icons as reference. "
        "The button you press is the picture that gets searched.",
    ),
}
UPGRADE_X1_CLICK = (1050, 720)       # Upgrade x1 on the open upgrades panel
TOWN_CLICK = (1240, 180)             # battle-screen town
MAP_HUD_CLICK = (1240, 255)          # battle-screen Map under Town
LIBRARY_CLICK = (180, 480)           # town library
ACCEL_FREE_SECONDS = 180             # Free appears at 3:00 left on a research slot
SAFE_CURSOR_POS = (0, 0)             # game client pixel, top-left corner of the game
MAP_CLOCK_MIN_SECONDS = 1            # accept 00:00:01 .. 06:00:00
MAP_CLOCK_MAX_SECONDS = 6 * 3600
MAP_CLOCK_RETRY_PAUSE = 5 * 60       # after 10 bad clock reads, wait before searching again
MAP_MISSION_MAX_SECONDS = 9 * 3600   # top quest never over 9h
MAP_MISSION_AGREE_SECONDS = 60       # agreeing reads must match within 1 min
MAP_MISSION_LONG_SECONDS = 2 * 3600  # 2h–9h needs four agreeing reads, not two
MAP_MISSION_LONG_CONFIRM = 4
MAP_MISSION_TIMER_RETRIES = 5        # six tries; ten after two agreeing 2h+ reads
MAP_MISSION_TIMER_ATTEMPTS_LONG = 10 # cap for the panel grab and for the popup
MAP_MISSION_BAD_PAUSE = 30 * 60      # any number that is not a quest timer: wait 30 min
MAP_SPECIAL_SEARCH_LO = 5 * 3600 + 55 * 60  # naval/monster/guardian only 05:55:00-06:00:00
MAP_SPECIAL_SEARCH_HI = 6 * 3600
MAP_V10_MISSION_TYPES = (
    ("monster", "monster mission"),
    ("naval", "naval mission"),
    ("guardian", "guardian mission"),
    ("titan", "titan mission"),
    ("shadow", "shadow mission"),
    ("sacred", "sacred mission"),
)
MAP_V10_MISSION_KEYS = [kind for kind, _ in MAP_V10_MISSION_TYPES]
MAP_V10_MISSION_LABELS = {
    "monster": "Monster mission",
    "naval": "Naval mission",
    "guardian": "Guardian mission",
    "titan": "Titan mission",
    "shadow": "Shadow mission",
    "sacred": "Sacred mission",
}
MAP_V10_MISSION_ICONS = {
    "monster": "map_monster",
    "naval": "map_naval",
    "guardian": "map_guardian",
    "titan": "map_titan",
    "shadow": "map_shadow",
    "sacred": "map_sacred",
}
MAP_SHORT_MISSION_TYPES = (
    ("swords", "swords mission"),
    ("treasure", "treasure map mission"),
    ("scout", "scout mission"),
)
MAP_SHORT_MISSION_KEYS = [kind for kind, _ in MAP_SHORT_MISSION_TYPES]
MAP_SHORT_MISSION_LABELS = {
    "swords": "Swords",
    "treasure": "Treasure map",
    "scout": "Scout",
}
MAP_SHORT_MISSION_ICONS = {
    "swords": "map_swords",
    "treasure": "map_treasure",
    "scout": "map_scout",
}
MAP_SHORT_PINS_PER_TYPE = 4   # same-type pins tried per view before the next type
MAP_MISSION_GROUPS = {
    "long": {
        "types": MAP_V10_MISSION_TYPES, "keys": MAP_V10_MISSION_KEYS,
        "labels": MAP_V10_MISSION_LABELS, "icons": MAP_V10_MISSION_ICONS,
        "prefix": "map_v10_", "order_key": "map_v10_order", "search_attr": "map_v10_search",
    },
    "short": {
        "types": MAP_SHORT_MISSION_TYPES, "keys": MAP_SHORT_MISSION_KEYS,
        "labels": MAP_SHORT_MISSION_LABELS, "icons": MAP_SHORT_MISSION_ICONS,
        "prefix": "map_short_", "order_key": "map_short_order", "search_attr": "map_short_search",
    },
}
MAP_MISSION_GROUP_OF = {
    kind: group for group, spec in MAP_MISSION_GROUPS.items() for kind in spec["keys"]
}
MAP_EXTRA_STRIP_LABELS = {
    "naval mission", "guardian mission",
    "titan mission", "shadow mission", "sacred mission",
}
MAP_LONG_ICON_KINDS = ("titan", "shadow", "sacred")
TITLE_BAR_H = 34
ROW_TEXT_PAD = (12, 70)
EXTRA_LINE_FONT = ("Segoe UI", 9)
SCROLL_W = 12
CORNER_RADIUS = 18
BORDER = 3
WINDOW_WIDTH = 360
WINDOW_MAX_HEIGHT = 1000
SUPPORT_URL = "https://buymeacoffee.com/grubatog"
LEVEL_AREA = (490, 15, 537, 37)       # gold campaign digits only; grey 62/131 sits further right
_LEVEL_OCR_DUMP = []
LEVEL_BACK_CLICK = (470, 24)         # gold left chevron left of current level; never moves
PUSH_MORE_CLICK = (800, 25)          # battle HUD after farm wait; resume campaign push
LEVEL_BACK_MAX_CLICKS = 40
LEVEL_BACK_PAUSE = 0.45
STARTUP_ESC_WAIT = 0.9               # after every startup ESC before the next action
STARTUP_CLOSE_CLICK = (1040, 244)    # after ESC burst, click this twice instead of hunting red X
ICON_CLICK_RETRIES = 2               # extra clicks if a battle icon did nothing
ICON_CLICK_RETRY_WAIT = 0.5
STUCK_SAME_READS = 3                 # default push attempts (same campaign level)
STUCK_NEAR_LAST = 20                 # first level after autoplay ON within this of last stuck
SLIDE_Y = 160
SLIDE_LEFT_GRAB = (50, SLIDE_Y)      # drag 500 px right
SLIDE_RIGHT_GRAB = (1230, SLIDE_Y)   # drag 1000 px left
SLIDE_PIXELS = 1000
SLIDE_VERTICAL_PIXELS = 150
SLIDE_UP_GRAB = (1165, 160)
SLIDE_DOWN_GRAB = (1165, 620)
RESEARCH_PANS = (("left", 2), ("right", 1), ("right", 1))

SETTINGS_FILE = _settings_file()


def _guardian_icon_path():
    """User-uploaded guardian battle icon, stored beside settings."""
    return SETTINGS_FILE.with_name("guardian_icon.png")


def _map_long_icon_path(kind):
    """User-uploaded titan, shadow, or sacred map pin, stored beside settings."""
    return SETTINGS_FILE.with_name(f"map_{kind}_icon.png")
DEFAULT_SETTINGS = {
    "research_order": [
        "raining_gold",
        "medal_of_honor",
        "firestone_finder",
        "trainer_skills",
        "critical_loot_bonus",
        "critical_loot_chance",
        "rightmost_level",
        "rightmost_move",
        "level",
    ],
    "research_custom": {},
    "advanced_logging": False,
    "debug_logging": False,
    "research_strictness": research.DEFAULT_STRICTNESS,
    "f10_toggles": list(TOGGLE_ORDER),
    "f10_on_toggles": list(TOGGLE_ORDER),
    "f10_off_toggles": list(TOGGLE_ORDER),
    "hotkeys": dict(DEFAULT_HOTKEYS),
    "autoplay_show_level": True,
    "autoplay_empower_on": False,
    "autoplay_empower_mins": 0,
    "autoplay_stop_on": False,
    "autoplay_stop_level": 0,
    "autoplay_stuck_on": False,
    "autoplay_stuck_level": 0,
    "autoplay_stuck_back": 1,
    "autoplay_stuck_push": 3,
    "autoplay_push_more_on": False,
    "autoplay_push_more_mins": 0,
    "autoplay_level_increase": 1,
    "failsafe_stuck_on": False,
    "failsafe_stuck_mins": 5,
    "park_cursor_on": True,
    "park_cursor_mins": 5,
    "startup_check_on": False,
    "startup_esc_on": False,
    "startup_esc_times": 2,
    "startup_help_clicks_on": False,
    "slider_on": False,
    "always_on_top": True,
    "show_debug_buttons": False,
    "simplified_view": False,
    "window_x": 20,
    "window_y": 20,
    "tank_skip_until": 0,
    "accelerated_research": False,
    "research_slots": [],
    "show_research_timers": False,
    "accelerated_mapping": False,
    "accelerated_map_missions": False,
    "show_map_timers": True,
    "map_v10_monster": True,
    "map_v10_naval": True,
    "map_v10_guardian": True,
    "map_v10_titan": True,
    "map_v10_shadow": True,
    "map_v10_sacred": True,
    "map_v10_order": list(MAP_V10_MISSION_KEYS),
    "map_short_swords": True,
    "map_short_treasure": True,
    "map_short_scout": True,
    "map_short_order": list(MAP_SHORT_MISSION_KEYS),
    "map_robust_search": True,
    "start_mission_y_fix_on": False,
    "start_mission_y_fix": 0,
    "map_accel_ends_at": 0,
    "map_mission_ends_at": 0,
    "guardian_slot": 0,
    "guardian_icon": "baby",
    "map_titan_icon": "default",
    "map_shadow_icon": "default",
    "map_sacred_icon": "default",
    "skill3_on": True,
    "skill3_every_seconds": 15,
    "log_skill3_clicks": False,
    "upgrade_every_on": True,
    "upgrade_every_seconds": 15.5,
    "upgrade_next_milestone_on": True,
    "icon_scan_p1_seconds": ICON_SCAN_P1_SECONDS,
    "icon_scan_p2_seconds": ICON_SCAN_P2_SECONDS,
    "icon_priority": {},
    "use_vectoring": False,
    "disable_intro": False,
    "idle_pause_on": True,
    "idle_pause_seconds": 5,
    "idle_start_on": False,
    "idle_start_mins": 5,
    "adjust_game_window": False,
    "auto_resize": True,
    "misc_options_on": True,
    "dailies_at1_on": False,
    "dailies_at1": "9:01",
    "dailies_at2_on": False,
    "dailies_at2": "23:40",
}
STRICTNESS_MIN, STRICTNESS_MAX = 1, 10
RESEARCH_OPTIONS = [
    ("raining_gold", "Raining gold"),
    ("medal_of_honor", "Medal of honor"),
    ("firestone_finder", "Firestone finder"),
    ("trainer_skills", "Train"),
    ("critical_loot_bonus", "Critical loot bonus"),
    ("critical_loot_chance", "Critical loot chance"),
    ("skip", "Skip"),
    ("expeditioner", "Expeditioner"),
    ("attribute_damage", "Attribute damage"),
    ("top", "Top of right-most column"),
    ("middle", "Middle of right-most column"),
    ("bottom", "Bottom of right-most column"),
    ("rightmost_move", "Right-most column (move)"),
    ("rightmost_level", "Right-most column (static)"),
    ("level", "Lowest level (static)"),
    ("level_move", "Lowest level (move)"),
]
RESEARCH_LABELS = dict(RESEARCH_OPTIONS)
RESEARCH_KEYS = {key for key, _ in RESEARCH_OPTIONS}
# Strategy rows stay gold. They can be removed, and each premade can be listed twice.
YELLOW_RESEARCH = frozenset({"rightmost_move", "rightmost_level", "level", "level_move"})
RESEARCH_COPY_LIMIT = 2


def research_base_key(key):
    """Drop the second-copy suffix so behavior and labels follow the premade."""
    if isinstance(key, str) and key.endswith("#2"):
        return key[:-2]
    return key if isinstance(key, str) else ""


def research_label(key, settings=None):
    key = research_base_key(key)
    if key in RESEARCH_LABELS:
        return RESEARCH_LABELS[key]
    custom = (settings or {}).get("research_custom") if isinstance(settings, dict) else None
    if isinstance(custom, dict):
        name = custom.get(key)
        if isinstance(name, str) and name.strip():
            return name.strip()
    return key or ""


def _clean_research_custom(raw):
    custom = {}
    if not isinstance(raw, dict):
        return custom
    for key, name in raw.items():
        if not isinstance(key, str) or not key.startswith("custom_"):
            continue
        if not isinstance(name, str) or not name.strip():
            continue
        custom[key] = name.strip()
    return custom


def _research_instance_key(order, base, limit):
    """Next free slot for this premade, or None when the list already has `limit`."""
    used = {item for item in order if research_base_key(item) == base}
    if len(used) >= limit:
        return None
    if base not in used:
        return base
    second = f"{base}#2"
    if second not in used:
        return second
    return None


def _clean_research_order(order, allowed):
    """Keep known researches, at most two of each premade, and give copies unique keys."""
    if not isinstance(order, list):
        return []
    cleaned = []
    seen = set()
    counts = {}
    for key in order:
        base = research_base_key(key)
        if not base or base not in allowed:
            continue
        limit = RESEARCH_COPY_LIMIT if base in RESEARCH_KEYS else 1
        if counts.get(base, 0) >= limit:
            continue
        if base in RESEARCH_KEYS and isinstance(key, str) and key.endswith("#2"):
            instance = f"{base}#2"
        else:
            instance = base
        if instance in seen:
            if limit < 2:
                continue
            other = f"{base}#2" if instance == base else base
            if other in seen:
                continue
            instance = other
        seen.add(instance)
        counts[base] = counts.get(base, 0) + 1
        cleaned.append(instance)
    return cleaned


def _normalize_map_v10_order(order, keys=MAP_V10_MISSION_KEYS):
    """Keep known mission kinds in saved order, append any missing ones."""
    known = set(keys)
    out = []
    if isinstance(order, list):
        for key in order:
            if key in known and key not in out:
                out.append(key)
    for key in keys:
        if key not in out:
            out.append(key)
    return out


def _normalize_icon_priority(raw):
    """Each battle icon is priority 1 or 2. Default 1."""
    out = {kind: 1 for kind in BATTLE_ICON_KIND_BY_KEY.values()}
    if isinstance(raw, dict):
        for kind, value in raw.items():
            if kind not in out:
                continue
            try:
                group = int(value)
            except (TypeError, ValueError):
                group = 1
            out[kind] = 2 if group == 2 else 1
    return out


def _parse_dailies_clock(value, fallback="9:01"):
    raw = str(value or "").strip()
    match = re.match(r"^(\d{1,2})\s*[:.]\s*(\d{1,2})$", raw)
    if not match:
        return fallback
    hour, minute = int(match.group(1)), int(match.group(2))
    if hour > 23 or minute > 59:
        return fallback
    return f"{hour}:{minute:02d}"


def _dailies_clock_parts(value):
    parsed = _parse_dailies_clock(value)
    hour, minute = parsed.split(":")
    return int(hour), int(minute)


def load_settings():
    settings = dict(DEFAULT_SETTINGS)
    saved = {}
    try:
        saved = json.loads(SETTINGS_FILE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        bundled = HERE / "settings.json"
        if getattr(sys, "frozen", False) and bundled.is_file() and bundled != SETTINGS_FILE:
            try:
                saved = json.loads(bundled.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                saved = {}
    settings.update(saved)
    custom = _clean_research_custom(settings.get("research_custom"))
    settings["research_custom"] = custom
    order = settings.get("research_order")
    if not isinstance(order, list) or not order:
        old = settings.get("research_focus")
        order = list(DEFAULT_SETTINGS["research_order"])
        if old in RESEARCH_KEYS and old not in order:
            order.append(old)
    allowed = RESEARCH_KEYS | set(custom)
    settings["research_order"] = _clean_research_order(order, allowed)
    settings.pop("research_focus", None)
    settings.pop("improved_ui_clarity", None)
    settings["advanced_logging"] = bool(settings.get("advanced_logging"))
    settings["debug_logging"] = bool(settings.get("debug_logging"))
    try:
        settings["research_strictness"] = int(settings.get(
            "research_strictness", research.DEFAULT_STRICTNESS))
    except (TypeError, ValueError):
        settings["research_strictness"] = research.DEFAULT_STRICTNESS
    settings["research_strictness"] = min(STRICTNESS_MAX, max(STRICTNESS_MIN, settings["research_strictness"]))
    raw_keys = settings.get("hotkeys")
    if not isinstance(raw_keys, dict):
        raw_keys = {}
    used = set()
    hotkeys = {}
    for key_id in HOTKEY_IDS:
        sid = str(key_id)
        if sid in raw_keys or key_id in raw_keys:
            name = raw_keys.get(sid, raw_keys.get(key_id))
        else:
            name = DEFAULT_HOTKEYS.get(sid)
        vk = _hotkey_vk(name)
        if vk and name not in used:
            hotkeys[sid] = name
            used.add(name)
        else:
            hotkeys[sid] = None
    settings["hotkeys"] = hotkeys
    def _parse_f10(raw, fallback):
        if not isinstance(raw, list):
            raw = list(fallback)
        out = []
        for item in raw:
            try:
                key_id = int(item)
            except (TypeError, ValueError):
                continue
            if key_id in TOGGLE_NAMES and key_id not in out:
                out.append(key_id)
        return out

    on_src = settings.get("f10_on_toggles", settings.get("f10_toggles"))
    f10_on = _parse_f10(on_src, TOGGLE_ORDER)
    if "autoplay_show_level" not in saved and AUTOPLAY_KEY not in f10_on:
        f10_on.append(AUTOPLAY_KEY)
    f10_off = _parse_f10(settings.get("f10_off_toggles"), TOGGLE_ORDER)
    if ENGINEER_KEY not in f10_on and ENGINEER_KEY not in f10_off:
        f10_on.append(ENGINEER_KEY)
    if TANK_KEY not in f10_on and TANK_KEY not in f10_off:
        f10_on.append(TANK_KEY)
    if AWAKEN_KEY not in f10_on and AWAKEN_KEY not in f10_off:
        f10_on.append(AWAKEN_KEY)
    if PICKAXE_KEY not in f10_on and PICKAXE_KEY not in f10_off:
        f10_on.append(PICKAXE_KEY)
    if QUEST_LOG_KEY not in f10_on and QUEST_LOG_KEY not in f10_off:
        f10_on.append(QUEST_LOG_KEY)
    if BLESSING_KEY not in f10_on and BLESSING_KEY not in f10_off:
        f10_on.append(BLESSING_KEY)
    if CHAOS_RIFT_KEY not in f10_on and CHAOS_RIFT_KEY not in f10_off:
        f10_on.append(CHAOS_RIFT_KEY)
    if CHAOS_RIFT_MARKET_KEY not in f10_on and CHAOS_RIFT_MARKET_KEY not in f10_off:
        f10_on.append(CHAOS_RIFT_MARKET_KEY)
    if TOME_KEY not in f10_on and TOME_KEY not in f10_off:
        f10_on.append(TOME_KEY)
    if ALCHEMY_KEY not in f10_on and ALCHEMY_KEY not in f10_off:
        f10_on.append(ALCHEMY_KEY)
    if PIRATE_PRICE_KEY not in f10_on and PIRATE_PRICE_KEY not in f10_off:
        f10_on.append(PIRATE_PRICE_KEY)
    if DAILIES_KEY not in f10_on:
        f10_on.append(DAILIES_KEY)
    settings["f10_on_toggles"] = f10_on
    settings["f10_off_toggles"] = f10_off
    settings["f10_toggles"] = f10_on
    settings["autoplay_show_level"] = bool(settings.get("autoplay_show_level", True))
    settings["autoplay_empower_on"] = bool(settings.get("autoplay_empower_on", False))
    settings["autoplay_stop_on"] = bool(settings.get("autoplay_stop_on", False))
    settings["autoplay_stuck_on"] = bool(settings.get("autoplay_stuck_on", False))
    settings["autoplay_push_more_on"] = bool(settings.get("autoplay_push_more_on", False))
    settings["failsafe_stuck_on"] = bool(settings.get("failsafe_stuck_on", False))
    settings["park_cursor_on"] = bool(settings.get("park_cursor_on", True))
    settings["startup_check_on"] = bool(settings.get("startup_check_on", False))
    settings["startup_esc_on"] = bool(settings.get("startup_esc_on", False))
    settings["startup_help_clicks_on"] = bool(settings.get("startup_help_clicks_on", False))
    settings["slider_on"] = bool(settings.get("slider_on", False))
    settings["always_on_top"] = bool(settings.get("always_on_top", True))
    settings["show_debug_buttons"] = bool(settings.get("show_debug_buttons", False))
    settings["simplified_view"] = bool(settings.get("simplified_view", False))
    if settings["autoplay_stop_on"] and settings["autoplay_stuck_on"]:
        settings["autoplay_stuck_on"] = False
    for key, lo, hi in (
        ("autoplay_empower_mins", 0, 9999),
        ("autoplay_stop_level", 0, 99999),
        ("autoplay_stuck_level", 0, 99999),
        ("autoplay_stuck_back", 0, 99),
        ("autoplay_stuck_push", 1, 99),
        ("autoplay_push_more_mins", 0, 9999),
        ("autoplay_level_increase", 0, 9999),
        ("failsafe_stuck_mins", 1, 9999),
        ("park_cursor_mins", 1, 9999),
        ("startup_esc_times", 1, 20),
    ):
        try:
            fallback = 1 if key in ("autoplay_level_increase", "autoplay_stuck_back") else 0
            if key == "autoplay_stuck_push":
                fallback = 3
            if key in ("failsafe_stuck_mins", "park_cursor_mins"):
                fallback = 5
            if key == "startup_esc_times":
                fallback = 2
            settings[key] = int(settings.get(key, fallback))
        except (TypeError, ValueError):
            settings[key] = 3 if key == "autoplay_stuck_push" else (
                5 if key in ("failsafe_stuck_mins", "park_cursor_mins") else (
                2 if key == "startup_esc_times" else (
                1 if key in ("autoplay_level_increase", "autoplay_stuck_back") else 0)))
        settings[key] = min(hi, max(lo, settings[key]))
    for key, default in (("window_x", 20), ("window_y", 20)):
        try:
            settings[key] = int(settings.get(key, default))
        except (TypeError, ValueError):
            settings[key] = default
    try:
        settings["tank_skip_until"] = float(settings.get("tank_skip_until") or 0)
    except (TypeError, ValueError):
        settings["tank_skip_until"] = 0.0
    settings["accelerated_research"] = bool(settings.get("accelerated_research"))
    settings["show_research_timers"] = bool(settings.get("show_research_timers"))
    settings["accelerated_mapping"] = bool(settings.get("accelerated_mapping"))
    settings["accelerated_map_missions"] = bool(settings.get("accelerated_map_missions"))
    settings["show_map_timers"] = bool(settings.get("show_map_timers", True))
    settings.pop("mapping_version", None)
    for kind, _ in MAP_V10_MISSION_TYPES:
        key = f"map_v10_{kind}"
        settings[key] = bool(settings.get(key, True))
    settings["map_v10_order"] = _normalize_map_v10_order(settings.get("map_v10_order"))
    for kind, _ in MAP_SHORT_MISSION_TYPES:
        key = f"map_short_{kind}"
        settings[key] = bool(settings.get(key, True))
    settings["map_short_order"] = _normalize_map_v10_order(
        settings.get("map_short_order"), MAP_SHORT_MISSION_KEYS)
    settings["map_robust_search"] = bool(settings.get("map_robust_search", True))
    settings["start_mission_y_fix_on"] = bool(settings.get("start_mission_y_fix_on", False))
    try:
        settings["start_mission_y_fix"] = int(settings.get("start_mission_y_fix") or 0)
    except (TypeError, ValueError):
        settings["start_mission_y_fix"] = 0
    settings["start_mission_y_fix"] = min(500, max(-500, settings["start_mission_y_fix"]))
    try:
        settings["map_accel_ends_at"] = float(settings.get("map_accel_ends_at") or 0)
    except (TypeError, ValueError):
        settings["map_accel_ends_at"] = 0.0
    try:
        settings["map_mission_ends_at"] = float(settings.get("map_mission_ends_at") or 0)
    except (TypeError, ValueError):
        settings["map_mission_ends_at"] = 0.0
    try:
        settings["guardian_slot"] = int(settings.get("guardian_slot") or 0)
    except (TypeError, ValueError):
        settings["guardian_slot"] = 0
    if settings["guardian_slot"] not in (0, 1, 2, 3, 4):
        settings["guardian_slot"] = 0
    if settings.get("guardian_icon") not in ("baby", "own"):
        settings["guardian_icon"] = "baby"
    for kind in MAP_LONG_ICON_KINDS:
        key = f"map_{kind}_icon"
        if settings.get(key) not in ("default", "own"):
            settings[key] = "default"
        if settings[key] == "own" and not _map_long_icon_path(kind).is_file():
            settings[key] = "default"
    settings["skill3_on"] = bool(settings.get("skill3_on", True))
    try:
        seconds = float(settings.get("skill3_every_seconds") or 15)
    except (TypeError, ValueError):
        seconds = 15
    if "skill3_every_seconds" not in saved:
        every_on = bool(saved.get("skill3_every_on"))
        if "skill3_every_30_on" in saved:
            every_30 = bool(saved.get("skill3_every_30_on"))
        else:
            every_30 = bool(saved.get("skill3_with_buy", True))
        if every_30 and not every_on:
            seconds = 30.5
    settings["skill3_every_seconds"] = min(999, max(0.1, round(seconds, 1)))
    settings.pop("skill3_every_on", None)
    settings.pop("skill3_every_30_on", None)
    settings.pop("skill3_with_buy", None)
    settings["log_skill3_clicks"] = bool(settings.get("log_skill3_clicks", False))
    settings["upgrade_every_on"] = bool(settings.get("upgrade_every_on", True))
    try:
        settings["upgrade_every_seconds"] = float(
            settings.get("upgrade_every_seconds") or UPGRADE_IDLE_SECONDS)
    except (TypeError, ValueError):
        settings["upgrade_every_seconds"] = UPGRADE_IDLE_SECONDS
    settings["upgrade_every_seconds"] = min(999, max(0.1, round(settings["upgrade_every_seconds"], 1)))
    settings["upgrade_next_milestone_on"] = bool(settings.get("upgrade_next_milestone_on", True))
    if (saved.get("icon_scan_p1_seconds") in (None, 15, 15.0)
            and saved.get("icon_scan_p2_seconds") in (None, 15, 15.0)):
        settings["icon_scan_p1_seconds"] = ICON_SCAN_P1_SECONDS
        settings["icon_scan_p2_seconds"] = ICON_SCAN_P2_SECONDS
    for key, default in (
            ("icon_scan_p1_seconds", ICON_SCAN_P1_SECONDS),
            ("icon_scan_p2_seconds", ICON_SCAN_P2_SECONDS)):
        try:
            seconds = float(settings.get(key) or default)
        except (TypeError, ValueError):
            seconds = default
        settings[key] = min(999, max(0.1, round(seconds, 1)))
    settings["icon_priority"] = _normalize_icon_priority(settings.get("icon_priority"))
    settings["use_vectoring"] = bool(settings.get("use_vectoring", False))
    settings["disable_intro"] = bool(settings.get("disable_intro", False))
    settings["idle_pause_on"] = bool(settings.get("idle_pause_on", True))
    settings["adjust_game_window"] = bool(settings.get("adjust_game_window", False))
    settings["auto_resize"] = bool(settings.get("auto_resize", True))
    settings["misc_options_on"] = bool(settings.get("misc_options_on", True))
    try:
        idle_secs = float(settings.get("idle_pause_seconds") or 5)
    except (TypeError, ValueError):
        idle_secs = 5
    settings["idle_pause_seconds"] = min(999, max(0.1, round(idle_secs, 1)))
    settings["idle_start_on"] = bool(settings.get("idle_start_on", False))
    try:
        idle_start_mins = int(settings.get("idle_start_mins") or 5)
    except (TypeError, ValueError):
        idle_start_mins = 5
    settings["idle_start_mins"] = min(9999, max(1, idle_start_mins))
    settings.pop("dailies_every_on", None)
    settings.pop("dailies_every_mins", None)
    settings["dailies_at1_on"] = bool(settings.get("dailies_at1_on", False))
    settings["dailies_at2_on"] = bool(settings.get("dailies_at2_on", False))
    settings["dailies_at1"] = _parse_dailies_clock(settings.get("dailies_at1"), "9:01")
    settings["dailies_at2"] = _parse_dailies_clock(settings.get("dailies_at2"), "23:40")
    slots = []
    raw_slots = settings.get("research_slots")
    if isinstance(raw_slots, list):
        for item in raw_slots:
            if not isinstance(item, dict):
                continue
            try:
                ends = float(item.get("ends_at") or 0)
            except (TypeError, ValueError):
                continue
            if ends <= 0:
                continue
            try:
                index = int(item.get("index", len(slots)))
            except (TypeError, ValueError):
                index = len(slots)
            slots.append({
                "ends_at": ends,
                "label": str(item.get("label") or "research"),
                "seconds": int(item.get("seconds") or 0),
                "index": index,
            })
    settings["research_slots"] = slots[:2]
    if getattr(sys, "frozen", False) and not SETTINGS_FILE.exists():
        try:
            save_settings(settings)
        except OSError:
            pass
    return settings


def save_settings(settings):
    SETTINGS_FILE.write_text(json.dumps(settings, indent=2), encoding="utf-8")


def render_round_i(px, fill, ring):
    """Circle with a centred i. The 20px size matches the option info buttons."""
    ref = 48
    canvas = max(ref, int(round(px * ref / 20.0)))
    scale = canvas / ref
    im = Image.new("RGBA", (canvas, canvas), (0, 0, 0, 0))
    draw = ImageDraw.Draw(im)
    inset = max(1, int(round(scale)))
    box = (inset, inset, canvas - 1 - inset, canvas - 1 - inset)
    draw.ellipse(box, fill=(*fill, 255))
    draw.ellipse(box, outline=(*ring, 255), width=max(1, int(round(2 * scale))))
    font = None
    font_px = max(8, int(round(28 * scale)))
    for path in (
            r"C:\Windows\Fonts\segoeuib.ttf",
            r"C:\Windows\Fonts\segoeui.ttf",
            r"C:\Windows\Fonts\arialbd.ttf"):
        try:
            font = ImageFont.truetype(path, font_px)
            break
        except OSError:
            continue
    if font is None:
        font = ImageFont.load_default()
    draw.text(
        (canvas / 2, canvas / 2 - scale), "i",
        fill=(255, 255, 255, 255), font=font, anchor="mm",
    )
    if canvas != px:
        resample = getattr(getattr(Image, "Resampling", Image), "LANCZOS", Image.NEAREST)
        im = im.resize((int(px), int(px)), resample)
    return im


def _png_icon(src, sizes):
    """Windows ICO with one PNG frame per size. Pillow's ICO writer drops 256px."""
    frames = []
    for size in sizes:
        buf = io.BytesIO()
        src.resize((size, size), Image.LANCZOS).save(buf, format="PNG")
        frames.append((size, buf.getvalue()))
    offset = 6 + 16 * len(frames)
    entries = []
    blobs = []
    for size, payload in frames:
        dim = 0 if size >= 256 else size
        entries.append(struct.pack("<BBBBHHII", dim, dim, 0, 0, 1, 32, len(payload), offset))
        blobs.append(payload)
        offset += len(payload)
    return struct.pack("<HHH", 0, 1, len(frames)) + b"".join(entries) + b"".join(blobs)


def _on_battle(img):
    """Battle HUD: the purple upgrade button on the bottom bar."""
    return upgrades.open_button_visible(img)


def _on_battle_hud(img):
    """Battle HUD, including upgrades panel open (upgrade button is then hidden)."""
    if img is None or isinstance(img, str):
        return False
    return _on_battle(img) or upgrades.panel_open(upgrades.find_buttons(img))


def _normalize_level_text(text):
    """Windows OCR often reads a gold 7 as T, /, or > after the other digits."""
    t = re.sub(r"\s+", "", text)
    t = re.sub(r"[Iil!](?=\d)", "1", t)
    t = re.sub(r"(?<=\d)[TtZz/\\?|>]", "7", t)
    t = t.replace("O", "0").replace("o", "0")
    t = t.replace("S", "5").replace("s", "5")
    t = t.replace("B", "8")
    return t


def _level_from_ocr(lines, origin=(0, 0)):
    ox, oy = origin
    found = []
    for text, box in lines:
        normalized = _normalize_level_text(text)
        # "005" / "OO5" is a bad read. Do not fall through and treat it as 5.
        # One leading zero (05) still counts.
        if any(token.startswith("00") for token in re.findall(r"\d{1,4}", normalized)):
            continue
        for source in (normalized, text):
            tokens = re.findall(r"\d{1,4}", source)
            value = None
            for token in tokens:
                if token.startswith("00"):
                    continue
                number = int(token)
                if 1 <= number <= 9999:
                    value = number
                    break
            if value is not None:
                x0, y0, x1, y1 = box
                found.append((x0, value, (x0 + ox, y0 + oy, x1 + ox, y1 + oy)))
                break
    if not found:
        return None
    found.sort()
    _, value, box = found[0]
    return value, box


def _is_gold_digit(r, g, b):
    """Bright yellow-gold HUD ink, not the dark brown bar behind it."""
    if r < 190 or g < 140 or b > 140:
        return False
    if r - b < 55 or g - b < 30:
        return False
    if g < r * 0.65:
        return False
    if r + g < 360:
        return False
    return True


def _gold_level_image(img, area, pad=8):
    """Black gold digits on white so Windows OCR can read the left HUD number."""
    crop = img.crop(area).convert("RGB")
    src = crop.load()
    w, h = crop.size
    out = Image.new("RGB", (w + pad * 2, h + pad * 2), (255, 255, 255))
    dst = out.load()
    ink = []
    for y in range(h):
        for x in range(w):
            r, g, b = src[x, y]
            if _is_gold_digit(r, g, b):
                dst[x + pad, y + pad] = (0, 0, 0)
                ink.append((x + pad, y + pad))
    ow, oh = out.size
    for x, y in ink:
        for dx, dy in ((-1, 0), (1, 0), (0, -1), (0, 1)):
            nx, ny = x + dx, y + dy
            if 0 <= nx < ow and 0 <= ny < oh:
                dst[nx, ny] = (0, 0, 0)
    return out


def _ocr_try(img, area, origin, scale, label, dump):
    try:
        lines = ocr.read_lines(img, area, scale=scale)
        texts = [text for text, _ in lines]
        dump.append(f"{label}: " + (repr(" | ".join(texts)) if texts else "(empty)"))
        return _level_from_ocr(lines, origin)
    except Exception as exc:
        dump.append(f"{label}: error {exc}")
        return None


def _ocr_level_area(img, area):
    global _LEVEL_OCR_DUMP
    dump = []
    x0, y0, x1, y1 = area
    found = _ocr_try(img, area, (0, 0), 2, "raw x2", dump)
    if found:
        _LEVEL_OCR_DUMP = dump
        return found
    found = _ocr_try(img, area, (0, 0), 3, "raw x3", dump)
    if found:
        _LEVEL_OCR_DUMP = dump
        return found
    try:
        pad = 8
        prepared = _gold_level_image(img, area, pad=pad)
        box = (0, 0, prepared.width, prepared.height)
        origin = (x0 - pad, y0 - pad)
        found = _ocr_try(prepared, box, origin, 3, "gold x3", dump)
        if not found:
            found = _ocr_try(prepared, box, origin, 4, "gold x4", dump)
    except Exception as exc:
        dump.append(f"gold: error {exc}")
        found = None
    _LEVEL_OCR_DUMP = dump
    return found


def last_level_ocr_dump():
    return " ; ".join(_LEVEL_OCR_DUMP) if _LEVEL_OCR_DUMP else "(no OCR output)"


def read_campaign_level(img):
    """Left campaign number at the top HUD. Returns (level, box) or None."""
    return _ocr_level_area(img, LEVEL_AREA)


def _fmt_span(seconds):
    seconds = max(0, int(seconds))
    hours, rem = divmod(seconds, 3600)
    minutes = rem // 60
    if hours:
        return f"{hours}h {minutes}m" if minutes else f"{hours}h"
    return f"{minutes}m" if minutes else "<1m"


def _size_ok(width, height, target=None, slop=SIZE_SLOP):
    tw, th = target or upgrades.GAME_SIZE
    return abs(width - tw) <= slop and abs(height - th) <= slop


class Worker(threading.Thread):
    """Watches the game; buys green upgrades and runs research while enabled."""

    def __init__(self, events):
        super().__init__(daemon=True)
        self.events = events
        self.upgrades_on = threading.Event()
        self.research_on = threading.Event()
        self.mapping_on = threading.Event()
        self.expedition_on = threading.Event()
        self.guardian_on = threading.Event()
        self.engineer_on = threading.Event()
        self.tank_on = threading.Event()
        self.awaken_on = threading.Event()
        self.pickaxe_on = threading.Event()
        self.quest_log_on = threading.Event()
        self.swords_on = threading.Event()
        self.blessing_on = threading.Event()
        self.chaos_rift_on = threading.Event()
        self.chaos_rift_market_on = threading.Event()
        self.tome_on = threading.Event()
        self.alchemy_on = threading.Event()
        self.oracle_gift_on = threading.Event()
        self.oracle_on = threading.Event()
        self.pirates_price_on = threading.Event()
        self.dailies_on = threading.Event()
        self.accelerated_on = threading.Event()
        self.map_accel_on = threading.Event()
        self.map_mission_accel_on = threading.Event()
        self.autoplay_on = threading.Event()
        self.dailies_at_on = [False, False]
        self.dailies_at = ["9:01", "23:40"]
        self._dailies_clock_ran = ["", ""]
        self.campaign_level = None
        self.autoplay_stop_on = False
        self.autoplay_stop_level = 0
        self.autoplay_stuck_on = False
        self.autoplay_stuck_level = 0
        self.autoplay_stuck_back = 1
        self.autoplay_stuck_push = 3
        self.autoplay_push_more_on = False
        self.autoplay_push_more_mins = 0
        self.autoplay_empower_on = False
        self.autoplay_empower_mins = 0
        self.autoplay_level_increase = 1
        self.failsafe_on = threading.Event()
        self.failsafe_stuck_mins = 5
        self._last_action = time.monotonic()
        self._failsafe_retry = False
        self._failsafe_busy = False
        self.park_cursor_on = True
        self.park_cursor_mins = 5
        self._park_pos = None
        self._park_since = time.monotonic()
        self.guardian_slot = 0
        self.guardian_icon_mode = "baby"
        self.guardian_icon_path = ""
        self.map_long_icon = {kind: "default" for kind in MAP_LONG_ICON_KINDS}
        self.map_long_icon_path = {kind: "" for kind in MAP_LONG_ICON_KINDS}
        self.skill3_on = True
        self.skill3_every_seconds = 15
        self.log_skill3_clicks = False
        self.upgrade_every_on = True
        self.upgrade_every_seconds = UPGRADE_IDLE_SECONDS
        self.upgrade_next_milestone_on = True
        self._milestone_skip_until = 0.0
        self._milestone_checked_open = False
        self.idle_pause_on = True
        self.idle_pause_seconds = 5.0
        self.adjust_game_window = False
        self.auto_resize = True
        self._next_skill3_click = 0.0
        self._level_locked = False
        self._stuck_last = None
        self._stuck_count = 0
        self._stuck_since = None
        self._stuck_reached = False
        self._stuck_first_pending = False
        self._next_temple_check = 0.0
        self._empower_until = None
        self._empower_shown = None
        self._empower_retry_until = 0.0
        self._empower_wait_gap = False
        self._empower_icon_absent = False
        self._empower_absent_reads = 0
        self._empower_hold_logged = False
        self._empower_crystal_before_target = False
        self._push_more_until = None
        self._flow = (None, "")    # (toggle, log label) of the running sequence; idle until one starts
        self._next_icon_scan = 0.0
        self._next_icon_scan_p1 = 0.0
        self._next_icon_scan_p2 = 0.0
        self.icon_scan_p1_seconds = ICON_SCAN_P1_SECONDS
        self.icon_scan_p2_seconds = ICON_SCAN_P2_SECONDS
        self.icon_priority = {kind: 1 for kind in BATTLE_ICON_KIND_BY_KEY.values()}
        self.use_vectoring = False
        self.tank_skip_until = 0.0
        self.pirates_price_skip_until = 0.0
        self._next_level_check = 0.0
        self._next_upgrade_check = 0.0
        self._upgrade_open_fails = 0
        self._upgrade_button_xy = None  # hard-search hit; dropped when the helper exits
        self.stopped = threading.Event()
        self.halted = threading.Event()
        self._run_id = 0
        self._work_gen = -1
        self._last_cursor = capture.cursor_pos()
        self._user_busy_until = 0.0
        capture.drain_input_state()
        self._next_open_attempt = 0.0
        self.research_order = list(DEFAULT_SETTINGS["research_order"])
        self.research_custom = {}
        self.research_strictness = research.DEFAULT_STRICTNESS
        self.scan_requested = threading.Event()
        self.map_scan_requested = threading.Event()
        self.slide_left_requested = threading.Event()
        self.slide_right_requested = threading.Event()
        self.slide_up_requested = threading.Event()
        self.slide_down_requested = threading.Event()
        self.full_map_search_requested = threading.Event()
        self.grab_timers_requested = threading.Event()
        self.upgrade_x1_requested = threading.Event()
        self.dailies_check_requested = threading.Event()
        self.startup_check_requested = threading.Event()
        self.startup_check_on = False
        self.startup_esc_on = False
        self.startup_esc_times = 2
        self.startup_help_clicks_on = False
        self.adjust_requested = threading.Event()
        self.resize_requested = threading.Event()
        self._next_resize_attempt = 0.0
        self._bad_icons = []
        self.last_image = None
        self.debug_logging = False
        self.advanced_logging = False
        self.research_slots = []
        self.map_accel_ends_at = 0.0
        self.map_mission_ends_at = 0.0
        self.map_mission_empty = False
        self.map_v10_search = {kind: True for kind, _ in MAP_V10_MISSION_TYPES}
        self.map_v10_order = list(MAP_V10_MISSION_KEYS)
        self.map_short_search = {kind: True for kind, _ in MAP_SHORT_MISSION_TYPES}
        self.map_short_order = list(MAP_SHORT_MISSION_KEYS)
        self.map_robust_search = True
        self.start_mission_y_fix_on = False
        self.start_mission_y_fix = 0
        self._short_blocked = []            # (view, x, y) started / in-progress short pins
        self._short_blocked_cycle = 0.0     # map clock end when the first pin was blocked
        self._short_blocked_until = 0.0     # fallback expiry when the clock was unknown
        self._short_window_cleared = 0.0    # map clock end whose 06:00-05:55 window already cleared
        self._short_type_skip = {}          # kind -> (map clock end, fallback time)
        self._outside_clock_skip_logged = None
        self._map_timer_grabbed_at = 0.0
        self._long_type_skip = {}           # kind -> skip until the map clock resets
        self._map_special_stats = {}
        self._map_v10_full_search = False
        self._accel_retry_until = 0.0
        self._map_accel_retry_until = 0.0
        self._map_timer_pause_until = 0.0
        self._map_mission_accel_retry_until = 0.0
        self._map_mission_grab_pause_until = 0.0
        self._grab_timer_saw_number = False

    def report(self, kind, value):
        if kind in ("log", "log_skill3", "log_autoplay", "research", "click") and not self.debug_logging:
            return
        self.events.put((kind, value))

    def _adjust_window(self, force=False):
        """Move the game window up and back to where it was."""
        if not force and not self.adjust_game_window:
            return
        found = capture.find_game_window()
        if not found or capture.is_minimized(found[0]):
            self.report("log", "Adjust: Firestone window not found")
            return
        if capture.nudge_window(found[0], dy=-ADJUST_PIXELS, hold=ADJUST_HOLD_SECONDS):
            self.report("log", f"Adjust: moved the game {ADJUST_PIXELS} px up and back")
        else:
            self.report("log", "Adjust: could not move the game window")

    def _slide_map(self, x, y, dx, dy=0):
        win, img = self._snapshot()
        if win is None:
            self.report("log", "Slide: Firestone window not readable")
            return
        x1, y1 = x + dx, y + dy
        if not capture.is_point_visible(win, x, y):
            self.report("log", "Slide: point covered by another window")
            return
        sx0, sy0 = win.to_screen(x, y)
        sx1, sy1 = win.to_screen(x1, y1)
        pause = 0.2 if dy else 0.0
        if capture.drag_and_return(
                sx0, sy0, sx1, sy1, abort_if_moved=False,
                pause_before=pause, smooth=bool(dy)):
            self._note_action()
            self.report("log", f"Slide: ({x},{y}) -> ({x1},{y1})")
        else:
            self.report("log", "Slide: drag failed")

    def _resize_client_to(self, hwnd, width, height):
        if not capture.resize_client(hwnd, width, height):
            return None
        time.sleep(0.25)
        return capture.client_geometry(hwnd)

    def _fix_window_size(self, hwnd=None, win=None):
        """Resize the game so the picture is 1280x800 (title bar sits outside that)."""
        w, h = upgrades.GAME_SIZE
        if hwnd is None:
            found = capture.find_game_window()
            if not found or capture.is_minimized(found[0]):
                self.report("log", "Fix window: Firestone window not found")
                return False
            hwnd, title = found
            win = capture.client_geometry(hwnd, title)
        if win is None:
            self.report("log", "Fix window: could not read Firestone window")
            return False
        title = (win.title or "").strip() or "Firestone"
        before = f"{win.width}x{win.height}"
        if _size_ok(win.width, win.height):
            self.report("log", f"Fix window: already {before} (want {w}x{h})")
            return True
        self._next_resize_attempt = time.monotonic() + OPEN_RETRY_SECONDS

        def try_target(label):
            after = self._resize_client_to(hwnd, w, h)
            if after is None:
                self.report("log", f"Fix window: {label} could not resize")
                return False
            size = f"{after.width}x{after.height}"
            if _size_ok(after.width, after.height):
                self.report("log", f"Fix window: {label} {title} {before} -> {size}")
                return True
            self.report("log", f"Fix window: {label}, now {size}, still needs {w}x{h}")
            return False

        if try_target("resized"):
            return True
        self.report("log", "Fix window: adjust once and retry")
        capture.nudge_window(hwnd, dy=-ADJUST_PIXELS, hold=ADJUST_HOLD_SECONDS)
        if try_target("after adjust"):
            return True
        bw, bh = BOUNCE_SIZE
        self.report("log", f"Fix window: bouncing through {bw}x{bh}")
        bounced = self._resize_client_to(hwnd, bw, bh)
        bounce = f"{bounced.width}x{bounced.height}" if bounced else "unknown"
        self.report("log", f"Fix window: bounce is {bounce}")
        time.sleep(0.3)
        if try_target("after bounce"):
            return True
        return False

    def run(self):
        while not self.stopped.is_set():
            try:
                self._maybe_park_cursor()
                delay = self.tick()
            except Exception as exc:
                self.report("status", f"Error: {exc}")
                delay = 2.0
            self.stopped.wait(max(0.01, delay))

    def _maybe_park_cursor(self):
        """Mouse still for X minutes: move it to game (0, 0) so no hover tooltip covers a timer."""
        now = time.monotonic()
        pos = capture.cursor_pos()
        if pos != self._park_pos:
            self._park_pos = pos
            self._park_since = now
            return
        if not self.park_cursor_on:
            return
        try:
            mins = max(1, int(self.park_cursor_mins or 5))
        except (TypeError, ValueError):
            mins = 5
        if now - self._park_since < mins * 60:
            return
        self._park_since = now
        found = capture.find_game_window()
        if not found or capture.is_minimized(found[0]):
            return
        win = capture.client_geometry(*found)
        if win is None:
            return
        target = win.to_screen(*SAFE_CURSOR_POS)
        if pos == target:
            return
        capture.move_cursor(*target)
        self._park_pos = self._last_cursor = capture.cursor_pos()
        self.report("log", f"Mouse still {mins} min, moved to safe location {SAFE_CURSOR_POS}")

    def _request_icon_scan(self):
        """Hunt battle-icons on the next tick, then resume the normal interval."""
        self._next_icon_scan = 0.0
        self._next_icon_scan_p1 = 0.0
        self._next_icon_scan_p2 = 0.0

    def _skill3_interval(self):
        """Seconds between skill-3 clicks, or None if that click is off."""
        if not self.skill3_on:
            return None
        try:
            return max(0.1, float(self.skill3_every_seconds or 15))
        except (TypeError, ValueError):
            return 15.0

    def _upgrade_interval(self):
        if self.upgrade_every_on:
            try:
                return max(0.1, float(self.upgrade_every_seconds or UPGRADE_IDLE_SECONDS))
            except (TypeError, ValueError):
                return UPGRADE_IDLE_SECONDS
        return UPGRADE_IDLE_SECONDS

    def _idle_delay(self):
        """Wait until the next icon or upgrade check."""
        now = time.monotonic()
        due = []
        if self._hunting_group(1):
            due.append(self._next_icon_scan_p1)
        if self._hunting_group(2):
            due.append(self._next_icon_scan_p2)
        if self.upgrades_on.is_set():
            due.append(self._next_upgrade_check)
            if self._skill3_interval() is not None:
                due.append(self._next_skill3_click)
        if self.autoplay_on.is_set():
            due.append(self._next_level_check)
            if self.autoplay_empower_on:
                if self._empower_until is not None:
                    remain = self._empower_until - now
                    due.append(now + (0.25 if remain <= 60 else 1.0))
                else:
                    due.append(self._next_temple_check)
            if self._push_more_until is not None:
                due.append(self._push_more_until)
        if self._accel_active() and self.research_slots:
            wall = time.time()
            wait = min(s["ends_at"] - ACCEL_FREE_SECONDS - wall for s in self.research_slots)
            due.append(now + max(0.0, wait))
        if self._map_accel_active():
            if self.map_accel_ends_at:
                wait = self.map_accel_ends_at - ACCEL_FREE_SECONDS - time.time()
                due.append(now + max(0.0, wait))
            else:
                wake = max(self._map_accel_retry_until, self._map_timer_pause_until)
                due.append(now + max(0.0, wake - now))
        if self._map_mission_accel_active():
            pause = max(
                0.0,
                self._map_mission_accel_retry_until - now,
                self._map_mission_grab_pause_until - now,
            )
            if pause > 0:
                due.append(now + pause)
            elif self._map_mission_timer_known() and not self._map_mission_expired():
                wait = self.map_mission_ends_at - ACCEL_FREE_SECONDS - time.time()
                due.append(now + max(0.0, wait))
            elif not self.map_mission_empty:
                due.append(now)
        if self.dailies_on.is_set():
            clock_wait = self._seconds_until_next_dailies_clock()
            if clock_wait is not None:
                due.append(now + clock_wait)
        if self.dailies_check_requested.is_set():
            due.append(now)
        if self.startup_check_requested.is_set():
            due.append(now)
        if self.full_map_search_requested.is_set():
            due.append(now)
        if not due:
            return IDLE_SECONDS
        return max(POLL_SECONDS, min(due) - now)

    def _finish_idle(self, on_battle):
        self.report("status", self._idle_status(on_battle))
        return self._idle_delay()

    def _idle_pause_len(self):
        if self.idle_pause_on:
            try:
                return max(0.1, float(self.idle_pause_seconds))
            except (TypeError, ValueError):
                return 5.0
        return USER_MOUSE_PAUSE_SECONDS

    def _track_user_input(self):
        pos = capture.cursor_pos()
        moved = pos != self._last_cursor
        self._last_cursor = pos
        used = moved
        if self.idle_pause_on:
            used = used or capture.mouse_buttons_down() or capture.keyboard_used()
        if used:
            self._user_busy_until = time.monotonic() + self._idle_pause_len()

    def _user_is_busy(self):
        self._track_user_input()
        return time.monotonic() < self._user_busy_until

    def _user_busy_message(self, context=None):
        if self.idle_pause_on:
            wait = "waiting for you to stop using the mouse or keyboard"
        else:
            wait = "waiting for you to stop moving the mouse"
        if context:
            return f"{context[0].upper() + context[1:]}, {wait}"
        return wait[0].upper() + wait[1:]

    def _snapshot(self):
        """Return (win, img), or (None, reason) when the game can't be read."""
        found = capture.find_game_window()
        if not found:
            return None, "Firestone window not found"
        hwnd, title = found
        if capture.is_minimized(hwnd):
            return None, "Firestone is minimized"
        win = capture.client_geometry(hwnd, title)
        if win is None:
            return None, "could not read Firestone window"
        if not _size_ok(win.width, win.height):
            w, h = upgrades.GAME_SIZE
            if (self.auto_resize and time.monotonic() >= self._next_resize_attempt
                    and self._fix_window_size(hwnd, win)):
                win = capture.client_geometry(hwnd, title)
            if win is None or not _size_ok(win.width, win.height):
                if win is not None:
                    return None, f"game is {win.width}x{win.height}, needs {w}x{h} windowed"
                return None, f"game needs {w}x{h} windowed"
        img = capture.grab_client(win)
        self.last_image = img
        return win, img

    def _idle_status(self, on_battle):
        parts = []
        if self.research_on.is_set():
            parts.append("watching for research")
        if self.mapping_on.is_set():
            parts.append("watching for map missions")
        if self.expedition_on.is_set():
            parts.append("watching for expeditions")
        if self.guardian_on.is_set():
            parts.append("watching for guardian")
        if self.engineer_on.is_set():
            parts.append("watching for engineer")
        if self.tank_on.is_set():
            remain = self.tank_skip_until - time.time()
            if remain > 0:
                parts.append(f"tank skipped ({_fmt_span(remain)})")
            else:
                parts.append("watching for tank")
        if self.awaken_on.is_set():
            parts.append("watching for awaken")
        if self.pickaxe_on.is_set():
            parts.append("watching for pickaxe")
        if self.quest_log_on.is_set():
            parts.append("watching for quest log")
        if self.blessing_on.is_set():
            parts.append("watching for blessing")
        if self.chaos_rift_on.is_set():
            parts.append("watching for chaos rift")
        if self.chaos_rift_market_on.is_set():
            parts.append("watching for chaos rift market")
        if self.tome_on.is_set():
            parts.append("watching for tome")
        if self.alchemy_on.is_set():
            parts.append("watching for alchemy")
        if self.oracle_on.is_set():
            parts.append("watching for oracle")
        if self.pirates_price_on.is_set():
            remain = self.pirates_price_skip_until - time.time()
            if remain > 0:
                parts.append(f"pirate's price skipped ({_fmt_span(remain)})")
            else:
                parts.append("watching for pirate's price")
        if self.dailies_on.is_set():
            parts.append("watching for dailies")
        if self.autoplay_on.is_set():
            if self._empower_until is not None:
                parts.append(f"empower in {self._empower_countdown_label()}")
            elif self._push_more_until is not None:
                parts.append(f"push more in {self._push_more_countdown_label()}")
            elif self._empower_crystal_before_target:
                parts.append("temple crystal up, waiting for the level stop")
            elif self._empower_wait_gap:
                parts.append("waiting for the temple icon")
            elif self.autoplay_empower_on:
                parts.append("watching for temple crystal")
            if self._level_locked:
                parts.append(f"holding at level {self.autoplay_stop_level}")
            elif self._stuck_reached:
                parts.append(f"stuck at level {self.autoplay_stuck_level}")
            elif self.autoplay_stuck_on:
                parts.append("watching for a stuck campaign level")
            else:
                parts.append("watching campaign level")
        if self.upgrades_on.is_set():
            parts.append("waiting for green upgrades" if on_battle else "upgrades wait for the battle screen")
        return ", ".join(parts).capitalize() if parts else "Idle"

    def _mark_bad_icon(self, kind, icon):
        self._bad_icons.append((kind, icon[0], icon[1], time.monotonic() + BAD_ICON_SECONDS))

    def _is_bad_icon(self, kind, icon):
        now = time.monotonic()
        self._bad_icons = [b for b in self._bad_icons if b[3] > now]
        return any(b[0] == kind and abs(b[1] - icon[0]) < 24 and abs(b[2] - icon[1]) < 24
                   for b in self._bad_icons)

    def _same_point(self, a, b, dist=28):
        return a and b and abs(a[0] - b[0]) < dist and abs(a[1] - b[1]) < dist

    def _hunting_battle_icons(self):
        return self._hunting_group(1) or self._hunting_group(2)

    def _icon_kind_flags(self):
        return (
            ("research", self.research_on),
            ("map", self.mapping_on),
            ("expedition", self.expedition_on),
            ("guardian", self.guardian_on),
            ("engineer", self.engineer_on),
            ("tank", self.tank_on),
            ("awaken", self.awaken_on),
            ("pickaxe", self.pickaxe_on),
            ("quest_log", self.quest_log_on),
            ("blessing", self.blessing_on),
            ("chaos_rift", self.chaos_rift_on),
            ("chaos_rift_market", self.chaos_rift_market_on),
            ("tome", self.tome_on),
            ("alchemy", self.alchemy_on),
            ("oracle", self.oracle_on),
            ("pirates_price", self.pirates_price_on),
        )

    def _icon_group(self, kind):
        try:
            group = int(self.icon_priority.get(kind, 1) or 1)
        except (TypeError, ValueError):
            group = 1
        return 2 if group == 2 else 1

    def _hunting_group(self, group):
        return any(flag.is_set() and self._icon_group(kind) == group
                   for kind, flag in self._icon_kind_flags())

    def _icon_scan_interval(self, group):
        seconds = self.icon_scan_p1_seconds if group == 1 else self.icon_scan_p2_seconds
        fallback = ICON_SCAN_P1_SECONDS if group == 1 else ICON_SCAN_P2_SECONDS
        try:
            return max(0.1, float(seconds or fallback))
        except (TypeError, ValueError):
            return fallback

    def _want_kind(self, kind, group):
        return group is None or self._icon_group(kind) == group

    def _priority_icon(self, img, group=None):
        """Research first, then map, expedition, guardian, engineer, tank, awaken, pickaxe, quest log, blessing, chaos rift, chaos rift market, tome, alchemy, oracle, pirate's price. Only hunt battle icons whose toggle is on."""
        map_icon = mapping.find_map_icon(img) if self.mapping_on.is_set() or self.research_on.is_set() else None
        if self._want_kind("research", group) and self.research_on.is_set():
            icon = research.find_research_icon(img, self.research_strictness)
            if icon and self._same_point(icon, map_icon):
                icon = None
            if icon and not self._is_bad_icon("research", icon):
                return "research", icon
        if self._want_kind("map", group) and self.mapping_on.is_set():
            if map_icon and not self._is_bad_icon("map", map_icon):
                return "map", map_icon
        if self._want_kind("expedition", group) and self.expedition_on.is_set():
            icon = expedition.find_expedition_icon(img)
            if icon and self._same_point(icon, map_icon):
                icon = None
            if icon and not self._is_bad_icon("expedition", icon):
                return "expedition", icon
        if self._want_kind("guardian", group) and self.guardian_on.is_set():
            icon = guardian.find_guardian_icon(
                img, mode=self.guardian_icon_mode, custom_path=self.guardian_icon_path)
            if icon and not self._is_bad_icon("guardian", icon):
                return "guardian", icon
        if self._want_kind("engineer", group) and self.engineer_on.is_set():
            icon = engineer.find_engineer_icon(img)
            if icon and not self._is_bad_icon("engineer", icon):
                return "engineer", icon
        if (self._want_kind("tank", group) and self.tank_on.is_set()
                and time.time() >= self.tank_skip_until):
            icon = tank.find_tank_icon(img)
            if icon and not self._is_bad_icon("tank", icon):
                return "tank", icon
        if self._want_kind("awaken", group) and self.awaken_on.is_set():
            icon = awaken.find_awaken_icon(img)
            if icon and not self._is_bad_icon("awaken", icon):
                return "awaken", icon
        if self._want_kind("pickaxe", group) and self.pickaxe_on.is_set():
            icon = pickaxe.find_pickaxe_icon(img)
            if icon and not self._is_bad_icon("pickaxe", icon):
                return "pickaxe", icon
        if self._want_kind("quest_log", group) and self.quest_log_on.is_set():
            icon = quest_log.find_quest_log_icon(img)
            if icon and not self._is_bad_icon("quest_log", icon):
                return "quest_log", icon
        if self._want_kind("blessing", group) and self.blessing_on.is_set():
            icon = blessing.find_blessing_icon(img)
            if icon and not self._is_bad_icon("blessing", icon):
                return "blessing", icon
        if self._want_kind("chaos_rift", group) and self.chaos_rift_on.is_set():
            icon = chaos_rift.find_chaos_rift_icon(img)
            if icon and not self._is_bad_icon("chaos_rift", icon):
                return "chaos_rift", icon
        if self._want_kind("chaos_rift_market", group) and self.chaos_rift_market_on.is_set():
            icon = chaos_rift_market.find_chaos_rift_market_icon(img)
            if icon and not self._is_bad_icon("chaos_rift_market", icon):
                return "chaos_rift_market", icon
        if self._want_kind("tome", group) and self.tome_on.is_set():
            icon = tome.find_tome_icon(img)
            if icon and not self._is_bad_icon("tome", icon):
                return "tome", icon
        if self._want_kind("alchemy", group) and self.alchemy_on.is_set():
            icon = alchemy.find_alchemy_icon(img)
            if icon and not self._is_bad_icon("alchemy", icon):
                return "alchemy", icon
        if self._want_kind("oracle", group) and self.oracle_on.is_set():
            icon = oracle.find_oracle_icon(img)
            if icon and not self._is_bad_icon("oracle", icon):
                return "oracle", icon
        if (self._want_kind("pirates_price", group) and self.pirates_price_on.is_set()
                and time.time() >= self.pirates_price_skip_until):
            icon = pirates_price.find_pirates_price_icon(img)
            if icon and not self._is_bad_icon("pirates_price", icon):
                return "pirates_price", icon
        return None, None

    def _find_close(self, img):
        """Orange X on a full screen (map, research, tavern, …) or a popup."""
        if expedition.is_expedition_screen(img):
            close = expedition.find_close_button(img)
            if close:
                return close
        return (mapping.find_close_button(img)
                or research.find_close_button(img)
                or dailies.find_close_button(img)
                or alchemy.find_close_button(img)
                or scarab_chest.find_close_button(img)
                or oracle_gift.find_close_button(img)
                or oracle.find_close_button(img)
                or pirates_price.find_close_button(img)
                or mapping.find_popup_close(img)
                or research.find_popup_close(img))

    def _opened_name(self, img):
        """Title on a wrong screen, e.g. Tavern, or None."""
        if mapping.is_map_screen(img):
            return "the map"
        if research.is_research_screen(img):
            return "research"
        if expedition.is_expedition_screen(img):
            return "Guild expeditions"
        if expedition.is_temple_screen(img):
            return "Temple of Eternals"
        if alchemy.is_alchemy_screen(img):
            return "Alchemy"
        if engineer.is_engineer_screen(img):
            return "Engineer"
        if tank.is_tank_screen(img):
            return "Tank"
        if awaken.is_awaken_screen(img):
            return "Awaken"
        if pickaxe.is_pickaxe_screen(img):
            return "Pickaxe"
        if quest_log.is_quest_log_screen(img):
            return "Quest log"
        if swords.is_arena_screen(img) or swords.is_result_screen(img):
            return "Swords"
        if blessing.is_blessing_screen(img):
            return "Blessing"
        if chaos_rift.is_chaos_rift_screen(img):
            return "Chaos Rift"
        if chaos_rift_market.is_chaos_rift_market_screen(img):
            return "Chaos Rift Market"
        if tome.is_tome_screen(img):
            return "Tome"
        if scarab_chest.is_scarab_chest_screen(img):
            return "Scarab Chest"
        if oracle.is_oracle_screen(img):
            return "Oracle"
        if pirates_price.is_pirates_price_screen(img):
            return "Pirate's Price"
        if oracle_gift.is_oracle_gift_screen(img):
            return "Oracle gift"
        if dailies.is_daily_rewards_screen(img):
            return "Daily Rewards"
        if dailies.is_chest_screen(img):
            return "Scarab Chest"
        if dailies.is_scarab_token_screen(img):
            return "Scarab Free Token"
        if dailies.is_scarab_screen(img):
            return "Scarab"
        if dailies.is_gift_screen(img):
            return "Daily gift"
        if dailies.is_beer_screen(img):
            return "Beer"
        if dailies.is_meteorite_screen(img):
            return "Meteorite"
        if dailies.is_crystal_screen(img):
            return "Crystal"
        try:
            for text, _ in ocr.read_lines(img, (280, 0, 1000, 90)):
                name = text.strip()
                if 4 <= len(name) <= 32:
                    return name
        except Exception:
            pass
        return None

    def _return_to_battle(self, label, kind=None, icon=None):
        """If a wrong place opened, click X and get back to battle."""
        _, img = self._snapshot()
        if isinstance(img, str) or img is None:
            return False
        if _on_battle_hud(img):
            return True
        name = self._opened_name(img)
        close = self._find_close(img)
        where = name or "wrong screen"
        if not close:
            self.report("log", f"{label}: opened {where}, no close button")
            self._failsafe_recover(f"opened {where}, no close button")
            return False
        self.report("log", f"{label}: opened {where}, closing with X")
        if kind and icon:
            self._mark_bad_icon(kind, icon)
        if not self._step_click(close, "close button"):
            return False
        back, _ = self._wait_for(_on_battle_hud, 5)
        if back is not None:
            self.report("log", f"{label}: back on the battle screen")
            self._request_icon_scan()
            return True
        self.report("log", f"{label}: could not get back to the battle screen")
        self._failsafe_recover("could not get back to the battle screen")
        return False

    def _try_run_battle_icon(self, win, img, on_battle, group=None):
        """Run one battle-icon flow if an icon is showing. True if a flow ran."""
        hunting = self._hunting_group(group) if group in (1, 2) else self._hunting_battle_icons()
        if img is None or isinstance(img, str) or not hunting:
            return False
        if (self._want_kind("expedition", group) and self.expedition_on.is_set()
                and expedition.is_expedition_screen(img)):
            self._run_expedition(win, None)
            return True
        # Upgrade button is hidden while the upgrades panel is open; the left icon
        # stack stays. Skill 3 already treats that as a valid HUD.
        column_visible = on_battle or upgrades.panel_open(upgrades.find_buttons(img))
        if column_visible:
            kind, icon = self._priority_icon(img, group)
            if kind:
                self._run_priority(win, kind, icon)
                return True
            return False
        if self.expedition_on.is_set():
            icon = expedition.find_expedition_icon(img)
            if icon and not self._is_bad_icon("expedition", icon):
                self._run_expedition(win, icon)
                return True
        return False

    def _try_icons_first(self, win, img, on_battle, group=None):
        """Hunt a battle icon now. True if a flow ran (caller should return)."""
        hunting = self._hunting_group(group) if group in (1, 2) else self._hunting_battle_icons()
        if not hunting:
            return False
        if self._try_run_battle_icon(win, img, on_battle, group):
            self._request_icon_scan()
            return True
        return False

    def _run_priority(self, win, kind, icon):
        if kind == "research":
            if self.research_on.is_set():
                self._run_research(win, icon)
        elif kind == "map":
            if self.mapping_on.is_set():
                self._run_mapping(win, icon)
        elif kind == "expedition":
            if self.expedition_on.is_set():
                self._run_expedition(win, icon)
        elif kind == "guardian":
            if self.guardian_on.is_set():
                self._run_guardian(win, icon)
        elif kind == "engineer":
            if self.engineer_on.is_set():
                self._run_engineer(win, icon)
        elif kind == "tank":
            if self.tank_on.is_set():
                self._run_tank(win, icon)
        elif kind == "awaken":
            if self.awaken_on.is_set():
                self._run_awaken(win, icon)
        elif kind == "pickaxe":
            if self.pickaxe_on.is_set():
                self._run_pickaxe(win, icon)
        elif kind == "quest_log":
            if self.quest_log_on.is_set():
                self._run_quest_log(win, icon)
        elif kind == "blessing":
            if self.blessing_on.is_set():
                self._run_blessing(win, icon)
        elif kind == "chaos_rift":
            if self.chaos_rift_on.is_set():
                self._run_chaos_rift(win, icon)
        elif kind == "chaos_rift_market":
            if self.chaos_rift_market_on.is_set():
                self._run_chaos_rift_market(win, icon)
        elif kind == "tome":
            if self.tome_on.is_set():
                self._run_tome(win, icon)
        elif kind == "alchemy":
            if self.alchemy_on.is_set():
                self._run_alchemy(win, icon)
        elif kind == "oracle":
            if self.oracle_on.is_set():
                self._run_oracle(win, icon)
        elif kind == "pirates_price":
            if self.pirates_price_on.is_set():
                self._run_pirates_price(win, icon)

    def _unlock_level_scan(self):
        """Resume HUD level reads after Automatic Play is flipped, or after empower later."""
        self._level_locked = False
        self._next_level_check = 0.0
        self._stuck_last = None
        self._stuck_count = 0
        self._stuck_since = None
        self._stuck_reached = False
        self._stuck_first_pending = False
        self._push_more_until = None

    def _arm_stuck_first_check(self):
        """On autoplay ON: compare the first HUD level to the last recorded stuck level."""
        self._stuck_first_pending = bool(
            self.autoplay_stuck_on and not self.autoplay_stop_on
            and int(self.autoplay_stuck_level or 0) > 0)

    def _level_read_failed(self, suffix=""):
        why = last_level_ocr_dump()
        msg = f"Automatic Play: could not read the campaign level{suffix}"
        self.report("log_autoplay" if not suffix else "log", f"{msg} ({why})")
        if self.advanced_logging:
            self.report("status", f"{msg} ({why})")

    def _capture_play_level(self, img, log_change=True):
        """(level, box), None if unreadable, or False when the number is below 11."""
        found = read_campaign_level(img)
        if found is None:
            return None
        level, box = found
        if level < 11:
            self.report("log_autoplay", "Automatic Play: level too low")
            return False
        if level != self.campaign_level:
            self.campaign_level = level
            if log_change:
                self.report("log", f"Automatic Play: level {level}")
        else:
            self.campaign_level = level
        self.report("level", level)
        return level, box

    def _refresh_play_snapshot(self):
        snap = self._snapshot()
        if snap[0] is None:
            return None, None
        return snap

    def _read_level_twice(self, win, img, first=None, suffix=""):
        """Two OCR passes must agree before back-arrow or hold. Returns (level, box, win, img) or None."""
        if first is None:
            first = self._capture_play_level(img)
            if first is None:
                self._level_read_failed(suffix)
                return None
            if first is False:
                return None
        level1, _ = first
        self.stopped.wait(0.2)
        win, img = self._refresh_play_snapshot()
        if win is None:
            return None
        second = self._capture_play_level(img)
        if second is None:
            self._level_read_failed(f"{suffix} (confirm)")
            return None
        if second is False:
            return None
        level2, box2 = second
        if level2 != level1:
            self.report("log", f"Automatic Play: {level1} vs {level2}, not confirmed")
            return None
        return level2, box2, win, img

    def _push_mode_on(self):
        """Push more is the resume-campaign action used after a farm."""
        return bool(
            self.autoplay_push_more_on and self.autoplay_stuck_on and not self.autoplay_stop_on
        )

    def _reset_empower_after_level_jump(self, previous, level, win):
        """A confirmed jump of more than STUCK_NEAR_LAST clears a running countdown.

        Push more, when that option is on, starts again in the same step.
        Empower being on does not by itself require the crystal to leave and return.
        A gap that is already waiting is left as it is, including a crystal seen earlier.
        """
        countdown = self._empower_until is not None
        push = self._push_mode_on()
        if not countdown and not push and not self._empower_wait_gap:
            return
        bits = [f"level jumped from {previous} to {level}"]
        if countdown:
            bits.append("empower timer reset")
        if push:
            bits.append("automatic play push activated")
        msg = "Automatic Play: " + ", ".join(bits)
        if countdown:
            self._arm_empower_icon_wait(msg)
            self._cancel_empower_wait()
        else:
            self.report("log", msg)
        if push and win is not None:
            self._run_push_more(win)

    def _read_play_level(self, win, img):
        previous = self.campaign_level
        found = self._capture_play_level(img, log_change=False)
        if found is False:
            return
        if found is None:
            if not self._scanning_play_level():
                return
            self._level_read_failed()
            self._stuck_last = None
            self._stuck_count = 0
            self._stuck_since = None
            return
        level, box = found
        if previous is not None and abs(int(level) - int(previous)) > STUCK_NEAR_LAST:
            confirmed = self._read_level_twice(win, img, first=found, suffix=" after level jump")
            if confirmed is None:
                self.campaign_level = previous
                self.report("level", previous)
                return
            level, box, win, img = confirmed
            if abs(int(level) - int(previous)) > STUCK_NEAR_LAST:
                self._reset_empower_after_level_jump(previous, level, win)
        if not self._scanning_play_level():
            return
        if self.autoplay_stuck_on and not self.autoplay_stop_on:
            self._maybe_stuck_back(win, img, level, box)
            return
        stop = int(self.autoplay_stop_level or 0)
        if not self.autoplay_stop_on or stop <= 0 or level <= stop:
            self.report("log_autoplay", f"Automatic Play: level {level}")
            return
        confirmed = self._read_level_twice(win, img, first=(level, box))
        if confirmed is None:
            return
        level, box, win, img = confirmed
        self._maybe_stop_at_level(win, img, level, box)

    def _click_level_back(self, win):
        for _ in range(8):
            if not self.autoplay_on.is_set() or self.stopped.is_set():
                return None
            if self._click(
                win, LEVEL_BACK_CLICK[0], LEVEL_BACK_CLICK[1],
                "level back arrow", "Automatic Play", wait_for_user=False,
            ):
                return True
            self.stopped.wait(0.15)
            win, img = self._refresh_play_snapshot()
            if win is None:
                return None
        return False

    def _begin_stay(self, stop, img=None):
        self._level_locked = True
        self._release_preseen_crystal(img, include_visible=False)
        self.report("log", f"Automatic Play: staying at level {stop}")

    def _set_stuck_level(self, value):
        try:
            value = min(99999, max(0, int(value)))
        except (TypeError, ValueError):
            return
        self.autoplay_stuck_level = value
        self.report("stuck_level", value)

    def _stuck_push_needed(self):
        try:
            return max(1, min(99, int(self.autoplay_stuck_push or STUCK_SAME_READS)))
        except (TypeError, ValueError):
            return STUCK_SAME_READS

    def _accept_nearby_stuck(self, win, img, level, box):
        """First level after autoplay ON is within STUCK_NEAR_LAST of last stuck: keep it, skip back, look for empower."""
        last = int(self.autoplay_stuck_level or 0)
        if last <= 0 or abs(int(level) - last) > STUCK_NEAR_LAST:
            return False
        confirmed = self._read_level_twice(win, img, first=(level, box))
        if confirmed is None:
            return False
        level, box, win, img = confirmed
        if abs(int(level) - last) > STUCK_NEAR_LAST:
            return False
        self._set_stuck_level(level)
        self._stuck_last = level
        self._stuck_count = 0
        self._stuck_since = None
        self._stuck_reached = True
        self.report(
            "log",
            f"Automatic Play: level {level} is within {STUCK_NEAR_LAST} of last stuck {last}, "
            f"new stuck {level}, looking for empower",
        )
        self._release_preseen_crystal(img, include_visible=False)
        return True

    def _maybe_stuck_back(self, win, img, level, box):
        """After X identical 15s reads, record the stuck level and click back Y times."""
        if not self.autoplay_stuck_on or self.autoplay_stop_on or self._stuck_reached:
            return
        if self._stuck_first_pending:
            self._stuck_first_pending = False
            if self._crystal_hold_blocks_shortcut(img):
                self._stuck_last = level
                self._stuck_count = 1
                self._stuck_since = time.monotonic()
                self.report(
                    "log",
                    "Automatic Play: temple crystal still up, confirming stuck before the next empower",
                )
                return
            if self._accept_nearby_stuck(win, img, level, box):
                return
        now = time.monotonic()
        need = self._stuck_push_needed()
        if level == self._stuck_last:
            self._stuck_count = min(self._stuck_count + 1, need)
            if self._stuck_since is None:
                self._stuck_since = now
        else:
            self._stuck_last = level
            self._stuck_count = 1
            self._stuck_since = now
        self.report(
            "log_autoplay",
            f"Automatic Play: level {level} ({self._stuck_count}/{need})",
        )
        if self._stuck_count < need:
            return
        self._stuck_count = 0
        self._stuck_since = None
        confirmed = self._read_level_twice(win, img, first=(level, box))
        if confirmed is None:
            return
        stuck_at, _, win, img = confirmed
        if stuck_at != level:
            self._stuck_last = stuck_at
            self._stuck_count = 1
            self._stuck_since = time.monotonic()
            return
        backs = max(0, min(LEVEL_BACK_MAX_CLICKS, int(self.autoplay_stuck_back or 0)))
        self._set_stuck_level(stuck_at)
        self.report(
            "log",
            f"Automatic Play: stuck at {stuck_at} x{need}, back {backs}",
        )
        current = stuck_at
        clicks = 0
        while clicks < backs:
            if clicks >= LEVEL_BACK_MAX_CLICKS:
                self.report("log", f"Automatic Play: still {current} after {clicks} back-arrow clicks")
                break
            if not self.autoplay_on.is_set() or self.stopped.is_set():
                return
            clicked = self._click_level_back(win)
            if clicked is None:
                return
            if not clicked:
                self.report("log", "Automatic Play: back arrow click missed")
                break
            clicks += 1
            self.stopped.wait(LEVEL_BACK_PAUSE)
            win, img = self._refresh_play_snapshot()
            if win is None:
                return
            confirmed = self._read_level_twice(win, img, suffix=" after stuck arrow")
            if confirmed is None:
                break
            current, _, win, img = confirmed
        self._stuck_last = current
        self._stuck_count = 0
        self._stuck_since = time.monotonic()
        self._stuck_reached = True
        self._release_preseen_crystal(img, include_visible=True)
        self.report("log", f"Automatic Play: marked stuck level {stuck_at}, now {current}")
        self.report("level", current)

    def _maybe_stop_at_level(self, win, img, level, box):
        if not self.autoplay_stop_on:
            return
        stop = int(self.autoplay_stop_level or 0)
        if stop <= 0 or level <= stop:
            return
        if level - stop > LEVEL_BACK_MAX_CLICKS:
            self.report("log", f"Automatic Play: ignoring implausible level {level} (stop {stop})")
            return
        current = level
        clicks = 0
        while current > stop:
            if clicks >= LEVEL_BACK_MAX_CLICKS:
                self.report("log", f"Automatic Play: still {current} after {clicks} back-arrow clicks")
                return
            if not self.autoplay_on.is_set() or self.stopped.is_set():
                return
            self.report("log", f"Automatic Play: {current} > stop {stop}, clicking back arrow")
            clicked = self._click_level_back(win)
            if clicked is None:
                return
            if not clicked:
                self.report("log", "Automatic Play: back arrow click missed")
                return
            clicks += 1
            self.stopped.wait(LEVEL_BACK_PAUSE)
            win, img = self._refresh_play_snapshot()
            if win is None:
                return
            confirmed = self._read_level_twice(win, img, suffix=" after arrow")
            if confirmed is None:
                return
            current, _, win, img = confirmed
            if current - stop > LEVEL_BACK_MAX_CLICKS:
                self.report("log", f"Automatic Play: ignoring implausible level {current} (stop {stop})")
                return
            if current < stop:
                self.report("log", f"Automatic Play: level {current} is below stop {stop} after arrow")
                return
        if current != stop or clicks < 1:
            return
        confirmed = self._read_level_twice(win, img, suffix=" before stay")
        if confirmed is None or confirmed[0] != stop:
            return
        self._begin_stay(stop, confirmed[3])

    def _empower_countdown_label(self):
        """Minutes only while a countdown is running. Otherwise waiting, or none."""
        if self._empower_until is None:
            return "waiting" if self.autoplay_empower_on else "none"
        remain = self._empower_until - time.monotonic()
        if remain <= 0:
            return "0:00"
        if remain <= 60:
            return f"0:{int(remain):02d}"
        rounded = int((remain + 29) // 30) * 30
        mins, secs = divmod(rounded, 60)
        return f"{mins}:{secs:02d}"

    def _push_empower_label(self):
        label = self._empower_countdown_label()
        if label != self._empower_shown:
            self._empower_shown = label
            self.report("empower", label)

    def _drop_empower_icon_wait(self):
        """Allow the next crystal, even one already on screen, to start a countdown."""
        self._empower_wait_gap = False
        self._empower_icon_absent = False
        self._empower_absent_reads = 0
        self._empower_hold_logged = False

    def _arm_empower_icon_wait(self, why):
        """After empower, the next countdown needs the crystal to leave and come back."""
        self._empower_wait_gap = True
        self._empower_icon_absent = False
        self._empower_absent_reads = 0
        self._empower_hold_logged = False
        self._empower_crystal_before_target = False
        self._next_temple_check = 0.0
        self.report("log", why)

    def _crystal_visible(self, img):
        return (
            img is not None and not isinstance(img, str)
            and bool(temple.find_temple_icon(img))
        )

    def _note_crystal_before_target(self, img):
        """Crystal showed while stop/stuck was not reached yet. It still counts once they are."""
        if (self._empower_target_reached() or self._empower_crystal_before_target
                or self._stuck_first_pending):
            return
        if not self._crystal_visible(img):
            return
        self._empower_crystal_before_target = True
        self.report(
            "log",
            "Automatic Play: temple crystal found before the level stop, "
            "it will count once that stop is reached",
        )

    def _crystal_hold_blocks_shortcut(self, img):
        """Don't treat the post-empower screen as a new stuck while that same crystal is up.

        The next real stuck count can still start the countdown.
        """
        if not self.autoplay_empower_on or not self._empower_wait_gap:
            return False
        if (self._empower_until is not None or self._empower_icon_absent
                or self._empower_crystal_before_target):
            return False
        return self._crystal_visible(img)

    def _release_preseen_crystal(self, img=None, include_visible=False):
        """A crystal seen before this stop may start the countdown."""
        seen = self._empower_crystal_before_target
        visible = self._crystal_visible(img)
        if not seen and visible and (include_visible or self._empower_icon_absent):
            seen = True
        self._empower_crystal_before_target = False
        if seen and self._empower_until is None and self._empower_wait_gap:
            self._drop_empower_icon_wait()
            self.report(
                "log",
                "Automatic Play: counting the temple crystal that was already up",
            )
        self._next_temple_check = 0.0

    def _note_temple_icon_absent(self, img):
        """Record that the crystal left. A later appearance may start the countdown.

        Two scans must miss it. One empty frame after empower is not enough.
        """
        if not self._empower_wait_gap or self._empower_icon_absent:
            return
        if img is None or isinstance(img, str):
            return
        if temple.find_temple_icon(img):
            self._empower_absent_reads = 0
            if self._empower_target_reached() and not self._empower_hold_logged:
                self._empower_hold_logged = True
                self.report(
                    "log",
                    "Automatic Play: temple crystal still up, countdown waits until it returns",
                )
            return
        self._empower_absent_reads += 1
        if self._empower_absent_reads < 2:
            return
        self._empower_icon_absent = True
        self._empower_hold_logged = False
        self.report("log", "Automatic Play: temple crystal gone, waiting for it to return")
        self.report("empower", "waiting")

    def _cancel_empower_wait(self):
        self._empower_until = None
        self._empower_shown = None
        self._empower_retry_until = 0.0
        self.report("empower", self._empower_countdown_label())

    def reset_empower_timer(self):
        """Clear the countdown. It starts again only after the battle icon returns."""
        self._arm_empower_icon_wait(
            "Automatic Play: empower timer reset, waiting for the battle icon"
        )
        self._cancel_empower_wait()

    def _push_more_countdown_label(self):
        if self._push_more_until is None:
            return "none"
        remain = self._push_more_until - time.monotonic()
        if remain <= 0:
            return "0:00"
        if remain <= 60:
            return f"0:{int(remain):02d}"
        rounded = int((remain + 29) // 30) * 30
        mins, secs = divmod(rounded, 60)
        return f"{mins}:{secs:02d}"

    def _run_push_more(self, win):
        """Click the battle HUD to resume pushing, then restart stuck/level watches."""
        self._push_more_until = None
        self._flow = (self.autoplay_on, "Automatic Play")
        self.report("status", "Automatic Play: pushing more")
        if not self._step_click(PUSH_MORE_CLICK, "push more", pause=False):
            self.report("log", "Automatic Play: push more click missed")
        else:
            self.report("log", f"Automatic Play: push more click {PUSH_MORE_CLICK}")
        self._unlock_level_scan()
        self._arm_stuck_first_check()
        self.report("log", "Automatic Play: autoplay reset, watching levels")

    def _scanning_play_level(self):
        """Campaign HUD reads; stop once stuck or stop-at-level has been reached."""
        return (self.autoplay_on.is_set()
                and not self._level_locked
                and not self._stuck_reached)

    def _empower_target_reached(self):
        """Empower after X mins only once Stop at level or Stop when stuck has been reached."""
        if self.autoplay_stop_on:
            return self._level_locked
        if self.autoplay_stuck_on:
            return self._stuck_reached
        return False

    def _press_empower_key(self, win):
        """Send E. The temple hotkey opens the empower view; the battle icon is not clicked."""
        hwnd = getattr(win, "hwnd", None) if win is not None else None
        self.report("log", "Automatic Play: sending E")
        capture.press_key(capture.VK_E, hwnd)
        self._note_action()
        self.stopped.wait(0.45)

    def _empower_view_open(self, img):
        return (
            temple.is_temple_screen(img)
            or temple.is_empower_popup(img)
            or temple.is_confirm_popup(img)
        )

    def _empower_esc_to_battle(self, win):
        """ESC until the battle HUD. Already being there sends no ESC.

        A temple overlay can leave the upgrade button visible, so the temple
        view itself still counts as open.
        """
        hwnd = getattr(win, "hwnd", None) if win is not None else None
        for n in range(6):
            if not self.autoplay_on.is_set() or self.stopped.is_set():
                return False
            snap_win, img = self._snapshot()
            if snap_win is not None:
                hwnd = getattr(snap_win, "hwnd", None)
            if img is None or isinstance(img, str):
                return False
            if _on_battle_hud(img) and not self._empower_view_open(img):
                if n:
                    self.report("log", "Automatic Play: back on the battle screen")
                self._note_action()
                return True
            capture.press_escape(hwnd)
            self.report("log", f"Automatic Play: ESC {n + 1}")
            self.stopped.wait(0.45)
        self.report("log", "Automatic Play: could not get back to the battle screen")
        return False

    def _acknowledge_temple_icon(self, win):
        """Open the temple with E, then ESC back. Does not change the empower timer."""
        self._press_empower_key(win)
        self._empower_esc_to_battle(win)

    def _check_temple_empower(self, win, img):
        """Every 60s: if the crystal is up, start the wait and open it with E.

        Only after Stop at level or Stop when stuck has been reached.
        A crystal found before that stop still counts.
        After an empower, that same crystal does not start another countdown
        until it has left, or until a later stuck/stop is confirmed.
        The battle icon is never clicked.
        """
        if not self.autoplay_on.is_set() or not self.autoplay_empower_on:
            return False
        if not self._empower_target_reached():
            return False
        if self._empower_until is not None:
            return False
        icon = None
        if img is not None and not isinstance(img, str):
            icon = temple.find_temple_icon(img)
        if self._empower_wait_gap:
            if icon and self._empower_crystal_before_target:
                self._empower_crystal_before_target = False
                self._drop_empower_icon_wait()
                self.report(
                    "log",
                    "Automatic Play: counting the temple crystal that was already up",
                )
            elif not self._empower_icon_absent:
                self._note_temple_icon_absent(img)
                return False
            elif not icon:
                return False
            else:
                self._empower_wait_gap = False
                self._empower_icon_absent = False
                self._empower_hold_logged = False
        elif not icon:
            return False
        mins = int(self.autoplay_empower_mins or 0)
        self.report("log", f"Automatic Play: temple crystal at {icon}")
        if mins <= 0:
            self._run_empower(win)
            return True
        self._empower_until = time.monotonic() + mins * 60
        self._empower_retry_until = 0.0
        self.report("log", f"Automatic Play: empowering in {mins} min")
        self._push_empower_label()
        self.report("status", "Automatic Play: opening temple with E")
        self._acknowledge_temple_icon(win)
        return True

    def _run_empower(self, win):
        """E opens the temple, then Empower now -> Confirm -> Start now."""
        pause = 0.2
        self._flow = (self.autoplay_on, "Automatic Play")
        self.report("status", "Automatic Play: empowering the temple")
        _, img = self._snapshot()
        already = (
            img is not None and not isinstance(img, str)
            and (temple.is_temple_screen(img) or temple.is_empower_popup(img)
                 or temple.find_empower_now(img))
        )
        if already:
            self.report("log", "Automatic Play: temple already open")
        else:
            if img is not None and not isinstance(img, str) and not _on_battle_hud(img):
                self._empower_esc_to_battle(win)
            self._press_empower_key(win)
            img, opened = self._wait_for(
                lambda im: (
                    temple.is_temple_screen(im) or temple.is_empower_popup(im)
                    or temple.find_empower_now(im)
                ),
                6,
            )
            if not opened:
                self.report("log", "Automatic Play: E did not open the temple, retrying")
                self._empower_until = self._empower_until or time.monotonic()
                self._empower_retry_until = time.monotonic() + 8
                return

        self.report("status", "Automatic Play: waiting for Empower now")
        _, first = self._wait_for(temple.find_empower_now, 8)
        if not first or not self._step_click(first, "Empower now", pause=False):
            self.report("log", "Automatic Play: no Empower now on the temple")
            self._arm_empower_icon_wait(
                "Automatic Play: empower stopped, next countdown waits for the temple icon"
            )
            self._cancel_empower_wait()
            self._empower_esc_to_battle(win)
            return
        self.report("log", "Automatic Play: Empower now")
        self.stopped.wait(pause)

        self.report("status", "Automatic Play: waiting for Confirm")
        img, found = self._wait_for(
            lambda im: temple.find_confirm(im) or temple.find_empower_now(im), 8)
        if found and img is not None and temple.find_confirm(img) is None:
            if self._step_click(found, "Empower now", pause=False):
                self.report("log", "Automatic Play: Empower now (popup)")
                self.stopped.wait(pause)

        _, confirm = self._wait_for(temple.find_confirm, 8)
        if not confirm or not self._step_click(confirm, "Confirm", pause=False):
            self.report("log", "Automatic Play: no Confirm")
            self._arm_empower_icon_wait(
                "Automatic Play: empower stopped, next countdown waits for the temple icon"
            )
            self._cancel_empower_wait()
            self._empower_esc_to_battle(win)
            return
        self.report("log", "Automatic Play: Confirm")
        self.stopped.wait(pause)

        self.report("status", "Automatic Play: waiting for Start now")
        self._wait_for(lambda im: temple.find_confirm(im) is None, 6)
        _, start = self._wait_for(temple.find_start_now, 16)
        if not start or not self._step_click(start, "Start now", pause=False):
            self.report("log", "Automatic Play: no Start now")
            self._arm_empower_icon_wait(
                "Automatic Play: empower stopped, next countdown waits for the temple icon"
            )
            self._cancel_empower_wait()
            self._empower_esc_to_battle(win)
            return
        self.report("log", "Automatic Play: Start now")
        self.stopped.wait(pause)
        self._arm_empower_icon_wait(
            "Automatic Play: temple empowered, waiting for the battle icon before the next countdown"
        )
        self._cancel_empower_wait()
        self._bump_stop_level()
        if (self.autoplay_stuck_on and not self.autoplay_stop_on
                and self.autoplay_push_more_on):
            mins = max(0, int(self.autoplay_push_more_mins or 0))
            if mins <= 0:
                _, img = self._snapshot()
                if img is not None and not isinstance(img, str) and _on_battle(img):
                    self._run_push_more(win)
                else:
                    self._push_more_until = time.monotonic()
                    self.report("log", "Automatic Play: push more when back on battle")
            else:
                self._push_more_until = time.monotonic() + mins * 60
                self.report("log", f"Automatic Play: push more in {mins} min")
        else:
            self._unlock_level_scan()

    def _bump_stop_level(self):
        if not self.autoplay_stop_on:
            return
        bump = max(0, int(self.autoplay_level_increase or 0))
        if bump <= 0:
            return
        nxt = min(99999, int(self.autoplay_stop_level or 0) + bump)
        self.autoplay_stop_level = nxt
        self.report("stop_level", nxt)
        self.report("log", f"Automatic Play: stop at level is now {nxt} (+{bump})")

    def _battle_upgrade_x1(self):
        """Debug: wait for battle, open Upgrades, then click x1 until Next milestone."""
        _, label = self._flow
        img, on_battle = self._wait_for(_on_battle, 8)
        if not on_battle:
            self.report("log", f"{label}: not on the battle screen")
            return
        self._request_icon_scan()
        self._click_upgrade_x1()

    def _click_upgrade_x1(self):
        """Open Upgrades if needed, then click x1 until the button says Next milestone."""
        _flag, label = self._flow
        if not self._work_alive():
            return
        self.report("log", f"{label}: waiting for Upgrades button")
        img, visible = self._wait_for(upgrades.open_button_visible, 16)
        if not self._work_alive():
            return
        if visible:
            if not self._step_open_upgrades():
                return
            self.stopped.wait(0.6)
            win, img = self._snapshot()
            if win is None:
                return
        else:
            win, img = self._snapshot()
            if win is None or isinstance(img, str) or img is None:
                self.report("log", f"{label}: no Upgrades button")
                return
            if not upgrades.panel_open(upgrades.find_buttons(img)):
                self.report("log", f"{label}: no Upgrades button")
                return
        self._set_next_milestone_mode()

    def _arm_next_milestone(self, img):
        """Once per open panel, click x1 until it reads Next milestone.

        None: nothing to do. True: the button reads Next milestone. False: gave up
        and left the panel (back on battle, check paused).
        """
        if not self.upgrade_next_milestone_on:
            self._milestone_checked_open = True
            return None
        if time.monotonic() < self._milestone_skip_until:
            return None
        if self._milestone_checked_open:
            return None
        if img is None or isinstance(img, str) or not upgrades.panel_open(upgrades.find_buttons(img)):
            return None
        prev = self._flow
        self._flow = (self.upgrades_on, "Upgrades")
        try:
            return self._set_next_milestone_mode()
        finally:
            self._flow = prev

    def _set_next_milestone_mode(self):
        """Click Upgrade x1 until it reads Next milestone. The panel is already open."""
        prev = self._flow
        flag, label = prev if prev else (None, "")
        swapped = False
        if flag is None or not flag.is_set():
            self._flow = (self.upgrades_on, "Upgrades")
            label = "Upgrades"
            swapped = True
        try:
            _, snap = self._snapshot()
            if snap is not None and not isinstance(snap, str) and upgrades.is_next_milestone(snap):
                self._milestone_checked_open = True
                return True
            clicks = 0
            found = False
            for n in range(6):
                if not self._work_alive():
                    break
                self.stopped.wait(NEXT_MILESTONE_CLICK_WAIT)
                if not self._step_click(UPGRADE_X1_CLICK, "Upgrade x1", pause=False):
                    break
                clicks += 1
                self.stopped.wait(0.5)
                _, snap = self._snapshot()
                if snap is not None and not isinstance(snap, str) and upgrades.is_next_milestone(snap):
                    found = True
                    break
            if clicks:
                self.report("log", f"{label}: Upgrade x1 until Next milestone ({clicks}x)")
            if found:
                self._milestone_checked_open = True
                return True
            if clicks < 6:
                return False
            self.report("log", f"{label}: Next milestone not seen after 6 clicks, ESC to battle")
            self._esc_until_battle(label)
            self._milestone_skip_until = time.monotonic() + UPGRADE_HARD_FAIL_PAUSE
            self._milestone_checked_open = False
            self.report("log", f"{label}: Next milestone skipped for 2 minutes")
            return False
        finally:
            if swapped:
                self._flow = prev

    def _set_upgrade_max_mode(self):
        """Click Upgrade x1 until it reads Upgrade max. The panel is already open."""
        label = "Upgrades"
        _, snap = self._snapshot()
        if snap is not None and not isinstance(snap, str) and upgrades.is_upgrade_max(snap):
            return True
        clicks = 0
        found = False
        for n in range(6):
            if not self._work_alive():
                break
            self.stopped.wait(NEXT_MILESTONE_CLICK_WAIT)
            if not self._step_click(UPGRADE_X1_CLICK, "Upgrade x1", pause=False):
                break
            clicks += 1
            self.stopped.wait(0.5)
            _, snap = self._snapshot()
            if snap is not None and not isinstance(snap, str) and upgrades.is_upgrade_max(snap):
                found = True
                break
        if clicks:
            self.report("log", f"{label}: Upgrade x1 until Upgrade max ({clicks}x)")
        if found:
            return True
        if clicks < 6:
            return False
        self.report("log", f"{label}: Upgrade max not seen after 6 clicks")
        return False

    def _click_each_green_once(self):
        """Click each upgrade row once. The panel is already on Upgrade max."""
        win, img = self._snapshot()
        if win is None or img is None or isinstance(img, str):
            return
        slots = upgrades.upgrade_slots(img)
        if not slots:
            self.report("log", "Upgrades: Upgrade max, no green buttons")
            return
        self.report("log", "Upgrades: Upgrade max, clicking every green once")
        seen = []
        for x, y in slots:
            if not self._work_alive() or not self.upgrades_on.is_set():
                return
            if any(abs(y - py) <= upgrades.SLOT1_Y_TOL and abs(x - px) <= 20
                   for px, py in seen):
                continue
            if not self._click(win, x, y, "Upgrade", "buying upgrades", fast=True, restore=False):
                return
            seen.append((x, y))
            win, _ = self._snapshot()
            if win is None:
                return

    def _esc_upgrades_panel(self):
        """Send one ESC and wait until the upgrades panel is closed."""
        win, img = self._snapshot()
        hwnd = None if win is None else win.hwnd
        if img is not None and not isinstance(img, str):
            if not upgrades.panel_open(upgrades.find_buttons(img)):
                return True
        capture.press_escape(hwnd)
        self.report("log", "Upgrades: ESC")
        for _ in range(6):
            if self.stopped.is_set() or not self._work_alive():
                return False
            self.stopped.wait(0.25)
            win, img = self._snapshot()
            if img is None or isinstance(img, str):
                return False
            if not upgrades.panel_open(upgrades.find_buttons(img)):
                self.report("log", "Upgrades: panel closed")
                return True
        self.report("log", "Upgrades: panel still open after ESC")
        return False

    def _intelligent_upgrade_max(self, original):
        """5s of buying in this loop: Upgrade max, click each green once, ESC."""
        prev = self._flow
        flag = prev[0] if prev else None
        swapped = False
        if flag is None or not flag.is_set():
            self._flow = (self.upgrades_on, "Upgrades")
            swapped = True
        try:
            self.report("log", "Upgrades: 5 seconds of buying, switching to Upgrade max")
            self.report("status", "Upgrade max")
            if self._set_upgrade_max_mode():
                self._click_each_green_once()
            self.report("status", "Upgrades: ESC to battle")
            self._esc_upgrades_panel()
            return POLL_SECONDS
        finally:
            capture.restore_cursor(original)
            self._last_cursor = original
            if swapped:
                self._flow = prev

    def _run_after_empower(self):
        """Dev: open Upgrades and click x1 until Next milestone."""
        run = threading.Event()
        run.set()
        prev = self._flow
        self._flow = (run, "After empower")
        try:
            win, img = self._snapshot()
            if win is None:
                self.report("log", f"After empower: {img or 'Firestone window not readable'}")
                return
            self._battle_upgrade_x1()
        finally:
            self._flow = prev

    def _clear_run_state(self):
        """Drop in-progress work so ON cannot resume the previous loop."""
        self.startup_check_requested.clear()
        self.dailies_check_requested.clear()
        self.full_map_search_requested.clear()
        self._map_v10_full_search = False
        self.upgrade_x1_requested.clear()
        self._milestone_skip_until = 0.0
        self._milestone_checked_open = False
        self._push_more_until = None
        self._failsafe_busy = False
        self._failsafe_retry = False
        self._accel_retry_until = 0.0
        self._map_accel_retry_until = 0.0
        self._map_timer_pause_until = 0.0
        self._map_mission_accel_retry_until = 0.0
        self._map_mission_grab_pause_until = 0.0
        flag = self._flow[0] if self._flow else None
        toggles = (
            self.upgrades_on, self.research_on, self.mapping_on, self.expedition_on,
            self.guardian_on, self.engineer_on, self.tank_on, self.awaken_on,
            self.pickaxe_on, self.quest_log_on, self.swords_on, self.blessing_on,
            self.chaos_rift_on, self.chaos_rift_market_on,             self.tome_on,
            self.alchemy_on,
            self.oracle_gift_on, self.oracle_on, self.pirates_price_on,
            self.dailies_on, self.autoplay_on, self.accelerated_on, self.map_accel_on,
            self.map_mission_accel_on,
        )
        if flag is not None and flag not in toggles:
            flag.clear()
        self._flow = (None, "")

    def abort_work(self):
        """Stop and reset the current loops, then stay in standby.

        In-flight work dies because _run_id changes. The worker is not halted:
        a later individual toggle can start that feature from a clear state.
        """
        self._run_id += 1
        self.halted.clear()
        self._clear_run_state()

    def begin_fresh(self):
        """ON: new session. Do not continue the work that OFF aborted."""
        self._run_id += 1
        self.halted.clear()
        self._clear_run_state()
        self._next_icon_scan = 0.0
        self._next_icon_scan_p1 = 0.0
        self._next_icon_scan_p2 = 0.0

    def _work_alive(self):
        if self.stopped.is_set() or self.halted.is_set():
            return False
        if self._work_gen != self._run_id:
            return False
        flag = self._flow[0] if self._flow else None
        return flag is None or flag.is_set()

    def tick(self):
        win, img = self._snapshot()
        if self.scan_requested.is_set():
            self.scan_requested.clear()
            self._scan_levels(img if win is not None else None)
        if self.map_scan_requested.is_set():
            self.map_scan_requested.clear()
            self._scan_missions(img if win is not None else None)
        if self.adjust_requested.is_set():
            self.adjust_requested.clear()
            self._adjust_window(force=True)
        if self.resize_requested.is_set():
            self.resize_requested.clear()
            self._next_resize_attempt = 0.0
            self._fix_window_size()
        if self.slide_left_requested.is_set():
            self.slide_left_requested.clear()
            self._slide_map(*SLIDE_LEFT_GRAB, SLIDE_PIXELS)
        if self.slide_right_requested.is_set():
            self.slide_right_requested.clear()
            self._slide_map(*SLIDE_RIGHT_GRAB, -SLIDE_PIXELS)
        if self.slide_up_requested.is_set():
            self.slide_up_requested.clear()
            self._slide_map(*SLIDE_UP_GRAB, 0, SLIDE_VERTICAL_PIXELS)
        if self.slide_down_requested.is_set():
            self.slide_down_requested.clear()
            self._slide_map(*SLIDE_DOWN_GRAB, 0, -SLIDE_VERTICAL_PIXELS)
        if self.full_map_search_requested.is_set():
            self.full_map_search_requested.clear()
            self._run_map_v10_full_search()
        if self.upgrade_x1_requested.is_set():
            self.upgrade_x1_requested.clear()
            self._run_after_empower()
        if self.grab_timers_requested.is_set():
            self.grab_timers_requested.clear()
            self._grab_research_timers()
        if self._user_is_busy() and self.idle_pause_on:
            self.report("status", self._user_busy_message())
            return POLL_SECONDS
        self._work_gen = self._run_id
        flag = self._flow[0] if self._flow else None
        if flag is not None and not flag.is_set():
            self._flow = (None, "")
        if self.startup_check_requested.is_set():
            if not self.startup_check_on:
                self.startup_check_requested.clear()
            elif win is None or img is None or isinstance(img, str):
                self.report("status", "Startup: waiting for Firestone")
                return 1.0
            else:
                self.startup_check_requested.clear()
                self._run_startup_check(win, img)
                return POLL_SECONDS
        if self.dailies_check_requested.is_set():
            if win is None or img is None or isinstance(img, str):
                self.report("log", "Dailies: Firestone window not readable")
            else:
                on_battle = _on_battle(img)
                if on_battle:
                    self.dailies_check_requested.clear()
                    self._run_dailies(win, img, force=True)
        if win is None:
            self.report("status", img[0].upper() + img[1:])
            return 1.0

        all_buttons = upgrades.find_buttons(img)
        panel_open = upgrades.panel_open(all_buttons)
        on_battle = _on_battle(img)
        # Upgrade button hides while the upgrades panel is open; the left icon stack stays.
        icons_hud = on_battle or panel_open
        if panel_open:
            self._upgrade_open_fails = 0
        else:
            self._milestone_checked_open = False
        now = time.monotonic()
        if self._maybe_failsafe_stuck(win, img, icons_hud, now):
            return POLL_SECONDS

        notify.set_use_vectoring(self.use_vectoring)

        if (self.dailies_on.is_set() and icons_hud and self._dailies_clock_due()):
            self._run_dailies(win, img, force=False)
            return POLL_SECONDS

        p1_due = self._hunting_group(1) and now >= self._next_icon_scan_p1
        p2_due = self._hunting_group(2) and now >= self._next_icon_scan_p2
        if p1_due:
            self._next_icon_scan_p1 = now + self._icon_scan_interval(1)
            if self._try_icons_first(win, img, icons_hud, group=1):
                return POLL_SECONDS
        if p2_due:
            self._next_icon_scan_p2 = now + self._icon_scan_interval(2)
            if self._try_icons_first(win, img, icons_hud, group=2):
                return POLL_SECONDS

        if (self._accel_active() and self._accel_due_slot() is not None
                and time.monotonic() >= self._accel_retry_until):
            self._run_accel_free()
            return POLL_SECONDS

        map_clock_paused = (
            not self.map_accel_ends_at
            and time.monotonic() < self._map_timer_pause_until)
        if (self._map_accel_active()
                and time.monotonic() >= self._map_accel_retry_until
                and not map_clock_paused
                and (self._map_accel_due() or not self.map_accel_ends_at)):
            self._run_map_accel_free()
            return POLL_SECONDS

        if (self._map_mission_accel_active()
                and time.monotonic() >= self._map_mission_accel_retry_until
                and time.monotonic() >= self._map_mission_grab_pause_until
                and (self._map_mission_accel_due() or self._map_mission_expired()
                     or (not self._map_mission_timer_known()
                         and not self.map_mission_empty))):
            self._run_map_mission_accel()
            return POLL_SECONDS

        if self.autoplay_on.is_set() and now >= self._next_level_check:
            self._next_level_check = now + ICON_SCAN_SECONDS
            if icons_hud:
                self._read_play_level(win, img)

        if self.autoplay_on.is_set() and self.autoplay_empower_on:
            gap_while_busy = (
                self._empower_wait_gap and self._empower_until is None
                and (self._push_more_until is not None or not self._empower_target_reached())
            )
            if gap_while_busy and icons_hud and now >= self._next_temple_check:
                self._next_temple_check = now + EMPOWER_SCAN_SECONDS
                self._note_temple_icon_absent(img)
                if not self._empower_target_reached():
                    self._note_crystal_before_target(img)
        if (self.autoplay_on.is_set() and self.autoplay_empower_on
                and self._push_more_until is None):
            if self._empower_until is not None:
                self._push_empower_label()
                if self._empower_target_reached():
                    if time.monotonic() >= self._empower_until:
                        if time.monotonic() >= self._empower_retry_until:
                            self._run_empower(win)
                            return POLL_SECONDS
                    elif icons_hud and now >= self._next_temple_check:
                        self._next_temple_check = now + EMPOWER_SCAN_SECONDS
                        if temple.find_temple_icon(img):
                            self.report(
                                "log",
                                "Automatic Play: temple crystal during the empower timer, not restarting",
                            )
                            self.report("status", "Automatic Play: E, back to battle")
                            self._acknowledge_temple_icon(win)
                            return POLL_SECONDS
            elif now >= self._next_temple_check:
                self._next_temple_check = now + EMPOWER_SCAN_SECONDS
                if icons_hud:
                    if not self._empower_target_reached():
                        self._note_crystal_before_target(img)
                    elif self._check_temple_empower(win, img):
                        return POLL_SECONDS

        if (self.autoplay_on.is_set() and self._push_more_until is not None
                and time.monotonic() >= self._push_more_until):
            if icons_hud:
                self._run_push_more(win)
                return POLL_SECONDS

        if (self.upgrades_on.is_set() and panel_open
                and not self._milestone_checked_open):
            acted = self._arm_next_milestone(img)
            if acted is False:
                return POLL_SECONDS
            if acted:
                win, img = self._snapshot()
                if win is None or img is None or isinstance(img, str):
                    return 1.0
                panel_open = upgrades.panel_open(upgrades.find_buttons(img))
                on_battle = _on_battle(img)
                icons_hud = on_battle or panel_open

        if self.upgrades_on.is_set() and time.monotonic() >= self._next_upgrade_check:
            if not panel_open:
                return self._handle_closed_panel(win, on_battle)
            buttons = upgrades.find_green_upgrades(img)
            if buttons:
                self.report("status", "Buying upgrades")
                return self._buy_greens(win, img, buttons)
            self._next_upgrade_check = time.monotonic() + self._upgrade_interval()

        skill3_every = self._skill3_interval()
        if (self.upgrades_on.is_set() and skill3_every is not None
                and time.monotonic() >= self._next_skill3_click
                and icons_hud):
            if self._send_key(win, capture.VK_3, context="upgrades"):
                if self.log_skill3_clicks:
                    self.report("log_skill3", "Sending 3")
            self._next_skill3_click = time.monotonic() + skill3_every
            return POLL_SECONDS

        return self._finish_idle(on_battle)

    def _grab_research_timers(self):
        """Dev: read the map 'New missions in' clock and the top quest timer."""
        win, img = self._snapshot()
        if win is None or img is None or isinstance(img, str):
            self.report("accel", f"Grab map timers: {img or 'Firestone window not readable'}")
            return
        grabbed = False
        if research.is_research_screen(img):
            self._sync_research_slots(img, force=True)
            grabbed = True
        if mapping.is_map_screen(img):
            remain = self._sync_map_timer(img, reread=True)
            if remain is None:
                self.report("accel", "Grab map timers: map clock not read")
            self._work_gen = self._run_id
            run = threading.Event()
            run.set()
            prev = self._flow
            self._flow = (run, "Mapping")
            deadline = time.monotonic() + 15
            while (self.idle_pause_on and self._user_is_busy()
                   and time.monotonic() < deadline and not self.stopped.is_set()):
                self.report("status", self._user_busy_message("grab map timers"))
                self.stopped.wait(0.2)
            try:
                mission = self._map_v10_grab_mission_timer()
            finally:
                self._flow = prev
            if not mission:
                self.report("accel", "Grab map timers: top quest timer not read")
            grabbed = True
        if not grabbed:
            self.report("accel", "Grab map timers: open the map screen first")

    def _buy_greens(self, win, img, buttons):
        """Burst-click green upgrades (10x, 0.01s down/up). Stop when none are green.

        Click slot 1 when that slot is green; otherwise start from the bottom.
        Cursor stays on the greens for the whole run; it is restored when greens are gone.
        With Intelligent buy upgrades, 5 seconds of buying in this loop switch to Upgrade max.
        """
        original = capture.cursor_pos()
        moved = False
        buy_started = None
        burst = 10
        while buttons and self.upgrades_on.is_set() and not self.stopped.is_set():
            if self._work_gen != self._run_id:
                break
            target = upgrades.pick_green_click(img, buttons)
            if target is None:
                break
            x, y = target
            if not capture.is_point_visible(win, x, y):
                self.report("status", "Upgrade button is covered by another window")
                return POLL_SECONDS
            if self._user_is_busy():
                self.report("status", self._user_busy_message("buying upgrades"))
                return POLL_SECONDS
            sx, sy = win.to_screen(x, y)
            if not capture.burst_left_click(sx, sy, times=burst, restore=False, abort_if_moved=True):
                self._last_cursor = capture.cursor_pos()
                self._user_busy_until = time.monotonic() + (
                    self._idle_pause_len() if self.idle_pause_on else GRABBED_MOUSE_PAUSE_SECONDS)
                self.report("status", "Mouse in use, click skipped")
                return POLL_SECONDS
            moved = True
            self._last_cursor = capture.cursor_pos()
            if self.upgrade_next_milestone_on:
                now = time.monotonic()
                if buy_started is None:
                    buy_started = now
                if now - buy_started >= INTELLIGENT_UPGRADE_SECONDS:
                    return self._intelligent_upgrade_max(original)
            win, img = self._snapshot()
            if win is None:
                capture.restore_cursor(original)
                self._last_cursor = original
                return 1.0
            buttons = upgrades.find_green_upgrades(img)
        if moved:
            capture.restore_cursor(original)
            self._last_cursor = original
        if not buttons:
            self._next_upgrade_check = time.monotonic() + self._upgrade_interval()
        return POLL_SECONDS

    def _send_key(self, win, vk, log=None, context=None):
        """Focus the game and tap vk. False when the user is using the mouse."""
        if self._user_is_busy():
            if context:
                self.report("status", self._user_busy_message(context))
            return False
        hwnd = getattr(win, "hwnd", None) if win is not None else None
        capture.press_key(vk, hwnd)
        self._note_action()
        if log:
            self.report("log", log)
        return True

    def _open_upgrades_button(self, win, context):
        """Open Upgrades. Click a hard-search hit; otherwise send U."""
        if self._upgrade_button_xy:
            x, y = self._upgrade_button_xy
            return self._click(win, x, y, "Upgrades button", context)
        return self._send_key(win, capture.VK_U, log="Upgrades: sending U", context=context)

    def _upgrades_use_open_panel(self, win, img):
        """Panel is open. Buy greens, or wait out the normal upgrade interval."""
        self._upgrade_open_fails = 0
        self._next_open_attempt = 0.0
        acted = self._arm_next_milestone(img)
        if acted is False:
            return POLL_SECONDS
        if acted:
            win, img = self._snapshot()
            if win is None or img is None or isinstance(img, str):
                return POLL_SECONDS
        buttons = upgrades.find_green_upgrades(img)
        if buttons:
            self.report("status", "Buying upgrades")
            return self._buy_greens(win, img, buttons)
        self._next_upgrade_check = time.monotonic() + self._upgrade_interval()
        return POLL_SECONDS

    def _upgrades_hard_search(self):
        """5s open retry failed. Wait, then search a wider area, then send U."""
        if not self.upgrades_on.is_set() or self.stopped.is_set():
            return POLL_SECONDS
        self.report("log", "Upgrades button hard search 1/3")
        self.report("status", "Upgrades button hard search 1/3")
        self.stopped.wait(1.0)
        if not self.upgrades_on.is_set() or self.stopped.is_set():
            return POLL_SECONDS
        win, img = self._snapshot()
        if win is None or img is None or isinstance(img, str):
            return POLL_SECONDS
        if upgrades.panel_open(upgrades.find_buttons(img)):
            return self._upgrades_use_open_panel(win, img)

        self.report("log", "Upgrades button hard search 2/3")
        self.report("status", "Upgrades button hard search 2/3")
        found = upgrades.find_open_button(img)
        if found:
            x, y = found
            self._upgrade_button_xy = (int(x), int(y))
            self.report("log", f"Upgrades button at {int(x)}, {int(y)}")
            if self._click(win, x, y, "Upgrades button", "hard search"):
                self._upgrade_open_fails = 0
                self._next_open_attempt = time.monotonic() + OPEN_RETRY_SECONDS
                return 1.0
            return POLL_SECONDS

        self.report("log", "Upgrades button hard search 3/3")
        self.report("status", "Upgrades button hard search 3/3")
        if not self._open_upgrades_button(win, "hard search"):
            return POLL_SECONDS
        self.stopped.wait(1.0)
        if not self.upgrades_on.is_set() or self.stopped.is_set():
            return POLL_SECONDS
        win, img = self._snapshot()
        if win is None or img is None or isinstance(img, str):
            return POLL_SECONDS
        acted = self._arm_next_milestone(img)
        if acted is False:
            return POLL_SECONDS
        if acted:
            win, img = self._snapshot()
            if win is None or img is None or isinstance(img, str):
                return POLL_SECONDS
        buttons = upgrades.find_green_upgrades(img)
        if buttons:
            self._upgrade_open_fails = 0
            self._next_open_attempt = 0.0
            self.report("status", "Buying upgrades")
            return self._buy_greens(win, img, buttons)
        self.report("log", "Upgrades: no green buttons, pausing 2 minutes")
        self.report("status", "Upgrades paused for 2 minutes")
        self._upgrade_open_fails = 0
        self._next_open_attempt = 0.0
        self._next_upgrade_check = time.monotonic() + UPGRADE_HARD_FAIL_PAUSE
        return POLL_SECONDS

    def _upgrades_esc_to_battle(self, why):
        """Press ESC until the battle HUD is back, then resume upgrades."""
        self.report("log", f"Upgrades: {why}, ESC until battle")
        self.report("status", "Upgrades: ESC to battle")
        prev_flow = self._flow
        self._flow = (self.upgrades_on, "Upgrades")
        back = self._esc_until_battle("Upgrades")
        self._flow = prev_flow
        self._upgrade_open_fails = 0
        self._next_open_attempt = 0.0
        self._next_upgrade_check = time.monotonic() + (
            POLL_SECONDS if back else OPEN_RETRY_SECONDS)
        return POLL_SECONDS

    def _handle_closed_panel(self, win, on_battle):
        autoplay = self.autoplay_on.is_set()
        if autoplay and not on_battle:
            return self._upgrades_esc_to_battle("upgrades not visible")
        wait = self._next_open_attempt - time.monotonic()
        if wait > 0:
            self.report("status", "Waiting for the Upgrades panel to open")
            return max(POLL_SECONDS, wait)
        if autoplay and self._upgrade_open_fails >= 1:
            return self._upgrades_hard_search()
        if not on_battle:
            self.report("status", "Not on the battle screen")
            return POLL_SECONDS
        if self._open_upgrades_button(win, "panel closed"):
            self._next_open_attempt = time.monotonic() + OPEN_RETRY_SECONDS
            if autoplay:
                self._upgrade_open_fails += 1
            self.report("log", "Opened the Upgrades panel")
            return AFTER_CLICK_SECONDS
        return POLL_SECONDS

    # --- research --------------------------------------------------------

    def _scan_levels(self, img):
        """Read the running research slots and copy them into Accelerated research."""
        if img is None:
            self.report("log", "What see?Research: Firestone window not readable")
            return
        if not research.is_research_screen(img):
            self.report("log", "What see?Research: open the research screen in the game first")
            return
        try:
            n = self._sync_research_slots(img, force=True)
        except Exception as exc:
            self.report("log", f"What see?Research failed: {exc}")
            return
        if not n:
            self.report("log", "What see?Research: no running research timers found")
            return
        self.report("log", "What see?Research: added current researches to Accelerated research")

    def _scan_missions(self, img):
        if img is None:
            self.report("log", "What see?Map: Firestone window not readable")
            return
        if not mapping.is_map_screen(img):
            self.report("log", "What see?Map: open the map screen in the game first")
            return
        try:
            missions, method = mapping.find_mission_candidates(img)
            yellow = mapping.find_yellow_pin_missions(img)
            plates = mapping.find_dark_plate_missions(img)
        except Exception as exc:
            self.report("log", f"What see?Map failed: {exc}")
            return
        lines = [f"What see?Map  {len(missions)} mission{'s' if len(missions) != 1 else ''} ({method}):"]
        if not missions:
            lines.append("    none")
        for i, mission in enumerate(missions):
            point, seconds, text, digits, guessed = (mission + (None,) * 5)[:5]
            mark = "  <- would click" if i == 0 else ""
            lines.append(
                f"    {mapping.describe_seconds(seconds)} at {point}  "
                f"digits={mapping.describe_digits(digits, guessed)}  "
                f"read={text!r}{mark}"
            )
        if method != "yellow pin":
            lines.append(f"    yellow pins: {len(yellow)}"
                         + ("" if not yellow else "  " + ", ".join(str(m[0]) for m in yellow[:6])))
        if method != "dark plate":
            lines.append(f"    dark plates: {len(plates)}"
                         + ("" if not plates else "  " + ", ".join(str(m[0]) for m in plates[:6])))
        self.report("log", "\n".join(lines))

    def _named_usable(self, node, exclude):
        if any(abs(node.center[0] - x) < 60 and abs(node.center[1] - y) < 40 for x, y in exclude):
            return "already tried"
        if node.state == "locked":
            return "locked"
        if node.level is not None and node.max_level is not None and node.level >= node.max_level:
            return "maxed"
        if node.state != "available":
            return node.state
        if node.level is None:
            return "no readable level"
        return None

    def _named_pick(self, nodes, key, exclude):
        """Available named research from the priority list, or (None, why)."""
        wanted = research.wanted_name(key, self.research_custom)
        label = research_label(key, {"research_custom": self.research_custom})
        if not wanted:
            return None, None
        matches = research.find_nodes(nodes, wanted)
        if not matches:
            return None, f"{label} is not visible"
        for pick in matches:
            if self._named_usable(pick, exclude) is None:
                return pick, None
        # Only a node that really carries the wanted name may skip the slide search;
        # fuzzy hits ("Fire..." for Firestone) say "not visible" so the tree still slides.
        full = [m for m in matches if wanted.lower() in " ".join(m.name.lower().split())]
        if full:
            pick = full[0]
            why = self._named_usable(pick, exclude) or "not usable"
            return None, f"{label} is {why} ({pick.describe()})"
        return None, f"{label} is not visible"

    def _find_named_with_slides(self, key, exclude, refresh_tree):
        """Pan the tree one grab at a time looking for this research."""
        label = research_label(key, {"research_custom": self.research_custom})
        for direction, count in RESEARCH_PANS:
            for _ in range(count):
                if not self.research_on.is_set() or self.stopped.is_set():
                    return None
                self._research_step(f"sliding {direction} for {label}")
                if direction == "left":
                    self._slide_map(*SLIDE_LEFT_GRAB, SLIDE_PIXELS)
                else:
                    self._slide_map(*SLIDE_RIGHT_GRAB, -SLIDE_PIXELS)
                self.stopped.wait(0.6)
                pick, _ = self._named_pick(refresh_tree(), key, exclude)
                if pick:
                    return pick
        return None

    def _pick_after_column_slides(self, picker, exclude, refresh_tree, label):
        """Slide right twice, then left, then left; pick after each move."""
        pans = (("right", 2), ("left", 1), ("left", 1))
        for direction, count in pans:
            for _ in range(count):
                if not self.research_on.is_set() or self.stopped.is_set():
                    return None
                self._research_step(f"sliding {direction} for {label}")
                if direction == "left":
                    self._slide_map(*SLIDE_LEFT_GRAB, SLIDE_PIXELS)
                else:
                    self._slide_map(*SLIDE_RIGHT_GRAB, -SLIDE_PIXELS)
                self.stopped.wait(0.6)
            pick = picker(refresh_tree(), exclude)
            if pick:
                return pick
        return None

    def _research_order_pairs(self):
        """First two rows share priority 1; every later row is its own step."""
        order = list(self.research_order)
        if len(order) <= 1:
            return [order] if order else []
        pairs = [order[:2]]
        for key in order[2:]:
            pairs.append([key])
        return pairs

    def _choose_node(self, img, done=(), exclude=()):
        """Return (point, description, key) of the research to start, or (None, why, None).

        The first two rows share number 1 and are searched together (top, then
        bottom) before sliding. Later rows are searched one at a time.
        done: list keys whose pick was already rejected; search moves on to the next row.
        """
        nodes = None

        def tree():
            nonlocal nodes
            if nodes is None:
                try:
                    nodes = research.read_nodes(img)
                except Exception as exc:
                    nodes = []
                    self.report("log", f"Research: reading the tree failed ({exc})")
            return nodes

        def refresh_tree():
            nonlocal img, nodes
            nodes = None
            win, snap = self._snapshot()
            if win is not None and not isinstance(snap, str) and snap is not None:
                img = snap
            return tree()

        def named_hit(pick):
            return pick.center, f"{pick.name} {pick.level}/{pick.max_level}"

        def view_pick(key):
            key = research_base_key(key)
            if research.wanted_name(key, self.research_custom):
                pick, why = self._named_pick(tree(), key, exclude)
                if pick:
                    return named_hit(pick)
                return None, why
            if key == "rightmost_level":
                pick = research.pick_rightmost_lowest(tree(), exclude)
                if pick:
                    return pick.center, (f"{pick.name} {pick.level}/{pick.max_level} "
                                         "(right-most column, static)")
                return None, "rightmost_level"
            if key == "rightmost_move":
                return None, None
            if key in ("top", "middle", "bottom"):
                node, column_size = research.pick_tree_node(img, key)
                if node is not None and not any(
                        abs(node[0] - x) < 60 and abs(node[1] - y) < 40 for x, y in exclude):
                    return node, f"{key} of right-most column ({column_size} there)"
                return None, key
            if key == "level":
                pick = research.pick_lowest_level(tree(), exclude)
                if pick:
                    return pick.center, f"{pick.name} {pick.level}/{pick.max_level} (lowest level, static)"
                return None, "level"
            if key == "level_move":
                return None, None
            return None, None

        def slide_pick(key, why):
            key = research_base_key(key)
            if research.wanted_name(key, self.research_custom):
                label = research_label(key, {"research_custom": self.research_custom})
                if why:
                    self.report("log", f"Research: {why}, sliding")
                else:
                    self.report("log", f"Research: sliding the tree for {label}")
                pick = self._find_named_with_slides(key, exclude, refresh_tree)
                if pick:
                    return named_hit(pick)
                self.report("log", f"Research: {label} not found after slides")
                return None, None
            if key == "rightmost_level":
                self.report("log", "Research: nothing available in the right-most column")
                return None, None
            if key == "rightmost_move":
                pick = self._pick_after_column_slides(
                    research.pick_rightmost_lowest, exclude, refresh_tree,
                    "right-most column")
                if pick:
                    return pick.center, (f"{pick.name} {pick.level}/{pick.max_level} "
                                         "(right-most column, move)")
                if not self.research_on.is_set() or self.stopped.is_set():
                    return None, None
                self.report("log", "Research: nothing in the right-most column after slides")
                return None, "column_exhausted"
            if key in ("top", "middle", "bottom"):
                self.report("log", f"Research: nothing at the {key} of the right-most column")
                return None, None
            if key == "level":
                self.report("log", "Research: no readable lowest-level node")
                return None, None
            if key == "level_move":
                pick = self._pick_after_column_slides(
                    research.pick_lowest_level, exclude, refresh_tree,
                    "lowest level")
                if pick:
                    return pick.center, (f"{pick.name} {pick.level}/{pick.max_level} "
                                         "(lowest level, move)")
                if not self.research_on.is_set() or self.stopped.is_set():
                    return None, None
                self.report("log", "Research: no lowest-level node after slides")
                return None, None
            return None, None

        if not done:
            seen = "; ".join(n.describe() for n in tree()) or "nothing readable"
            self.report("log", f"Research: tree shows {seen}")
        for pair in self._research_order_pairs():
            pair = [k for k in pair if k not in done]
            if not pair:
                continue
            view_why = {}
            for key in pair:
                hit, extra = view_pick(key)
                if hit:
                    return hit, extra, key
                view_why[key] = extra
            for key in pair:
                why = view_why.get(key)
                if (research.wanted_name(key, self.research_custom)
                        and why and not why.endswith("not visible")):
                    # Seen but locked, maxed or running: sliding cannot help, go to the next row.
                    self.report("log", f"Research: {why}, next in the list")
                    continue
                hit, extra = slide_pick(key, why)
                if extra == "column_exhausted":
                    return None, extra, None
                if hit:
                    return hit, extra, key
                if not self.research_on.is_set() or self.stopped.is_set():
                    return None, None, None

        if "backup" in done:
            return None, None, None
        pick = research.pick_lowest_level(tree(), exclude)
        if pick:
            return (pick.center,
                    f"{pick.name} {pick.level}/{pick.max_level} (lowest level, backup plan)",
                    "backup")
        node, column_size = research.pick_tree_node(img, "middle")
        if node is not None and not any(
                abs(node[0] - x) < 60 and abs(node[1] - y) < 40 for x, y in exclude):
            return (node,
                    f"middle of right-most column ({column_size} there), no readable levels",
                    "backup")
        return None, None, None

    def _research_step(self, text):
        self.report("status", f"Research: {text}")

    def _click_research_open_tab(self):
        """Click (1200, 460) before any timer or Claim check on the research screen."""
        x, y = research.OPEN_CLICK
        self.report("accel", f"Research: clicking tab ({x}, {y})")
        found = capture.find_game_window()
        if found and not capture.is_minimized(found[0]):
            hwnd, title = found
            try:
                capture.user32.SetForegroundWindow(hwnd)
            except OSError:
                pass
            win = capture.client_geometry(hwnd, title)
            if win is not None:
                sx, sy = win.to_screen(x, y)
                capture.click_and_return(sx, sy, abort_if_moved=False)
                self._last_cursor = capture.cursor_pos()
                self._note_action()
                self.stopped.wait(0.45)
                self.report("accel", f"Research: tab click sent at ({x}, {y})")
                return True
        if self._step_click((x, y), "research tab", pause=False):
            self.stopped.wait(0.45)
            return True
        self.report("accel", f"Research: failed to click tab ({x}, {y})")
        return False

    def _fmt_mmss(self, seconds):
        seconds = max(0, int(round(seconds)))
        m, s = divmod(seconds, 60)
        h, m = divmod(m, 60)
        if h:
            return f"{h}:{m:02d}:{s:02d}"
        return f"{m}:{s:02d}"

    def _push_research_slots(self):
        self.report("research_slots", [dict(s) for s in self.research_slots])

    def _apply_started_label(self, choice, duration):
        """Keep the tree name on the slot whose timer matches the confirm duration."""
        label = re.sub(r"\s+\d+\s*/\s*\d+\s*$", "", choice or "").strip() or choice
        if not label or not self.research_slots:
            return
        now = time.time()
        match = None
        if duration:
            for s in self.research_slots:
                if abs((s["ends_at"] - now) - duration) <= 8:
                    match = s
                    break
        if match is None and len(self.research_slots) == 1:
            match = self.research_slots[0]
        if match is None:
            return
        match["label"] = label
        self._push_research_slots()

    def _add_research_slot(self, label, seconds):
        if seconds is None or seconds <= 0:
            self.report("accel", "Accelerated: no Real time on the popup")
            return
        now = time.time()
        self.research_slots = [s for s in self.research_slots if s["ends_at"] > now]
        used = {int(s.get("index", i)) for i, s in enumerate(self.research_slots)}
        idx = next((i for i in (0, 1) if i not in used), 1)
        slot = {
            "ends_at": now + seconds, "label": label,
            "seconds": int(seconds), "index": idx,
        }
        if len(self.research_slots) >= 2:
            self.research_slots.sort(key=lambda s: s.get("index", s["ends_at"]))
            self.research_slots = self.research_slots[1:]
            slot["index"] = 0 if int(self.research_slots[0].get("index", 0)) == 1 else 1
        self.research_slots.append(slot)
        self.research_slots.sort(key=lambda s: s.get("index", 0))
        self._push_research_slots()
        self.report("accel", f"Accelerated: {label} {self._fmt_mmss(seconds)}")

    def _sync_research_slots(self, img, force=False):
        """Replace both slot timers from the bottom time boxes. Empty card clears that slot."""
        if img is None or isinstance(img, str):
            return len(self.research_slots)
        if not force and not self.accelerated_on.is_set():
            return len(self.research_slots)
        found = research.read_slot_timers(img)
        now = time.time()
        slots = []
        for i, item in enumerate(found):
            if not item:
                # A missed read (screen still changing after Free/Claim) must not wipe a
                # research that still has real time left; only a slot about to end may clear.
                old = next((s for s in self.research_slots
                            if int(s.get("index", -1)) == i), None)
                if old and old["ends_at"] - now > ACCEL_FREE_SECONDS + 10:
                    slots.append(old)
                continue
            name, remain = item
            slots.append({
                "ends_at": now + max(0, remain),
                "label": name,
                "seconds": int(remain),
                "index": i,
            })
        self.research_slots = slots
        self._push_research_slots()
        bits = []
        for i in range(2):
            s = next((x for x in slots if int(x.get("index", -1)) == i), None)
            if s:
                bits.append(f"{i + 1}. {s['label']} {self._fmt_mmss(max(0, s['ends_at'] - now))}")
            else:
                bits.append(f"{i + 1}. —")
        self.report("accel", f"Accelerated: {', '.join(bits)}")
        return len(slots)

    def _accel_active(self):
        return self.accelerated_on.is_set() and self.research_on.is_set()

    def _map_accel_active(self):
        return self.map_accel_on.is_set() and self.mapping_on.is_set()

    def _map_accel_due(self):
        if not self.map_accel_ends_at:
            return False
        return self.map_accel_ends_at - time.time() <= ACCEL_FREE_SECONDS

    def _push_map_timer(self):
        self.report("map_timer", float(self.map_accel_ends_at or 0))

    def _map_remain(self):
        return float(self.map_accel_ends_at or 0) - time.time()

    def _map_clock_valid(self, remain):
        return remain is not None and MAP_CLOCK_MIN_SECONDS <= remain <= MAP_CLOCK_MAX_SECONDS

    def _map_clock_bucket(self, remain):
        remain = int(remain)
        hours = remain // 3600
        tens = ((remain % 3600) // 60) // 10
        return (hours, tens)

    def _map_timer_locked(self):
        """True while a committed clock is still 00:00:01-06:00:00. Do not re-read."""
        return self._map_clock_valid(self._map_remain())

    def _commit_map_timer(self, remain):
        self._map_timer_pause_until = 0.0
        self.map_accel_ends_at = time.time() + max(0, remain)
        self._map_timer_grabbed_at = time.monotonic()
        self._push_map_timer()
        self.report("accel", f"Map: new missions in {self._fmt_mmss(remain)}")

    def _map_clock_seen(self, remain, text):
        """What the last clock OCR pass actually returned."""
        text = " ".join((text or "").split())
        if len(text) > 60:
            text = text[:57] + "..."
        if text:
            return f'"{text}"'
        if remain is not None:
            seconds = max(0, int(round(remain)))
            mins, secs = divmod(seconds, 60)
            hours, mins = divmod(mins, 60)
            return f"{hours}:{mins:02d}:{secs:02d}"
        return "nothing"

    def _pause_map_clock_search(self):
        """10 bad reads: leave the New missions clock alone for 5 minutes."""
        self._map_timer_pause_until = time.monotonic() + MAP_CLOCK_RETRY_PAUSE
        self.report(
            "accel",
            "Map: clock not found, pausing for 5 minutes before retrying",
        )
        self.report(
            "log",
            "*ADJUSTING the map a little bit might help "
            "(clock location with solid background)",
        )

    def reset_map_timer(self):
        """Debug: force remaining to 00:00:00 so the clock is unlocked for a re-read."""
        self.map_mission_empty = False
        self.map_mission_ends_at = time.time()
        self._map_mission_accel_retry_until = 0.0
        self._map_mission_grab_pause_until = 0.0
        self._push_map_mission_timer()
        self.report("accel", "Mapping: top quest timer reset to 00:00")

    def _sync_map_timer(self, img, reread=False, pause_on_fail=True):
        """Read 'New missions in'. Keep a valid 00:00:01-06:00:00 clock until 00:00 or Free.

        Outside that range (or unreadable), retry up to 10 times, 3s apart, until three
        readings share hours and tens of minutes; store the latest of those.
        If all 10 fail, pause clock searches for 5 minutes.
        """
        if img is None or isinstance(img, str):
            return None
        if not reread and self._map_timer_locked():
            remain = self._map_remain()
            self.report("accel", f"Map: clock locked {self._fmt_mmss(remain)}")
            return remain
        if not reread and time.monotonic() < self._map_timer_pause_until:
            return None
        remain, text = mapping.read_refresh_clock(img)
        if self._map_clock_valid(remain):
            self._commit_map_timer(remain)
            return remain
        matches = []
        seen_remain, seen_text = remain, text
        for attempt in range(2, 11):
            self.report(
                "accel",
                f"Map: clock read {self._map_clock_seen(seen_remain, seen_text)}, "
                f"retry {attempt}/10 in 3s",
            )
            self.stopped.wait(3.0)
            if self.stopped.is_set():
                return None
            _, img = self._snapshot()
            if img is None or isinstance(img, str):
                seen_remain, seen_text = None, ""
                continue
            remain, text = mapping.read_refresh_clock(img)
            seen_remain, seen_text = remain, text
            if not self._map_clock_valid(remain):
                continue
            matches.append(remain)
            bucket = self._map_clock_bucket(remain)
            same = [r for r in matches if self._map_clock_bucket(r) == bucket]
            if len(same) >= 3:
                latest = same[-1]
                self.report(
                    "accel",
                    f"Map: clock agreed {self._fmt_mmss(latest)} "
                    f"({len(same)}x hours+tens)",
                )
                self._commit_map_timer(latest)
                return latest
        if pause_on_fail:
            self._pause_map_clock_search()
        else:
            self.report(
                "accel",
                f"Map: clock read {self._map_clock_seen(seen_remain, seen_text)} "
                "after 10 tries",
            )
        return None

    def _accel_due_slot(self):
        now = time.time()
        due = [s for s in self.research_slots if s["ends_at"] - now <= ACCEL_FREE_SECONDS]
        if not due:
            return None
        return min(due, key=lambda s: s["ends_at"])

    def _drop_research_index(self, index):
        index = int(index)
        self.research_slots = [
            s for s in self.research_slots if int(s.get("index", -1)) != index
        ]
        self._push_research_slots()

    def _drop_research_slot(self, slot):
        if slot is None:
            return
        self.research_slots = [
            s for s in self.research_slots
            if s is not slot and int(s.get("index", -1)) != int(slot.get("index", -1))
        ]
        self._push_research_slots()

    def _find_any_close(self, img):
        """Red/orange X on research, town, map, or a leftover popup."""
        return (research.find_close_button(img)
                or mapping.find_close_button(img)
                or dailies.find_close_button(img)
                or expedition.find_close_button(img)
                or quest_log.find_close_button(img)
                or swords.find_close_button(img)
                or blessing.find_close_button(img)
                or chaos_rift.find_close_button(img)
                or chaos_rift_market.find_close_button(img)
                or tome.find_close_button(img)
                or oracle_gift.find_close_button(img)
                or oracle.find_close_button(img)
                or pirates_price.find_close_button(img)
                or mapping.find_popup_close(img)
                or research.find_popup_close(img))

    def _run_accel_free(self):
        """Town -> library -> yellow Free, start a new research, then X until battle."""
        if not self._accel_active():
            return
        slot = self._accel_due_slot()
        if slot is None:
            return
        run = self.accelerated_on
        self._flow = (run, "Accelerated")
        self.report("accel", f"Accelerated: {slot['label']} has {self._fmt_mmss(slot['ends_at'] - time.time())} left")
        self.report("status", "Accelerated research: collecting Free")

        def _to_battle():
            _, img = self._snapshot()
            if img is None or isinstance(img, str):
                return False
            if _on_battle(img) and self._find_any_close(img) is None:
                return True
            return self._close_until_battle(
                self._find_any_close, "Accelerated", timeout=8.0, max_clicks=None)

        def _close_x_before_town():
            _, img = self._snapshot()
            if img is None or isinstance(img, str):
                return
            close = self._find_any_close(img)
            if not close:
                return
            self.report("accel", "Accelerated: X before town")
            self._step_click(close, "close button", pause=False)

        if not _to_battle():
            self._accel_retry_until = time.monotonic() + 20
            return
        opened = False
        for attempt in range(2):
            if not self._accel_active() or self.stopped.is_set():
                return
            _close_x_before_town()
            if not self._step_click(TOWN_CLICK, "town", pause=False):
                self._accel_retry_until = time.monotonic() + 20
                return
            self.stopped.wait(0.5)
            if not self._step_click(LIBRARY_CLICK, "library", pause=False):
                self._accel_retry_until = time.monotonic() + 20
                return
            self.stopped.wait(0.35)
            self._click_research_open_tab()
            _, img = self._snapshot()
            if img is not None and not isinstance(img, str):
                self._sync_research_slots(img)
            opened = True
            break
        if not opened:
            self.report("accel", "Accelerated: could not open the library")
            self._accel_retry_until = time.monotonic() + 20
            return
        _, free = self._wait_for(research.find_accel_free, 4)
        if not free:
            due_index = int(slot.get("index", 0))
            name = slot.get("label") or "research"
            remain = self._fmt_mmss(slot["ends_at"] - time.time())
            self.report("accel", f"Accelerated: no Free button, clearing {due_index + 1}. {name} {remain}")
            _, img = self._snapshot()
            if img is not None and not isinstance(img, str):
                self._sync_research_slots(img)
            else:
                self._drop_research_index(due_index)
            self._close_until_battle(
                self._find_any_close, "Accelerated", timeout=8.0, max_clicks=None)
            self._accel_retry_until = time.monotonic() + 20
            return
        if not self._step_click(free, "Free button", pause=False):
            self._accel_retry_until = time.monotonic() + 20
            return
        self.report("accel", "Accelerated: Free")
        self.stopped.wait(0.4)
        _, img = self._snapshot()
        if img is not None and not isinstance(img, str):
            self._sync_research_slots(img)
            self._research_start_new(img)
        else:
            self._drop_research_slot(slot)
        self._close_until_battle(
            self._find_any_close, "Accelerated", timeout=8.0, max_clicks=None)
        self._accel_retry_until = 0.0

    def _open_map_screen(self, quiet=False):
        """Open the map with M. Does not click the battle-icon or HUD Map button.

        M toggles the map, so this does not send M when the map is already open.
        """
        win, img = self._snapshot()
        if img is not None and not isinstance(img, str) and mapping.is_map_screen(img):
            return img
        hwnd = None if win is None else win.hwnd
        if not quiet:
            self.report("accel", "Map: sending M")
        capture.press_key(capture.VK_M, hwnd)
        self.stopped.wait(0.4)
        img, opened = self._wait_for(mapping.is_map_screen, 6)
        if opened:
            return img
        return None

    def _run_map_accel_free(self):
        """When the map clock is at 3:00 or below: M, click bottom-left Free, then hunt."""
        if not self._map_accel_active():
            return
        run = self.map_accel_on
        self._flow = (run, "Map accel")
        if self.map_accel_ends_at:
            remain = self.map_accel_ends_at - time.time()
            self.report("accel", f"Map: {self._fmt_mmss(remain)} left, collecting Free")
        else:
            self.report("accel", "Map: reading New missions clock")
        self.report("status", "Accelerated mapping: collecting Free")

        _, img = self._snapshot()
        if img is None or isinstance(img, str):
            self._map_accel_retry_until = time.monotonic() + 20
            return
        if not _on_battle(img):
            if not self._esc_until_battle("Map accel"):
                self._map_accel_retry_until = time.monotonic() + 20
                return

        img = self._open_map_screen()
        if img is None:
            self.report("accel", "Map: did not open")
            self._map_accel_retry_until = time.monotonic() + 20
            return
        _, free = self._wait_for(mapping.find_accel_free, 4)
        if free:
            if not self._step_click(free, "Free button", pause=False):
                self._map_accel_retry_until = time.monotonic() + 20
                return
            self.report("accel", "Map: Free")
            self.stopped.wait(0.8)
            _, img = self._snapshot()
            remain = None
            if img is not None and not isinstance(img, str):
                remain = self._sync_map_timer(img, reread=True, pause_on_fail=False)
            if remain is None or remain < MAP_SPECIAL_SEARCH_LO:
                self._commit_map_timer(MAP_CLOCK_MAX_SECONDS)
            self._long_type_skip = {}
            self._map_accel_retry_until = 0.0
            if self.mapping_on.is_set():
                self.report("log", "Mapping: after Free, starting map search")
                self._run_mapping(after_free=True)
                return
            self._esc_until_battle("Map accel")
            return
        self.report("accel", "Map: no Free button")
        self._sync_map_timer(img)
        remain = self._map_remain() if self.map_accel_ends_at else None
        if time.monotonic() < self._map_timer_pause_until and not self.map_accel_ends_at:
            self._map_accel_retry_until = self._map_timer_pause_until
        elif remain is not None and remain > ACCEL_FREE_SECONDS:
            self.report("accel", f"Map: {self._fmt_mmss(remain)}, waiting for 3:00")
            self._map_accel_retry_until = 0.0
        else:
            self._map_accel_retry_until = time.monotonic() + 20
        self._esc_until_battle("Map accel")

    def _step_click(self, point, what, pause=True):
        """Click a step of the running sequence, waiting out mouse use. False on timeout or toggle off.

        pause=False returns as soon as the click is sent so the next check can run immediately.
        Close/X clicks still wait CLOSE_WAIT_SECONDS unless pause already covers it.
        """
        flag, label = self._flow
        if flag is None:
            return False
        deadline = time.monotonic() + STEP_CLICK_TIMEOUT
        while time.monotonic() < deadline:
            if not self._work_alive():
                return False
            if label == "Accelerated" and not self.research_on.is_set():
                return False
            if label == "Map accel" and not self._map_accel_active():
                return False
            if label == "Map missions" and not self._map_mission_accel_active():
                return False
            if self.idle_pause_on and self._user_is_busy():
                deadline = time.monotonic() + STEP_CLICK_TIMEOUT
                self.stopped.wait(0.15)
                continue
            win, _ = self._snapshot()
            if win is not None and self._click(win, point[0], point[1], what, f"{label.lower()}: {what}"):
                if pause:
                    self.stopped.wait(STEP_WAIT_SECONDS)
                elif "close" in what.lower():
                    self.stopped.wait(CLOSE_WAIT_SECONDS)
                return True
            self.stopped.wait(0.15)
            self._track_user_input()
        self.report("log", f"{label}: gave up clicking the {what}")
        return False

    def _step_send_key(self, vk, what):
        """Send a key during a sequence, waiting out mouse use. False on timeout or toggle off."""
        flag, label = self._flow
        if flag is None:
            return False
        deadline = time.monotonic() + STEP_CLICK_TIMEOUT
        while time.monotonic() < deadline:
            if not self._work_alive():
                return False
            if label == "Accelerated" and not self.research_on.is_set():
                return False
            if label == "Map accel" and not self._map_accel_active():
                return False
            if label == "Map missions" and not self._map_mission_accel_active():
                return False
            if self.idle_pause_on and self._user_is_busy():
                deadline = time.monotonic() + STEP_CLICK_TIMEOUT
                self.stopped.wait(0.15)
                continue
            win, _ = self._snapshot()
            if win is not None and self._send_key(win, vk):
                self.report("log", f"{label}: sending {what}")
                return True
            self.stopped.wait(0.15)
            self._track_user_input()
        self.report("log", f"{label}: gave up sending {what}")
        return False

    def _step_open_upgrades(self):
        """Open Upgrades during a sequence. Click a hard-search hit; otherwise send U."""
        if self._upgrade_button_xy:
            return self._step_click(self._upgrade_button_xy, "Upgrades button", pause=False)
        return self._step_send_key(capture.VK_U, "U")

    def _close_until_battle(self, find_x, label, timeout=8.0, pause=False,
                            still_open=None, min_clicks=0, max_clicks=None):
        """Click the red X whenever it is visible, until it is gone and battle is back.

        Overlay dialogs can still show the battle HUD; still_open keeps looking
        until that screen is gone. Never click X on the battle screen itself.
        max_clicks=None keeps going as long as an X is found (idle timeout resets
        after each click). Hitting a click cap is not treated as success.
        """
        deadline = time.monotonic() + timeout
        next_x = 0.0
        clicks = 0
        while time.monotonic() < deadline:
            if not self._work_alive():
                return False
            if self._flow[1] == "Accelerated" and not self.research_on.is_set():
                return False
            if self._flow[1] == "Map accel" and not self._map_accel_active():
                return False
            if self._flow[1] == "Map missions" and not self._map_mission_accel_active():
                return False
            _, img = self._snapshot()
            if isinstance(img, str) or img is None:
                return False
            overlay = bool(still_open and still_open(img))
            on_battle = _on_battle_hud(img)
            room = max_clicks is None or clicks < max_clicks
            close = find_x(img)
            need_x = bool(close) and room and (overlay or not on_battle or clicks < min_clicks)
            if clicks >= min_clicks and not need_x and not overlay and on_battle:
                if clicks:
                    self.report("log", f"{label}: back on the battle screen")
                self._request_icon_scan()
                return True
            now = time.monotonic()
            if need_x and now >= next_x:
                if not self._step_click(close, "close button", pause=pause):
                    return False
                clicks += 1
                self.report("log", f"{label}: closed with X")
                next_x = time.monotonic() + 0.5
                if max_clicks is None:
                    deadline = time.monotonic() + timeout
                continue
            self.stopped.wait(0.15)
        self.report("log", f"{label}: could not get back to the battle screen")
        self._failsafe_recover("could not get back to the battle screen")
        return False

    def _click_icon(self, point, what, adjust=True):
        """Click a battle icon, then optionally nudge the window so the new screen paints."""
        if not self._step_click(point, what, pause=False):
            return False
        if adjust:
            self._adjust_window()
        return True

    def _wait_for(self, check, timeout):
        """Poll fresh screenshots until check(img) is truthy; return (img, result)."""
        deadline = time.monotonic() + timeout
        while True:
            if not self._work_alive():
                return None, None
            _, img = self._snapshot()
            if not isinstance(img, str):
                result = check(img)
                if result:
                    return img, result
            if time.monotonic() >= deadline:
                return None, None
            self.stopped.wait(0.12)

    def _run_research(self, win, icon):
        if not self.research_on.is_set():
            return
        self._flow = (self.research_on, "Research")
        self.report("log", f"Research: icon at {icon}, pausing upgrades")
        self._research_step("opening research screen")
        if not self._click_icon(icon, "research icon"):
            return

        def _after_research_click(img):
            wrong = expedition.wrong_overlay(img)
            if wrong:
                return wrong
            if research.is_research_screen(img):
                return "research"
            if mapping.is_map_screen(img):
                return "map"
            return None

        img, opened = self._wait_after_icon_click(
            _after_research_click, "research", "Research", "research", icon, timeout=6)
        if opened != "research":
            return
        img, _ = self._wait_for(research.is_research_screen, 4)
        if img is None:
            self._return_to_battle("Research", "research", icon)
            return

        if not self._click_research_open_tab():
            self._return_to_battle("Research", "research", icon)
            return
        _, img = self._snapshot()
        if img is None or isinstance(img, str):
            self._return_to_battle("Research", "research", icon)
            return

        for _ in range(2):
            claims = research.find_claim_buttons(img)
            if not claims:
                break
            self._research_step("claiming finished research")
            if not self._step_click(claims[0], "Claim button", pause=False):
                return
            self.report("research", "Claimed a finished research")
            now_wall = time.time()
            kept = [s for s in self.research_slots if s["ends_at"] > now_wall + 2]
            if len(kept) != len(self.research_slots):
                self.research_slots = kept
                self._push_research_slots()
            img, more = self._wait_for(research.find_claim_buttons, 0.8)
            if img is None:
                _, img = self._snapshot()
                if isinstance(img, str):
                    return
                break

        self._sync_research_slots(img)
        img, started = self._research_start_new(img)
        if img is None:
            return
        self._close_research_to_battle(started)

    def _research_start_new(self, img):
        """Search and start one new research on the open tree. Returns (img, started)."""
        if img is None or isinstance(img, str):
            return img, False
        tried = []
        done = []
        started = False
        for _ in range(len(self.research_order) + 2):
            if not self.research_on.is_set() or self.stopped.is_set():
                return img, started
            node, choice, key = self._choose_node(img, done=done, exclude=tried)
            if node is None:
                if choice == "column_exhausted":
                    self._research_step("right-most column empty")
                    if not self._step_click(research.EMPTY_COLUMN_CLICK, "research top", pause=False):
                        return None, started
                    self.stopped.wait(0.3)
                    _, img = self._snapshot()
                    if isinstance(img, str):
                        return None, started
                    return img, started
                self.report("log", "Research: found nothing to research")
                break
            self._research_step(f"choosing {choice}")
            if not self._step_click(node, "research node", pause=False):
                return None, started
            img, confirm = self._wait_for(research.find_research_confirm, 3)
            if confirm:
                self._research_step("confirming")
                if not self._step_click(confirm, "Research button", pause=False):
                    return None, started
                self.report("research", f"Started a new research: {choice}")
                started = True
                img, _ = self._wait_for(
                    lambda i: None if research.find_research_confirm(i) else i, 1.5)
                if img is None:
                    _, img = self._snapshot()
                    if isinstance(img, str):
                        return None, started
                break
            self.report("log", f"Research: no green Research button for {choice}, next in the list")
            tried.append(node)
            done.append(key)
            _, img = self._snapshot()
            if isinstance(img, str):
                return None, started
            popup_x = research.find_popup_close(img)
            if popup_x:
                if not self._step_click(popup_x, "popup close button", pause=False):
                    return None, started
                img, _ = self._wait_for(lambda i: i if research.is_research_screen(i) else None, 2)
                if img is None:
                    _, img = self._snapshot()
                    if isinstance(img, str):
                        return None, started
        return img, started

    def _close_research_to_battle(self, started):
        """Grab bottom slot timers, then two red X clicks back to battle."""
        if self.accelerated_on.is_set():
            self.stopped.wait(0.35)
            _, img = self._snapshot()
            if img is not None and not isinstance(img, str):
                self._sync_research_slots(img, force=True)
        self._research_step("returning to battle")
        if self._close_until_battle(
                lambda im: research.find_close_button(im) or research.find_popup_close(im),
                "Research", timeout=10.0,
                still_open=research.is_research_screen, max_clicks=2):
            if started:
                self._adjust_window()

    # --- mapping ---------------------------------------------------------

    def _mapping_step(self, text):
        self.report("status", f"Mapping: {text}")

    def _close_wrong_icon_screen(self, img, label, kind, icon):
        close = mapping.find_close_button(img) or expedition.find_close_button(img)
        if close:
            self._step_click(close, "close button", pause=False)
        if icon:
            self._mark_bad_icon(kind, icon)

    def _wait_after_icon_click(self, after_check, expected, label, kind, icon, timeout=5):
        """Wait for the panel after a battle-icon click. Retry twice if still on battle."""
        img, opened = self._wait_for(after_check, timeout)
        if opened == expected:
            return img, opened
        if opened:
            self.report("log", f"{label}: opened {opened}, closing with X")
            self._close_wrong_icon_screen(img, label, kind, icon)
            return None, None
        for n in range(1, ICON_CLICK_RETRIES + 1):
            self.report("log", f"{label}: click did nothing, retry {n}/{ICON_CLICK_RETRIES} in 0.5s")
            self.stopped.wait(ICON_CLICK_RETRY_WAIT)
            if self.stopped.is_set():
                return None, None
            if icon and not self._click_icon(icon, f"{label} icon", adjust=False):
                continue
            img, opened = self._wait_for(after_check, timeout)
            if opened == expected:
                self.report("log", f"{label}: retry {n}/{ICON_CLICK_RETRIES} opened")
                return img, opened
            if opened:
                self.report("log", f"{label}: opened {opened}, closing with X")
                self._close_wrong_icon_screen(img, label, kind, icon)
                return None, None
        if icon:
            self._mark_bad_icon(kind, icon)
        self.report("log", f"{label}: click did nothing, ignoring that spot")
        return None, None

    def _icon_click_failed(self, label, kind, icon):
        """Blacklist a ghost icon. Close a wrong screen; retry then ignore if still on battle."""
        _, img = self._snapshot()
        if isinstance(img, str) or img is None:
            if icon:
                self._mark_bad_icon(kind, icon)
            return False
        wrong = expedition.wrong_overlay(img)
        if wrong and not _on_battle(img):
            self.report("log", f"{label}: opened {wrong}, closing with X")
            self._close_wrong_icon_screen(img, label, kind, icon)
            return False
        if _on_battle(img):
            for n in range(1, ICON_CLICK_RETRIES + 1):
                self.report("log", f"{label}: click did nothing, retry {n}/{ICON_CLICK_RETRIES} in 0.5s")
                self.stopped.wait(ICON_CLICK_RETRY_WAIT)
                if self.stopped.is_set():
                    return False
                if icon and not self._click_icon(icon, f"{label} icon", adjust=False):
                    continue
                img, left = self._wait_for(
                    lambda im: True if im is not None and not _on_battle(im) else None, 5)
                if left:
                    self.report("log", f"{label}: retry {n}/{ICON_CLICK_RETRIES} opened a screen")
                    return True
            if icon:
                self._mark_bad_icon(kind, icon)
            self.report("log", f"{label}: click did nothing, ignoring that spot")
            return False
        if icon:
            self._mark_bad_icon(kind, icon)
        self._return_to_battle(label, kind, icon)
        return False

    def _refresh_long_skips(self):
        """Drop a long type once the map clock it was skipped against has reset."""
        now = time.time()
        for kind, until in list(self._long_type_skip.items()):
            if now >= float(until or 0):
                self._long_type_skip.pop(kind, None)

    def _long_type_skipped(self, kind):
        if self._map_v10_full_search:
            return False
        self._refresh_long_skips()
        return kind in self._long_type_skip

    def _arm_long_type(self, kind):
        if self._map_v10_full_search or kind in self._long_type_skip:
            return False
        remain = self._map_remain()
        if self._map_clock_valid(remain):
            until = time.time() + remain
        else:
            until = time.time() + MAP_CLOCK_MAX_SECONDS
        self._long_type_skip[kind] = until
        return True

    def _maybe_arm_map_special_miss(self, types=None):
        """After one search cycle, skip a long type until the map clock resets.

        Same rule as a short mission: not found, or every pin was already in progress.
        The 05:55-06:00 window still decides when longs are searched at all.
        """
        names = []
        for kind, label in (types or MAP_V10_MISSION_TYPES):
            st = (self._map_special_stats or {}).get(kind)
            if not st or not st["searched"] or st["started"]:
                continue
            if st["found"] and not st["busy"]:
                continue
            if self._arm_long_type(kind):
                names.append(label.split()[0])
        if names:
            self.report(
                "log",
                "Mapping: skip " + "/".join(names) + " until the map timer resets",
            )

    def _map_try_named_icon(self, img, finder, label, tried, area=None):
        """Click a named map-pin template once.

        Returns (img, started, tried, found, busy).
        """
        if img is None or self.stopped.is_set():
            return img, False, tried, False, False
        if not self.mapping_on.is_set() and not self._map_v10_full_search:
            return img, False, tried, False, False
        point = finder(img, area) if area is not None else finder(img)
        if not point:
            self.report("log", f"Mapping: no {label}")
            return img, False, tried, False, False
        if any(abs(point[0] - ex) < 40 and abs(point[1] - ey) < 40 for ex, ey in tried):
            self.report("log", f"Mapping: {label} already tried at {point}")
            return img, False, tried, True, False
        if (area is not None
                and not mapping.point_in_area(point, area)
                and not (label in MAP_EXTRA_STRIP_LABELS
                         and mapping.point_in_area(point, mapping.NAVAL_EXTRA_AREA))):
            self.report("log", f"Mapping: no {label}")
            return img, False, tried, False, False
        self.report("log", f"Mapping: {label} at {point}")
        img, status = self._map_try_point(img, point, None, label, tried)
        return img, status == "start", tried, True, status == "busy"

    def _map_try_point(self, img, point, seconds, method, tried, start_wait=4):
        """Click one map point. Returns (img, 'start'|'busy'|None)."""
        choice = f"mission at {point} ({mapping.describe_seconds(seconds)}, {method})"
        self._mapping_step(f"opening {choice}")
        if not self._step_click(point, "mission", pause=False):
            return None, None
        tried.append(point)

        def _after_pin(im):
            start = mapping.find_start_button(im)
            if start:
                return ("start", start)
            if mapping.is_busy_mission_popup(im):
                return ("busy", mapping.find_busy_close(im))
            return None

        _, result = self._wait_for(_after_pin, start_wait)
        if result and result[0] == "start":
            self._mapping_step("starting the mission")
            point = result[1]
            if self.start_mission_y_fix_on:
                dy = int(self.start_mission_y_fix or 0)
                point = (point[0], point[1] + dy)
                if dy:
                    self.report(
                        "log",
                        f"Mapping: Start mission Y {dy:+d} -> {point[0]},{point[1]}",
                    )
            if not self._step_click(point, "Start mission button"):
                return None, None
            self.report("log", f"Mapping: started {choice}")
            _, img = self._snapshot()
            if isinstance(img, str):
                return None, None
            return img, "start"
        if result and result[0] == "busy":
            close = result[1]
            self.report("log", f"Mapping: in-progress popup for {choice}, closing")
            if not self._step_click(close, "popup close button", pause=False):
                return None, None
            self.stopped.wait(0.3)
            _, img = self._snapshot()
            if isinstance(img, str):
                return None, None
            return img, "busy"
        self.report("log", f"Mapping: no Start mission button for {choice}")
        _, img = self._snapshot()
        if isinstance(img, str):
            return None, None
        popup_x = mapping.find_busy_close(img) or mapping.find_popup_close(img)
        if popup_x:
            if not self._step_click(popup_x, "popup close button", pause=False):
                return None, None
            _, img = self._snapshot()
            if isinstance(img, str):
                return None, None
        return img, None

    def _map_shotgun(self, img, missions, method, tried):
        """Click every candidate until a Start popup appears. Returns (img, started, tried)."""
        started = 0
        self.report("log", f"Mapping: {method}, clicking {len(missions)} location(s) until a popup")
        for mission in missions:
            alive = self._map_v10_work_on()
            if not alive or self.stopped.is_set():
                return img, started, tried
            point = mission[0]
            img, opened = self._map_try_point(
                img, point, mission[1], method, tried, start_wait=1.2)
            if img is None:
                return None, started, tried
            if opened == "start":
                started += 1
                break
        return img, started, tried

    # --- mapping ---------------------------------------------------------

    def _map_mission_accel_active(self):
        return (self.map_mission_accel_on.is_set()
                and self.mapping_on.is_set())

    def _map_mission_timer_known(self):
        return float(self.map_mission_ends_at or 0) > 0 and not self.map_mission_empty

    def _map_mission_remain(self):
        return float(self.map_mission_ends_at or 0) - time.time()

    def _map_mission_expired(self):
        return self._map_mission_timer_known() and self._map_mission_remain() <= 0

    def _map_mission_accel_due(self):
        if not self._map_mission_timer_known():
            return False
        remain = self._map_mission_remain()
        return 0 < remain <= ACCEL_FREE_SECONDS

    def _push_map_mission_timer(self):
        self.report("map_mission_timer", float(self.map_mission_ends_at or 0))

    def _mark_map_mission_empty(self):
        self.map_mission_ends_at = 0.0
        self.map_mission_empty = True
        self._map_mission_grab_pause_until = 0.0
        self._push_map_mission_timer()
        self.report("accel", "Mapping: top quest not read, retry after next map update")

    def _pause_map_mission_grab(self):
        """A number was read, but it is not a usable quest timer. Try again in 30 min."""
        self.map_mission_ends_at = 0.0
        self.map_mission_empty = False
        self._map_mission_grab_pause_until = time.monotonic() + MAP_MISSION_BAD_PAUSE
        self._push_map_mission_timer()
        self.report("accel", "Mapping: grab timer saw a number, retry in 30 min")

    def _finish_unreadable_quest_timer(self):
        if self._grab_timer_saw_number:
            self._pause_map_mission_grab()
        else:
            self._mark_map_mission_empty()
        return 0

    def _commit_map_mission_timer(self, remain):
        self._map_mission_grab_pause_until = 0.0
        self.map_mission_empty = False
        self.map_mission_ends_at = time.time() + max(0, remain)
        self._push_map_mission_timer()
        self.report("accel", f"Mapping: top quest {self._fmt_mmss(remain)}")

    def _clear_map_mission_timer(self):
        """Forget the top-quest clock without marking the slot empty."""
        self.map_mission_ends_at = 0.0
        self.map_mission_empty = False
        self._push_map_mission_timer()

    def _unlock_map_mission_empty(self):
        """Map battle-icon found: drop the top-quest clock. Grab again when the icon is gone."""
        self._map_mission_grab_pause_until = 0.0
        if not self.map_mission_empty and not self._map_mission_timer_known():
            return
        self._clear_map_mission_timer()
        self.report("accel", "Mapping: top quest timer reset, grab when map icon is gone")

    def _sync_map_mission_timer(self, img, popup=False):
        return self._try_quest_timer_reads(img, popup=popup)

    def _read_quest_timer(self, img, popup=False, method=None):
        if img is None or isinstance(img, str):
            return None, ""
        remain, blob = mapping.peek_quest_timer(img, popup=popup, method=method)
        if remain is None or remain <= 0:
            return None, blob
        return remain, blob

    def _quest_agree_count(self, samples, remain, long_read):
        """Earlier samples within 1 min, counted only on the same side of 2h."""
        return sum(
            1 for prev in samples
            if (prev >= MAP_MISSION_LONG_SECONDS) == long_read
            and abs(remain - prev) <= MAP_MISSION_AGREE_SECONDS
        )

    def _quest_long_pair(self, samples):
        """Two 2h–9h reads already agree, so this stage may run to 10 tries."""
        longs = [s for s in samples if s >= MAP_MISSION_LONG_SECONDS]
        return any(
            abs(a - b) <= MAP_MISSION_AGREE_SECONDS
            for i, a in enumerate(longs)
            for b in longs[:i]
        )

    def _try_quest_timer_reads(self, img=None, popup=False, retries=MAP_MISSION_TIMER_RETRIES,
                               method=None, samples=None):
        """Agreeing reads, each at most 9h. Tries are 1s apart.

        Under 2h, two reads within 1 minute confirm. A 2h–9h read needs four
        such reads. The second of those stretches this stage from 6 tries to 10.
        The panel and the popup each stop at 10. The later agreeing time is kept.
        Two reads under 2h still confirm on their own.
        """
        if img is None or isinstance(img, str):
            _, img = self._snapshot()
        if img is None or isinstance(img, str):
            return None
        method = method or "plain"
        where = "top quest popup" if popup else "top quest"
        if samples is None:
            samples = []
        attempts = (MAP_MISSION_TIMER_ATTEMPTS_LONG
                    if self._quest_long_pair(samples) else retries + 1)
        n = 0
        while n < attempts:
            if n:
                self.stopped.wait(1.0)
                if self.stopped.is_set() or not self._work_alive():
                    return None
                _, img = self._snapshot()
                if img is None or isinstance(img, str):
                    return None
            remain, blob = self._read_quest_timer(img, popup=popup, method=method)
            long_read = (isinstance(remain, (int, float))
                         and MAP_MISSION_LONG_SECONDS <= remain <= MAP_MISSION_MAX_SECONDS)
            extended = False
            if (long_read and attempts < MAP_MISSION_TIMER_ATTEMPTS_LONG
                    and self._quest_agree_count(samples, remain, True) >= 1):
                attempts = MAP_MISSION_TIMER_ATTEMPTS_LONG
                extended = True
            got = blob.strip() or "(no text)"
            self.report(
                "accel",
                f"Mapping: grab timer {where} got {got!r} ({n + 1}/{attempts})",
            )
            if extended:
                self.report(
                    "accel",
                    f"Mapping: grab timer {where} two 2h+ reads, retrying up to {attempts}",
                )
            if any(ch.isdigit() for ch in (blob or "")) or (
                    isinstance(remain, (int, float)) and remain > 0):
                self._grab_timer_saw_number = True
            n += 1
            if remain is None or remain <= 0:
                continue
            if remain > MAP_MISSION_MAX_SECONDS:
                self.report(
                    "accel",
                    f"Mapping: grab timer {where} {self._fmt_mmss(remain)} over 9h, ignored",
                )
                continue
            agreed = self._quest_agree_count(samples, remain, long_read)
            need = MAP_MISSION_LONG_CONFIRM if long_read else 2
            if agreed + 1 >= need:
                self._commit_map_mission_timer(remain)
                return remain
            samples.append(remain)
        return None

    def _map_v10_grab_mission_timer(self, img=None):
        """Read the top-quest timer. Left-panel box, then open the quest and read the popup."""
        self._grab_timer_saw_number = False
        if img is None or isinstance(img, str):
            _, img = self._snapshot()
        if img is None or isinstance(img, str) or not mapping.is_map_screen(img):
            self.report("accel", "Mapping: grab timer, not on the map")
            self._mark_map_mission_empty()
            return 0
        original = capture.cursor_pos()
        try:
            return self._grab_top_quest_timer()
        finally:
            capture.restore_cursor(original)
            self._last_cursor = capture.cursor_pos()

    def _grab_top_quest_timer(self):
        x, y = mapping.TOP_QUEST_CLICK
        self._move_cursor(x, y)
        self.stopped.wait(0.15)
        # Panel and popup share one list. 1:06:13 on the panel and 1:06:05
        # on the popup is the second finding, and 1:06:05 is the time kept.
        # A 2h–9h time needs four agreeing reads. The second of those stretches
        # the stage in progress, and the popup after it, to 10 tries.
        samples = []
        remain = self._try_quest_timer_reads(popup=False, samples=samples)
        if remain is not None:
            return remain
        self.report("accel", "Mapping: grab timer, top quest not read, opening quest")
        if not self._step_click(mapping.TOP_QUEST_CLICK, "top map quest", pause=False):
            return self._finish_unreadable_quest_timer()
        self.stopped.wait(0.45)
        remain = self._try_quest_timer_reads(popup=True, samples=samples)
        _, snap = self._snapshot()
        if snap is not None and not isinstance(snap, str):
            close = mapping.find_popup_close(snap)
            if close:
                self._step_click(close, "popup close button", pause=False)
                self.stopped.wait(0.3)
        if remain is not None:
            return remain
        return self._finish_unreadable_quest_timer()

    def _map_v10_leave_map(self):
        label = self._flow[1] if self._flow else "Mapping"
        return self._close_until_battle(
            self._find_any_close, label, timeout=8.0,
            still_open=mapping.is_map_screen, max_clicks=None)

    def _esc_until_battle(self, label):
        """Press ESC until the battle HUD is back and the map is closed."""
        hwnd = None
        for n in range(6):
            if self.stopped.is_set() or not self._work_alive():
                return False
            win, img = self._snapshot()
            if win is not None:
                hwnd = win.hwnd
            if img is None or isinstance(img, str):
                return False
            if _on_battle_hud(img) and not mapping.is_map_screen(img):
                if n:
                    self.report("log", f"{label}: back on the battle screen")
                self._request_icon_scan()
                return True
            capture.press_escape(hwnd)
            self.report("log", f"{label}: ESC {n + 1}")
            self.stopped.wait(0.45)
        self.report("log", f"{label}: could not get back to the battle screen")
        self._failsafe_recover("could not get back to the battle screen")
        return False

    def _map_v10_claim(self, img, wait=0.0):
        """Collect a finished mission when Okay or a green Claim is showing."""
        confirm = None
        if wait:
            img, confirm = self._wait_for(mapping.find_claim_popup, wait)
        elif img is not None and not isinstance(img, str):
            confirm = mapping.find_claim_popup(img)
        if not confirm:
            if img is None or isinstance(img, str) or mapping.find_claim_button(img) is None:
                _, img = self._snapshot()
                return None if isinstance(img, str) else img
            if not self._step_click(mapping.CLAIM_CLICK, "Claim slot", pause=False):
                return img
            self.stopped.wait(0.35)
            img, confirm = self._wait_for(mapping.find_claim_popup, 2)
            if not confirm:
                _, img = self._snapshot()
                return None if isinstance(img, str) else img
        kind, okay = confirm
        if kind != "green":
            img, _ = self._map_in_progress_esc(img)
            return img
        self._mapping_step("confirming the claim")
        if not self._step_click(okay, "Okay button"):
            return None
        img, _ = self._wait_for(mapping.is_map_screen, 5)
        return img

    def _map_v10_work_on(self):
        if self.stopped.is_set() or not self._work_alive():
            return False
        return self.mapping_on.is_set() or self._map_v10_full_search

    def _map_v10_enabled_types(self):
        search = getattr(self, "map_v10_search", None) or {}
        labels = dict(MAP_V10_MISSION_TYPES)
        order = getattr(self, "map_v10_order", None) or list(MAP_V10_MISSION_KEYS)
        return [(kind, labels[kind]) for kind in order
                if kind in labels and search.get(kind, True)]

    def _map_v10_specials_in_window(self):
        if self._map_v10_full_search:
            return True
        remain = self._map_remain()
        return MAP_SPECIAL_SEARCH_LO <= remain <= MAP_SPECIAL_SEARCH_HI

    def _map_v10_skip_special(self, kind):
        if self._map_v10_full_search:
            return False
        return self._long_type_skipped(kind)

    def _map_v10_snapshot_map(self):
        _, img = self._snapshot()
        if img is None or isinstance(img, str) or not mapping.is_map_screen(img):
            self.report("log", "Mapping: map closed, stopping")
            return None
        return img

    def _map_v10_open_from_icon(self, icon):
        """Map battle-icon was found. Open with M, never by clicking the column.

        The crystal can appear in that slot between the find and the click.
        The old click then opened the temple, the title check missed it, and
        the retry logged "click did nothing" while still on empower.
        """
        self.report("log", f"Mapping: icon at {icon}, opening the map with M")
        self._mapping_step("opening the map")
        _, img = self._snapshot()
        if img is not None and not isinstance(img, str) and self._empower_view_open(img):
            self.report("log", "Mapping: temple is open, not sending M")
            return None
        img = self._open_map_screen(quiet=True)
        if img is None:
            self.report("log", "Mapping: M did not open the map")
        return img

    def _map_v10_ensure_map(self, icon=None):
        _, img = self._snapshot()
        if img is not None and not isinstance(img, str) and mapping.is_map_screen(img):
            return img
        if icon:
            return self._map_v10_open_from_icon(icon)
        if img is not None and not isinstance(img, str) and _on_battle(img):
            found = mapping.find_map_icon(img)
            if found and not self._is_bad_icon("map", found):
                return self._map_v10_open_from_icon(found)
        img = self._open_map_screen()
        if img is None:
            self.report("log", "Mapping: map did not open")
        return img

    def _map_v10_try_green_claim(self, img):
        """If the green Claim pill is showing, click Claim slot and Okay."""
        if img is None or isinstance(img, str):
            return img, False
        popup = mapping.find_claim_popup(img)
        green = mapping.find_claim_button(img)
        if not green and not (popup and popup[0] == "green"):
            return img, False
        self.report("log", "Mapping: green claim")
        self._mapping_step("claiming a finished mission")
        if not (popup and popup[0] == "green"):
            if not self._step_click(mapping.CLAIM_CLICK, "Claim slot", pause=False):
                return img, False
            self.report("log", f"Mapping: Claim slot {mapping.CLAIM_CLICK}")
            self.stopped.wait(0.4)
            img, popup = self._wait_for(mapping.find_claim_popup, 3)
        if not popup:
            self.report("log", "Mapping: no Okay after Claim slot")
            _, img = self._snapshot()
            return (None if isinstance(img, str) else img), False
        kind, okay = popup
        if kind != "green":
            return self._map_in_progress_esc(img)
        self._mapping_step("confirming the claim")
        if not self._step_click(okay, "Okay button"):
            return None, False
        img, _ = self._wait_for(mapping.is_map_screen, 5)
        return img, True

    def _short_skip_names(self):
        """Short types already missing or in progress, kept off the list until the map timer resets."""
        self._refresh_short_skips()
        return [kind for kind, _label in self._map_short_enabled_types()
                if self._short_type_skipped(kind)]

    def _log_outside_clock_skips(self):
        """One line for every long type outside 05:55-06:00 plus shorts already skipped.

        Logged again when another short joins the skip list, so swords is on the
        line once the search has moved on to treasure.
        """
        if self._map_v10_full_search or self._map_v10_specials_in_window():
            return False
        enabled = self._map_v10_enabled_types()
        if not enabled:
            return False
        names = [label.split()[0] for _, label in enabled]
        names.extend(self._short_skip_names())
        line = (
            f"Mapping: skip {'/'.join(names)}, clock "
            f"{self._fmt_mmss(max(0, self._map_remain()))} outside 05:55-06:00"
        )
        if line == self._outside_clock_skip_logged:
            return True
        self._outside_clock_skip_logged = line
        self.report("log", line)
        return True

    def _map_v10_search_one_special(self, img, finder, label, kind, tried, area=None):
        """Try this special until started, gone, or only in-progress pins remain."""
        st = self._map_special_stats.setdefault(
            kind, {"searched": False, "found": False, "started": False, "busy": 0})
        if not self._map_v10_specials_in_window() or self._map_v10_skip_special(kind):
            return img, False, False
        st["searched"] = True
        found_any = False
        for _ in range(8):
            if not self._map_v10_work_on():
                return img, False, found_any
            img, started, tried, found, busy = self._map_try_named_icon(
                img, finder, label, tried, area=area)
            if img is None:
                return None, False, found_any
            if found:
                found_any = True
                st["found"] = True
            if busy:
                st["busy"] += 1
            if started:
                st["started"] = True
                return img, True, True
            if not found:
                return img, False, found_any
            if busy:
                continue
            return img, False, True
        return img, False, found_any

    def _map_v10_slide_up(self):
        self._slide_map(*SLIDE_UP_GRAB, 0, SLIDE_VERTICAL_PIXELS)

    def _map_v10_slide_down(self):
        self._slide_map(*SLIDE_DOWN_GRAB, 0, -SLIDE_VERTICAL_PIXELS)

    def _map_v10_special_extra_look(self, img, finder, label, kind, tried):
        """Missing icon: slide up, upper box, down twice, lower box, up to middle."""
        if img is None or not self._map_v10_work_on():
            return img, False
        self.report("log", f"Mapping: extra look {label}, sliding up")
        self._mapping_step(f"extra look {label}, sliding up")
        self._map_v10_slide_up()
        self.stopped.wait(0.35)
        img = self._map_v10_snapshot_map()
        if img is None:
            return None, False
        img, started, _ = self._map_v10_search_one_special(
            img, finder, label, kind, tried, area=mapping.MAP_UPPER_SEARCH)
        if img is None:
            return None, False
        if started:
            self.report("log", f"Mapping: {label} started on the upper search box")
            self._map_v10_slide_down()
            return img, True
        self.report("log", f"Mapping: extra look {label}, sliding down twice")
        self._map_v10_slide_down()
        self.stopped.wait(0.35)
        if not self._map_v10_work_on():
            return img, False
        self._map_v10_slide_down()
        self.stopped.wait(0.35)
        img = self._map_v10_snapshot_map()
        if img is None:
            return None, False
        img, started, _ = self._map_v10_search_one_special(
            img, finder, label, kind, tried, area=mapping.MAP_LOWER_SEARCH)
        if img is None:
            return None, False
        if started:
            self.report("log", f"Mapping: {label} started on the lower search box")
        self._map_v10_slide_up()
        self.stopped.wait(0.3)
        return img, started

    def _map_v10_search_long_missions(self, img):
        """Ticked long missions, in options order. Extra look per type if the icon is missing."""
        if img is None or not self._map_v10_work_on():
            return img, False
        types = self._map_v10_enabled_types()
        if not types:
            self.report("log", "Mapping: no long missions selected")
            return img, False
        tried = []
        for kind, label in types:
            if not self._map_v10_work_on():
                return img, False
            img = self._map_v10_snapshot_map()
            if img is None:
                return None, False
            img, started, found = self._map_v10_search_one_special(
                img, self._long_mission_finder(kind), label, kind, tried)
            if img is None:
                return None, False
            if started:
                return img, True
            if (not found
                    and self._map_v10_specials_in_window()
                    and not self._map_v10_skip_special(kind)):
                img, started = self._map_v10_special_extra_look(
                    img, self._long_mission_finder(kind), label, kind, tried)
                if img is None:
                    return None, False
                if started:
                    return img, True
        return img, False

    def _long_mission_finder(self, kind):
        """Stock map pin, or the uploaded picture for titan, shadow, and sacred."""
        stock = {
            "naval": mapping.find_naval_mission,
            "monster": mapping.find_monster_mission,
            "guardian": mapping.find_guardian_mission,
            "titan": mapping.find_titan_mission,
            "shadow": mapping.find_shadow_mission,
            "sacred": mapping.find_sacred_mission,
        }[kind]
        if self.map_long_icon.get(kind) != "own":
            return stock
        path = self.map_long_icon_path.get(kind) or ""
        if not path:
            return lambda img, area=None: None

        def finder(img, area=None, path=path, kind=kind):
            return mapping.find_custom_long_mission(
                img, path, area=area, name=f"map_{kind}")

        return finder

    def _map_in_progress_esc(self, img=None):
        """In-progress popup: click Free when it is showing, otherwise ESC.

        Returns (img, claimed). A Free click that opens a green Okay counts as claimed.
        """
        if img is None or isinstance(img, str):
            _, img = self._snapshot()
        free = None
        if img is not None and not isinstance(img, str):
            free = mapping.find_mission_free(img)
        if free:
            self.report("log", f"Mapping: Free at {free}")
            if not self._step_click(free, "Free button", pause=False):
                return None, False
            self.stopped.wait(0.5)
            img, confirm = self._wait_for(mapping.find_claim_popup, 3)
            if confirm and confirm[0] == "green":
                self._mapping_step("confirming the claim")
                if not self._step_click(confirm[1], "Okay button"):
                    return None, False
                img, _ = self._wait_for(mapping.is_map_screen, 5)
                return img, True
        self.report("log", "Mapping: in progress, ESC")
        win, _ = self._snapshot()
        capture.press_escape(None if win is None else win.hwnd)
        self.stopped.wait(0.4)
        img, _ = self._wait_for(mapping.is_map_screen, 5)
        return img, False

    def _map_short_enabled_types(self):
        search = getattr(self, "map_short_search", None) or {}
        labels = dict(MAP_SHORT_MISSION_TYPES)
        order = getattr(self, "map_short_order", None) or list(MAP_SHORT_MISSION_KEYS)
        return [(kind, labels[kind]) for kind in order
                if kind in labels and search.get(kind, True)]

    def _refresh_short_skips(self):
        """Drop short pin blocks and per-type skips once the map clock resets.

        Locations and type skips clear together. Otherwise swords and treasure
        can stay skipped while scout, last in the order, is still searched.
        """
        now = time.time()
        ends = float(self.map_accel_ends_at or 0)
        remain = self._map_remain()
        new_window = (MAP_SPECIAL_SEARCH_LO <= remain <= MAP_SPECIAL_SEARCH_HI
                      and abs(ends - self._short_window_cleared) > 120)
        if new_window:
            self._short_window_cleared = ends
        pins_cleared = False
        if self._short_blocked:
            if self._short_blocked_cycle:
                pins_expired = now >= self._short_blocked_cycle or abs(ends - self._short_blocked_cycle) > 120
            else:
                pins_expired = now >= self._short_blocked_until
            if pins_expired or new_window:
                self._short_blocked = []
                pins_cleared = True
                why = "long-mission window" if new_window and not pins_expired else "map timer reset"
                self.report("log", f"Mapping: {why}, short-mission locations cleared")
        labels = dict(MAP_SHORT_MISSION_TYPES)
        due = set()
        if pins_cleared:
            due = set(self._short_type_skip)
            self._short_type_skip.clear()
        else:
            for kind, until in list(self._short_type_skip.items()):
                if now >= float(until or 0):
                    self._short_type_skip.pop(kind, None)
                    due.add(kind)
        if due:
            order = list(getattr(self, "map_short_order", None) or MAP_SHORT_MISSION_KEYS)
            names = [labels.get(kind, kind) for kind in order if kind in due]
            names.extend(labels.get(kind, kind) for kind in due if kind not in order)
            self.report(
                "log",
                "Mapping: map timer reset, " + ", ".join(names) + " search resumed",
            )

    def _short_blocked_points(self, view):
        """Started / in-progress short pins in this view; all cleared once the map clock resets."""
        self._refresh_short_skips()
        return [(x, y) for v, x, y in self._short_blocked if v == view]

    def _short_type_skipped(self, kind):
        if self._map_v10_full_search:
            return False
        self._refresh_short_skips()
        return kind in self._short_type_skip

    def _arm_short_type(self, kind, label, why):
        if self._map_v10_full_search or kind in self._short_type_skip:
            return
        remain = self._map_remain()
        if self._map_clock_valid(remain):
            until = time.time() + remain
        else:
            until = time.time() + MAP_CLOCK_MAX_SECONDS
        self._short_type_skip[kind] = until
        if not self._log_outside_clock_skips():
            self.report("log", f"Mapping: {label} {why}, skip until the map timer resets")

    def _finish_short_types(self, types, stats):
        """Skip a short type until the map clock resets unless this view started it."""
        for kind, label in types:
            st = stats.get(kind) or {}
            if st.get("started"):
                continue
            if st.get("found", 0) == 0:
                why = "not found"
            elif st.get("busy", 0) and not st.get("other"):
                why = "in progress"
            else:
                why = "not started"
            self._arm_short_type(kind, label, why)

    def _block_short_point(self, view, point, why):
        if not self._short_blocked:
            valid = self._map_clock_valid(self._map_remain())
            self._short_blocked_cycle = float(self.map_accel_ends_at) if valid else 0.0
            self._short_blocked_until = time.time() + MAP_CLOCK_MAX_SECONDS
        self._short_blocked.append((view, point[0], point[1]))
        self.report("log", f"Mapping: {why} short mission at {point}, skipping it until the map timer resets")

    def _map_search_short_view(self, img, types, tried, stats, area=None, view="middle", arm_skips=False):
        """Ticked short missions in one map view, in options order.

        arm_skips marks a type until the map timer resets when this view missed it
        or every pin was already in progress. Slide searches leave this off.

        Returns (img, started, aborted).
        """
        blocked = self._short_blocked_points(view)
        for kind, label in types:
            st = stats[kind]
            seen = busy = other = 0
            started_kind = False
            for _ in range(MAP_SHORT_PINS_PER_TYPE):
                if img is None or not self._map_v10_work_on():
                    if arm_skips and not started_kind:
                        self._finish_short_types(
                            [(kind, label)],
                            {kind: {"found": seen, "busy": busy, "other": other, "started": False}})
                    return img, False, True
                point = mapping.find_short_mission(img, kind, area, list(tried) + blocked)
                if not point:
                    break
                seen += 1
                st["found"] += 1
                self.report("log", f"Mapping: {label} at {point}")
                img, status = self._map_try_point(img, point, None, label, tried)
                if status in ("start", "busy"):
                    self._block_short_point(view, point, "started" if status == "start" else "in-progress")
                    blocked.append(point)
                if status == "busy":
                    busy += 1
                    st["busy"] += 1
                elif status == "start":
                    started_kind = True
                else:
                    other += 1
                    st["other"] += 1
                if img is None:
                    if arm_skips and not started_kind:
                        self._finish_short_types(
                            [(kind, label)],
                            {kind: {"found": seen, "busy": busy, "other": other, "started": False}})
                    return None, False, True
                if status == "start":
                    return img, True, False
            if arm_skips and not started_kind:
                self._finish_short_types(
                    [(kind, label)],
                    {kind: {"found": seen, "busy": busy, "other": other, "started": False}})
        return img, False, False

    def _map_search_short_missions(self, img, tried):
        """Short missions in options order on the middle view.

        A type that is missing or only in progress is skipped until the map timer
        resets, before any slide. A reset clears those skips before this search,
        so it starts at the top of the order. Slides search only types that are
        still active. Then return to the middle view.
        """
        if img is None or not self._map_v10_work_on():
            return img, False
        types = self._map_short_enabled_types()
        if not types:
            return img, False
        self._refresh_short_skips()
        active = [(kind, label) for kind, label in types if not self._short_type_skipped(kind)]
        if self._short_skip_names():
            self._log_outside_clock_skips()
        if not active:
            return img, False
        stats = {kind: {"found": 0, "busy": 0, "other": 0} for kind, _ in active}
        img, started, aborted = self._map_search_short_view(
            img, active, tried, stats, arm_skips=True)
        if self._outside_clock_skip_logged is None:
            self._log_outside_clock_skips()
        if img is None or started or aborted:
            return img, bool(started)
        active = [(kind, label) for kind, label in types if not self._short_type_skipped(kind)]
        if not active:
            return img, False
        self.report("log", "Mapping: short missions, sliding up, " + "/".join(k for k, _ in active))
        self._mapping_step("short missions, sliding up")
        self._map_v10_slide_up()
        self.stopped.wait(0.35)
        img = self._map_v10_snapshot_map()
        if img is None:
            return None, False
        img, started, aborted = self._map_search_short_view(
            img, active, tried, stats, mapping.MAP_UPPER_SEARCH, view="upper")
        if img is None or aborted:
            return img, False
        if started:
            self.report("log", "Mapping: short mission started on the upper search box")
            self._map_v10_slide_down()
            return img, True
        self.report("log", "Mapping: short missions, sliding down twice, " + "/".join(k for k, _ in active))
        self._map_v10_slide_down()
        self.stopped.wait(0.35)
        if not self._map_v10_work_on():
            return img, False
        self._map_v10_slide_down()
        self.stopped.wait(0.35)
        img = self._map_v10_snapshot_map()
        if img is None:
            return None, False
        img, started, aborted = self._map_search_short_view(
            img, active, tried, stats, mapping.MAP_LOWER_SEARCH, view="lower")
        if img is None or aborted:
            return img, False
        if started:
            self.report("log", "Mapping: short mission started on the lower search box")
        else:
            self.report("log", "Mapping: no short mission started")
        self._map_v10_slide_up()
        self.stopped.wait(0.3)
        return img, started

    def _map_v10_search_regular(self, img, tried, area=None):
        """Normal pins, yellow pin, dark plate."""
        if img is None or not self._map_v10_work_on():
            return img, False
        if area is not None:
            x0, y0, x1, y1 = area
            self.report("log", f"Mapping: regular {x0},{y0} - {x1},{y1}")
        searches = (
            ("normal", mapping.find_missions),
            ("yellow pin", mapping.find_yellow_pin_missions),
            ("dark plate", mapping.find_dark_plate_missions),
        )
        for method, finder in searches:
            if img is None or not self._map_v10_work_on():
                return img, False
            found = finder(img, area) if area is not None else finder(img)
            missions = list(found)
            if area is not None:
                missions = [m for m in missions if mapping.point_in_area(m[0], area)]
            if not missions:
                if area is not None:
                    self.report("log", f"Mapping: regular no {method}")
                continue
            if method == "normal" and area is None:
                seen = ", ".join(
                    f"{mapping.describe_seconds(m[1])} d={mapping.describe_digits(m[3], m[4])}@{m[0]}"
                    for m in missions)
                self.report("log", f"Mapping: see (normal) {seen}")
                for mission in missions[:MAX_MISSION_ATTEMPTS]:
                    if not self._map_v10_work_on():
                        return img, False
                    img, opened = self._map_try_point(
                        img, mission[0], mission[1], "normal", tried)
                    if img is None:
                        return None, False
                    if opened == "start":
                        return img, True
                continue
            if method == "yellow pin":
                self.report(
                    "log",
                    "Mapping: see (yellow pin) "
                    + ", ".join(f"{mapping.describe_seconds(m[1])} d=5?@{m[0]}" for m in missions),
                )
            elif method == "dark plate":
                self.report(
                    "log",
                    "Mapping: see (dark plate) "
                    + ", ".join(f"plate@{m[0]}" for m in missions),
                )
            else:
                seen = ", ".join(
                    f"{mapping.describe_seconds(m[1])}@{m[0]}" for m in missions[:6])
                self.report("log", f"Mapping: regular ({method}) {seen}")
            img, got, tried = self._map_shotgun(img, missions, method, tried)
            if img is None:
                return None, False
            if got:
                return img, True
        return img, False

    def _map_v10_regular_extra_look(self, img, tried):
        """Empty regular pass: slide up, upper box, down twice, lower box, up to middle."""
        if img is None or not self._map_v10_work_on():
            return img, False
        self.report("log", "Mapping: extra look regular, sliding up")
        self._mapping_step("extra look regular, sliding up")
        self._map_v10_slide_up()
        self.stopped.wait(0.35)
        img = self._map_v10_snapshot_map()
        if img is None:
            return None, False
        img, started = self._map_v10_search_regular(
            img, [], area=mapping.MAP_UPPER_SEARCH)
        if img is None:
            return None, False
        if started:
            self.report("log", "Mapping: regular started on the upper search box")
            self._map_v10_slide_down()
            return img, True
        self.report("log", "Mapping: extra look regular, sliding down twice")
        self._map_v10_slide_down()
        self.stopped.wait(0.35)
        if not self._map_v10_work_on():
            return img, False
        self._map_v10_slide_down()
        self.stopped.wait(0.35)
        img = self._map_v10_snapshot_map()
        if img is None:
            return None, False
        img, started = self._map_v10_search_regular(
            img, [], area=mapping.MAP_LOWER_SEARCH)
        if img is None:
            return None, False
        if started:
            self.report("log", "Mapping: regular started on the lower search box")
        self._map_v10_slide_up()
        self.stopped.wait(0.3)
        return img, started

    def _run_mapping(self, win=None, icon=None, after_free=False):
        """Map icon -> green claim (return) else long, short, then robust 3-step regular.

        after_free=True: map is already open after bottom-left Free; hunt even if a claim ran.
        """
        if not self._map_v10_full_search:
            if not self.mapping_on.is_set():
                return
            # Claim Map before the alive check. A leftover flow whose toggle is
            # off (nothing else is on) would otherwise abort the search here.
            self._flow = (self.mapping_on, "Mapping")
        if not self._map_v10_work_on():
            return
        if icon:
            self._unlock_map_mission_empty()
        img = self._map_v10_ensure_map(icon)
        if img is None:
            return
        if not self._map_v10_full_search:
            self._sync_map_timer(img)
        if not self._map_v10_full_search:
            img, claimed = self._map_v10_try_green_claim(img)
            if img is None:
                return
            if claimed and not after_free:
                self.report("log", "Mapping: claimed, returning to battle")
                self._map_v10_leave_map()
                return
        self._map_special_stats = {
            kind: {"searched": False, "found": False, "started": False, "busy": 0}
            for kind, _ in self._map_v10_enabled_types()
        }
        self._outside_clock_skip_logged = None
        try:
            img, started = self._map_v10_search_long_missions(img)
            if img is None:
                return
            if not started and not self._map_short_enabled_types():
                self._log_outside_clock_skips()
            kind = "long"
            tried = []
            if not started and self._map_short_enabled_types():
                img = self._map_v10_snapshot_map()
                if img is None:
                    return
                img, started = self._map_search_short_missions(img, tried)
                if img is None:
                    return
                kind = "short"
            if not started and self.map_robust_search:
                img = self._map_v10_snapshot_map()
                if img is None:
                    return
                self.report("log", "Mapping: robust search normal, yellow pin, dark plate")
                img, started = self._map_v10_search_regular(img, [])
                if img is None:
                    return
                if not started:
                    img, started = self._map_v10_regular_extra_look(img, [])
                    if img is None:
                        return
                kind = "regular"
            if started:
                self.report("log", f"Mapping: started a {kind} mission")
            else:
                self.report("log", "Mapping: no mission started, returning to battle")
            self._map_v10_leave_map()
        finally:
            if not self._map_v10_full_search:
                self._maybe_arm_map_special_miss(self._map_v10_enabled_types())

    def _run_map_v10_full_search(self):
        """Debug: long-mission search as if New missions in is 06:00:00."""
        self.report("log", "Mapping: Full map search (clock 06:00:00)")
        self._work_gen = self._run_id
        self._map_v10_full_search = True
        self._long_type_skip = {}           # kind -> skip until the map clock resets
        run = threading.Event()
        run.set()
        prev = self._flow
        self._flow = (run, "Mapping")
        try:
            self._run_mapping()
        finally:
            self._map_v10_full_search = False
            self._flow = prev

    def _map_icon_on_battle(self, img):
        """Battle-column map icon, or None."""
        if img is None or isinstance(img, str):
            return None
        if not (_on_battle(img) or upgrades.panel_open(upgrades.find_buttons(img))):
            return None
        icon = mapping.find_map_icon(img)
        if not icon:
            return None
        if self._is_bad_icon("map", icon):
            return None
        return icon

    def _map_mission_needs_grab(self):
        """True when the recorded top-quest clock is 0:00 or —."""
        if time.monotonic() < self._map_mission_grab_pause_until:
            return False
        if self.map_mission_empty:
            return False
        return (not self._map_mission_timer_known()) or self._map_mission_expired()

    def _map_mission_grab_from_battle(self, retry):
        """Open the map and read the top-quest timer. Call only with no map icon."""
        self.report("accel", "Mapping: no map icon, grabbing timer")
        self.report("status", "Mapping: grabbing top quest timer")
        img = self._open_map_screen()
        if img is None:
            self.report("accel", "Mapping: map did not open")
            retry(20)
            return
        remain = self._map_v10_grab_mission_timer(img)
        self._map_v10_leave_map()
        if remain is None:
            self._mark_map_mission_empty()
        retry(0)

    def _map_mission_on_battle(self, win, img, retry):
        """From battle: map icon -> search, never grab. Grab only if no icon and 0 or —."""
        icon = self._map_icon_on_battle(img)
        if icon:
            self._unlock_map_mission_empty()
            self.report("log", "Mapping: map icon showing, searching")
            self._run_mapping(win, icon)
            win, img = self._snapshot()
            if img is None or isinstance(img, str):
                retry(20)
                return
            icon = self._map_icon_on_battle(img)
            if icon or not self._map_mission_needs_grab():
                retry(0 if self._map_mission_timer_known() else ICON_SCAN_SECONDS)
                return
        if not self._map_mission_needs_grab():
            retry(0)
            return
        self._map_mission_grab_from_battle(retry)

    def _run_map_mission_accel(self):
        """Free at 3:00. After Free: battle, then map-icon search or a timer grab."""
        if not self._map_mission_accel_active():
            return
        self._flow = (self.map_mission_accel_on, "Map missions")

        def _retry(seconds):
            self._map_mission_accel_retry_until = time.monotonic() + seconds

        def _leave():
            self._map_v10_leave_map()

        win, img = self._snapshot()
        if img is None or isinstance(img, str):
            _retry(20)
            return
        if not _on_battle(img):
            if not self._close_until_battle(
                    self._find_any_close, "Map missions", timeout=8.0, max_clicks=None):
                _retry(20)
                return
            win, img = self._snapshot()
            if img is None or isinstance(img, str):
                _retry(20)
                return

        due = self._map_mission_accel_due()
        if due:
            remain = self._map_mission_remain()
            self.report(
                "accel",
                f"Mapping: top quest {self._fmt_mmss(remain)} left, collecting Free",
            )
            self.report("status", "Mapping: collecting Free")
            img = self._open_map_screen()
            if img is None:
                self.report("accel", "Mapping: map did not open")
                _retry(20)
                return
            self._mapping_step("opening the top quest")
            if not self._step_click(mapping.TOP_QUEST_CLICK, "top map quest", pause=False):
                self._esc_until_battle("Mapping")
                _retry(20)
                return
            self.stopped.wait(0.45)
            _, free = self._wait_for(mapping.find_mission_free_text, 4)
            if not free:
                self.report("accel", "Mapping: no Free text, returning to battle")
                self._esc_until_battle("Mapping")
                _retry(20)
                return
            if not self._step_click(free, "Free button", pause=False):
                self._esc_until_battle("Mapping")
                _retry(20)
                return
            self.report("accel", "Mapping: Free")
            self.stopped.wait(0.5)
            _, img = self._snapshot()
            if isinstance(img, str):
                img = None
            self._map_v10_claim(img, wait=2)
            _leave()
            self._clear_map_mission_timer()
            _retry(0)
            return

        self._map_mission_on_battle(win, img, _retry)

    # --- expeditions -----------------------------------------------------

    def _expedition_step(self, text):
        self.report("status", f"Expedition: {text}")

    def _run_expedition(self, win, icon):
        if not self.expedition_on.is_set():
            return
        self._flow = (self.expedition_on, "Expedition")
        if icon:
            self.report("log", f"Expedition: pyramid at {icon}, opening Guild expeditions")
            self._expedition_step("opening Guild expeditions")
            if not self._click_icon(icon, "expedition icon"):
                return

            def _after_expedition_click(img):
                if expedition.is_expedition_screen(img):
                    return "expedition"
                wrong = expedition.wrong_overlay(img)
                if wrong:
                    return wrong
                return None

            img, opened = self._wait_after_icon_click(
                _after_expedition_click, "expedition", "Expedition", "expedition", icon)
            if opened != "expedition":
                return
        else:
            _, img = self._snapshot()
            wrong = (None if isinstance(img, str) or img is None else expedition.wrong_overlay(img))
            if wrong:
                self.report("log", f"Expedition: {wrong} is open, closing with X")
                close = mapping.find_close_button(img) or expedition.find_close_button(img)
                if close:
                    self._step_click(close, "close button", pause=False)
                return
            self.report("log", "Expedition: dialog already open")

        _, claim = self._wait_for(expedition.find_claim_button, 2)
        if claim:
            self._expedition_step("claiming the finished expedition")
            if not self._step_click(claim, "Claim button"):
                return
            self.report("log", "Expedition: claimed")
        else:
            self.report("log", "Expedition: nothing to claim")

        _, start = self._wait_for(expedition.find_start_button, 4)
        if start:
            self._expedition_step("starting the top expedition")
            if not self._step_click(start, "Start expedition button"):
                return
            self.report("log", "Expedition: started the top expedition")
        else:
            self.report("log", "Expedition: no green Start expedition button")

        self._expedition_step("closing")
        if self._close_until_battle(
                expedition.find_close_button,
                "Expedition", timeout=8.0, pause=True,
                still_open=expedition.is_expedition_screen, max_clicks=1):
            return
        self._return_to_battle("Expedition", "expedition", icon)

    def _guardian_step(self, text):
        self.report("status", f"Guardian: {text}")

    def _run_guardian(self, win, icon):
        if not self.guardian_on.is_set() or not icon:
            return
        self._flow = (self.guardian_on, "Guardian")
        score = guardian.last_icon_score()
        score_bit = f" score {score:.2f}" if score is not None else ""
        what = "custom icon" if self.guardian_icon_mode == "own" else "dragon"
        self.report("log", f"Guardian: {what} at {icon}{score_bit}, opening")
        self._guardian_step("opening guardian")
        if not self._click_icon(icon, "guardian icon"):
            return

        def _after_guardian_click(img):
            if guardian.is_guardian_screen(img):
                return "guardian"
            wrong = expedition.wrong_overlay(img)
            if wrong:
                return wrong
            return None

        img, opened = self._wait_after_icon_click(
            _after_guardian_click, "guardian", "Guardian", "guardian", icon)
        if opened != "guardian":
            return

        slot = int(self.guardian_slot or 0)
        point = GUARDIAN_SLOT_CLICK.get(slot)
        if point:
            self._guardian_step(f"clicking slot {slot}")
            if not self._step_click(point, f"slot {slot}", pause=False):
                return
            self.report("log", f"Guardian: slot {slot} {point}")
            self.stopped.wait(0.3)

        _, train = self._wait_for(guardian.find_train_button, 4)
        if train:
            self._guardian_step("clicking Train")
            if not self._step_click(train, "Train button", pause=False):
                return
            self.report("log", "Guardian: Train")
            self.stopped.wait(0.4)
        else:
            self.report("log", "Guardian: no green Train button")

        self._guardian_step("closing with X")
        self._close_until_battle(
            guardian.find_close_button, "Guardian",
            still_open=guardian.is_guardian_screen, max_clicks=1)

    def _engineer_step(self, text):
        self.report("status", f"Engineer: {text}")

    def _run_engineer(self, win, icon):
        if not self.engineer_on.is_set() or not icon:
            return
        self._flow = (self.engineer_on, "Engineer")
        score = engineer.last_icon_score()
        score_bit = f" score {score:.2f}" if score is not None else ""
        self.report("log", f"Engineer: hat at {icon}{score_bit}, opening")
        self._engineer_step("opening engineer")
        if not self._click_icon(icon, "engineer icon"):
            return

        def _after_engineer_click(img):
            if engineer.is_engineer_screen(img):
                return "engineer"
            wrong = expedition.wrong_overlay(img)
            if wrong:
                return wrong
            return None

        img, opened = self._wait_after_icon_click(
            _after_engineer_click, "engineer", "Engineer", "engineer", icon)
        if opened != "engineer":
            return

        _, claim = self._wait_for(engineer.find_claim_button, 4)
        if claim:
            self._engineer_step("clicking Claim")
            if not self._step_click(claim, "Claim button", pause=False):
                return
            self.report("log", "Engineer: Claim")
            self.stopped.wait(0.4)
        else:
            self.report("log", "Engineer: no green Claim button")

        self._engineer_step("closing with X")
        self._close_until_battle(
            engineer.find_close_button, "Engineer",
            still_open=engineer.is_engineer_screen, max_clicks=1)

    def _tank_step(self, text):
        self.report("status", f"Tank: {text}")

    def _begin_tank_skip(self, seconds, why=""):
        self.tank_skip_until = time.time() + seconds
        hours = max(1, int(round(seconds / 3600)))
        self.report("log", f"Tank: skipping search for {hours} hour{'' if hours == 1 else 's'}{why}")
        self.report("tank_skip", self.tank_skip_until)

    def _run_tank(self, win, icon):
        if not self.tank_on.is_set() or not icon:
            return
        self._flow = (self.tank_on, "Tank")
        score = tank.last_icon_score()
        score_bit = f" score {score:.2f}" if score is not None else ""
        self.report("log", f"Tank: icon at {icon}{score_bit}, opening")
        self._tank_step("opening tank")
        if not self._click_icon(icon, "tank icon"):
            return

        def _after_tank_click(img):
            if tank.is_tank_screen(img):
                return "tank"
            wrong = expedition.wrong_overlay(img)
            if wrong:
                return wrong
            return None

        img, opened = self._wait_after_icon_click(
            _after_tank_click, "tank", "Tank", "tank", icon)
        if opened != "tank":
            return

        _, claim = self._wait_for(tank.find_claim_button, 4)
        if claim:
            self._tank_step("clicking Claim")
            if not self._step_click(claim, "Claim button", pause=False):
                return
            self.report("log", "Tank: Claim")
            self.stopped.wait(0.4)
        else:
            self.report("log", "Tank: no green Claim button")
            self._run_tank_dailies()
            self._begin_tank_skip(TANK_SKIP_NO_CLAIM_SECONDS, " (no claim)")

        self._tank_step("closing with X")
        self._close_until_battle(
            tank.find_dialog_close, "Tank",
            still_open=lambda im: (
                tank.is_liberation_screen(im)
                or tank.is_daily_missions_popup(im)
                or tank.find_ok_button(im) is not None
                or tank.is_tank_screen(im)
            ),
            max_clicks=3)

    def _run_tank_dailies(self):
        """No Claim: if Daily missions has a red bell, Open then leftmost Liberate until none left."""
        _, img = self._snapshot()
        if isinstance(img, str) or img is None:
            return
        if not tank.has_daily_missions_bell(img):
            self.report("log", "Tank: no Daily missions bell")
            return
        btn = tank.find_daily_missions_button(img)
        if not btn:
            return
        self._tank_step("clicking Daily missions")
        if not self._step_click(btn, "Daily missions", pause=False):
            return
        self.report("log", "Tank: Daily missions")
        _, opened = self._wait_for(tank.find_open_button, 5)
        if not opened:
            self.report("log", "Tank: no green Open")
            return
        self._tank_step("clicking Open")
        if not self._step_click(opened, "Open", pause=False):
            return
        self.report("log", "Tank: Open")
        slides = 0
        try:
            for n in range(8):
                if not self._flow[0].is_set() or self.stopped.is_set():
                    return
                _, lib = self._wait_for(tank.find_liberate_button, 4 if n == 0 else 2)
                while not lib and slides < tank.LIBERATE_SLIDE_TIMES:
                    if not self._flow[0].is_set() or self.stopped.is_set():
                        return
                    self.report("log", "Tank: no green Liberate, sliding right")
                    self._tank_step("sliding liberation cards")
                    self._slide_map(*tank.LIBERATE_SLIDE_GRAB, tank.LIBERATE_SLIDE_DX)
                    slides += 1
                    _, lib = self._wait_for(tank.find_liberate_button, 3)
                if not lib:
                    self.report("log", "Tank: no green Liberate")
                    return
                self._tank_step("clicking Liberate")
                if not self._step_click(lib, "Liberate", pause=False):
                    return
                self.report("log", "Tank: Liberate")
                _, ok = self._wait_for(tank.find_ok_button, 20)
                if not ok:
                    self.report("log", "Tank: no green OK")
                    return
                self._tank_step("clicking OK")
                if not self._step_click(ok, "OK", pause=False):
                    return
                self.report("log", "Tank: OK")
                self.stopped.wait(0.6)
        finally:
            for _ in range(slides):
                self.report("log", "Tank: sliding left")
                self._tank_step("sliding left")
                self._slide_map(*tank.LIBERATE_SLIDE_LEFT_GRAB, tank.LIBERATE_SLIDE_LEFT_DX)

    def _awaken_step(self, text):
        self.report("status", f"Awaken: {text}")

    def _run_awaken(self, win, icon):
        if not self.awaken_on.is_set() or not icon:
            return
        self._flow = (self.awaken_on, "Awaken")
        score = awaken.last_icon_score()
        score_bit = f" score {score:.2f}" if score is not None else ""
        self.report("log", f"Awaken: icon at {icon}{score_bit}, opening")
        self._awaken_step("opening awaken")
        if not self._click_icon(icon, "awaken icon"):
            return

        def _after_awaken_click(img):
            if awaken.is_awaken_screen(img):
                return "awaken"
            wrong = expedition.wrong_overlay(img)
            if wrong:
                return wrong
            return None

        img, opened = self._wait_after_icon_click(
            _after_awaken_click, "awaken", "Awaken", "awaken", icon)
        if opened != "awaken":
            return

        _, button = self._wait_for(awaken.find_awaken_button, 4)
        if button:
            self._awaken_step("clicking Awaken")
            if not self._step_click(button, "Awaken button", pause=False):
                return
            self.report("log", "Awaken: Awaken")
            self.stopped.wait(0.4)
        else:
            self.report("log", "Awaken: no Awaken button")

        self._awaken_step("closing with X")
        self._close_until_battle(
            awaken.find_close_button, "Awaken",
            still_open=awaken.is_awaken_screen, max_clicks=1)

    def _pickaxe_step(self, text):
        self.report("status", f"Pickaxe: {text}")

    def _run_pickaxe(self, win, icon):
        if not self.pickaxe_on.is_set() or not icon:
            return
        self._flow = (self.pickaxe_on, "Pickaxe")
        score = pickaxe.last_icon_score()
        score_bit = f" score {score:.2f}" if score is not None else ""
        self.report("log", f"Pickaxe: icon at {icon}{score_bit}, opening")
        self._pickaxe_step("opening pickaxe")
        if not self._click_icon(icon, "pickaxe icon", adjust=False):
            return

        def _after_pickaxe_click(img):
            if pickaxe.is_pickaxe_screen(img):
                return "pickaxe"
            wrong = expedition.wrong_overlay(img)
            if wrong:
                return wrong
            return None

        img, opened = self._wait_after_icon_click(
            _after_pickaxe_click, "pickaxe", "Pickaxe", "pickaxe", icon)
        if opened != "pickaxe":
            return

        _, claim = self._wait_for(pickaxe.find_claim_button, 4)
        if claim:
            self._pickaxe_step("clicking Claim")
            if not self._step_click(claim, "Claim button", pause=False):
                return
            self.report("log", "Pickaxe: Claim")
            self.stopped.wait(0.4)
        else:
            self.report("log", "Pickaxe: no green Claim button")

        self._pickaxe_step("closing with X")
        self._close_until_battle(
            pickaxe.find_close_button, "Pickaxe",
            still_open=pickaxe.is_pickaxe_screen, max_clicks=1)

    def _quest_log_step(self, text):
        self.report("status", f"Quest log: {text}")

    def _run_quest_log(self, win, icon):
        """Click the scroll, then every green Claim, then ESC until battle."""
        if not self.quest_log_on.is_set() or not icon:
            return
        self._flow = (self.quest_log_on, "Quest log")
        score = quest_log.last_icon_score()
        score_bit = f" score {score:.2f}" if score is not None else ""
        self.report("log", f"Quest log: icon at {icon}{score_bit}, opening")
        self._quest_log_step("opening quest log")
        if not self._click_icon(icon, "quest log icon", adjust=False):
            return

        def _after_quest_log_click(img):
            if quest_log.is_quest_log_screen(img):
                return "quest_log"
            wrong = expedition.wrong_overlay(img)
            if wrong:
                return wrong
            return None

        img, opened = self._wait_after_icon_click(
            _after_quest_log_click, "quest_log", "Quest log", "quest_log", icon)
        if opened != "quest_log":
            return

        for n in range(10):
            if not self.quest_log_on.is_set() or self.stopped.is_set():
                return
            _, claim = self._wait_for(quest_log.find_claim_button, 4 if n == 0 else 1)
            if not claim:
                self.report("log", "Quest log: nothing more to claim")
                break
            self._quest_log_step("clicking Claim")
            if not self._step_click(claim, "Claim", pause=False):
                return
            self.stopped.wait(0.4)
        else:
            self.report("log", "Quest log: 10 Claim clicks, returning")

        self._quest_log_step("returning to battle with ESC")
        hwnd = getattr(win, "hwnd", None)
        for n in range(8):
            if not self.quest_log_on.is_set() or self.stopped.is_set():
                return
            snap_win, img = self._snapshot()
            if snap_win is not None:
                hwnd = getattr(snap_win, "hwnd", None)
            if img is None or isinstance(img, str):
                return
            if _on_battle(img):
                if n:
                    self.report("log", "Quest log: back on the battle screen")
                self._request_icon_scan()
                return
            capture.press_escape(hwnd)
            self.report("log", f"Quest log: ESC {n + 1}")
            self.stopped.wait(0.5)
        self.report("log", "Quest log: could not get back to the battle screen")

    def _swords_step(self, text):
        self.report("status", f"Swords: {text}")

    def _run_swords(self, win, icon):
        """Click swords, right-most Fight once, red swords, wait for OK, then X."""
        if not icon:
            return
        if not (self._flow and self._flow[0] and self._flow[0].is_set()):
            run = threading.Event()
            run.set()
            self._flow = (run, "Swords")
        score = swords.last_icon_score()
        score_bit = f" score {score:.2f}" if score is not None else ""
        self.report("log", f"Swords: icon at {icon}{score_bit}, opening")
        self._swords_step("opening arena")
        if not self._click_icon(icon, "swords icon", adjust=False):
            return

        def _after_swords_click(img):
            if swords.is_arena_screen(img):
                return "swords"
            wrong = expedition.wrong_overlay(img)
            if wrong:
                return wrong
            return None

        img, opened = self._wait_after_icon_click(
            _after_swords_click, "swords", "Swords", "swords", icon)
        if opened != "swords":
            return

        def _still_arena(im):
            return swords.is_arena_screen(im) or swords.is_result_screen(im)

        _, fight = self._wait_for(swords.find_fight_button, 4)
        if not fight:
            self.report("log", "Swords: no green Fight")
            self._swords_step("closing with X")
            self._close_until_battle(
                swords.find_close_button, "Swords",
                still_open=_still_arena, max_clicks=None)
            return
        self._swords_step("clicking Fight")
        if not self._step_click(fight, "Fight", pause=False):
            return
        self.report("log", "Swords: Fight")
        self.stopped.wait(0.4)

        _, go = self._wait_for(swords.find_go_button, 5)
        if not go:
            self.report("log", "Swords: no red swords")
            self._swords_step("closing with X")
            self._close_until_battle(
                swords.find_close_button, "Swords",
                still_open=_still_arena, max_clicks=None)
            return
        self._swords_step("clicking red swords")
        if not self._step_click(go, "red swords", pause=False):
            return
        self.report("log", "Swords: red swords")

        self._swords_step("waiting for OK")
        _, ok = self._wait_for(swords.find_ok_button, 120)
        if not ok:
            self.report("log", "Swords: no green OK")
            self._swords_step("closing with X")
            self._close_until_battle(
                swords.find_close_button, "Swords",
                still_open=_still_arena, max_clicks=None)
            return
        self._swords_step("clicking OK")
        if not self._step_click(ok, "OK", pause=False):
            return
        self.report("log", "Swords: OK")
        self.stopped.wait(0.4)

        self._swords_step("closing with X")
        self._close_until_battle(
            swords.find_close_button, "Swords",
            still_open=_still_arena, max_clicks=None)

    def _run_icon_then_x(self, flag, label, kind, icon, score_fn, click_what,
                         after_ok, find_close, is_screen):
        """Click a battle icon, then red X back to battle."""
        if not flag.is_set() or not icon:
            return
        self._flow = (flag, label)
        score = score_fn()
        score_bit = f" score {score:.2f}" if score is not None else ""
        self.report("log", f"{label}: icon at {icon}{score_bit}, opening")
        self.report("status", f"{label}: opening")
        if not self._click_icon(icon, click_what, adjust=False):
            return

        def _after_click(img):
            if after_ok(img):
                return kind
            wrong = expedition.wrong_overlay(img)
            if wrong:
                return wrong
            return None

        img, opened = self._wait_after_icon_click(
            _after_click, kind, label, kind, icon)
        if opened != kind:
            return
        self.report("status", f"{label}: closing with X")
        self._close_until_battle(find_close, label, still_open=is_screen, max_clicks=None)

    def _run_blessing(self, win, icon):
        self._run_icon_then_x(
            self.blessing_on, "Blessing", "blessing", icon,
            blessing.last_icon_score, "blessing icon",
            lambda im: blessing.is_blessing_screen(im) or blessing.find_close_button(im),
            blessing.find_close_button, blessing.is_blessing_screen)

    def _run_tome(self, win, icon):
        self._run_icon_then_x(
            self.tome_on, "Tome", "tome", icon,
            tome.last_icon_score, "tome icon",
            lambda im: tome.is_tome_screen(im) or tome.find_close_button(im),
            tome.find_close_button, tome.is_tome_screen)

    def _alchemy_step(self, text):
        self.report("status", f"Alchemy: {text}")

    def _run_alchemy(self, win, icon):
        """Click flask, Claim if green on the left card, then Dragon blood, then X."""
        if not self.alchemy_on.is_set() or not icon:
            return
        self._flow = (self.alchemy_on, "Alchemy")
        score = alchemy.last_icon_score()
        score_bit = f" score {score:.2f}" if score is not None else ""
        self.report("log", f"Alchemy: icon at {icon}{score_bit}, opening")
        self._alchemy_step("opening experiments")
        if not self._click_icon(icon, "alchemy icon", adjust=False):
            return

        def _after_alchemy_click(img):
            if alchemy.is_alchemy_screen(img):
                return "alchemy"
            wrong = expedition.wrong_overlay(img)
            if wrong:
                return wrong
            return None

        img, opened = self._wait_after_icon_click(
            _after_alchemy_click, "alchemy", "Alchemy", "alchemy", icon)
        if opened != "alchemy":
            return

        self.stopped.wait(0.45)
        _, img = self._snapshot()
        if img is None or isinstance(img, str):
            return
        for _ in range(2):
            slots = alchemy.inspect_extra_slots(img)
            for slot in slots:
                colors = []
                if slot["yellow"]:
                    colors.append("yellow")
                if slot["green"]:
                    colors.append("green")
                color_bit = " and ".join(colors) if colors else "neither"
                words = ", ".join(slot["words"]) if slot["words"] else "none"
                self.report(
                    "log",
                    f"Alchemy: checking green yellow, {slot['label']}: {color_bit} found, "
                    f"words: {words}",
                )
            extras = [slot["click"] for slot in slots if slot["click"]]
            if not extras:
                break
            self._alchemy_step("claiming extra slot")
            if not self._step_click(extras[0], "extra Claim", pause=False):
                return
            self.report("log", f"Alchemy: extra Claim at {extras[0]}")
            self.stopped.wait(0.5)
            _, img = self._snapshot()
            if img is None or isinstance(img, str):
                return

        _, green = self._wait_for(alchemy.find_green_button, 4)
        if green:
            self._alchemy_step("clicking Claim")
            if not self._step_click(green, "Claim", pause=False):
                return
            self.report("log", "Alchemy: Claim")
            self.stopped.wait(0.5)
            _, green = self._wait_for(alchemy.find_green_button, 3)
            if green:
                self._alchemy_step("starting Dragon blood")
                if not self._step_click(green, "Dragon blood", pause=False):
                    return
                self.report("log", "Alchemy: Dragon blood")
                self.stopped.wait(0.4)
            else:
                self.report("log", "Alchemy: no Dragon blood")
        else:
            self.report("log", "Alchemy: no green button, returning")

        self._alchemy_step("closing with X")
        self._close_until_battle(
            alchemy.find_close_button, "Alchemy",
            still_open=alchemy.is_alchemy_screen, max_clicks=None)

    def _pirates_price_step(self, text):
        self.report("status", f"Pirate's Price: {text}")

    def _run_pirates_price(self, win, icon):
        """Click the chest, Claim one green button, then X back to battle.

        The claim is looked for in the bottom strip first, then anywhere on
        the screen. No claim means slide the prize row right and look again,
        up to five times. One claim is enough: click it and return, without
        sliding back. Still no claim means return to battle and ignore the
        icon for an hour.
        """
        if not self.pirates_price_on.is_set() or not icon:
            return
        self._flow = (self.pirates_price_on, "Pirate's Price")
        score = pirates_price.last_icon_score()
        score_bit = f" score {score:.2f}" if score is not None else ""
        self.report("log", f"Pirate's Price: chest at {icon}{score_bit}, opening")
        self._pirates_price_step("opening chest")
        if not self._click_icon(icon, "chest icon", adjust=False):
            return

        def _after_click(img):
            wrong = expedition.wrong_overlay(img)
            if wrong:
                return wrong
            if pirates_price.is_pirates_price_screen(img) or not _on_battle(img):
                return "pirates_price"
            return None

        img, opened = self._wait_after_icon_click(
            _after_click, "pirates_price", "Pirate's Price", "pirates_price", icon)
        if opened != "pirates_price":
            return

        _, claim = self._wait_for(pirates_price.find_claim_in_box, 4)
        if claim:
            self.report("log", f"Pirate's Price: Claim in the box at {claim}")
        else:
            self.report("log", "Pirate's Price: no green Claim in the box, searching the screen")
            _, claim = self._wait_for(pirates_price.find_claim_on_screen, 3)
            if claim:
                self.report("log", f"Pirate's Price: Claim on screen at {claim}")
        if not claim:
            for n in range(1, pirates_price.SLIDE_TIMES + 1):
                if not self._flow[0].is_set() or self.stopped.is_set():
                    return
                self.report(
                    "log",
                    f"Pirate's Price: no green Claim, sliding right ({n}/{pirates_price.SLIDE_TIMES})",
                )
                self._pirates_price_step("sliding right")
                self._slide_map(*pirates_price.SLIDE_GRAB, pirates_price.SLIDE_DX)
                _, claim = self._wait_for(pirates_price.find_claim_in_box, 3)
                if not claim:
                    _, claim = self._wait_for(pirates_price.find_claim_on_screen, 2)
                if claim:
                    self.report("log", f"Pirate's Price: Claim at {claim}")
                    break
        if claim:
            self._pirates_price_step("clicking Claim")
            if not self._step_click(claim, "Claim", pause=False):
                return
            self.report("log", "Pirate's Price: Claim")
            self.stopped.wait(0.4)
        else:
            self.pirates_price_skip_until = time.time() + PIRATE_PRICE_SKIP_SECONDS
            self.report("log", "Pirate's Price: no green Claim, skip search 1 hour")

        self._pirates_price_step("returning to battle")
        self._close_until_battle(
            pirates_price.find_close_button, "Pirate's Price",
            still_open=pirates_price.is_pirates_price_screen, max_clicks=None)

    def _oracle_gift_step(self, text):
        self.report("status", f"Oracle gift: {text}")

    def _run_oracle_gift(self, win, icon):
        """Click the teardrop, green Free, then X until battle."""
        if not icon:
            return
        if not (self._flow and self._flow[0] and self._flow[0].is_set()):
            run = threading.Event()
            run.set()
            self._flow = (run, "Oracle gift")
        score = oracle_gift.last_icon_score()
        score_bit = f" score {score:.2f}" if score is not None else ""
        self.report("log", f"Oracle gift: icon at {icon}{score_bit}, opening")
        self._oracle_gift_step("opening shop")
        if not self._click_icon(icon, "oracle gift icon", adjust=False):
            return

        def _after_click(img):
            if oracle_gift.is_oracle_gift_screen(img):
                return "oracle_gift"
            wrong = expedition.wrong_overlay(img)
            if wrong:
                return wrong
            return None

        img, opened = self._wait_after_icon_click(
            _after_click, "oracle_gift", "Oracle gift", "oracle_gift", icon)
        if opened != "oracle_gift":
            return

        _, free = self._wait_for(oracle_gift.find_free_button, 4)
        if free:
            self._oracle_gift_step("claiming Free")
            if not self._step_click(free, "Free button", pause=False):
                return
            self.report("log", "Oracle gift: Free")
            self.stopped.wait(0.7)
        else:
            self.report("log", "Oracle gift: no green Free")

        self._oracle_gift_step("returning to battle")
        self._close_until_battle(
            oracle_gift.find_close_button, "Oracle gift", timeout=8.0,
            still_open=oracle_gift.is_oracle_gift_screen, max_clicks=None)

    def _oracle_step(self, text):
        self.report("status", f"Oracle: {text}")

    def _run_oracle(self, win, icon):
        """Click the candle, Claim if ready, then Start, then X until battle."""
        if not self.oracle_on.is_set() or not icon:
            return
        self._flow = (self.oracle_on, "Oracle")
        score = oracle.last_icon_score()
        score_bit = f" score {score:.2f}" if score is not None else ""
        self.report("log", f"Oracle: icon at {icon}{score_bit}, opening")
        self._oracle_step("opening rituals")
        if not self._click_icon(icon, "oracle icon", adjust=False):
            return

        def _after_click(img):
            if oracle.is_oracle_screen(img):
                return "oracle"
            wrong = expedition.wrong_overlay(img)
            if wrong:
                return wrong
            return None

        img, opened = self._wait_after_icon_click(
            _after_click, "oracle", "Oracle", "oracle", icon)
        if opened != "oracle":
            return

        _, claim = self._wait_for(oracle.find_claim_button, 4)
        if claim:
            self._oracle_step("claiming a ritual")
            if not self._step_click(claim, "Claim button", pause=False):
                return
            self.report("log", "Oracle: Claim")
            self.stopped.wait(0.6)
        else:
            self.report("log", "Oracle: no green Claim")

        _, start = self._wait_for(oracle.find_start_button, 4)
        if start:
            self._oracle_step("starting a ritual")
            if not self._step_click(start, "Start button", pause=False):
                return
            self.report("log", "Oracle: Start")
            self.stopped.wait(0.6)
        else:
            self.report("log", "Oracle: no green Start")

        self._oracle_step("returning to battle")
        self._close_until_battle(
            oracle.find_close_button, "Oracle", timeout=8.0,
            still_open=oracle.is_oracle_screen, max_clicks=None)

    def _note_action(self):
        self._last_action = time.monotonic()
        self._failsafe_retry = False

    def _failsafe_enabled(self):
        return self.failsafe_on.is_set()

    def _maybe_failsafe_stuck(self, win, img, on_battle, now):
        """If nothing useful happened for X minutes, or a recovery failed, ESC until battle."""
        if not self._failsafe_enabled():
            self._last_action = now
            self._failsafe_retry = False
            return False
        try:
            mins = max(1, min(9999, int(self.failsafe_stuck_mins or 5)))
        except (TypeError, ValueError):
            mins = 5
        if isinstance(img, str) or img is None:
            return False
        if on_battle:
            self._last_action = now
            self._failsafe_retry = False
            return False
        idle = now - self._last_action >= mins * 60
        if not idle and not self._failsafe_retry:
            return False
        why = "stuck, ESC to battle" if self._failsafe_retry else f"idle {mins} min, ESC to battle"
        self.report("log", f"Failsafe stuck: {why}")
        self._failsafe_esc_to_battle(win)
        return True

    def _failsafe_recover(self, why):
        """A close/return failed. Count as idle and ESC until battle if the option is on."""
        self._failsafe_retry = True
        if not self._failsafe_enabled():
            return False
        self.report("log", f"Failsafe stuck: {why}")
        win, img = self._snapshot()
        if win is None:
            return False
        if img is not None and not isinstance(img, str) and _on_battle_hud(img):
            self._note_action()
            return True
        return self._failsafe_esc_to_battle(win)

    def _failsafe_esc_to_battle(self, win):
        if self._failsafe_busy or not self._failsafe_enabled():
            return False
        self._failsafe_busy = True
        self.report("status", "Failsafe stuck: ESC to battle")
        hwnd = getattr(win, "hwnd", None)
        try:
            for n in range(20):
                if self.stopped.is_set():
                    return False
                _, img = self._snapshot()
                if img is None or isinstance(img, str):
                    self._failsafe_retry = True
                    return False
                if _on_battle_hud(img):
                    self.report("log", "Failsafe stuck: back on the battle screen")
                    self._request_icon_scan()
                    self._note_action()
                    return True
                capture.press_escape(hwnd)
                self.report("log", f"Failsafe stuck: ESC {n + 1}")
                self.stopped.wait(0.4)
            self.report("log", "Failsafe stuck: still not on the battle screen")
            self._failsafe_retry = True
            return False
        finally:
            self._failsafe_busy = False

    def _chaos_rift_step(self, text):
        self.report("status", f"Chaos Rift: {text}")

    def _run_chaos_rift(self, win, icon):
        """Click Chaos Rift portal, Hit green as long as it stays green (4s recheck), then X."""
        if not self.chaos_rift_on.is_set() or not icon:
            return
        self._flow = (self.chaos_rift_on, "Chaos Rift")
        score = chaos_rift.last_icon_score()
        score_bit = f" score {score:.2f}" if score is not None else ""
        self.report("log", f"Chaos Rift: icon at {icon}{score_bit}, opening")
        self._chaos_rift_step("opening Chaos Rift")
        if not self._click_icon(icon, "chaos rift icon", adjust=False):
            return

        def _after_chaos_rift_click(img):
            if chaos_rift.is_chaos_rift_screen(img) or chaos_rift.find_close_button(img):
                return "chaos_rift"
            wrong = expedition.wrong_overlay(img)
            if wrong:
                return wrong
            return None

        img, opened = self._wait_after_icon_click(
            _after_chaos_rift_click, "chaos_rift", "Chaos Rift", "chaos_rift", icon)
        if opened != "chaos_rift":
            return

        clicks = 0
        for n in range(40):
            if not self.chaos_rift_on.is_set() or self.stopped.is_set():
                return
            _, go = self._wait_for(chaos_rift.find_go_button, 5 if n == 0 else 3)
            if not go:
                self.report("log", "Chaos Rift: no green Hit")
                break
            self._chaos_rift_step("clicking Hit")
            if not self._step_click(go, "Chaos Rift Hit", pause=False):
                return
            clicks += 1
            self.report("log", f"Chaos Rift: Hit {clicks}")
            self.stopped.wait(4.0)

        self._chaos_rift_step("returning to battle with ESC")
        hwnd = getattr(win, "hwnd", None)
        for n in range(8):
            if self.stopped.is_set():
                return
            snap_win, img = self._snapshot()
            if snap_win is not None:
                hwnd = getattr(snap_win, "hwnd", None)
            if img is None or isinstance(img, str):
                return
            if _on_battle(img):
                break
            capture.press_escape(hwnd)
            self.report("log", f"Chaos Rift: ESC {n + 1}")
            self.stopped.wait(0.5)

    def _chaos_rift_market_step(self, text):
        self.report("status", f"Chaos Rift Market: {text}")

    def _run_chaos_rift_market(self, win, icon):
        """Click Chaos Rift Market, buy the green left-card price until it greys, then X."""
        if not self.chaos_rift_market_on.is_set() or not icon:
            return
        self._flow = (self.chaos_rift_market_on, "Chaos Rift Market")
        score = chaos_rift_market.last_icon_score()
        score_bit = f" score {score:.2f}" if score is not None else ""
        self.report("log", f"Chaos Rift Market: icon at {icon}{score_bit}, opening")
        self._chaos_rift_market_step("opening Chaos Rift Market")
        if not self._click_icon(icon, "chaos rift market icon", adjust=False):
            return

        def _after_market_click(img):
            if (chaos_rift_market.is_chaos_rift_market_screen(img)
                    or chaos_rift_market.find_close_button(img)):
                return "chaos_rift_market"
            wrong = expedition.wrong_overlay(img)
            if wrong:
                return wrong
            return None

        img, opened = self._wait_after_icon_click(
            _after_market_click, "chaos_rift_market", "Chaos Rift Market", "chaos_rift_market", icon)
        if opened != "chaos_rift_market":
            return

        clicks = 0
        for n in range(40):
            if not self.chaos_rift_market_on.is_set() or self.stopped.is_set():
                return
            _, go = self._wait_for(chaos_rift_market.find_green_button, 5 if n == 0 else 1)
            if not go:
                self.report("log", "Chaos Rift Market: no green buy button")
                break
            self._chaos_rift_market_step("clicking green buy")
            if not self._step_click(go, "Chaos Rift Market green", pause=False):
                return
            clicks += 1
            self.report("log", f"Chaos Rift Market: green buy {clicks}")
            self.stopped.wait(0.5)

        self._chaos_rift_market_step("closing with X")
        self._close_until_battle(
            chaos_rift_market.find_close_button, "Chaos Rift Market",
            still_open=chaos_rift_market.is_chaos_rift_market_screen, max_clicks=None)

    def _startup_esc_to_battle(self, win, min_esc=0):
        """Send ESC until the battle screen. Log Not in battle for every ESC."""
        hwnd = getattr(win, "hwnd", None) if win is not None else None
        sent = 0
        for n in range(12):
            if not self._work_alive():
                return False
            win, img = self._snapshot()
            if win is not None:
                hwnd = getattr(win, "hwnd", None)
            if img is None or isinstance(img, str):
                self.report("log", "Startup: window lost, stopping")
                return False
            if _on_battle(img) and sent >= min_esc:
                if sent:
                    self.report("log", "Startup: back on the battle screen")
                self._request_icon_scan()
                return True
            capture.press_escape(hwnd)
            sent += 1
            self.report("log", f"Startup: ESC {sent} (Not in battle)")
            self.stopped.wait(STARTUP_ESC_WAIT)
        self.report("log", "Startup: could not return to battle, stopping")
        return False

    def _startup_esc_burst(self, win):
        """Send ESC X times, waiting after each press."""
        try:
            times = max(1, min(20, int(self.startup_esc_times or 2)))
        except (TypeError, ValueError):
            times = 2
        hwnd = getattr(win, "hwnd", None) if win is not None else None
        self.report("status", f"Startup: ESC {times} times")
        for n in range(times):
            if not self._work_alive():
                return False
            win, _ = self._snapshot()
            if win is not None:
                hwnd = getattr(win, "hwnd", None)
            capture.press_escape(hwnd)
            self.report("log", f"Startup: ESC before {n + 1}/{times}")
            self.stopped.wait(STARTUP_ESC_WAIT)
        return True

    def _startup_help_clicks(self):
        """Click the fixed popup spot twice."""
        for n in range(2):
            if not self._work_alive():
                return False
            if not self._step_click(STARTUP_CLOSE_CLICK, "startup close", pause=False):
                return False
            self.report("log", f"Startup: click {STARTUP_CLOSE_CLICK} {n + 1}/2")
            self.stopped.wait(STARTUP_ESC_WAIT)
        return True

    def _startup_close_red_x(self, img):
        """After the ESC burst, click the dialog red X when it is showing."""
        close = startup.find_dialog_close(img)
        if not close:
            self.report("log", "Startup: no red X")
            return True
        self.report("log", f"Startup: red X at {close}")
        if not self._step_click(close, "startup close", pause=False):
            return False
        self.stopped.wait(STARTUP_ESC_WAIT)
        return True

    def _run_startup_check(self, win, img):
        """ON-button gate: optional ESC burst, red X, and help clicks, then Beer startup icons."""
        run = threading.Event()
        run.set()
        self._flow = (run, "Startup")
        if self.startup_esc_on:
            if not self._startup_esc_burst(win):
                return
            win, img = self._snapshot()
            if isinstance(img, str) or img is None:
                self.report("log", "Startup: window lost, stopping")
                return
            if not self._startup_close_red_x(img):
                return
            win, img = self._snapshot()
            if isinstance(img, str) or img is None:
                self.report("log", "Startup: window lost, stopping")
                return
        if self.startup_help_clicks_on:
            if not self._startup_help_clicks():
                return
            win, img = self._snapshot()
            if isinstance(img, str) or img is None:
                self.report("log", "Startup: window lost, stopping")
                return
        if not self.startup_check_on:
            self.report("log", "Startup: ESC before done")
            return
        beer = startup.find_icon(img, "startup_beer")
        if not beer:
            self.report("log", "Startup: no Beer startup, continuing")
            return
        self.report("log", "Startup: Beer startup found, claiming login icons")
        if not self._startup_claim_pass(win, leftover=False):
            return
        if not self._startup_battle_icon_scan():
            return
        run = threading.Event()
        run.set()
        self._flow = (run, "Startup")
        self.report("log", "Startup: leftover icon check")
        if not self._startup_claim_pass(win, leftover=True):
            return
        if not self._work_alive():
            return
        self.report("log", "Startup: done")

    def _startup_battle_icon_scan(self):
        """One normal-loop battle-icon pass between the startup claim and the leftover check."""
        self._flow = (None, "")
        if not self._work_alive():
            return False
        win, img = self._snapshot()
        if win is None or img is None or isinstance(img, str):
            self.report("log", "Startup: battle-icon scan skipped, window not readable")
            return self._work_alive()
        on_battle = _on_battle(img)
        panel_open = upgrades.panel_open(upgrades.find_buttons(img))
        icons_hud = on_battle or panel_open
        now = time.monotonic()
        self.report("log", "Startup: battle-icon scan")
        if self._hunting_group(1):
            self._next_icon_scan_p1 = now + self._icon_scan_interval(1)
            if self._try_icons_first(win, img, icons_hud, group=1):
                return self._work_alive()
        if self._hunting_group(2) and self._work_alive():
            self._next_icon_scan_p2 = time.monotonic() + self._icon_scan_interval(2)
            self._try_icons_first(win, img, icons_hud, group=2)
        return self._work_alive()

    def _startup_claim_pass(self, win, leftover=False):
        """One scan of startup icons. leftover=True clicks only what is still up."""
        for name, label in startup.STEPS:
            if not self._work_alive():
                return False
            win, snap = self._snapshot()
            if isinstance(snap, str) or snap is None:
                self.report("log", "Startup: window lost, stopping")
                return False
            img = snap
            if not _on_battle(img):
                if not self._startup_esc_to_battle(win):
                    return False
                win, img = self._snapshot()
                if isinstance(img, str) or img is None:
                    self.report("log", "Startup: window lost, stopping")
                    return False
            icon = startup.find_icon(img, name)
            if not icon:
                if not leftover:
                    self.report("log", f"Startup: no {label}, skipping")
                continue
            why = "leftover " if leftover else ""
            self.report("log", f"Startup: {why}{label} at {icon}")
            self.report("status", f"Startup: {label}")
            opened = False
            for attempt in range(3):
                if not self._work_alive():
                    return False
                if not self._click_icon(icon, f"{label} icon", adjust=False):
                    self.report("log", f"Startup: {label} click missed, skipping")
                    break
                self.stopped.wait(STARTUP_ESC_WAIT)
                win, img = self._snapshot()
                if isinstance(img, str) or img is None:
                    self.report("log", "Startup: window lost, stopping")
                    return False
                if not _on_battle(img):
                    opened = True
                    break
                if attempt < 2:
                    self.report("log", f"Startup: {label} still on battle, click again {attempt + 2}/3")
                else:
                    self.report("log", f"Startup: {label} still on battle after 3 clicks, moving on")
            if opened:
                if not self._startup_esc_to_battle(win):
                    return False
                self.stopped.wait(STARTUP_ESC_WAIT)
        return True

    def _dailies_clock_key(self, clock, when=None):
        when = when or datetime.now()
        hour, minute = _dailies_clock_parts(clock)
        return f"{when.strftime('%Y-%m-%d')} {hour}:{minute:02d}"

    def _dailies_clock_target(self, clock, when=None):
        when = when or datetime.now()
        hour, minute = _dailies_clock_parts(clock)
        return when.replace(hour=hour, minute=minute, second=0, microsecond=0)

    def _mark_dailies_clocks_now(self):
        now = datetime.now()
        for i, clock in enumerate(self.dailies_at):
            if now >= self._dailies_clock_target(clock, now):
                self._dailies_clock_ran[i] = self._dailies_clock_key(clock, now)

    def _dailies_clock_due(self):
        now = datetime.now()
        for i, (on, clock) in enumerate(zip(self.dailies_at_on, self.dailies_at)):
            if not on:
                continue
            target = self._dailies_clock_target(clock, now)
            if now < target:
                continue
            key = self._dailies_clock_key(clock, now)
            if self._dailies_clock_ran[i] != key:
                return True
        return False

    def _seconds_until_next_dailies_clock(self):
        now = datetime.now()
        best = None
        for i, (on, clock) in enumerate(zip(self.dailies_at_on, self.dailies_at)):
            if not on:
                continue
            target = self._dailies_clock_target(clock, now)
            key = self._dailies_clock_key(clock, now)
            if now >= target:
                if self._dailies_clock_ran[i] != key:
                    return 0.0
                target += timedelta(days=1)
            wait = (target - now).total_seconds()
            best = wait if best is None else min(best, wait)
        return best

    def _dailies_step(self, text):
        self.report("status", f"Dailies: {text}")

    def _dailies_x(self, img):
        return (dailies.find_close_button(img)
                or oracle_gift.find_close_button(img)
                or swords.find_close_button(img)
                or mapping.find_close_button(img)
                or expedition.find_close_button(img)
                or research.find_close_button(img)
                or mapping.find_popup_close(img))

    def _dailies_close_times(self, times):
        """Click the top-right X until battle is back. Never click X on battle.

        times=None keeps clicking X until the battle screen is back.
        """
        return self._close_until_battle(
            self._dailies_x, "Dailies", timeout=12.0 if times is None else 8.0,
            still_open=lambda im: (
                dailies.is_daily_rewards_screen(im)
                or dailies.is_gift_screen(im)
                or dailies.is_scarab_screen(im)
                or dailies.is_scarab_token_screen(im)
                or dailies.is_chest_screen(im)
                or dailies.is_beer_screen(im)
                or dailies.is_meteorite_screen(im)
                or dailies.is_crystal_screen(im)
                or oracle_gift.is_oracle_gift_screen(im)
                or swords.is_arena_screen(im)
                or swords.is_result_screen(im)
            ),
            max_clicks=None if times is None else max(1, times))

    def _run_scarab(self, icon):
        """Click the scarab icon, then green Play 1 until it is gone, then X.

        A purple scarab token on Play means stop and ESC back to battle.
        """
        self._dailies_step("opening Scarab")
        if not self._click_icon(icon, "scarab icon"):
            return False
        for n in range(40):
            if not self._flow[0].is_set() or self.stopped.is_set():
                return False
            img, play = self._wait_for(dailies.find_play_button, 4 if n == 0 else 1)
            if not play:
                self.report("log", "Dailies: Scarab no green Play")
                break
            if img is not None and dailies.find_scarab_play_token(img):
                score = notify.last_score("scarab_play_token_purple")
                score_bit = f" score {score:.2f}" if score is not None else ""
                self.report("log", f"Dailies: Scarab token on Play{score_bit}, ESC to battle")
                return self._esc_until_battle("Dailies")
            self._dailies_step("clicking Play")
            if not self._step_click(play, "Play", pause=False):
                return False
            self.report("log", "Dailies: Scarab Play")
            self.stopped.wait(4.0)
        return self._dailies_close_times(None)

    def _run_daily_checkin(self, icon):
        """Calendar icon, click the green Check In button, then X back to battle."""
        self._dailies_step("opening Calendar")
        if not self._click_icon(icon, "Calendar icon"):
            return False
        self._dailies_step("looking for Check In")
        _, button = self._wait_for(dailies.find_check_in_button, 4)
        if button:
            self._dailies_step("clicking Calendar Check In")
            if not self._step_click(button, "Calendar Check In", pause=False):
                return False
            self.report("log", f"Dailies: Calendar Check In at {button}")
            self.stopped.wait(0.4)
        else:
            self.report("log", "Dailies: Calendar no green Check In")
        return self._dailies_close_times(1)

    def _run_daily_gift(self, icon):
        """Daily gift icon, wait 2s, click (400, 640), then X back to battle."""
        self._dailies_step("opening Daily gift")
        if not self._click_icon(icon, "Daily gift icon"):
            return False
        self.stopped.wait(2.0)
        self._dailies_step("clicking Daily gift")
        if not self._step_click(dailies.GIFT_CLICK, "Daily gift button", pause=False):
            return False
        self.report("log", "Dailies: Daily gift click")
        self.stopped.wait(0.4)
        return self._dailies_close_times(1)

    def _run_daily_scarab_chest(self, icon):
        """Click the battle icon, wait 0.4s, then ESC back to battle. Do not open chests."""
        self._dailies_step("opening Scarab Chest")
        win, _ = self._snapshot()
        hwnd = None if win is None else win.hwnd
        if not self._click_icon(icon, "Scarab Chest icon", adjust=False):
            return False
        self.report("log", "Dailies: Scarab Chest opened, returning to battle")
        if self.stopped.wait(0.4) or not self._work_alive():
            return False
        capture.press_escape(hwnd)
        self.report("log", "Dailies: ESC")
        self.stopped.wait(0.45)
        return self._esc_until_battle("Dailies")

    def _run_daily_icon(self, label, icon, extra_find, x_times):
        self._dailies_step(f"opening {label}")
        if not self._click_icon(icon, f"{label} icon"):
            return False
        if extra_find is not None:
            _, extra = self._wait_for(extra_find, 4)
            if extra:
                self._dailies_step(f"clicking {label} green")
                if not self._step_click(extra, f"{label} button", pause=False):
                    return False
                self.report("log", f"Dailies: {label} green")
                self.stopped.wait(0.4)
            else:
                self.report("log", f"Dailies: {label} no green button")
        return self._dailies_close_times(x_times)

    def _run_dailies(self, win, img, force=False):
        if not force and not self.dailies_on.is_set():
            return
        run = threading.Event()
        run.set()
        self._flow = (run, "Dailies")
        why = "check" if force else "timer"
        self.report("log", f"Dailies: {why}, searching battle icons until none left")
        flows = (
            ("Swords", swords.find_swords_icon, None, None),
            ("Calendar", dailies.find_calendar_icon, dailies.find_check_in_button, 1),
            ("Daily gift", dailies.find_gift_icon, None, 1),
            ("Oracle gift", oracle_gift.find_oracle_gift_icon, None, None),
            ("Scarab Free Token", dailies.find_scarab_token_icon, dailies.find_scarab_token_free, 2),
            ("Scarab", dailies.find_scarab_icon, None, None),
            ("Scarab Chest", dailies.find_chest_icon, None, None),
            ("Beer", dailies.find_beer_icon, dailies.find_free_button, 1),
            ("Meteorite", dailies.find_meteorite_icon, dailies.find_free_button, 1),
            ("Crystal", dailies.find_crystal_icon, dailies.find_free_button, 1),
        )
        score_names = {
            "Calendar": "daily_calendar",
            "Daily gift": "daily_gift",
            "Scarab": "daily_scarab",
            "Scarab Free Token": "daily_scarab_token",
            "Scarab Chest": "daily_chest",
            "Beer": "daily_beer",
            "Meteorite": "daily_meteorite",
            "Crystal": "daily_crystal",
            "Oracle gift": "oracle_gift",
            "Swords": "swords",
        }
        found_any = False
        leftover_checks = 0
        found_since_check = False
        for _round in range(30):
            if not run.is_set() or self.stopped.is_set():
                break
            if not force and not self.dailies_on.is_set():
                break
            _, snap = self._snapshot()
            if isinstance(snap, str) or snap is None:
                break
            img = snap
            picked = None
            for label, find_icon, extra, x_times in flows:
                icon = find_icon(img)
                if not icon:
                    continue
                if label == "Oracle gift":
                    score = oracle_gift.last_icon_score()
                elif label == "Swords":
                    score = swords.last_icon_score()
                else:
                    score = dailies.last_icon_score(score_names[label])
                score_bit = f" score {score:.2f}" if score is not None else ""
                self.report("log", f"Dailies: {label} at {icon}{score_bit}")
                picked = (label, icon, extra, x_times)
                break
            if picked is None:
                if leftover_checks == 0 or (leftover_checks == 1 and found_since_check):
                    leftover_checks += 1
                    found_since_check = False
                    self.report("log", f"Dailies: leftover check {leftover_checks}")
                    self.stopped.wait(DAILIES_LEFTOVER_WAIT)
                    continue
                if leftover_checks:
                    self.report("log", "Dailies: leftover check found nothing"
                                if not found_since_check else "Dailies: leftover checks done")
                else:
                    self.report("log", "Dailies: no more daily icons" if found_any else "Dailies: no daily icons")
                break
            found_any = True
            found_since_check = True
            label, icon, extra, x_times = picked
            if label == "Scarab":
                self._run_scarab(icon)
            elif label == "Calendar":
                self._run_daily_checkin(icon)
            elif label == "Daily gift":
                self._run_daily_gift(icon)
            elif label == "Oracle gift":
                self._run_oracle_gift(win, icon)
            elif label == "Swords":
                self._run_swords(win, icon)
            elif label == "Scarab Chest":
                self._run_daily_scarab_chest(icon)
            else:
                self._run_daily_icon(label, icon, extra, x_times)
            self.stopped.wait(0.35)
        else:
            self.report("log", "Dailies: stopped after 30 checks")
        self._mark_dailies_clocks_now()

    # --- clicking --------------------------------------------------------

    def _click(self, win, x, y, what, context, wait_for_user=True, fast=False, restore=True):
        """Click client point (x, y) unless covered or (by default) the user is using the mouse.

        wait_for_user=False clicks even while the user moves the mouse, and fails quietly.
        fast=True is only for green upgrade buttons.
        restore=False leaves the cursor on the click (upgrade sequence).
        """
        if not capture.is_point_visible(win, x, y):
            if wait_for_user:
                self.report("status", f"{what[0].upper() + what[1:]} is covered by another window")
            return False
        if wait_for_user and self._user_is_busy():
            self.report("status", self._user_busy_message(context))
            return False
        sx, sy = win.to_screen(x, y)
        if capture.click_and_return(sx, sy, abort_if_moved=wait_for_user, fast=fast, restore=restore):
            self._last_cursor = capture.cursor_pos()
            self._note_action()
            return True
        self._last_cursor = capture.cursor_pos()
        if wait_for_user:
            self._user_busy_until = time.monotonic() + (
                self._idle_pause_len() if self.idle_pause_on else GRABBED_MOUSE_PAUSE_SECONDS)
            self.report("status", "Mouse in use, click skipped")
        return False

    def _move_cursor(self, x, y):
        """Move to client (x, y) without clicking. False if covered or user busy."""
        win, _ = self._snapshot()
        if win is None:
            return False
        if not capture.is_point_visible(win, x, y):
            return False
        if self.idle_pause_on and self._user_is_busy():
            return False
        sx, sy = win.to_screen(x, y)
        capture.move_cursor(sx, sy)
        self._last_cursor = capture.cursor_pos()
        return True


class HotkeyThread(threading.Thread):
    """Global hotkeys via RegisterHotKey; needs its own message loop."""

    def __init__(self, keys, on_press, on_error):
        super().__init__(daemon=True)
        self.keys = keys            # {hotkey_id: (vk, name)}
        self.on_press = on_press
        self.on_error = on_error
        self.thread_id = None

    def run(self):
        user32 = ctypes.windll.user32
        self.thread_id = ctypes.windll.kernel32.GetCurrentThreadId()
        for key_id, (vk, name) in self.keys.items():
            if vk is None:
                continue
            if not user32.RegisterHotKey(None, key_id, MOD_NOREPEAT, vk):
                self.on_error(f"{name} hotkey is taken by another program; use the button instead")
        msg = wintypes.MSG()
        while user32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
            if msg.message == WM_HOTKEY and msg.wParam in self.keys:
                self.on_press(msg.wParam)
        for key_id in self.keys:
            user32.UnregisterHotKey(None, key_id)

    def stop(self):
        if self.thread_id:
            ctypes.windll.user32.PostThreadMessageW(self.thread_id, WM_QUIT, 0, 0)


class NeonScrollbar(tk.Canvas):
    """Dark trough and rounded green thumb.

    Window bar (always_show): visible whenever the Scrollbar option is ticked.
    Log bar: hidden when the log does not overflow.
    """

    def __init__(self, master, command=None, always_show=False, **kw):
        super().__init__(
            master, width=SCROLL_W, bg=SCROLL_BG, highlightthickness=0, bd=0,
            cursor="arrow", **kw,
        )
        self._command = command
        self._always_show = bool(always_show)
        self._lo = 0.0
        self._hi = 1.0
        self._hover = False
        self._drag = None
        self._thumb = (0, 0)
        self._track = (0, 0)
        self._pack_kw = None
        self._shown = False
        self._user_enabled = True
        self._in_set = False
        self._vis_job = None
        self.bind("<Configure>", lambda e: self._draw())
        self.bind("<Enter>", self._on_enter)
        self.bind("<Leave>", self._on_leave)
        self.bind("<Button-1>", self._on_down)
        self.bind("<B1-Motion>", self._on_drag)
        self.bind("<ButtonRelease-1>", self._on_up)
        self.bind("<MouseWheel>", self._on_wheel)

    def pack(self, **kw):
        self._pack_kw = kw
        if self._shown:
            self._pack_now()

    def set(self, lo, hi):
        try:
            self._lo = max(0.0, min(1.0, float(lo)))
            self._hi = max(0.0, min(1.0, float(hi)))
        except (TypeError, ValueError):
            return
        # yscrollcommand. Packing here lays the window out again, which calls
        # set() again until Python hits the recursion limit. Show or hide later.
        if self._in_set:
            return
        self._in_set = True
        try:
            self._queue_visibility()
            if self._shown and self._is_mapped():
                self._draw()
        finally:
            self._in_set = False

    def set_user_enabled(self, enabled):
        """Show the scrollbar whenever the Scrollbar option is ticked."""
        self._user_enabled = bool(enabled)
        self._sync_visibility()

    def _needed(self):
        if not self._user_enabled:
            return False
        if self._always_show:
            return True
        return self._lo > 0.001 or self._hi < 0.999

    def _is_mapped(self):
        try:
            return bool(self.winfo_ismapped())
        except tk.TclError:
            return False

    def _queue_visibility(self):
        needed = self._needed()
        if needed == self._shown and (not needed or self._is_mapped()):
            return
        if self._vis_job is not None:
            return
        try:
            self._vis_job = self.after_idle(self._finish_visibility)
        except tk.TclError:
            self._vis_job = None

    def _finish_visibility(self):
        self._vis_job = None
        try:
            self._sync_visibility()
        except tk.TclError:
            return

    def _sync_visibility(self):
        if self._in_set:
            self._queue_visibility()
            return
        needed = self._needed()
        if needed == self._shown and needed == self._is_mapped():
            if self._shown:
                self._draw()
            return
        self._shown = needed
        self._in_set = True
        try:
            self._apply_visibility()
        finally:
            self._in_set = False

    def _pack_now(self):
        kw = dict(self._pack_kw or {"side": "right", "fill": "y"})
        kw.pop("before", None)
        kw.pop("after", None)
        try:
            slaves = list(self.master.pack_slaves())
        except tk.TclError:
            slaves = []
        for slave in slaves:
            if slave is not self:
                kw["before"] = slave
                break
        super().pack(**kw)

    def _apply_visibility(self):
        if self._shown:
            self._pack_now()
            self._draw()
        elif self._is_mapped():
            self.pack_forget()

    def _on_enter(self, _event):
        self._hover = True
        self._draw()

    def _on_leave(self, _event):
        if self._drag is None:
            self._hover = False
            self._draw()

    def _on_wheel(self, event):
        if self._command:
            self._command("scroll", int(-event.delta / 120), "units")
        return "break"

    def _metrics(self):
        w = max(self.winfo_width(), SCROLL_W)
        h = max(self.winfo_height(), 24)
        pad = 4
        track_top = pad
        track_bot = h - pad
        track_h = max(1, track_bot - track_top)
        span = max(0.02, self._hi - self._lo)
        thumb_h = max(24, min(track_h, track_h * span))
        travel = max(0, track_h - thumb_h)
        y0 = track_top + self._lo * travel
        y1 = y0 + thumb_h
        return w, h, track_top, track_bot, y0, y1

    def _draw(self):
        if not self._shown:
            self.delete("all")
            return
        self.delete("all")
        w, h, track_top, track_bot, y0, y1 = self._metrics()
        self._track = (track_top, track_bot)
        self._thumb = (y0, y1)
        self.configure(bg=SCROLL_BG)
        self.create_rectangle(0, 0, w, h, fill=SCROLL_BG, outline="")
        self.create_rectangle(4, track_top, w - 4, track_bot, fill=SCROLL_TRACK, outline="")
        color = ACCENT if self._hover else ACCENT_DIM
        self._round_rect(2, y0, w - 2, y1, 5, color, "thumb")

    def _round_rect(self, x1, y1, x2, y2, r, fill, tag):
        r = max(1, min(r, (x2 - x1) / 2, (y2 - y1) / 2))
        self.create_rectangle(x1 + r, y1, x2 - r, y2, fill=fill, outline="", tags=tag)
        self.create_rectangle(x1, y1 + r, x2, y2 - r, fill=fill, outline="", tags=tag)
        self.create_oval(x1, y1, x1 + 2 * r, y1 + 2 * r, fill=fill, outline="", tags=tag)
        self.create_oval(x2 - 2 * r, y1, x2, y1 + 2 * r, fill=fill, outline="", tags=tag)
        self.create_oval(x1, y2 - 2 * r, x1 + 2 * r, y2, fill=fill, outline="", tags=tag)
        self.create_oval(x2 - 2 * r, y2 - 2 * r, x2, y2, fill=fill, outline="", tags=tag)

    def _on_down(self, event):
        _w, _h, track_top, track_bot, y0, y1 = self._metrics()
        if y0 <= event.y <= y1:
            self._drag = event.y - y0
            return
        track_h = max(1, track_bot - track_top)
        thumb_h = y1 - y0
        travel = max(1, track_h - thumb_h)
        frac = (event.y - track_top - thumb_h / 2) / travel
        if self._command:
            self._command("moveto", max(0.0, min(1.0, frac)))

    def _on_drag(self, event):
        if self._drag is None:
            return
        _w, _h, track_top, track_bot, y0, y1 = self._metrics()
        track_h = max(1, track_bot - track_top)
        thumb_h = max(1, y1 - y0)
        travel = max(1, track_h - thumb_h)
        frac = (event.y - track_top - self._drag) / travel
        if self._command:
            self._command("moveto", max(0.0, min(1.0, frac)))

    def _on_up(self, _event):
        self._drag = None


class App:
    def __init__(self, root):
        self.root = root
        self.events = queue.Queue()
        self.last_status = None
        self._log_repeat_text = None
        self._log_repeat_count = 0
        self._log_heartbeat = False
        self._log_skill3_count = 0
        self._log_autoplay_count = 0
        self._help_photos = []
        self._option_popups = []
        self._long_pin_menu = None
        self.settings = load_settings()
        apply_palette(True)
        self._pills = []
        self._info_buttons = []
        self.advanced_logging = bool(self.settings.get("advanced_logging"))
        self.debug_logging = bool(self.settings.get("debug_logging"))
        self.worker = Worker(self.events)
        self.worker.research_order = list(self.settings["research_order"])
        self.worker.research_custom = dict(self.settings.get("research_custom") or {})
        self.worker.research_strictness = self.settings["research_strictness"]
        self.worker.debug_logging = self.debug_logging
        self.worker.advanced_logging = self.advanced_logging
        self.worker.autoplay_stop_on = self.settings["autoplay_stop_on"]
        self.worker.autoplay_stop_level = self.settings["autoplay_stop_level"]
        self.worker.autoplay_stuck_on = self.settings["autoplay_stuck_on"]
        self.worker.autoplay_stuck_level = self.settings["autoplay_stuck_level"]
        self.worker.autoplay_stuck_back = self.settings["autoplay_stuck_back"]
        self.worker.autoplay_stuck_push = int(self.settings.get("autoplay_stuck_push") or 3)
        self.worker.autoplay_push_more_on = bool(self.settings.get("autoplay_push_more_on", False))
        self.worker.autoplay_push_more_mins = int(self.settings.get("autoplay_push_more_mins") or 0)
        self.worker.autoplay_empower_on = self.settings["autoplay_empower_on"]
        self.worker.autoplay_empower_mins = self.settings["autoplay_empower_mins"]
        self.worker.autoplay_level_increase = self.settings["autoplay_level_increase"]
        self.worker.tank_skip_until = 0.0
        if self.settings.get("tank_skip_until"):
            self.settings["tank_skip_until"] = 0.0
            save_settings(self.settings)
        self.worker.guardian_slot = int(self.settings.get("guardian_slot") or 0)
        self.worker.guardian_icon_mode = self.settings.get("guardian_icon", "baby")
        self.worker.guardian_icon_path = str(_guardian_icon_path())
        self._program_on = False
        self._idle_start_armed = True
        self.worker.skill3_on = bool(self.settings.get("skill3_on", True))
        self.worker.skill3_every_seconds = float(self.settings.get("skill3_every_seconds") or 15)
        self.worker.log_skill3_clicks = bool(self.settings.get("log_skill3_clicks", False))
        self.worker.upgrade_every_on = bool(self.settings.get("upgrade_every_on", True))
        self.worker.upgrade_every_seconds = float(
            self.settings.get("upgrade_every_seconds") or UPGRADE_IDLE_SECONDS)
        self.worker.upgrade_next_milestone_on = bool(
            self.settings.get("upgrade_next_milestone_on", True))
        self.worker.icon_scan_p1_seconds = float(
            self.settings.get("icon_scan_p1_seconds") or ICON_SCAN_P1_SECONDS)
        self.worker.icon_scan_p2_seconds = float(
            self.settings.get("icon_scan_p2_seconds") or ICON_SCAN_P2_SECONDS)
        self.worker.icon_priority = _normalize_icon_priority(self.settings.get("icon_priority"))
        self._apply_misc_runtime()
        self.worker.dailies_at_on = [
            bool(self.settings.get("dailies_at1_on", False)),
            bool(self.settings.get("dailies_at2_on", False)),
        ]
        self.worker.dailies_at = [
            self.settings.get("dailies_at1") or "9:01",
            self.settings.get("dailies_at2") or "23:40",
        ]
        self.worker._mark_dailies_clocks_now()
        self.worker.research_slots = list(self.settings.get("research_slots") or [])
        self.worker.map_accel_ends_at = float(self.settings.get("map_accel_ends_at") or 0)
        self.worker.map_mission_ends_at = float(self.settings.get("map_mission_ends_at") or 0)
        self.worker.map_v10_search = {
            kind: bool(self.settings.get(f"map_v10_{kind}", True))
            for kind, _ in MAP_V10_MISSION_TYPES
        }
        self.worker.map_v10_order = list(self.settings["map_v10_order"])
        self.worker.map_short_search = {
            kind: bool(self.settings.get(f"map_short_{kind}", True))
            for kind, _ in MAP_SHORT_MISSION_TYPES
        }
        self.worker.map_short_order = list(self.settings["map_short_order"])
        self.worker.map_robust_search = bool(self.settings.get("map_robust_search", True))
        self.worker.start_mission_y_fix_on = bool(
            self.settings.get("start_mission_y_fix_on", False))
        self.worker.start_mission_y_fix = int(self.settings.get("start_mission_y_fix") or 0)
        self._sync_long_pin_icons()
        if self.settings.get("accelerated_research"):
            self.worker.accelerated_on.set()
        if self.settings.get("accelerated_mapping"):
            self.worker.map_accel_on.set()
        if self.settings.get("accelerated_map_missions"):
            self.worker.map_mission_accel_on.set()
        self.empower_label = None

        root.title(APP_NAME)
        root.configure(bg=WINDOW_EDGE)
        x = int(self.settings.get("window_x", 20))
        y = int(self.settings.get("window_y", 20))
        root.geometry(f"{WINDOW_WIDTH}x520+{x}+{y}")
        root.minsize(300, 280)
        root.overrideredirect(True)
        self._apply_topmost()
        self._set_icon()
        self._load_title_logo()
        self._load_info_icon()
        self._bind_target = None
        self.hotkey = None
        self.root.bind_all("<Button-1>", self._clear_entry_focus, add="+")
        self._chrome = tk.Frame(root, bg=BG)
        self._chrome.pack(fill="both", expand=True, padx=BORDER, pady=BORDER)
        self._chrome.bind("<Configure>", lambda e: self._apply_round_corners())
        self._build_title_bar()
        self._build_scroll_shell()
        self._popup_ignore_until = 0.0
        self.root.bind_all("<Button-1>", self._on_option_popup_click, add="+")
        self._build_app_options()
        self.campaign_level = None
        flags = {
            4: self.worker.mapping_on,
            6: self.worker.expedition_on,
            7: self.worker.guardian_on,
            3: self.worker.engineer_on,
            10: self.worker.tank_on,
            11: self.worker.awaken_on,
            12: self.worker.pickaxe_on,
            14: self.worker.quest_log_on,
            17: self.worker.blessing_on,
            20: self.worker.chaos_rift_on,
            16: self.worker.chaos_rift_market_on,
            18: self.worker.tome_on,
            21: self.worker.alchemy_on,
            25: self.worker.oracle_on,
            26: self.worker.pirates_price_on,
            13: self.worker.dailies_on,
            8: self.worker.autoplay_on,
            1: self.worker.upgrades_on,
            2: self.worker.research_on,
        }
        self.toggles = {}
        folder_ready = False
        for key_id, name in TOGGLE_DEFS:
            if key_id in BATTLE_ICON_FOLDER_KEYS:
                if not folder_ready:
                    self._build_battle_icons_folder()
                    folder_ready = True
                if key_id == DAILIES_KEY:
                    dummy = self._build_dailies_folder()
                    self.toggles[key_id] = (name, flags[key_id], dummy)
                    continue
                btn = self._make_toggle_button(
                    key_id, parent=self.battle_icons_frame, padx=8, pady=2)
            elif key_id in (MAP_KEY, RESEARCH_KEY):
                btn = self._make_timer_toggle(key_id, parent=self.body)
            else:
                btn = self._make_toggle_button(key_id)
            self.toggles[key_id] = (name, flags[key_id], btn)
        self._build_research_options()
        self._all_on = False
        self._onoff_row = tk.Frame(self.body, bg=BG)
        self._onoff_row.pack(fill="x", padx=10, pady=3)
        self.on_btn = self._make_action_row(
            self._onoff_row, self.turn_selected_on, "left", (0, 3),
        )
        self.off_btn = self._make_action_row(
            self._onoff_row, self.turn_all_off, "right", (3, 0),
        )
        self._onoff_slider = tk.Canvas(
            self._onoff_row, height=42, highlightthickness=0, bd=0, cursor="hand2", bg=BG,
        )
        self._onoff_slider.bind("<Button-1>", self._onoff_slider_click)
        self._onoff_slider.bind("<Configure>", lambda _e: self._paint_onoff_slider())
        self.all_btn = self.on_btn
        self.advanced_btn = self._make_state_row(
            self.body, self.toggle_advanced_logging, ("Segoe UI", 9), 10, (0, 3),
            switch=False, center_text=True,
        )
        self.status_var = tk.StringVar(value="")
        self.status_label = tk.Label(
            self.body, textvariable=self.status_var, bg=BG, fg=FG, font=("Segoe UI", 10),
            anchor="w", justify="left", wraplength=320,
        )
        self.status_label.bind("<Configure>", self._on_status_configure)
        self.debug_btn = self._make_state_row(
            self.body, self.toggle_debug_logging, ("Segoe UI", 9), 10, (0, 3),
            switch=False, center_text=True,
        )
        self.debug_buttons_btn = tk.Button(
            self.body, text="Debug buttons  \u25b8", command=self.toggle_debug_buttons,
            font=("Segoe UI", 9), bg=PANEL_BTN, fg=FG, activebackground=PANEL_BTN_ACTIVE,
            activeforeground=FG, relief="flat", bd=0, cursor="hand2", pady=3,
        )
        if self.settings.get("show_debug_buttons"):
            self.debug_buttons_btn.pack(fill="x", padx=10, pady=(0, 3))
        self.info = tk.Frame(self.body, bg=PANEL_BG)
        for items in (
            (
                ("Save screenshot", self.save_screenshot),
                ("Adjust", self.adjust),
                ("Fix window", self.fix_window),
            ),
            (
                ("What see?Map", self.what_see),
                ("What see?Research", self.look_for_levels),
                ("Grab map timers", self.grab_timers),
            ),
            (
                ("Slide left", self.slide_left),
                ("Slide right", self.slide_right),
                ("Slide up", self.slide_up),
                ("Slide down", self.slide_down),
            ),
            (
                ("After empower", self.after_empower),
                ("Reset map timer", self.reset_map_timer),
                ("Full map search", self.full_map_search),
            ),
        ):
            row = tk.Frame(self.info, bg=PANEL_BG)
            row.pack(fill="x", padx=8, pady=(0, 2))
            for text, command in items:
                tk.Button(
                    row, text=text, command=command, font=("Segoe UI", 8),
                    bg=PANEL_BTN, fg=FG, activebackground=PANEL_BTN_ACTIVE, activeforeground=FG,
                    relief="flat", bd=0, padx=4, cursor="hand2",
                ).pack(side="left", padx=(0, 4))
        tk.Frame(self.info, bg=PANEL_BG, height=6).pack()

        self.log_frame = tk.Frame(self.body, bg=BG)
        self.log = tk.Text(
            self.log_frame, height=10, bg=LOG_BG, fg=LOG_FG, insertbackground=LOG_FG,
            relief="flat", font=("Consolas", 9), state="disabled", wrap="word",
            highlightthickness=0, bd=0,
        )
        self.log_bar = NeonScrollbar(self.log_frame, command=self.log.yview)
        self.log.configure(yscrollcommand=self.log_bar.set)
        self.log_bar.pack(side="right", fill="y", padx=(2, 0))
        self.log.pack(side="left", fill="both", expand=True)
        self._bottom_pad = tk.Frame(self.body, bg=BG, height=10)
        self._bottom_pad.pack(fill="x")
        self._bottom_pad.pack_propagate(False)

        self.worker.start()
        self._restart_hotkeys()

        for key_id in self.toggles:
            self._refresh_toggle(key_id)
        self._refresh_all_button()
        self._refresh_advanced_button()
        self._refresh_debug_button()
        self._apply_simplified_view()
        root.after_idle(self._apply_simplified_view)
        self.write_log("Helper started.")
        root.protocol("WM_DELETE_WINDOW", self.close)
        root.bind("<Alt-F4>", lambda e: self.close())
        root.bind("<Map>", self._on_root_map)
        root.bind("<Configure>", lambda e: self._apply_round_corners())
        root.after(100, self.pump)
        root.after(50, self._win32_appwindow)
        root.after(200, self._fit_window)
        root.after(1000, self._tick_accel_label)
        root.after(1000, self._tick_idle_start)
        self._start_intro()

    def _build_title_bar(self):
        bar = tk.Frame(self._chrome, bg=BG, height=TITLE_BAR_H)
        bar.pack(fill="x")
        bar.pack_propagate(False)
        tk.Frame(bar, bg=ACCENT, height=1).pack(side="bottom", fill="x")
        close = tk.Canvas(
            bar, width=34, height=TITLE_BAR_H, bg=BG, highlightthickness=0, bd=0, cursor="hand2",
        )
        close.pack(side="right")
        self._close_canvas = close
        self._draw_close_btn(False)
        close.bind("<Button-1>", lambda e: self.close())
        close.bind("<Enter>", lambda e: self._draw_close_btn(True))
        close.bind("<Leave>", lambda e: self._draw_close_btn(False))
        minimize = tk.Canvas(
            bar, width=34, height=TITLE_BAR_H, bg=BG, highlightthickness=0, bd=0, cursor="hand2",
        )
        minimize.pack(side="right")
        self._min_canvas = minimize
        self._draw_min_btn(False)
        minimize.bind("<Button-1>", self._minimize)
        minimize.bind("<Enter>", lambda e: self._draw_min_btn(True))
        minimize.bind("<Leave>", lambda e: self._draw_min_btn(False))
        pin = tk.Canvas(
            bar, width=34, height=TITLE_BAR_H, bg=BG, highlightthickness=0, bd=0, cursor="hand2",
        )
        pin.pack(side="right")
        self._pin_canvas = pin
        self._draw_pin_btn(False)
        pin.bind("<Button-1>", self._toggle_pin)
        pin.bind("<Enter>", lambda e: self._draw_pin_btn(True), add="+")
        pin.bind("<Leave>", lambda e: self._draw_pin_btn(False), add="+")
        self._bind_tooltip(pin, "Always on top")
        icon = getattr(self, "_title_logo_image", None)
        drag_widgets = [bar]
        if icon is not None:
            logo = tk.Label(bar, image=icon, bg=BG, bd=0, highlightthickness=0)
            self._title_logo = logo
            logo.pack(side="left", padx=(12, 0))
            drag_widgets.append(logo)
            title_padx = (8, 12)
        else:
            title_padx = 12
        title = tk.Label(
            bar, text=APP_NAME, bg=BG, fg=ACCENT, font=("Segoe UI", 11, "bold"),
            anchor="w",
        )
        self._title_label = title
        title.pack(side="left", fill="both", expand=True, padx=title_padx)
        drag_widgets.append(title)
        for widget in drag_widgets:
            widget.bind("<ButtonPress-1>", self._title_drag_start)
            widget.bind("<B1-Motion>", self._title_drag)
            widget.bind("<ButtonRelease-1>", self._title_drag_end)

    def _draw_close_btn(self, hover):
        c = self._close_canvas
        c.delete("all")
        cx, cy, r = 17, TITLE_BAR_H / 2, 10
        fill = CLOSE_HOVER if hover else BG
        ring = CLOSE_RING if hover else ACCENT_DIM
        c.create_oval(cx - r, cy - r, cx + r, cy + r, fill=fill, outline=ring, width=1)
        c.create_text(
            cx, cy - 1, text="\u00d7", fill=FG if hover else ACCENT,
            font=("Segoe UI", 12, "bold"),
        )

    def _draw_min_btn(self, hover):
        c = self._min_canvas
        c.delete("all")
        cx, cy, r = 17, TITLE_BAR_H / 2, 10
        fill = MIN_HOVER if hover else BG
        ring = ACCENT if hover else ACCENT_DIM
        c.create_oval(cx - r, cy - r, cx + r, cy + r, fill=fill, outline=ring, width=1)
        c.create_text(
            cx, cy - 2, text="_", fill=FG if hover else ACCENT,
            font=("Segoe UI", 12, "bold"),
        )

    def _draw_pin_btn(self, hover):
        c = getattr(self, "_pin_canvas", None)
        if c is None:
            return
        c.delete("all")
        cx, cy, r = 17, TITLE_BAR_H / 2, 10
        pinned = bool(self.settings.get("always_on_top", True))
        fill = MIN_HOVER if hover else BG
        ring = ACCENT if (hover or pinned) else ACCENT_DIM
        c.create_oval(cx - r, cy - r, cx + r, cy + r, fill=fill, outline=ring, width=1)
        color = FG if hover else (ACCENT if pinned else ACCENT_DIM)
        # Thumbtack: wide oval head, short tapering needle.
        hx0, hy0, hx1, hy1 = cx - 6, cy - 6, cx + 6, cy + 1
        needle = (cx - 2, cy + 1, cx + 2, cy + 1, cx, cy + 8)
        if pinned:
            c.create_oval(hx0, hy0, hx1, hy1, fill=color, outline=color)
            c.create_polygon(*needle, fill=color, outline=color)
        else:
            c.create_oval(hx0, hy0, hx1, hy1, fill=fill, outline=color, width=1)
            c.create_line(cx, cy + 1, cx, cy + 8, fill=color, width=2, capstyle="round")

    def _bind_tooltip(self, widget, text):
        widget.bind("<Enter>", lambda _e, w=widget, t=text: self._tooltip_enter(w, t), add="+")
        widget.bind("<Leave>", lambda _e: self._hide_tooltip(), add="+")
        widget.bind("<Button-1>", lambda _e: self._hide_tooltip(), add="+")

    def _tooltip_enter(self, widget, text):
        self._hide_tooltip()
        self._tooltip_after = self.root.after(400, lambda: self._place_tooltip(widget, text))

    def _place_tooltip(self, widget, text):
        self._tooltip_after = None
        try:
            if not widget.winfo_exists():
                return
        except tk.TclError:
            return
        self._hide_tooltip()
        win = tk.Toplevel(self.root)
        win.wm_overrideredirect(True)
        try:
            win.transient(self.root)
            win.attributes("-topmost", True)
        except tk.TclError:
            pass
        tk.Label(
            win, text=text, bg=PANEL_BTN, fg=FG, font=("Segoe UI", 8),
            padx=8, pady=3, bd=0, highlightthickness=1,
            highlightbackground=ACCENT_DIM,
        ).pack()
        win.update_idletasks()
        x = widget.winfo_rootx()
        y = widget.winfo_rooty() + widget.winfo_height() + 6
        win.geometry(f"+{x}+{y}")
        self._tooltip = win

    def _hide_tooltip(self):
        after = getattr(self, "_tooltip_after", None)
        if after is not None:
            try:
                self.root.after_cancel(after)
            except tk.TclError:
                pass
            self._tooltip_after = None
        win = getattr(self, "_tooltip", None)
        self._tooltip = None
        if win is None:
            return
        try:
            win.destroy()
        except tk.TclError:
            pass

    def _toggle_pin(self, _event=None):
        self.settings["always_on_top"] = not bool(self.settings.get("always_on_top", True))
        save_settings(self.settings)
        self._apply_topmost()
        self._draw_pin_btn(True)

    def _minimize(self, _event=None):
        """Drop to the taskbar. The borderless frame comes back on restore."""
        self._hide_tooltip()
        try:
            self.settings["window_x"] = int(self.root.winfo_x())
            self.settings["window_y"] = int(self.root.winfo_y())
            save_settings(self.settings)
        except (tk.TclError, OSError, TypeError, ValueError):
            pass
        self._ignore_map = True
        self.root.overrideredirect(False)
        self.root.iconify()
        self._ignore_map = False
        self._want_restore = True

    def _on_root_map(self, event):
        if event.widget is not self.root or getattr(self, "_ignore_map", False):
            return
        if not getattr(self, "_want_restore", False):
            return
        try:
            if self.root.state() != "normal":
                return
        except tk.TclError:
            return
        self._want_restore = False
        self.root.overrideredirect(True)
        self._round_size = None
        x = int(self.settings.get("window_x", 20))
        y = int(self.settings.get("window_y", 20))
        self.root.geometry(f"+{x}+{y}")
        self.root.after(10, self._win32_appwindow)

    def _hwnd(self):
        user32 = ctypes.windll.user32
        return user32.GetParent(self.root.winfo_id()) or self.root.winfo_id()

    def _win32_appwindow(self):
        """Keep a taskbar button after dropping the native title bar."""
        GWL_EXSTYLE = -20
        WS_EX_APPWINDOW = 0x00040000
        WS_EX_TOOLWINDOW = 0x00000080
        user32 = ctypes.windll.user32
        hwnd = self._hwnd()
        get_long = getattr(user32, "GetWindowLongPtrW", user32.GetWindowLongW)
        set_long = getattr(user32, "SetWindowLongPtrW", user32.SetWindowLongW)
        style = get_long(hwnd, GWL_EXSTYLE)
        set_long(hwnd, GWL_EXSTYLE, (style | WS_EX_APPWINDOW) & ~WS_EX_TOOLWINDOW)
        self._apply_topmost()
        self.root.withdraw()
        self.root.after(10, self._show_at_saved_pos)

    def _set_round_rgn(self, hwnd, w, h, radius):
        if not hwnd or w < 8 or h < 8:
            return
        rgn = ctypes.windll.gdi32.CreateRoundRectRgn(
            0, 0, int(w) + 1, int(h) + 1, int(radius) * 2, int(radius) * 2,
        )
        ctypes.windll.user32.SetWindowRgn(int(hwnd), rgn, True)

    def _apply_round_corners(self):
        try:
            self.root.update_idletasks()
            if str(self.root.state()) == "iconic":
                return
        except tk.TclError:
            return
        w = self.root.winfo_width()
        h = self.root.winfo_height()
        if w < 8 or h < 8:
            return
        chrome = getattr(self, "_chrome", None)
        cw = chrome.winfo_width() if chrome is not None else 0
        ch = chrome.winfo_height() if chrome is not None else 0
        key = (w, h, cw, ch)
        if getattr(self, "_round_size", None) == key:
            return
        self._round_size = key
        self._set_round_rgn(self._hwnd(), w, h, CORNER_RADIUS)
        if chrome is not None and cw >= 8 and ch >= 8:
            self._set_round_rgn(
                chrome.winfo_id(), cw, ch, max(6, CORNER_RADIUS - BORDER),
            )

    def _show_at_saved_pos(self):
        self.root.deiconify()
        x = int(self.settings.get("window_x", 20))
        y = int(self.settings.get("window_y", 20))
        self.root.geometry(f"+{x}+{y}")
        self._set_icon()

    def _mix_black(self, hex_color, alpha):
        h = hex_color.lstrip("#")
        r, g, b = int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)
        a = max(0.0, min(1.0, float(alpha)))
        return f"#{int(r * a):02x}{int(g * a):02x}{int(b * a):02x}"

    def _intro_fade(self, elapsed, start, end):
        if elapsed <= start:
            return 0.0
        if elapsed >= end:
            return 1.0
        t = (elapsed - start) / max(1.0, end - start)
        return t * t * (3.0 - 2.0 * t)

    def _intro_fonts(self):
        import tkinter.font as tkfont
        names = {n.lower(): n for n in tkfont.families(self.root)}
        italic = None
        for want in ("georgia", "palatino linotype", "constantia", "times new roman"):
            if want in names:
                italic = names[want]
                break
        title = ("Segoe UI", 13, "bold")
        tag = (italic, 12, "italic") if italic else ("Segoe UI", 11, "italic")
        return title, tag

    def _start_intro(self):
        if self._misc_feature_on("disable_intro"):
            return
        chrome = getattr(self, "_chrome", None)
        if chrome is None:
            return
        self._intro_logo_src = None
        try:
            png = HERE / "icon_512.png"
            if png.exists():
                with Image.open(png) as im:
                    self._intro_logo_src = im.convert("RGBA")
        except OSError:
            self._intro_logo_src = None
        self._intro_fonts_ready = self._intro_fonts()
        overlay = tk.Canvas(
            chrome, bg="#000000", highlightthickness=0, bd=0, cursor="hand2",
        )
        self._intro = overlay
        self._intro_job = None
        self._intro_photos = []
        self._intro_items = None
        self._intro_painting = False
        self._intro_t0 = None
        overlay.place(relx=0, rely=0, relwidth=1, relheight=1)
        tk.Misc.lift(overlay)
        overlay.bind("<Button-1>", lambda e: self._end_intro())
        overlay.bind("<Configure>", lambda e: self._paint_intro())
        self._paint_intro()
        self._intro_job = self.root.after(16, self._tick_intro)

    def _tick_intro(self):
        if getattr(self, "_intro", None) is None:
            return
        t0 = getattr(self, "_intro_t0", None)
        if t0 is not None and (time.monotonic() - t0) * 1000.0 >= INTRO_MS:
            self._end_intro()
            return
        self._paint_intro()
        self._intro_job = self.root.after(16, self._tick_intro)

    def _intro_text_height(self, font, text, width):
        import tkinter.font as tkfont
        key = (font, text, int(width))
        cache = getattr(self, "_intro_text_h", None)
        if cache is None:
            cache = {}
            self._intro_text_h = cache
        if key in cache:
            return cache[key]
        measure = tkfont.Font(self.root, font=font)
        space = measure.measure(" ")
        lines = 1
        used = 0
        for word in text.split():
            word_w = measure.measure(word)
            if used and used + space + word_w > width:
                lines += 1
                used = word_w
            else:
                used = word_w if not used else used + space + word_w
        height = lines * measure.metrics("linespace")
        cache[key] = height
        return height

    def _intro_layout_for(self, w, h):
        key = (int(w), int(h))
        if getattr(self, "_intro_layout_key", None) == key:
            return self._intro_layout
        title_font, tag_font = self._intro_fonts_ready
        pad = 12
        gap_title, gap_tag = (14, 16) if h < 340 else (28, 36)
        title_px = self._intro_text_height(title_font, INTRO_TITLE, max(40, w - 24))
        tag_px = self._intro_text_height(tag_font, INTRO_TAGLINE, max(40, w - 28))
        room = h - pad * 2 - title_px - tag_px - gap_title - gap_tag
        if room < 72:
            gap_title, gap_tag = 8, 10
            room = h - pad * 2 - title_px - tag_px - gap_title - gap_tag
        logo = min(240, max(16, w - 56), max(16, int(room)))
        logo = max(8, int(logo) // 2 * 2)
        layout = {
            "logo": logo,
            "pad": pad,
            "gap_title": gap_title,
            "gap_tag": gap_tag,
            "title_px": title_px,
            "tag_px": tag_px,
        }
        self._intro_layout_key = key
        self._intro_layout = layout
        return layout

    def _intro_places(self, h, layout, draw_logo):
        pad = layout["pad"]
        block = (
            layout["title_px"] + layout["gap_title"] + draw_logo
            + layout["gap_tag"] + layout["tag_px"]
        )
        top = max(pad, (h - block) / 2.0)
        if top + block > h - pad:
            top = max(0, h - pad - block)
        title_y = top + layout["title_px"] / 2.0
        cy = top + layout["title_px"] + layout["gap_title"] + draw_logo / 2.0
        tag_y = (
            top + layout["title_px"] + layout["gap_title"] + draw_logo
            + layout["gap_tag"] + layout["tag_px"] / 2.0
        )
        return title_y, cy, tag_y

    def _paint_intro(self):
        overlay = getattr(self, "_intro", None)
        if overlay is None or getattr(self, "_intro_painting", False):
            return
        try:
            w = overlay.winfo_width()
            h = overlay.winfo_height()
        except tk.TclError:
            return
        if w < 8 or h < 8:
            return
        self._intro_painting = True
        try:
            if self._intro_t0 is None:
                self._intro_t0 = time.monotonic()
            elapsed = (time.monotonic() - self._intro_t0) * 1000.0
            title_a = self._intro_fade(elapsed, 200, 1400)
            logo_a = self._intro_fade(elapsed, 600, 2400)
            tag_a = self._intro_fade(elapsed, 1800, 3200)
            layout = self._intro_layout_for(w, h)
            grow = 0.88 + 0.12 * logo_a
            draw_logo = max(8, int(layout["logo"] * grow) // 2 * 2)
            cx = w / 2
            title_y, cy, tag_y = self._intro_places(h, layout, draw_logo)
            title_font, tag_font = self._intro_fonts_ready
            if self._intro_items is None:
                self._intro_items = {
                    "title": overlay.create_text(
                        cx, title_y, text=INTRO_TITLE, fill="#000000",
                        font=title_font, justify="center", width=max(40, w - 24),
                    ),
                    "logo": overlay.create_image(cx, cy),
                    "tag": overlay.create_text(
                        cx, tag_y, text=INTRO_TAGLINE, fill="#000000",
                        font=tag_font, justify="center", width=max(40, w - 28),
                    ),
                }
            else:
                overlay.coords(self._intro_items["title"], cx, title_y)
                overlay.coords(self._intro_items["logo"], cx, cy)
                overlay.coords(self._intro_items["tag"], cx, tag_y)
                overlay.itemconfigure(self._intro_items["title"], width=max(40, w - 24))
                overlay.itemconfigure(self._intro_items["tag"], width=max(40, w - 28))
            overlay.itemconfigure(
                self._intro_items["title"], fill=self._mix_black(GOLD, title_a),
            )
            overlay.itemconfigure(
                self._intro_items["tag"], fill=self._mix_black(ACCENT, tag_a),
            )
            photo = self._intro_logo_photo(draw_logo, logo_a)
            if photo is not None:
                overlay.itemconfigure(self._intro_items["logo"], image=photo)
        except tk.TclError:
            return
        finally:
            self._intro_painting = False

    def _intro_logo_photo(self, size, alpha):
        src = getattr(self, "_intro_logo_src", None)
        if src is None or alpha <= 0.01:
            self._intro_photos = []
            return None
        size = max(8, int(size) // 2 * 2)
        alpha = round(max(0.0, min(1.0, float(alpha))) * 20) / 20
        key = (size, alpha)
        if getattr(self, "_intro_logo_key", None) == key and self._intro_photos:
            return self._intro_photos[0]
        base = getattr(self, "_intro_logo_base", None)
        if getattr(self, "_intro_logo_base_size", 0) != size or base is None:
            resample = getattr(getattr(Image, "Resampling", Image), "LANCZOS", Image.NEAREST)
            hi = max(size * 2, size)
            ring = src.resize((hi, hi), resample)
            base = ring.resize((size, size), resample)
            self._intro_logo_base = base
            self._intro_logo_base_size = size
        faded = base.copy()
        if alpha < 0.999:
            faded.putalpha(base.getchannel("A").point(lambda p, a=alpha: int(p * a)))
        bg = Image.new("RGBA", faded.size, (0, 0, 0, 255))
        im = Image.alpha_composite(bg, faded)
        photo = ImageTk.PhotoImage(im.convert("RGB"), master=self.root)
        self._intro_photos = [photo]
        self._intro_logo_key = key
        return photo

    def _end_intro(self, _event=None):
        job = getattr(self, "_intro_job", None)
        self._intro_job = None
        if job is not None:
            try:
                self.root.after_cancel(job)
            except tk.TclError:
                pass
        overlay = getattr(self, "_intro", None)
        self._intro = None
        if overlay is not None:
            try:
                overlay.destroy()
            except tk.TclError:
                pass
        self._intro_photos = []
        self._intro_logo_src = None
        self._intro_logo_base = None
        self._intro_items = None
        self._intro_painting = False
        self._intro_layout_key = None
        self._intro_layout = None
        self._intro_text_h = None

    def _title_drag_start(self, event):
        self._drag_off = (event.x_root - self.root.winfo_x(), event.y_root - self.root.winfo_y())

    def _title_drag(self, event):
        off = getattr(self, "_drag_off", None)
        if not off:
            return
        self.root.geometry(f"+{event.x_root - off[0]}+{event.y_root - off[1]}")

    def _title_drag_end(self, _event=None):
        self._drag_off = None
        try:
            x, y = int(self.root.winfo_x()), int(self.root.winfo_y())
        except tk.TclError:
            return
        if self.settings.get("window_x") == x and self.settings.get("window_y") == y:
            return
        self.settings["window_x"] = x
        self.settings["window_y"] = y
        save_settings(self.settings)

    def _build_scroll_shell(self):
        shell = tk.Frame(self._chrome, bg=BG)
        shell.pack(fill="both", expand=True)
        self._scroll = tk.Canvas(shell, bg=BG, highlightthickness=0, bd=0)
        self._vbar = NeonScrollbar(shell, command=self._scroll.yview, always_show=True)
        self._scroll.configure(yscrollcommand=self._vbar.set)
        self._scroll.pack(side="left", fill="both", expand=True)
        self._vbar.pack(side="right", fill="y", padx=(0, 2), pady=(4, 6))
        self._vbar.set_user_enabled(bool(self.settings.get("slider_on", False)))
        self.body = tk.Frame(self._scroll, bg=BG)
        self._body_win = self._scroll.create_window((0, 0), window=self.body, anchor="nw")
        self.body.bind("<Configure>", lambda e: self._sync_scrollregion())
        self._scroll.bind("<Configure>", self._on_canvas_configure)
        self.root.bind_all("<MouseWheel>", self._on_mousewheel, add="+")
        self.root.bind_all("<Up>", self._on_arrow_scroll, add="+")
        self.root.bind_all("<Down>", self._on_arrow_scroll, add="+")

    def _on_canvas_configure(self, event):
        self._scroll.itemconfigure(self._body_win, width=event.width)

    def _sync_scrollregion(self):
        self._scroll.configure(scrollregion=self._scroll.bbox("all"))

    def _over_log(self, widget):
        frame = getattr(self, "log_frame", None)
        while widget is not None:
            if widget is frame or widget is getattr(self, "log", None):
                return True
            widget = getattr(widget, "master", None)
        return False

    def _on_mousewheel(self, event):
        menu = getattr(self, "_premade_popup", None)
        if menu is not None:
            widget = event.widget
            while widget is not None:
                if widget is menu:
                    canvas = getattr(self, "_premade_canvas", None)
                    if canvas is not None:
                        canvas.yview_scroll(int(-event.delta / 120), "units")
                    return "break"
                widget = getattr(widget, "master", None)
            self._close_premade_menu()
        if self._over_log(event.widget):
            if getattr(self, "log", None) is not None:
                self.log.yview_scroll(int(-event.delta / 120), "units")
            return "break"
        if not getattr(self, "_scroll", None):
            return
        self._scroll.yview_scroll(int(-event.delta / 120), "units")

    def _on_arrow_scroll(self, event):
        """Up/Down scroll the helper the same way as the mouse wheel."""
        if getattr(self, "_bind_target", None) is not None:
            return
        if isinstance(event.widget, tk.Entry):
            return
        units = -1 if event.keysym == "Up" else 1
        if self._over_log(event.widget):
            if getattr(self, "log", None) is not None:
                self.log.yview_scroll(units, "units")
            return "break"
        if not getattr(self, "_scroll", None):
            return
        self._scroll.yview_scroll(units, "units")
        return "break"

    def _build_app_options(self):
        self.app_options_btn = tk.Button(
            self.body, text="\u2699  Options  \u25b8", command=self.toggle_app_options,
            font=("Segoe UI", 10, "bold"), bg=OPTIONS_BG, fg=FG,
            activebackground=OPTIONS_BG_ACTIVE, activeforeground=FG,
            relief="flat", bd=0, cursor="hand2", pady=6,
        )
        self.app_options_btn._color_role = "options"
        self.app_options_btn.pack(fill="x", padx=10, pady=(10, 6))
        frame = self.app_options_frame = tk.Frame(self.body, bg=PANEL_BG)
        self._option_dropdowns = {}

        onoff = self._add_option_dropdown(frame, "ON/OFF Menu", "onoff", pady=(8, 2))
        self._f10_on_vars = {}
        on_chosen = set(self.settings["f10_on_toggles"])
        for key_id, name in TOGGLE_DEFS:
            row = tk.Frame(onoff, bg=PANEL_BG)
            row.pack(fill="x", padx=12)
            tk.Label(row, text=name, bg=PANEL_BG, fg=FG, font=("Segoe UI", 9),
                     anchor="w").pack(side="left", fill="x", expand=True)
            on_var = tk.BooleanVar(value=key_id in on_chosen)
            self._f10_on_vars[key_id] = on_var
            self._make_tick(row, on_var, GREEN, command=self._f10_membership_changed).pack(
                side="right")
        tk.Frame(onoff, bg=PANEL_BG, height=6).pack()

        hotkeys = self._add_option_dropdown(frame, "Hotkeys", "hotkeys")
        self._hotkey_btns = {}
        hotkey_front = (AUTOPLAY_KEY, UPGRADES_KEY, MAP_KEY, RESEARCH_KEY)
        rows = [
            (ALL_TOGGLES_KEY, ALL_TOGGLES_NAME),
            (ALL_KEY, ALL_NAME),
            None,
            *[(kid, TOGGLE_NAMES[kid]) for kid in hotkey_front],
            *[(kid, name) for kid, name in TOGGLE_DEFS if kid not in hotkey_front],
        ]
        for item in rows:
            if item is None:
                tk.Frame(hotkeys, bg=PANEL_BG, height=6).pack()
                continue
            key_id, name = item
            row = tk.Frame(hotkeys, bg=PANEL_BG)
            row.pack(fill="x", padx=8, pady=1)
            tk.Label(row, text=name, bg=PANEL_BG, fg=FG, font=("Segoe UI", 9),
                     anchor="w").pack(side="left", fill="x", expand=True)
            tk.Button(
                row, text="\u00d7", command=lambda k=key_id: self._clear_hotkey(k),
                font=("Segoe UI", 8), bg=PANEL_BTN, fg=FG, activebackground=PANEL_BTN_ACTIVE,
                activeforeground=FG, relief="flat", bd=0, cursor="hand2", padx=4, pady=0, width=2,
            ).pack(side="right", padx=(2, 0))
            btn = tk.Button(
                row, command=lambda k=key_id: self._start_hotkey_bind(k),
                font=("Segoe UI", 8, "bold"), bg=OPTIONS_BG, fg=FG,
                activebackground=OPTIONS_BG_ACTIVE, activeforeground=FG,
                relief="flat", bd=0, cursor="hand2", padx=8, pady=1, width=10,
            )
            btn.pack(side="right")
            btn._color_role = "options"
            self._hotkey_btns[key_id] = btn
        tk.Frame(hotkeys, bg=PANEL_BG, height=6).pack()
        self._refresh_hotkey_buttons()

        buy = self._add_option_dropdown(frame, "Gameplay options", "gameplay")
        self._upgrade_every_on = tk.BooleanVar(value=self.settings["upgrade_every_on"])
        self._upgrade_every_seconds = tk.StringVar(
            value=str(self.settings["upgrade_every_seconds"]))
        buy_every_row = tk.Frame(buy, bg=PANEL_BG)
        buy_every_row.pack(fill="x", padx=12, pady=(2, 4))
        buy_every_entry = tk.Entry(
            buy_every_row, textvariable=self._upgrade_every_seconds, width=5, font=("Segoe UI", 9),
            bg=ENTRY_BG, fg=FG, insertbackground=FG, relief="flat",
            highlightthickness=1, highlightbackground=ACCENT_DIM, highlightcolor=ACCENT,
        )
        self._make_check(
            buy_every_row, "Buy upgrades every", self._upgrade_every_on,
            command=self._buy_upgrades_options_changed,
        ).pack(side="left")
        buy_every_entry.pack(side="left", padx=(6, 6))
        tk.Label(
            buy_every_row, text="seconds", bg=PANEL_BG, fg=FG, font=("Segoe UI", 9),
        ).pack(side="left")
        self._upgrade_next_milestone_on = tk.BooleanVar(
            value=bool(self.settings.get("upgrade_next_milestone_on", True)))
        self._make_check(
            buy, "Intelligent buy upgrades", self._upgrade_next_milestone_on,
            command=self._buy_upgrades_options_changed,
            info="next_milestone_upgrade",
        ).pack(fill="x", padx=12, pady=(0, 4))
        self._skill3_on = tk.BooleanVar(value=self.settings["skill3_on"])
        skill3_secs = self.settings["skill3_every_seconds"]
        skill3_shown = str(int(skill3_secs)) if skill3_secs == int(skill3_secs) else str(skill3_secs)
        self._skill3_every_seconds = tk.StringVar(value=skill3_shown)
        skill3_row = tk.Frame(buy, bg=PANEL_BG)
        skill3_row.pack(fill="x", padx=12, pady=(0, 4))
        every_entry = tk.Entry(
            skill3_row, textvariable=self._skill3_every_seconds, width=5, font=("Segoe UI", 9),
            bg=ENTRY_BG, fg=FG, insertbackground=FG, relief="flat",
            highlightthickness=1, highlightbackground=ACCENT_DIM, highlightcolor=ACCENT,
        )
        self._make_check(
            skill3_row, "Send 3 every", self._skill3_on,
            command=self._skill3_options_changed,
        ).pack(side="left")
        every_entry.pack(side="left", padx=(6, 6))
        tk.Label(skill3_row, text="seconds", bg=PANEL_BG, fg=FG, font=("Segoe UI", 9)).pack(
            side="left")
        self._skill3_entries = (every_entry,)
        self._log_skill3_clicks = tk.BooleanVar(
            value=bool(self.settings.get("log_skill3_clicks", False)))
        self._make_check(
            buy, "Log skill clicks", self._log_skill3_clicks,
            command=self._skill3_options_changed, info="log_skill_clicks",
        ).pack(fill="x", padx=12, pady=(0, 4))
        p1_secs = self.settings["icon_scan_p1_seconds"]
        p2_secs = self.settings["icon_scan_p2_seconds"]
        self._icon_scan_p1_seconds = tk.StringVar(
            value=str(int(p1_secs)) if p1_secs == int(p1_secs) else str(p1_secs))
        self._icon_scan_p2_seconds = tk.StringVar(
            value=str(int(p2_secs)) if p2_secs == int(p2_secs) else str(p2_secs))
        p1_row = tk.Frame(buy, bg=PANEL_BG)
        p1_row.pack(fill="x", padx=12, pady=(0, 4))
        tk.Label(
            p1_row, text="Search priority 1 battle-icons every",
            bg=PANEL_BG, fg=FG, font=("Segoe UI", 9),
        ).pack(side="left")
        p1_entry = tk.Entry(
            p1_row, textvariable=self._icon_scan_p1_seconds, width=5, font=("Segoe UI", 9),
            bg=ENTRY_BG, fg=FG, insertbackground=FG, relief="flat",
            highlightthickness=1, highlightbackground=ACCENT_DIM, highlightcolor=ACCENT,
        )
        p1_entry.pack(side="left", padx=(6, 6))
        tk.Label(p1_row, text="seconds", bg=PANEL_BG, fg=FG, font=("Segoe UI", 9)).pack(side="left")
        p2_row = tk.Frame(buy, bg=PANEL_BG)
        p2_row.pack(fill="x", padx=12, pady=(0, 4))
        p2_lbl = tk.Label(
            p2_row, text="Search priority 2 battle-icons every",
            bg=PANEL_BG, fg=FG, font=("Segoe UI", 9),
        )
        p2_lbl.pack(side="left")
        p2_entry = tk.Entry(
            p2_row, textvariable=self._icon_scan_p2_seconds, width=5, font=("Segoe UI", 9),
            bg=ENTRY_BG, fg=FG, insertbackground=FG, relief="flat",
            highlightthickness=1, highlightbackground=ACCENT_DIM, highlightcolor=ACCENT,
        )
        p2_entry.pack(side="left", padx=(6, 6))
        p2_secs_lbl = tk.Label(p2_row, text="seconds", bg=PANEL_BG, fg=FG, font=("Segoe UI", 9))
        p2_secs_lbl.pack(side="left")
        self._icon_scan_p2_labels = (p2_lbl, p2_secs_lbl)
        self._icon_scan_p2_entry = p2_entry
        for entry in self._skill3_entries:
            entry.bind("<FocusOut>", self._skill3_options_changed)
            entry.bind("<Return>", self._skill3_options_changed)
            entry.bind("<Escape>", lambda e: self.root.focus_set())
        buy_every_entry.bind("<FocusOut>", self._buy_upgrades_options_changed)
        buy_every_entry.bind("<Return>", self._buy_upgrades_options_changed)
        buy_every_entry.bind("<Escape>", lambda e: self.root.focus_set())
        for entry in (p1_entry, p2_entry):
            entry.bind("<FocusOut>", self._gameplay_scan_options_changed)
            entry.bind("<Return>", self._gameplay_scan_options_changed)
            entry.bind("<Escape>", lambda e: self.root.focus_set())
        prio = self._add_option_dropdown(buy, "Battle-icon priorities", "icon_priority", pady=(2, 2))
        prio_btns = tk.Frame(prio, bg=PANEL_BG)
        prio_btns.pack(fill="x", padx=12, pady=(4, 6))
        tk.Button(
            prio_btns, text="All Tier1", command=self._icon_priority_all_tier1,
            font=("Segoe UI", 9, "bold"), bg=PANEL_BTN, fg=FG,
            activebackground=PANEL_BTN_ACTIVE, activeforeground=FG,
            relief="flat", bd=0, cursor="hand2", pady=4,
        ).pack(side="left", fill="x", expand=True, padx=(0, 3))
        tk.Button(
            prio_btns, text="Balanced", command=self._icon_priority_balanced,
            font=("Segoe UI", 9, "bold"), bg=PANEL_BTN, fg=FG,
            activebackground=PANEL_BTN_ACTIVE, activeforeground=FG,
            relief="flat", bd=0, cursor="hand2", pady=4,
        ).pack(side="left", fill="x", expand=True, padx=(3, 0))
        self._icon_priority_boxes = {}
        for key_id in BATTLE_ICON_PRIORITY_KEYS:
            self._make_icon_priority_row(prio, key_id)
        self._refresh_p2_scan_enabled()
        tk.Frame(prio, bg=PANEL_BG, height=4).pack()
        tk.Frame(buy, bg=PANEL_BG, height=4).pack()

        mapping_opts = self._add_option_dropdown(frame, "Mapping", "mapping")
        self._map_accel_on = tk.BooleanVar(value=bool(self.settings.get("accelerated_mapping")))
        self._make_check(
            mapping_opts, "Accelerated mapping", self._map_accel_on,
            command=self._map_accel_changed, info="accel_mapping",
        ).pack(fill="x", padx=12, pady=(2, 2))
        self._map_mission_accel_on = tk.BooleanVar(
            value=bool(self.settings.get("accelerated_map_missions")))
        self._make_check(
            mapping_opts, "Accelerated map missions", self._map_mission_accel_on,
            command=self._map_mission_accel_changed, info="accel_map_missions",
        ).pack(fill="x", padx=12, pady=(0, 6))
        self._mission_order_boxes = {}
        self._mission_order_rows = {}
        self._mission_drag = None
        self._mission_order_flash = None
        self._map_mission_photos = []
        self._map_v10_vars = {}
        for group, title in (("long", "Long missions (top first):"),
                             ("short", "Short missions (top first):")):
            spec = MAP_MISSION_GROUPS[group]
            mission_box = tk.Frame(
                mapping_opts, bg=PANEL_BG, highlightthickness=2,
                highlightbackground=self._group_border_color(),
                highlightcolor=self._group_border_color(),
            )
            mission_box._group_border = True
            mission_box.pack(fill="x", padx=12, pady=(0, 8))
            tk.Label(
                mission_box, text=title, bg=PANEL_BG, fg=FG, font=("Segoe UI", 9),
            ).pack(anchor="w", padx=8, pady=(6, 0))
            order_box = tk.Frame(mission_box, bg=PANEL_BG)
            order_box.pack(fill="x", padx=6, pady=(0, 6))
            self._mission_order_boxes[group] = order_box
            for kind, _ in spec["types"]:
                self._map_v10_vars[kind] = tk.BooleanVar(
                    value=bool(self.settings.get(f"{spec['prefix']}{kind}", True)))
            self._refresh_mission_order_ui(group)
        robust_box = tk.Frame(
            mapping_opts, bg=PANEL_BG, highlightthickness=2,
            highlightbackground=self._group_border_color(),
            highlightcolor=self._group_border_color(),
        )
        robust_box._group_border = True
        robust_box.pack(fill="x", padx=12, pady=(0, 8))
        self._map_robust_on = tk.BooleanVar(value=bool(self.settings.get("map_robust_search", True)))
        self._make_check(
            robust_box, "Robust search", self._map_robust_on,
            command=self._map_robust_changed, info="map_robust_search",
        ).pack(fill="x", padx=8, pady=4)
        self._map_option_timer_labels = []
        for i in range(2):
            lbl = tk.Label(
                mapping_opts, text="", bg=PANEL_BG, fg=MUTED, font=("Segoe UI", 9),
                anchor="w",
            )
            lbl.pack(fill="x", padx=12, pady=(0, 4 if i == 1 else 0))
            self._map_option_timer_labels.append(lbl)
        self._show_map_timers = tk.BooleanVar(
            value=bool(self.settings.get("show_map_timers", True)))
        self._make_check(
            mapping_opts, "Show map timers", self._show_map_timers,
            command=self._show_map_timers_changed,
        ).pack(fill="x", padx=12, pady=(4, 4))
        place_row = tk.Frame(mapping_opts, bg=PANEL_BG)
        place_row.pack(fill="x", padx=12, pady=(0, 8))
        tk.Button(
            place_row, text="Map placement", command=self._show_map_placement,
            font=("Segoe UI", 9), bg=PANEL_BTN, fg=FG,
            activebackground=PANEL_BTN_ACTIVE, activeforeground=FG,
            relief="flat", bd=0, cursor="hand2", padx=8, pady=3,
        ).pack(side="left")
        self._option_info_btn(place_row, "map_placement").pack(side="right")
        fix_row = tk.Frame(mapping_opts, bg=PANEL_BG)
        fix_row.pack(fill="x", padx=12, pady=(0, 8))
        self._start_mission_y_on = tk.BooleanVar(
            value=bool(self.settings.get("start_mission_y_fix_on", False)))
        self._start_mission_y = tk.StringVar(
            value=str(self.settings.get("start_mission_y_fix", 0)))
        y_entry = tk.Entry(
            fix_row, textvariable=self._start_mission_y, width=5, font=("Segoe UI", 9),
            bg=ENTRY_BG, fg=FG, insertbackground=FG, relief="flat",
            highlightthickness=1, highlightbackground=ACCENT_DIM, highlightcolor=ACCENT,
        )
        self._option_info_btn(fix_row, "start_mission_y_fix").pack(side="right")
        self._make_check(
            fix_row, "Start Mission coordinate fixing Y", self._start_mission_y_on,
            command=self._start_mission_y_changed,
        ).pack(side="left")
        y_entry.pack(side="left", padx=(6, 0))
        y_entry.bind("<FocusOut>", self._start_mission_y_changed)
        y_entry.bind("<Return>", self._start_mission_y_changed)
        y_entry.bind("<Escape>", lambda e: self.root.focus_set())
        tk.Frame(mapping_opts, bg=PANEL_BG, height=4).pack()
        self._refresh_map_option_timers()

        self._build_guardian_options(frame)

        reset = self._add_option_dropdown(frame, "Server Reset", "server_reset")
        self._dailies_at_on = [
            tk.BooleanVar(value=self.settings.get("dailies_at1_on", False)),
            tk.BooleanVar(value=self.settings.get("dailies_at2_on", False)),
        ]
        self._dailies_at = [
            tk.StringVar(value=self.settings.get("dailies_at1") or "9:01"),
            tk.StringVar(value=self.settings.get("dailies_at2") or "23:40"),
        ]
        for i, time_var in enumerate(self._dailies_at):
            clock_row = tk.Frame(reset, bg=PANEL_BG)
            clock_row.pack(fill="x", padx=12, pady=(2 if i == 0 else 0, 2 if i == 0 else 6))
            clock_entry = tk.Entry(
                clock_row, textvariable=time_var, width=5, font=("Segoe UI", 9),
                bg=ENTRY_BG, fg=FG, insertbackground=FG, relief="flat",
                highlightthickness=1, highlightbackground=ACCENT_DIM, highlightcolor=ACCENT,
            )
            self._make_check(
                clock_row, "Check dailies", self._dailies_at_on[i],
                command=self._dailies_options_changed,
            ).pack(side="left")
            clock_entry.pack(side="left", padx=(6, 6))
            clock_entry.bind("<FocusOut>", self._dailies_options_changed)
            clock_entry.bind("<Return>", self._dailies_options_changed)
            clock_entry.bind("<Escape>", lambda e: self.root.focus_set())
        tk.Frame(reset, bg=PANEL_BG, height=4).pack()

        autoplay = self._add_option_dropdown(frame, "Automatic play options", "autoplay")
        reset_row = tk.Frame(autoplay, bg=PANEL_BG)
        reset_row.pack(fill="x", padx=12, pady=(2, 6))
        tk.Button(
            reset_row, text="Reset empower timer", command=self.reset_empower_timer,
            font=("Segoe UI", 9, "bold"), bg=PANEL_BTN, fg=FG,
            activebackground=PANEL_BTN_ACTIVE, activeforeground=FG,
            relief="flat", bd=0, cursor="hand2", padx=8, pady=3,
        ).pack(anchor="center")
        level_box = tk.Frame(
            autoplay, bg=PANEL_BG, highlightthickness=1,
            highlightbackground=ACCENT_DIM, highlightcolor=ACCENT_DIM,
        )
        level_box.pack(fill="x", padx=12, pady=(0, 6))
        self._autoplay_show_level = tk.BooleanVar(value=self.settings["autoplay_show_level"])
        self._make_check(
            level_box, "Show current level", self._autoplay_show_level,
            command=self._autoplay_options_changed, info="show_level",
        ).pack(fill="x", padx=8, pady=(6, 2))
        self._autoplay_empower_on = tk.BooleanVar(value=self.settings["autoplay_empower_on"])
        self._autoplay_empower = tk.StringVar(value=str(self.settings["autoplay_empower_mins"]))
        emp_row = tk.Frame(level_box, bg=PANEL_BG)
        emp_row.pack(fill="x", padx=8, pady=(0, 6))
        emp_entry = tk.Entry(
            emp_row, textvariable=self._autoplay_empower, width=5, font=("Segoe UI", 9),
            bg=ENTRY_BG, fg=FG, insertbackground=FG, relief="flat",
            highlightthickness=1, highlightbackground=ACCENT_DIM, highlightcolor=ACCENT,
        )
        emp_after = tk.Label(emp_row, text="mins", bg=PANEL_BG, fg=FG,
                             font=("Segoe UI", 9))
        self._option_info_btn(emp_row, "empower_after").pack(side="right")
        self._make_check(
            emp_row, "Empower after", self._autoplay_empower_on,
            command=self._autoplay_options_changed,
        ).pack(side="left")
        emp_entry.pack(side="left", padx=(6, 6))
        emp_after.pack(side="left")
        play_box = tk.Frame(
            autoplay, bg=PANEL_BG, highlightthickness=1,
            highlightbackground=ACCENT_DIM, highlightcolor=ACCENT_DIM,
        )
        play_box.pack(fill="x", padx=12, pady=(0, 6))
        self._autoplay_stop_on = tk.BooleanVar(value=self.settings["autoplay_stop_on"])
        self._autoplay_stop = tk.StringVar(value=str(self.settings["autoplay_stop_level"]))
        stop_row = tk.Frame(play_box, bg=PANEL_BG)
        stop_row.pack(fill="x", padx=8, pady=(6, 2))
        stop_entry = tk.Entry(
            stop_row, textvariable=self._autoplay_stop, width=6, font=("Segoe UI", 9),
            bg=ENTRY_BG, fg=FG, insertbackground=FG, relief="flat",
            highlightthickness=1, highlightbackground=ACCENT_DIM, highlightcolor=ACCENT,
        )
        self._option_info_btn(stop_row, "stop_at_level").pack(side="right")
        self._make_check(
            stop_row, "Stop at level", self._autoplay_stop_on,
            command=self._autoplay_stop_toggled,
        ).pack(side="left")
        stop_entry.pack(side="left", padx=(6, 0))
        self._autoplay_level_increase = tk.StringVar(
            value=str(self.settings.get("autoplay_level_increase", 1)))
        bump_row = tk.Frame(play_box, bg=PANEL_BG)
        bump_row.pack(fill="x", padx=(20, 8), pady=(0, 4))
        self._option_info_btn(bump_row, "level_increase").pack(side="right")
        tk.Label(
            bump_row, text="Level increase after empower", bg=PANEL_BG, fg=FG,
            font=("Segoe UI", 9),
        ).pack(side="left")
        bump_entry = tk.Entry(
            bump_row, textvariable=self._autoplay_level_increase, width=5, font=("Segoe UI", 9),
            bg=ENTRY_BG, fg=FG, insertbackground=FG, relief="flat",
            highlightthickness=1, highlightbackground=ACCENT_DIM, highlightcolor=ACCENT,
        )
        bump_entry.pack(side="left", padx=(6, 0))
        sep = tk.Frame(play_box, bg=ACCENT_DIM, height=2)
        sep.pack(fill="x", padx=8, pady=(4, 4))
        sep.pack_propagate(False)
        self._autoplay_stuck_on = tk.BooleanVar(value=self.settings["autoplay_stuck_on"])
        self._autoplay_stuck_level = tk.StringVar(value=str(self.settings["autoplay_stuck_level"]))
        self._autoplay_stuck_back = tk.StringVar(value=str(self.settings["autoplay_stuck_back"]))
        stuck_row = tk.Frame(play_box, bg=PANEL_BG)
        stuck_row.pack(fill="x", padx=8, pady=(2, 2))
        stuck_level_lbl = tk.Label(
            stuck_row, textvariable=self._autoplay_stuck_level, width=6, font=("Segoe UI", 9),
            bg=ENTRY_BG, fg=MUTED, anchor="w", padx=4,
        )
        stuck_back_entry = tk.Entry(
            stuck_row, textvariable=self._autoplay_stuck_back, width=4, font=("Segoe UI", 9),
            bg=ENTRY_BG, fg=FG, insertbackground=FG, relief="flat",
            highlightthickness=1, highlightbackground=ACCENT_DIM, highlightcolor=ACCENT,
        )
        self._option_info_btn(stuck_row, "stop_when_stuck").pack(side="right")
        self._make_check(
            stuck_row, "Stop when stuck", self._autoplay_stuck_on,
            command=self._autoplay_stuck_toggled,
        ).pack(side="left")
        stuck_level_lbl.pack(side="left", padx=(6, 0))
        tk.Label(stuck_row, text="Back", bg=PANEL_BG, fg=FG, font=("Segoe UI", 9)).pack(
            side="left", padx=(8, 0))
        stuck_back_entry.pack(side="left", padx=(6, 0))
        self._autoplay_stuck_push = tk.StringVar(
            value=str(self.settings.get("autoplay_stuck_push", 3)))
        push_row = tk.Frame(play_box, bg=PANEL_BG)
        push_row.pack(fill="x", padx=(20, 8), pady=(0, 6))
        self._option_info_btn(push_row, "push_attempts").pack(side="right")
        tk.Label(
            push_row, text="Push attempts", bg=PANEL_BG, fg=FG, font=("Segoe UI", 9),
        ).pack(side="left")
        push_entry = tk.Entry(
            push_row, textvariable=self._autoplay_stuck_push, width=4, font=("Segoe UI", 9),
            bg=ENTRY_BG, fg=FG, insertbackground=FG, relief="flat",
            highlightthickness=1, highlightbackground=ACCENT_DIM, highlightcolor=ACCENT,
        )
        push_entry.pack(side="left", padx=(6, 4))
        tk.Label(
            push_row, text="/ 15s", bg=PANEL_BG, fg=FG, font=("Segoe UI", 9),
        ).pack(side="left")
        self._autoplay_push_more_on = tk.BooleanVar(
            value=self.settings.get("autoplay_push_more_on", False))
        self._autoplay_push_more = tk.StringVar(
            value=str(self.settings.get("autoplay_push_more_mins", 0)))
        more_row = tk.Frame(play_box, bg=PANEL_BG)
        more_row.pack(fill="x", padx=(20, 8), pady=(0, 6))
        more_entry = tk.Entry(
            more_row, textvariable=self._autoplay_push_more, width=4, font=("Segoe UI", 9),
            bg=ENTRY_BG, fg=FG, insertbackground=FG, relief="flat",
            highlightthickness=1, highlightbackground=ACCENT_DIM, highlightcolor=ACCENT,
        )
        self._option_info_btn(more_row, "push_more_after").pack(side="right")
        self._make_check(
            more_row, "Push more after", self._autoplay_push_more_on,
            command=self._autoplay_options_changed,
        ).pack(side="left")
        more_entry.pack(side="left", padx=(6, 6))
        tk.Label(
            more_row, text="minutes", bg=PANEL_BG, fg=FG, font=("Segoe UI", 9),
        ).pack(side="left")
        self._autoplay_entries = (
            emp_entry, stop_entry, bump_entry, stuck_back_entry, push_entry, more_entry,
        )
        for entry in self._autoplay_entries:
            entry.bind("<FocusOut>", self._autoplay_options_changed)
            entry.bind("<Return>", self._autoplay_options_changed)
            entry.bind("<Escape>", lambda e: self.root.focus_set())

        misc = self._add_option_dropdown(frame, "Miscellaneous", "misc")
        self._misc_panel = misc
        self._use_vectoring = tk.BooleanVar(value=bool(self.settings.get("use_vectoring")))
        self._make_check(
            misc, "Use vectoring", self._use_vectoring,
            command=self._gameplay_scan_options_changed, info="use_vectoring",
        ).pack(fill="x", padx=12, pady=(2, 4))
        self._idle_pause_on = tk.BooleanVar(value=self.settings["idle_pause_on"])
        idle_secs = self.settings["idle_pause_seconds"]
        idle_shown = str(int(idle_secs)) if idle_secs == int(idle_secs) else str(idle_secs)
        self._idle_pause_seconds = tk.StringVar(value=idle_shown)
        idle_row = tk.Frame(misc, bg=PANEL_BG)
        idle_row.pack(fill="x", padx=12, pady=(2, 4))
        idle_entry = tk.Entry(
            idle_row, textvariable=self._idle_pause_seconds, width=5, font=("Segoe UI", 9),
            bg=ENTRY_BG, fg=FG, insertbackground=FG, relief="flat",
            highlightthickness=1, highlightbackground=ACCENT_DIM, highlightcolor=ACCENT,
        )
        self._option_info_btn(idle_row, "idle_pause").pack(side="right")
        self._make_check(
            idle_row, "Pause after mouse or keyboard", self._idle_pause_on,
            command=self._idle_pause_options_changed,
        ).pack(side="left")
        idle_entry.pack(side="left", padx=(6, 6))
        tk.Label(
            idle_row, text="seconds", bg=PANEL_BG, fg=FG, font=("Segoe UI", 9),
        ).pack(side="left")
        idle_entry.bind("<FocusOut>", self._idle_pause_options_changed)
        idle_entry.bind("<Return>", self._idle_pause_options_changed)
        idle_entry.bind("<Escape>", lambda e: self.root.focus_set())
        self._adjust_game_window_on = tk.BooleanVar(
            value=bool(self.settings.get("adjust_game_window", False)))
        adjust_row = tk.Frame(misc, bg=PANEL_BG)
        adjust_row.pack(fill="x", padx=12, pady=(0, 4))
        self._option_info_btn(adjust_row, "adjust_window").pack(side="right")
        self._make_check(
            adjust_row, "Adjust game window", self._adjust_game_window_on,
            command=self._adjust_game_window_changed,
        ).pack(side="left")
        self._auto_resize_on = tk.BooleanVar(
            value=bool(self.settings.get("auto_resize", True)))
        resize_row = tk.Frame(misc, bg=PANEL_BG)
        resize_row.pack(fill="x", padx=12, pady=(0, 4))
        self._option_info_btn(resize_row, "auto_resize").pack(side="right")
        self._make_check(
            resize_row, "Auto resize", self._auto_resize_on,
            command=self._auto_resize_changed,
        ).pack(side="left")
        self._failsafe_stuck_on = tk.BooleanVar(value=self.settings["failsafe_stuck_on"])
        self._failsafe_stuck_mins = tk.StringVar(
            value=str(self.settings.get("failsafe_stuck_mins", 5)))
        fail_row = tk.Frame(misc, bg=PANEL_BG)
        fail_row.pack(fill="x", padx=12, pady=(0, 4))
        fail_entry = tk.Entry(
            fail_row, textvariable=self._failsafe_stuck_mins, width=5, font=("Segoe UI", 9),
            bg=ENTRY_BG, fg=FG, insertbackground=FG, relief="flat",
            highlightthickness=1, highlightbackground=ACCENT_DIM, highlightcolor=ACCENT,
        )
        self._option_info_btn(fail_row, "failsafe_stuck").pack(side="right")
        self._make_check(
            fail_row, "Failsafe + Stuck timer", self._failsafe_stuck_on,
            command=self._failsafe_options_changed,
        ).pack(side="left")
        fail_entry.pack(side="left", padx=(6, 6))
        tk.Label(
            fail_row, text="minutes", bg=PANEL_BG, fg=FG, font=("Segoe UI", 9),
        ).pack(side="left")
        fail_entry.bind("<FocusOut>", self._failsafe_options_changed)
        fail_entry.bind("<Return>", self._failsafe_options_changed)
        fail_entry.bind("<Escape>", lambda e: self.root.focus_set())
        self._park_cursor_on = tk.BooleanVar(value=self.settings["park_cursor_on"])
        self._park_cursor_mins = tk.StringVar(
            value=str(self.settings.get("park_cursor_mins", 5)))
        park_row = tk.Frame(misc, bg=PANEL_BG)
        park_row.pack(fill="x", padx=12, pady=(0, 4))
        park_entry = tk.Entry(
            park_row, textvariable=self._park_cursor_mins, width=5, font=("Segoe UI", 9),
            bg=ENTRY_BG, fg=FG, insertbackground=FG, relief="flat",
            highlightthickness=1, highlightbackground=ACCENT_DIM, highlightcolor=ACCENT,
        )
        self._option_info_btn(park_row, "park_cursor").pack(side="right")
        self._make_check(
            park_row, "Move mouse to safe location", self._park_cursor_on,
            command=self._park_cursor_options_changed,
        ).pack(side="left")
        park_entry.pack(side="left", padx=(6, 6))
        tk.Label(
            park_row, text="minutes", bg=PANEL_BG, fg=FG, font=("Segoe UI", 9),
        ).pack(side="left")
        park_entry.bind("<FocusOut>", self._park_cursor_options_changed)
        park_entry.bind("<Return>", self._park_cursor_options_changed)
        park_entry.bind("<Escape>", lambda e: self.root.focus_set())
        self._startup_check_on = tk.BooleanVar(value=self.settings.get("startup_check_on", False))
        start_row = tk.Frame(misc, bg=PANEL_BG)
        start_row.pack(fill="x", padx=12, pady=(0, 2))
        self._option_info_btn(start_row, "startup_check").pack(side="right")
        self._make_check(
            start_row, "Startup check", self._startup_check_on,
            command=self._startup_check_changed,
        ).pack(side="left")
        self._startup_esc_on = tk.BooleanVar(value=self.settings.get("startup_esc_on", False))
        self._startup_esc_times = tk.StringVar(
            value=str(self.settings.get("startup_esc_times", 2)))
        esc_row = tk.Frame(misc, bg=PANEL_BG)
        esc_row.pack(fill="x", padx=12, pady=(0, 4))
        esc_entry = tk.Entry(
            esc_row, textvariable=self._startup_esc_times, width=4, font=("Segoe UI", 9),
            bg=ENTRY_BG, fg=FG, insertbackground=FG, relief="flat",
            highlightthickness=1, highlightbackground=ACCENT_DIM, highlightcolor=ACCENT,
        )
        self._option_info_btn(esc_row, "startup_esc").pack(side="right")
        self._make_check(
            esc_row, "Send ESC", self._startup_esc_on,
            command=self._startup_check_changed,
        ).pack(side="left")
        esc_entry.pack(side="left", padx=(6, 6))
        tk.Label(
            esc_row, text="times before startup", bg=PANEL_BG, fg=FG, font=("Segoe UI", 9),
        ).pack(side="left")
        esc_entry.bind("<FocusOut>", self._startup_check_changed)
        esc_entry.bind("<Return>", self._startup_check_changed)
        esc_entry.bind("<Escape>", lambda e: self.root.focus_set())
        self._startup_help_clicks_on = tk.BooleanVar(
            value=bool(self.settings.get("startup_help_clicks_on", False)))
        clicks_row = tk.Frame(misc, bg=PANEL_BG)
        clicks_row.pack(fill="x", padx=12, pady=(0, 4))
        self._option_info_btn(clicks_row, "startup_help_clicks").pack(side="right")
        self._make_check(
            clicks_row, "Startup help clicks", self._startup_help_clicks_on,
            command=self._startup_check_changed,
        ).pack(side="left")
        self._misc_master_row = tk.Frame(misc, bg=PANEL_BG)
        self._misc_master_row.pack(fill="x", padx=12, pady=(8, 6))
        self._misc_options_on = tk.BooleanVar(
            value=bool(self.settings.get("misc_options_on", True)))
        title_row = tk.Frame(self._misc_master_row, bg=PANEL_BG)
        title_row.pack(fill="x")
        self._option_info_btn(title_row, "misc_options").pack(side="right")
        self._make_on_off_switch(
            title_row, self._misc_options_on,
            command=self._misc_options_toggled,
        ).pack(side="right", padx=(8, 6))
        master_lbl = tk.Label(
            title_row, text="Miscellaneous options on/off",
            bg=PANEL_BG, fg=FG, font=("Segoe UI", 9), anchor="w", cursor="hand2",
        )
        master_lbl.pack(side="left")
        master_lbl.bind("<Button-1>", self._flip_misc_master)
        tk.Frame(misc, bg=DIVIDER, height=1).pack(fill="x", padx=12, pady=(2, 8))
        self._idle_start_on = tk.BooleanVar(
            value=bool(self.settings.get("idle_start_on", False)))
        self._idle_start_mins = tk.StringVar(
            value=str(self.settings.get("idle_start_mins", 5)))
        self._idle_start_row = tk.Frame(misc, bg=PANEL_BG)
        self._idle_start_row.pack(fill="x", padx=12, pady=(0, 8))
        idle_start_entry = tk.Entry(
            self._idle_start_row, textvariable=self._idle_start_mins, width=4,
            font=("Segoe UI", 9), bg=ENTRY_BG, fg=FG, insertbackground=FG, relief="flat",
            highlightthickness=1, highlightbackground=ACCENT_DIM, highlightcolor=ACCENT,
        )
        self._option_info_btn(self._idle_start_row, "idle_start").pack(side="right")
        self._make_check(
            self._idle_start_row, "Start the program if", self._idle_start_on,
            command=self._idle_start_options_changed,
        ).pack(side="left")
        idle_start_entry.pack(side="left", padx=(6, 6))
        tk.Label(
            self._idle_start_row, text="minutes idle",
            bg=PANEL_BG, fg=FG, font=("Segoe UI", 9),
        ).pack(side="left")
        idle_start_entry.bind("<FocusOut>", self._idle_start_options_changed)
        idle_start_entry.bind("<Return>", self._idle_start_options_changed)
        idle_start_entry.bind("<Escape>", lambda e: self.root.focus_set())
        self._slider_on = tk.BooleanVar(value=bool(self.settings.get("slider_on", False)))
        self._slider_row = tk.Frame(misc, bg=PANEL_BG)
        self._slider_row.pack(fill="x", padx=12, pady=(0, 4))
        self._option_info_btn(self._slider_row, "slider").pack(side="right")
        self._make_check(
            self._slider_row, "Scrollbar", self._slider_on,
            command=self._slider_changed,
        ).pack(side="left")
        self._show_debug_buttons = tk.BooleanVar(
            value=bool(self.settings.get("show_debug_buttons", False)))
        self._show_debug_buttons_row = tk.Frame(misc, bg=PANEL_BG)
        self._show_debug_buttons_row.pack(fill="x", padx=12, pady=(0, 4))
        self._option_info_btn(self._show_debug_buttons_row, "show_debug_buttons").pack(side="right")
        self._make_check(
            self._show_debug_buttons_row, "Show debug buttons", self._show_debug_buttons,
            command=self._show_debug_buttons_changed,
        ).pack(side="left")
        self._simplified_view = tk.BooleanVar(
            value=bool(self.settings.get("simplified_view", False)))
        self._simplified_view_row = tk.Frame(misc, bg=PANEL_BG)
        self._simplified_view_row.pack(fill="x", padx=12, pady=(0, 4))
        self._option_info_btn(self._simplified_view_row, "simplified_view").pack(side="right")
        self._make_check(
            self._simplified_view_row, "Simplified view", self._simplified_view,
            command=self._simplified_view_changed,
        ).pack(side="left")
        self._disable_intro = tk.BooleanVar(value=bool(self.settings.get("disable_intro")))
        self._disable_intro_row = self._make_check(
            misc, "Disable intro", self._disable_intro,
            command=self._disable_intro_changed, info="disable_intro",
        )
        self._disable_intro_row.pack(fill="x", padx=12, pady=(0, 8))
        self._paint_misc_enabled()

        support = self._add_option_dropdown(frame, "Support", "support")
        note = tk.Label(
            support,
            text="If you find this program helpful, consider supporting the creator.",
            bg=PANEL_BG, fg=FG, font=("Segoe UI", 9),
            anchor="w", justify="left", wraplength=248,
        )
        note.pack(fill="x", padx=12, pady=(4, 4))

        def _fit_support_wrap(event, lbl=note):
            width = max(160, int(event.width) - 24)
            if int(lbl.cget("wraplength")) != width:
                lbl.configure(wraplength=width)

        support.bind("<Configure>", _fit_support_wrap)
        link_row = tk.Frame(support, bg=PANEL_BG)
        link_row.pack(fill="x", padx=12, pady=(0, 8))
        self._support_copy_btn = tk.Button(
            link_row, text="Copy link", command=self._copy_support_link,
            font=("Segoe UI", 8), bg=PANEL_BTN, fg=FG,
            activebackground=PANEL_BTN_ACTIVE, activeforeground=FG,
            relief="flat", bd=0, cursor="hand2", padx=6, pady=1,
        )
        self._support_copy_btn._rainbow_fg = True
        self._support_copy_btn.pack(side="right")
        self.root.after(30, self._spin_support_copy_color)
        tk.Label(
            link_row, text=SUPPORT_URL.removeprefix("https://"),
            bg=PANEL_BG, fg=MUTED, font=("Segoe UI", 8), anchor="w",
        ).pack(side="left", fill="x", expand=True)
        tk.Frame(frame, bg=PANEL_BG, height=6).pack()

    def _copy_support_link(self):
        self.root.clipboard_clear()
        self.root.clipboard_append(SUPPORT_URL)
        self.root.update()
        btn = self._support_copy_btn
        btn.configure(text="Copied")
        after_id = getattr(self, "_support_copy_after", None)
        if after_id is not None:
            self.root.after_cancel(after_id)

        def restore():
            self._support_copy_after = None
            try:
                btn.configure(text="Copy link")
            except tk.TclError:
                return

        self._support_copy_after = self.root.after(1200, restore)

    def _spin_support_copy_color(self, hue=0.0):
        btn = getattr(self, "_support_copy_btn", None)
        if btn is None:
            return
        red, green, blue = colorsys.hsv_to_rgb(hue % 1.0, 1.0, 1.0)
        color = f"#{int(red * 255):02x}{int(green * 255):02x}{int(blue * 255):02x}"
        try:
            btn.configure(fg=color, activeforeground=color)
        except tk.TclError:
            return
        self.root.after(30, self._spin_support_copy_color, (hue + 0.012) % 1.0)

    def toggle_app_options(self):
        if self.app_options_frame.winfo_ismapped():
            self._cancel_hotkey_bind()
            self.app_options_frame.pack_forget()
            self.app_options_btn.configure(text="\u2699  Options  \u25b8")
        else:
            self.app_options_frame.pack(fill="x", padx=10, pady=(0, 4), after=self.app_options_btn)
            self.app_options_btn.configure(text="\u2699  Options  \u25be")
            self.root.after_idle(self._blur_option_entries)
        self.root.after_idle(self._fit_window)

    def _add_option_dropdown(self, parent, title, key, pady=(6, 2)):
        btn = tk.Button(
            parent, text=f"{title}  \u25b8",
            command=lambda k=key: self._toggle_option_dropdown(k),
            font=("Segoe UI", 9, "bold"), bg=PANEL_BTN, fg=FG,
            activebackground=PANEL_BTN_ACTIVE, activeforeground=FG,
            relief="flat", bd=0, cursor="hand2", pady=3, padx=8, anchor="w",
        )
        btn.pack(fill="x", padx=8, pady=pady)
        inner = tk.Frame(parent, bg=PANEL_BG)
        self._option_dropdowns[key] = (btn, inner, title)
        return inner

    def _option_dropdown_inside(self, key, ancestor_key):
        """True when this dropdown sits inside another dropdown's panel."""
        panel = self._option_dropdowns[ancestor_key][1]
        widget = self._option_dropdowns[key][0]
        while widget is not None:
            if widget == panel:
                return True
            widget = getattr(widget, "master", None)
        return False

    def _close_option_dropdown(self, key):
        btn, inner, title = self._option_dropdowns[key]
        if not inner.winfo_ismapped():
            return
        if key == "hotkeys":
            self._cancel_hotkey_bind()
        inner.pack_forget()
        btn.configure(text=f"{title}  \u25b8")

    def _toggle_option_dropdown(self, key):
        btn, inner, title = self._option_dropdowns[key]
        if inner.winfo_ismapped():
            self._close_option_dropdown(key)
        else:
            for other in self._option_dropdowns:
                if other == key or self._option_dropdown_inside(key, other):
                    continue
                self._close_option_dropdown(other)
            inner.pack(fill="x", padx=4, pady=(0, 4), after=btn)
            btn.configure(text=f"{title}  \u25be")
        self.root.after_idle(self._fit_window)

    def _blur_option_entries(self):
        self.app_options_btn.focus_set()

    def _clear_entry_focus(self, event):
        if isinstance(event.widget, tk.Entry):
            return
        focused = self.root.focus_get()
        if isinstance(focused, tk.Entry):
            self.root.focus_set()

    def _make_tick(self, parent, variable, fg, command=None):
        role = "green" if self._color_hex(fg) == self._color_hex(GREEN) else "accent"
        box = tk.Label(
            parent, width=4, font=("Segoe UI", 11, "bold"),
            bg=ENTRY_BG, fg=self._tick_fg(role), cursor="hand2",
        )
        box._tick_role = role

        def paint(*_):
            box.configure(text="\u2713" if variable.get() else "")

        def flip(_event=None):
            variable.set(not bool(variable.get()))
            if command:
                command()
            return "break"

        box.bind("<Button-1>", flip)
        variable.trace_add("write", paint)
        paint()
        return box

    def _tick_fg(self, role):
        if ACTIVE_PALETTE.get("bland"):
            return STATUS_ON
        return GREEN if role == "green" else ACCENT

    def _make_check(self, parent, text, variable, command=None, fg=None, info=None,
                    image=None):
        """Clickable row with a coloured ✓ instead of the native white tick."""
        if fg is None:
            fg = ACCENT
        row = tk.Frame(parent, bg=PANEL_BG)
        box = self._make_tick(row, variable, fg, command)
        box.pack(side="left", padx=(0, 6))
        box.configure(width=2)
        lbl = tk.Label(
            row, text=text, bg=PANEL_BG, fg=FG, font=("Segoe UI", 9),
            anchor="w", cursor="hand2",
        )
        lbl.pack(side="left")
        lbl.bind("<Button-1>", lambda e: box.event_generate("<Button-1>"))
        if image is not None:
            pic = tk.Label(row, image=image, bg=PANEL_BG, bd=0, cursor="hand2")
            pic.pack(side="left", padx=(6, 0))
            pic.bind("<Button-1>", lambda e: box.event_generate("<Button-1>"))
        if info:
            self._option_info_btn(row, info).pack(side="right", padx=(8, 0))
        return row

    def _make_on_off_switch(self, parent, variable, command=None):
        """Pill slider. A red track means off, a green track means on."""
        canvas = self._make_pill(parent, 78, 26)

        def paint(*_):
            canvas._pill_on = bool(variable.get())
            self._paint_pill(canvas)

        def flip(_event=None):
            variable.set(not bool(variable.get()))
            if command:
                command()
            return "break"

        canvas.bind("<Button-1>", flip)
        variable.trace_add("write", paint)
        paint()
        return canvas

    def _make_pill(self, parent, width, height):
        canvas = tk.Canvas(
            parent, width=width, height=height, bg=PANEL_BG,
            highlightthickness=0, bd=0, cursor="hand2",
        )
        canvas._pill_w = width
        canvas._pill_h = height
        canvas._pill_on = False
        self._pills.append(canvas)
        return canvas

    def _paint_pill(self, canvas):
        canvas.delete("all")
        on = bool(getattr(canvas, "_pill_on", False))
        width = int(canvas._pill_w)
        height = int(canvas._pill_h)
        knob_pad = 2 if width < 70 else 3
        fill = self._switch_fill(on)
        canvas.create_oval(0, 0, height, height, fill=fill, outline=fill)
        canvas.create_oval(width - height, 0, width, height, fill=fill, outline=fill)
        canvas.create_rectangle(
            height // 2, 0, width - height // 2, height, fill=fill, outline=fill,
        )
        knob = height - knob_pad * 2
        font_size = 7 if width < 70 else 8
        if on:
            canvas.create_text(
                13 if width < 70 else 18, height // 2, text="ON",
                fill=self._switch_text(True), font=("Segoe UI", font_size, "bold"),
            )
            kx = width - knob - knob_pad
        else:
            canvas.create_text(
                width - (16 if width < 70 else 22), height // 2, text="OFF",
                fill=self._switch_text(False), font=("Segoe UI", font_size, "bold"),
            )
            kx = knob_pad
        canvas.create_oval(
            kx, knob_pad, kx + knob, knob_pad + knob,
            fill=KNOB, outline=KNOB_RING,
        )
        try:
            canvas.configure(bg=canvas.master.cget("bg"))
        except tk.TclError:
            pass

    def _draw_pill_at(self, canvas, x, y, width, height, on):
        """Draw a pill onto an existing canvas. x, y is the top-left corner."""
        fill = self._switch_fill(on)
        canvas.create_oval(x, y, x + height, y + height, fill=fill, outline=fill)
        canvas.create_oval(
            x + width - height, y, x + width, y + height, fill=fill, outline=fill,
        )
        canvas.create_rectangle(
            x + height // 2, y, x + width - height // 2, y + height,
            fill=fill, outline=fill,
        )
        knob_pad = 2
        knob = height - knob_pad * 2
        if on:
            canvas.create_text(
                x + 13, y + height // 2, text="ON",
                fill=self._switch_text(True), font=("Segoe UI", 7, "bold"),
            )
            kx = x + width - knob - knob_pad
        else:
            canvas.create_text(
                x + width - 16, y + height // 2, text="OFF",
                fill=self._switch_text(False), font=("Segoe UI", 7, "bold"),
            )
            kx = x + knob_pad
        canvas.create_oval(
            kx, y + knob_pad, kx + knob, y + knob_pad + knob,
            fill=KNOB, outline=KNOB_RING,
        )

    def _switch_fill(self, on):
        return GREEN if on else RED

    def _switch_text(self, on):
        return "#ffffff"

    def _clarity_on(self):
        return True

    def _group_border_color(self):
        return PANEL_BTN_ACTIVE if ACTIVE_PALETTE.get("bland") else GREEN

    def _place_switch(self, canvas, show, on, before=None):
        """Pin the switch to the right. It does not take space from the centred title."""
        canvas._pill_on = bool(on)
        if show:
            self._unpack(canvas)
            canvas.place(relx=1.0, rely=0.5, anchor="e", x=-8)
            tk.Misc.lift(canvas)
            self._paint_pill(canvas)
        else:
            try:
                canvas.place_forget()
            except tk.TclError:
                pass
            self._unpack(canvas)

    def _place_mark(self, mark, show, color, before=None):
        if show:
            try:
                mark.configure(fg=color, bg=mark.master.cget("bg"))
            except tk.TclError:
                return
            if not self._widget_packed(mark):
                kw = {"side": "left", "padx": (0, 6), "pady": 6}
                if before is not None:
                    kw["before"] = before
                mark.pack(**kw)
        else:
            self._unpack(mark)

    def _paint_state_widgets(self, widgets, bg, fg):
        for widget in widgets:
            if widget is None:
                continue
            kind = widget.winfo_class()
            try:
                if kind == "Label":
                    widget.configure(
                        bg=bg,
                        fg=MUTED if getattr(widget, "_muted_line", False) else fg,
                    )
                elif kind == "Button":
                    widget.configure(
                        bg=bg, fg=fg, activebackground=bg, activeforeground=fg,
                    )
                elif kind in ("Frame", "Canvas"):
                    widget.configure(bg=bg)
            except tk.TclError:
                continue

    def _paint_state_row(self, row, on, role, labels, extras=()):
        """Classic fills the row. Improved UI clarity keeps it neutral and shows a switch or mark."""
        clarity = self._clarity_on()
        if clarity:
            bg, fg = PANEL_BTN, FG
        elif role == "gold":
            bg, fg = (PLAY_ON if on else PLAY_OFF), BTN_FG
        elif role == "action_off":
            bg, fg = RED, BTN_FG
        elif role == "action_on":
            bg, fg = GREEN, BTN_FG
        else:
            bg, fg = (GREEN if on else RED), BTN_FG
        widgets = [row, *labels, *extras]
        head = getattr(row, "_clarity_head", None)
        cluster = getattr(row, "_clarity_cluster", None)
        if head is not None:
            widgets.append(head)
        if cluster is not None:
            widgets.append(cluster)
        self._paint_state_widgets(widgets, bg, fg)
        line = getattr(row, "_status_line", None)
        if line is not None:
            self._tint_status(line, fg)
        switch = getattr(row, "_clarity_switch", None)
        if switch is not None:
            before = getattr(row, "_switch_before", None)
            if before is None:
                before = getattr(row, "_clarity_center", None)
            if before is None and labels:
                before = labels[0]
            self._place_switch(switch, clarity, on, before=before)
        mark = getattr(row, "_clarity_mark", None)
        if mark is not None:
            color = MARK_ON if role == "action_on" else MARK_OFF
            before = labels[0] if labels else None
            self._place_mark(mark, clarity, color, before=before)

    def _bind_row_click(self, widgets, command):
        for widget in widgets:
            widget.bind("<Button-1>", lambda _e, cmd=command: cmd())

    def _make_status_line(self, parent, font):
        line = tk.Frame(parent, bg=PANEL_BTN)
        opts = dict(font=font, bg=PANEL_BTN, fg=FG, bd=0, padx=0, pady=0, highlightthickness=0)
        prefix = tk.Label(line, **opts)
        state = tk.Label(line, **opts)
        suffix = tk.Label(line, **opts)
        prefix.pack(side="left")
        suffix.pack(side="left")
        line._prefix = prefix
        line._state = state
        line._suffix = suffix
        line._on = False
        return line

    def _set_status_line(self, line, prefix, on, suffix="", show_state=False):
        line._on = bool(on)
        line._prefix.configure(text=prefix)
        if show_state:
            line._state.configure(text="ON" if on else "OFF")
            if not self._widget_packed(line._state):
                line._state.pack(side="left", after=line._prefix)
        else:
            line._state.configure(text="")
            self._unpack(line._state)
        line._suffix.configure(text=suffix)
        self._tint_status(line, FG if self._clarity_on() else BTN_FG)

    def _tint_status(self, line, base_fg):
        color = STATUS_ON if self._clarity_on() and line._on else base_fg
        try:
            line._prefix.configure(fg=base_fg)
            line._suffix.configure(fg=base_fg)
            line._state.configure(fg=color)
        except tk.TclError:
            return

    def _set_extra_lines(self, row, lines, font=None):
        labels = getattr(row, "_extra_labels", None)
        if labels is None:
            labels = []
            row._extra_labels = labels
        center = row._clarity_center
        while len(labels) < len(lines):
            lbl = tk.Label(
                center, font=EXTRA_LINE_FONT, bg=PANEL_BTN, fg=MUTED,
                justify="left", anchor="w",
            )
            lbl._muted_line = True
            labels.append(lbl)
            row._clarity_labels.append(lbl)
        for index, lbl in enumerate(labels):
            if index < len(lines) and lines[index]:
                lbl.configure(text=lines[index], font=EXTRA_LINE_FONT, fg=MUTED)
                if not self._widget_packed(lbl):
                    lbl.pack(anchor="w")
            else:
                self._unpack(lbl)

    def _make_state_row(self, parent, command, font, padx, pady, switch=True, center_text=False):
        row = tk.Frame(parent, bg=PANEL_BTN, cursor="hand2")
        row.pack(fill="x", padx=padx, pady=pady)
        if switch:
            pill = self._make_pill(row, 54, 22)
            pill.bind("<Button-1>", lambda _e, cmd=command: cmd() or "break")
        else:
            pill = None
        center = tk.Frame(row, bg=PANEL_BTN, cursor="hand2")
        center.pack(
            side="left", fill="both", expand=True,
            padx=ROW_TEXT_PAD if switch else (12, 12),
        )
        line = self._make_status_line(center, font)
        line.pack(anchor="center" if center_text else "w", pady=6)
        row._clarity_switch = pill
        row._clarity_center = center
        row._status_line = line
        row._clarity_labels = [center, line, line._prefix, line._state, line._suffix]
        row._clarity_mark = None
        row._extra_labels = []
        row._state_row = True
        self._bind_row_click((row, center, line, line._prefix, line._state, line._suffix), command)
        return row

    def _make_action_row(self, parent, command, pack_side, pack_padx):
        row = tk.Frame(parent, bg=PANEL_BTN, cursor="hand2")
        row.pack(side=pack_side, fill="x", expand=True, padx=pack_padx)
        cluster = tk.Frame(row, bg=PANEL_BTN, cursor="hand2")
        cluster.pack()
        mark = tk.Label(
            cluster, text="\u25cf", font=("Segoe UI", 10), bg=PANEL_BTN, fg=MARK_ON,
            cursor="hand2",
        )
        label = tk.Label(
            cluster, font=("Segoe UI", 11, "bold"), bg=PANEL_BTN, fg=FG,
            cursor="hand2", pady=6,
        )
        label.pack(side="left")
        row._clarity_switch = None
        row._clarity_mark = mark
        row._clarity_labels = [label]
        row._clarity_cluster = cluster
        row._state_row = True
        self._bind_row_click((row, cluster, label, mark), command)
        return row

    def _load_title_logo(self):
        """Mouse logo for the title bar. Info buttons keep their own i mark."""
        self._title_logo_image = None
        path = HERE / "icon.png"
        if not path.exists():
            path = HERE / "icon_512.png"
        try:
            with Image.open(path) as im:
                mark = im.convert("RGBA").resize((22, 22), Image.LANCZOS)
            self._title_logo_image = ImageTk.PhotoImage(mark, master=self.root)
        except OSError:
            self._title_logo_image = None
        logo = getattr(self, "_title_logo", None)
        if logo is not None and self._title_logo_image is not None:
            try:
                logo.configure(image=self._title_logo_image, bg=BG)
            except tk.TclError:
                pass

    def _load_info_icon(self):
        """Circle with a centred i for the option info buttons."""
        self._info_icon = None
        self._info_icon_muted = None
        try:
            im = render_round_i(20, INFO_FILL, INFO_RING)
            self._info_icon = ImageTk.PhotoImage(im, master=self.root)
        except Exception:
            self._info_icon = None
        try:
            grey = str(DISABLED_FG).lstrip("#")
            rgb = tuple(int(grey[i:i + 2], 16) for i in (0, 2, 4))
            muted = render_round_i(20, rgb, rgb)
            self._info_icon_muted = ImageTk.PhotoImage(muted, master=self.root)
        except Exception:
            self._info_icon_muted = None
    def _option_info_btn(self, parent, key):
        kw = {
            "command": lambda k=key: self._show_option_info(k),
            "relief": "flat",
            "bd": 0,
            "highlightthickness": 0,
            "cursor": "hand2",
            "bg": PANEL_BG,
            "activebackground": PANEL_BG,
            "padx": 1,
            "pady": 0,
        }
        if self._info_icon is not None:
            kw["image"] = self._info_icon
        else:
            kw["text"] = "i"
            kw["fg"] = ACCENT
            kw["activeforeground"] = ACCENT
            kw["font"] = ("Segoe UI", 9, "bold")
            kw["width"] = 2
        btn = tk.Button(parent, **kw)
        self._info_buttons.append(btn)
        return btn

    def _close_option_popups(self):
        for win in list(self._option_popups):
            try:
                win.destroy()
            except tk.TclError:
                pass
        self._option_popups.clear()

    def _popup_contains_point(self, win, x_root, y_root):
        try:
            px, py = win.winfo_rootx(), win.winfo_rooty()
            return (px <= x_root < px + win.winfo_width()
                    and py <= y_root < py + win.winfo_height())
        except tk.TclError:
            return False

    def _on_option_popup_click(self, event):
        premade = getattr(self, "_premade_popup", None)
        if premade is not None:
            inside = self._popup_contains_point(premade, event.x_root, event.y_root)
            btn = getattr(self, "_premade_btn", None)
            if btn is not None and self._popup_contains_point(btn, event.x_root, event.y_root):
                inside = True
            if not inside:
                self._close_premade_menu()
        menu = getattr(self, "_long_pin_menu", None)
        if menu is not None and time.monotonic() >= self._popup_ignore_until:
            inside = False
            for widget in (menu.get("frame"), menu.get("gear")):
                if widget is not None and self._popup_contains_point(
                        widget, event.x_root, event.y_root):
                    inside = True
                    break
            if not inside:
                self._close_long_pin_menu()
        if not self._option_popups:
            return
        if time.monotonic() < self._popup_ignore_until:
            return
        for win in self._option_popups:
            if self._popup_contains_point(win, event.x_root, event.y_root):
                return
        self._close_option_popups()

    def _popup_window(self, title):
        self._close_option_popups()
        self._popup_ignore_until = time.monotonic() + 0.3
        win = tk.Toplevel(self.root)
        win.title(title)
        win.configure(bg=PANEL_BG)
        win.resizable(False, False)
        try:
            win.attributes("-topmost", True)
        except tk.TclError:
            pass
        try:
            rx, ry = self.root.winfo_rootx(), self.root.winfo_rooty()
            win.geometry(f"+{rx + self.root.winfo_width() + 8}+{ry}")
        except tk.TclError:
            pass
        body = tk.Frame(win, bg=PANEL_BG)
        body.pack(fill="both", expand=True)
        self._option_popups.append(win)

        def _close(_event=None):
            if win in self._option_popups:
                self._option_popups.remove(win)
            try:
                win.destroy()
            except tk.TclError:
                pass

        def _focus_left(_event=None):
            self.root.after(80, self._close_popup_if_unfocused, win)

        win.protocol("WM_DELETE_WINDOW", _close)
        win.bind("<Escape>", _close)
        win.bind("<FocusOut>", _focus_left)
        try:
            win.focus_force()
        except tk.TclError:
            pass
        return win, body, _close

    def _close_popup_if_unfocused(self, win):
        if win not in self._option_popups:
            return
        try:
            if not win.winfo_exists():
                return
            focused = win.focus_get()
            widget = focused
            while widget is not None:
                if widget == win:
                    return
                widget = getattr(widget, "master", None)
        except tk.TclError:
            return
        self._close_option_popups()

    def _show_option_info(self, key):
        title, text = OPTION_HELP.get(key, (key, "No help text for this option."))
        try:
            win, body, _close = self._popup_window(title)
            tk.Label(
                body, text=text, bg=PANEL_BG, fg=FG, font=("Segoe UI", 9),
                wraplength=320, justify="left",
            ).pack(fill="both", expand=True, padx=12, pady=12)
        except Exception as exc:
            self.write_log(f"Help: {exc}")

    def _show_map_placement(self):
        try:
            win, body, _close = self._popup_window("Map placement")
            tk.Label(
                body,
                text="Adjust the map manually to approximately this position.",
                bg=PANEL_BG, fg=FG, font=("Segoe UI", 9), wraplength=500, justify="left",
            ).pack(fill="x", padx=12, pady=(12, 6))
            path = HERE / "templates" / "map_placement.jpg"
            src = Image.open(path)
            resample = getattr(getattr(Image, "Resampling", Image), "LANCZOS", Image.NEAREST)
            photo = ImageTk.PhotoImage(
                src.resize((max(1, src.width // 2), max(1, src.height // 2)), resample),
                master=win,
            )
            self._help_photos.append(photo)
            win._photo = photo
            tk.Label(body, image=photo, bg=PANEL_BG, bd=0).pack(padx=12, pady=(0, 12))
        except Exception as exc:
            self.write_log(f"Map placement: {exc}")

    def _skill3_options_changed(self, _event=None):
        self.settings["skill3_on"] = bool(self._skill3_on.get())
        try:
            seconds = min(999, max(0.1, float(
                str(self._skill3_every_seconds.get()).strip().replace(",", ".") or 15)))
        except ValueError:
            seconds = 15
        seconds = round(seconds, 1)
        self.settings["skill3_every_seconds"] = seconds
        self.settings.pop("skill3_every_on", None)
        self.settings.pop("skill3_every_30_on", None)
        self.settings.pop("skill3_with_buy", None)
        shown = str(int(seconds)) if seconds == int(seconds) else str(seconds)
        self._skill3_every_seconds.set(shown)
        self.settings["log_skill3_clicks"] = bool(self._log_skill3_clicks.get())
        self.worker.skill3_on = self.settings["skill3_on"]
        self.worker.skill3_every_seconds = seconds
        self.worker.log_skill3_clicks = self.settings["log_skill3_clicks"]
        self.worker._next_skill3_click = 0.0
        save_settings(self.settings)

    def _buy_upgrades_options_changed(self, _event=None):
        self.settings["upgrade_every_on"] = bool(self._upgrade_every_on.get())
        self.settings["upgrade_next_milestone_on"] = bool(self._upgrade_next_milestone_on.get())
        try:
            seconds = min(999, max(0.1, float(
                str(self._upgrade_every_seconds.get()).strip().replace(",", ".")
                or UPGRADE_IDLE_SECONDS)))
        except ValueError:
            seconds = UPGRADE_IDLE_SECONDS
        seconds = round(seconds, 1)
        self.settings["upgrade_every_seconds"] = seconds
        shown = str(int(seconds)) if seconds == int(seconds) else str(seconds)
        self._upgrade_every_seconds.set(shown)
        self.worker.upgrade_every_on = self.settings["upgrade_every_on"]
        self.worker.upgrade_every_seconds = seconds
        self.worker.upgrade_next_milestone_on = self.settings["upgrade_next_milestone_on"]
        if self.worker.upgrade_next_milestone_on:
            self.worker._milestone_checked_open = False
        self.worker._next_upgrade_check = 0.0
        save_settings(self.settings)

    def _shown_seconds(self, seconds):
        return str(int(seconds)) if seconds == int(seconds) else str(seconds)

    def _gameplay_scan_options_changed(self, _event=None):
        for key, var, default in (
                ("icon_scan_p1_seconds", self._icon_scan_p1_seconds, ICON_SCAN_P1_SECONDS),
                ("icon_scan_p2_seconds", self._icon_scan_p2_seconds, ICON_SCAN_P2_SECONDS)):
            try:
                seconds = min(999, max(0.1, float(
                    str(var.get()).strip().replace(",", ".") or default)))
            except ValueError:
                seconds = default
            seconds = round(seconds, 1)
            self.settings[key] = seconds
            var.set(self._shown_seconds(seconds))
        self.settings["use_vectoring"] = bool(self._use_vectoring.get())
        self.worker.icon_scan_p1_seconds = self.settings["icon_scan_p1_seconds"]
        self.worker.icon_scan_p2_seconds = self.settings["icon_scan_p2_seconds"]
        self._apply_misc_runtime()
        self.worker._request_icon_scan()
        save_settings(self.settings)

    def _make_icon_priority_row(self, parent, key_id):
        kind = BATTLE_ICON_KIND_BY_KEY[key_id]
        row = tk.Frame(parent, bg=PANEL_BG)
        row.pack(fill="x", padx=12, pady=(0, 2))

        def make_box(group):
            box = tk.Label(
                row, width=2, font=("Segoe UI", 11, "bold"),
                bg=ENTRY_BG, fg=self._tick_fg("accent"), cursor="hand2",
            )
            box._tick_role = "accent"

            def flip(_event=None, g=group):
                self._pick_icon_priority(kind, g)
                return "break"

            box.bind("<Button-1>", flip)
            num = tk.Label(
                row, text=str(group), bg=PANEL_BG, fg=FG, font=("Segoe UI", 9),
                cursor="hand2",
            )
            num.pack(side="left", padx=(0, 2))
            num.bind("<Button-1>", flip)
            box.pack(side="left", padx=(0, 8))
            return box

        box1 = make_box(1)
        box2 = make_box(2)
        self._icon_priority_boxes[kind] = (box1, box2)
        tk.Label(
            row, text=TOGGLE_NAMES[key_id], bg=PANEL_BG, fg=FG, font=("Segoe UI", 9),
            anchor="w",
        ).pack(side="left")
        self._refresh_icon_priority_ticks(kind)

    def _refresh_icon_priority_ticks(self, kind=None):
        kinds = [kind] if kind else list(self._icon_priority_boxes)
        for item in kinds:
            boxes = self._icon_priority_boxes.get(item)
            if not boxes:
                continue
            group = int(self.settings["icon_priority"].get(item, 1) or 1)
            group = 2 if group == 2 else 1
            boxes[0].configure(text="\u2713" if group == 1 else "")
            boxes[1].configure(text="\u2713" if group == 2 else "")

    def _pick_icon_priority(self, kind, group):
        group = 2 if group == 2 else 1
        current = int(self.settings["icon_priority"].get(kind, 1) or 1)
        if current == group:
            return
        self.settings["icon_priority"][kind] = group
        self.worker.icon_priority = _normalize_icon_priority(self.settings["icon_priority"])
        self._refresh_icon_priority_ticks(kind)
        self._refresh_p2_scan_enabled()
        self.worker._request_icon_scan()
        save_settings(self.settings)

    def _apply_icon_priorities(self, mapping):
        self.settings["icon_priority"] = _normalize_icon_priority(mapping)
        self.worker.icon_priority = dict(self.settings["icon_priority"])
        self._refresh_icon_priority_ticks()
        self._refresh_p2_scan_enabled()
        self.worker._request_icon_scan()
        save_settings(self.settings)

    def _icon_priority_all_tier1(self):
        self._apply_icon_priorities({kind: 1 for kind in BATTLE_ICON_KIND_BY_KEY.values()})

    def _icon_priority_balanced(self):
        self._apply_icon_priorities({
            kind: (2 if kind in ICON_PRIORITY_BALANCED_TIER2 else 1)
            for kind in BATTLE_ICON_KIND_BY_KEY.values()
        })

    def _any_priority2(self):
        pri = self.settings.get("icon_priority") or {}
        return any(int(pri.get(kind, 1) or 1) == 2
                   for kind in BATTLE_ICON_KIND_BY_KEY.values())

    def _refresh_p2_scan_enabled(self):
        on = self._any_priority2()
        fg = FG if on else MUTED
        for lbl in getattr(self, "_icon_scan_p2_labels", ()):
            lbl.configure(fg=fg)
        entry = getattr(self, "_icon_scan_p2_entry", None)
        if entry is None:
            return
        if on:
            entry.configure(state="normal", fg=FG)
        else:
            entry.configure(state="disabled", fg=MUTED, disabledforeground=MUTED)

    def _misc_linked_to_program(self):
        """Slider on means Miscellaneous follows the program ON and OFF buttons."""
        return bool(self.settings.get("misc_options_on", True))

    def _misc_feature_on(self, key, default=False):
        """Slider off keeps every ticked option in use.

        Slider on pauses them while the program is OFF, and ON brings them back.
        Disable intro still follows its tick, because the intro plays at launch.
        """
        if key != "disable_intro" and self._misc_linked_to_program() and not getattr(self, "_program_on", False):
            return False
        return bool(self.settings.get(key, default))

    def _apply_misc_runtime(self):
        """Copy Miscellaneous options onto the worker.

        Slider on and the program OFF button pauses them. Slider off leaves them in use.
        """
        self.worker.use_vectoring = self._misc_feature_on("use_vectoring")
        notify.set_use_vectoring(self.worker.use_vectoring)
        self.worker.idle_pause_on = self._misc_feature_on("idle_pause_on", True)
        self.worker.idle_pause_seconds = float(self.settings.get("idle_pause_seconds") or 5)
        self.worker.adjust_game_window = self._misc_feature_on("adjust_game_window")
        self.worker.auto_resize = self._misc_feature_on("auto_resize", True)
        self.worker.park_cursor_on = self._misc_feature_on("park_cursor_on", True)
        self.worker.park_cursor_mins = int(self.settings.get("park_cursor_mins") or 5)
        self.worker.startup_check_on = self._misc_feature_on("startup_check_on")
        self.worker.startup_esc_on = self._misc_feature_on("startup_esc_on")
        self.worker.startup_esc_times = int(self.settings.get("startup_esc_times") or 2)
        self.worker.startup_help_clicks_on = self._misc_feature_on("startup_help_clicks_on")
        self.worker.failsafe_stuck_mins = int(self.settings.get("failsafe_stuck_mins") or 5)
        want_fail = self._misc_feature_on("failsafe_stuck_on")
        if want_fail:
            if not self.worker.failsafe_on.is_set():
                self.worker.failsafe_on.set()
                self.worker._note_action()
        elif self.worker.failsafe_on.is_set():
            self.worker.failsafe_on.clear()
            self.worker._failsafe_retry = False

    def _flip_misc_master(self, _event=None):
        self._misc_options_on.set(not bool(self._misc_options_on.get()))
        self._misc_options_toggled()
        return "break"

    def _misc_options_toggled(self):
        self.settings["misc_options_on"] = bool(self._misc_options_on.get())
        self._apply_misc_runtime()
        self._paint_misc_enabled()
        save_settings(self.settings)

    def _paint_misc_enabled(self):
        linked = bool(self._misc_options_on.get()) if hasattr(self, "_misc_options_on") else True
        active = (not linked) or bool(getattr(self, "_program_on", False))
        label_fg = FG if active else DISABLED_FG
        tick_fg = self._tick_fg("accent") if active else DISABLED_FG
        entry_fg = FG if active else DISABLED_ENTRY
        panel = getattr(self, "_misc_panel", None)
        if panel is None:
            return
        master = getattr(self, "_misc_master_row", None)
        for child in panel.winfo_children():
            if child is master:
                break
            self._paint_misc_tree(child, label_fg, tick_fg, entry_fg, active)

    def _paint_misc_tree(self, widget, label_fg, tick_fg, entry_fg, active):
        kind = widget.winfo_class()
        if kind == "Frame":
            for child in widget.winfo_children():
                self._paint_misc_tree(child, label_fg, tick_fg, entry_fg, active)
            return
        if kind == "Label":
            text = widget.cget("text")
            widget.configure(fg=tick_fg if text in ("", "\u2713") else label_fg)
        elif kind == "Entry":
            border = ACCENT_DIM if active else DISABLED_FG
            focus = ACCENT if active else DISABLED_FG
            widget.configure(
                fg=entry_fg, insertbackground=entry_fg,
                highlightbackground=border, highlightcolor=focus,
            )
        elif kind == "Button":
            icon = self._info_icon if active else getattr(self, "_info_icon_muted", None)
            try:
                if icon is not None and widget.cget("image"):
                    widget.configure(image=icon)
                else:
                    color = ACCENT if active else label_fg
                    widget.configure(fg=color, activeforeground=color)
            except tk.TclError:
                return

    def _tick_idle_start(self):
        try:
            self._maybe_start_on_idle()
            self.root.after(1000, self._tick_idle_start)
        except tk.TclError:
            return

    def _maybe_start_on_idle(self):
        """ON runs after the mouse and keyboard stay unused for the chosen minutes.

        The miscellaneous switch does not gate this. One idle stretch starts once.
        """
        if not self.settings.get("idle_start_on"):
            return
        if getattr(self, "_program_on", False):
            return
        try:
            mins = max(1, int(self.settings.get("idle_start_mins") or 5))
        except (TypeError, ValueError):
            mins = 5
        if capture.user_idle_seconds() < mins * 60:
            self._idle_start_armed = True
            return
        if not getattr(self, "_idle_start_armed", True):
            return
        self._idle_start_armed = False
        self.write_log(f"Idle {mins} min, starting the program")
        self.turn_selected_on()

    def _idle_start_options_changed(self, _event=None):
        on = bool(self._idle_start_on.get())
        try:
            mins = min(9999, max(1, int(str(self._idle_start_mins.get()).strip() or 5)))
        except ValueError:
            mins = 5
        self.settings["idle_start_on"] = on
        self.settings["idle_start_mins"] = mins
        self._idle_start_mins.set(str(mins))
        self._idle_start_armed = True
        save_settings(self.settings)

    def _idle_pause_options_changed(self, _event=None):
        self.settings["idle_pause_on"] = bool(self._idle_pause_on.get())
        try:
            seconds = min(999, max(0.1, float(
                str(self._idle_pause_seconds.get()).strip().replace(",", ".") or 5)))
        except ValueError:
            seconds = 5
        seconds = round(seconds, 1)
        self.settings["idle_pause_seconds"] = seconds
        shown = str(int(seconds)) if seconds == int(seconds) else str(seconds)
        self._idle_pause_seconds.set(shown)
        self._apply_misc_runtime()
        save_settings(self.settings)

    def _adjust_game_window_changed(self):
        self.settings["adjust_game_window"] = bool(self._adjust_game_window_on.get())
        self._apply_misc_runtime()
        save_settings(self.settings)

    def _auto_resize_changed(self):
        self.settings["auto_resize"] = bool(self._auto_resize_on.get())
        self._apply_misc_runtime()
        save_settings(self.settings)

    def _autoplay_stop_toggled(self):
        if self._autoplay_stop_on.get() and self._autoplay_stuck_on.get():
            self._autoplay_stuck_on.set(False)
        self._autoplay_options_changed()

    def _autoplay_stuck_toggled(self):
        if self._autoplay_stuck_on.get() and self._autoplay_stop_on.get():
            self._autoplay_stop_on.set(False)
        self._autoplay_options_changed()

    def _autoplay_options_changed(self, _event=None):
        self.settings["autoplay_show_level"] = bool(self._autoplay_show_level.get())
        self.settings["autoplay_empower_on"] = bool(self._autoplay_empower_on.get())
        self.settings["autoplay_stop_on"] = bool(self._autoplay_stop_on.get())
        self.settings["autoplay_stuck_on"] = bool(self._autoplay_stuck_on.get())
        self.settings["autoplay_push_more_on"] = bool(self._autoplay_push_more_on.get())

        def parse(var, lo, hi):
            try:
                return min(hi, max(lo, int(str(var.get()).strip() or 0)))
            except ValueError:
                return 0

        self.settings["autoplay_empower_mins"] = parse(self._autoplay_empower, 0, 9999)
        self.settings["autoplay_stop_level"] = parse(self._autoplay_stop, 0, 99999)
        self.settings["autoplay_stuck_back"] = parse(self._autoplay_stuck_back, 0, 99)
        try:
            push = min(99, max(1, int(str(self._autoplay_stuck_push.get()).strip() or 3)))
        except ValueError:
            push = 3
        self.settings["autoplay_stuck_push"] = push
        self._autoplay_stuck_push.set(str(push))
        self.settings["autoplay_push_more_mins"] = parse(self._autoplay_push_more, 0, 9999)
        self._autoplay_push_more.set(str(self.settings["autoplay_push_more_mins"]))
        self.settings["autoplay_level_increase"] = parse(self._autoplay_level_increase, 0, 9999)
        self.worker.autoplay_stop_on = self.settings["autoplay_stop_on"]
        self.worker.autoplay_stop_level = self.settings["autoplay_stop_level"]
        self.worker.autoplay_stuck_on = self.settings["autoplay_stuck_on"]
        self.worker.autoplay_stuck_back = self.settings["autoplay_stuck_back"]
        self.worker.autoplay_stuck_push = push
        self.worker.autoplay_push_more_on = self.settings["autoplay_push_more_on"]
        self.worker.autoplay_push_more_mins = self.settings["autoplay_push_more_mins"]
        self.worker.autoplay_empower_on = self.settings["autoplay_empower_on"]
        self.worker.autoplay_empower_mins = self.settings["autoplay_empower_mins"]
        self.worker.autoplay_level_increase = self.settings["autoplay_level_increase"]
        if not self.settings["autoplay_push_more_on"] or not self.settings["autoplay_stuck_on"]:
            if self.worker._push_more_until is not None:
                self.worker._unlock_level_scan()
                self.worker._arm_stuck_first_check()
        if self.worker.autoplay_stuck_on:
            self.worker._level_locked = False
        if self.worker._empower_until is None:
            self.empower_label = None
        save_settings(self.settings)
        if AUTOPLAY_KEY in getattr(self, "toggles", {}):
            self._refresh_toggle(AUTOPLAY_KEY)

    def _failsafe_options_changed(self, _event=None):
        on = bool(self._failsafe_stuck_on.get())
        try:
            mins = min(9999, max(1, int(str(self._failsafe_stuck_mins.get()).strip() or 5)))
        except ValueError:
            mins = 5
        self.settings["failsafe_stuck_on"] = on
        self.settings["failsafe_stuck_mins"] = mins
        self._failsafe_stuck_mins.set(str(mins))
        self._apply_misc_runtime()
        save_settings(self.settings)

    def _park_cursor_options_changed(self, _event=None):
        on = bool(self._park_cursor_on.get())
        try:
            mins = min(9999, max(1, int(str(self._park_cursor_mins.get()).strip() or 5)))
        except ValueError:
            mins = 5
        self.settings["park_cursor_on"] = on
        self.settings["park_cursor_mins"] = mins
        self._park_cursor_mins.set(str(mins))
        self._apply_misc_runtime()
        save_settings(self.settings)

    def _disable_intro_changed(self, _event=None):
        self.settings["disable_intro"] = bool(self._disable_intro.get())
        save_settings(self.settings)

    def _startup_check_changed(self, _event=None):
        self.settings["startup_check_on"] = bool(self._startup_check_on.get())
        self.settings["startup_esc_on"] = bool(self._startup_esc_on.get())
        self.settings["startup_help_clicks_on"] = bool(self._startup_help_clicks_on.get())
        try:
            times = min(20, max(1, int(str(self._startup_esc_times.get()).strip() or 2)))
        except ValueError:
            times = 2
        self.settings["startup_esc_times"] = times
        self._startup_esc_times.set(str(times))
        self._apply_misc_runtime()
        save_settings(self.settings)

    def _slider_changed(self, _event=None):
        self.settings["slider_on"] = bool(self._slider_on.get())
        bar = getattr(self, "_vbar", None)
        if bar is not None:
            bar.set_user_enabled(self.settings["slider_on"])
        if getattr(self, "_scroll", None) is not None:
            self._sync_scrollregion()
        self.root.after_idle(self._fit_window)
        save_settings(self.settings)

    def _apply_topmost(self):
        try:
            self.root.attributes("-topmost", bool(self.settings.get("always_on_top", True)))
        except tk.TclError:
            return

    def _show_debug_buttons_changed(self, _event=None):
        self.settings["show_debug_buttons"] = bool(self._show_debug_buttons.get())
        self._apply_show_debug_buttons()
        save_settings(self.settings)

    def _simplified_view_changed(self, _event=None):
        self.settings["simplified_view"] = bool(self._simplified_view.get())
        self._apply_simplified_view()
        save_settings(self.settings)

    def _color_hex(self, value, widget=None):
        if not value:
            return ""
        probe = widget if widget is not None else getattr(self, "root", None)
        text = str(value).strip().lower()
        if probe is None:
            return text
        try:
            red, green, blue = probe.winfo_rgb(text)
        except tk.TclError:
            return text
        return f"#{red // 256:02x}{green // 256:02x}{blue // 256:02x}"

    def _palette_hits(self, old, value):
        hits = []
        for key, color in old.items():
            if key == "bland" or not isinstance(color, str):
                continue
            if color == value:
                hits.append(key)
        return hits

    def _swap_color(self, widget, option, value, old, new):
        if getattr(widget, "_rainbow_fg", False) and option in ("fg", "activeforeground"):
            return None
        kind = widget.winfo_class()
        role = getattr(widget, "_color_role", None)
        if role == "options":
            if option == "bg":
                return new.get("OPTIONS_BG")
            if option == "activebackground":
                return new.get("OPTIONS_BG_ACTIVE")
            if option in ("fg", "activeforeground"):
                return new.get("FG")
        hits = self._palette_hits(old, value)
        if not hits:
            return None
        bland = bool(new.get("bland"))
        if option in ("fg", "activeforeground", "disabledforeground"):
            if getattr(widget, "_tick_role", None):
                return None
            if kind == "Text":
                return new.get("LOG_FG")
            if widget is getattr(self, "_title_label", None):
                return new.get("ACCENT")
            if "DISABLED_TICK" in hits:
                return new.get("DISABLED_TICK")
            if "DISABLED_ENTRY" in hits:
                return new.get("DISABLED_ENTRY")
            if "DISABLED_FG" in hits:
                return new.get("DISABLED_FG")
            if "MUTED" in hits and "FG" not in hits:
                return new.get("MUTED")
            if "GREEN" in hits and "ACCENT" not in hits:
                return new.get("ACCENT") if bland else new.get("GREEN")
            if "ACCENT" in hits and "FG" not in hits and "BTN_FG" not in hits:
                return new.get("ACCENT")
            if "FG" in hits or "BTN_FG" in hits:
                return new.get("FG")
            return None
        if option in ("bg", "activebackground"):
            if widget is self.root:
                return new.get("WINDOW_EDGE")
            if kind == "Text":
                return new.get("LOG_BG")
            if kind == "Entry" or getattr(widget, "_tick_role", None):
                return new.get("ENTRY_BG")
            if widget in (getattr(self, "_vbar", None), getattr(self, "log_bar", None)):
                return new.get("SCROLL_BG")
            if kind == "Frame":
                try:
                    height = int(widget.cget("height") or 0)
                except (tk.TclError, ValueError):
                    height = 0
                if 0 < height <= 2 and value == old.get("ACCENT") and old.get("ACCENT") != old.get("DIVIDER"):
                    return new.get("ACCENT")
                if 0 < height <= 2 and "DIVIDER" in hits:
                    return new.get("DIVIDER")
            if any(key in hits for key in ("GREEN", "RED", "PLAY_ON", "PLAY_OFF")) and bland:
                return new.get("PANEL_BTN")
            if len(hits) == 1:
                return new.get(hits[0])
            if "PANEL_BG" in hits:
                return new.get("PANEL_BG")
            if "BG" in hits:
                return new.get("BG")
            if "PANEL_BTN" in hits or "OPTIONS_BG" in hits:
                return new.get("PANEL_BTN")
            return new.get(hits[0])
        if option in ("highlightbackground", "highlightcolor"):
            if getattr(widget, "_group_border", False):
                return None
            if "ACCENT" in hits and option == "highlightcolor":
                return new.get("ACCENT")
            if "ACCENT_DIM" in hits or "ACCENT" in hits:
                return new.get("ACCENT_DIM" if "ACCENT_DIM" in hits else "ACCENT")
            return None
        if option == "insertbackground":
            if kind == "Text":
                return new.get("LOG_FG")
            return new.get("FG")
        return None

    def _recolor_tree(self, widget, old, new):
        options = (
            "bg", "fg", "activebackground", "activeforeground",
            "insertbackground", "highlightbackground", "highlightcolor",
            "disabledforeground",
        )
        for option in options:
            try:
                current = widget.cget(option)
            except tk.TclError:
                continue
            mapped = self._swap_color(widget, option, self._color_hex(current, widget), old, new)
            if mapped and self._color_hex(mapped, widget) != self._color_hex(current, widget):
                try:
                    widget.configure(**{option: mapped})
                except tk.TclError:
                    pass
        for child in widget.winfo_children():
            self._recolor_tree(child, old, new)

    def _recolor_roles(self, widget):
        if getattr(widget, "_tick_role", None):
            try:
                widget.configure(fg=self._tick_fg(widget._tick_role))
            except tk.TclError:
                pass
        if getattr(widget, "_group_border", False):
            color = self._group_border_color()
            try:
                widget.configure(highlightbackground=color, highlightcolor=color)
            except tk.TclError:
                pass
        for child in widget.winfo_children():
            self._recolor_roles(child)

    def _retint_info_buttons(self):
        icon = getattr(self, "_info_icon", None)
        for btn in list(getattr(self, "_info_buttons", [])):
            try:
                if icon is not None:
                    btn.configure(image=icon, bg=PANEL_BG, activebackground=PANEL_BG)
                else:
                    btn.configure(fg=ACCENT, activeforeground=ACCENT)
            except tk.TclError:
                continue

    def _apply_clarity(self):
        old = dict(ACTIVE_PALETTE)
        apply_palette(self._clarity_on())
        self._recolor_tree(self.root, old, ACTIVE_PALETTE)
        self._recolor_roles(self.root)
        self._load_info_icon()
        self._retint_info_buttons()
        self._set_icon()
        title = getattr(self, "_title_label", None)
        if title is not None:
            try:
                title.configure(bg=BG, fg=ACCENT)
            except tk.TclError:
                pass
        log = getattr(self, "log", None)
        if log is not None:
            try:
                log.configure(bg=LOG_BG, fg=LOG_FG, insertbackground=LOG_FG)
            except tk.TclError:
                pass
        try:
            self.root.configure(bg=WINDOW_EDGE)
        except tk.TclError:
            pass
        self._draw_close_btn(False)
        self._draw_min_btn(False)
        self._draw_pin_btn(False)
        for canvas in list(getattr(self, "_pills", [])):
            try:
                if canvas.winfo_exists():
                    self._paint_pill(canvas)
            except tk.TclError:
                continue
        for bar in (getattr(self, "_vbar", None), getattr(self, "log_bar", None)):
            if bar is None:
                continue
            try:
                bar.configure(bg=SCROLL_BG)
                bar._draw()
            except tk.TclError:
                continue
        for key_id in list(getattr(self, "toggles", {})):
            self._refresh_toggle(key_id)
        self._refresh_all_button()
        if hasattr(self, "advanced_btn"):
            self._refresh_advanced_button()
        if hasattr(self, "debug_btn"):
            self._refresh_debug_button()
        self._paint_battle_icons_folder()
        self._paint_dailies_folder()
        self._paint_misc_enabled()
        intro = getattr(self, "_intro", None)
        if intro is not None:
            try:
                intro.configure(bg=BG)
            except tk.TclError:
                pass
        self._round_size = None
        self._apply_round_corners()

    def _apply_stop_level(self, value):
        try:
            value = min(99999, max(0, int(value)))
        except (TypeError, ValueError):
            return
        self.settings["autoplay_stop_level"] = value
        self.worker.autoplay_stop_level = value
        if getattr(self, "_autoplay_stop", None) is not None:
            self._autoplay_stop.set(str(value))
        save_settings(self.settings)
        if AUTOPLAY_KEY in getattr(self, "toggles", {}):
            self._refresh_toggle(AUTOPLAY_KEY)

    def _apply_stuck_level(self, value):
        try:
            value = min(99999, max(0, int(value)))
        except (TypeError, ValueError):
            return
        self.settings["autoplay_stuck_level"] = value
        self.worker.autoplay_stuck_level = value
        if getattr(self, "_autoplay_stuck_level", None) is not None:
            self._autoplay_stuck_level.set(str(value))
        save_settings(self.settings)
        if AUTOPLAY_KEY in getattr(self, "toggles", {}):
            self._refresh_toggle(AUTOPLAY_KEY)

    def _pack_pad_height(self, info):
        raw = info.get("pady", 0)
        if isinstance(raw, (tuple, list)):
            nums = [int(float(v)) for v in raw]
        else:
            parts = str(raw).replace(",", " ").split()
            nums = [int(float(p)) for p in parts if p]
        if not nums:
            extra = 0
        elif len(nums) == 1:
            extra = nums[0] * 2
        else:
            extra = nums[0] + nums[1]
        ipady = info.get("ipady", 0)
        try:
            extra += int(float(str(ipady).split()[0] if ipady else 0)) * 2
        except (TypeError, ValueError):
            pass
        return extra

    def _fit_window(self):
        root = self.root
        try:
            root.update_idletasks()
        except tk.TclError:
            return
        body = getattr(self, "body", None)
        need = 0
        slaves = body.pack_slaves() if body is not None else root.pack_slaves()
        for child in slaves:
            try:
                child.update_idletasks()
                info = child.pack_info()
            except tk.TclError:
                continue
            need += child.winfo_reqheight() + self._pack_pad_height(info)
        need += CORNER_RADIUS + 8
        height = min(WINDOW_MAX_HEIGHT, max(280, need) + TITLE_BAR_H + BORDER * 2)
        geom = root.geometry()
        idx = next((i for i, ch in enumerate(geom) if ch in "+-" and i > 0), None)
        pos = geom[idx:] if idx is not None else ""
        root.geometry(f"{WINDOW_WIDTH}x{height}{pos}")
        if getattr(self, "_scroll", None) is not None:
            self._sync_scrollregion()
        self._apply_round_corners()

    def _f10_on_members(self):
        return [key_id for key_id in self.settings["f10_on_toggles"] if key_id in self.toggles]

    def _f10_membership_changed(self):
        self.settings["f10_on_toggles"] = [
            key_id for key_id, _ in TOGGLE_DEFS if self._f10_on_vars[key_id].get()]
        self.settings["f10_toggles"] = self.settings["f10_on_toggles"]
        save_settings(self.settings)
        self._refresh_all_button()

    def _hotkey_name(self, key_id):
        return self.settings["hotkeys"].get(str(key_id))

    def _refresh_hotkey_buttons(self):
        for key_id, btn in self._hotkey_btns.items():
            if self._bind_target == key_id:
                btn.configure(text="Press key…")
            else:
                btn.configure(text=self._hotkey_name(key_id) or "none")

    def _start_hotkey_bind(self, key_id):
        self._cancel_hotkey_bind()
        self._bind_target = key_id
        self._stop_hotkeys()
        self._refresh_hotkey_buttons()
        self._listen_hotkey_keys(True)
        self.root.focus_force()

    def _listen_hotkey_keys(self, on):
        self.root.unbind_all("<KeyPress>")
        self.root.unbind_all("<Escape>")
        if not on:
            return
        self.root.bind_all("<KeyPress>", self._on_hotkey_press)
        self.root.bind_all("<Escape>", self._on_hotkey_press)

    def _cancel_hotkey_bind(self):
        if self._bind_target is None:
            return
        self._bind_target = None
        self._listen_hotkey_keys(False)
        self._refresh_hotkey_buttons()
        self._restart_hotkeys()

    def _on_hotkey_press(self, event):
        if self._bind_target is None:
            return
        if event.keysym == "Escape":
            self._cancel_hotkey_bind()
            return "break"
        name, vk = _hotkey_from_event(event)
        if not vk:
            return "break"
        self._assign_hotkey(self._bind_target, name)
        return "break"

    def _assign_hotkey(self, key_id, name):
        hotkeys = self.settings["hotkeys"]
        for other, bound in list(hotkeys.items()):
            if bound == name and other != str(key_id):
                hotkeys[other] = None
        hotkeys[str(key_id)] = name
        save_settings(self.settings)
        self._bind_target = None
        self._listen_hotkey_keys(False)
        self._refresh_hotkey_buttons()
        self._refresh_all_toggles()
        self._restart_hotkeys()
        self.write_log(f"Hotkey {name}: {HOTKEY_LABELS.get(key_id, name)}")

    def _clear_hotkey(self, key_id):
        self._cancel_hotkey_bind()
        self.settings["hotkeys"][str(key_id)] = None
        save_settings(self.settings)
        self._refresh_hotkey_buttons()
        self._refresh_all_toggles()
        self._restart_hotkeys()

    def _refresh_all_toggles(self):
        for key_id in self.toggles:
            self._refresh_toggle(key_id)
        self._refresh_all_button()

    def _stop_hotkeys(self):
        old = self.hotkey
        self.hotkey = None
        if old is not None:
            old.stop()
            old.join(timeout=1.5)

    def _restart_hotkeys(self):
        self._stop_hotkeys()
        keys = {}
        for key_id in HOTKEY_IDS:
            name = self._hotkey_name(key_id)
            vk = _hotkey_vk(name) if name else None
            if vk:
                keys[key_id] = (vk, name)
        self.hotkey = HotkeyThread(
            keys=keys,
            on_press=lambda kid: self.events.put(("toggle", kid)),
            on_error=lambda text: self.events.put(("log", text)),
        )
        self.hotkey.start()

    def _make_toggle_button(self, key_id, command=None, parent=None, padx=10, pady=3):
        cmd = command if command is not None else (lambda k=key_id: self.toggle(k))
        return self._make_state_row(
            parent or self.body, cmd, ("Segoe UI", 11, "bold"), padx, pady,
        )

    def _make_timer_toggle(self, key_id, parent):
        """Map or Research button: title, then two optional timer lines."""
        wrap = tk.Frame(parent, bg=PANEL_BTN, cursor="hand2")
        wrap.pack(fill="x", padx=10, pady=3)
        head = tk.Frame(wrap, bg=PANEL_BTN, cursor="hand2")
        head.pack(fill="x")
        switch = self._make_pill(wrap, 54, 22)
        switch.bind("<Button-1>", lambda _e, k=key_id: self.toggle(k) or "break")
        center = tk.Frame(head, bg=PANEL_BTN, cursor="hand2")
        center.pack(side="left", fill="both", expand=True, padx=ROW_TEXT_PAD)
        font = ("Segoe UI", 11, "bold")
        title = self._make_status_line(center, font)
        title.pack(anchor="w", pady=4)
        clock = tk.Label(
            center, font=EXTRA_LINE_FONT, fg=MUTED, bg=PANEL_BTN, cursor="hand2",
            anchor="w", justify="left",
        )
        clock._muted_line = True
        mission = tk.Label(
            center, font=EXTRA_LINE_FONT, fg=MUTED, bg=PANEL_BTN,
            cursor="hand2", anchor="w", justify="left",
        )
        mission._muted_line = True
        wrap._clarity_switch = switch
        wrap._clarity_head = head
        wrap._clarity_center = center
        wrap._switch_before = head
        wrap._status_line = title
        wrap._clarity_labels = [
            head, center, title, title._prefix, title._state, title._suffix, clock, mission,
        ]
        wrap._clarity_mark = None
        wrap._state_row = True
        for widget in (wrap, head, center, title, title._prefix, title._state, title._suffix, clock, mission):
            widget.bind("<Button-1>", lambda _e, k=key_id: self.toggle(k))
        if key_id == MAP_KEY:
            self._map_toggle_wrap = wrap
            self._map_toggle_title = title
            self._map_toggle_clock = clock
            self._map_toggle_mission = mission
        else:
            self._research_toggle_wrap = wrap
            self._research_toggle_title = title
            self._research_toggle_clock = clock
            self._research_toggle_mission = mission
        return wrap

    def _build_battle_icons_folder(self):
        wrap = tk.Frame(self.body, bg=BG)
        wrap.pack(fill="x", padx=10, pady=3)
        self.battle_icons_btn = wrap
        canvas = tk.Canvas(
            wrap, height=36, highlightthickness=0, bd=0, cursor="hand2", bg=RED,
        )
        canvas.pack(fill="x")
        canvas.bind("<Button-1>", lambda _e: self.toggle_battle_icons())
        canvas.bind("<Configure>", lambda _e: self._paint_battle_icons_folder())
        self._battle_icons_canvas = canvas
        clarity = tk.Frame(wrap, bg=PANEL_BTN, cursor="hand2")
        switch = self._make_pill(clarity, 54, 22)
        switch.bind("<Button-1>", lambda _e: self._toggle_battle_group() or "break")
        center = tk.Frame(clarity, bg=PANEL_BTN, cursor="hand2")
        center.pack(side="left", fill="both", expand=True, padx=ROW_TEXT_PAD)
        line = self._make_status_line(center, ("Segoe UI", 11, "bold"))
        line.pack(anchor="w", pady=6)
        self._bind_row_click(
            (clarity, center, line, line._prefix, line._state, line._suffix),
            self.toggle_battle_icons,
        )
        clarity._clarity_switch = switch
        clarity._clarity_center = center
        clarity._status_line = line
        clarity._clarity_labels = [center, line, line._prefix, line._state, line._suffix]
        clarity._clarity_mark = None
        self._battle_clarity = clarity
        self._battle_icons_open = False
        self.battle_icons_frame = tk.Frame(self.body, bg=PANEL_BG)

    def _battle_any_on(self):
        for key_id in BATTLE_ICON_FOLDER_KEYS:
            item = (getattr(self, "toggles", None) or {}).get(key_id)
            if item and item[1].is_set():
                return True
        return False

    def _toggle_battle_group(self):
        """The header switch turns every battle icon on or off. It does not open the list."""
        turn_on = not self._battle_any_on()
        for key_id in BATTLE_ICON_FOLDER_KEYS:
            self.toggle(key_id, turn_on, log=False)
        self.write_log(f"Battle-Icons: {'ON' if turn_on else 'OFF'}")
        self._paint_battle_icons_folder()

    def _battle_icons_folder_text(self):
        arrow = "\u25be" if getattr(self, "_battle_icons_open", False) else "\u25b8"
        return f"Battle-Icons  {arrow}"

    def _paint_battle_icons_folder(self):
        canvas = getattr(self, "_battle_icons_canvas", None)
        if canvas is None:
            return
        clarity = getattr(self, "_battle_clarity", None)
        any_on = self._battle_any_on()
        if self._clarity_on() and clarity is not None:
            self._unpack(canvas)
            if not self._widget_packed(clarity):
                clarity.pack(fill="x")
            arrow = "\u25be" if getattr(self, "_battle_icons_open", False) else "\u25b8"
            self._set_status_line(clarity._status_line, "Battle-Icons", any_on, f"  {arrow}")
            self._paint_state_row(clarity, any_on, "feature", clarity._clarity_labels)
            return
        if clarity is not None:
            self._unpack(clarity)
        if not self._widget_packed(canvas):
            canvas.pack(fill="x")
        w = max(int(canvas.winfo_width()), 1)
        h = max(int(canvas.winfo_height()), 1)
        on = 0
        total = 0
        for key_id in BATTLE_ICON_FOLDER_KEYS:
            item = (getattr(self, "toggles", None) or {}).get(key_id)
            if not item:
                continue
            total += 1
            if item[1].is_set():
                on += 1
        split = 0 if total == 0 else int(round(w * (on / total)))
        canvas.delete("all")
        canvas.configure(bg=RED)
        if split > 0:
            canvas.create_rectangle(0, 0, split, h, fill=GREEN, outline="")
        if split < w:
            canvas.create_rectangle(split, 0, w, h, fill=RED, outline="")
        canvas.create_text(
            w / 2, h / 2, text=self._battle_icons_folder_text(),
            fill=BTN_FG, font=("Segoe UI", 11, "bold"),
        )

    def toggle_battle_icons(self):
        if self.settings.get("simplified_view"):
            return
        if self.battle_icons_frame.winfo_ismapped():
            self.battle_icons_frame.pack_forget()
            self._battle_icons_open = False
        else:
            self.battle_icons_frame.pack(
                fill="x", padx=10, pady=(0, 4), after=self.battle_icons_btn)
            self._battle_icons_open = True
        self._paint_battle_icons_folder()
        self.root.after_idle(self._fit_window)

    def _option_thumb(self, path, size=26):
        """Small picture for an options row. Caller keeps the returned photo alive."""
        try:
            with Image.open(path) as opened:
                src = opened.convert("RGBA").copy()
        except Exception:
            return None
        resample = getattr(getattr(Image, "Resampling", Image), "LANCZOS", Image.NEAREST)
        height = size
        width = max(8, round(src.width * height / max(1, src.height)))
        width = min(width, size * 2)
        photo = ImageTk.PhotoImage(src.resize((width, height), resample), master=self.root)
        self._help_photos.append(photo)
        return photo

    def _build_guardian_options(self, frame):
        guardian_opts = self._add_option_dropdown(frame, "Guardian", "guardian")
        self._guardian_slot_vars = {}
        self._guardian_slot_busy = False
        chosen = int(self.settings.get("guardian_slot") or 0)
        slot_row = tk.Frame(guardian_opts, bg=PANEL_BG)
        slot_row.pack(fill="x", padx=12, pady=(2, 6))
        self._option_info_btn(slot_row, "guardian_slots").pack(side="right")
        tk.Label(
            slot_row, text="Slot", bg=PANEL_BG, fg=FG, font=("Segoe UI", 9),
        ).pack(side="left")
        for n in (1, 2, 3, 4):
            var = tk.BooleanVar(value=(chosen == n))
            self._guardian_slot_vars[n] = var
            pair = tk.Frame(slot_row, bg=PANEL_BG)
            pair.pack(side="left", padx=(8, 0))
            num = tk.Label(
                pair, text=str(n), bg=PANEL_BG, fg=FG, font=("Segoe UI", 9),
                cursor="hand2",
            )
            num.pack(side="left", padx=(0, 4))
            tick = self._make_tick(
                pair, var, ACCENT, lambda n=n: self._guardian_slot_toggled(n),
            )
            tick.pack(side="left")
            tick.configure(width=2)
            num.bind("<Button-1>", lambda e, box=tick: box.event_generate("<Button-1>"))
        icon_box = tk.Frame(
            guardian_opts, bg=PANEL_BG, highlightthickness=2,
            highlightbackground=self._group_border_color(),
            highlightcolor=self._group_border_color(),
        )
        icon_box._group_border = True
        icon_box.pack(fill="x", padx=12, pady=(0, 8))
        mode = self.settings.get("guardian_icon", "baby")
        self._guardian_icon_busy = False
        self._guardian_baby_on = tk.BooleanVar(value=mode == "baby")
        self._guardian_own_on = tk.BooleanVar(value=mode == "own")
        baby = self._option_thumb(HERE / "templates" / "guardian.png")
        self._guardian_baby_photo = baby
        self._make_check(
            icon_box, "Use baby guardian icon", self._guardian_baby_on,
            command=lambda: self._guardian_icon_toggled("baby"),
            info="guardian_baby_icon", image=baby,
        ).pack(fill="x", padx=8, pady=(6, 2))
        own_row = tk.Frame(icon_box, bg=PANEL_BG)
        own_row.pack(fill="x", padx=8, pady=(0, 2))
        own_tick = self._make_tick(
            own_row, self._guardian_own_on, ACCENT,
            lambda: self._guardian_icon_toggled("own"),
        )
        own_tick.pack(side="left", padx=(0, 6))
        own_tick.configure(width=2)
        own_lbl = tk.Label(
            own_row, text="Use own icon", bg=PANEL_BG, fg=FG,
            font=("Segoe UI", 9), anchor="w", cursor="hand2",
        )
        own_lbl.pack(side="left")
        own_lbl.bind("<Button-1>", lambda e: own_tick.event_generate("<Button-1>"))
        self._option_info_btn(own_row, "guardian_own_icon").pack(side="right", padx=(8, 0))
        tk.Button(
            own_row, text="Upload", command=self._upload_guardian_icon,
            font=("Segoe UI", 9), bg=PANEL_BTN, fg=FG,
            activebackground=PANEL_BTN_ACTIVE, activeforeground=FG,
            relief="flat", bd=0, cursor="hand2", padx=8, pady=1,
        ).pack(side="left", padx=(8, 0))
        self._guardian_own_pic = tk.Label(own_row, bg=PANEL_BG, bd=0, cursor="hand2")
        self._guardian_own_pic.pack(side="left", padx=(6, 0))
        self._guardian_own_pic.bind(
            "<Button-1>", lambda e: own_tick.event_generate("<Button-1>"))
        self._guardian_own_photo = None
        self._set_guardian_own_thumb()
        note = ""
        if mode == "own" and not _guardian_icon_path().is_file():
            note = "Upload an icon from the clipboard"
        self._guardian_icon_note = tk.Label(
            icon_box, text=note, bg=PANEL_BG, fg=MUTED,
            font=("Segoe UI", 8), anchor="w",
        )
        self._guardian_icon_note.pack(fill="x", padx=8, pady=(0, 6))
        tk.Frame(guardian_opts, bg=PANEL_BG, height=4).pack()

    def _set_guardian_own_thumb(self):
        label = getattr(self, "_guardian_own_pic", None)
        if label is None:
            return
        photo = self._option_thumb(_guardian_icon_path())
        self._guardian_own_photo = photo
        if photo is None:
            label.configure(image="")
        else:
            label.configure(image=photo)

    def _guardian_icon_note_set(self, text):
        note = getattr(self, "_guardian_icon_note", None)
        if note is not None:
            note.configure(text=text)
        if text:
            self.write_log(f"Guardian: {text}")

    def _clipboard_image(self):
        try:
            data = ImageGrab.grabclipboard()
        except Exception:
            return None
        if isinstance(data, Image.Image):
            return data
        if isinstance(data, (list, tuple)) and data:
            try:
                return Image.open(data[0])
            except Exception:
                return None
        return None

    def _upload_guardian_icon(self):
        im = self._clipboard_image()
        if im is None:
            self._guardian_icon_note_set("Clipboard has no image")
            return
        im = im.convert("RGBA")
        if im.width > 150 or im.height > 150:
            self._guardian_icon_note_set(
                f"Image is {im.width}x{im.height}, max is 150x150")
            return
        if im.width < 1 or im.height < 1:
            self._guardian_icon_note_set("Clipboard image is empty")
            return
        path = _guardian_icon_path()
        try:
            im.save(path, "PNG")
        except OSError:
            self._guardian_icon_note_set("Could not save the icon")
            return
        self.worker.guardian_icon_path = str(path)
        self._set_guardian_own_thumb()
        if not self._guardian_own_on.get():
            self._guardian_own_on.set(True)
        self._guardian_icon_toggled("own")
        self._guardian_icon_note_set(f"Own icon saved ({im.width}x{im.height})")

    def _guardian_icon_toggled(self, which):
        if self._guardian_icon_busy:
            return
        self._guardian_icon_busy = True
        try:
            if which == "baby" and self._guardian_baby_on.get():
                self._guardian_own_on.set(False)
            elif which == "own" and self._guardian_own_on.get():
                self._guardian_baby_on.set(False)
            if self._guardian_baby_on.get():
                mode = "baby"
            elif self._guardian_own_on.get():
                mode = "own"
            elif which == "own":
                self._guardian_own_on.set(True)
                mode = "own"
            else:
                self._guardian_baby_on.set(True)
                mode = "baby"
            self.settings["guardian_icon"] = mode
            self.worker.guardian_icon_mode = mode
            save_settings(self.settings)
            if mode == "own" and not _guardian_icon_path().is_file():
                self._guardian_icon_note_set("Upload an icon from the clipboard")
            else:
                self._guardian_icon_note_set("")
        finally:
            self._guardian_icon_busy = False

    def _guardian_slot_toggled(self, n):
        if self._guardian_slot_busy:
            return
        self._guardian_slot_busy = True
        try:
            if self._guardian_slot_vars[n].get():
                for i, var in self._guardian_slot_vars.items():
                    if i != n and var.get():
                        var.set(False)
                self.settings["guardian_slot"] = n
            else:
                self.settings["guardian_slot"] = 0
            self.worker.guardian_slot = int(self.settings["guardian_slot"])
            save_settings(self.settings)
        finally:
            self._guardian_slot_busy = False

    def _build_dailies_folder(self):
        wrap = tk.Frame(self.battle_icons_frame, bg=PANEL_BG)
        wrap.pack(fill="x", padx=8, pady=2)
        self.dailies_folder_btn = wrap
        canvas = tk.Canvas(
            wrap, height=36, highlightthickness=0, bd=0, cursor="hand2", bg=RED,
        )
        canvas.pack(fill="x")
        canvas.bind("<Button-1>", self._dailies_header_click)
        canvas.bind("<Configure>", lambda _e: self._paint_dailies_folder())
        self._dailies_canvas = canvas
        self._dailies_open = False
        frame = self.dailies_frame = tk.Frame(self.battle_icons_frame, bg=PANEL_BG)
        for item in DAILIES_CONTENTS:
            tk.Label(
                frame, text=item, bg=PANEL_BG, fg=MUTED,
                font=("Segoe UI", 9), anchor="w",
            ).pack(fill="x", padx=16, pady=1)
        tk.Button(
            frame, text="Check for dailies", command=self.check_dailies,
            font=("Segoe UI", 9, "bold"), bg=PANEL_BTN, fg=FG,
            activebackground=PANEL_BTN_ACTIVE, activeforeground=FG,
            relief="flat", bd=0, cursor="hand2", pady=4,
        ).pack(fill="x", padx=8, pady=(4, 6))
        dummy = tk.Button(wrap)
        return dummy

    def _dailies_folder_text(self):
        arrow = "\u25be" if getattr(self, "_dailies_open", False) else "\u25b8"
        hk = self._hotkey_name(DAILIES_KEY) if getattr(self, "settings", None) else None
        suffix = f"  ({hk})" if hk else ""
        return f"Dailies{suffix}  {arrow}"

    def _paint_dailies_folder(self):
        canvas = getattr(self, "_dailies_canvas", None)
        if canvas is None:
            return
        w = max(int(canvas.winfo_width()), 1)
        h = max(int(canvas.winfo_height()), 1)
        on = False
        item = (getattr(self, "toggles", None) or {}).get(DAILIES_KEY)
        if item:
            on = item[1].is_set()
        canvas.delete("all")
        if self._clarity_on():
            canvas.configure(bg=PANEL_BTN)
            canvas.create_rectangle(0, 0, w, h, fill=PANEL_BTN, outline="")
            self._draw_centered_status(
                canvas, w, h / 2, "Dailies", on, self._dailies_suffix(),
            )
            pill_x = max(0, w - 62)
            pill_y = max(0, (h - 22) / 2)
            self._dailies_pill_box = (pill_x, pill_y, pill_x + 54, pill_y + 22)
            self._draw_pill_at(canvas, pill_x, pill_y, 54, 22, on)
            return
        self._dailies_pill_box = None
        color = GREEN if on else RED
        canvas.configure(bg=color)
        canvas.create_rectangle(0, 0, w, h, fill=color, outline="")
        canvas.create_text(
            w / 2, h / 2, text=self._dailies_folder_text(),
            fill=BTN_FG, font=("Segoe UI", 11, "bold"),
        )

    def _dailies_suffix(self):
        arrow = "\u25be" if getattr(self, "_dailies_open", False) else "\u25b8"
        hk = self._hotkey_name(DAILIES_KEY) if getattr(self, "settings", None) else None
        hotkey = f"  ({hk})" if hk else ""
        return f"{hotkey}  {arrow}"

    def _draw_centered_status(self, canvas, area_right, y, prefix, on, suffix):
        """Draw the row title left-aligned. The switch on the right shows state."""
        canvas.create_text(
            12, y, text=f"{prefix}{suffix}", anchor="w", fill=FG,
            font=("Segoe UI", 11, "bold"),
        )

    def _dailies_header_click(self, event):
        box = getattr(self, "_dailies_pill_box", None)
        if box and box[0] <= event.x <= box[2] and box[1] <= event.y <= box[3]:
            self.toggle(DAILIES_KEY)
            return
        self.toggle_dailies_folder()

    def toggle_dailies_folder(self):
        if self.dailies_frame.winfo_ismapped():
            self.dailies_frame.pack_forget()
            self._dailies_open = False
        else:
            self.dailies_frame.pack(
                fill="x", padx=8, pady=(0, 4), after=self.dailies_folder_btn)
            self._dailies_open = True
        self._paint_dailies_folder()
        self.root.after_idle(self._fit_window)

    def check_dailies(self):
        self.write_log("Dailies: Check for dailies")
        self.worker.dailies_check_requested.set()

    def _dailies_options_changed(self, _event=None):
        times = [
            _parse_dailies_clock(self._dailies_at[0].get(), "9:01"),
            _parse_dailies_clock(self._dailies_at[1].get(), "23:40"),
        ]
        at_on = [bool(self._dailies_at_on[0].get()), bool(self._dailies_at_on[1].get())]
        self.settings["dailies_at1_on"] = at_on[0]
        self.settings["dailies_at2_on"] = at_on[1]
        self.settings["dailies_at1"] = times[0]
        self.settings["dailies_at2"] = times[1]
        self._dailies_at[0].set(times[0])
        self._dailies_at[1].set(times[1])
        self.worker.dailies_at_on = at_on
        self.worker.dailies_at = times
        save_settings(self.settings)

    def _build_research_options(self):
        self.options_btn = tk.Button(
            self.body, text="Research options  \u25b8", command=self.toggle_options,
            font=("Segoe UI", 9), bg=PANEL_BTN, fg=FG, activebackground=PANEL_BTN_ACTIVE,
            activeforeground=FG, relief="flat", bd=0, cursor="hand2", pady=3,
        )
        self.options_btn.pack(fill="x", padx=10, pady=(0, 3))

        frame = self.options_frame = tk.Frame(self.body, bg=PANEL_BG)
        tk.Label(frame, text="Research order (top first):", bg=PANEL_BG, fg=FG,
                 font=("Segoe UI", 9)).pack(anchor="w", padx=8, pady=(8, 0))
        self.order_box = tk.Frame(frame, bg=PANEL_BG)
        self.order_box.pack(fill="x", padx=6)
        self._order_rows = {}
        self._drag = None
        self._order_flash = None
        add_row = tk.Frame(frame, bg=PANEL_BG)
        add_row.pack(fill="x", padx=8, pady=(2, 6))
        self.custom_research_var = tk.StringVar()
        custom_entry = tk.Entry(
            add_row, textvariable=self.custom_research_var, font=("Segoe UI", 9),
            bg=ENTRY_BG, fg=FG, insertbackground=FG, relief="flat",
            highlightthickness=1, highlightbackground=ACCENT_DIM, highlightcolor=ACCENT,
        )
        custom_entry.pack(side="left", fill="x", expand=True, padx=(0, 4), ipady=2)
        custom_entry.bind("<Return>", lambda _e: self._add_custom_research())
        self._premade_popup = None
        self._premade_canvas = None
        self._premade_btn = tk.Button(
            add_row, text="Pre\n\u25be", command=self._toggle_premade_menu,
            font=("Segoe UI", 6, "bold"), bg=PANEL_BTN, fg=GOLD,
            activebackground=PANEL_BTN_ACTIVE, activeforeground=GOLD, relief="flat",
            bd=0, cursor="hand2", pady=0, padx=1, width=4, justify="center",
        )
        self._premade_btn.pack(side="left", padx=(0, 4))
        tk.Button(
            add_row, text="+ Add", command=self._add_custom_research,
            font=("Segoe UI", 7, "bold"), bg=PANEL_BTN, fg=GOLD,
            activebackground=PANEL_BTN_ACTIVE, activeforeground=GOLD, relief="flat",
            bd=0, cursor="hand2", pady=0, padx=2,
        ).pack(side="left")
        self._accel_on = tk.BooleanVar(value=bool(self.settings.get("accelerated_research")))
        self._make_check(
            frame, "Accelerated research", self._accel_on, command=self._accel_changed,
        ).pack(anchor="w", padx=8, pady=(4, 0))
        self._accel_slot_labels = []
        for _ in range(2):
            lbl = tk.Label(
                frame, text="", bg=PANEL_BG, fg=MUTED, font=("Segoe UI", 9), anchor="w",
            )
            lbl.pack(fill="x", padx=8, pady=0)
            self._accel_slot_labels.append(lbl)
        self._show_research_timers = tk.BooleanVar(
            value=bool(self.settings.get("show_research_timers")))
        self._make_check(
            frame, "Show research timers", self._show_research_timers,
            command=self._show_research_timers_changed,
        ).pack(anchor="w", padx=8, pady=(2, 0))
        self._refresh_order_ui()
        self._refresh_accel_label()
        tk.Frame(frame, bg=PANEL_BG, height=6).pack()

    def _accel_changed(self):
        on = bool(self._accel_on.get())
        self.settings["accelerated_research"] = on
        save_settings(self.settings)
        if on:
            self.worker.accelerated_on.set()
        else:
            self.worker.accelerated_on.clear()
        self._refresh_accel_label()

    def _show_research_timers_changed(self):
        on = bool(self._show_research_timers.get())
        self.settings["show_research_timers"] = on
        save_settings(self.settings)
        if RESEARCH_KEY in getattr(self, "toggles", {}):
            self._refresh_toggle(RESEARCH_KEY)
        self.root.after_idle(self._fit_window)

    def _research_slot_texts(self):
        slots = sorted(
            list(getattr(self.worker, "research_slots", None) or []),
            key=lambda s: s.get("index", 0),
        )
        by_index = {int(s.get("index", i)): s for i, s in enumerate(slots)}
        now = time.time()
        texts = []
        for i in range(2):
            slot = by_index.get(i)
            if slot:
                remain = slot["ends_at"] - now
                name = slot.get("label") or "research"
                texts.append(f"{i + 1}. {name}  {self.worker._fmt_mmss(remain)}")
            else:
                texts.append(f"{i + 1}. —")
        return texts

    def _refresh_accel_label(self):
        labels = getattr(self, "_accel_slot_labels", None)
        texts = self._research_slot_texts()
        if labels:
            for lbl, text in zip(labels, texts):
                lbl.configure(text=text)
        if RESEARCH_KEY in getattr(self, "toggles", {}):
            self._refresh_toggle(RESEARCH_KEY)

    def _tick_accel_label(self):
        self._refresh_accel_label()
        self._refresh_map_accel_label()
        self.root.after(1000, self._tick_accel_label)

    def _map_accel_changed(self):
        on = bool(self._map_accel_on.get())
        self.settings["accelerated_mapping"] = on
        save_settings(self.settings)
        if on:
            self.worker.map_accel_on.set()
        else:
            self.worker.map_accel_on.clear()
        self._refresh_map_accel_label()
        self.root.after_idle(self._fit_window)

    def _show_map_timers_changed(self):
        on = bool(self._show_map_timers.get())
        self.settings["show_map_timers"] = on
        save_settings(self.settings)
        self._refresh_map_accel_label()
        self.root.after_idle(self._fit_window)

    def _map_mission_thumb(self, name, size=26):
        """Small PNG next to a Mapping mission tick, or None."""
        if not name:
            return None
        try:
            src = Image.open(HERE / "templates" / f"{name}.png").convert("RGBA")
            resample = getattr(getattr(Image, "Resampling", Image), "LANCZOS", Image.NEAREST)
            h = size
            w = max(8, round(src.width * h / src.height))
            photo = ImageTk.PhotoImage(src.resize((w, h), resample), master=self.root)
            self._map_mission_photos.append(photo)
            return photo
        except Exception:
            return None

    def _map_robust_changed(self):
        on = bool(self._map_robust_on.get())
        self.settings["map_robust_search"] = on
        self.worker.map_robust_search = on
        save_settings(self.settings)

    def _start_mission_y_changed(self, _event=None):
        on = bool(self._start_mission_y_on.get())
        try:
            dy = int(str(self._start_mission_y.get()).strip() or 0)
        except ValueError:
            dy = int(self.settings.get("start_mission_y_fix") or 0)
        dy = min(500, max(-500, dy))
        self._start_mission_y.set(str(dy))
        self.settings["start_mission_y_fix_on"] = on
        self.settings["start_mission_y_fix"] = dy
        self.worker.start_mission_y_fix_on = on
        self.worker.start_mission_y_fix = dy
        save_settings(self.settings)

    def _mission_order(self, kind):
        return self.settings[MAP_MISSION_GROUPS[MAP_MISSION_GROUP_OF[kind]]["order_key"]]

    def _map_missions_changed(self, group):
        spec = MAP_MISSION_GROUPS[group]
        search = {}
        for kind, _ in spec["types"]:
            on = bool(self._map_v10_vars[kind].get())
            self.settings[f"{spec['prefix']}{kind}"] = on
            search[kind] = on
        setattr(self.worker, spec["search_attr"], search)
        save_settings(self.settings)

    def _commit_mission_order(self, group):
        spec = MAP_MISSION_GROUPS[group]
        key = spec["order_key"]
        self.settings[key] = _normalize_map_v10_order(self.settings.get(key), spec["keys"])
        setattr(self.worker, key, list(self.settings[key]))
        save_settings(self.settings)

    def _refresh_mission_order_ui(self, group):
        order = self.settings[MAP_MISSION_GROUPS[group]["order_key"]]
        for kind in order:
            if kind not in self._mission_order_rows:
                self._make_mission_order_row(group, kind)
        for kind in order:
            self._mission_order_rows[kind]["row"].pack_forget()
        for kind in order:
            self._mission_order_rows[kind]["row"].pack(fill="x", pady=1)
        self._renumber_mission_order_rows(group)

    def _make_mission_order_row(self, group, kind):
        spec = MAP_MISSION_GROUPS[group]
        row = tk.Frame(self._mission_order_boxes[group], bg=PANEL_BG, cursor="fleur")
        grip = tk.Label(
            row, text="\u2630", bg=PANEL_BG, fg=FG, font=("Segoe UI", 9),
            cursor="fleur", padx=4,
        )
        grip.pack(side="left")
        num = tk.Label(
            row, text="", bg=PANEL_BG, fg=FG, font=("Segoe UI", 9),
            cursor="fleur",
        )
        num.pack(side="left", padx=(0, 4))
        tick = self._make_tick(
            row, self._map_v10_vars[kind], ACCENT, lambda g=group: self._map_missions_changed(g))
        tick.pack(side="left", padx=(0, 6))
        tick.configure(width=2)
        image = self._long_pin_thumb(kind) if kind in MAP_LONG_ICON_KINDS else (
            self._map_mission_thumb(spec["icons"].get(kind)))
        pic = None
        if image is not None or kind in MAP_LONG_ICON_KINDS:
            pic_kw = {"bg": PANEL_BG, "bd": 0, "cursor": "fleur"}
            if image is not None:
                pic_kw["image"] = image
            pic = tk.Label(row, **pic_kw)
            pic.pack(side="left", padx=(0, 6))
        gear = None
        if kind in MAP_LONG_ICON_KINDS:
            gear = tk.Button(
                row, text="\u2699", command=lambda k=kind: self._toggle_long_pin_menu(k),
                font=("Segoe UI", 9), bg=PANEL_BTN, fg=FG,
                activebackground=PANEL_BTN_ACTIVE, activeforeground=FG,
                relief="flat", bd=0, cursor="hand2", padx=2, pady=0,
            )
            gear.pack(side="left", padx=(0, 6))
        label = tk.Label(
            row, text=spec["labels"].get(kind, kind), bg=PANEL_BG, fg=FG,
            font=("Segoe UI", 9), anchor="w", cursor="fleur",
        )
        label.pack(side="left", fill="x", expand=True, padx=(0, 4))
        for text, delta in (("\u25b2", -1), ("\u25bc", 1)):
            tk.Button(
                row, text=text, command=lambda k=kind, d=delta: self._nudge_map_mission(k, d),
                font=("Segoe UI", 8), bg=PANEL_BTN, fg=ACCENT,
                activebackground=PANEL_BTN_ACTIVE, activeforeground=ACCENT, relief="flat",
                bd=0, cursor="hand2", padx=4, pady=0, width=2,
            ).pack(side="right", padx=1)
        for widget in (row, grip, num, label) + ((pic,) if pic is not None else ()):
            widget.bind("<ButtonPress-1>", lambda e, k=kind: self._mission_order_drag_start(e, k))
        self._mission_order_rows[kind] = {
            "row": row, "label": label, "grip": grip, "num": num, "pic": pic,
            "gear": gear, "photo": image,
        }

    def _mission_row_bg(self, kind, bg):
        info = self._mission_order_rows.get(kind)
        if not info:
            return
        for part in ("row", "label", "grip", "num"):
            info[part].configure(bg=bg)
        pic = info.get("pic")
        if pic is not None:
            pic.configure(bg=bg)

    def _renumber_mission_order_rows(self, group, highlight=None):
        for i, kind in enumerate(self.settings[MAP_MISSION_GROUPS[group]["order_key"]]):
            info = self._mission_order_rows[kind]
            info["num"].configure(text=f"{i + 1}.")
            self._mission_row_bg(kind, PANEL_BTN if kind == highlight else PANEL_BG)

    def _pack_mission_order_row(self, kind):
        order = self._mission_order(kind)
        row = self._mission_order_rows[kind]["row"]
        index = order.index(kind)
        row.pack_forget()
        if index + 1 < len(order):
            row.pack(
                fill="x", pady=1,
                before=self._mission_order_rows[order[index + 1]]["row"])
        else:
            row.pack(fill="x", pady=1)

    def _schedule_unhighlight_mission(self, kind):
        if self._mission_order_flash:
            self.root.after_cancel(self._mission_order_flash)
        self._mission_order_flash = self.root.after(
            280, lambda k=kind: self._unhighlight_mission_order_row(k))

    def _unhighlight_mission_order_row(self, kind):
        self._mission_order_flash = None
        if self._mission_drag:
            return
        self._mission_row_bg(kind, PANEL_BG)

    def _sync_long_pin_icons(self):
        modes = {}
        paths = {}
        for kind in MAP_LONG_ICON_KINDS:
            mode = self.settings.get(f"map_{kind}_icon", "default")
            if mode == "own" and not _map_long_icon_path(kind).is_file():
                mode = "default"
                self.settings[f"map_{kind}_icon"] = mode
            modes[kind] = mode
            paths[kind] = str(_map_long_icon_path(kind))
        self.worker.map_long_icon = modes
        self.worker.map_long_icon_path = paths

    def _long_pin_thumb(self, kind):
        if self.settings.get(f"map_{kind}_icon") == "own":
            photo = self._option_thumb(_map_long_icon_path(kind))
            if photo is not None:
                return photo
        icon = MAP_V10_MISSION_ICONS.get(kind)
        return self._map_mission_thumb(icon)

    def _set_long_pin_thumb(self, kind):
        info = self._mission_order_rows.get(kind) or {}
        pic = info.get("pic")
        if pic is None:
            return
        photo = self._long_pin_thumb(kind)
        info["photo"] = photo
        pic.configure(image=photo if photo is not None else "")

    def _long_pin_note_set(self, text):
        menu = getattr(self, "_long_pin_menu", None)
        note = None if menu is None else menu.get("note")
        if note is not None:
            note.configure(text=text)
            if text:
                if not note.winfo_ismapped():
                    note.pack(fill="x", padx=6, pady=(0, 4))
                    self.root.after_idle(self._fit_window)
            else:
                note.pack_forget()
        if text:
            self.write_log(f"Mapping: {text}")

    def _paint_long_pin_buttons(self):
        menu = getattr(self, "_long_pin_menu", None)
        if not menu:
            return
        mode = self.settings.get(f"map_{menu['kind']}_icon", "default")
        for which, btn in (("default", menu.get("default_btn")), ("own", menu.get("own_btn"))):
            if btn is None:
                continue
            on = mode == which
            btn.configure(
                bg=GREEN if on else PANEL_BTN,
                fg=BTN_FG if on else FG,
                activebackground=GREEN if on else PANEL_BTN_ACTIVE,
                activeforeground=BTN_FG if on else FG,
            )

    def _close_long_pin_menu(self):
        menu = getattr(self, "_long_pin_menu", None)
        self._long_pin_menu = None
        if not menu:
            return
        frame = menu.get("frame")
        if frame is not None:
            try:
                frame.destroy()
            except tk.TclError:
                pass
        self.root.after_idle(self._fit_window)

    def _toggle_long_pin_menu(self, kind):
        self._popup_ignore_until = time.monotonic() + 0.3
        menu = getattr(self, "_long_pin_menu", None)
        if menu is not None and menu.get("kind") == kind:
            self._close_long_pin_menu()
            return
        self._close_long_pin_menu()
        info = self._mission_order_rows.get(kind)
        if not info:
            return
        row = info["row"]
        frame = tk.Frame(
            row.master, bg=PANEL_BG, highlightthickness=1,
            highlightbackground=ACCENT_DIM, highlightcolor=ACCENT_DIM,
        )
        buttons = tk.Frame(frame, bg=PANEL_BG)
        buttons.pack(fill="x", padx=6, pady=(4, 2))
        default_btn = tk.Button(
            buttons, text="Use default icon",
            command=lambda k=kind: self._use_long_pin_default(k),
            font=("Segoe UI", 8), bg=PANEL_BTN, fg=FG,
            activebackground=PANEL_BTN_ACTIVE, activeforeground=FG,
            relief="flat", bd=0, cursor="hand2", padx=6, pady=2,
        )
        default_btn.pack(side="left")
        own_btn = tk.Button(
            buttons, text="Use own icon",
            command=lambda k=kind: self._upload_long_pin_icon(k),
            font=("Segoe UI", 8), bg=PANEL_BTN, fg=FG,
            activebackground=PANEL_BTN_ACTIVE, activeforeground=FG,
            relief="flat", bd=0, cursor="hand2", padx=6, pady=2,
        )
        own_btn.pack(side="left", padx=(6, 0))
        self._option_info_btn(buttons, "long_pin_icon").pack(side="left", padx=(6, 0))
        note = tk.Label(
            frame, text="", bg=PANEL_BG, fg=MUTED,
            font=("Segoe UI", 8), anchor="w", justify="left", wraplength=280,
        )
        frame.pack(fill="x", padx=8, pady=(0, 4), after=row)
        self._long_pin_menu = {
            "kind": kind, "frame": frame, "gear": info.get("gear"),
            "default_btn": default_btn, "own_btn": own_btn, "note": note,
        }
        self._paint_long_pin_buttons()
        self.root.after_idle(self._fit_window)

    def _use_long_pin_default(self, kind):
        self.settings[f"map_{kind}_icon"] = "default"
        save_settings(self.settings)
        self._sync_long_pin_icons()
        self._set_long_pin_thumb(kind)
        self._paint_long_pin_buttons()
        self._long_pin_note_set("Using the default map icon")

    def _upload_long_pin_icon(self, kind):
        im = self._clipboard_image()
        if im is None:
            self._long_pin_note_set("Clipboard has no image")
            return
        im = im.convert("RGBA")
        if im.width > 150 or im.height > 150:
            self._long_pin_note_set(
                f"Image is {im.width}x{im.height}, max is 150x150")
            return
        if im.width < 1 or im.height < 1:
            self._long_pin_note_set("Clipboard image is empty")
            return
        path = _map_long_icon_path(kind)
        try:
            im.save(path, "PNG")
        except OSError:
            self._long_pin_note_set("Could not save the icon")
            return
        self.settings[f"map_{kind}_icon"] = "own"
        save_settings(self.settings)
        self._sync_long_pin_icons()
        self._set_long_pin_thumb(kind)
        self._paint_long_pin_buttons()
        self._long_pin_note_set(f"Own icon saved ({im.width}x{im.height})")

    def _nudge_map_mission(self, kind, delta):
        self._close_long_pin_menu()
        group = MAP_MISSION_GROUP_OF[kind]
        order = self._mission_order(kind)
        try:
            index = order.index(kind)
        except ValueError:
            return
        dest = index + delta
        if not 0 <= dest < len(order):
            return
        order.insert(dest, order.pop(index))
        self._pack_mission_order_row(kind)
        self._renumber_mission_order_rows(group, highlight=kind)
        self._commit_mission_order(group)
        self._schedule_unhighlight_mission(kind)

    def _mission_order_index_at_y(self, kind, y_root):
        order = self._mission_order(kind)
        if not order:
            return 0
        best, best_dist = 0, 10 ** 9
        for i, kind in enumerate(order):
            row = self._mission_order_rows[kind]["row"]
            mid = row.winfo_rooty() + row.winfo_height() // 2
            dist = abs(mid - y_root)
            if dist < best_dist:
                best, best_dist = i, dist
        return best

    def _mission_order_drag_start(self, event, kind):
        self._close_long_pin_menu()
        self._mission_drag = {"key": kind, "start_y": event.y_root, "active": False}
        self.root.bind("<B1-Motion>", self._mission_order_drag_motion)
        self.root.bind("<ButtonRelease-1>", self._mission_order_drag_end)

    def _mission_order_drag_motion(self, event):
        drag = self._mission_drag
        if not drag:
            return
        if not drag["active"]:
            if abs(event.y_root - drag["start_y"]) < 5:
                return
            drag["active"] = True
            self._mission_row_bg(drag["key"], PANEL_BTN)
        kind = drag["key"]
        group = MAP_MISSION_GROUP_OF[kind]
        order = self._mission_order(kind)
        try:
            index = order.index(kind)
        except ValueError:
            return
        dest = self._mission_order_index_at_y(kind, event.y_root)
        if dest == index:
            return
        order.insert(dest, order.pop(index))
        self._pack_mission_order_row(kind)
        self._renumber_mission_order_rows(group, highlight=kind)
        setattr(self.worker, MAP_MISSION_GROUPS[group]["order_key"], list(order))

    def _mission_order_drag_end(self, _event=None):
        self.root.unbind("<B1-Motion>")
        self.root.unbind("<ButtonRelease-1>")
        drag = self._mission_drag
        self._mission_drag = None
        if not drag:
            return
        if drag["active"]:
            self._commit_mission_order(MAP_MISSION_GROUP_OF[drag["key"]])
            self._schedule_unhighlight_mission(drag["key"])
        else:
            self._mission_row_bg(drag["key"], PANEL_BG)

    def _map_mission_accel_changed(self):
        on = bool(self._map_mission_accel_on.get())
        self.settings["accelerated_map_missions"] = on
        save_settings(self.settings)
        if on:
            self.worker.map_mission_accel_on.set()
            self.worker._map_mission_accel_retry_until = 0.0
            self.worker._map_mission_grab_pause_until = 0.0
        else:
            self.worker.map_mission_accel_on.clear()
        self._refresh_map_accel_label()
        self.root.after_idle(self._fit_window)

    def _map_timer_texts(self):
        ends = float(getattr(self.worker, "map_accel_ends_at", 0) or 0)
        clock = self.worker._fmt_mmss(ends - time.time()) if ends > 0 else "—"
        mends = float(getattr(self.worker, "map_mission_ends_at", 0) or 0)
        empty = bool(getattr(self.worker, "map_mission_empty", False))
        if empty:
            mission = "empty"
        elif mends > 0:
            mission = self.worker._fmt_mmss(mends - time.time())
        else:
            mission = "—"
        return clock, mission, ends, mends, empty

    def _refresh_map_option_timers(self):
        labels = getattr(self, "_map_option_timer_labels", None)
        if not labels:
            return
        clock, mission, _ends, _mends, _empty = self._map_timer_texts()
        labels[0].configure(text=f"Map  {clock}")
        labels[1].configure(text=f"Missions  {mission}")

    def _refresh_map_accel_label(self):
        self._refresh_map_option_timers()
        if MAP_KEY in getattr(self, "toggles", {}):
            self._refresh_toggle(MAP_KEY)

    def toggle_options(self):
        self._close_premade_menu()
        if self.options_frame.winfo_ismapped():
            self.options_frame.pack_forget()
            self.options_btn.configure(text="Research options  \u25b8")
        else:
            self.options_frame.pack(fill="x", padx=10, pady=(0, 4), after=self.options_btn)
            self.options_btn.configure(text="Research options  \u25be")
        self.root.after_idle(self._fit_window)

    def adjust(self):
        self.worker.adjust_requested.set()

    def fix_window(self):
        self.worker.resize_requested.set()

    def look_for_levels(self):
        self.write_log("What see?Research: looking at current researches...")
        self.worker.scan_requested.set()

    def what_see(self):
        self.write_log("What see?Map: looking at the map...")
        self.worker.map_scan_requested.set()

    def slide_left(self):
        self.write_log("Slide left")
        self.worker.slide_left_requested.set()

    def slide_right(self):
        self.write_log("Slide right")
        self.worker.slide_right_requested.set()

    def slide_up(self):
        self.write_log("Slide up")
        self.worker.slide_up_requested.set()

    def slide_down(self):
        self.write_log("Slide down")
        self.worker.slide_down_requested.set()

    def grab_timers(self):
        self.write_log("Grab map timers")
        self.worker.grab_timers_requested.set()

    def after_empower(self):
        self.write_log("After empower")
        self.worker.upgrade_x1_requested.set()

    def reset_map_timer(self):
        self.write_log("Reset map timer")
        self.worker.reset_map_timer()

    def reset_empower_timer(self):
        try:
            mins = min(9999, max(0, int(str(self._autoplay_empower.get()).strip() or 0)))
        except (ValueError, AttributeError):
            mins = int(self.settings.get("autoplay_empower_mins") or 0)
        self.settings["autoplay_empower_mins"] = mins
        self._autoplay_empower.set(str(mins))
        self.worker.autoplay_empower_mins = mins
        save_settings(self.settings)
        self.write_log("Reset empower timer")
        self.worker.reset_empower_timer()

    def full_map_search(self):
        self.write_log("Full map search")
        self.worker.full_map_search_requested.set()

    def _refresh_order_ui(self):
        order = self.settings["research_order"]
        for key in list(self._order_rows):
            if key not in order:
                self._order_rows[key]["row"].destroy()
                del self._order_rows[key]
        for key in order:
            if key not in self._order_rows:
                self._make_order_row(key)
        for info in self._order_rows.values():
            info["row"].pack_forget()
        for key in order:
            self._order_rows[key]["row"].pack(fill="x", pady=1)
        self._renumber_order_rows()
        if getattr(self, "options_frame", None) is not None and self.options_frame.winfo_ismapped():
            self.root.after_idle(self._fit_window)

    def _make_order_row(self, key):
        yellow = research_base_key(key) in YELLOW_RESEARCH
        color = GOLD if yellow else FG
        row = tk.Frame(self.order_box, bg=PANEL_BG, cursor="fleur")
        grip = tk.Label(
            row, text="\u2630", bg=PANEL_BG, fg=color, font=("Segoe UI", 9),
            cursor="fleur", padx=4,
        )
        grip.pack(side="left")
        label = tk.Label(
            row, text=research_label(key, self.settings), bg=PANEL_BG, fg=color,
            font=("Segoe UI", 9), anchor="w", cursor="fleur",
        )
        label.pack(side="left", fill="x", expand=True, padx=(0, 4))
        buttons = [
            ("\u25b2", lambda k=key: self._nudge_research(k, -1)),
            ("\u25bc", lambda k=key: self._nudge_research(k, 1)),
            ("\u00d7", lambda k=key: self._remove_research_key(k)),
        ]
        btn_fg = color if yellow else ACCENT
        for text, cmd in buttons:
            tk.Button(
                row, text=text, command=cmd, font=("Segoe UI", 8), bg=PANEL_BTN, fg=btn_fg,
                activebackground=PANEL_BTN_ACTIVE, activeforeground=btn_fg, relief="flat",
                bd=0, cursor="hand2", padx=4, pady=0, width=2,
            ).pack(side="right", padx=1)
        for widget in (row, grip, label):
            widget.bind("<ButtonPress-1>", lambda e, k=key: self._order_drag_start(e, k))
        self._order_rows[key] = {"row": row, "label": label, "grip": grip, "yellow": yellow}

    def _row_bg(self, key, bg):
        info = self._order_rows.get(key)
        if not info:
            return
        color = GOLD if info.get("yellow") else FG
        for part in ("row", "label", "grip"):
            info[part].configure(bg=bg)
        info["label"].configure(fg=color)
        info["grip"].configure(fg=color)

    def _renumber_order_rows(self, highlight=None):
        for i, key in enumerate(self.settings["research_order"]):
            info = self._order_rows[key]
            n = 1 if i < 2 else i
            info["label"].configure(text=f"{n}. {research_label(key, self.settings)}")
            self._row_bg(key, PANEL_BTN if key == highlight else PANEL_BG)

    def _pack_order_row(self, key):
        order = self.settings["research_order"]
        row = self._order_rows[key]["row"]
        index = order.index(key)
        row.pack_forget()
        if index + 1 < len(order):
            row.pack(fill="x", pady=1, before=self._order_rows[order[index + 1]]["row"])
        else:
            row.pack(fill="x", pady=1)

    def _commit_research_order(self):
        self.worker.research_order = list(self.settings["research_order"])
        self.worker.research_custom = dict(self.settings.get("research_custom") or {})
        save_settings(self.settings)

    def _schedule_unhighlight(self, key):
        if self._order_flash:
            self.root.after_cancel(self._order_flash)
        self._order_flash = self.root.after(280, lambda k=key: self._unhighlight_order_row(k))

    def _unhighlight_order_row(self, key):
        self._order_flash = None
        if self._drag:
            return
        self._row_bg(key, PANEL_BG)

    def _close_premade_menu(self):
        menu = getattr(self, "_premade_popup", None)
        self._premade_popup = None
        self._premade_canvas = None
        if menu is None:
            return
        try:
            menu.destroy()
        except tk.TclError:
            pass

    def _toggle_premade_menu(self):
        if getattr(self, "_premade_popup", None) is not None:
            self._close_premade_menu()
            return
        self._open_premade_menu()

    def _open_premade_menu(self):
        """Floating list. A native menu never shows on this borderless window."""
        self._close_premade_menu()
        host = getattr(self, "_chrome", None)
        btn = getattr(self, "_premade_btn", None)
        if host is None or btn is None:
            return
        menu = tk.Frame(
            host, bg=PANEL_BG, highlightthickness=1,
            highlightbackground=ACCENT_DIM, highlightcolor=ACCENT_DIM,
        )
        inner = tk.Frame(menu, bg=PANEL_BG)
        order = self.settings["research_order"]
        premades = [(key, label) for key, label in RESEARCH_OPTIONS if key in YELLOW_RESEARCH]
        for key, label in premades:
            count = sum(1 for item in order if research_base_key(item) == key)
            full = count >= RESEARCH_COPY_LIMIT
            fg = MUTED if full else (GOLD if key in YELLOW_RESEARCH else FG)
            text = f"{label} ({count}/{RESEARCH_COPY_LIMIT})" if count else label
            tk.Button(
                inner, text=text, anchor="w",
                command=None if full else (lambda k=key: self._pick_premade(k)),
                state="disabled" if full else "normal",
                font=("Segoe UI", 8), bg=PANEL_BG, fg=fg, disabledforeground=MUTED,
                activebackground=PANEL_BTN_ACTIVE, activeforeground=fg,
                relief="flat", bd=0, highlightthickness=0,
                cursor="arrow" if full else "hand2", padx=8, pady=1,
            ).pack(fill="x")
        inner.update_idletasks()
        req_w = max(inner.winfo_reqwidth(), 150)
        req_h = inner.winfo_reqheight()
        host.update_idletasks()
        btn_y = btn.winfo_rooty() - host.winfo_rooty()
        below = host.winfo_height() - (btn_y + btn.winfo_height())
        above = btn_y
        avail = max(40, max(below, above) - 4)
        open_up = req_h > below and above > below
        height = min(req_h, avail)
        if req_h > height:
            canvas = tk.Canvas(
                menu, bg=PANEL_BG, highlightthickness=0, bd=0,
                height=height, width=req_w,
            )
            canvas.pack()
            canvas.create_window((0, 0), window=inner, anchor="nw", width=req_w)
            canvas.configure(scrollregion=(0, 0, req_w, req_h))
            self._premade_canvas = canvas
        else:
            inner.pack(fill="x")
            self._premade_canvas = None
        menu.update_idletasks()
        x = btn.winfo_rootx() - host.winfo_rootx()
        width = menu.winfo_reqwidth()
        if x + width > host.winfo_width():
            x = max(0, host.winfo_width() - width - 2)
        if open_up:
            y = btn_y - menu.winfo_reqheight()
        else:
            y = btn_y + btn.winfo_height()
        menu.place(x=max(0, x), y=max(0, y))
        menu.lift()
        self._premade_popup = menu

    def _pick_premade(self, key):
        self._close_premade_menu()
        self._add_research(key)

    def _add_research(self, key):
        base = research_base_key(key)
        order = self.settings["research_order"]
        limit = RESEARCH_COPY_LIMIT if base in RESEARCH_KEYS else 1
        instance = _research_instance_key(order, base, limit)
        if instance is None:
            if limit > 1:
                self.write_log(
                    f"Research list: {research_label(base, self.settings)} is already on the list twice")
            return
        order.append(instance)
        self._make_order_row(instance)
        self._pack_order_row(instance)
        self._renumber_order_rows(highlight=instance)
        self._commit_research_order()
        self._schedule_unhighlight(instance)
        self.write_log(f"Research list: added {research_label(instance, self.settings)}")
        if getattr(self, "options_frame", None) is not None and self.options_frame.winfo_ismapped():
            self.root.after_idle(self._fit_window)

    def _custom_research_key(self, label):
        slug = re.sub(r"[^a-z0-9]+", "_", label.lower()).strip("_")[:40]
        if not slug:
            slug = "research"
        base = f"custom_{slug}"
        custom = self.settings.setdefault("research_custom", {})
        taken = RESEARCH_KEYS | set(custom) | set(self.settings["research_order"])
        key = base
        n = 2
        while key in taken:
            key = f"{base}_{n}"
            n += 1
        return key

    def _add_custom_research(self):
        label = (self.custom_research_var.get() or "").strip()
        if not label:
            return
        lowered = label.lower()
        for key, name in RESEARCH_OPTIONS:
            if name.lower() == lowered or key.replace("_", " ") == lowered:
                self.custom_research_var.set("")
                self._add_research(key)
                return
        custom = self.settings.setdefault("research_custom", {})
        for key, name in custom.items():
            if isinstance(name, str) and name.strip().lower() == lowered:
                self.custom_research_var.set("")
                self._add_research(key)
                return
        key = self._custom_research_key(label)
        custom[key] = label
        self.custom_research_var.set("")
        self._add_research(key)

    def _remove_research_key(self, key):
        order = self.settings["research_order"]
        if key not in order:
            return
        name = research_label(key, self.settings)
        order.remove(key)
        custom = self.settings.setdefault("research_custom", {})
        custom.pop(key, None)
        self._order_rows[key]["row"].destroy()
        del self._order_rows[key]
        self._renumber_order_rows()
        self._commit_research_order()
        self.write_log(f"Research list: removed {name}")
        if getattr(self, "options_frame", None) is not None and self.options_frame.winfo_ismapped():
            self.root.after_idle(self._fit_window)

    def _nudge_research(self, key, delta):
        order = self.settings["research_order"]
        try:
            index = order.index(key)
        except ValueError:
            return
        dest = index + delta
        if not 0 <= dest < len(order):
            return
        order.insert(dest, order.pop(index))
        self._pack_order_row(key)
        self._renumber_order_rows(highlight=key)
        self._commit_research_order()
        self._schedule_unhighlight(key)

    def _order_index_at_y(self, y_root):
        order = self.settings["research_order"]
        if not order:
            return 0
        best, best_dist = 0, 10 ** 9
        for i, key in enumerate(order):
            row = self._order_rows[key]["row"]
            mid = row.winfo_rooty() + row.winfo_height() // 2
            dist = abs(mid - y_root)
            if dist < best_dist:
                best, best_dist = i, dist
        return best

    def _order_drag_start(self, event, key):
        self._drag = {"key": key, "start_y": event.y_root, "active": False}
        self.root.bind("<B1-Motion>", self._order_drag_motion)
        self.root.bind("<ButtonRelease-1>", self._order_drag_end)

    def _order_drag_motion(self, event):
        drag = self._drag
        if not drag:
            return
        if not drag["active"]:
            if abs(event.y_root - drag["start_y"]) < 5:
                return
            drag["active"] = True
            self._row_bg(drag["key"], PANEL_BTN)
        order = self.settings["research_order"]
        key = drag["key"]
        try:
            index = order.index(key)
        except ValueError:
            return
        dest = self._order_index_at_y(event.y_root)
        if dest == index:
            return
        order.insert(dest, order.pop(index))
        self._pack_order_row(key)
        self._renumber_order_rows(highlight=key)
        self.worker.research_order = list(order)

    def _order_drag_end(self, _event=None):
        self.root.unbind("<B1-Motion>")
        self.root.unbind("<ButtonRelease-1>")
        drag = self._drag
        self._drag = None
        if not drag:
            return
        if drag["active"]:
            self._commit_research_order()
            self._schedule_unhighlight(drag["key"])
        else:
            self._row_bg(drag["key"], PANEL_BG)

    def _ensure_icon_ico(self):
        """Window and taskbar icon: the bundled mouse logo, same file the exe uses."""
        bundled = HERE / "icon.ico"
        return bundled if bundled.exists() else None

    def _set_icon(self):
        ico = self._ensure_icon_ico()
        if ico is not None:
            try:
                self.root.iconbitmap(str(ico))
            except tk.TclError:
                pass
        user32 = ctypes.windll.user32
        IMAGE_ICON, LR_LOADFROMFILE = 1, 0x0010
        WM_SETICON, ICON_SMALL, ICON_BIG = 0x0080, 0, 1
        load = user32.LoadImageW
        load.argtypes = [
            wintypes.HINSTANCE, wintypes.LPCWSTR, wintypes.UINT,
            ctypes.c_int, ctypes.c_int, wintypes.UINT,
        ]
        load.restype = wintypes.HANDLE
        send = ctypes.WINFUNCTYPE(
            ctypes.c_ssize_t, wintypes.HWND, wintypes.UINT,
            ctypes.c_size_t, ctypes.c_void_p,
        )(("SendMessageW", user32))
        path = str(ico) if ico is not None else None
        if not path:
            return
        small = int(user32.GetSystemMetrics(49) or 16)  # SM_CXSMICON
        hbig = load(None, path, IMAGE_ICON, 256, 256, LR_LOADFROMFILE)
        hsmall = load(None, path, IMAGE_ICON, small, small, LR_LOADFROMFILE)
        if not hbig and not hsmall:
            return
        self._hicon_big = hbig
        self._hicon_small = hsmall
        hwnds = {self._hwnd(), self.root.winfo_id()}
        for hwnd in hwnds:
            if not hwnd:
                continue
            if hbig:
                send(int(hwnd), WM_SETICON, ICON_BIG, hbig)
            if hsmall:
                send(int(hwnd), WM_SETICON, ICON_SMALL, hsmall)

    def toggle(self, key_id, on=None, log=True):
        if key_id == ALL_TOGGLES_KEY:
            self.turn_selected_on()
            return
        if key_id == ALL_KEY:
            self.turn_all_off()
            return
        name, flag, _ = self.toggles[key_id]
        pressed = on is None
        if on is None:
            on = not flag.is_set()
        if on == flag.is_set():
            return
        if on:
            flag.set()
            if key_id in BATTLE_ICON_KEYS or key_id == DAILIES_KEY:
                self.worker._request_icon_scan()
            if key_id == DAILIES_KEY:
                self.worker._mark_dailies_clocks_now()
            elif key_id == UPGRADES_KEY:
                self.worker._next_upgrade_check = 0.0
                self.worker._next_skill3_click = 0.0
            elif key_id == AUTOPLAY_KEY:
                self.worker._unlock_level_scan()
                self.worker._arm_stuck_first_check()
                self.worker._next_temple_check = 0.0
                if self.worker._empower_until is not None:
                    self.empower_label = self.worker._empower_countdown_label()
        else:
            flag.clear()
            if key_id == AUTOPLAY_KEY:
                self.worker._unlock_level_scan()
        if key_id == TANK_KEY and on:
            self.worker.tank_skip_until = 0.0
            self.settings["tank_skip_until"] = 0.0
            save_settings(self.settings)
            if log:
                self.write_log("Tank: skip cleared")
        if key_id == PIRATE_PRICE_KEY and on:
            self.worker.pirates_price_skip_until = 0.0
            if log:
                self.write_log("Pirate's Price: skip cleared")
        if log:
            self.write_log(f"{name}: {'ON' if on else 'OFF'}")
        self._refresh_toggle(key_id)
        self._refresh_all_button()

    def _any_toggle_on(self):
        return any(flag.is_set() for _, flag, _ in self.toggles.values())

    def _set_all_toggles(self, on, log=True):
        for key_id in TOGGLE_ORDER:
            self.toggle(key_id, on, log=log)

    def turn_selected_on(self):
        members = self._f10_on_members()
        if not members:
            self.write_log(f"{ALL_TOGGLES_NAME}: no buttons selected in Options")
            return
        self._all_on = True
        self._program_on = True
        self._apply_misc_runtime()
        self._paint_misc_enabled()
        self.worker.begin_fresh()
        if self._misc_linked_to_program():
            self.write_log("Miscellaneous options ON")
        if self._misc_feature_on("startup_check_on"):
            self._apply_misc_runtime()
            self.worker.startup_check_requested.set()
            self.write_log("Startup check")
        battle = False
        for key_id in members:
            if key_id in BATTLE_ICON_FOLDER_KEYS:
                battle = True
                self.toggle(key_id, True, log=False)
            else:
                self.toggle(key_id, True)
        if battle:
            self.write_log("Battle-Icons ON")

    def turn_all_off(self):
        self._all_on = False
        self._program_on = False
        self._apply_misc_runtime()
        self._paint_misc_enabled()
        self.write_log("Everything OFF")
        if self._misc_linked_to_program():
            self.write_log("Miscellaneous options OFF")
        self.worker.abort_work()
        self._set_all_toggles(False, log=False)

    def _pack_toggle_timer_lines(self, clock, mission, show_clock, show_mission):
        """Timers sit under the title, left-aligned in the same column."""
        clock_on = self._widget_packed(clock)
        mission_on = self._widget_packed(mission)
        if clock_on == show_clock and mission_on == show_mission and not getattr(clock, "_timer_inset", None):
            return
        clock._timer_inset = None
        clock.pack_forget()
        mission.pack_forget()
        if show_clock:
            clock.pack(fill="x")
        if show_mission:
            mission.pack(fill="x", pady=(0, 2))
        self.root.after_idle(self._fit_window)

    def _stuck_level_suffix(self):
        """After stop-when-stuck has backed off, show current / stuck-at."""
        if not self.settings.get("autoplay_stuck_on"):
            return ""
        if not getattr(self.worker, "_stuck_reached", False):
            return ""
        try:
            stuck = int(self.settings.get("autoplay_stuck_level") or 0)
        except (TypeError, ValueError):
            return ""
        current = self.campaign_level
        if stuck <= 0 or current is None or int(current) == stuck:
            return ""
        return f"/ {stuck}"

    def _refresh_toggle(self, key_id):
        name, flag, btn = self.toggles[key_id]
        on = flag.is_set()
        hk = self._hotkey_name(key_id)
        suffix = f"  ({hk})" if hk else ""
        if key_id == AUTOPLAY_KEY:
            level_bits = ["Level"]
            if self.settings.get("autoplay_show_level", True) and self.campaign_level is not None:
                level_bits.append(str(self.campaign_level))
            if self.settings.get("autoplay_stop_on"):
                level_bits.append(f"/ {self.settings.get('autoplay_stop_level') or 0}")
            else:
                stuck_sfx = self._stuck_level_suffix()
                if stuck_sfx:
                    level_bits.append(stuck_sfx)
            emp = (self.empower_label or "").lstrip(":")
            if not emp:
                emp = "waiting" if self.settings.get("autoplay_empower_on") else "none"
            self._set_status_line(btn._status_line, name, on, suffix)
            self._set_extra_lines(
                btn,
                [" ".join(level_bits), f"Empower: {emp}"],
            )
            self._paint_state_row(btn, on, "gold", btn._clarity_labels)
            self.root.after_idle(self._fit_window)
            return
        if key_id == DAILIES_KEY:
            self._paint_dailies_folder()
            self._paint_battle_icons_folder()
            return
        if key_id in GOLD_TOGGLE_KEYS:
            self._set_status_line(btn._status_line, name, on, suffix)
            self._paint_state_row(btn, on, "gold", btn._clarity_labels)
            return
        extra = ""
        if key_id == MAP_KEY:
            wrap = getattr(self, "_map_toggle_wrap", None)
            if wrap is not None:
                self._set_status_line(self._map_toggle_title, name, on, suffix)
                self._paint_state_row(wrap, on, "feature", wrap._clarity_labels)
                clock, mission, ends, mends, empty = self._map_timer_texts()
                self._map_toggle_clock.configure(text=clock)
                self._map_toggle_mission.configure(text=mission)
                show_on_btn = bool(self.settings.get("show_map_timers", True))
                show_clock = show_on_btn and bool(
                    self.settings.get("accelerated_mapping") or ends > 0)
                show_mission = show_on_btn and bool(
                    self.settings.get("accelerated_map_missions") or mends > 0 or empty)
                self._pack_toggle_timer_lines(
                    self._map_toggle_clock, self._map_toggle_mission,
                    show_clock, show_mission)
            return
        if key_id == RESEARCH_KEY:
            wrap = getattr(self, "_research_toggle_wrap", None)
            if wrap is not None:
                self._set_status_line(self._research_toggle_title, name, on, suffix)
                self._paint_state_row(wrap, on, "feature", wrap._clarity_labels)
                texts = self._research_slot_texts()
                self._research_toggle_clock.configure(text=texts[0])
                self._research_toggle_mission.configure(text=texts[1])
                show = bool(self.settings.get("show_research_timers"))
                self._pack_toggle_timer_lines(
                    self._research_toggle_clock, self._research_toggle_mission,
                    show, show)
            return
        self._set_status_line(btn._status_line, name, on, f"{suffix}{extra}")
        self._paint_state_row(btn, on, "feature", btn._clarity_labels)
        if key_id in BATTLE_ICON_FOLDER_KEYS:
            self._paint_battle_icons_folder()

    def _refresh_all_button(self):
        on_hk = self._hotkey_name(ALL_TOGGLES_KEY)
        off_hk = self._hotkey_name(ALL_KEY)
        on_sfx = f" ({on_hk})" if on_hk else ""
        off_sfx = f" ({off_hk})" if off_hk else ""
        self._on_hotkey_suffix = on_sfx
        self._off_hotkey_suffix = off_sfx
        slider = getattr(self, "_onoff_slider", None)
        if self._clarity_on() and slider is not None:
            self._unpack(getattr(self, "on_btn", None))
            self._unpack(getattr(self, "off_btn", None))
            if not self._widget_packed(slider):
                slider.pack(fill="x", expand=True, padx=2, pady=2)
            self._paint_onoff_slider()
            return
        self._unpack(slider)
        if getattr(self, "on_btn", None):
            if not self._widget_packed(self.on_btn):
                self.on_btn.pack(side="left", fill="x", expand=True, padx=(0, 3))
            self.on_btn._clarity_labels[0].configure(text=f"{ALL_TOGGLES_NAME}{on_sfx}")
            self._paint_state_row(self.on_btn, True, "action_on", self.on_btn._clarity_labels)
        if getattr(self, "off_btn", None):
            if not self._widget_packed(self.off_btn):
                self.off_btn.pack(side="right", fill="x", expand=True, padx=(3, 0))
            self.off_btn._clarity_labels[0].configure(text=f"{ALL_NAME}{off_sfx}")
            self._paint_state_row(self.off_btn, False, "action_off", self.off_btn._clarity_labels)

    def _onoff_slider_click(self, event):
        width = max(event.widget.winfo_width(), 1)
        want_on = event.x >= width / 2
        is_on = bool(getattr(self, "_program_on", False))
        if want_on and not is_on:
            self.turn_selected_on()
        elif not want_on and is_on:
            self.turn_all_off()

    def _paint_onoff_slider(self):
        canvas = getattr(self, "_onoff_slider", None)
        if canvas is None or not self._clarity_on():
            return
        canvas.delete("all")
        width = max(int(canvas.winfo_width()), 1)
        height = max(int(canvas.winfo_height()), 42)
        on = bool(getattr(self, "_program_on", False))
        try:
            canvas.configure(bg=canvas.master.cget("bg"))
        except tk.TclError:
            pass
        radius = 14

        def fill_round(x0, y0, x1, y1, color, square_left=False, square_right=False):
            span = radius * 2
            left = x0 if square_left else x0 + radius
            right = x1 if square_right else x1 - radius
            canvas.create_rectangle(left, y0, right, y1, fill=color, outline=color)
            canvas.create_rectangle(x0, y0 + radius, x1, y1 - radius, fill=color, outline=color)
            if not square_left:
                canvas.create_oval(x0, y0, x0 + span, y0 + span, fill=color, outline=color)
                canvas.create_oval(x0, y1 - span, x0 + span, y1, fill=color, outline=color)
            if not square_right:
                canvas.create_oval(x1 - span, y0, x1, y0 + span, fill=color, outline=color)
                canvas.create_oval(x1 - span, y1 - span, x1, y1, fill=color, outline=color)

        fill_round(0, 0, width, height, PANEL_BTN)
        mid = width / 2
        if on:
            fill_round(mid, 0, width, height, GREEN, square_left=True)
        else:
            fill_round(0, 0, mid, height, RED, square_right=True)
        off_text = f"OFF{getattr(self, '_off_hotkey_suffix', '')}"
        on_text = f"ON{getattr(self, '_on_hotkey_suffix', '')}"
        canvas.create_text(
            width * 0.25, height / 2, text=off_text,
            fill="#ffffff" if not on else FG, font=("Segoe UI", 11, "bold"),
        )
        canvas.create_text(
            width * 0.75, height / 2, text=on_text,
            fill="#ffffff" if on else FG, font=("Segoe UI", 11, "bold"),
        )

    def toggle_advanced_logging(self):
        self.advanced_logging = not self.advanced_logging
        self.worker.advanced_logging = self.advanced_logging
        self.settings["advanced_logging"] = self.advanced_logging
        save_settings(self.settings)
        self._refresh_advanced_button()
        self.write_log(f"Show current action: {'ON' if self.advanced_logging else 'OFF'}")

    def toggle_debug_logging(self):
        self.debug_logging = not self.debug_logging
        self.worker.debug_logging = self.debug_logging
        self.settings["debug_logging"] = self.debug_logging
        save_settings(self.settings)
        self._refresh_debug_button()
        self.write_log(f"Debug/Logging: {'ON' if self.debug_logging else 'OFF'}")

    def _on_status_configure(self, event):
        wrap = max(120, int(event.width) - 4)
        if int(self.status_label.cget("wraplength") or 0) != wrap:
            self.status_label.configure(wraplength=wrap)

    def _show_status_line(self, show):
        if show and not self.settings.get("simplified_view"):
            if not self.status_label.winfo_ismapped():
                self.status_label.pack(
                    fill="x", padx=10, pady=(2, 8), after=self.advanced_btn)
        else:
            self.status_var.set("")
            self.status_label.pack_forget()
        self.root.after_idle(self._fit_window)

    def toggle_debug_buttons(self):
        if not self.settings.get("show_debug_buttons"):
            return
        if self.info.winfo_ismapped():
            self.info.pack_forget()
            self.debug_buttons_btn.configure(text="Debug buttons  \u25b8")
        else:
            self.info.pack(fill="x", padx=10, pady=(0, 4), after=self.debug_buttons_btn)
            self.debug_buttons_btn.configure(text="Debug buttons  \u25be")
        self.root.after_idle(self._fit_window)

    def _widget_packed(self, widget):
        if widget is None:
            return False
        try:
            widget.pack_info()
            return True
        except tk.TclError:
            return False

    def _unpack(self, widget):
        if widget is None:
            return
        try:
            widget.pack_forget()
        except tk.TclError:
            pass

    def _pack_after(self, widget, after, **kw):
        if widget is None or self._widget_packed(widget):
            return
        if self._widget_packed(after):
            widget.pack(after=after, **kw)
        else:
            widget.pack(**kw)

    def _toggle_btn(self, key_id):
        item = (getattr(self, "toggles", None) or {}).get(key_id)
        return item[2] if item else None

    def _debug_stack_after(self):
        for widget in (
            getattr(self, "info", None),
            getattr(self, "debug_buttons_btn", None),
            getattr(self, "debug_btn", None),
            getattr(self, "status_label", None),
            getattr(self, "advanced_btn", None),
            getattr(self, "_onoff_row", None),
        ):
            if self._widget_packed(widget):
                return widget
        return getattr(self, "_onoff_row", None)

    def _debug_log_after(self):
        return self._debug_stack_after()

    def _apply_show_debug_buttons(self):
        show = bool(self.settings.get("show_debug_buttons", False))
        btn = getattr(self, "debug_buttons_btn", None)
        info = getattr(self, "info", None)
        if btn is None:
            return
        if show:
            if not self._widget_packed(btn):
                after = getattr(self, "debug_btn", None)
                if not self._widget_packed(after):
                    after = getattr(self, "status_label", None)
                if not self._widget_packed(after):
                    after = getattr(self, "advanced_btn", None)
                if not self._widget_packed(after):
                    after = getattr(self, "_onoff_row", None)
                self._pack_after(btn, after, fill="x", padx=10, pady=(0, 3))
        else:
            self._unpack(info)
            btn.configure(text="Debug buttons  \u25b8")
            self._unpack(btn)
            log = getattr(self, "log_frame", None)
            if self._widget_packed(log):
                log.pack(
                    fill="both", expand=True, padx=10, pady=(4, 12),
                    after=self._debug_log_after())
        self.root.after_idle(self._fit_window)

    def _hide_simplified_widgets(self):
        frame = getattr(self, "battle_icons_frame", None)
        self._unpack(frame)
        self._battle_icons_open = False
        self._paint_battle_icons_folder()
        status = getattr(self, "status_label", None)
        if status is not None:
            self.status_var.set("")
        self._unpack(status)
        self._unpack(getattr(self, "log_frame", None))
        for widget in (
            getattr(self, "battle_icons_btn", None),
            self._toggle_btn(UPGRADES_KEY),
            getattr(self, "advanced_btn", None),
        ):
            self._unpack(widget)
        debug = getattr(self, "debug_btn", None)
        if self._widget_packed(debug):
            self._unpack(debug)
        self._pack_after(
            debug, getattr(self, "_onoff_row", None),
            fill="x", padx=10, pady=(0, 3),
        )

    def _show_simplified_widgets(self):
        battle = getattr(self, "battle_icons_btn", None)
        autoplay = self._toggle_btn(AUTOPLAY_KEY)
        self._pack_after(battle, autoplay, fill="x", padx=10, pady=3)
        after_upgrades = battle if self._widget_packed(battle) else autoplay
        self._pack_after(
            self._toggle_btn(UPGRADES_KEY), after_upgrades, fill="x", padx=10, pady=3)
        self._pack_after(
            getattr(self, "advanced_btn", None),
            getattr(self, "_onoff_row", None),
            fill="x", padx=10, pady=(0, 3),
        )
        self._pack_after(
            getattr(self, "debug_btn", None),
            getattr(self, "advanced_btn", None),
            fill="x", padx=10, pady=(0, 3),
        )
        if hasattr(self, "advanced_btn"):
            self._refresh_advanced_button()
        if hasattr(self, "debug_btn"):
            self._refresh_debug_button()

    def _apply_simplified_view(self):
        if bool(self.settings.get("simplified_view", False)):
            self._hide_simplified_widgets()
        else:
            self._show_simplified_widgets()
        self._apply_show_debug_buttons()
        if hasattr(self, "debug_btn"):
            self._refresh_debug_button()
        self.root.after_idle(self._fit_window)

    def _show_debug_panel(self, show):
        if show:
            if not self.log_frame.winfo_ismapped():
                self.log_frame.pack(
                    fill="both", expand=True, padx=10, pady=(4, 12),
                    after=self._debug_log_after())
        else:
            self.log_frame.pack_forget()
        self.root.after_idle(self._fit_window)

    def _refresh_advanced_button(self):
        on = self.advanced_logging
        self._set_status_line(
            self.advanced_btn._status_line, "Show current action: ", on, show_state=True)
        self._paint_state_row(self.advanced_btn, on, "feature", self.advanced_btn._clarity_labels)
        if hasattr(self, "status_label"):
            self._show_status_line(on)

    def _refresh_debug_button(self):
        on = self.debug_logging
        self._set_status_line(
            self.debug_btn._status_line, "Debug/Logging: ", on, show_state=True)
        self._paint_state_row(self.debug_btn, on, "feature", self.debug_btn._clarity_labels)
        if hasattr(self, "log"):
            self._show_debug_panel(on)

    def save_screenshot(self):
        img = self.worker.last_image
        if img is None:
            self.write_log("No game screenshot yet (game window not found?)")
            return
        folder = HERE / "debug"
        folder.mkdir(exist_ok=True)
        path = folder / time.strftime("firestone_%Y%m%d_%H%M%S.png")
        img.save(path)
        buttons = upgrades.find_buttons(img)
        node, column = research.pick_tree_node(img)
        self.write_log(
            f"Saved {path.name}: {len(buttons)} upgrade buttons "
            f"({len(upgrades.find_green_upgrades(img))} green), "
            f"Upgrades button {'visible' if upgrades.open_button_visible(img) else 'hidden'}, "
            f"research icon {research.find_research_icon(img, self.worker.research_strictness)}, "
            f"research screen {research.is_research_screen(img)}, "
            f"claims {research.find_claim_buttons(img)}, node {node} of {column}, "
            f"map icon {mapping.find_map_icon(img)}, map screen {mapping.is_map_screen(img)}, "
            f"map claim {mapping.find_claim_button(img)}, okay {mapping.find_okay_button(img)}, "
            f"expedition icon {expedition.find_expedition_icon(img)}, "
            f"expedition screen {expedition.is_expedition_screen(img)}, "
            f"expedition claim {expedition.find_claim_button(img)}, "
            f"expedition start {expedition.find_start_button(img)}, "
            f"guardian icon {guardian.find_guardian_icon(img, self.worker.guardian_icon_mode, self.worker.guardian_icon_path)}, "
            f"guardian train {guardian.find_train_button(img)}, "
            f"engineer icon {engineer.find_engineer_icon(img)}, "
            f"engineer claim {engineer.find_claim_button(img)}, "
            f"tank icon {tank.find_tank_icon(img)}, "
            f"tank claim {tank.find_claim_button(img)}, "
            f"awaken icon {awaken.find_awaken_icon(img)}, "
            f"awaken button {awaken.find_awaken_button(img)}, "
            f"pickaxe icon {pickaxe.find_pickaxe_icon(img)}, "
            f"pickaxe claim {pickaxe.find_claim_button(img)}"
        )

    def write_log(self, text, collapse=None):
        if not self.debug_logging:
            return
        stamp = time.strftime("%H:%M:%S")
        self.log.configure(state="normal")
        if collapse in ("skill3", "autoplay"):
            if not self._log_heartbeat:
                self._log_heartbeat = True
                self._log_skill3_count = 0
                self._log_autoplay_count = 0
                replace = False
            else:
                replace = True
            if collapse == "skill3":
                self._log_skill3_count += 1
                shown = f"{text} ({self._log_skill3_count}x)"
            else:
                self._log_autoplay_count += 1
                shown = f"{text} ({self._log_autoplay_count}x)"
            line = f"{stamp}  {shown}\n"
            if replace:
                last_start = self.log.index("end-2l")
                self.log.delete(last_start, "end-1c")
                self.log.insert(last_start, line)
            else:
                self.log.insert("end", line)
                lines = int(self.log.index("end-1c").split(".")[0])
                if lines > MAX_LOG_LINES:
                    self.log.delete("1.0", f"{lines - MAX_LOG_LINES}.0")
            self._log_repeat_text = None
            self._log_repeat_count = 0
        elif text == self._log_repeat_text:
            self._log_heartbeat = False
            self._log_repeat_count += 1
            line = f"{stamp}  {text} ({self._log_repeat_count})\n"
            last_start = self.log.index("end-2l")
            self.log.delete(last_start, "end-1c")
            self.log.insert(last_start, line)
        else:
            self._log_heartbeat = False
            self._log_repeat_text = text
            self._log_repeat_count = 1
            self.log.insert("end", f"{stamp}  {text}\n")
            lines = int(self.log.index("end-1c").split(".")[0])
            if lines > MAX_LOG_LINES:
                self.log.delete("1.0", f"{lines - MAX_LOG_LINES}.0")
        self.log.see("end")
        self.log.configure(state="disabled")

    def pump(self):
        try:
            while True:
                kind, value = self.events.get_nowait()
                if kind == "status":
                    if self.advanced_logging:
                        if value != self.status_var.get():
                            self.status_var.set(value)
                            self.root.after_idle(self._fit_window)
                        if value != self.last_status:
                            self.write_log(value)
                    self.last_status = value
                elif kind == "click":
                    if self.advanced_logging:
                        if value != self.status_var.get():
                            self.status_var.set(value)
                            self.root.after_idle(self._fit_window)
                        self.write_log(value)
                    self.last_status = None
                elif kind == "research":
                    self.write_log(f"Research: {value}")
                    self.last_status = None
                elif kind == "toggle":
                    self.toggle(value)
                elif kind == "log":
                    self.write_log(value)
                elif kind == "log_skill3":
                    self.write_log(value, collapse="skill3")
                elif kind == "log_autoplay":
                    self.write_log(value, collapse="autoplay")
                elif kind == "level":
                    self.campaign_level = value
                    self._refresh_toggle(AUTOPLAY_KEY)
                elif kind == "empower":
                    self.empower_label = value
                    self._refresh_toggle(AUTOPLAY_KEY)
                elif kind == "stop_level":
                    self._apply_stop_level(value)
                elif kind == "stuck_level":
                    self._apply_stuck_level(value)
                elif kind == "tank_skip":
                    self.settings["tank_skip_until"] = value
                    save_settings(self.settings)
                elif kind == "research_slots":
                    self.settings["research_slots"] = value
                    save_settings(self.settings)
                    self._refresh_accel_label()
                elif kind == "map_timer":
                    try:
                        ends = float(value or 0)
                    except (TypeError, ValueError):
                        ends = 0.0
                    self.settings["map_accel_ends_at"] = ends
                    save_settings(self.settings)
                    self._refresh_map_accel_label()
                elif kind == "map_mission_timer":
                    try:
                        ends = float(value or 0)
                    except (TypeError, ValueError):
                        ends = 0.0
                    self.settings["map_mission_ends_at"] = ends
                    save_settings(self.settings)
                    self._refresh_map_accel_label()
                elif kind == "accel":
                    self.write_log(value)
        except queue.Empty:
            pass
        self.root.after(100, self.pump)

    def close(self):
        self._hide_tooltip()
        self._end_intro()
        try:
            if getattr(self, "_skill3_every_seconds", None) is not None:
                self._skill3_options_changed()
            if getattr(self, "_icon_scan_p1_seconds", None) is not None:
                self._gameplay_scan_options_changed()
            if getattr(self, "_dailies_at", None) is not None:
                self._dailies_options_changed()
            self.settings["window_x"] = int(self.root.winfo_x())
            self.settings["window_y"] = int(self.root.winfo_y())
            save_settings(self.settings)
        except (tk.TclError, OSError, TypeError, ValueError):
            pass
        self.worker.stopped.set()
        if self.hotkey is not None:
            self.hotkey.stop()
        self.root.destroy()


def main():
    capture.enable_dpi_awareness()
    try:
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(
            "firestone.helper.dist" if _dist_edition() else "firestone.helper")
    except (AttributeError, OSError):
        pass
    apply_palette(True)
    root = tk.Tk()
    App(root)
    root.mainloop()


if __name__ == "__main__":
    main()
