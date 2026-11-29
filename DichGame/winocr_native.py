"""Bộ nhận dạng chữ có sẵn của Windows, nhanh hơn Tesseract. Không dùng được thì trả về None."""
import asyncio

TAGS = {"en": "en", "ja": "ja", "ko": "ko", "zh-CN": "zh-Hans-CN"}
MAX_SIDE = 2600  # ảnh lớn hơn có thể bị Windows từ chối

_engines = {}
problem = ""  # lý do phải quay về Tesseract


def _engine(source):
    global problem
    if source not in _engines:
        engine = None
        try:
            if source in TAGS:
                from winrt.windows.globalization import Language
                from winrt.windows.media.ocr import OcrEngine
                engine = OcrEngine.try_create_from_language(Language(TAGS[source]))
                problem = "" if engine else "Windows chưa có gói OCR cho ngôn ngữ này"
        except Exception as e:  # thiếu thư viện hoặc không phải Windows
            problem = f"Không mở được OCR của Windows: {e}"
        _engines[source] = engine
    return _engines[source]


def name(source):
    return "Windows OCR" if _engines.get(source) else "Tesseract"


def read(img, source, scale=1.0):
    """Danh sách dòng chữ (toạ độ chia cho scale), hoặc None nếu không dùng được."""
    global problem
    engine = _engine(source)
    if not engine:
        return None
    try:
        result = _recognize(engine, img)
        lines = []
        for line in result.lines:
            words, boxes = [], []
            for word in line.words:
                r = word.bounding_rect
                words.append(word.text)
                boxes.append((r.x / scale, r.y / scale,
                              (r.x + r.width) / scale, (r.y + r.height) / scale))
            if words:
                x0, y0, x1, y1 = zip(*boxes)
                heights = sorted(b[3] - b[1] for b in boxes)
                lines.append({"words": words, "conf": 90.0, "h": heights[len(heights) // 2],
                              "box": (min(x0), min(y0), max(x1), max(y1))})
        return lines
    except Exception as e:
        problem = f"OCR của Windows bị lỗi: {e}"
        _engines[source] = None
        return None


def _recognize(engine, img):
    from winrt.windows.graphics.imaging import BitmapPixelFormat, SoftwareBitmap
    from winrt.windows.storage.streams import DataWriter

    rgba = img.convert("RGBA")
    writer = DataWriter()
    writer.write_bytes(rgba.tobytes())
    bitmap = SoftwareBitmap.create_copy_from_buffer(
        writer.detach_buffer(), BitmapPixelFormat.RGBA8, rgba.width, rgba.height)

    async def run():
        return await engine.recognize_async(bitmap)

    return asyncio.run(run())
