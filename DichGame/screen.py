"""Dò từng ô chữ trên cả màn hình game."""
from concurrent.futures import ThreadPoolExecutor

import pytesseract
from PIL import Image, ImageChops, ImageFilter, ImageOps

import core
import winocr_native

CJK = ("ja", "zh-CN")
VOWELS = set("aeiouyAEIOUY")


def _light_text(gray):
    """Làm nổi chữ sáng trên nền tối hơn xung quanh."""
    diff = ImageChops.subtract(gray, gray.filter(ImageFilter.BoxBlur(15)))
    return ImageOps.invert(diff.point(lambda p: min(255, p * 3)))


def _read(img, lang, config, scale):
    data = pytesseract.image_to_data(
        img, lang=lang, config=config, timeout=20, output_type=pytesseract.Output.DICT)
    lines = {}
    for i, word in enumerate(data["text"]):
        word = word.strip().strip("|[]_‘’")
        conf = float(data["conf"][i])
        if conf < 50 or not any(c.isalnum() for c in word):
            continue
        key = tuple(data[k][i] for k in ("block_num", "par_num", "line_num"))
        x, y = data["left"][i] / scale, data["top"][i] / scale
        box = (x, y, x + data["width"][i] / scale, y + data["height"][i] / scale)
        lines.setdefault(key, []).append((word, conf, box))
    return [_line(words) for words in lines.values()]


