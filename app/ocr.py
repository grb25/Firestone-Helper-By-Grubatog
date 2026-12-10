"""Text reading with the OCR engine built into Windows 10/11."""

import asyncio

from PIL import Image

try:
    from winrt.windows.graphics.imaging import BitmapPixelFormat, SoftwareBitmap
    from winrt.windows.media.ocr import OcrEngine
    from winrt.windows.storage.streams import DataWriter
    AVAILABLE = True
except ImportError:
    AVAILABLE = False

SCALE = 2   # upscaling makes the small in-game font much more reliable
DIGIT_FIXES = str.maketrans({
    "O": "0", "o": "0", "D": "0", "Q": "0", "q": "4",
    "l": "1", "I": "1", "i": "1", "|": "1",
    "S": "5", "s": "5", "B": "8", "Z": "2", "z": "2",
    "G": "6", "b": "6", "A": "4", "T": "7",
})

def _get_engine():
    # Recreate each call. Caching the engine across asyncio.run() loops
    # makes later reads fail silently after the first success.
    engine = OcrEngine.try_create_from_user_profile_languages()
    if engine is None:
        raise RuntimeError("Windows OCR has no language installed")
    return engine


def _scan(img, area, scale):
    """Run Windows OCR. Returns (x0, y0, scale, raw lines)."""
    if not AVAILABLE:
        raise RuntimeError("Windows OCR packages missing: pip install -r requirements.txt")
    x0, y0, x1, y1 = area
    crop = img.crop(area).convert("RGBA")
    crop = crop.resize((max(1, crop.width * scale), max(1, crop.height * scale)), Image.LANCZOS)
    writer = DataWriter()
    writer.write_bytes(crop.tobytes("raw", "BGRA"))
    bitmap = SoftwareBitmap.create_copy_from_buffer(
        writer.detach_buffer(), BitmapPixelFormat.BGRA8, crop.width, crop.height)
    engine = _get_engine()

    async def recognize():
        return await engine.recognize_async(bitmap)

    return x0, y0, scale, asyncio.run(recognize()).lines


def read_lines(img, area, scale=SCALE):
    """Return [(text, (x0, y0, x1, y1))] for each text line inside area (image coords)."""
    x0, y0, scale, raw_lines = _scan(img, area, scale)
    lines = []
    for line in raw_lines:
        rects = [w.bounding_rect for w in line.words]
        if not rects:
            continue
        lx0 = min(r.x for r in rects) / scale + x0
        ly0 = min(r.y for r in rects) / scale + y0
        lx1 = max(r.x + r.width for r in rects) / scale + x0
        ly1 = max(r.y + r.height for r in rects) / scale + y0
        text = (line.text or "").strip()
        if not text:
            text = " ".join((w.text or "").strip() for w in line.words).strip()
        if not text:
            continue
        lines.append((text, (int(lx0), int(ly0), int(lx1), int(ly1))))
    return lines


def read_word_lines(img, area, scale=SCALE):
    """Return [[(text, (x0, y0, x1, y1)), ...], ...] words grouped by OCR line."""
    x0, y0, scale, raw_lines = _scan(img, area, scale)
    lines = []
    for line in raw_lines:
        words = []
        for w in line.words:
            text = (w.text or "").strip()
            if not text:
                continue
            r = w.bounding_rect
            words.append((text, (
                int(r.x / scale + x0),
                int(r.y / scale + y0),
                int((r.x + r.width) / scale + x0),
                int((r.y + r.height) / scale + y0),
            )))
        if words:
            lines.append(words)
    return lines
