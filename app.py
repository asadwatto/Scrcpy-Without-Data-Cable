import os
import re
import sys
import json
import time
import shutil
import socket
import tempfile
import datetime
import threading
import subprocess
import concurrent.futures
import tkinter as tk
from tkinter import ttk, filedialog, messagebox, simpledialog
import customtkinter as ctk
from PIL import Image, ImageDraw, ImageTk

APP_NAME = "Scrcpy for Windows"
APP_VERSION = "2.0.0"
NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)

IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".webp", ".bmp", ".gif"}
VIDEO_EXTS = {".mp4", ".mkv", ".avi", ".mov", ".webm", ".3gp", ".flv"}
AUDIO_EXTS = {".mp3", ".wav", ".m4a", ".aac", ".ogg", ".flac", ".opus"}
ARCHIVE_EXTS = {".zip", ".rar", ".7z", ".tar", ".gz", ".bz2", ".xz", ".tgz"}
APK_EXTS = {".apk", ".xapk", ".apks"}


def get_appdata_dir():
    base = os.environ.get("LOCALAPPDATA") or os.path.expanduser("~")
    path = os.path.join(base, "ScrcpyForWindows")
    os.makedirs(path, exist_ok=True)
    return path


def get_cache_dir():
    path = os.path.join(get_appdata_dir(), "cache")
    os.makedirs(path, exist_ok=True)
    return path


def resource_path(rel_path):
    meipass = getattr(sys, "_MEIPASS", None)
    if meipass:
        candidate = os.path.join(meipass, rel_path)
        if os.path.exists(candidate):
            return candidate
    if getattr(sys, "frozen", False):
        exe_candidate = os.path.join(os.path.dirname(sys.executable), rel_path)
        if os.path.exists(exe_candidate):
            return exe_candidate
    return os.path.join(os.path.dirname(os.path.abspath(__file__)), rel_path)


def resolve_bundled_engine():
    exe_dir = (
        os.path.dirname(sys.executable)
        if getattr(sys, "frozen", False)
        else os.path.dirname(os.path.abspath(__file__))
    )
    meipass = getattr(sys, "_MEIPASS", None)

    for folder in [
        os.path.join(exe_dir, "scrcpy_engine"),
        os.path.join(exe_dir, "_internal", "scrcpy_engine"),
        exe_dir,
    ]:
        if os.path.isfile(os.path.join(folder, "scrcpy.exe")):
            return folder

    if meipass:
        bundled_engine = os.path.join(meipass, "scrcpy_engine")
        if os.path.isfile(os.path.join(bundled_engine, "scrcpy.exe")):
            persistent_engine = os.path.join(get_appdata_dir(), f"engine_{APP_VERSION}")
            marker = os.path.join(persistent_engine, ".ready")
            if not os.path.isfile(
                os.path.join(persistent_engine, "scrcpy.exe")
            ) or not os.path.isfile(marker):
                os.makedirs(persistent_engine, exist_ok=True)
                shutil.copytree(bundled_engine, persistent_engine, dirs_exist_ok=True)
                with open(marker, "w", encoding="utf-8") as mf:
                    mf.write(APP_VERSION)
            return persistent_engine

    which_scrcpy = shutil.which("scrcpy.exe")
    if which_scrcpy:
        return os.path.dirname(which_scrcpy)
    return os.path.join(exe_dir, "scrcpy_engine")


def human_size(num_bytes):
    try:
        n = float(num_bytes)
    except Exception:
        return ""
    for unit in ["B", "KB", "MB", "GB", "TB"]:
        if n < 1024.0 or unit == "TB":
            return f"{int(n)} B" if unit == "B" else f"{n:.1f} {unit}"
        n /= 1024.0
    return ""


def make_zarchiver_icons():
    """Creates crisp 22x22 ZArchiver-style flat color icons using PIL."""
    specs = {
        "up": ("#52525B", "UP"),
        "folder": ("#F59E0B", "DIR"),
        "image": ("#10B981", "IMG"),
        "video": ("#8B5CF6", "VID"),
        "audio": ("#EC4899", "MP3"),
        "archive": ("#D97706", "ZIP"),
        "apk": ("#22C55E", "APK"),
        "file": ("#3B82F6", "DOC"),
    }
    icons = {}
    for key, (color, tag) in specs.items():
        img = Image.new("RGBA", (24, 22), (0, 0, 0, 0))
        draw = ImageDraw.Draw(img)
        if key == "folder":
            draw.rounded_rectangle([1, 5, 22, 20], radius=3, fill=color)
            draw.rounded_rectangle([1, 2, 11, 8], radius=2, fill=color)
            draw.rectangle([3, 8, 20, 10], fill="#FDE68A")
        elif key == "up":
            draw.rounded_rectangle([2, 3, 21, 19], radius=4, fill=color)
            draw.polygon([(11, 6), (6, 12), (9, 12), (9, 16), (13, 16), (13, 12), (16, 12)], fill="#FFFFFF")
        elif key == "image":
            draw.rounded_rectangle([2, 2, 21, 19], radius=3, fill=color)
            draw.ellipse([5, 5, 9, 9], fill="#FFFFFF")
            draw.polygon([(4, 17), (10, 11), (14, 15), (17, 12), (20, 17)], fill="#D1FAE5")
        elif key == "video":
            draw.rounded_rectangle([2, 2, 21, 19], radius=3, fill=color)
            draw.polygon([(9, 6), (9, 16), (17, 11)], fill="#FFFFFF")
        elif key == "apk":
            draw.rounded_rectangle([2, 2, 21, 19], radius=4, fill=color)
            draw.ellipse([7, 7, 16, 16], fill="#FFFFFF")
            draw.ellipse([9, 9, 11, 11], fill=color)
            draw.ellipse([13, 9, 15, 11], fill=color)
        elif key == "archive":
            draw.rounded_rectangle([2, 2, 21, 19], radius=3, fill=color)
            for y in range(4, 18, 3):
                draw.rectangle([10, y, 13, y + 1], fill="#FEF3C7")
        elif key == "audio":
            draw.rounded_rectangle([2, 2, 21, 19], radius=3, fill=color)
            draw.ellipse([6, 12, 11, 17], fill="#FFFFFF")
            draw.rectangle([10, 5, 12, 14], fill="#FFFFFF")
            draw.rectangle([10, 5, 16, 7], fill="#FFFFFF")
        else:
            draw.rounded_rectangle([3, 2, 20, 19], radius=3, fill=color)
            draw.rectangle([6, 6, 17, 8], fill="#DBEAFE")
            draw.rectangle([6, 10, 17, 12], fill="#DBEAFE")
            draw.rectangle([6, 14, 13, 16], fill="#DBEAFE")
        icons[key] = ImageTk.PhotoImage(img)
    return icons


def classify_file(name, is_dir):
    if is_dir:
        return "folder", "Folder"
    ext = os.path.splitext(name)[1].lower()
    if ext in IMAGE_EXTS:
        return "image", f"Image ({ext})"
    if ext in VIDEO_EXTS:
        return "video", f"Video ({ext})"
    if ext in APK_EXTS:
        return "apk", "Android APK"
    if ext in ARCHIVE_EXTS:
        return "archive", f"Archive ({ext})"
    if ext in AUDIO_EXTS:
        return "audio", f"Audio ({ext})"
    return "file", f"File ({ext or 'bin'})"


DEFAULT_CONFIG = {
    "theme": "Dark",
    "custom_engine_dir": "",
    "last_ip": "",
    "recent_ips": [],
    "keep_alive_screen_off": True,
    "saved_lock_pin": "",
    "profile": "Balanced (Default)",
    "max_size": "Default (Original)",
    "bitrate": "8M",
    "max_fps": "60",
    "video_codec": "h264",
    "audio_enabled": True,
    "audio_source": "output",
    "stay_awake": True,
    "turn_screen_off": False,
    "always_on_top": False,
    "fullscreen": False,
    "borderless": False,
    "show_touches": False,
    "read_only": False,
    "record_mp4": False,
}

PROFILES = {
    "Balanced (Default)": {
        "max_size": "Default (Original)",
        "bitrate": "8M",
        "max_fps": "60",
        "video_codec": "h264",
    },
    "Stealth Screen-Off Control": {
        "max_size": "1080",
        "bitrate": "8M",
        "max_fps": "60",
        "video_codec": "h264",
    },
    "Gaming Low-Latency (120 FPS)": {
        "max_size": "1080",
        "bitrate": "12M",
        "max_fps": "120",
        "video_codec": "h264",
    },
    "Ultra HD Recording (2K 24M)": {
        "max_size": "2160",
        "bitrate": "24M",
        "max_fps": "60",
        "video_codec": "h265",
    },
    "Smooth Wi-Fi Saver (720p)": {
        "max_size": "720",
        "bitrate": "4M",
        "max_fps": "30",
        "video_codec": "h264",
    },
}


class FloatingRemoteWindow(ctk.CTkToplevel):
    """Always-on-top compact remote with Scroll, Reels, Wake/Unlock, and Screen-Off controls."""

    def __init__(self, app_ref):
        super().__init__(app_ref)
        self.app_ref = app_ref
        self.title("Phone Remote")
        self.geometry("165x560")
        self.resizable(False, False)
        self.attributes("-topmost", True)

        ctk.CTkLabel(
            self, text="Smart Remote", font=ctk.CTkFont(size=13, weight="bold")
        ).pack(pady=(8, 4))

        # Wake / Lock pair
        top_pair = ctk.CTkFrame(self, fg_color="transparent")
        top_pair.pack(fill="x", padx=8, pady=2)
        ctk.CTkButton(
            top_pair,
            text="Wake",
            width=70,
            height=30,
            fg_color="#16A34A",
            hover_color="#15803D",
            command=self.app_ref.wake_and_unlock_phone,
        ).pack(side="left", padx=2)
        ctk.CTkButton(
            top_pair,
            text="Lock",
            width=70,
            height=30,
            fg_color="#DC2626",
            hover_color="#B91C1C",
            command=lambda: self.app_ref.send_keyevent("223"),
        ).pack(side="right", padx=2)

        # Scroll & Reel Controls
        ctk.CTkLabel(self, text="Scroll / Reels", font=ctk.CTkFont(size=11)).pack(pady=(4, 1))
        for text, fn in [
            ("Scroll Up ▲", lambda: self.app_ref.swipe_phone(540, 650, 540, 1450, 260)),
            ("Scroll Down ▼", lambda: self.app_ref.swipe_phone(540, 1450, 540, 650, 260)),
            ("Next Reel ⏬", lambda: self.app_ref.swipe_phone(540, 1650, 540, 320, 140)),
            ("Prev Reel ⏫", lambda: self.app_ref.swipe_phone(540, 320, 540, 1650, 140)),
        ]:
            ctk.CTkButton(
                self, text=text, height=30, width=145, fg_color="#2563EB", command=fn
            ).pack(pady=2, padx=8)

        ctk.CTkLabel(self, text="System Keys", font=ctk.CTkFont(size=11)).pack(pady=(6, 1))
        for label, code in [
            ("Home", "3"),
            ("Back", "4"),
            ("Recents", "187"),
            ("Notifications", "83"),
            ("Vol +", "24"),
            ("Vol -", "25"),
        ]:
            ctk.CTkButton(
                self,
                text=label,
                height=28,
                width=145,
                fg_color="#374151",
                hover_color="#4B5563",
                command=lambda k=code: self.app_ref.send_keyevent(k),
            ).pack(pady=2, padx=8)

        ctk.CTkButton(
            self,
            text="Screenshot to PC",
            height=32,
            width=145,
            fg_color="#059669",
            hover_color="#047857",
            command=self.app_ref.capture_screenshot_to_pc,
        ).pack(pady=(6, 8), padx=8)


