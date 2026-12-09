import ctypes
import os
import random
import sys
import threading
import time
import webbrowser
import tkinter as tk
from tkinter import messagebox

import cv2
import mss
import numpy as np

ICON_FILE = "icon.png"
GAMEREC_URL = "https://gamerec.org"
KOFI_URL = "https://ko-fi.com/gamerec"

# Enable high-DPI scaling and 1ms Windows multimedia timer resolution
try:
    ctypes.windll.shcore.SetProcessDpiAwareness(2)
    ctypes.windll.winmm.timeBeginPeriod(1)
except Exception:
    pass

# Virtual key and hardware scan codes for F21-F24
KEYS_DATA = [
    (0x84, 0x6C),  # F21
    (0x85, 0x6D),  # F22
    (0x86, 0x6E),  # F23
    (0x87, 0x76),  # F24
]

KEYEVENTF_KEYUP = 0x0002


def resource_path(relative_path):
    base_path = getattr(sys, "_MEIPASS", os.path.abspath("."))
    return os.path.join(base_path, relative_path)


def send_hardware_key():
    vk, sc = random.choice(KEYS_DATA)
    ctypes.windll.user32.keybd_event(vk, sc, 0, 0)
    time.sleep(0.012)
    ctypes.windll.user32.keybd_event(vk, sc, KEYEVENTF_KEYUP, 0)


def hard_click(x, y):
    ctypes.windll.user32.SetCursorPos(x, y)
    time.sleep(0.02)
    ctypes.windll.user32.mouse_event(0x0002, 0, 0, 0, 0)  # LEFTDOWN
    time.sleep(0.02)
    ctypes.windll.user32.mouse_event(0x0004, 0, 0, 0, 0)  # LEFTUP


def is_keyboard_modifier_held():
    for vk in (0x10, 0x11, 0x12):  # Shift, Ctrl, Alt
        if ctypes.windll.user32.GetAsyncKeyState(vk) & 0x8000:
            return True
    return False


def is_key_pressed(vk):
    return bool(ctypes.windll.user32.GetAsyncKeyState(vk) & 0x8000)


class SnippingWidget:
    def __init__(self, parent, callback):
        self.top = tk.Toplevel(parent)
        self.top.attributes("-fullscreen", True)
        self.top.attributes("-alpha", 0.3)
        self.top.attributes("-topmost", True)
        self.top.config(cursor="cross")

        self.canvas = tk.Canvas(self.top, cursor="cross", bg="#0b0e14")
        self.canvas.pack(fill="both", expand=True)
        self.callback = callback

        self.start_x = None
        self.start_y = None
        self.rect = None

        self.canvas.bind("<ButtonPress-1>", self.on_press)
        self.canvas.bind("<B1-Motion>", self.on_drag)
        self.canvas.bind("<ButtonRelease-1>", self.on_release)

    def on_press(self, event):
        self.start_x = event.x
        self.start_y = event.y
        self.rect = self.canvas.create_rectangle(
            self.start_x,
            self.start_y,
            1,
            1,
            outline="#00e5ff",
            width=2,
            fill="#1c2331",
        )

    def on_drag(self, event):
        self.canvas.coords(self.rect, self.start_x, self.start_y, event.x, event.y)

    def on_release(self, event):
        end_x, end_y = event.x, event.y
        self.top.destroy()

        x1, y1 = int(min(self.start_x, end_x)), int(min(self.start_y, end_y))
        x2, y2 = int(max(self.start_x, end_x)), int(max(self.start_y, end_y))

        if x2 - x1 > 5 and y2 - y1 > 5:
            self.callback((x1, y1, x2 - x1, y2 - y1))
        else:
            self.callback(None)


