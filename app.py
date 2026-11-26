import os
import re
import sys
import json
import shutil
import datetime
import threading
import subprocess
import tkinter as tk
from tkinter import filedialog, messagebox, simpledialog
import customtkinter as ctk
from PIL import Image

APP_NAME = "Scrcpy for Windows"
APP_VERSION = "1.0.0"
NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)


def get_appdata_dir():
    base = os.environ.get("LOCALAPPDATA") or os.path.expanduser("~")
    path = os.path.join(base, "ScrcpyForWindows")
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
    """
    Finds bundled scrcpy.exe & adb.exe automatically without requiring any manual setup.
    - Installed mode (--onedir): uses _internal/scrcpy_engine directly.
    - Portable single-EXE mode (--onefile): extracts scrcpy_engine once to %LOCALAPPDATA%
      so adb.exe stays alive cleanly without locking temp folders.
    """
    exe_dir = os.path.dirname(sys.executable) if getattr(sys, "frozen", False) else os.path.dirname(os.path.abspath(__file__))
    meipass = getattr(sys, "_MEIPASS", None)

    # 1. Check permanent folders adjacent to executable
    for folder in [
        os.path.join(exe_dir, "scrcpy_engine"),
        os.path.join(exe_dir, "_internal", "scrcpy_engine"),
        exe_dir,
    ]:
        if os.path.isfile(os.path.join(folder, "scrcpy.exe")):
            return folder

    # 2. If running as single-file Portable EXE (--onefile), unpack once to AppData
    if meipass:
        bundled_engine = os.path.join(meipass, "scrcpy_engine")
        if os.path.isfile(os.path.join(bundled_engine, "scrcpy.exe")):
            persistent_engine = os.path.join(get_appdata_dir(), f"engine_{APP_VERSION}")
            marker = os.path.join(persistent_engine, ".ready")
            if not os.path.isfile(os.path.join(persistent_engine, "scrcpy.exe")) or not os.path.isfile(marker):
                os.makedirs(persistent_engine, exist_ok=True)
                shutil.copytree(bundled_engine, persistent_engine, dirs_exist_ok=True)
                with open(marker, "w", encoding="utf-8") as mf:
                    mf.write(APP_VERSION)
            return persistent_engine

    # 3. Fallback to system PATH or local scrcpy_engine
    which_scrcpy = shutil.which("scrcpy.exe")
    if which_scrcpy:
        return os.path.dirname(which_scrcpy)
    return os.path.join(exe_dir, "scrcpy_engine")