class ScrcpyForWindowsApp(ctk.CTk):
    def __init__(self):
        super().__init__()
        self.config_path = os.path.join(get_appdata_dir(), "config.json")
        self.cfg = self.load_config()

        ctk.set_appearance_mode(self.cfg.get("theme", "Dark"))
        ctk.set_default_color_theme("blue")

        self.title(f"{APP_NAME} v{APP_VERSION}")
        self.geometry("1180x730")
        self.minsize(1020, 640)
        self.apply_window_icon()

        custom_dir = self.cfg.get("custom_engine_dir", "")
        if custom_dir and os.path.isfile(os.path.join(custom_dir, "scrcpy.exe")):
            self.engine_dir = custom_dir
        else:
            self.engine_dir = resolve_bundled_engine()

        self.adb_path = os.path.join(self.engine_dir, "adb.exe")
        self.scrcpy_path = os.path.join(self.engine_dir, "scrcpy.exe")

        self.current_remote_dir = "/sdcard/Download/"
        self.current_pc_dir = os.path.join(os.path.expanduser("~"), "Downloads")
        if not os.path.isdir(self.current_pc_dir):
            self.current_pc_dir = os.path.expanduser("~")

        self.remote_entries = []
        self.pc_entries = []
        self.internal_clipboard = None  # {"source": "phone"|"pc", "paths": [...]}
        self.floating_remote = None
        self.preview_ctk_img = None
        self.last_preview_local = None
        self.wifi_scan_running = False

        self.recordings_dir = os.path.join(
            os.path.expanduser("~"), "Videos", "ScrcpyForWindows"
        )
        os.makedirs(self.recordings_dir, exist_ok=True)

        self.z_icons = make_zarchiver_icons()
        self.configure_treeview_style()

        self.build_header()
        self.build_tabs()
        self.build_footer()

        self.protocol("WM_DELETE_WINDOW", self.on_close)
        self.after(250, self.refresh_devices)
        self.start_keepalive_loop()

    def apply_window_icon(self):
        ico = resource_path(os.path.join("assets", "app.ico"))
        if os.path.isfile(ico):
            try:
                self.iconbitmap(ico)
            except Exception:
                pass

    def configure_treeview_style(self):
        style = ttk.Style(self)
        try:
            style.theme_use("clam")
        except Exception:
            pass
        style.configure(
            "ZArchiver.Treeview",
            background="#141619",
            foreground="#F3F4F6",
            fieldbackground="#141619",
            borderwidth=0,
            rowheight=30,
            font=("Segoe UI", 10),
        )
        style.configure(
            "ZArchiver.Treeview.Heading",
            background="#22262E",
            foreground="#E5E7EB",
            relief="flat",
            font=("Segoe UI", 10, "bold"),
        )
        style.map(
            "ZArchiver.Treeview",
            background=[("selected", "#1D4ED8")],
            foreground=[("selected", "#FFFFFF")],
        )

    def load_config(self):
        data = dict(DEFAULT_CONFIG)
        if os.path.isfile(self.config_path):
            try:
                with open(self.config_path, "r", encoding="utf-8") as f:
                    loaded = json.load(f)
                if isinstance(loaded, dict):
                    data.update(loaded)
            except Exception:
                pass
        return data

    def save_config(self):
        self.cfg["keep_alive_screen_off"] = bool(self.sw_keepalive.get())
        self.cfg["saved_lock_pin"] = self.pin_entry.get().strip()
        self.cfg["profile"] = self.profile_var.get()
        self.cfg["max_size"] = self.res_var.get()
        self.cfg["bitrate"] = self.bitrate_var.get()
        self.cfg["max_fps"] = self.fps_var.get()
        self.cfg["video_codec"] = self.codec_var.get()
        self.cfg["audio_enabled"] = bool(self.sw_audio.get())
        self.cfg["audio_source"] = self.audio_src_var.get()
        self.cfg["stay_awake"] = bool(self.sw_awake.get())
        self.cfg["turn_screen_off"] = bool(self.sw_screen_off.get())
        self.cfg["always_on_top"] = bool(self.sw_top.get())
        self.cfg["fullscreen"] = bool(self.sw_fullscreen.get())
        self.cfg["borderless"] = bool(self.sw_borderless.get())
        self.cfg["show_touches"] = bool(self.sw_touches.get())
        self.cfg["read_only"] = bool(self.sw_readonly.get())
        self.cfg["record_mp4"] = bool(self.sw_record.get())
        ip_now = self.connect_ip_entry.get().strip()
        if ip_now:
            self.cfg["last_ip"] = ip_now
        try:
            with open(self.config_path, "w", encoding="utf-8") as f:
                json.dump(self.cfg, f, indent=2)
        except Exception:
            pass

    def on_close(self):
        self.save_config()
        self.destroy()

    def run_cmd(self, args, timeout=20):
        try:
            res = subprocess.run(
                args,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                stdin=subprocess.DEVNULL,
                creationflags=NO_WINDOW,
                timeout=timeout,
            )
            out = ((res.stdout or "") + "\n" + (res.stderr or "")).strip()
            return res.returncode == 0, out
        except Exception as e:
            return False, str(e)

    def set_status(self, text):
        self.after(0, lambda: self.status_label.configure(text=text))

    # ---------------- KEEP-ALIVE LOOP (WORKS EVEN WHEN PHONE IS OFF) ----------------
    def start_keepalive_loop(self):
        def loop():
            while True:
                time.sleep(18)
                try:
                    if not self.cfg.get("keep_alive_screen_off", True):
                        continue
                    if not os.path.isfile(self.adb_path):
                        continue
                    serial = self.get_selected_serial()
                    last_ip = self.cfg.get("last_ip", "").strip()
                    if serial and ":" in serial:
                        ok, out = self.run_cmd([self.adb_path, "-s", serial, "get-state"], timeout=5)
                        if not ok or "device" not in out:
                            self.run_cmd([self.adb_path, "connect", serial], timeout=6)
                    elif not serial and last_ip:
                        # Auto reconnect last wireless device silently if phone comes back online
                        ok, out = self.run_cmd([self.adb_path, "connect", last_ip], timeout=5)
                        if ok and "connected to" in out.lower():
                            self.refresh_devices()
                except Exception:
                    pass

        threading.Thread(target=loop, daemon=True).start()

    # ---------------- UI HEADER & FOOTER ----------------
    def build_header(self):
        top = ctk.CTkFrame(self, corner_radius=12)
        top.pack(fill="x", padx=14, pady=(10, 5))

        png_path = resource_path(os.path.join("assets", "icon.png"))
        if os.path.isfile(png_path):
            try:
                pil_img = Image.open(png_path)
                self.logo_img = ctk.CTkImage(
                    light_image=pil_img, dark_image=pil_img, size=(36, 36)
                )
                ctk.CTkLabel(top, image=self.logo_img, text="").pack(
                    side="left", padx=(14, 6), pady=8
                )
            except Exception:
                pass

        title_box = ctk.CTkFrame(top, fg_color="transparent")
        title_box.pack(side="left", padx=(4, 10), pady=6)
        ctk.CTkLabel(
            title_box,
            text="Scrcpy for Windows v2",
            font=ctk.CTkFont(size=19, weight="bold"),
        ).pack(anchor="w")
        ctk.CTkLabel(
            title_box,
            text="Wireless Auto-Reconnect • Screen-Off Control • ZArchiver PC⇄Phone Explorer",
            font=ctk.CTkFont(size=11),
            text_color=("gray35", "gray70"),
        ).pack(anchor="w")

        ctk.CTkButton(
            top,
            text="Start Mirroring",
            width=145,
            height=36,
            fg_color="#16A34A",
            hover_color="#15803D",
            font=ctk.CTkFont(size=13, weight="bold"),
            command=lambda: self.launch_scrcpy(force_screen_off=False),
        ).pack(side="right", padx=(5, 12), pady=8)

        ctk.CTkButton(
            top,
            text="Mirror (Phone Screen OFF)",
            width=185,
            height=36,
            fg_color="#7C3AED",
            hover_color="#6D28D9",
            font=ctk.CTkFont(size=12, weight="bold"),
            command=lambda: self.launch_scrcpy(force_screen_off=True),
        ).pack(side="right", padx=5, pady=8)

        ctk.CTkButton(
            top, text="Refresh", width=80, height=36, command=self.refresh_devices
        ).pack(side="right", padx=4, pady=8)

        self.device_var = ctk.StringVar(value="No Device Connected")
        self.device_menu = ctk.CTkOptionMenu(
            top,
            variable=self.device_var,
            values=["No Device Connected"],
            width=220,
            height=36,
            command=lambda _v: self.on_device_changed(),
        )
        self.device_menu.pack(side="right", padx=5, pady=8)

    def build_footer(self):
        bar = ctk.CTkFrame(self, height=28, corner_radius=8)
        bar.pack(fill="x", padx=14, pady=(0, 8))
        engine_ok = os.path.isfile(self.scrcpy_path) and os.path.isfile(self.adb_path)
        init_msg = (
            "Ready — Built-in Scrcpy & ADB active. Tip: Use Ctrl+C / Ctrl+V inside File Manager just like USB cable!"
            if engine_ok
            else "Engine check: Built-in scrcpy/adb not detected yet."
        )
        self.status_label = ctk.CTkLabel(
            bar, text=init_msg, font=ctk.CTkFont(size=12), anchor="w"
        )
        self.status_label.pack(side="left", padx=12, pady=3)

    def build_tabs(self):
        self.tabs = ctk.CTkTabview(self)
        self.tabs.pack(fill="both", expand=True, padx=14, pady=(0, 6))

        self.tab_devices = self.tabs.add("Devices & Wi-Fi Radar")
        self.tab_files = self.tabs.add("File Manager (ZArchiver)")
        self.tab_controls = self.tabs.add("Virtual Buttons & Screen-Off")
        self.tab_options = self.tabs.add("Scrcpy Options")
        self.tab_terminal = self.tabs.add("ADB Terminal")
        self.tab_about = self.tabs.add("Settings & Guide")

        self.setup_devices_tab()
        self.setup_files_tab()
        self.setup_controls_tab()
        self.setup_options_tab()
        self.setup_terminal_tab()
        self.setup_about_tab()

    # ---------------- TAB 1: DEVICES, RECENT IPs & HOME WI-FI SCANNER ----------------
    def setup_devices_tab(self):
        main_grid = ctk.CTkFrame(self.tab_devices, fg_color="transparent")
        main_grid.pack(fill="both", expand=True, padx=4, pady=4)
        main_grid.columnconfigure(0, weight=5)
        main_grid.columnconfigure(1, weight=6)
        main_grid.rowconfigure(1, weight=1)

        # Top-Left: Wireless Connect + Auto-Saved Recent IPs
        conn_card = ctk.CTkFrame(main_grid, corner_radius=10)
        conn_card.grid(row=0, column=0, sticky="nsew", padx=6, pady=5)

        ctk.CTkLabel(
            conn_card,
            text="Wireless ADB & Auto-Saved Recent IPs",
            font=ctk.CTkFont(size=15, weight="bold"),
        ).pack(anchor="w", padx=12, pady=(10, 4))

        ip_row = ctk.CTkFrame(conn_card, fg_color="transparent")
        ip_row.pack(fill="x", padx=12, pady=4)

        self.connect_ip_entry = ctk.CTkEntry(
            ip_row, placeholder_text="e.g. 192.168.1.15:5555"
        )
        if self.cfg.get("last_ip"):
            self.connect_ip_entry.insert(0, self.cfg["last_ip"])
        self.connect_ip_entry.pack(side="left", fill="x", expand=True, padx=(0, 6))

        ctk.CTkButton(
            ip_row,
            text="Connect & Save",
            width=125,
            fg_color="#16A34A",
            hover_color="#15803D",
            command=self.wireless_connect,
        ).pack(side="right")

        action_row = ctk.CTkFrame(conn_card, fg_color="transparent")
        action_row.pack(fill="x", padx=12, pady=4)
        ctk.CTkButton(
            action_row,
            text="1-Click USB -> Wi-Fi Mode",
            fg_color="#2563EB",
            hover_color="#1D4ED8",
            command=self.auto_switch_usb_to_wifi,
        ).pack(side="left", expand=True, fill="x", padx=(0, 4))
        ctk.CTkButton(
            action_row,
            text="Disconnect All",
            width=110,
            fg_color="#DC2626",
            hover_color="#B91C1C",
            command=self.disconnect_all,
        ).pack(side="right", padx=(4, 0))

        self.sw_keepalive = ctk.CTkSwitch(
            conn_card,
            text="Keep Connected Even When Phone Screen is OFF",
            command=self.apply_phone_stay_alive_policy,
        )
        if self.cfg.get("keep_alive_screen_off", True):
            self.sw_keepalive.select()
        self.sw_keepalive.pack(anchor="w", padx=12, pady=(4, 6))

        ctk.CTkLabel(
            conn_card,
            text="Recent & Saved IPs (1-Click Reconnect):",
            font=ctk.CTkFont(size=12, weight="bold"),
        ).pack(anchor="w", padx=12, pady=(4, 2))

        self.recent_ips_frame = ctk.CTkScrollableFrame(conn_card, height=115)
        self.recent_ips_frame.pack(fill="x", padx=12, pady=(2, 10))
        self.render_recent_ips()

        # Top-Right: Home Wi-Fi Devices Radar + Android 11+ Pairing
        right_card = ctk.CTkFrame(main_grid, corner_radius=10)
        right_card.grid(row=0, column=1, sticky="nsew", padx=6, pady=5)

        radar_hdr = ctk.CTkFrame(right_card, fg_color="transparent")
        radar_hdr.pack(fill="x", padx=12, pady=(10, 4))
        ctk.CTkLabel(
            radar_hdr,
            text="Home Wi-Fi Connected Devices",
            font=ctk.CTkFont(size=15, weight="bold"),
        ).pack(side="left")
        ctk.CTkButton(
            radar_hdr,
            text="Scan My Wi-Fi Network",
            width=165,
            fg_color="#0284C7",
            hover_color="#0369A1",
            command=self.scan_home_wifi_devices,
        ).pack(side="right")

        ctk.CTkLabel(
            right_card,
            text="Click 'Connect / Prompt' on your phone's IP to send an ADB Allow prompt or connect instantly:",
            font=ctk.CTkFont(size=11),
            text_color=("gray35", "gray70"),
        ).pack(anchor="w", padx=12, pady=(0, 4))

        self.wifi_list_frame = ctk.CTkScrollableFrame(right_card, height=130)
        self.wifi_list_frame.pack(fill="x", padx=12, pady=4)
        ctk.CTkLabel(
            self.wifi_list_frame,
            text="Click 'Scan My Wi-Fi Network' to list phones & devices on your home router.",
            text_color="gray60",
        ).pack(anchor="w", padx=6, pady=8)

        # Compact Android 11+ Wireless Pairing bar
        pair_bar = ctk.CTkFrame(right_card, corner_radius=8)
        pair_bar.pack(fill="x", padx=12, pady=(6, 10))
        ctk.CTkLabel(
            pair_bar, text="Android 11+ Pair:", font=ctk.CTkFont(size=12, weight="bold")
        ).pack(side="left", padx=(8, 4), pady=8)
        self.pair_ip_entry = ctk.CTkEntry(
            pair_bar, placeholder_text="Pair IP:Port", width=155
        )
        self.pair_ip_entry.pack(side="left", padx=3, pady=8)
        self.pair_code_entry = ctk.CTkEntry(
            pair_bar, placeholder_text="6-Digit Code", width=105
        )
        self.pair_code_entry.pack(side="left", padx=3, pady=8)
        ctk.CTkButton(
            pair_bar, text="Pair", width=75, command=self.wireless_pair
        ).pack(side="left", padx=(4, 8), pady=8)

        # Bottom Log Box
        self.device_status_box = ctk.CTkTextbox(
            main_grid, height=120, font=ctk.CTkFont(family="Consolas", size=12)
        )
        self.device_status_box.grid(
            row=1, column=0, columnspan=2, sticky="nsew", padx=6, pady=(4, 4)
        )

    def add_recent_ip(self, addr, label=""):
        addr = addr.strip()
        if not addr:
            return
        self.cfg["last_ip"] = addr
        recents = list(self.cfg.get("recent_ips", []))
        recents = [item for item in recents if item.get("ip") != addr]
        recents.insert(
            0,
            {
                "ip": addr,
                "label": label or "Saved Phone",
                "time": datetime.datetime.now().strftime("%d %b %H:%M"),
            },
        )
        self.cfg["recent_ips"] = recents[:12]
        self.save_config()
        self.after(0, self.render_recent_ips)

    def remove_recent_ip(self, addr):
        self.cfg["recent_ips"] = [
            item for item in self.cfg.get("recent_ips", []) if item.get("ip") != addr
        ]
        self.save_config()
        self.render_recent_ips()

    def render_recent_ips(self):
        for child in self.recent_ips_frame.winfo_children():
            child.destroy()
        recents = self.cfg.get("recent_ips", [])
        if not recents:
            ctk.CTkLabel(
                self.recent_ips_frame,
                text="No saved IPs yet — connect once and it will stay saved here forever.",
                text_color="gray60",
                font=ctk.CTkFont(size=11),
            ).pack(anchor="w", padx=6, pady=6)
            return

        for entry in recents:
            ip_val = entry.get("ip", "")
            lbl = entry.get("label", "")
            row = ctk.CTkFrame(self.recent_ips_frame, corner_radius=6)
            row.pack(fill="x", padx=2, pady=2)
            ctk.CTkLabel(
                row,
                text=f"{ip_val}   ({lbl})",
                font=ctk.CTkFont(family="Consolas", size=12, weight="bold"),
            ).pack(side="left", padx=8, pady=4)
            ctk.CTkButton(
                row,
                text="✕",
                width=28,
                height=24,
                fg_color="#4B5563",
                hover_color="#DC2626",
                command=lambda a=ip_val: self.remove_recent_ip(a),
            ).pack(side="right", padx=(2, 6), pady=4)
            ctk.CTkButton(
                row,
                text="Reconnect",
                width=88,
                height=24,
                fg_color="#16A34A",
                hover_color="#15803D",
                command=lambda a=ip_val: self.quick_reconnect_ip(a),
            ).pack(side="right", padx=3, pady=4)

    def quick_reconnect_ip(self, addr):
        self.connect_ip_entry.delete(0, "end")
        self.connect_ip_entry.insert(0, addr)
        self.wireless_connect(addr)

    def get_local_ipv4(self):
        try:
            s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            s.connect(("8.8.8.8", 80))
            ip = s.getsockname()[0]
            s.close()
            return ip
        except Exception:
            return None

    def scan_home_wifi_devices(self):
        if self.wifi_scan_running:
            return
        self.wifi_scan_running = True

        for child in self.wifi_list_frame.winfo_children():
            child.destroy()
        ctk.CTkLabel(
            self.wifi_list_frame,
            text="Scanning home Wi-Fi network for phones & open ADB ports...",
            text_color="#38BDF8",
        ).pack(anchor="w", padx=6, pady=8)

        def worker():
            found = {}
            local_ip = self.get_local_ipv4()

            # 1. Check ADB mDNS wireless debugging services first
            if os.path.isfile(self.adb_path):
                ok_m, mdns_out = self.run_cmd([self.adb_path, "mdns", "services"], timeout=5)
                if ok_m:
                    for line in mdns_out.splitlines():
                        m = re.search(r"(\d+\.\d+\.\d+\.\d+):(\d+)", line)
                        if m:
                            ip_h, port_h = m.group(1), int(m.group(2))
                            found[ip_h] = {
                                "ip": ip_h,
                                "port": port_h,
                                "adb_open": True,
                                "tag": f"Android Wireless ADB (:{port_h})",
                            }

            # 2. Fast subnet ping/port probe + ARP cache read
            if local_ip and "." in local_ip:
                prefix = ".".join(local_ip.split(".")[:3])

                def probe_host(host_ip):
                    if host_ip == local_ip:
                        return None
                    # Check TCP 5555 (ADB) quickly
                    try:
                        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
                            sock.settimeout(0.22)
                            if sock.connect_ex((host_ip, 5555)) == 0:
                                return (host_ip, 5555, True)
                    except Exception:
                        pass
                    # Light TCP probe on 62078/8080/5353 to populate ARP table fast without slow ping
                    for p in (5555, 8080):
                        try:
                            with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s2:
                                s2.settimeout(0.08)
                                s2.connect_ex((host_ip, p))
                        except Exception:
                            pass
                    return None

                # Also fire ultra-fast Windows ping -n 1 -w 120 across subnet in pool
                def ping_and_check(i):
                    h_ip = f"{prefix}.{i}"
                    if h_ip == local_ip:
                        return None
                    try:
                        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
                            sock.settimeout(0.18)
                            if sock.connect_ex((h_ip, 5555)) == 0:
                                return (h_ip, 5555, True)
                    except Exception:
                        pass
                    if sys.platform.startswith("win"):
                        res = subprocess.run(
                            ["ping", "-n", "1", "-w", "140", h_ip],
                            capture_output=True,
                            text=True,
                            stdin=subprocess.DEVNULL,
                            creationflags=NO_WINDOW,
                        )
                        if "TTL=" in (res.stdout or "").upper():
                            return (h_ip, 5555, False)
                    return None

                with concurrent.futures.ThreadPoolExecutor(max_workers=64) as ex:
                    futures = [ex.submit(ping_and_check, i) for i in range(1, 255)]
                    for fut in concurrent.futures.as_completed(futures):
                        res = fut.result()
                        if res:
                            ip_h, port_h, is_adb = res
                            if ip_h not in found or is_adb:
                                found[ip_h] = {
                                    "ip": ip_h,
                                    "port": port_h,
                                    "adb_open": is_adb,
                                    "tag": "ADB Port 5555 Ready!" if is_adb else "Active on Home Wi-Fi",
                                }

                # Parse arp -a for any phone blocking ICMP ping
                ok_a, arp_out = self.run_cmd(["arp", "-a"], timeout=5)
                if ok_a:
                    for line in arp_out.splitlines():
                        m = re.search(
                            r"(\d+\.\d+\.\d+\.\d+)\s+([0-9a-fA-F-]{17})\s+dynamic", line
                        )
                        if m:
                            ip_a, mac_a = m.group(1), m.group(2)
                            if ip_a.startswith(prefix + ".") and ip_a != local_ip and not ip_a.endswith(".255"):
                                if ip_a not in found:
                                    found[ip_a] = {
                                        "ip": ip_a,
                                        "port": 5555,
                                        "adb_open": False,
                                        "tag": f"Wi-Fi Device ({mac_a})",
                                    }

            items = sorted(
                found.values(),
                key=lambda x: (not x["adb_open"], [int(p) for p in x["ip"].split(".")]),
            )

            def render_wifi():
                self.wifi_scan_running = False
                for child in self.wifi_list_frame.winfo_children():
                    child.destroy()
                if not items:
                    ctk.CTkLabel(
                        self.wifi_list_frame,
                        text="No other devices detected on this Wi-Fi subnet.",
                        text_color="gray60",
                    ).pack(anchor="w", padx=6, pady=6)
                    return

                for dev in items:
                    row = ctk.CTkFrame(self.wifi_list_frame, corner_radius=6)
                    row.pack(fill="x", padx=2, pady=2)
                    badge_col = "#22C55E" if dev["adb_open"] else "#9CA3AF"
                    ctk.CTkLabel(
                        row,
                        text=f"{dev['ip']}   —   {dev['tag']}",
                        text_color=badge_col,
                        font=ctk.CTkFont(family="Consolas", size=12, weight="bold"),
                    ).pack(side="left", padx=8, pady=4)
                    target = f"{dev['ip']}:{dev['port']}"
                    ctk.CTkButton(
                        row,
                        text="Connect / Prompt",
                        width=125,
                        height=25,
                        fg_color="#16A34A" if dev["adb_open"] else "#2563EB",
                        command=lambda t=target, ip_only=dev["ip"]: self.connect_or_prompt_wifi_device(t, ip_only),
                    ).pack(side="right", padx=6, pady=4)

                self.set_status(f"Wi-Fi Scan complete: {len(items)} device(s) found on home network.")

            self.after(0, render_wifi)

        threading.Thread(target=worker, daemon=True).start()

    def connect_or_prompt_wifi_device(self, addr, ip_only):
        self.connect_ip_entry.delete(0, "end")
        self.connect_ip_entry.insert(0, addr)

        def worker():
            self.set_status(f"Sending Wireless ADB request to {addr}...")
            if sys.platform.startswith("win"):
                subprocess.run(
                    ["ping", "-n", "1", "-w", "300", ip_only],
                    capture_output=True,
                    stdin=subprocess.DEVNULL,
                    creationflags=NO_WINDOW,
                )
            ok, out = self.run_cmd([self.adb_path, "connect", addr], timeout=10)
            self.log_device_box(f"[{addr}] {out}")
            low = out.lower()
            if "connected" in low or "already connected" in low:
                self.add_recent_ip(addr, "Wi-Fi Phone")
                self.set_status(
                    f"Connected to {addr}! Check your phone screen if 'Allow Debugging' popup appears."
                )
                self.refresh_devices()
            elif "unauthorized" in low or "failed to authenticate" in low:
                self.add_recent_ip(addr, "Wi-Fi Phone")
                self.set_status(
                    f"Notification sent to {ip_only}! Tap 'Allow' on your phone screen now."
                )
                self.refresh_devices()
            else:
                self.set_status(
                    f"{ip_only} responded on Wi-Fi, but port 5555 is closed. Enable Wireless Debugging (Pair) or connect USB once."
                )

        threading.Thread(target=worker, daemon=True).start()

    # ---------------- TAB 2: ZARCHIVER DUAL-PANE FILE MANAGER + PREVIEW + COPY/PASTE ----------------
    def setup_files_tab(self):
        # Top Action & ZArchiver Quick Jump Bar
        top_bar = ctk.CTkFrame(self.tab_files, fg_color="transparent")
        top_bar.pack(fill="x", padx=6, pady=(4, 2))

        ctk.CTkLabel(
            top_bar, text="Phone Quick Jump:", font=ctk.CTkFont(size=12, weight="bold")
        ).pack(side="left", padx=(4, 6))
        for name, path in [
            ("Internal Storage", "/sdcard/"),
            ("Download", "/sdcard/Download/"),
            ("DCIM / Camera", "/sdcard/DCIM/Camera/"),
            ("Pictures", "/sdcard/Pictures/"),
            ("WhatsApp Media", "/sdcard/Android/media/com.whatsapp/WhatsApp/Media/"),
            ("Movies", "/sdcard/Movies/"),
        ]:
            ctk.CTkButton(
                top_bar,
                text=name,
                height=27,
                width=112,
                fg_color="#27272A",
                hover_color="#3F3F46",
                command=lambda p=path: self.jump_to_remote_path(p),
            ).pack(side="left", padx=2)

        # Search filter on right
        self.file_search_var = tk.StringVar()
        self.file_search_var.trace_add("write", lambda *_: self.render_phone_tree())
        ctk.CTkEntry(
            top_bar,
            textvariable=self.file_search_var,
            placeholder_text="Search phone folder...",
            width=180,
            height=27,
        ).pack(side="right", padx=4)

        # ZArchiver Copy/Paste/Transfer Toolbar
        action_bar = ctk.CTkFrame(self.tab_files, corner_radius=8)
        action_bar.pack(fill="x", padx=6, pady=4)

        ctk.CTkButton(
            action_bar,
            text="Send PC File -> Phone >>",
            height=30,
            fg_color="#16A34A",
            hover_color="#15803D",
            command=self.send_selected_pc_to_phone,
        ).pack(side="left", padx=(8, 4), pady=5)

        ctk.CTkButton(
            action_bar,
            text="<< Send Phone File -> PC",
            height=30,
            fg_color="#2563EB",
            hover_color="#1D4ED8",
            command=self.send_selected_phone_to_pc,
        ).pack(side="left", padx=4, pady=5)

        ctk.CTkButton(
            action_bar,
            text="Copy Phone File (Ctrl+C)",
            height=30,
            fg_color="#374151",
            hover_color="#4B5563",
            command=self.copy_phone_selection_to_clipboard,
        ).pack(side="left", padx=4, pady=5)

        ctk.CTkButton(
            action_bar,
            text="Paste to Phone (Ctrl+V)",
            height=30,
            fg_color="#D97706",
            hover_color="#B45309",
            command=self.paste_into_phone,
        ).pack(side="left", padx=4, pady=5)

        ctk.CTkButton(
            action_bar,
            text="Extract ZIP",
            height=30,
            width=90,
            fg_color="#4B5563",
            command=self.extract_selected_archive_on_phone,
        ).pack(side="left", padx=3, pady=5)

        ctk.CTkButton(
            action_bar,
            text="New Folder",
            height=30,
            width=90,
            fg_color="#4B5563",
            command=self.create_remote_folder,
        ).pack(side="left", padx=3, pady=5)

        ctk.CTkButton(
            action_bar,
            text="Delete",
            height=30,
            width=70,
            fg_color="#DC2626",
            hover_color="#B91C1C",
            command=self.delete_selected_phone_item,
        ).pack(side="right", padx=(3, 8), pady=5)

        ctk.CTkButton(
            action_bar,
            text="Open on PC",
            height=30,
            width=95,
            fg_color="#7C3AED",
            hover_color="#6D28D9",
            command=self.open_selected_phone_file_on_pc,
        ).pack(side="right", padx=3, pady=5)

        # 3-Column Layout: [PC Explorer] | [Phone ZArchiver Explorer] | [Live Preview]
        body = ctk.CTkFrame(self.tab_files, fg_color="transparent")
        body.pack(fill="both", expand=True, padx=6, pady=4)
        body.columnconfigure(0, weight=3)
        body.columnconfigure(1, weight=5)
        body.columnconfigure(2, weight=2)
        body.rowconfigure(0, weight=1)

        # --- LEFT PANE: PC FOLDER EXPLORER ---
        pc_card = ctk.CTkFrame(body, corner_radius=10)
        pc_card.grid(row=0, column=0, sticky="nsew", padx=(0, 4))

        pc_hdr = ctk.CTkFrame(pc_card, fg_color="transparent")
        pc_hdr.pack(fill="x", padx=8, pady=(6, 2))
        ctk.CTkLabel(
            pc_hdr, text="PC Computer Files", font=ctk.CTkFont(size=13, weight="bold")
        ).pack(side="left")
        for lbl, sub in [("Desktop", "Desktop"), ("Downloads", "Downloads"), ("Videos", "Videos")]:
            p_dir = os.path.join(os.path.expanduser("~"), sub)
            ctk.CTkButton(
                pc_hdr,
                text=lbl,
                width=62,
                height=22,
                fg_color="#374151",
                command=lambda d=p_dir: self.load_pc_dir(d),
            ).pack(side="right", padx=2)

        pc_nav = ctk.CTkFrame(pc_card, fg_color="transparent")
        pc_nav.pack(fill="x", padx=8, pady=3)
        self.pc_path_entry = ctk.CTkEntry(pc_nav, height=28)
        self.pc_path_entry.insert(0, self.current_pc_dir)
        self.pc_path_entry.pack(side="left", fill="x", expand=True, padx=(0, 4))
        self.pc_path_entry.bind("<Return>", lambda _e: self.load_pc_dir(self.pc_path_entry.get()))
        ctk.CTkButton(
            pc_nav, text="Browse", width=62, height=28, command=self.browse_pc_dir
        ).pack(side="right")

        pc_tree_wrap = tk.Frame(pc_card, bg="#141619")
        pc_tree_wrap.pack(fill="both", expand=True, padx=8, pady=(2, 8))
        self.pc_tree = ttk.Treeview(
            pc_tree_wrap,
            columns=("size",),
            show="tree headings",
            style="ZArchiver.Treeview",
            selectmode="extended",
        )
        self.pc_tree.heading("#0", text="PC File / Folder", anchor="w")
        self.pc_tree.heading("size", text="Size", anchor="e")
        self.pc_tree.column("#0", width=185, anchor="w")
        self.pc_tree.column("size", width=70, anchor="e")

        pc_scroll = ttk.Scrollbar(pc_tree_wrap, orient="vertical", command=self.pc_tree.yview)
        self.pc_tree.configure(yscrollcommand=pc_scroll.set)
        self.pc_tree.pack(side="left", fill="both", expand=True)
        pc_scroll.pack(side="right", fill="y")

        self.pc_tree.bind("<Double-Button-1>", self.on_pc_double_click)
        self.pc_tree.bind("<Control-c>", lambda _e: self.copy_pc_selection_to_clipboard())
        self.pc_tree.bind("<Control-v>", lambda _e: self.paste_into_pc())

        # --- CENTER PANE: ZARCHIVER PHONE EXPLORER ---
        phone_card = ctk.CTkFrame(body, corner_radius=10)
        phone_card.grid(row=0, column=1, sticky="nsew", padx=4)

        ph_nav = ctk.CTkFrame(phone_card, fg_color="transparent")
        ph_nav.pack(fill="x", padx=8, pady=(6, 3))
        ctk.CTkLabel(
            ph_nav,
            text="Android ZArchiver",
            text_color="#F59E0B",
            font=ctk.CTkFont(size=13, weight="bold"),
        ).pack(side="left", padx=(2, 8))

        self.path_entry = ctk.CTkEntry(ph_nav, height=28)
        self.path_entry.insert(0, self.current_remote_dir)
        self.path_entry.pack(side="left", fill="x", expand=True, padx=(0, 4))
        self.path_entry.bind("<Return>", lambda _e: self.list_remote_files())

        ctk.CTkButton(
            ph_nav, text="Refresh", width=65, height=28, command=self.list_remote_files
        ).pack(side="right", padx=2)
        ctk.CTkButton(
            ph_nav, text="Up", width=48, height=28, command=self.go_up_folder
        ).pack(side="right", padx=2)

        ph_tree_wrap = tk.Frame(phone_card, bg="#141619")
        ph_tree_wrap.pack(fill="both", expand=True, padx=8, pady=(2, 8))

        self.phone_tree = ttk.Treeview(
            ph_tree_wrap,
            columns=("type", "size", "date"),
            show="tree headings",
            style="ZArchiver.Treeview",
            selectmode="extended",
        )
        self.phone_tree.heading("#0", text="Name", anchor="w")
        self.phone_tree.heading("type", text="Category", anchor="w")
        self.phone_tree.heading("size", text="Size", anchor="e")
        self.phone_tree.heading("date", text="Modified", anchor="w")
        self.phone_tree.column("#0", width=240, anchor="w")
        self.phone_tree.column("type", width=95, anchor="w")
        self.phone_tree.column("size", width=80, anchor="e")
        self.phone_tree.column("date", width=110, anchor="w")

        ph_scroll = ttk.Scrollbar(ph_tree_wrap, orient="vertical", command=self.phone_tree.yview)
        self.phone_tree.configure(yscrollcommand=ph_scroll.set)
        self.phone_tree.pack(side="left", fill="both", expand=True)
        ph_scroll.pack(side="right", fill="y")

        self.phone_tree.bind("<Double-Button-1>", self.on_phone_double_click)
        self.phone_tree.bind("<<TreeviewSelect>>", self.on_phone_select_preview)
        self.phone_tree.bind("<Control-c>", lambda _e: self.copy_phone_selection_to_clipboard())
        self.phone_tree.bind("<Control-v>", lambda _e: self.paste_into_phone())
        self.phone_tree.bind("<Button-3>", self.show_phone_context_menu)

        self.phone_menu = tk.Menu(self, tearoff=0, bg="#1F2937", fg="#F9FAFB")
        self.phone_menu.add_command(label="Open / Preview on PC", command=self.open_selected_phone_file_on_pc)
        self.phone_menu.add_command(label="Copy to PC / Clipboard (Ctrl+C)", command=self.copy_phone_selection_to_clipboard)
        self.phone_menu.add_command(label="Paste PC File Here (Ctrl+V)", command=self.paste_into_phone)
        self.phone_menu.add_separator()
        self.phone_menu.add_command(label="Send to Left PC Folder", command=self.send_selected_phone_to_pc)
        self.phone_menu.add_command(label="Extract Archive Here", command=self.extract_selected_archive_on_phone)
        self.phone_menu.add_command(label="Rename", command=self.rename_selected_phone_item)
        self.phone_menu.add_command(label="Delete", command=self.delete_selected_phone_item)

        # --- RIGHT PANE: LIVE IMAGE & MEDIA PREVIEW ---
        prev_card = ctk.CTkFrame(body, corner_radius=10, width=230)
        prev_card.grid(row=0, column=2, sticky="nsew", padx=(4, 0))

        ctk.CTkLabel(
            prev_card, text="Live Preview", font=ctk.CTkFont(size=14, weight="bold")
        ).pack(pady=(10, 4))

        self.preview_img_label = ctk.CTkLabel(
            prev_card,
            text="Select any image\n(.jpg / .png / .webp)\nto see live preview",
            width=200,
            height=220,
            fg_color="#18181B",
            corner_radius=8,
        )
        self.preview_img_label.pack(padx=10, pady=6)

        self.preview_info_label = ctk.CTkLabel(
            prev_card,
            text="No file selected",
            font=ctk.CTkFont(size=11),
            wraplength=195,
            justify="center",
        )
        self.preview_info_label.pack(padx=10, pady=6)

        ctk.CTkButton(
            prev_card,
            text="Open Full File on PC",
            height=32,
            fg_color="#7C3AED",
            hover_color="#6D28D9",
            command=self.open_selected_phone_file_on_pc,
        ).pack(fill="x", padx=12, pady=4)

        ctk.CTkButton(
            prev_card,
            text="Save Copy to PC Folder",
            height=32,
            fg_color="#2563EB",
            hover_color="#1D4ED8",
            command=self.send_selected_phone_to_pc,
        ).pack(fill="x", padx=12, pady=4)

        self.load_pc_dir(self.current_pc_dir)

    # ---------------- TAB 3: VIRTUAL BUTTONS, SCROLL, LOCK & SCREEN-OFF CONTROL ----------------
    def setup_controls_tab(self):
        outer = ctk.CTkScrollableFrame(self.tab_controls)
        outer.pack(fill="both", expand=True, padx=8, pady=6)
        outer.columnconfigure((0, 1), weight=1)

        # Card 1: Control Even When Phone is OFF / Locked
        power_card = ctk.CTkFrame(outer, corner_radius=10)
        power_card.grid(row=0, column=0, sticky="nsew", padx=6, pady=6)

        ctk.CTkLabel(
            power_card,
            text="Screen-Off & Remote Wake / Lock Control",
            font=ctk.CTkFont(size=15, weight="bold"),
        ).pack(anchor="w", padx=12, pady=(10, 4))
        ctk.CTkLabel(
            power_card,
            text="Control your phone completely even when its physical screen is black/off:",
            font=ctk.CTkFont(size=11),
            text_color="gray70",
        ).pack(anchor="w", padx=12, pady=(0, 6))

        p_grid = ctk.CTkFrame(power_card, fg_color="transparent")
        p_grid.pack(fill="x", padx=10, pady=4)
        p_grid.columnconfigure((0, 1), weight=1)

        ctk.CTkButton(
            p_grid,
            text="Mirror with Phone Screen OFF",
            height=38,
            fg_color="#7C3AED",
            hover_color="#6D28D9",
            command=lambda: self.launch_scrcpy(force_screen_off=True),
        ).grid(row=0, column=0, sticky="ew", padx=4, pady=4)

        ctk.CTkButton(
            p_grid,
            text="Wake & Auto-Unlock Phone",
            height=38,
            fg_color="#16A34A",
            hover_color="#15803D",
            command=self.wake_and_unlock_phone,
        ).grid(row=0, column=1, sticky="ew", padx=4, pady=4)

        ctk.CTkButton(
            p_grid,
            text="Lock Phone Now",
            height=36,
            fg_color="#DC2626",
            hover_color="#B91C1C",
            command=lambda: self.send_keyevent("223"),
        ).grid(row=1, column=0, sticky="ew", padx=4, pady=4)

        ctk.CTkButton(
            p_grid,
            text="Wake Screen Only",
            height=36,
            fg_color="#2563EB",
            command=lambda: self.send_keyevent("224"),
        ).grid(row=1, column=1, sticky="ew", padx=4, pady=4)

        pin_row = ctk.CTkFrame(power_card, fg_color="transparent")
        pin_row.pack(fill="x", padx=12, pady=(6, 12))
        ctk.CTkLabel(pin_row, text="Saved Lock PIN/Pass:").pack(side="left", padx=(0, 6))
        self.pin_entry = ctk.CTkEntry(
            pin_row, placeholder_text="Optional PIN for 1-Click Auto-Unlock", show="*"
        )
        if self.cfg.get("saved_lock_pin"):
            self.pin_entry.insert(0, self.cfg["saved_lock_pin"])
        self.pin_entry.pack(side="left", fill="x", expand=True, padx=4)
        ctk.CTkButton(
            pin_row, text="Save PIN", width=80, command=self.save_config
        ).pack(side="right")

        # Card 2: Scroll Up/Down, Reels & Touch Navigation Pad
        scroll_card = ctk.CTkFrame(outer, corner_radius=10)
        scroll_card.grid(row=0, column=1, sticky="nsew", padx=6, pady=6)

        ctk.CTkLabel(
            scroll_card,
            text="Scroll, Swipe & Reels Touch Pad",
            font=ctk.CTkFont(size=15, weight="bold"),
        ).pack(anchor="w", padx=12, pady=(10, 6))

        s_grid = ctk.CTkFrame(scroll_card, fg_color="transparent")
        s_grid.pack(fill="x", padx=10, pady=4)
        s_grid.columnconfigure((0, 1, 2), weight=1)

        nav_actions = [
            ("Scroll Up ▲", lambda: self.swipe_phone(540, 650, 540, 1450, 260)),
            ("Scroll Down ▼", lambda: self.swipe_phone(540, 1450, 540, 650, 260)),
            ("Next Reel / Short ⏬", lambda: self.swipe_phone(540, 1680, 540, 300, 140)),
            ("Swipe Left ◀", lambda: self.swipe_phone(900, 1000, 180, 1000, 200)),
            ("Swipe Right ▶", lambda: self.swipe_phone(180, 1000, 900, 1000, 200)),
            ("Prev Reel / Short ⏫", lambda: self.swipe_phone(540, 300, 540, 1680, 140)),
        ]
        for idx, (label, fn) in enumerate(nav_actions):
            r, c = divmod(idx, 3)
            ctk.CTkButton(
                s_grid, text=label, height=38, fg_color="#0284C7", command=fn
            ).grid(row=r, column=c, sticky="ew", padx=4, pady=4)

        ctk.CTkButton(
            scroll_card,
            text="Pop-Out Floating Side Remote (Always on Top)",
            height=36,
            fg_color="#7C3AED",
            hover_color="#6D28D9",
            command=self.open_floating_remote,
        ).pack(fill="x", padx=14, pady=(6, 12))

        # Card 3: Hardware Keys + APK + Screenshot
        keys_card = ctk.CTkFrame(outer, corner_radius=10)
        keys_card.grid(row=1, column=0, columnspan=2, sticky="ew", padx=6, pady=6)
        for i in range(6):
            keys_card.columnconfigure(i, weight=1)

        hw_buttons = [
            ("Home", "3"),
            ("Back", "4"),
            ("Recent Apps", "187"),
            ("Notifications", "83"),
            ("Quick Settings", "EXPAND_SETTINGS"),
            ("Power Toggle", "26"),
            ("Volume Up", "24"),
            ("Volume Down", "25"),
            ("Mute", "164"),
            ("Play / Pause", "85"),
            ("Screenshot -> PC", "SCREENSHOT"),
            ("Install APK (.apk)", "INSTALL_APK"),
        ]
        for idx, (label, action) in enumerate(hw_buttons):
            r, c = divmod(idx, 6)
            color = "#16A34A" if action == "SCREENSHOT" else ("#2563EB" if action == "INSTALL_APK" else "#374151")
            ctk.CTkButton(
                keys_card,
                text=label,
                height=38,
                fg_color=color,
                command=lambda a=action: self.handle_hw_button(a),
            ).grid(row=r, column=c, sticky="ew", padx=5, pady=6)

        # Card 4: PC <-> Phone Text, Link & Clipboard Sender
        send_card = ctk.CTkFrame(outer, corner_radius=10)
        send_card.grid(row=2, column=0, columnspan=2, sticky="ew", padx=6, pady=6)

        ctk.CTkLabel(
            send_card,
            text="PC ⇄ Phone Instant Text, URL & Clipboard Bridge:",
            font=ctk.CTkFont(weight="bold"),
        ).pack(anchor="w", padx=12, pady=(10, 4))

        s_row = ctk.CTkFrame(send_card, fg_color="transparent")
        s_row.pack(fill="x", padx=12, pady=(2, 10))
        self.inject_entry = ctk.CTkEntry(
            s_row,
            placeholder_text="Type text or paste https:// link to send/open directly on phone...",
        )
        self.inject_entry.pack(side="left", fill="x", expand=True, padx=(0, 6))

        ctk.CTkButton(
            s_row,
            text="Send Text",
            width=95,
            command=lambda: self.inject_text(press_enter=False),
        ).pack(side="left", padx=3)
        ctk.CTkButton(
            s_row,
            text="Open Link on Phone",
            width=140,
            fg_color="#16A34A",
            hover_color="#15803D",
            command=self.open_url_on_phone,
        ).pack(side="left", padx=3)
        ctk.CTkButton(
            s_row,
            text="Read Phone Clipboard -> PC",
            width=175,
            fg_color="#2563EB",
            command=self.pull_phone_clipboard_to_pc,
        ).pack(side="left", padx=3)

    # ---------------- TAB 4: SCRCPY OPTIONS & PROFILES ----------------
    def setup_options_tab(self):
        frame = ctk.CTkScrollableFrame(self.tab_options)
        frame.pack(fill="both", expand=True, padx=8, pady=8)
        frame.columnconfigure((0, 1), weight=1)

        ctk.CTkLabel(
            frame, text="Quick Preset Profile:", font=ctk.CTkFont(weight="bold")
        ).grid(row=0, column=0, sticky="w", padx=12, pady=8)
        self.profile_var = ctk.StringVar(
            value=self.cfg.get("profile", "Balanced (Default)")
        )
        ctk.CTkOptionMenu(
            frame,
            variable=self.profile_var,
            values=list(PROFILES.keys()),
            command=self.apply_profile_preset,
        ).grid(row=0, column=1, sticky="ew", padx=12, pady=8)

        ctk.CTkLabel(frame, text="Max Video Resolution:").grid(
            row=1, column=0, sticky="w", padx=12, pady=7
        )
        self.res_var = ctk.StringVar(
            value=self.cfg.get("max_size", "Default (Original)")
        )
        ctk.CTkOptionMenu(
            frame,
            variable=self.res_var,
            values=[
                "Default (Original)",
                "720",
                "1080",
                "1280",
                "1600",
                "1920",
                "2160",
                "2560",
            ],
        ).grid(row=1, column=1, sticky="ew", padx=12, pady=7)

        ctk.CTkLabel(frame, text="Video Bitrate:").grid(
            row=2, column=0, sticky="w", padx=12, pady=7
        )
        self.bitrate_var = ctk.StringVar(value=self.cfg.get("bitrate", "8M"))
        ctk.CTkOptionMenu(
            frame,
            variable=self.bitrate_var,
            values=["2M", "4M", "8M", "12M", "16M", "24M", "32M"],
        ).grid(row=2, column=1, sticky="ew", padx=12, pady=7)

        ctk.CTkLabel(frame, text="Max Frame Rate (FPS):").grid(
            row=3, column=0, sticky="w", padx=12, pady=7
        )
        self.fps_var = ctk.StringVar(value=self.cfg.get("max_fps", "60"))
        ctk.CTkOptionMenu(
            frame, variable=self.fps_var, values=["24", "30", "45", "60", "90", "120"]
        ).grid(row=3, column=1, sticky="ew", padx=12, pady=7)

        ctk.CTkLabel(frame, text="Video Codec:").grid(
            row=4, column=0, sticky="w", padx=12, pady=7
        )
        self.codec_var = ctk.StringVar(value=self.cfg.get("video_codec", "h264"))
        ctk.CTkOptionMenu(
            frame, variable=self.codec_var, values=["h264", "h265", "av1"]
        ).grid(row=4, column=1, sticky="ew", padx=12, pady=7)

        ctk.CTkLabel(frame, text="Audio Capture Source:").grid(
            row=5, column=0, sticky="w", padx=12, pady=7
        )
        self.audio_src_var = ctk.StringVar(value=self.cfg.get("audio_source", "output"))
        ctk.CTkOptionMenu(
            frame, variable=self.audio_src_var, values=["output", "mic"]
        ).grid(row=5, column=1, sticky="ew", padx=12, pady=7)

        self.sw_audio = ctk.CTkSwitch(frame, text="Forward Phone Audio to PC")
        if self.cfg.get("audio_enabled", True):
            self.sw_audio.select()
        self.sw_audio.grid(row=6, column=0, sticky="w", padx=12, pady=8)

        self.sw_awake = ctk.CTkSwitch(frame, text="Keep Phone Awake While Connected")
        if self.cfg.get("stay_awake", True):
            self.sw_awake.select()
        self.sw_awake.grid(row=6, column=1, sticky="w", padx=12, pady=8)

        self.sw_screen_off = ctk.CTkSwitch(
            frame, text="Turn Physical Phone Screen OFF During Mirroring"
        )
        if self.cfg.get("turn_screen_off", False):
            self.sw_screen_off.select()
        self.sw_screen_off.grid(row=7, column=0, sticky="w", padx=12, pady=8)

        self.sw_top = ctk.CTkSwitch(frame, text="Always on Top Window")
        if self.cfg.get("always_on_top", False):
            self.sw_top.select()
        self.sw_top.grid(row=7, column=1, sticky="w", padx=12, pady=8)

        self.sw_fullscreen = ctk.CTkSwitch(frame, text="Start in Fullscreen Mode")
        if self.cfg.get("fullscreen", False):
            self.sw_fullscreen.select()
        self.sw_fullscreen.grid(row=8, column=0, sticky="w", padx=12, pady=8)

        self.sw_borderless = ctk.CTkSwitch(frame, text="Frameless / Borderless Window")
        if self.cfg.get("borderless", False):
            self.sw_borderless.select()
        self.sw_borderless.grid(row=8, column=1, sticky="w", padx=12, pady=8)

        self.sw_touches = ctk.CTkSwitch(frame, text="Show Finger Touches on Phone")
        if self.cfg.get("show_touches", False):
            self.sw_touches.select()
        self.sw_touches.grid(row=9, column=0, sticky="w", padx=12, pady=8)

        self.sw_readonly = ctk.CTkSwitch(frame, text="View-Only Mode (Disable Control)")
        if self.cfg.get("read_only", False):
            self.sw_readonly.select()
        self.sw_readonly.grid(row=9, column=1, sticky="w", padx=12, pady=8)

        self.sw_record = ctk.CTkSwitch(frame, text="Auto-Record Session to MP4 Video")
        if self.cfg.get("record_mp4", False):
            self.sw_record.select()
        self.sw_record.grid(row=10, column=0, sticky="w", padx=12, pady=10)

        ctk.CTkButton(
            frame,
            text="Open Saved Recordings Folder",
            fg_color="#374151",
            hover_color="#4B5563",
            command=lambda: os.startfile(self.recordings_dir)
            if hasattr(os, "startfile")
            else None,
        ).grid(row=10, column=1, sticky="ew", padx=12, pady=10)

    def apply_profile_preset(self, choice):
        preset = PROFILES.get(choice)
        if not preset:
            return
        self.res_var.set(preset["max_size"])
        self.bitrate_var.set(preset["bitrate"])
        self.fps_var.set(preset["max_fps"])
        self.codec_var.set(preset["video_codec"])
        if choice == "Stealth Screen-Off Control":
            self.sw_screen_off.select()
            self.sw_awake.select()
        self.set_status(f"Applied preset: {choice}")

    # ---------------- TAB 5: ADB TERMINAL ----------------
    def setup_terminal_tab(self):
        chips = ctk.CTkFrame(self.tab_terminal, fg_color="transparent")
        chips.pack(fill="x", padx=8, pady=(6, 2))
        ctk.CTkLabel(chips, text="Quick Commands:").pack(side="left", padx=(4, 8))
        for label, cmd in [
            (
                "Device Info",
                "getprop ro.product.manufacturer && getprop ro.product.model && getprop ro.build.version.release",
            ),
            ("Battery Status", "dumpsys battery"),
            ("Wi-Fi IP", "ip route"),
            ("Keep Wi-Fi Awake Always", "settings put global wifi_sleep_policy 2"),
        ]:
            ctk.CTkButton(
                chips,
                text=label,
                height=28,
                width=145,
                fg_color="#374151",
                hover_color="#4B5563",
                command=lambda c=cmd: self.execute_shell_preset(c),
            ).pack(side="left", padx=3)

        ctk.CTkButton(
            chips,
            text="Clear Output",
            height=28,
            width=95,
            fg_color="#DC2626",
            hover_color="#B91C1C",
            command=lambda: self.term_output.delete("1.0", "end"),
        ).pack(side="right", padx=4)

        cmd_bar = ctk.CTkFrame(self.tab_terminal, fg_color="transparent")
        cmd_bar.pack(fill="x", padx=8, pady=6)

        self.term_entry = ctk.CTkEntry(
            cmd_bar, placeholder_text="Enter ADB shell command (e.g. dumpsys display)"
        )
        self.term_entry.pack(side="left", fill="x", expand=True, padx=(0, 8))
        self.term_entry.bind("<Return>", lambda _e: self.run_terminal_cmd())

        ctk.CTkButton(
            cmd_bar, text="Run Shell Command", command=self.run_terminal_cmd
        ).pack(side="right")

        self.term_output = ctk.CTkTextbox(
            self.tab_terminal, font=ctk.CTkFont(family="Consolas", size=12)
        )
        self.term_output.pack(fill="both", expand=True, padx=8, pady=6)

    # ---------------- TAB 6: SETTINGS & GUIDE ----------------
    def setup_about_tab(self):
        box = ctk.CTkScrollableFrame(self.tab_about)
        box.pack(fill="both", expand=True, padx=10, pady=10)

        top_row = ctk.CTkFrame(box, corner_radius=10)
        top_row.pack(fill="x", padx=6, pady=6)

        ctk.CTkLabel(
            top_row, text="Appearance Theme:", font=ctk.CTkFont(weight="bold")
        ).pack(side="left", padx=14, pady=12)
        self.theme_var = ctk.StringVar(value=self.cfg.get("theme", "Dark"))
        ctk.CTkOptionMenu(
            top_row,
            variable=self.theme_var,
            values=["Dark", "Light", "System"],
            command=self.change_theme,
            width=140,
        ).pack(side="left", padx=6, pady=12)

        ctk.CTkButton(
            top_row,
            text="Custom scrcpy Folder (Optional)",
            fg_color="#374151",
            hover_color="#4B5563",
            command=self.select_engine_folder,
        ).pack(side="right", padx=14, pady=12)

        guide_text = (
            "NEW IN v2.0 — QUICK TIPS:\n"
            "• Auto-Saved Recent IPs: Every wireless IP you connect is saved automatically on Tab 1 for 1-click reconnect.\n"
            "• Home Wi-Fi Scanner: Click 'Scan My Wi-Fi Network' to discover active phones on your home Wi-Fi and send a connection/Allow request.\n"
            "• ZArchiver PC ⇄ Phone Copy/Paste: Copy any file on your Windows PC (Ctrl+C), click inside the Phone ZArchiver list, and press Ctrl+V! Or press Ctrl+C on any Phone file and Ctrl+V directly onto your Windows Desktop!\n"
            "• Control Phone While Screen is OFF: Click 'Mirror (Phone Screen OFF)' at the top bar or save your PIN in Tab 3 to wake & unlock your phone remotely even when its screen is off."
        )
        guide_card = ctk.CTkTextbox(box, height=230, font=ctk.CTkFont(size=13))
        guide_card.pack(fill="x", padx=6, pady=8)
        guide_card.insert("1.0", guide_text)
        guide_card.configure(state="disabled")

    def change_theme(self, mode):
        ctk.set_appearance_mode(mode)
        self.cfg["theme"] = mode
        self.save_config()

    def select_engine_folder(self):
        folder = filedialog.askdirectory(
            title="Select folder containing scrcpy.exe and adb.exe"
        )
        if folder and os.path.isfile(os.path.join(folder, "scrcpy.exe")):
            self.engine_dir = folder
            self.adb_path = os.path.join(folder, "adb.exe")
            self.scrcpy_path = os.path.join(folder, "scrcpy.exe")
            self.cfg["custom_engine_dir"] = folder
            self.save_config()
            self.refresh_devices()
        elif folder:
            messagebox.showwarning(
                "Not Found", "scrcpy.exe was not found in the selected folder."
            )

    # ---------------- CORE ADB & DEVICE LOGIC ----------------
    def get_selected_serial(self):
        val = self.device_var.get()
        if not val or val.startswith("No Device"):
            return None
        return val.split(" ")[0].strip()

    def adb_base(self):
        serial = self.get_selected_serial()
        return [self.adb_path, "-s", serial] if serial else [self.adb_path]

    def log_device_box(self, msg):
        def _append():
            self.device_status_box.insert("end", msg + "\n")
            self.device_status_box.see("end")

        self.after(0, _append)

    def on_device_changed(self):
        self.apply_phone_stay_alive_policy()
        self.list_remote_files()

    def apply_phone_stay_alive_policy(self):
        if not self.sw_keepalive.get() or not self.get_selected_serial():
            return

        def worker():
            # Prevent Wi-Fi from sleeping when phone screen turns off!
            self.run_cmd(
                self.adb_base() + ["shell", "settings", "put", "global", "wifi_sleep_policy", "2"],
                timeout=6,
            )

        threading.Thread(target=worker, daemon=True).start()

    def refresh_devices(self):
        def worker():
            if not os.path.isfile(self.adb_path):
                self.set_status("Built-in adb.exe not found yet.")
                return
            _, out = self.run_cmd([self.adb_path, "devices", "-l"])
            devices = []
            for line in out.splitlines()[1:]:
                line = line.strip()
                if not line:
                    continue
                parts = line.split()
                if len(parts) >= 2 and parts[1] == "device":
                    model = ""
                    for p in parts[2:]:
                        if p.startswith("model:"):
                            model = p.split(":", 1)[1]
                    disp = f"{parts[0]} ({model})" if model else parts[0]
                    devices.append((parts[0], model, disp))

            def update_ui():
                cur = self.device_var.get()
                if devices:
                    disp_list = [d[2] for d in devices]
                    self.device_menu.configure(values=disp_list)
                    if cur not in disp_list:
                        self.device_var.set(disp_list[0])
                    # Auto-save wireless IPs with model name!
                    for serial_id, model_name, _ in devices:
                        if ":" in serial_id:
                            self.add_recent_ip(serial_id, model_name or "Wireless Phone")
                    self.set_status(f"Connected: {devices[0][2]}")
                    self.apply_phone_stay_alive_policy()
                    self.list_remote_files()
                else:
                    self.device_menu.configure(values=["No Device Connected"])
                    self.device_var.set("No Device Connected")
                    self.set_status("No phone connected — click a Saved IP or Scan Wi-Fi.")
                self.device_status_box.delete("1.0", "end")
                self.device_status_box.insert("end", out + "\n")

            self.after(0, update_ui)

        threading.Thread(target=worker, daemon=True).start()

    def wireless_connect(self, target_addr=None):
        addr = (target_addr or self.connect_ip_entry.get()).strip()
        if not addr:
            return
        if ":" not in addr:
            addr = f"{addr}:5555"
        self.add_recent_ip(addr, "Wireless Phone")

        def worker():
            self.set_status(f"Connecting to {addr}...")
            _, out = self.run_cmd([self.adb_path, "connect", addr])
            self.log_device_box(out)
            self.refresh_devices()

        threading.Thread(target=worker, daemon=True).start()

    def auto_switch_usb_to_wifi(self):
        serial = self.get_selected_serial()
        if not serial:
            messagebox.showinfo(
                "Connect USB First",
                "Plug in your phone via USB cable once so its Wi-Fi IP can be configured and saved permanently.",
            )
            return

        def worker():
            self.set_status("Reading phone Wi-Fi IP & enabling wireless mode...")
            _, route_out = self.run_cmd(self.adb_base() + ["shell", "ip", "route"])
            ips = re.findall(r"src\s+(\d+\.\d+\.\d+\.\d+)", route_out)
            # Keep Wi-Fi awake even when phone screen turns off
            self.run_cmd(
                self.adb_base() + ["shell", "settings", "put", "global", "wifi_sleep_policy", "2"]
            )
            _, tcp_out = self.run_cmd(self.adb_base() + ["tcpip", "5555"])
            self.log_device_box(tcp_out)
            time.sleep(1.2)
            if ips:
                phone_ip = f"{ips[-1]}:5555"
                self.after(
                    0,
                    lambda: (
                        self.connect_ip_entry.delete(0, "end"),
                        self.connect_ip_entry.insert(0, phone_ip),
                    ),
                )
                _, conn_out = self.run_cmd([self.adb_path, "connect", phone_ip])
                self.add_recent_ip(phone_ip, "Wi-Fi Phone")
                self.log_device_box(f"Auto-connected Wi-Fi: {conn_out}")
                self.set_status(
                    f"Saved & connected on {phone_ip}! You can unplug the USB cable now."
                )
                self.refresh_devices()
            else:
                self.set_status("TCP/IP 5555 enabled! Click 'Scan My Wi-Fi Network' to connect.")

        threading.Thread(target=worker, daemon=True).start()

    def disconnect_all(self):
        threading.Thread(
            target=lambda: (
                self.log_device_box(self.run_cmd([self.adb_path, "disconnect"])[1]),
                self.refresh_devices(),
            ),
            daemon=True,
        ).start()

    def wireless_pair(self):
        addr = self.pair_ip_entry.get().strip()
        code = self.pair_code_entry.get().strip()
        if not addr or not code:
            messagebox.showwarning(
                "Missing Info", "Enter both Pairing IP:Port and the 6-digit pairing code."
            )
            return

        def worker():
            self.set_status(f"Pairing with {addr}...")
            _, out = self.run_cmd([self.adb_path, "pair", addr, code])
            self.log_device_box(out)
            if "successfully paired" in out.lower():
                self.set_status("Paired! Scanning Wi-Fi to auto-connect your phone...")
                self.scan_home_wifi_devices()
            else:
                self.set_status("Pairing finished — check status log.")

        threading.Thread(target=worker, daemon=True).start()

    # ---------------- LAUNCH SCRCPY (NORMAL OR PHONE-SCREEN-OFF STEALTH MODE) ----------------
    def launch_scrcpy(self, force_screen_off=False):
        self.save_config()
        if not os.path.isfile(self.scrcpy_path):
            messagebox.showerror("Engine Missing", "Built-in scrcpy.exe was not found.")
            return
        serial = self.get_selected_serial()
        if not serial:
            messagebox.showwarning(
                "No Device Connected",
                "Connect an Android phone via Saved IP, Wi-Fi Scan, or USB first.",
            )
            return

        # Wake phone pipeline first if sleeping so scrcpy attaches cleanly even when screen was off
        self.run_cmd(self.adb_base() + ["shell", "input", "keyevent", "224"], timeout=4)

        cmd = [self.scrcpy_path, "-s", serial]
        if self.res_var.get() != "Default (Original)":
            cmd += ["-m", self.res_var.get()]
        cmd += ["-b", self.bitrate_var.get()]
        cmd += [f"--max-fps={self.fps_var.get()}"]
        cmd += [f"--video-codec={self.codec_var.get()}"]

        if not self.sw_audio.get():
            cmd.append("--no-audio")
        elif self.audio_src_var.get() == "mic":
            cmd.append("--audio-source=mic")

        if self.sw_awake.get() or force_screen_off:
            cmd.append("--stay-awake")
        if self.sw_screen_off.get() or force_screen_off:
            cmd.append("--turn-screen-off")
        if self.sw_top.get():
            cmd.append("--always-on-top")
        if self.sw_fullscreen.get():
            cmd.append("--fullscreen")
        if self.sw_borderless.get():
            cmd.append("--window-borderless")
        if self.sw_touches.get():
            cmd.append("--show-touches")
        if self.sw_readonly.get():
            cmd.append("--no-control")

        if self.sw_record.get():
            rec_name = f"Scrcpy_{datetime.datetime.now().strftime('%Y%m%d_%H%M%S')}.mp4"
            rec_path = os.path.join(self.recordings_dir, rec_name)
            cmd.append(f"--record={rec_path}")
            self.set_status(f"Mirroring + Recording to {rec_path}")
        else:
            mode_lbl = "Stealth Screen-OFF Mode" if (force_screen_off or self.sw_screen_off.get()) else "Live Mirroring"
            self.set_status(f"{mode_lbl} started on {serial}")

        env = os.environ.copy()
        env["ADB"] = self.adb_path
        try:
            subprocess.Popen(
                cmd,
                cwd=self.engine_dir,
                env=env,
                stdin=subprocess.DEVNULL,
                creationflags=NO_WINDOW,
            )
        except Exception as e:
            messagebox.showerror("Scrcpy Launch Error", str(e))

    # ---------------- VIRTUAL CONTROLS, WAKE/UNLOCK, SCROLL & CLIPBOARD ----------------
    def handle_hw_button(self, action):
        if action == "SCREENSHOT":
            self.capture_screenshot_to_pc()
        elif action == "INSTALL_APK":
            self.install_apk_to_phone()
        elif action == "EXPAND_SETTINGS":
            threading.Thread(
                target=lambda: self.run_cmd(
                    self.adb_base() + ["shell", "cmd", "statusbar", "expand-settings"]
                ),
                daemon=True,
            ).start()
        else:
            self.send_keyevent(action)

    def send_keyevent(self, keycode):
        if not self.get_selected_serial():
            return
        threading.Thread(
            target=lambda: self.run_cmd(
                self.adb_base() + ["shell", "input", "keyevent", keycode]
            ),
            daemon=True,
        ).start()

    def swipe_phone(self, x1, y1, x2, y2, duration_ms=240):
        if not self.get_selected_serial():
            return
        threading.Thread(
            target=lambda: self.run_cmd(
                self.adb_base()
                + ["shell", "input", "swipe", str(x1), str(y1), str(x2), str(y2), str(duration_ms)]
            ),
            daemon=True,
        ).start()

    def wake_and_unlock_phone(self):
        if not self.get_selected_serial():
            messagebox.showwarning("No Device", "Connect your phone first.")
            return
        pin = self.pin_entry.get().strip()
        self.save_config()

        def worker():
            self.set_status("Waking phone & unlocking screen...")
            self.run_cmd(self.adb_base() + ["shell", "input", "keyevent", "224"])
            time.sleep(0.35)
            self.run_cmd(self.adb_base() + ["shell", "wm", "dismiss-keyguard"])
            self.run_cmd(self.adb_base() + ["shell", "input", "swipe", "540", "1650", "540", "420", "220"])
            if pin:
                time.sleep(0.35)
                safe_pin = pin.replace(" ", "%s")
                self.run_cmd(self.adb_base() + ["shell", "input", "text", safe_pin])
                self.run_cmd(self.adb_base() + ["shell", "input", "keyevent", "66"])
            self.set_status("Phone awake and ready for control!")

        threading.Thread(target=worker, daemon=True).start()

    def inject_text(self, press_enter=False):
        txt = self.inject_entry.get()
        if not txt or not self.get_selected_serial():
            return
        safe_txt = txt.replace(" ", "%s")

        def worker():
            self.run_cmd(self.adb_base() + ["shell", "input", "text", safe_txt])
            if press_enter:
                self.run_cmd(self.adb_base() + ["shell", "input", "keyevent", "66"])
            self.set_status("Text sent to phone.")

        threading.Thread(target=worker, daemon=True).start()

    def open_url_on_phone(self):
        url = self.inject_entry.get().strip()
        if not url or not self.get_selected_serial():
            return
        if not url.startswith(("http://", "https://")):
            url = "https://" + url

        def worker():
            self.run_cmd(self.adb_base() + ["shell", "input", "keyevent", "224"])
            self.run_cmd(
                self.adb_base()
                + ["shell", "am", "start", "-a", "android.intent.action.VIEW", "-d", url]
            )
            self.set_status(f"Opened link on phone: {url}")

        threading.Thread(target=worker, daemon=True).start()

    def pull_phone_clipboard_to_pc(self):
        if not self.get_selected_serial():
            return

        def worker():
            _, out = self.run_cmd(self.adb_base() + ["shell", "cmd", "clipboard", "get-primary-clip"])
            cleaned = out.strip()
            if cleaned and "Error" not in cleaned and "unknown command" not in cleaned.lower():
                self.after(
                    0,
                    lambda: (
                        self.clipboard_clear(),
                        self.clipboard_append(cleaned),
                        self.inject_entry.delete(0, "end"),
                        self.inject_entry.insert(0, cleaned),
                    ),
                )
                self.set_status("Copied phone clipboard to PC!")
            else:
                self.set_status("Tip: Inside Scrcpy mirror window, Ctrl+C automatically syncs phone clipboard to PC.")

        threading.Thread(target=worker, daemon=True).start()

    def capture_screenshot_to_pc(self):
        if not self.get_selected_serial():
            messagebox.showwarning("No Device", "Connect a phone first.")
            return
        pics_dir = os.path.join(os.path.expanduser("~"), "Pictures", "ScrcpyScreenshots")
        os.makedirs(pics_dir, exist_ok=True)
        out_file = os.path.join(
            pics_dir, f"Screenshot_{datetime.datetime.now().strftime('%Y%m%d_%H%M%S')}.png"
        )

        def worker():
            self.set_status("Capturing phone screenshot...")
            remote_tmp = "/sdcard/__scrcpy_shot_tmp.png"
            ok1, _ = self.run_cmd(self.adb_base() + ["shell", "screencap", "-p", remote_tmp])
            ok2, _ = self.run_cmd(self.adb_base() + ["pull", remote_tmp, out_file])
            self.run_cmd(self.adb_base() + ["shell", "rm", "-f", remote_tmp])
            if ok1 and ok2 and os.path.isfile(out_file):
                self.set_status(f"Screenshot saved: {out_file}")
                if hasattr(os, "startfile"):
                    os.startfile(out_file)
            else:
                self.set_status("Failed to capture screenshot.")

        threading.Thread(target=worker, daemon=True).start()

    def install_apk_to_phone(self, apk_override=None):
        if not self.get_selected_serial():
            messagebox.showwarning("No Device", "Connect a phone first.")
            return
        apk_path = apk_override or filedialog.askopenfilename(
            title="Select APK File to Install",
            filetypes=[("Android APK", "*.apk"), ("All Files", "*.*")],
        )
        if not apk_path:
            return

        def worker():
            self.set_status(f"Installing {os.path.basename(apk_path)} on phone...")
            ok, out = self.run_cmd(
                self.adb_base() + ["install", "-r", apk_path], timeout=240
            )
            self.set_status(
                f"APK Install: {out.splitlines()[-1] if out else ('Success' if ok else 'Failed')}"
            )

        threading.Thread(target=worker, daemon=True).start()

    def open_floating_remote(self):
        if self.floating_remote is None or not self.floating_remote.winfo_exists():
            self.floating_remote = FloatingRemoteWindow(self)
        else:
            self.floating_remote.focus()

    # ---------------- ZARCHIVER DUAL-PANE + LIVE PREVIEW + WINDOWS CLIPBOARD ----------------
    def browse_pc_dir(self):
        chosen = filedialog.askdirectory(initialdir=self.current_pc_dir)
        if chosen:
            self.load_pc_dir(chosen)

    def load_pc_dir(self, path):
        path = os.path.abspath(path)
        if not os.path.isdir(path):
            return
        self.current_pc_dir = path
        self.pc_path_entry.delete(0, "end")
        self.pc_path_entry.insert(0, path)

        for iid in self.pc_tree.get_children():
            self.pc_tree.delete(iid)
        self.pc_entries = []

        parent = os.path.dirname(path.rstrip("\\/"))
        if parent and parent != path:
            self.pc_tree.insert("", "end", iid="__UP__", text="  .. (Up Folder)", image=self.z_icons["up"], values=("",))

        try:
            names = os.listdir(path)
        except Exception:
            names = []

        dirs, files = [], []
        for n in names:
            full = os.path.join(path, n)
            is_d = os.path.isdir(full)
            if is_d:
                dirs.append((n, full))
            else:
                try:
                    sz = human_size(os.path.getsize(full))
                except Exception:
                    sz = ""
                files.append((n, full, sz))

        dirs.sort(key=lambda x: x[0].lower())
        files.sort(key=lambda x: x[0].lower())

        for idx, (n, full) in enumerate(dirs):
            iid = f"d_{idx}"
            self.pc_entries.append({"iid": iid, "name": n, "path": full, "is_dir": True})
            self.pc_tree.insert("", "end", iid=iid, text=f"  {n}", image=self.z_icons["folder"], values=("Folder",))

        for idx, (n, full, sz) in enumerate(files):
            iid = f"f_{idx}"
            icon_key, _ = classify_file(n, False)
            self.pc_entries.append({"iid": iid, "name": n, "path": full, "is_dir": False})
            self.pc_tree.insert("", "end", iid=iid, text=f"  {n}", image=self.z_icons[icon_key], values=(sz,))

    def on_pc_double_click(self, _event):
        sel = self.pc_tree.selection()
        if not sel:
            return
        iid = sel[0]
        if iid == "__UP__":
            self.load_pc_dir(os.path.dirname(self.current_pc_dir.rstrip("\\/")))
            return
        item = next((x for x in self.pc_entries if x["iid"] == iid), None)
        if not item:
            return
        if item["is_dir"]:
            self.load_pc_dir(item["path"])
        elif hasattr(os, "startfile"):
            os.startfile(item["path"])

    def jump_to_remote_path(self, path):
        self.path_entry.delete(0, "end")
        self.path_entry.insert(0, path)
        self.list_remote_files()

    def parse_ls_output(self, raw_text):
        """Parses Android `ls -la` output cleanly into ZArchiver structured entries."""
        entries = []
        for line in raw_text.splitlines():
            line = line.strip()
            if not line or line.startswith("total "):
                continue
            # Typical toybox ls -la: drwxrwx--x 4 root sdcard_rw 3488 2026-11-25 01:51 Download
            m = re.match(
                r"^([dlcbsp-][rwxstST-]{9})\s+\d+\s+\S+\s+\S+\s+(\d+)\s+(\d{4}-\d{2}-\d{2}\s+\d{2}:\d{2})\s+(.+)$",
                line,
            )
            if m:
                perms, size_str, dt_str, name = m.groups()
                if " -> " in name and perms.startswith("l"):
                    name = name.split(" -> ", 1)[0]
                if name in (".", ".."):
                    continue
                is_dir = perms.startswith("d") or perms.startswith("l")
                entries.append(
                    {
                        "name": name.rstrip("/"),
                        "is_dir": is_dir,
                        "size": "" if is_dir else human_size(size_str),
                        "date": dt_str,
                    }
                )
        return entries

    def list_remote_files(self):
        if not self.get_selected_serial():
            return
        path = self.path_entry.get().strip() or "/sdcard/"
        if not path.endswith("/"):
            path += "/"
        self.current_remote_dir = path

        def worker():
            ok, out = self.run_cmd(self.adb_base() + ["shell", "ls", "-la", f'"{path}"'])
            parsed = self.parse_ls_output(out)
            if not parsed and ok:
                # Fallback to ls -1p if custom ROM formats ls -la differently
                _, out2 = self.run_cmd(self.adb_base() + ["shell", "ls", "-1p", f'"{path}"'])
                for ln in out2.splitlines():
                    ln = ln.strip()
                    if ln and not ln.startswith("ls:"):
                        is_d = ln.endswith("/")
                        parsed.append(
                            {"name": ln.rstrip("/"), "is_dir": is_d, "size": "", "date": ""}
                        )

            parsed.sort(key=lambda x: (not x["is_dir"], x["name"].lower()))
            self.remote_entries = parsed
            self.after(0, self.render_phone_tree)

        threading.Thread(target=worker, daemon=True).start()

    def render_phone_tree(self):
        for iid in self.phone_tree.get_children():
            self.phone_tree.delete(iid)

        query = self.file_search_var.get().strip().lower()
        if self.current_remote_dir != "/":
            self.phone_tree.insert(
                "",
                "end",
                iid="__UP__",
                text="  .. (Parent Folder)",
                image=self.z_icons["up"],
                values=("Up", "", ""),
            )

        shown = 0
        for idx, item in enumerate(self.remote_entries):
            if query and query not in item["name"].lower():
                continue
            icon_key, cat = classify_file(item["name"], item["is_dir"])
            iid = f"r_{idx}"
            self.phone_tree.insert(
                "",
                "end",
                iid=iid,
                text=f"  {item['name']}",
                image=self.z_icons[icon_key],
                values=(cat, item["size"], item["date"]),
            )
            shown += 1

        self.set_status(f"Phone {self.current_remote_dir} — {shown} item(s)")

    def get_selected_phone_items(self):
        items = []
        for iid in self.phone_tree.selection():
            if iid == "__UP__" or not iid.startswith("r_"):
                continue
            idx = int(iid.split("_", 1)[1])
            if 0 <= idx < len(self.remote_entries):
                entry = dict(self.remote_entries[idx])
                entry["remote_path"] = self.current_remote_dir + entry["name"]
                items.append(entry)
        return items

    def show_phone_context_menu(self, event):
        row_id = self.phone_tree.identify_row(event.y)
        if row_id:
            if row_id not in self.phone_tree.selection():
                self.phone_tree.selection_set(row_id)
            self.phone_menu.tk_popup(event.x_root, event.y_root)

    def on_phone_double_click(self, _event):
        sel = self.phone_tree.selection()
        if not sel:
            return
        if sel[0] == "__UP__":
            self.go_up_folder()
            return
        items = self.get_selected_phone_items()
        if not items:
            return
        first = items[0]
        if first["is_dir"]:
            self.jump_to_remote_path(first["remote_path"] + "/")
        else:
            self.open_selected_phone_file_on_pc()

    def on_phone_select_preview(self, _event):
        items = self.get_selected_phone_items()
        if not items:
            return
        target = items[0]
        ext = os.path.splitext(target["name"])[1].lower()
        info_txt = f"{target['name']}\n{target['size']}  {target['date']}".strip()
        self.preview_info_label.configure(text=info_txt)

        if target["is_dir"] or ext not in IMAGE_EXTS:
            icon_label = "Folder" if target["is_dir"] else f"{ext.upper()} File\nDouble-click to open on PC"
            self.preview_img_label.configure(image=None, text=icon_label)
            return

        # Live pull image preview in background!
        remote_p = target["remote_path"]
        safe_local = os.path.join(
            get_cache_dir(), f"prev_{ abs(hash(remote_p)) }{ext}"
        )

        def worker():
            if not os.path.isfile(safe_local):
                self.run_cmd(self.adb_base() + ["pull", remote_p, safe_local], timeout=25)
            if not os.path.isfile(safe_local):
                return
            try:
                pil_im = Image.open(safe_local)
                orig_w, orig_h = pil_im.size
                pil_im.thumbnail((196, 212))
                ctk_im = ctk.CTkImage(
                    light_image=pil_im, dark_image=pil_im, size=pil_im.size
                )

                def show_prev():
                    self.preview_ctk_img = ctk_im
                    self.last_preview_local = safe_local
                    self.preview_img_label.configure(image=ctk_im, text="")
                    self.preview_info_label.configure(
                        text=f"{target['name']}\n{orig_w}×{orig_h} px • {target['size']}"
                    )

                self.after(0, show_prev)
            except Exception:
                pass

        threading.Thread(target=worker, daemon=True).start()

    def open_selected_phone_file_on_pc(self):
        items = self.get_selected_phone_items()
        if not items:
            return
        target = items[0]
        if target["is_dir"]:
            self.jump_to_remote_path(target["remote_path"] + "/")
            return
        local_dest = os.path.join(get_cache_dir(), target["name"])

        def worker():
            self.set_status(f"Opening {target['name']} on PC...")
            ok, _ = self.run_cmd(
                self.adb_base() + ["pull", target["remote_path"], local_dest], timeout=300
            )
            if ok and os.path.exists(local_dest) and hasattr(os, "startfile"):
                os.startfile(local_dest)
                self.set_status(f"Opened {target['name']} on PC!")

        threading.Thread(target=worker, daemon=True).start()

    def go_up_folder(self):
        parts = self.current_remote_dir.rstrip("/").split("/")
        parent = "/".join(parts[:-1]) + "/" if len(parts) > 1 else "/"
        self.jump_to_remote_path(parent)

    # ---- TRUE COPY & PASTE (WORKS WITH WINDOWS EXPLORER CTRL+C / CTRL+V!) ----
    def set_windows_file_clipboard(self, local_paths):
        if not sys.platform.startswith("win") or not local_paths:
            return
        quoted = ",".join("'" + p.replace("'", "''") + "'" for p in local_paths)
        ps_cmd = f"Set-Clipboard -Path @({quoted})"
        subprocess.run(
            ["powershell", "-NoProfile", "-Command", ps_cmd],
            capture_output=True,
            stdin=subprocess.DEVNULL,
            creationflags=NO_WINDOW,
        )

    def get_windows_file_clipboard(self):
        if not sys.platform.startswith("win"):
            return []
        ps_cmd = "Get-Clipboard -Format FileDropList | ForEach-Object { $_.FullName }"
        res = subprocess.run(
            ["powershell", "-NoProfile", "-Command", ps_cmd],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            stdin=subprocess.DEVNULL,
            creationflags=NO_WINDOW,
        )
        paths = [
            ln.strip()
            for ln in (res.stdout or "").splitlines()
            if ln.strip() and os.path.exists(ln.strip())
        ]
        return paths

    def copy_phone_selection_to_clipboard(self):
        items = self.get_selected_phone_items()
        if not items:
            return
        clip_stage = os.path.join(get_cache_dir(), "clipboard_out")
        os.makedirs(clip_stage, exist_ok=True)

        def worker():
            pulled_locals = []
            for it in items:
                self.set_status(f"Copying {it['name']} to Windows Clipboard...")
                dest_p = os.path.join(clip_stage, it["name"])
                if os.path.exists(dest_p):
                    if os.path.isdir(dest_p):
                        shutil.rmtree(dest_p, ignore_errors=True)
                    else:
                        os.remove(dest_p)
                ok, _ = self.run_cmd(
                    self.adb_base() + ["pull", it["remote_path"], dest_p], timeout=300
                )
                if ok and os.path.exists(dest_p):
                    pulled_locals.append(dest_p)

            if pulled_locals:
                self.internal_clipboard = {"source": "phone", "paths": pulled_locals}
                self.set_windows_file_clipboard(pulled_locals)
                self.set_status(
                    f"Copied {len(pulled_locals)} item(s)! Press Ctrl+V anywhere on your Windows PC or Desktop to paste!"
                )

        threading.Thread(target=worker, daemon=True).start()

    def copy_pc_selection_to_clipboard(self):
        sel = self.pc_tree.selection()
        chosen = []
        for iid in sel:
            it = next((x for x in self.pc_entries if x["iid"] == iid), None)
            if it:
                chosen.append(it["path"])
        if chosen:
            self.internal_clipboard = {"source": "pc", "paths": chosen}
            self.set_windows_file_clipboard(chosen)
            self.set_status(
                f"Copied {len(chosen)} PC item(s) — click Phone Explorer and press Ctrl+V!"
            )

    def paste_into_phone(self):
        if not self.get_selected_serial():
            return
        win_files = self.get_windows_file_clipboard()
        if not win_files and self.internal_clipboard:
            win_files = self.internal_clipboard.get("paths", [])
        if not win_files:
            # Let user pick file if clipboard is empty
            picked = filedialog.askopenfilenames(title="Select PC file(s) to send to Phone")
            win_files = list(picked)
        if not win_files:
            return

        dest_dir = self.current_remote_dir

        def worker():
            for path in win_files:
                if os.path.exists(path):
                    self.set_status(f"Pasting {os.path.basename(path)} -> Phone {dest_dir}...")
                    self.run_cmd(
                        self.adb_base() + ["push", path, dest_dir], timeout=600
                    )
            self.set_status(f"Pasted {len(win_files)} item(s) into Phone {dest_dir}!")
            self.list_remote_files()

        threading.Thread(target=worker, daemon=True).start()

    def paste_into_pc(self):
        win_files = self.get_windows_file_clipboard()
        if not win_files and self.internal_clipboard:
            win_files = self.internal_clipboard.get("paths", [])
        if not win_files:
            return
        for src in win_files:
            if os.path.exists(src):
                dst = os.path.join(self.current_pc_dir, os.path.basename(src))
                if os.path.abspath(src) == os.path.abspath(dst):
                    continue
                if os.path.isdir(src):
                    shutil.copytree(src, dst, dirs_exist_ok=True)
                else:
                    shutil.copy2(src, dst)
        self.load_pc_dir(self.current_pc_dir)
        self.set_status(f"Pasted {len(win_files)} item(s) into PC {self.current_pc_dir}!")

    def send_selected_pc_to_phone(self):
        sel = self.pc_tree.selection()
        chosen = [
            it["path"]
            for iid in sel
            for it in self.pc_entries
            if it["iid"] == iid
        ]
        if not chosen:
            picked = filedialog.askopenfilenames(title="Select PC file(s) to upload to Phone")
            chosen = list(picked)
        if not chosen or not self.get_selected_serial():
            return
        dest = self.current_remote_dir

        def worker():
            for p in chosen:
                self.set_status(f"Sending {os.path.basename(p)} -> Phone...")
                self.run_cmd(self.adb_base() + ["push", p, dest], timeout=600)
            self.set_status(f"Sent {len(chosen)} item(s) to Phone {dest}!")
            self.list_remote_files()

        threading.Thread(target=worker, daemon=True).start()

    def send_selected_phone_to_pc(self):
        items = self.get_selected_phone_items()
        if not items or not self.get_selected_serial():
            return
        save_dir = self.current_pc_dir

        def worker():
            for it in items:
                self.set_status(f"Downloading {it['name']} -> PC {save_dir}...")
                self.run_cmd(
                    self.adb_base()
                    + ["pull", it["remote_path"], os.path.join(save_dir, it["name"])],
                    timeout=600,
                )
            self.set_status(f"Saved {len(items)} item(s) to PC folder: {save_dir}")
            self.after(0, lambda: self.load_pc_dir(save_dir))

        threading.Thread(target=worker, daemon=True).start()

    def extract_selected_archive_on_phone(self):
        items = self.get_selected_phone_items()
        if not items:
            return
        target = items[0]
        name = target["name"]
        remote_p = target["remote_path"]
        out_folder = self.current_remote_dir + os.path.splitext(name)[0]

        def worker():
            self.set_status(f"Extracting {name} on phone...")
            if name.lower().endswith(".zip"):
                cmd_str = f'mkdir -p "{out_folder}" && unzip -o "{remote_p}" -d "{out_folder}"'
            else:
                cmd_str = f'mkdir -p "{out_folder}" && tar -xf "{remote_p}" -C "{out_folder}"'
            ok, out = self.run_cmd(self.adb_base() + ["shell", cmd_str], timeout=180)
            self.set_status(f"Extracted to {out_folder}" if ok else f"Extract info: {out[:80]}")
            self.list_remote_files()

        threading.Thread(target=worker, daemon=True).start()

    def create_remote_folder(self):
        if not self.get_selected_serial():
            return
        folder_name = simpledialog.askstring("New Folder", "Enter new folder name:")
        if not folder_name:
            return
        target = self.current_remote_dir + folder_name.strip("/")
        threading.Thread(
            target=lambda: (
                self.run_cmd(self.adb_base() + ["shell", f'mkdir -p "{target}"']),
                self.list_remote_files(),
            ),
            daemon=True,
        ).start()

    def rename_selected_phone_item(self):
        items = self.get_selected_phone_items()
        if not items:
            return
        old = items[0]
        new_name = simpledialog.askstring(
            "Rename", "Enter new name:", initialvalue=old["name"]
        )
        if not new_name or new_name == old["name"]:
            return
        new_remote = self.current_remote_dir + new_name.strip("/")
        threading.Thread(
            target=lambda: (
                self.run_cmd(
                    self.adb_base() + ["shell", f'mv "{old["remote_path"]}" "{new_remote}"']
                ),
                self.list_remote_files(),
            ),
            daemon=True,
        ).start()

    def delete_selected_phone_item(self):
        items = self.get_selected_phone_items()
        if not items:
            return
        names = ", ".join(x["name"] for x in items[:3])
        if not messagebox.askyesno(
            "Confirm Delete", f"Delete {len(items)} item(s) from Phone?\n({names})"
        ):
            return

        def worker():
            for it in items:
                self.run_cmd(
                    self.adb_base() + ["shell", f'rm -rf "{it["remote_path"]}"']
                )
            self.set_status(f"Deleted {len(items)} item(s) from phone.")
            self.list_remote_files()

        threading.Thread(target=worker, daemon=True).start()

    # ---------------- TERMINAL ACTIONS ----------------
    def execute_shell_preset(self, cmd_text):
        self.term_entry.delete(0, "end")
        self.term_entry.insert(0, cmd_text)
        self.run_terminal_cmd()

    def run_terminal_cmd(self):
        cmd_text = self.term_entry.get().strip()
        if not cmd_text:
            return
        self.term_entry.delete(0, "end")

        def worker():
            _, out = self.run_cmd(self.adb_base() + ["shell", cmd_text], timeout=30)
            self.after(
                0,
                lambda: (
                    self.term_output.insert("end", f"$ {cmd_text}\n{out}\n\n"),
                    self.term_output.see("end"),
                ),
            )

        threading.Thread(target=worker, daemon=True).start()


if __name__ == "__main__":
    app = ScrcpyForWindowsApp()
    app.mainloop()