class PurrfectClickerApp(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("PurrfectClicker Pro // GameRec")
        self.geometry("490x660")
        self.attributes("-topmost", True)

        # Frameless window setup
        self.overrideredirect(True)
        self._drag_x = 0
        self._drag_y = 0

        self.left_region = None
        self.right_region = None
        self.templates = []
        self.icon_small = None

        self.chest_hunter_running = False
        self.key_presser_running = False

        # GameRec dark gaming palette
        self.colors = {
            "bg_dark": "#0b0e14",
            "bg_titlebar": "#07090d",
            "bg_card": "#131822",
            "bg_btn": "#1c2331",
            "bg_btn_hover": "#283347",
            "accent_cyan": "#00e5ff",
            "accent_green": "#00e676",
            "accent_orange": "#ff6b00",
            "accent_red": "#ff3b5c",
            "kofi_bg": "#ff5e5b",
            "text_light": "#f1f5f9",
            "text_dim": "#8b9bb4",
            "border": "#232d3f",
        }

        self.configure(
            bg=self.colors["bg_dark"],
            highlightthickness=1,
            highlightbackground=self.colors["border"],
        )

        self.load_assets()
        self.create_ui()
        self.load_templates_from_assets()
        self.after(100, self._set_appwindow)

        threading.Thread(target=self.key_spam_loop, daemon=True).start()
        threading.Thread(target=self.bot_loop, daemon=True).start()
        threading.Thread(target=self.hotkey_loop, daemon=True).start()

    def _set_appwindow(self):
        if sys.platform == "win32":
            try:
                GWL_EXSTYLE = -20
                WS_EX_APPWINDOW = 0x00040000
                WS_EX_TOOLWINDOW = 0x00000080
                hwnd = ctypes.windll.user32.GetParent(self.winfo_id())
                style = ctypes.windll.user32.GetWindowLongW(hwnd, GWL_EXSTYLE)
                style = (style & ~WS_EX_TOOLWINDOW) | WS_EX_APPWINDOW
                ctypes.windll.user32.SetWindowLongW(hwnd, GWL_EXSTYLE, style)
                self.withdraw()
                self.after(10, self.deiconify)
            except Exception:
                pass

    def load_assets(self):
        icon_path = resource_path(ICON_FILE)
        if os.path.exists(icon_path):
            try:
                raw_img = tk.PhotoImage(file=icon_path)
                self.iconphoto(True, raw_img)
                factor = max(1, raw_img.height() // 22)
                self.icon_small = raw_img.subsample(factor, factor)
            except Exception:
                self.icon_small = None

    def start_move(self, event):
        self._drag_x = event.x
        self._drag_y = event.y

    def do_move(self, event):
        x = self.winfo_x() + (event.x - self._drag_x)
        y = self.winfo_y() + (event.y - self._drag_y)
        self.geometry(f"+{x}+{y}")

    def minimize_window(self):
        self.overrideredirect(False)
        self.iconify()
        self.bind("", self._on_restore)

    def _on_restore(self, _event):
        if self.state() == "normal":
            self.overrideredirect(True)
            self.unbind("")
            self.after(50, self._set_appwindow)

    def make_button(self, parent, text, command, bg=None, fg=None, font_size=9, height=1):
        btn_bg = bg or self.colors["bg_btn"]
        btn_fg = fg or self.colors["text_light"]
        btn = tk.Button(
            parent,
            text=text,
            command=command,
            bg=btn_bg,
            fg=btn_fg,
            activebackground=self.colors["bg_btn_hover"],
            activeforeground=self.colors["accent_cyan"],
            relief="flat",
            bd=0,
            cursor="hand2",
            font=("Segoe UI", font_size, "bold"),
            height=height,
            pady=6,
        )
        return btn

    def create_ui(self):
        # 0. Custom GameRec Titlebar
        titlebar = tk.Frame(self, bg=self.colors["bg_titlebar"], height=40)
        titlebar.pack(fill="x")
        titlebar.pack_propagate(False)
        titlebar.bind("<ButtonPress-1>", self.start_move)
        titlebar.bind("<B1-Motion>", self.do_move)

        left_brand = tk.Frame(titlebar, bg=self.colors["bg_titlebar"])
        left_brand.pack(side="left", padx=10)
        left_brand.bind("<ButtonPress-1>", self.start_move)
        left_brand.bind("<B1-Motion>", self.do_move)

        if self.icon_small:
            icon_lbl = tk.Label(
                left_brand, image=self.icon_small, bg=self.colors["bg_titlebar"]
            )
            icon_lbl.pack(side="left", padx=(0, 6))
            icon_lbl.bind("<ButtonPress-1>", self.start_move)
            icon_lbl.bind("<B1-Motion>", self.do_move)

        title_lbl = tk.Label(
            left_brand,
            text="PURRFECT CLICKER",
            bg=self.colors["bg_titlebar"],
            fg=self.colors["text_light"],
            font=("Segoe UI", 9, "bold"),
        )
        title_lbl.pack(side="left")
        title_lbl.bind("<ButtonPress-1>", self.start_move)
        title_lbl.bind("<B1-Motion>", self.do_move)

        badge_lbl = tk.Label(
            left_brand,
            text="GAMEREC",
            bg=self.colors["accent_cyan"],
            fg="#07090d",
            font=("Segoe UI", 7, "bold"),
            padx=5,
            pady=1,
        )
        badge_lbl.pack(side="left", padx=(6, 0))

        right_controls = tk.Frame(titlebar, bg=self.colors["bg_titlebar"])
        right_controls.pack(side="right", padx=6)

        web_link = tk.Label(
            right_controls,
            text="gamerec.org",
            bg=self.colors["bg_titlebar"],
            fg=self.colors["accent_cyan"],
            font=("Segoe UI", 8, "bold", "underline"),
            cursor="hand2",
            padx=6,
        )
        web_link.pack(side="left")
        web_link.bind("<Button-1>", lambda _e: webbrowser.open(GAMEREC_URL))

        kofi_btn = tk.Label(
            right_controls,
            text="Ko-fi",
            bg=self.colors["kofi_bg"],
            fg="#ffffff",
            font=("Segoe UI", 8, "bold"),
            cursor="hand2",
            padx=8,
            pady=2,
        )
        kofi_btn.pack(side="left", padx=(2, 8))
        kofi_btn.bind("<Button-1>", lambda _e: webbrowser.open(KOFI_URL))

        tk.Button(
            right_controls,
            text="—",
            bg=self.colors["bg_titlebar"],
            fg=self.colors["text_dim"],
            activebackground=self.colors["bg_btn"],
            activeforeground=self.colors["text_light"],
            bd=0,
            font=("Segoe UI", 9, "bold"),
            width=3,
            cursor="hand2",
            command=self.minimize_window,
        ).pack(side="left")

        tk.Button(
            right_controls,
            text="✕",
            bg=self.colors["bg_titlebar"],
            fg=self.colors["text_dim"],
            activebackground=self.colors["accent_red"],
            activeforeground="#ffffff",
            bd=0,
            font=("Segoe UI", 9, "bold"),
            width=3,
            cursor="hand2",
            command=self.close_app,
        ).pack(side="left")

        # Cyan accent divider
        tk.Frame(self, bg=self.colors["accent_cyan"], height=2).pack(fill="x")

        # 1. Screen Regions & Templates Card
        setup_card = tk.Frame(self, bg=self.colors["bg_card"], padx=14, pady=12)
        setup_card.pack(fill="x", padx=14, pady=(12, 6))

        tk.Label(
            setup_card,
            text="SCAN REGIONS & TEMPLATES",
            bg=self.colors["bg_card"],
            fg=self.colors["accent_cyan"],
            font=("Segoe UI", 9, "bold"),
        ).pack(anchor="w", pady=(0, 8))

        reg_row = tk.Frame(setup_card, bg=self.colors["bg_card"])
        reg_row.pack(fill="x")
        reg_row.columnconfigure(0, weight=1)
        reg_row.columnconfigure(1, weight=1)

        left_col = tk.Frame(reg_row, bg=self.colors["bg_card"])
        left_col.grid(row=0, column=0, sticky="ew", padx=(0, 5))
        self.btn_left = self.make_button(
            left_col,
            "1. Select Left Region",
            lambda: SnippingWidget(self, self.set_left_region),
        )
        self.btn_left.pack(fill="x")
        self.lbl_left = tk.Label(
            left_col,
            text="Left: Not set",
            bg=self.colors["bg_card"],
            fg=self.colors["accent_red"],
            font=("Segoe UI", 8, "bold"),
        )
        self.lbl_left.pack(pady=(3, 0))

        right_col = tk.Frame(reg_row, bg=self.colors["bg_card"])
        right_col.grid(row=0, column=1, sticky="ew", padx=(5, 0))
        self.btn_right = self.make_button(
            right_col,
            "2. Select Right Region",
            lambda: SnippingWidget(self, self.set_right_region),
        )
        self.btn_right.pack(fill="x")
        self.lbl_right = tk.Label(
            right_col,
            text="Right: Not set",
            bg=self.colors["bg_card"],
            fg=self.colors["accent_red"],
            font=("Segoe UI", 8, "bold"),
        )
        self.lbl_right.pack(pady=(3, 0))

        self.btn_tpl = self.make_button(
            setup_card,
            "Reload Templates from 'assets/'",
            self.load_templates_from_assets,
        )
        self.btn_tpl.pack(fill="x", pady=(10, 3))

        self.lbl_tpl = tk.Label(
            setup_card,
            text="Loading templates...",
            bg=self.colors["bg_card"],
            fg=self.colors["accent_orange"],
            font=("Segoe UI", 8, "bold"),
        )
        self.lbl_tpl.pack()

        # 2. Automation Controls Card
        ctrl_card = tk.Frame(self, bg=self.colors["bg_card"], padx=14, pady=12)
        ctrl_card.pack(fill="x", padx=14, pady=6)

        tk.Label(
            ctrl_card,
            text="AUTOMATION CONTROLS",
            bg=self.colors["bg_card"],
            fg=self.colors["accent_cyan"],
            font=("Segoe UI", 9, "bold"),
        ).pack(anchor="w", pady=(0, 8))

        self.btn_chest = tk.Button(
            ctrl_card,
            text="CHEST SCANNER: OFF  [F8]",
            command=self.toggle_chest_hunter,
            bg=self.colors["accent_red"],
            fg="#ffffff",
            activebackground="#ff5c77",
            activeforeground="#ffffff",
            relief="flat",
            bd=0,
            cursor="hand2",
            font=("Segoe UI", 10, "bold"),
            height=2,
        )
        self.btn_chest.pack(fill="x", pady=(0, 6))

        self.btn_keys = tk.Button(
            ctrl_card,
            text="PAW AUTOCLICKER: OFF  [F9]",
            command=self.toggle_key_presser,
            bg=self.colors["accent_red"],
            fg="#ffffff",
            activebackground="#ff5c77",
            activeforeground="#ffffff",
            relief="flat",
            bd=0,
            cursor="hand2",
            font=("Segoe UI", 10, "bold"),
            height=2,
        )
        self.btn_keys.pack(fill="x", pady=(0, 8))

        self.btn_test = self.make_button(
            ctrl_card,
            "Test Hardware Key (1x F21-F24)",
            send_hardware_key,
            fg=self.colors["accent_cyan"],
        )
        self.btn_test.pack(fill="x")

        # 3. Live Console Card
        log_card = tk.Frame(self, bg=self.colors["bg_card"], padx=14, pady=12)
        log_card.pack(fill="both", expand=True, padx=14, pady=(6, 12))

        tk.Label(
            log_card,
            text="LIVE SYSTEM CONSOLE",
            bg=self.colors["bg_card"],
            fg=self.colors["accent_cyan"],
            font=("Segoe UI", 9, "bold"),
        ).pack(anchor="w", pady=(0, 6))

        self.log_box = tk.Text(
            log_card,
            height=7,
            bg="#090c11",
            fg=self.colors["accent_cyan"],
            font=("Consolas", 8),
            relief="flat",
            insertbackground="white",
            padx=8,
            pady=6,
        )
        self.log_box.pack(fill="both", expand=True)

        # Footer Hotkey Bar
        footer = tk.Label(
            self,
            text="HOTKEYS:  [F8] Chest Scanner   |   [F9] Auto-Clicker   |   [ESC] Exit",
            bg=self.colors["bg_dark"],
            fg=self.colors["text_dim"],
            font=("Segoe UI", 8, "bold"),
        )
        footer.pack(pady=(0, 10))

    def log(self, text):
        self.log_box.insert(tk.END, text + "\n")
        self.log_box.see(tk.END)

    def load_templates_from_assets(self):
        self.templates = []
        search_dirs = []

        # 1. Bundled assets inside PyInstaller .exe
        if hasattr(sys, "_MEIPASS"):
            bundled_assets = os.path.join(sys._MEIPASS, "assets")
            if os.path.isdir(bundled_assets):
                search_dirs.append(bundled_assets)

        # 2. External 'assets' folder next to .exe / .py (for user overrides)
        if getattr(sys, "frozen", False):
            ext_assets = os.path.join(os.path.dirname(sys.executable), "assets")
        else:
            ext_assets = os.path.join(
                os.path.dirname(os.path.abspath(__file__)), "assets"
            )

        if os.path.isdir(ext_assets) and ext_assets not in search_dirs:
            search_dirs.append(ext_assets)

        loaded_names = []
        seen_files = set()

        for assets_dir in search_dirs:
            for root, _dirs, files in os.walk(assets_dir):
                for file in files:
                    if file.lower().endswith((".png", ".jpg", ".jpeg")):
                        if file in seen_files:
                            continue
                        full_path = os.path.join(root, file)
                        img = cv2.imread(full_path, cv2.IMREAD_GRAYSCALE)
                        if img is not None:
                            self.templates.append(img)
                            loaded_names.append(file)
                            seen_files.add(file)

        if self.templates:
            self.lbl_tpl.config(
                text=f"Loaded {len(self.templates)} chest template(s)",
                fg=self.colors["accent_green"],
            )
            self.log(f"[OK] Loaded templates: {', '.join(loaded_names)}")
        else:
            self.lbl_tpl.config(
                text="No templates found!",
                fg=self.colors["accent_red"],
            )
            self.log("[!] No PNG/JPG chest templates found.")

    def set_left_region(self, bbox):
        if bbox:
            self.left_region = bbox
            self.lbl_left.config(
                text=f"Left: {bbox[2]}x{bbox[3]} px",
                fg=self.colors["accent_green"],
            )
            self.log(f"[OK] Left region set: {bbox}")

    def set_right_region(self, bbox):
        if bbox:
            self.right_region = bbox
            self.lbl_right.config(
                text=f"Right: {bbox[2]}x{bbox[3]} px",
                fg=self.colors["accent_green"],
            )
            self.log(f"[OK] Right region set: {bbox}")

    def toggle_chest_hunter(self):
        if not self.templates:
            messagebox.showwarning(
                "Missing Templates",
                "Place chest template images inside the 'assets' folder first.",
            )
            return

        self.chest_hunter_running = not self.chest_hunter_running
        if self.chest_hunter_running:
            self.btn_chest.config(
                text="CHEST SCANNER: ON  [F8]",
                bg=self.colors["accent_green"],
                fg="#07090d",
                activebackground="#33ff99",
                activeforeground="#07090d",
            )
            self.log("[STATUS] Chest scanner: ENABLED")
        else:
            self.btn_chest.config(
                text="CHEST SCANNER: OFF  [F8]",
                bg=self.colors["accent_red"],
                fg="#ffffff",
                activebackground="#ff5c77",
                activeforeground="#ffffff",
            )
            self.log("[STATUS] Chest scanner: DISABLED")

    def toggle_key_presser(self):
        self.key_presser_running = not self.key_presser_running
        if self.key_presser_running:
            self.btn_keys.config(
                text="PAW AUTOCLICKER: ON  [F9]",
                bg=self.colors["accent_green"],
                fg="#07090d",
                activebackground="#33ff99",
                activeforeground="#07090d",
            )
            self.log("[STATUS] Paw auto-clicker: ENABLED")
        else:
            self.btn_keys.config(
                text="PAW AUTOCLICKER: OFF  [F9]",
                bg=self.colors["accent_red"],
                fg="#ffffff",
                activebackground="#ff5c77",
                activeforeground="#ffffff",
            )
            self.log("[STATUS] Paw auto-clicker: DISABLED")

    def hotkey_loop(self):
        f8_was_pressed = False
        f9_was_pressed = False
        esc_was_pressed = False

        while True:
            f8_state = is_key_pressed(0x77)  # F8
            if f8_state and not f8_was_pressed:
                self.after(0, self.toggle_chest_hunter)
            f8_was_pressed = f8_state

            f9_state = is_key_pressed(0x78)  # F9
            if f9_state and not f9_was_pressed:
                self.after(0, self.toggle_key_presser)
            f9_was_pressed = f9_state

            esc_state = is_key_pressed(0x1B)  # Esc
            if esc_state and not esc_was_pressed:
                self.after(0, self.close_app)
            esc_was_pressed = esc_state

            time.sleep(0.05)

    def close_app(self):
        try:
            ctypes.windll.winmm.timeEndPeriod(1)
        except Exception:
            pass
        self.destroy()
        os._exit(0)

    def key_spam_loop(self):
        while True:
            if self.key_presser_running:
                if not is_keyboard_modifier_held():
                    send_hardware_key()
                    time.sleep(0.01)
                else:
                    time.sleep(0.02)
            else:
                time.sleep(0.05)

    def check_and_click_chests(self, sct, region, side_name):
        if region is None:
            return False, 0.0

        monitor = {
            "top": region[1],
            "left": region[0],
            "width": region[2],
            "height": region[3],
        }
        img = np.array(sct.grab(monitor))
        gray_screen = cv2.cvtColor(img, cv2.COLOR_BGRA2GRAY)

        best_match = 0.0
        for tpl in self.templates:
            if tpl.shape[0] > gray_screen.shape[0] or tpl.shape[1] > gray_screen.shape[1]:
                continue

            res = cv2.matchTemplate(gray_screen, tpl, cv2.TM_CCOEFF_NORMED)
            _, max_val, _, _ = cv2.minMaxLoc(res)

            if max_val > best_match:
                best_match = max_val

            if max_val >= 0.55:
                click_x = region[0] + (region[2] // 2)
                click_y = region[1] + (region[3] // 2)
                hard_click(click_x, click_y)
                self.after(
                    0,
                    self.log,
                    f"[!] CHEST DETECTED ({side_name})! Match: {max_val * 100:.1f}% -> CLICKED!",
                )
                return True, best_match

        return False, best_match

    def bot_loop(self):
        last_log_time = 0
        last_chest_check = 0

        with mss.MSS() as sct:
            while True:
                if self.chest_hunter_running:
                    if not is_keyboard_modifier_held():
                        curr_time = time.time()

                        if curr_time - last_chest_check > 0.1:
                            last_chest_check = curr_time
                            c1, m1 = self.check_and_click_chests(
                                sct, self.left_region, "LEFT"
                            )
                            c2, m2 = self.check_and_click_chests(
                                sct, self.right_region, "RIGHT"
                            )

                            if curr_time - last_log_time > 3.0:
                                last_log_time = curr_time
                                self.after(
                                    0,
                                    self.log,
                                    f"[SCAN] Max match: Left={m1 * 100:.1f}% | Right={m2 * 100:.1f}%",
                                )

                            if c1 or c2:
                                time.sleep(0.5)

                time.sleep(0.02)


if __name__ == "__main__":
    app = PurrfectClickerApp()
    app.protocol("WM_DELETE_WINDOW", app.close_app)
    app.mainloop()