def _line(words):
    letters = sum(len(w) for w, _, _ in words)
    boxes = [b for _, _, b in words]
    heights = sorted(b[3] - b[1] for b in boxes)
    return {
        "words": [w for w, _, _ in words],
        "conf": sum(len(w) * c for w, c, _ in words) / letters,
        "box": union(boxes),
        "h": heights[len(heights) // 2],
    }


def union(boxes):
    a, b, c, d = zip(*boxes)
    return (min(a), min(b), max(c), max(d))


def overlap(a, b):
    """Phần chồng nhau so với khung nhỏ hơn (0..1)."""
    w = min(a[2], b[2]) - max(a[0], b[0])
    h = min(a[3], b[3]) - max(a[1], b[1])
    if w <= 0 or h <= 0:
        return 0.0
    smaller = min((a[2] - a[0]) * (a[3] - a[1]), (b[2] - b[0]) * (b[3] - b[1]))
    return w * h / max(smaller, 1)


def _is_text(line, source):
    """Loại hình nền bị đọc nhầm thành chữ."""
    joined = "".join(line["words"])
    letters = sum(c.isalpha() for c in joined)
    if line["conf"] < 65 or line["h"] < 6:
        return False
    if source in CJK or source == "ko":
        return letters >= 2
    if letters < 3 or letters < len(joined) * 0.6:
        return False
    if source == "en" and not any(len(w) >= 3 and VOWELS & set(w) for w in line["words"]):
        return False
    return len(line["words"]) > 1 or (line["conf"] >= 80 and letters >= 4)


def merge_passes(candidates, source):
    """Nhiều lượt đọc trùng nhau: giữ bản đọc được nhiều và chắc hơn."""
    good = [c for c in candidates if _is_text(c, source)]
    good.sort(key=lambda c: len("".join(c["words"])) * c["conf"] ** 2, reverse=True)
    kept = []
    for c in good:
        if all(overlap(c["box"], k["box"]) < 0.35 for k in kept):
            kept.append(c)
    return kept


def group_blocks(lines, source="en"):
    """Ghép các dòng sát nhau, thẳng hàng thành một ô chữ."""
    blocks = []
    for line in sorted(lines, key=lambda l: (l["box"][1], l["box"][0])):
        x0, y0, x1, _ = line["box"]
        for block in blocks:
            last = block[-1]
            h = min(line["h"], last["h"])
            lx0, _, lx1, ly1 = last["box"]
            if (-0.5 * h <= y0 - ly1 <= 0.65 * h
                    and max(line["h"], last["h"]) <= 1.35 * h
                    and (abs(x0 - lx0) < 1.5 * h or abs((x0 + x1) - (lx0 + lx1)) < 2 * h)):
                block.append(line)
                break
        else:
            blocks.append([line])
    sep = "" if source in CJK else " "
    result = []
    for block in blocks:
        text = sep.join(sep.join(l["words"]) for l in block)
        result.append({
            "text": text,
            "box": [round(v) for v in union([l["box"] for l in block])],
            "h": round(sum(l["h"] for l in block) / len(block)),
            "conf": min(l["conf"] for l in block),
        })
    return result


def detect_blocks(img, source="en"):
    """Trả về danh sách ô chữ, toạ độ tính theo ảnh gốc."""
    fast_scale = min(2.0, winocr_native.MAX_SIDE / max(img.size))
    fast = img.resize((int(img.width * fast_scale), int(img.height * fast_scale)),
                      Image.BICUBIC)
    lines = winocr_native.read(fast, source, fast_scale)
    if lines is not None:
        return group_blocks(merge_passes(lines, source), source)
    lang = core.OCR_LANG.get(source, "eng")
    scale = 1.5 if img.width <= 2000 else 1.0
    gray = img.convert("L")
    gray = gray.resize((int(gray.width * scale), int(gray.height * scale)), Image.BICUBIC)
    passes = [
        (gray, "--psm 11"),                              # chữ rời: nút, tiêu đề
        (gray, "--psm 3 -c thresholding_method=2"),      # đoạn văn trên nền sáng tối lẫn lộn
        (_light_text(gray), "--psm 11"),                 # chữ sáng trên nền màu
    ]
    with ThreadPoolExecutor(len(passes)) as pool:
        found = pool.map(lambda p: _read(p[0], lang, p[1], scale), passes)
        candidates = [line for lines in found for line in lines]
    return group_blocks(merge_passes(candidates, source), source)


LOCK = 0.03  # đổi ít hơn: khoá ô chữ
GONE = 0.15  # đổi nhiều hơn: coi như chữ cũ không còn


class BlockTracker:
    """Giữ ô chữ đứng yên giữa các lần đọc, tránh nhấp nháy và dịch lại."""

    def __init__(self):
        self.items = []

    def update(self, blocks, frame=None):
        """frame: ảnh xám của lần đọc này, dùng để khoá ô chữ khi hình không đổi."""
        old, new, blocks = list(self.items), [], list(blocks)
        if frame is not None:
            for o in list(old):
                if o in self.visible() and _changed(o, frame) < LOCK and not _grown(o, blocks):
                    # hình dưới ô chữ y nguyên: giữ đúng chữ và chỗ cũ
                    old.remove(o)
                    blocks = [b for b in blocks if overlap(o["box"], b["box"]) <= 0.3]
                    new.append(dict(o, seen=o["seen"] + 1, missed=0))
        for block in blocks:
            match = next((o for o in old if overlap(o["box"], block["box"]) > 0.5
                          and _same_text(o["text"], block["text"])), None)
            if match:
                old.remove(match)
                seen = match["seen"] + 1
                # bản mới không rõ hơn hẳn hoặc dài hơn hẳn thì giữ chữ cũ
                if not (block["conf"] > match["conf"] + 5
                        or len(block["text"]) > len(match["text"]) * 1.15):
                    block = dict(block, text=match["text"], conf=match["conf"])
                # khung rung vài pixel thì giữ nguyên chỗ cũ
                if not core.moved(match["box"], block["box"], 8):
                    block = dict(block, box=match["box"], h=match["h"])
                new.append(dict(block, seen=seen, missed=0))
            else:
                new.append(dict(block, seen=1, missed=0))
            if frame is not None:
                new[-1]["pix"] = frame.crop(new[-1]["box"])
        # ô đọc hụt 1-2 lần thì giữ tạm, trừ khi đã có ô khác đè chỗ đó
        for o in old:
            if frame is not None and _changed(o, frame) > GONE:
                continue  # chữ ở đó đã biến mất
            if o["missed"] < 2 and all(overlap(o["box"], n["box"]) < 0.2 for n in new):
                new.append(dict(o, missed=o["missed"] + 1))
        self.items = new
        return self.visible()

    def visible(self):
        # chữ chắc chắn hiện ngay, chữ mờ phải thấy 2 lần
        return [i for i in self.items if i["seen"] >= 2 or i["conf"] >= 80]

    def pending(self):
        """Còn ô đang chờ đọc lại để xác nhận."""
        return any(i["seen"] < 2 and i["conf"] < 80 for i in self.items)


def _changed(item, frame):
    """Tỉ lệ điểm ảnh dưới ô chữ đã đổi (0..1)."""
    if "pix" not in item:
        return 1.0 if frame is None else 0.1
    diff = ImageChops.difference(item["pix"], frame.crop(item["box"]))
    mask = diff.point(lambda p: 255 if p > 40 else 0)
    return mask.histogram()[255] / max(mask.width * mask.height, 1)


def _area(box):
    return (box[2] - box[0]) * (box[3] - box[1])


def _grown(item, blocks):
    """Chữ đang hiện dần: có ô mới trùm lên, dài hơn và rộng hơn."""
    return any(overlap(item["box"], b["box"]) > 0.5
               and len(b["text"]) > len(item["text"]) * 1.15
               and _area(b["box"]) > _area(item["box"]) * 1.15 for b in blocks)


def _same_text(a, b):
    digits = lambda t: [c for c in t if c.isdigit()]
    return digits(a) == digits(b) and core.similar(a, b) >= 0.85
