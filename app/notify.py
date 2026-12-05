"""Strict template match of stacked battle icons in the left column.

Templates are the inner logos only (no round button, no red pip). Those
bits change; the pyramid / map square / research gem / hat art does not.
"""

import sys
from functools import lru_cache
from pathlib import Path

import numpy as np
from PIL import Image

def _resource_root() -> Path:
    """Frozen bundle root, or the repo root when the source lives in app/."""
    meipass = getattr(sys, "_MEIPASS", None)
    if meipass:
        return Path(meipass)
    return Path(__file__).resolve().parent.parent


HERE = _resource_root()
TEMPLATES = HERE / "templates"

# Stacked battle-icon column on the 1280x800 battle screen.
NOTIFY_AREA = (15, 215, 70, 470)
SCALES = (0.9, 1.0, 1.1)
MATCH_MIN = {
    "expedition": 0.80,
    "map": 0.80,
    "research": 0.80,
    "guardian": 0.80,
    "engineer": 0.80,
    "tank": 0.80,
    "awaken": 0.90,
    "pickaxe": 0.90,
    "quest_log": 0.80,
    "swords": 0.80,
    "chaos_rift": 0.80,
    "chaos_rift_orb": 0.80,
    "chaos_rift_market": 0.80,
    "blessing": 0.80,
    "tome": 0.80,
    "alchemy": 0.80,
    "scarab_chest": 0.80,
    "oracle_gift": 0.80,
    "oracle": 0.80,
    "pirates_price": 0.80,
    "temple": 0.80,
    "daily_battle": 0.80,
    "daily_calendar": 0.80,
    "daily_gift": 0.80,
    "daily_scarab": 0.80,
    "daily_scarab_token": 0.80,
    "daily_chest": 0.80,
    "daily_beer": 0.80,
    "daily_meteorite": 0.80,
    "daily_crystal": 0.80,
    "startup_beer": 0.80,
    "startup_swords": 0.80,
    "startup_crystal": 0.80,
    "startup_guardian": 0.80,
    "startup_meteorite": 0.80,
    "startup_alchemy": 0.80,
    "startup_moon": 0.80,
    "startup_pharaoh": 0.80,
    "upgrades_arrow": 0.55,
    "map_mission_free": 0.65,
    "scarab_play_token_purple": 0.80,
}
_LAST_SCORE = {}
USE_VECTORING = False


def set_use_vectoring(on):
    global USE_VECTORING
    USE_VECTORING = bool(on)


@lru_cache(maxsize=64)
def _template(name):
    path = TEMPLATES / f"{name}.png"
    return np.asarray(Image.open(path).convert("RGB"), dtype=np.float32)


def _resize(tmpl, scale):
    th, tw = tmpl.shape[:2]
    h, w = max(8, round(th * scale)), max(8, round(tw * scale))
    if (h, w) == (th, tw):
        return tmpl
    im = Image.fromarray(np.clip(tmpl, 0, 255).astype(np.uint8))
    return np.asarray(im.resize((w, h), Image.LANCZOS), dtype=np.float32)


def _ncc(win, tmpl):
    w0 = win - win.mean()
    t = tmpl - tmpl.mean()
    den = (np.sqrt(np.square(w0).sum()) * np.sqrt(np.square(t).sum())) + 1e-6
    return float(np.dot(w0.reshape(-1), t.reshape(-1)) / den)


def _ncc_at(hay, tmpl, t_flat, t_norm, x, y):
    win = hay[y:y + tmpl.shape[0], x:x + tmpl.shape[1]]
    w0 = win - win.mean()
    return float(np.dot(w0.reshape(-1), t_flat) / ((np.sqrt(np.square(w0).sum()) + 1e-6) * t_norm))


def _ncc_refine(hay, tmpl, t_flat, t_norm, best_s, best_xy, step):
    th, tw = tmpl.shape[:2]
    h, w = hay.shape[:2]
    x0, y0 = best_xy
    for y in range(max(0, y0 - step), min(h - th + 1, y0 + step + 1)):
        for x in range(max(0, x0 - step), min(w - tw + 1, x0 + step + 1)):
            s = _ncc_at(hay, tmpl, t_flat, t_norm, x, y)
            if s > best_s:
                best_s, best_xy = s, (x, y)
    return best_s, best_xy


def _ncc_best_loop(hay, tmpl, step=2):
    th, tw = tmpl.shape[:2]
    h, w = hay.shape[:2]
    if h < th or w < tw:
        return -1.0, None
    t = tmpl - tmpl.mean()
    t_norm = float(np.sqrt(np.square(t).sum())) + 1e-6
    t_flat = t.reshape(-1)
    best_s, best_xy = -1.0, None
    for y in range(0, h - th + 1, step):
        for x in range(0, w - tw + 1, step):
            s = _ncc_at(hay, tmpl, t_flat, t_norm, x, y)
            if s > best_s:
                best_s, best_xy = s, (x, y)
    if best_xy is None:
        return best_s, None
    return _ncc_refine(hay, tmpl, t_flat, t_norm, best_s, best_xy, step)


