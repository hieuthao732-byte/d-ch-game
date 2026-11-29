"""Dịch Game: dịch lời thoại trên màn hình sang tiếng Việt."""
import ctypes
import os
import queue
import sys
import threading
import time
import tkinter as tk
from tkinter import filedialog, messagebox, ttk
from tkinter import font as tkfont

import core
import screen
import winapi
import winocr_native

WINDOWS = sys.platform == "win32"
LANGS = {"Tiếng Anh": "en", "Tiếng Nhật": "ja", "Tiếng Hàn": "ko", "Tiếng Trung": "zh-CN",
         "Tiếng Việt (chỉ đọc)": "vi"}
VOICES = {"Hoài My (nữ)": "vi-VN-HoaiMyNeural", "Nam Minh (nam)": "vi-VN-NamMinhNeural"}
ENGINES = {"Google Dịch (nhanh)": "google", "AI Gemini (hay hơn)": "gemini"}
MODELS = ["gemini-3.1-flash-lite", "gemini-3.5-flash-lite", "gemini-3.8-flash"]
POSITIONS = {"Trên chữ gốc": "above", "Dưới chữ gốc": "below"}
MODES = {"Một khung lời thoại": "dialog", "Dịch từng ô chữ": "screen"}
NO_WINDOW = "(Dùng vùng chọn bằng F8)"
SMALL_CHANGE = 0.003  # đổi ít hơn mức này coi như hình đứng yên
SCENE_CHANGE = 0.3    # đổi nhiều hơn mức này coi như sang màn hình khác
REREAD = 2.0          # giây, đọc lại định kỳ để không sót thay đổi nhỏ
MIN_TEXT = 12  # cỡ chữ nhỏ nhất (pixel) trên ô dịch
TEXT_COLOR, BOX_COLOR = "#f7f4ec", "#151b22"
BIG_REGION = 320  # vùng cao hơn mức này (pixel) không còn là một khung lời thoại
CLEAR = "#010102"  # màu này trên cửa sổ phụ đề sẽ thành trong suốt
BG, CARD, FG, MUTED, ACCENT = "#101820", "#1b2733", "#eef4f8", "#8fa3b5", "#35c2a1"


def virtual_screen(root):
    """Khung bao tất cả màn hình: (x, y, rộng, cao)."""
    if WINDOWS:
        m = ctypes.windll.user32.GetSystemMetrics
        return m(76), m(77), m(78), m(79)
    return 0, 0, root.winfo_screenwidth(), root.winfo_screenheight()


class RegionSelector(tk.Toplevel):
    def __init__(self, root, on_done):
        super().__init__(root)
        self.on_done = on_done
        x, y, w, h = virtual_screen(root)
        self.overrideredirect(True)
        self.geometry(f"{w}x{h}+{x}+{y}")
        self.attributes("-topmost", True)
        self.attributes("-alpha", 0.35)
        c = self.canvas = tk.Canvas(self, bg="black", cursor="crosshair", highlightthickness=0)
        c.pack(fill="both", expand=True)
        c.create_text(root.winfo_screenwidth() // 2 - x, 60 - y, fill="white",
                      font=("Segoe UI", 18, "bold"),
                      text="Kéo chuột quanh khu vực chữ có thể xuất hiện  •  Esc để huỷ")
        self.start = self.rect = None
        c.bind("<ButtonPress-1>", self.press)
        c.bind("<B1-Motion>", self.drag)
        c.bind("<ButtonRelease-1>", self.release)
        self.bind("<Escape>", lambda e: self.finish(None))
        self.focus_force()
        self.grab_set()

    def press(self, e):
        self.start = (e.x, e.y, e.x_root, e.y_root)
        if self.rect:
            self.canvas.delete(self.rect)
        self.rect = self.canvas.create_rectangle(e.x, e.y, e.x, e.y, outline=ACCENT, width=3)

    def drag(self, e):
        if self.start:
            self.canvas.coords(self.rect, self.start[0], self.start[1], e.x, e.y)

    def release(self, e):
        if not self.start:
            return
        x0, y0 = self.start[2], self.start[3]
        region = [min(x0, e.x_root), min(y0, e.y_root), max(x0, e.x_root), max(y0, e.y_root)]
        if region[2] - region[0] > 20 and region[3] - region[1] > 10:
            self.finish(region)

    def finish(self, region):
        self.grab_release()
        self.destroy()
        self.on_done(region)