DEFAULT_CONFIG = {
    "theme": "Dark",
    "custom_engine_dir": "",
    "quick_devices": [],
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
    """Always-on-top compact remote bar inspired by ScrcpyForAndroid VirtualButtons."""

    def __init__(self, master, send_key_callback, screenshot_callback):
        super().__init__(master)
        self.title("Remote")
        self.geometry("135x430")
        self.resizable(False, False)
        self.attributes("-topmost", True)

        ctk.CTkLabel(
            self, text="Quick Remote", font=ctk.CTkFont(size=13, weight="bold")
        ).pack(pady=(10, 6))

        remote_keys = [
            ("Power", "26"),
            ("Vol +", "24"),
            ("Vol -", "25"),
            ("Mute", "164"),
            ("Home", "3"),
            ("Back", "4"),
            ("Recents", "187"),
            ("Notifs", "83"),
        ]
        for label, code in remote_keys:
            ctk.CTkButton(
                self,
                text=label,
                height=34,
                width=110,
                command=lambda k=code: send_key_callback(k),
            ).pack(pady=3, padx=10)

        ctk.CTkButton(
            self,
            text="Screenshot",
            height=34,
            width=110,
            fg_color="#16A34A",
            hover_color="#15803D",
            command=screenshot_callback,
        ).pack(pady=(6, 10), padx=10)


class ScrcpyForWindowsApp(ctk.CTk):
    def __init__(self):
        super().__init__()
        self.config_path = os.path.join(get_appdata_dir(), "config.json")
        self.cfg = self.load_config()

        ctk.set_appearance_mode(self.cfg.get("theme", "Dark"))
        ctk.set_default_color_theme("blue")

        self.title(f"{APP_NAME} v{APP_VERSION}")
        self.geometry("980x680")
        self.minsize(900, 610)
        self.apply_window_icon()

        custom_dir = self.cfg.get("custom_engine_dir", "")
        if custom_dir and os.path.isfile(os.path.join(custom_dir, "scrcpy.exe")):
            self.engine_dir = custom_dir
        else:
            self.engine_dir = resolve_bundled_engine()

        self.adb_path = os.path.join(self.engine_dir, "adb.exe")
        self.scrcpy_path = os.path.join(self.engine_dir, "scrcpy.exe")
        self.current_remote_dir = "/sdcard/"
        self.floating_remote = None

        self.recordings_dir = os.path.join(
            os.path.expanduser("~"), "Videos", "ScrcpyForWindows"
        )
        os.makedirs(self.recordings_dir, exist_ok=True)

        self.build_header()
        self.build_tabs()
        self.build_footer()

        self.protocol("WM_DELETE_WINDOW", self.on_close)
        self.after(250, self.refresh_devices)

    def apply_window_icon(self):
        ico = resource_path(os.path.join("assets", "app.ico"))
        if os.path.isfile(ico):
            try:
                self.iconbitmap(ico)
            except Exception:
                pass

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

    # ---------------- UI HEADER & FOOTER ----------------
    def build_header(self):
        top = ctk.CTkFrame(self, corner_radius=12)
        top.pack(fill="x", padx=14, pady=(12, 6))

        png_path = resource_path(os.path.join("assets", "icon.png"))
        if os.path.isfile(png_path):
            try:
                pil_img = Image.open(png_path)
                self.logo_img = ctk.CTkImage(light_image=pil_img, dark_image=pil_img, size=(36, 36))
                ctk.CTkLabel(top, image=self.logo_img, text="").pack(side="left", padx=(14, 6), pady=10)
            except Exception:
                pass

        title_box = ctk.CTkFrame(top, fg_color="transparent")
        title_box.pack(side="left", padx=(4, 14), pady=8)
        ctk.CTkLabel(
            title_box, text="Scrcpy for Windows", font=ctk.CTkFont(size=19, weight="bold")
        ).pack(anchor="w")
        ctk.CTkLabel(
            title_box,
            text="All-in-One Android Screen Mirror, Audio & Control Studio",
            font=ctk.CTkFont(size=11),
            text_color=("gray35", "gray70"),
        ).pack(anchor="w")

        ctk.CTkButton(
            top,
            text="Start Mirroring",
            width=155,
            height=38,
            fg_color="#16A34A",
            hover_color="#15803D",
            font=ctk.CTkFont(size=14, weight="bold"),
            command=self.launch_scrcpy,
        ).pack(side="right", padx=(6, 14), pady=10)

        ctk.CTkButton(
            top,
            text="Refresh",
            width=85,
            height=36,
            command=self.refresh_devices,
        ).pack(side="right", padx=4, pady=10)

        self.device_var = ctk.StringVar(value="No Device Connected")
        self.device_menu = ctk.CTkOptionMenu(
            top, variable=self.device_var, values=["No Device Connected"], width=230, height=36
        )
        self.device_menu.pack(side="right", padx=6, pady=10)

    def build_footer(self):
        bar = ctk.CTkFrame(self, height=30, corner_radius=8)
        bar.pack(fill="x", padx=14, pady=(0, 10))
        engine_ok = os.path.isfile(self.scrcpy_path) and os.path.isfile(self.adb_path)
        init_msg = (
            "Ready — Built-in Scrcpy & ADB engine active."
            if engine_ok
            else "Engine check: Built-in scrcpy/adb not detected yet (use About & Settings tab if running from source)."
        )
        self.status_label = ctk.CTkLabel(
            bar, text=init_msg, font=ctk.CTkFont(size=12), anchor="w"
        )
        self.status_label.pack(side="left", padx=12, pady=4)

    def build_tabs(self):
        self.tabs = ctk.CTkTabview(self)
        self.tabs.pack(fill="both", expand=True, padx=14, pady=(2, 8))

        self.tab_devices = self.tabs.add("Devices & Wireless")
        self.tab_options = self.tabs.add("Scrcpy Options")
        self.tab_controls = self.tabs.add("Virtual Buttons & APK")
        self.tab_files = self.tabs.add("File Manager")
        self.tab_terminal = self.tabs.add("ADB Terminal")
        self.tab_about = self.tabs.add("Settings & Guide")

        self.setup_devices_tab()
        self.setup_options_tab()
        self.setup_controls_tab()
        self.setup_files_tab()
        self.setup_terminal_tab()
        self.setup_about_tab()

    # ---------------- TAB 1: DEVICES & WIRELESS ----------------
    def setup_devices_tab(self):
        grid = ctk.CTkFrame(self.tab_devices, fg_color="transparent")
        grid.pack(fill="x", padx=6, pady=6)
        grid.columnconfigure((0, 1), weight=1)

        # Wireless Connect + Auto USB->WiFi Card
        conn_card = ctk.CTkFrame(grid, corner_radius=10)
        conn_card.grid(row=0, column=0, sticky="nsew", padx=6, pady=6)

        ctk.CTkLabel(
            conn_card,
            text="Wireless ADB Connection",
            font=ctk.CTkFont(size=15, weight="bold"),
        ).pack(anchor="w", padx=14, pady=(12, 4))

        self.connect_ip_entry = ctk.CTkEntry(
            conn_card, placeholder_text="Phone IP:Port (e.g. 192.168.1.15:5555)"
        )
        self.connect_ip_entry.pack(fill="x", padx=14, pady=6)

        row1 = ctk.CTkFrame(conn_card, fg_color="transparent")
        row1.pack(fill="x", padx=14, pady=4)
        ctk.CTkButton(
            row1, text="Connect IP", command=self.wireless_connect
        ).pack(side="left", expand=True, fill="x", padx=(0, 4))
        ctk.CTkButton(
            row1,
            text="Save to Quick List",
            fg_color="#4B5563",
            hover_color="#374151",
            command=self.save_quick_device,
        ).pack(side="left", expand=True, fill="x", padx=(4, 0))

        ctk.CTkButton(
            conn_card,
            text="1-Click Switch USB Phone to Wi-Fi Mode",
            fg_color="#2563EB",
            hover_color="#1D4ED8",
            command=self.auto_switch_usb_to_wifi,
        ).pack(fill="x", padx=14, pady=6)

        ctk.CTkButton(
            conn_card,
            text="Disconnect All Wireless Devices",
            fg_color="#DC2626",
            hover_color="#B91C1C",
            command=self.disconnect_all,
        ).pack(fill="x", padx=14, pady=(2, 12))

        # Android 11+ Pairing + Saved Devices Card
        pair_card = ctk.CTkFrame(grid, corner_radius=10)
        pair_card.grid(row=0, column=1, sticky="nsew", padx=6, pady=6)

        ctk.CTkLabel(
            pair_card,
            text="Android 11+ Wireless Debugging Pair",
            font=ctk.CTkFont(size=15, weight="bold"),
        ).pack(anchor="w", padx=14, pady=(12, 4))

        self.pair_ip_entry = ctk.CTkEntry(
            pair_card, placeholder_text="Pairing IP:Port (from Wireless Debugging)"
        )
        self.pair_ip_entry.pack(fill="x", padx=14, pady=6)

        self.pair_code_entry = ctk.CTkEntry(
            pair_card, placeholder_text="6-Digit Wi-Fi Pairing Code"
        )
        self.pair_code_entry.pack(fill="x", padx=14, pady=6)

        ctk.CTkButton(
            pair_card, text="Pair New Device", command=self.wireless_pair
        ).pack(fill="x", padx=14, pady=(4, 8))

        q_row = ctk.CTkFrame(pair_card, fg_color="transparent")
        q_row.pack(fill="x", padx=14, pady=(2, 12))
        saved_vals = self.cfg.get("quick_devices") or ["No Saved Devices"]
        self.quick_dev_var = ctk.StringVar(value=saved_vals[0])
        self.quick_dev_menu = ctk.CTkOptionMenu(
            q_row, variable=self.quick_dev_var, values=saved_vals
        )
        self.quick_dev_menu.pack(side="left", expand=True, fill="x", padx=(0, 6))
        ctk.CTkButton(
            q_row, text="Quick Connect", width=115, command=self.connect_saved_device
        ).pack(side="right")

        self.device_status_box = ctk.CTkTextbox(
            self.tab_devices, height=175, font=ctk.CTkFont(family="Consolas", size=12)
        )
        self.device_status_box.pack(fill="both", expand=True, padx=12, pady=(4, 8))

    # ---------------- TAB 2: SCRCPY OPTIONS & PROFILES ----------------
    def setup_options_tab(self):
        frame = ctk.CTkScrollableFrame(self.tab_options)
        frame.pack(fill="both", expand=True, padx=8, pady=8)
        frame.columnconfigure((0, 1), weight=1)

        ctk.CTkLabel(
            frame, text="Quick Preset Profile:", font=ctk.CTkFont(weight="bold")
        ).grid(row=0, column=0, sticky="w", padx=12, pady=8)
        self.profile_var = ctk.StringVar(value=self.cfg.get("profile", "Balanced (Default)"))
        ctk.CTkOptionMenu(
            frame,
            variable=self.profile_var,
            values=list(PROFILES.keys()),
            command=self.apply_profile_preset,
        ).grid(row=0, column=1, sticky="ew", padx=12, pady=8)

        ctk.CTkLabel(frame, text="Max Video Resolution:").grid(
            row=1, column=0, sticky="w", padx=12, pady=7
        )
        self.res_var = ctk.StringVar(value=self.cfg.get("max_size", "Default (Original)"))
        ctk.CTkOptionMenu(
            frame,
            variable=self.res_var,
            values=["Default (Original)", "720", "1080", "1280", "1600", "1920", "2160", "2560"],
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

        self.sw_screen_off = ctk.CTkSwitch(frame, text="Turn Physical Phone Screen Off")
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
            command=lambda: os.startfile(self.recordings_dir) if hasattr(os, "startfile") else None,
        ).grid(row=10, column=1, sticky="ew", padx=12, pady=10)

    def apply_profile_preset(self, choice):
        preset = PROFILES.get(choice)
        if not preset:
            return
        self.res_var.set(preset["max_size"])
        self.bitrate_var.set(preset["bitrate"])
        self.fps_var.set(preset["max_fps"])
        self.codec_var.set(preset["video_codec"])
        self.set_status(f"Applied preset: {choice}")

    # ---------------- TAB 3: VIRTUAL BUTTONS & APK INSTALLER ----------------
    def setup_controls_tab(self):
        wrap = ctk.CTkFrame(self.tab_controls, fg_color="transparent")
        wrap.pack(fill="both", expand=True, padx=14, pady=10)
        for i in range(4):
            wrap.columnconfigure(i, weight=1)

        buttons = [
            ("Home", "3"),
            ("Back", "4"),
            ("Recent Apps", "187"),
            ("Power Toggle", "26"),
            ("Volume Up", "24"),
            ("Volume Down", "25"),
            ("Mute Audio", "164"),
            ("Notifications", "83"),
            ("Play / Pause", "85"),
            ("Next Track", "87"),
            ("Prev Track", "88"),
            ("Wake Screen", "224"),
        ]
        for idx, (label, keycode) in enumerate(buttons):
            r, c = divmod(idx, 4)
            ctk.CTkButton(
                wrap,
                text=label,
                height=44,
                command=lambda k=keycode: self.send_keyevent(k),
            ).grid(row=r, column=c, sticky="ew", padx=6, pady=6)

        tools_row = ctk.CTkFrame(wrap, fg_color="transparent")
        tools_row.grid(row=3, column=0, columnspan=4, sticky="ew", padx=6, pady=8)
        tools_row.columnconfigure((0, 1, 2), weight=1)

        ctk.CTkButton(
            tools_row,
            text="Save Phone Screenshot to PC",
            height=42,
            fg_color="#16A34A",
            hover_color="#15803D",
            command=self.capture_screenshot_to_pc,
        ).grid(row=0, column=0, sticky="ew", padx=(0, 6))

        ctk.CTkButton(
            tools_row,
            text="Install APK File to Phone (.apk)",
            height=42,
            fg_color="#2563EB",
            hover_color="#1D4ED8",
            command=self.install_apk_to_phone,
        ).grid(row=0, column=1, sticky="ew", padx=6)

        ctk.CTkButton(
            tools_row,
            text="Pop-Out Floating Side Remote",
            height=42,
            fg_color="#7C3AED",
            hover_color="#6D28D9",
            command=self.open_floating_remote,
        ).grid(row=0, column=2, sticky="ew", padx=(6, 0))

        text_frame = ctk.CTkFrame(wrap, corner_radius=10)
        text_frame.grid(row=4, column=0, columnspan=4, sticky="ew", padx=6, pady=10)
        ctk.CTkLabel(
            text_frame, text="Quick Text / PIN Injection:", font=ctk.CTkFont(weight="bold")
        ).pack(side="left", padx=12, pady=12)
        self.inject_entry = ctk.CTkEntry(
            text_frame, placeholder_text="Type text or lockscreen PIN to send to phone..."
        )
        self.inject_entry.pack(side="left", fill="x", expand=True, padx=6, pady=12)
        ctk.CTkButton(
            text_frame, text="Send + Enter", width=120, command=lambda: self.inject_text(press_enter=True)
        ).pack(side="right", padx=(4, 12), pady=12)
        ctk.CTkButton(
            text_frame, text="Send Text", width=100, command=lambda: self.inject_text(press_enter=False)
        ).pack(side="right", padx=4, pady=12)

    # ---------------- TAB 4: FILE MANAGER ----------------
    def setup_files_tab(self):
        shortcuts = ctk.CTkFrame(self.tab_files, fg_color="transparent")
        shortcuts.pack(fill="x", padx=8, pady=(6, 2))
        ctk.CTkLabel(shortcuts, text="Quick Jump:").pack(side="left", padx=(4, 8))
        for name, path in [
            ("Internal Root", "/sdcard/"),
            ("Downloads", "/sdcard/Download/"),
            ("Camera (DCIM)", "/sdcard/DCIM/Camera/"),
            ("Pictures", "/sdcard/Pictures/"),
            ("Movies", "/sdcard/Movies/"),
        ]:
            ctk.CTkButton(
                shortcuts,
                text=name,
                height=28,
                width=110,
                fg_color="#374151",
                hover_color="#4B5563",
                command=lambda p=path: self.jump_to_remote_path(p),
            ).pack(side="left", padx=3)

        nav = ctk.CTkFrame(self.tab_files, fg_color="transparent")
        nav.pack(fill="x", padx=8, pady=6)

        self.path_entry = ctk.CTkEntry(nav)
        self.path_entry.insert(0, self.current_remote_dir)
        self.path_entry.pack(side="left", fill="x", expand=True, padx=(0, 6))

        ctk.CTkButton(nav, text="Open", width=75, command=self.list_remote_files).pack(side="left", padx=2)
        ctk.CTkButton(nav, text="Up", width=65, command=self.go_up_folder).pack(side="left", padx=2)
        ctk.CTkButton(nav, text="New Folder", width=95, command=self.create_remote_folder).pack(side="left", padx=2)
        ctk.CTkButton(
            nav,
            text="Upload to Phone",
            fg_color="#16A34A",
            hover_color="#15803D",
            command=self.push_file,
        ).pack(side="left", padx=2)
        ctk.CTkButton(nav, text="Download to PC", command=self.pull_selected_file).pack(side="left", padx=2)

        self.file_listbox = tk.Listbox(
            self.tab_files,
            bg="#18181B",
            fg="#F4F4F5",
            selectbackground="#2563EB",
            font=("Consolas", 11),
            relief="flat",
            highlightthickness=0,
        )
        self.file_listbox.pack(fill="both", expand=True, padx=8, pady=6)
        self.file_listbox.bind("<Double-Button-1>", self.on_file_double_click)

    # ---------------- TAB 5: ADB TERMINAL ----------------
    def setup_terminal_tab(self):
        chips = ctk.CTkFrame(self.tab_terminal, fg_color="transparent")
        chips.pack(fill="x", padx=8, pady=(6, 2))
        ctk.CTkLabel(chips, text="Quick Commands:").pack(side="left", padx=(4, 8))
        for label, cmd in [
            ("Device Info", "getprop ro.product.manufacturer && getprop ro.product.model && getprop ro.build.version.release"),
            ("Battery Status", "dumpsys battery"),
            ("Wi-Fi IP", "ip route"),
            ("3rd-Party Apps", "pm list packages -3"),
        ]:
            ctk.CTkButton(
                chips,
                text=label,
                height=28,
                width=115,
                fg_color="#374151",
                hover_color="#4B5563",
                command=lambda c=cmd: self.execute_shell_Preset(c),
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

        ctk.CTkButton(cmd_bar, text="Run Shell Command", command=self.run_terminal_cmd).pack(
            side="right"
        )

        self.term_output = ctk.CTkTextbox(
            self.tab_terminal, font=ctk.CTkFont(family="Consolas", size=12)
        )
        self.term_output.pack(fill="both", expand=True, padx=8, pady=6)

    # ---------------- TAB 6: SETTINGS & USER GUIDE ----------------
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
            "HOW TO CONNECT YOUR ANDROID PHONE (FIRST-TIME SETUP):\n"
            "1. On your Android phone, open Settings > About Phone and tap 'Build Number' 7 times.\n"
            "2. Open Settings > System (or Additional Settings) > Developer Options.\n"
            "3. Enable 'USB Debugging'. (On Xiaomi / Redmi / Poco phones, also enable 'USB Debugging (Security settings)' so mouse/keyboard clicks work).\n"
            "4. Plug your phone into your PC via USB cable and tap 'Allow' on the phone popup.\n"
            "5. Click 'Refresh' at the top right, then click 'Start Mirroring'!\n\n"
            "WIRELESS MODE (NO CABLE):\n"
            "- Connect once via USB and click '1-Click Switch USB Phone to Wi-Fi Mode' on the first tab, OR\n"
            "- On Android 11+, open Developer Options > Wireless Debugging > 'Pair device with pairing code', enter the IP:Port and 6-digit code in the Pairing box, then connect!"
        )
        guide_card = ctk.CTkTextbox(box, height=250, font=ctk.CTkFont(size=13))
        guide_card.pack(fill="x", padx=6, pady=8)
        guide_card.insert("1.0", guide_text)
        guide_card.configure(state="disabled")

    def change_theme(self, mode):
        ctk.set_appearance_mode(mode)
        self.cfg["theme"] = mode
        self.save_config()

    def select_engine_folder(self):
        folder = filedialog.askdirectory(title="Select folder containing scrcpy.exe and adb.exe")
        if folder and os.path.isfile(os.path.join(folder, "scrcpy.exe")):
            self.engine_dir = folder
            self.adb_path = os.path.join(folder, "adb.exe")
            self.scrcpy_path = os.path.join(folder, "scrcpy.exe")
            self.cfg["custom_engine_dir"] = folder
            self.save_config()
            self.refresh_devices()
        elif folder:
            messagebox.showwarning("Not Found", "scrcpy.exe was not found in the selected folder.")

    # ---------------- CORE ACTIONS ----------------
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
                            model = f" ({p.split(':', 1)[1]})"
                    devices.append(f"{parts[0]}{model}")

            def update_ui():
                cur = self.device_var.get()
                if devices:
                    self.device_menu.configure(values=devices)
                    if cur not in devices:
                        self.device_var.set(devices[0])
                    self.set_status(f"Connected devices: {len(devices)} ready.")
                else:
                    self.device_menu.configure(values=["No Device Connected"])
                    self.device_var.set("No Device Connected")
                    self.set_status("No phone detected — plug in USB or connect via Wi-Fi.")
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

        def worker():
            self.set_status(f"Connecting to {addr}...")
            _, out = self.run_cmd([self.adb_path, "connect", addr])
            self.log_device_box(out)
            self.refresh_devices()

        threading.Thread(target=worker, daemon=True).start()

    def save_quick_device(self):
        addr = self.connect_ip_entry.get().strip()
        if not addr:
            return
        if ":" not in addr:
            addr = f"{addr}:5555"
        saved = list(self.cfg.get("quick_devices", []))
        if addr not in saved:
            saved.append(addr)
            self.cfg["quick_devices"] = saved
            self.save_config()
            self.quick_dev_menu.configure(values=saved)
            self.quick_dev_var.set(addr)
            self.set_status(f"Saved {addr} to Quick Devices.")

    def connect_saved_device(self):
        val = self.quick_dev_var.get()
        if val and val != "No Saved Devices":
            self.connect_ip_entry.delete(0, "end")
            self.connect_ip_entry.insert(0, val)
            self.wireless_connect(val)

    def auto_switch_usb_to_wifi(self):
        serial = self.get_selected_serial()
        if not serial:
            messagebox.showinfo("Connect USB First", "Plug in your phone via USB first so its Wi-Fi IP can be configured automatically.")
            return

        def worker():
            self.set_status("Detecting phone Wi-Fi IP & enabling TCP/IP 5555...")
            _, route_out = self.run_cmd(self.adb_base() + ["shell", "ip", "route"])
            ip_match = re.search(r"src\s+(\d+\.\d+\.\d+\.\d+)", route_out)
            _, tcp_out = self.run_cmd(self.adb_base() + ["tcpip", "5555"])
            self.log_device_box(tcp_out)
            if ip_match:
                phone_ip = f"{ip_match.group(1)}:5555"
                self.after(0, lambda: (
                    self.connect_ip_entry.delete(0, "end"),
                    self.connect_ip_entry.insert(0, phone_ip),
                ))
                _, conn_out = self.run_cmd([self.adb_path, "connect", phone_ip])
                self.log_device_box(f"Auto-connected Wi-Fi: {conn_out}")
                self.set_status(f"Wi-Fi active on {phone_ip}! You can unplug the USB cable now.")
                self.refresh_devices()
            else:
                self.set_status("TCP/IP 5555 enabled! Enter your phone's Wi-Fi IP and click Connect.")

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
            messagebox.showwarning("Missing Info", "Enter both Pairing IP:Port and the 6-digit pairing code.")
            return
        threading.Thread(
            target=lambda: (
                self.set_status(f"Pairing with {addr}..."),
                self.log_device_box(self.run_cmd([self.adb_path, "pair", addr, code])[1]),
                self.set_status("Pairing finished — now enter the main Wireless Debugging IP:Port and click Connect IP."),
            ),
            daemon=True,
        ).start()

    def launch_scrcpy(self):
        self.save_config()
        if not os.path.isfile(self.scrcpy_path):
            messagebox.showerror("Engine Missing", "Built-in scrcpy.exe was not found.")
            return
        serial = self.get_selected_serial()
        if not serial:
            messagebox.showwarning("No Device Connected", "Connect an Android phone via USB or Wi-Fi first.")
            return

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

        if self.sw_awake.get():
            cmd.append("--stay-awake")
        if self.sw_screen_off.get():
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
            self.set_status(f"Mirroring started on {serial}")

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

    def send_keyevent(self, keycode):
        if not self.get_selected_serial():
            return
        threading.Thread(
            target=lambda: self.run_cmd(
                self.adb_base() + ["shell", "input", "keyevent", keycode]
            ),
            daemon=True,
        ).start()

    def inject_text(self, press_enter=False):
        txt = self.inject_entry.get()
        if not txt or not self.get_selected_serial():
            return
        safe_txt = txt.replace(" ", "%s")

        def worker():
            self.run_cmd(self.adb_base() + ["shell", "input", "text", safe_txt])
            if press_enter:
                self.run_cmd(self.adb_base() + ["shell", "input", "keyevent", "66"])
            self.set_status("Sent text to phone.")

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
                    os.startfile(pics_dir)
            else:
                self.set_status("Failed to capture screenshot.")

        threading.Thread(target=worker, daemon=True).start()

    def install_apk_to_phone(self):
        if not self.get_selected_serial():
            messagebox.showwarning("No Device", "Connect a phone first.")
            return
        apk_path = filedialog.askopenfilename(
            title="Select APK File to Install",
            filetypes=[("Android APK", "*.apk"), ("All Files", "*.*")],
        )
        if not apk_path:
            return

        def worker():
            self.set_status(f"Installing {os.path.basename(apk_path)} on phone...")
            ok, out = self.run_cmd(self.adb_base() + ["install", "-r", apk_path], timeout=180)
            self.set_status(f"APK Install: {out.splitlines()[-1] if out else ('Success' if ok else 'Failed')}")

        threading.Thread(target=worker, daemon=True).start()

    def open_floating_remote(self):
        if self.floating_remote is None or not self.floating_remote.winfo_exists():
            self.floating_remote = FloatingRemoteWindow(
                self, self.send_keyevent, self.capture_screenshot_to_pc
            )
        else:
            self.floating_remote.focus()

    # ---------------- FILE MANAGER ACTIONS ----------------
    def jump_to_remote_path(self, path):
        self.path_entry.delete(0, "end")
        self.path_entry.insert(0, path)
        self.list_remote_files()

    def list_remote_files(self):
        if not self.get_selected_serial():
            return
        path = self.path_entry.get().strip() or "/sdcard/"
        if not path.endswith("/"):
            path += "/"
        self.current_remote_dir = path

        def worker():
            _, out = self.run_cmd(self.adb_base() + ["shell", "ls", "-1p", path])
            items = [line.strip() for line in out.splitlines() if line.strip()]

            def update_list():
                self.file_listbox.delete(0, "end")
                for item in items:
                    self.file_listbox.insert("end", item)
                self.set_status(f"Loaded {len(items)} items from {path}")

            self.after(0, update_list)

        threading.Thread(target=worker, daemon=True).start()

    def on_file_double_click(self, _event):
        sel = self.file_listbox.curselection()
        if not sel:
            return
        name = self.file_listbox.get(sel[0])
        if name.endswith("/"):
            self.jump_to_remote_path(self.current_remote_dir + name)

    def go_up_folder(self):
        parts = self.current_remote_dir.rstrip("/").split("/")
        parent = "/".join(parts[:-1]) + "/" if len(parts) > 1 else "/"
        self.jump_to_remote_path(parent)

    def create_remote_folder(self):
        if not self.get_selected_serial():
            return
        folder_name = simpledialog.askstring("New Folder", "Enter folder name:")
        if not folder_name:
            return
        target = self.current_remote_dir + folder_name.strip("/")
        threading.Thread(
            target=lambda: (
                self.run_cmd(self.adb_base() + ["shell", "mkdir", "-p", target]),
                self.list_remote_files(),
            ),
            daemon=True,
        ).start()

    def push_file(self):
        if not self.get_selected_serial():
            return
        local_file = filedialog.askopenfilename(title="Select file to upload to phone")
        if not local_file:
            return
        dest = self.current_remote_dir
        threading.Thread(
            target=lambda: (
                self.set_status(f"Uploading {os.path.basename(local_file)}..."),
                self.run_cmd(self.adb_base() + ["push", local_file, dest], timeout=300),
                self.set_status("Upload complete!"),
                self.list_remote_files(),
            ),
            daemon=True,
        ).start()

    def pull_selected_file(self):
        sel = self.file_listbox.curselection()
        if not sel or not self.get_selected_serial():
            return
        name = self.file_listbox.get(sel[0]).rstrip("/")
        remote_target = self.current_remote_dir + name
        save_dir = filedialog.askdirectory(title="Select PC folder to save downloaded item")
        if not save_dir:
            return
        threading.Thread(
            target=lambda: (
                self.set_status(f"Downloading {name}..."),
                self.run_cmd(self.adb_base() + ["pull", remote_target, save_dir], timeout=300),
                self.set_status(f"Saved {name} to {save_dir}"),
            ),
            daemon=True,
        ).start()

    # ---------------- TERMINAL ACTIONS ----------------
    def execute_shell_Preset(self, cmd_text):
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