def _ncc_best_vector(hay, tmpl, step=2):
    th, tw = tmpl.shape[:2]
    h, w = hay.shape[:2]
    c = hay.shape[2] if hay.ndim == 3 else 1
    if h < th or w < tw:
        return -1.0, None
    t = tmpl - tmpl.mean()
    t_norm = float(np.sqrt(np.square(t).sum())) + 1e-6
    t_flat = t.reshape(-1)
    win_shape = (th, tw, c) if hay.ndim == 3 else (th, tw)
    views = np.lib.stride_tricks.sliding_window_view(hay, win_shape)
    if hay.ndim == 3:
        views = views[:, :, 0]
    views = views[::step, ::step]
    w0 = views - views.mean(axis=tuple(range(2, views.ndim)), keepdims=True)
    axes = tuple(range(2, w0.ndim))
    w_norm = np.sqrt(np.square(w0).sum(axis=axes)) + 1e-6
    scores = (w0 * t).sum(axis=axes) / (w_norm * t_norm)
    iy, ix = np.unravel_index(int(np.argmax(scores)), scores.shape)
    best_s = float(scores[iy, ix])
    best_xy = (int(ix) * step, int(iy) * step)
    return _ncc_refine(hay, tmpl, t_flat, t_norm, best_s, best_xy, step)


def _ncc_best(hay, tmpl, step=2):
    """Peak normalized RGB correlation of tmpl inside hay. Returns (score, (x, y))."""
    if USE_VECTORING:
        try:
            return _ncc_best_vector(hay, tmpl, step)
        except Exception:
            return _ncc_best_loop(hay, tmpl, step)
    return _ncc_best_loop(hay, tmpl, step)


def last_score(name):
    return _LAST_SCORE.get(name)


def _mean_rgb(arr):
    return arr.reshape(-1, arr.shape[-1]).mean(axis=0)


def _mean_dist(a, b):
    d = _mean_rgb(a) - _mean_rgb(b)
    return float(np.sqrt(np.dot(d, d)))


def _score_at(hay, tmpl, xy):
    th, tw = tmpl.shape[:2]
    x, y = xy
    if y < 0 or x < 0 or y + th > hay.shape[0] or x + tw > hay.shape[1]:
        return -1.0
    return _ncc(hay[y:y + th, x:x + tw], tmpl)


def find_template(img, name, min_score=None, scales=None, against_others=True):
    """Center of a battle icon matching templates/<name>.png, or None.

    Only the inner logo is compared. Hits must sit in the stacked column.
    against_others drops a hit when a different template scores higher on the
    same patch (used by map and expedition). Guardian, Engineer, Tank,
    Awaken, Pickaxe, Quest log, Swords, Chaos Rift, Blessing, and Tome use their own png only.
    """
    try:
        tmpl0 = _template(name)
    except FileNotFoundError:
        return None
    if min_score is None:
        min_score = MATCH_MIN.get(name, 0.80)
    if scales is None:
        scales = SCALES
    x0, y0, x1, y1 = NOTIFY_AREA
    hay = np.asarray(img.convert("RGB").crop((x0, y0, x1, y1)), dtype=np.float32)
    best_s, best_pt, best_xy, best_tmpl = -1.0, None, None, None
    for scale in scales:
        tmpl = _resize(tmpl0, scale)
        score, xy = _ncc_best(hay, tmpl)
        if xy is None:
            continue
        th, tw = tmpl.shape[:2]
        cx = x0 + xy[0] + tw // 2
        cy = y0 + xy[1] + th // 2
        if score > best_s:
            best_s, best_pt, best_xy, best_tmpl = score, (cx, cy), xy, tmpl
    _LAST_SCORE[name] = best_s
    if best_pt is None or best_s < min_score:
        return None
    th, tw = best_tmpl.shape[:2]
    patch = hay[best_xy[1]:best_xy[1] + th, best_xy[0]:best_xy[0] + tw]
    if name in ("guardian", "engineer", "tank", "awaken", "pickaxe", "quest_log", "swords", "chaos_rift", "chaos_rift_market", "blessing", "tome", "alchemy", "scarab_chest", "oracle_gift", "oracle", "pirates_price") and _mean_dist(patch, best_tmpl) > 40:
        return None
    if against_others:
        def _ncc_named(other):
            try:
                arr = _template(other)
            except FileNotFoundError:
                return -1.0
            other_img = Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8)).resize(
                (tw, th), Image.LANCZOS)
            return _ncc(patch, np.asarray(other_img, dtype=np.float32))

        others = [
            n for n in MATCH_MIN if n != name
            and not n.startswith("startup_")
            and not n.startswith("daily_")
            and n not in ("upgrades_arrow", "map_mission_free", "scarab_play_token_purple")
        ]
        if any(_ncc_named(n) > best_s for n in others):
            return None
    return best_pt