class Overlay(tk.Toplevel):
    """Phụ đề chữ trắng viền đen, không nền, chuột bấm xuyên qua."""

    family = "Segoe UI Semibold"

    def __init__(self, root):
        super().__init__(root)
        self.withdraw()
        self.overrideredirect(True)
        self.attributes("-topmost", True)
        if WINDOWS:
            self.attributes("-transparentcolor", CLEAR)
        self.canvas = tk.Canvas(self, bg=CLEAR, highlightthickness=0)
        self.canvas.pack(fill="both", expand=True)

    def show(self, text, region, font_size, position="above"):
        left, top, right, bottom = region
        vx, vy, vw, vh = virtual_screen(self)
        wrap = int(self.winfo_screenwidth() * 0.8)
        # cỡ âm nghĩa là tính bằng pixel
        edge = 1 if abs(font_size) < 16 else max(2, abs(font_size) // 10)  # độ dày viền
        pad = edge + 4
        c = self.canvas
        weight = "normal" if core.is_heavy(self.family) else "bold"
        style = dict(text=text, font=(self.family, font_size, weight),
                     width=wrap, justify="center")
        # vẽ thử để đo kích thước
        c.delete("all")
        x0, y0, x1, y1 = c.bbox(c.create_text(0, 0, anchor="nw", **style))
        c.delete("all")
        width, height = x1 - x0 + 2 * pad, y1 - y0 + 2 * pad
        for dx in range(-edge, edge + 1):
            for dy in range(-edge, edge + 1):
                if (dx or dy) and dx * dx + dy * dy <= edge * edge + 1:
                    c.create_text(width // 2 + dx, pad + dy, anchor="n", fill="black", **style)
        c.create_text(width // 2, pad, anchor="n", fill="white", **style)

        x = max(vx, min((left + right - width) // 2, vx + vw - width))
        above, below = top - height - 4, bottom + 4
        if position == "above":
            y = above if above >= vy else below
        else:
            y = below if below + height <= vy + vh else max(vy, above)
        self.geometry(f"{width}x{height}+{x}+{y}")
        self.deiconify()
        self.lift()
        if WINDOWS:
            self.update_idletasks()
            return self._click_through()
        return True

    def _click_through(self):
        u = ctypes.windll.user32
        hwnd = u.GetParent(self.winfo_id())
        style = u.GetWindowLongW(hwnd, -20)
        # LAYERED | TRANSPARENT | TOOLWINDOW | NOACTIVATE
        u.SetWindowLongW(hwnd, -20, style | 0x80000 | 0x20 | 0x80 | 0x08000000)
        # không cho phụ đề lọt vào ảnh chụp (Windows 10 2004 trở lên)
        return bool(u.SetWindowDisplayAffinity(hwnd, 0x11))


class BlocksOverlay(Overlay):
    """Phủ bản dịch lên đúng từng ô chữ, chỉ vẽ lại ô nào thay đổi."""

    def __init__(self, root):
        super().__init__(root)
        self.drawn = {}  # ô chữ -> các hình đã vẽ
        self.drawn_family = self.family
        self.region = None
        self.visible = self.excluded = False

    def withdraw(self):
        self.visible = False
        super().withdraw()

    def show(self, items, region):
        left, top, right, bottom = region
        width, height = right - left, bottom - top
        if list(region) != self.region or self.family != self.drawn_family:
            self.drawn_family = self.family
            self.canvas.delete("all")
            self.drawn.clear()
        wanted = {(tuple(box), h, text): None for box, h, text in items}
        for key in [k for k in self.drawn if k not in wanted]:
            self.canvas.delete(*self.drawn.pop(key))
        for key in wanted:
            if key not in self.drawn:
                self.drawn[key] = self._draw(*key, width, height)
        if list(region) != self.region or not self.visible:
            self.region = list(region)
            self.geometry(f"{width}x{height}+{left}+{top}")
            self.deiconify()
            self.visible, self.excluded = True, True
            if WINDOWS:
                self.update_idletasks()
                self.excluded = self._click_through()
        self.lift()
        return self.excluded

    def _draw(self, box, line_height, text, width, height):
        c = self.canvas
        x0, y0, x1, y1 = box
        size = max(MIN_TEXT, min(40, round(line_height * 1.18)))
        box_width = x1 - x0
        # nhãn một dòng được nới rộng vì tiếng Việt thường dài hơn
        single = y1 - y0 < line_height * 1.8
        wrap = int(max(box_width * 1.5, 140) if single else max(box_width, 120))
        label = c.create_text(x0, y0, text=text, anchor="nw", width=wrap, fill=TEXT_COLOR,
                              font=(self.family, -size))
        while size > MIN_TEXT and c.bbox(label)[3] > y1 + 4:
            size -= 1
            c.itemconfig(label, font=(self.family, -size))
        tx0, ty0, tx1, ty1 = c.bbox(label)
        # không để chữ tràn khỏi mép phải và mép dưới
        dx, dy = min(0, width - tx1 - 3), min(0, height - ty1 - 3)
        c.move(label, dx, dy)
        back = c.create_rectangle(
            min(x0, tx0 + dx) - 5, min(y0, ty0 + dy) - 3,
            max(x1, tx1 + dx) + 5, max(y1, ty1 + dy) + 3, fill=BOX_COLOR, outline="")
        c.tag_lower(back, label)
        return back, label


def hotkey_thread(events):
    """Phím tắt toàn cục: F7 giọng đọc, F8 chọn vùng, F9 chạy/dừng, F10 quét lại."""
    from ctypes import wintypes
    u = ctypes.windll.user32
    keys = {1: (0x77, "select"), 2: (0x78, "toggle"), 3: (0x79, "rescan"),
            4: (0x76, "speech")}
    failed = [f"F{vk - 0x6F}" for i, (vk, _) in keys.items()
              if not u.RegisterHotKey(None, i, 0x4000, vk)]
    if failed:
        events.put(("status", "Phím đã bị app khác chiếm: " + ", ".join(failed)))
    msg = wintypes.MSG()
    while u.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
        if msg.message == 0x0312 and msg.wParam in keys:
            events.put(("hotkey", keys[msg.wParam][1]))


class App:
    read_info = ""  # thời gian và bộ đọc chữ, hiện ở dòng trạng thái

    def __init__(self, root):
        self.root = root
        self.cfg = core.load_config()
        self.events = queue.Queue()
        self.stop_event = None
        self.rescan = threading.Event()
        self.selecting = False
        self.shown = None  # bản dịch đang hiện
        self.translator = core.SmartTranslator()
        self.speaker = core.Speaker(lambda m: self.events.put(("voice", m)))
        self.overlay = Overlay(root)
        self.blocks = BlocksOverlay(root)
        self.build_ui()
        if WINDOWS:
            threading.Thread(target=hotkey_thread, args=(self.events,), daemon=True).start()
        root.protocol("WM_DELETE_WINDOW", self.close)
        root.after(100, self.poll)

    def build_ui(self):
        r = self.root
        r.title("Dịch Game")
        r.configure(bg=BG)
        r.resizable(False, False)
        s = ttk.Style(r)
        s.theme_use("clam")
        s.configure(".", background=CARD, foreground=FG, font=("Segoe UI", 10))
        s.configure("TCombobox", fieldbackground=BG, background=CARD, arrowcolor=FG)
        s.map("TCombobox", fieldbackground=[("readonly", BG)], foreground=[("readonly", FG)])
        s.map("TCheckbutton", background=[("active", CARD)])

        tk.Label(r, text="Dịch Game", bg=BG, fg=FG, font=("Segoe UI", 20, "bold")
                 ).pack(anchor="w", padx=20, pady=(16, 0))
        tk.Label(r, text="Chọn vùng lời thoại, rồi bấm Bắt đầu", bg=BG, fg=MUTED
                 ).pack(anchor="w", padx=20)

        top = tk.Frame(r, bg=CARD, padx=16, pady=8)
        top.pack(fill="x", padx=20, pady=(10, 0))
        self.mode = tk.StringVar(value=self.name_of(MODES, self.cfg["mode"]))
        self.window = tk.StringVar(value=self.cfg["window"] or NO_WINDOW)
        ttk.Label(top, text="Chế độ").grid(row=0, column=0, sticky="w", pady=3)
        mode = ttk.Combobox(top, textvariable=self.mode, values=list(MODES),
                            state="readonly", width=26)
        mode.grid(row=0, column=1, sticky="w", padx=12)
        mode.bind("<<ComboboxSelected>>", lambda e: self.change_target())
        ttk.Label(top, text="Cửa sổ game").grid(row=1, column=0, sticky="w", pady=3)
        self.window_box = ttk.Combobox(top, textvariable=self.window, state="readonly",
                                       width=60, postcommand=self.refresh_windows)
        self.window_box.grid(row=1, column=1, sticky="w", padx=12)
        self.window_box.bind("<<ComboboxSelected>>", lambda e: self.change_target())
        ttk.Label(top, text="Cửa sổ game chỉ dùng cho chế độ “Dịch từng ô chữ”",
                  foreground=MUTED).grid(row=2, column=1, sticky="w", padx=12)

        columns = tk.Frame(r, bg=BG)
        columns.pack(fill="x", padx=20, pady=10)
        card = tk.Frame(columns, bg=CARD, padx=16, pady=10)
        card.pack(side="left", fill="both", expand=True)
        card.columnconfigure(1, weight=1)

        self.src = tk.StringVar(value=self.name_of(LANGS, self.cfg["source"]))
        self.voice = tk.StringVar(value=self.name_of(VOICES, self.cfg["voice"]))
        self.translate = tk.BooleanVar(value=self.cfg["translate"])
        self.speak = tk.BooleanVar(value=self.cfg["speak"])
        self.bright = tk.BooleanVar(value=self.cfg["bright_only"])
        self.font_size = tk.IntVar(value=self.cfg["font_size"])

        for row, (title, var, values) in enumerate(
                [("Ngôn ngữ game", self.src, LANGS), ("Giọng đọc", self.voice, VOICES)]):
            ttk.Label(card, text=title).grid(row=row, column=0, sticky="w", pady=4)
            box = ttk.Combobox(card, textvariable=var, values=list(values),
                               state="readonly", width=20)
            box.grid(row=row, column=1, sticky="e")
            box.bind("<<ComboboxSelected>>", lambda e: self.apply())
        ttk.Label(card, text="Cỡ chữ phụ đề").grid(row=2, column=0, sticky="w", pady=4)
        tk.Scale(card, from_=14, to=40, orient="horizontal", variable=self.font_size,
                 bg=CARD, fg=FG, troughcolor=BG, highlightthickness=0, length=160,
                 command=lambda v: self.apply()).grid(row=2, column=1, sticky="e")
        self.position = tk.StringVar(value=self.name_of(POSITIONS, self.cfg["position"]))
        ttk.Label(card, text="Vị trí phụ đề").grid(row=6, column=0, sticky="w", pady=4)
        place = ttk.Combobox(card, textvariable=self.position, values=list(POSITIONS),
                             state="readonly", width=18)
        place.grid(row=6, column=1, sticky="e")
        place.bind("<<ComboboxSelected>>", lambda e: self.apply())
        self.auto_size = tk.BooleanVar(value=self.cfg["auto_size"])
        ttk.Checkbutton(card, text="Cỡ phụ đề bằng chữ gốc (bỏ tick để tự chỉnh)",
                        variable=self.auto_size, command=self.apply
                        ).grid(row=7, column=0, columnspan=2, sticky="w", pady=2)
        checks = [("Dịch sang tiếng Việt (tắt nếu game đã có tiếng Việt)", self.translate),
                  ("Đọc to lời thoại (F7 bật/tắt)", self.speak),
                  ("Lọc chữ sáng (khi nền phía sau rối)", self.bright)]
        for row, (title, var) in enumerate(checks, start=3):
            ttk.Checkbutton(card, text=title, variable=var, command=self.apply
                            ).grid(row=row, column=0, columnspan=2, sticky="w", pady=2)

        ai = tk.Frame(columns, bg=CARD, padx=16, pady=10)
        ai.pack(side="left", fill="both", padx=(10, 0))
        ai.columnconfigure(1, weight=1)
        self.engine = tk.StringVar(value=self.name_of(ENGINES, self.cfg["engine"]))
        self.model = tk.StringVar(value=self.cfg["model"])
        self.api_key = tk.StringVar(value=self.cfg["api_key"])
        self.game = tk.StringVar(value=self.cfg["game"])
        fields = [
            ("Cách dịch", ttk.Combobox(ai, textvariable=self.engine, values=list(ENGINES),
                                       state="readonly", width=24)),
            ("Model AI", ttk.Combobox(ai, textvariable=self.model, values=MODELS, width=24)),
            ("Gemini API key", tk.Entry(ai, textvariable=self.api_key, show="•", width=27)),
            ("Tên game", tk.Entry(ai, textvariable=self.game, width=27)),
        ]
        for row, (title, widget) in enumerate(fields):
            ttk.Label(ai, text=title).grid(row=row, column=0, sticky="w", pady=3)
            widget.grid(row=row, column=1, sticky="e")
            if not isinstance(widget, ttk.Combobox):
                widget.config(bg=BG, fg=FG, insertbackground=FG, relief="flat")
            widget.bind("<<ComboboxSelected>>", lambda e: self.apply())
            widget.bind("<KeyRelease>", lambda e: self.apply())
            widget.bind("<<Paste>>", lambda e: self.root.after_idle(self.apply))

        fonts = core.font_choices(tkfont.families(r))
        saved = self.cfg["font"]
        if saved not in fonts and fonts:
            saved = fonts[0]
        self.font = tk.StringVar(value=saved)
        ttk.Label(ai, text="Phông phụ đề").grid(row=4, column=0, sticky="w", pady=3)
        chooser = ttk.Combobox(ai, textvariable=self.font, values=fonts,
                               state="readonly", width=24)
        chooser.grid(row=4, column=1, sticky="e")
        chooser.bind("<<ComboboxSelected>>", lambda e: self.apply())
        self.sample = tk.Label(ai, text="Quân nổi dậy đang tiến về!", bg=BOX_COLOR,
                               fg=TEXT_COLOR, padx=8, pady=4)
        self.sample.grid(row=5, column=0, columnspan=2, sticky="we", pady=(6, 0))

        tk.Button(ai, text="🔊 Nghe thử giọng đọc", command=self.test_voice, bg=BG, fg=FG,
                  relief="flat", cursor="hand2", activebackground=ACCENT
                  ).grid(row=6, column=0, columnspan=2, sticky="we", pady=(6, 0))

        self.button(r, "Chọn vùng đọc chữ  (F8)", self.select_region, CARD, FG)
        self.run_btn = self.button(r, "▶  Bắt đầu  (F9)", self.toggle, ACCENT, BG)
        self.button(r, "Quét lại  (F10)", self.rescan.set, CARD, FG)

        self.original = tk.Label(r, text="", bg=BG, fg=MUTED, wraplength=760, justify="left")
        self.original.pack(anchor="w", padx=20, pady=(8, 0))
        self.status = tk.Label(r, bg=BG, fg=ACCENT, wraplength=760, justify="left",
                               text="Sẵn sàng" if self.cfg["region"] else "Chưa chọn vùng")
        self.status.pack(anchor="w", padx=20, pady=(4, 16))
        self.voice_status = tk.Label(r, text="", bg=BG, fg=MUTED, wraplength=760, justify="left")
        self.voice_status.pack(anchor="w", padx=20, pady=(0, 8))
        self.apply()

    def test_voice(self):
        self.speaker.say("Xin chào, đây là giọng đọc thử.", self.cfg["voice"])

    def button(self, parent, text, command, bg, fg):
        b = tk.Button(parent, text=text, command=command, bg=bg, fg=fg, relief="flat",
                      activebackground=ACCENT, activeforeground=BG, cursor="hand2",
                      font=("Segoe UI", 11, "bold"), pady=6, width=40)
        b.pack(fill="x", padx=20, pady=3)
        return b

    @staticmethod
    def name_of(table, value):
        return next((k for k, v in table.items() if v == value), next(iter(table)))

    def refresh_windows(self):
        self.window_box.config(values=[NO_WINDOW, *winapi.list_windows()])

    def change_target(self):
        """Đổi chế độ hoặc cửa sổ thì dừng, để bấm F9 chạy lại cho đúng."""
        self.stop()
        self.apply()
        self.status.config(text="Đã đổi. Bấm F9 để bắt đầu.")

    def toggle_speech(self):
        self.speak.set(not self.speak.get())
        self.apply()
        self.status.config(text="Đã bật giọng đọc" if self.cfg["speak"] else "Đã tắt giọng đọc")

    def apply(self):
        """Chép tuỳ chọn trên giao diện vào cấu hình (luồng quét chỉ đọc cấu hình)."""
        keys = ("source", "translate", "bright_only", "engine", "font")
        before = [self.cfg[k] for k in keys]
        self.cfg.update(engine=ENGINES[self.engine.get()], model=self.model.get().strip(),
                        api_key=self.api_key.get().strip(), game=self.game.get().strip())
        family = self.font.get()
        self.cfg["font"] = self.overlay.family = self.blocks.family = family
        self.sample.config(font=(family, 12))
        window = self.window.get()
        self.cfg.update(mode=MODES[self.mode.get()],
                        window="" if window == NO_WINDOW else window)
        self.cfg["auto_size"] = self.auto_size.get()
        self.cfg["position"] = POSITIONS[self.position.get()]
        self.cfg.update(source=LANGS[self.src.get()], voice=VOICES[self.voice.get()],
                        translate=self.translate.get(), speak=self.speak.get(),
                        bright_only=self.bright.get(), font_size=self.font_size.get())
        if not self.cfg["speak"]:
            self.speaker.stop()
        if before != [self.cfg[k] for k in keys]:
            self.rescan.set()
        core.save_config(self.cfg)

    def select_region(self):
        if self.selecting:
            return
        self.selecting = True
        self.stop()
        self.root.withdraw()
        self.root.after(250, lambda: RegionSelector(self.root, self.region_done))

    def region_done(self, region):
        self.selecting = False
        self.root.deiconify()
        if region:
            self.cfg["region"] = region
            self.cfg["window"] = ""
            self.window.set(NO_WINDOW)
            core.save_config(self.cfg)
            self.status.config(text="Đã chọn vùng. Bấm F9 để bắt đầu.")

    def toggle(self):
        if self.stop_event:
            self.stop()
        else:
            self.start()

    def start(self):
        if self.selecting:
            return
        screen_mode = self.cfg["mode"] == "screen"
        if not self.cfg["region"] and not (screen_mode and self.cfg["window"]):
            self.select_region()
            return
        if not core.find_tesseract(self.cfg["tesseract"]) and not self.pick_tesseract():
            return
        notice = ""
        region = self.cfg["region"]
        if not screen_mode and region[3] - region[1] > BIG_REGION:
            # vùng lớn gồm nhiều ô chữ, gộp thành một phụ đề sẽ rất rối
            screen_mode = True
            self.mode.set(self.name_of(MODES, "screen"))
            self.window.set(NO_WINDOW)
            self.apply()
            notice = "Vùng chọn lớn nên đã tự chuyển sang chế độ “Dịch từng ô chữ”."
        self.original.config(text=notice)
        self.stop_event = threading.Event()
        self.rescan.set()
        target = self.screen_worker if screen_mode else self.worker
        threading.Thread(target=target, args=(self.stop_event,), daemon=True).start()
        self.run_btn.config(text="■  Dừng  (F9)")
        self.status.config(text="Đang đọc màn hình…")

    def pick_tesseract(self):
        """Không tự tìm thấy thì nhờ người dùng chỉ tới file tesseract.exe."""
        self.selecting = True  # tạm khoá phím tắt khi đang mở hộp thoại
        try:
            if not messagebox.askokcancel(
                    "Thiếu Tesseract",
                    "Chưa tìm thấy Tesseract OCR.\n\nNếu đã cài, bấm OK rồi chọn file "
                    "tesseract.exe trong thư mục đã cài."):
                return False
            path = filedialog.askopenfilename(
                title="Chọn file tesseract.exe",
                filetypes=[("tesseract.exe", "tesseract.exe")])
            if not path:
                return False
            if os.path.basename(path).lower() != "tesseract.exe" or not core.find_tesseract(path):
                messagebox.showerror("Sai file", "Cần chọn đúng file tesseract.exe.")
                return False
            self.cfg["tesseract"] = path
            core.save_config(self.cfg)
            return True
        finally:
            self.selecting = False

    def stop(self):
        if self.stop_event:
            self.stop_event.set()
            self.stop_event = None
        self.speaker.stop()
        self.shown = None
        self.overlay.withdraw()
        self.blocks.withdraw()
        self.run_btn.config(text="▶  Bắt đầu  (F9)")
        self.status.config(text="Đã dừng")

    def worker(self, stop):
        stable = core.Stabilizer()
        last_img, last_text, last_box, last_height = None, "", None, 0
        shown_box = None
        while not stop.is_set():
            try:
                if self.rescan.is_set():
                    self.rescan.clear()
                    stable.reset()
                    last_img = None
                cfg = dict(self.cfg)
                # tắt dịch = game đang hiện tiếng Việt
                translating = core.is_translating(cfg)
                source = cfg["source"] if translating else "vi"
                img = core.preprocess(core.grab(cfg["region"]), cfg["bright_only"])
                # hình không đổi thì khỏi OCR lại
                if core.changed(last_img, img):
                    last_text, last_box, last_height = core.ocr(img, source)
                    last_img = img
                text = stable.feed(last_text)
                box = core.to_screen(last_box, cfg["region"], img.width)
                pixels = core.text_pixels(last_height, cfg["region"], img.width)
                if not last_text:
                    if stable.empties >= 2:
                        self.events.put(("clear", stop))
                elif text:
                    try:
                        result, note = (self.translator.translate(text, cfg)
                                        if translating else (text, ""))
                    except Exception:
                        stable.emitted = ""  # để thử lại câu này
                        raise
                    shown_box = box
                    self.events.put(("line", stop, text, result, note, box, pixels))
                elif (stable.emitted and core.similar(last_text, stable.emitted) >= 0.95
                      and core.moved(shown_box, box)):
                    shown_box = box  # vẫn câu đó nhưng chữ đã chạy sang chỗ khác
                    self.events.put(("move", stop, box, pixels))
            except Exception as e:
                self.events.put(("status", f"Lỗi: {e}"))
                stop.wait(3)
            stop.wait(self.cfg["scan_delay"])

    def screen_worker(self, stop):
        """Quét cả màn hình game, dịch riêng từng ô chữ."""
        tracker, game = screen.BlockTracker(), winapi.GameWindow()
        last_img, last_read, sent, known = None, 0.0, None, set()
        done = {}  # câu gốc -> bản dịch, của cấu hình hiện tại
        done_for = None
        while not stop.is_set():
            try:
                cfg = dict(self.cfg)
                if self.rescan.is_set():
                    self.rescan.clear()
                    tracker, last_img, sent, known = screen.BlockTracker(), None, None, set()
                    done.clear()
                translating = core.is_translating(cfg)
                source = cfg["source"] if translating else "vi"
                settings = (source, cfg["engine"], cfg["model"], cfg["game"], cfg["api_key"])
                if settings != done_for:
                    done_for = settings
                    done.clear()
                region, waiting = ((cfg["region"], "") if not cfg["window"]
                                   else game.locate(cfg["window"]))
                if not region:
                    self.events.put(("clear", stop))
                    self.events.put(("status", waiting or "Chưa chọn vùng"))
                    last_img, sent = None, None
                    stop.wait(0.5)
                    continue
                img = core.grab(region).convert("RGB")
                gray = img.convert("L")
                ratio = core.change_ratio(last_img, gray)
                if last_img is not None and ratio > SCENE_CHANGE:
                    # sang màn hình khác: xoá ngay bản dịch cũ
                    tracker, sent, known = screen.BlockTracker(), None, set()
                    self.events.put(("clear", stop))
                # chỉ đọc lại khi hình đổi, còn ô chờ xác nhận, hoặc lâu chưa đọc
                if (ratio > SMALL_CHANGE or tracker.pending()
                        or time.monotonic() - last_read > REREAD):
                    started = time.monotonic()
                    found = screen.detect_blocks(img, source)
                    self.read_info = (f"đọc {time.monotonic() - started:.2f}s "
                                      f"bằng {winocr_native.name(source)}")
                    visible = tracker.update(found, gray)
                    last_img, last_read = gray, time.monotonic()
                else:
                    visible = tracker.visible()

                def publish(note):
                    nonlocal sent, known
                    ready = sorted((b for b in visible if b["text"] in done),
                                   key=lambda b: (b["box"][1], b["box"][0]))
                    payload = [(b["box"], b["h"], done[b["text"]]) for b in ready]
                    # chỉ đọc to những ô mới xuất hiện
                    speech = ". ".join(done[b["text"]] for b in ready
                                       if b["text"] not in known)
                    present = {i["text"] for i in tracker.items}
                    known = (known & present) | {b["text"] for b in ready}
                    if (payload, region) != sent and not stop.is_set():
                        sent = (payload, region)
                        self.events.put(("blocks", stop, payload, region, speech, note))
                    elif note:
                        self.events.put(("status", note))

                if translating:
                    new = list(dict.fromkeys(
                        b["text"] for b in visible if b["text"] not in done))
                    if new and any(b["text"] in done for b in visible):
                        publish("")  # ô đã có bản dịch thì hiện ngay, khỏi chờ ô mới
                    result, note = self.translator.translate_many(new, cfg)
                    done.update(result)
                    publish(note)
                    if len(result) < len(new):
                        stop.wait(3)  # dịch lỗi thì chờ rồi mới thử lại
                else:
                    done.update((b["text"], b["text"]) for b in visible)
                    publish("")
                if len(done) > 500:
                    done.clear()
            except Exception as e:
                self.events.put(("status", f"Lỗi: {e}"))
                stop.wait(3)
            stop.wait(self.cfg["scan_delay"])

    def show_blocks(self, payload, region, speech, note):
        self.status.config(text=note or f"Đang dịch {len(payload)} ô chữ • {self.read_info}")
        if not payload or not core.is_translating(self.cfg):
            self.blocks.withdraw()
        elif not self.blocks.show(payload, region):
            self.stop()
            self.status.config(text="Máy này không ẩn được lớp dịch khỏi ảnh chụp, "
                                    "nên chưa dùng được chế độ từng ô chữ.")
            return
        if speech and self.cfg["speak"]:
            # nhiều ô xuất hiện lần lượt: đọc nối tiếp, không cắt ngang
            self.speaker.say(speech, self.cfg["voice"], interrupt=False)

    def poll(self):
        try:
            while True:
                kind, *data = self.events.get_nowait()
                if kind == "status":
                    self.status.config(text=data[0][:200])
                elif kind == "voice":
                    self.voice_status.config(text=data[0][:250])
                elif kind == "hotkey":
                    if not self.selecting:
                        {"select": self.select_region, "toggle": self.toggle,
                         "rescan": self.rescan.set, "speech": self.toggle_speech}[data[0]]()
                elif data[0] is not self.stop_event:
                    continue  # kết quả cũ của lần chạy trước
                elif kind == "clear":
                    self.shown = None
                    self.overlay.withdraw()
                    self.blocks.withdraw()
                elif kind == "blocks":
                    self.show_blocks(*data[1:])
                elif kind == "move":
                    if self.shown:
                        self.place(data[1], data[2])
                elif kind == "line":
                    original, result = data[1], data[2]
                    self.original.config(text="Gốc: " + original[:300])
                    self.status.config(text=data[3] or "Đang đọc màn hình…")
                    # chế độ chỉ đọc thì không cần phụ đề đè lên game
                    if core.is_translating(self.cfg):
                        self.shown = result
                        self.place(data[4], data[5])
                    else:
                        self.shown = None
                        self.overlay.withdraw()
                    if self.cfg["speak"]:
                        self.speaker.say(result, self.cfg["voice"])
        except queue.Empty:
            pass
        self.root.after(100, self.poll)

    def place(self, box, pixels=0):
        """Hiện phụ đề bám theo khung chữ gốc."""
        size = -pixels if self.cfg["auto_size"] and pixels else self.cfg["font_size"]
        style = (size, self.cfg["position"])
        if not self.overlay.show(self.shown, box, *style):
            # phụ đề có thể bị chụp lẫn vào, nên đưa ra ngoài vùng đọc
            self.overlay.show(self.shown, self.cfg["region"], *style)
            self.status.config(text="Máy này không ẩn được phụ đề khỏi ảnh chụp, "
                                    "nên phụ đề đặt ngoài vùng đọc.")

    def close(self):
        self.stop()
        core.save_config(self.cfg)
        self.root.destroy()


def main():
    if WINDOWS:  # để toạ độ chuột khớp với ảnh chụp khi màn hình phóng 125%, 150%
        try:
            ctypes.windll.shcore.SetProcessDpiAwareness(2)
        except (AttributeError, OSError):
            ctypes.windll.user32.SetProcessDPIAware()
    root = tk.Tk()
    App(root)
    root.mainloop()


if __name__ == "__main__":
    main()