def _fit_scales(th, tw, hay_h, hay_w):
    """Scales that keep a picture inside the battle-icon column."""
    if th < 1 or tw < 1 or hay_h < 8 or hay_w < 8:
        return ()
    fit = min((hay_w - 1) / float(tw), (hay_h - 1) / float(th), 1.0)
    if fit <= 0:
        return ()
    scales = []
    for mul in (0.85, 1.0, 1.15):
        scale = fit * mul
        height = max(8, round(th * scale))
        width = max(8, round(tw * scale))
        if height <= hay_h and width <= hay_w:
            scales.append(scale)
    return tuple(scales)


def find_file(img, path, name="guardian", min_score=0.80):
    """Center of an image file in the left battle-icon column, or None.

    A picture larger than the column is scaled down so it can still match.
    """
    if not path:
        _LAST_SCORE[name] = -1.0
        return None
        try:
            with Image.open(path) as opened:
                tmpl0 = np.array(opened.convert("RGB"), dtype=np.float32, copy=True)
        except (OSError, ValueError):
            _LAST_SCORE[name] = -1.0
            return None
    x0, y0, x1, y1 = NOTIFY_AREA
    hay = np.asarray(img.convert("RGB").crop((x0, y0, x1, y1)), dtype=np.float32)
    scales = _fit_scales(tmpl0.shape[0], tmpl0.shape[1], hay.shape[0], hay.shape[1])
    best_s, best_pt, best_xy, best_tmpl = -1.0, None, None, None
    for scale in scales:
        tmpl = _resize(tmpl0, scale)
        score, xy = _ncc_best(hay, tmpl)
        if xy is None:
            continue
        th, tw = tmpl.shape[:2]
        cx = x0 + xy[0] + tw // 2
        cy = y0 + xy[1] + th // 2
        if score > best_s:
            best_s, best_pt, best_xy, best_tmpl = score, (cx, cy), xy, tmpl
    _LAST_SCORE[name] = best_s
    if best_pt is None or best_s < min_score or best_tmpl is None or best_xy is None:
        return None
    th, tw = best_tmpl.shape[:2]
    patch = hay[best_xy[1]:best_xy[1] + th, best_xy[0]:best_xy[0] + tw]
    if _mean_dist(patch, best_tmpl) > 40:
        return None
    return best_pt


def find_in_area(img, name, area, min_score=None, scales=None, step=3):
    """Center of templates/<name>.png inside area, or None."""
    try:
        tmpl0 = _template(name)
    except FileNotFoundError:
        return None
    if min_score is None:
        min_score = MATCH_MIN.get(name, 0.80)
    if scales is None:
        scales = SCALES
    x0, y0, x1, y1 = (int(v) for v in area)
    x0 = max(0, x0)
    y0 = max(0, y0)
    x1 = min(img.width, x1)
    y1 = min(img.height, y1)
    if x1 <= x0 or y1 <= y0:
        return None
    hay = np.asarray(img.convert("RGB").crop((x0, y0, x1, y1)), dtype=np.float32)
    best_s, best_pt = -1.0, None
    for scale in scales:
        tmpl = _resize(tmpl0, scale)
        score, xy = _ncc_best(hay, tmpl, step=step)
        if xy is None:
            continue
        th, tw = tmpl.shape[:2]
        cx = x0 + xy[0] + tw // 2
        cy = y0 + xy[1] + th // 2
        if score > best_s:
            best_s, best_pt = score, (cx, cy)
    _LAST_SCORE[name] = best_s
    if best_pt is None or best_s < min_score:
        return None
    return best_pt


def find_file_in_area(img, path, area, name="map_custom", min_score=0.80, scales=None, step=3):
    """Center of an image file inside area, or None."""
    if not path:
        _LAST_SCORE[name] = -1.0
        return None
    try:
        with Image.open(path) as opened:
            tmpl0 = np.asarray(opened.convert("RGB"), dtype=np.float32)
    except (OSError, ValueError):
        _LAST_SCORE[name] = -1.0
        return None
    if scales is None:
        scales = SCALES
    x0, y0, x1, y1 = (int(v) for v in area)
    x0 = max(0, x0)
    y0 = max(0, y0)
    x1 = min(img.width, x1)
    y1 = min(img.height, y1)
    if x1 <= x0 or y1 <= y0:
        _LAST_SCORE[name] = -1.0
        return None
    hay = np.asarray(img.convert("RGB").crop((x0, y0, x1, y1)), dtype=np.float32)
    best_s, best_pt = -1.0, None
    for scale in scales:
        tmpl = _resize(tmpl0, scale)
        score, xy = _ncc_best(hay, tmpl, step=step)
        if xy is None:
            continue
        th, tw = tmpl.shape[:2]
        cx = x0 + xy[0] + tw // 2
        cy = y0 + xy[1] + th // 2
        if score > best_s:
            best_s, best_pt = score, (cx, cy)
    _LAST_SCORE[name] = best_s
    if best_pt is None or best_s < min_score:
        return None
    return best_pt
