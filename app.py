import os
import re
import sys
import json
import time
import shlex
import shutil
import socket
import struct
import ctypes
import datetime
import threading
import subprocess
import zipfile
import urllib.request
import urllib.parse
from concurrent.futures import ThreadPoolExecutor, as_completed
import tkinter as tk
from tkinter import ttk, filedialog, messagebox, simpledialog
import customtkinter as ctk
from PIL import Image

APP_NAME = "AD Wireless Studio"
APP_SUBTITLE = "By Asad Watto • Smart Mirror, Download Router & ZArchiver Hub"
APP_VERSION = "3.0.0"
AUTHOR_GITHUB = "https://github.com/asadwatto"
AUTHOR_TELEGRAM = "http://t.me/rubymods"
AUTHOR_EMAIL = "asadwatto6023@gmail.com"

NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)

IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".webp", ".bmp", ".gif"}
VIDEO_EXTS = {".mp4", ".mkv", ".avi", ".mov", ".webm", ".3gp"}
AUDIO_EXTS = {".mp3", ".wav", ".aac", ".ogg", ".flac", ".m4a"}
ARCHIVE_EXTS = {".zip", ".tar", ".gz", ".7z", ".rar"}


def get_appdata_dir():
    base = os.environ.get("LOCALAPPDATA") or os.path.expanduser("~")
    path = os.path.join(base, "ADWirelessStudio")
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
            if not os.path.isfile(os.path.join(persistent_engine, "scrcpy.exe")) or not os.path.isfile(marker):
                os.makedirs(persistent_engine, exist_ok=True)
                shutil.copytree(bundled_engine, persistent_engine, dirs_exist_ok=True)
                with open(marker, "w", encoding="utf-8") as mf:
                    mf.write(APP_VERSION)
            return persistent_engine

    which_scrcpy = shutil.which("scrcpy.exe")
    if which_scrcpy:
        return os.path.dirname(which_scrcpy)
    return os.path.join(exe_dir, "scrcpy_engine")


def format_size(num_bytes):
    try:
        n = float(num_bytes)
    except Exception:
        return ""
    if n <= 0:
        return "0 B"
    for unit in ["B", "KB", "MB", "GB", "TB"]:
        if n < 1024.0 or unit == "TB":
            return f"{int(n)} B" if unit == "B" else f"{n:.1f} {unit}"
        n /= 1024.0
    return ""


def file_icon_for(name, is_dir):
    if is_dir:
        return "📁"
    ext = os.path.splitext(name)[1].lower()
    if ext in IMAGE_EXTS:
        return "🖼️"
    if ext in VIDEO_EXTS:
        return "🎬"
    if ext in AUDIO_EXTS:
        return "🎵"
    if ext in ARCHIVE_EXTS:
        return "📦"
    if ext == ".apk":
        return "🤖"
    if ext in {".pdf", ".txt", ".doc", ".docx", ".xls", ".xlsx", ".ppt", ".pptx"}:
        return "📄"
    return "📃"


def get_windows_clipboard_files():
    if sys.platform != "win32":
        return []
    CF_HDROP = 15
    try:
        from ctypes import wintypes
        user32 = ctypes.windll.user32
        shell32 = ctypes.windll.shell32

        user32.OpenClipboard.argtypes = [wintypes.HWND]
        user32.OpenClipboard.restype = wintypes.BOOL
        user32.IsClipboardFormatAvailable.argtypes = [wintypes.UINT]
        user32.IsClipboardFormatAvailable.restype = wintypes.BOOL
        user32.GetClipboardData.argtypes = [wintypes.UINT]
        user32.GetClipboardData.restype = wintypes.HANDLE
        user32.CloseClipboard.argtypes = []
        user32.CloseClipboard.restype = wintypes.BOOL
        shell32.DragQueryFileW.argtypes = [wintypes.HANDLE, wintypes.UINT, wintypes.LPWSTR, wintypes.UINT]
        shell32.DragQueryFileW.restype = wintypes.UINT

        files = []
        if not user32.IsClipboardFormatAvailable(CF_HDROP):
            return []
        if user32.OpenClipboard(None):
            try:
                hdrop = user32.GetClipboardData(CF_HDROP)
                if hdrop:
                    count = shell32.DragQueryFileW(hdrop, 0xFFFFFFFF, None, 0)
                    for i in range(count):
                        length = shell32.DragQueryFileW(hdrop, i, None, 0) + 1
                        buf = ctypes.create_unicode_buffer(length)
                        shell32.DragQueryFileW(hdrop, i, buf, length)
                        if buf.value and os.path.exists(buf.value):
                            files.append(buf.value)
            finally:
                user32.CloseClipboard()
        return files
    except Exception:
        try:
            res = subprocess.run(
                ["powershell", "-NoProfile", "-Command", "(Get-Clipboard -Format FileDropList).FullName"],
                capture_output=True,
                text=True,
                creationflags=NO_WINDOW,
                timeout=5,
            )
            return [p.strip() for p in res.stdout.splitlines() if p.strip() and os.path.exists(p.strip())]
        except Exception:
            return []


def set_windows_clipboard_files(file_paths):
    valid_paths = [os.path.abspath(p) for p in file_paths if os.path.exists(p)]
    if not valid_paths or sys.platform != "win32":
        return False
    CF_HDROP = 15
    GMEM_MOVEABLE = 0x0002
    GMEM_ZEROINIT = 0x0040
    try:
        from ctypes import wintypes
        kernel32 = ctypes.windll.kernel32
        user32 = ctypes.windll.user32

        kernel32.GlobalAlloc.argtypes = [wintypes.UINT, ctypes.c_size_t]
        kernel32.GlobalAlloc.restype = wintypes.HGLOBAL
        kernel32.GlobalLock.argtypes = [wintypes.HGLOBAL]
        kernel32.GlobalLock.restype = ctypes.c_void_p
        kernel32.GlobalUnlock.argtypes = [wintypes.HGLOBAL]
        kernel32.GlobalUnlock.restype = wintypes.BOOL
        kernel32.GlobalFree.argtypes = [wintypes.HGLOBAL]
        kernel32.GlobalFree.restype = wintypes.HGLOBAL

        user32.OpenClipboard.argtypes = [wintypes.HWND]
        user32.OpenClipboard.restype = wintypes.BOOL
        user32.EmptyClipboard.argtypes = []
        user32.EmptyClipboard.restype = wintypes.BOOL
        user32.SetClipboardData.argtypes = [wintypes.UINT, wintypes.HANDLE]
        user32.SetClipboardData.restype = wintypes.HANDLE
        user32.CloseClipboard.argtypes = []
        user32.CloseClipboard.restype = wintypes.BOOL

        header = struct.pack("<IiiII", 20, 0, 0, 0, 1)
        joined = ("\0".join(valid_paths) + "\0\0").encode("utf-16le")
        payload = header + joined

        hglobal = kernel32.GlobalAlloc(GMEM_MOVEABLE | GMEM_ZEROINIT, len(payload))
        if not hglobal:
            return False
        ptr = kernel32.GlobalLock(hglobal)
        if not ptr:
            kernel32.GlobalFree(hglobal)
            return False
        ctypes.memmove(ptr, payload, len(payload))
        kernel32.GlobalUnlock(hglobal)

        if user32.OpenClipboard(None):
            try:
                user32.EmptyClipboard()
                if user32.SetClipboardData(CF_HDROP, hglobal):
                    return True
            finally:
                user32.CloseClipboard()
        kernel32.GlobalFree(hglobal)
    except Exception:
        pass

    try:
        escaped = ",".join("'" + p.replace("'", "''") + "'" for p in valid_paths)
        subprocess.run(
            ["powershell", "-NoProfile", "-Command", f"Set-Clipboard -Path {escaped}"],
            capture_output=True,
            creationflags=NO_WINDOW,
            timeout=6,
        )
        return True
    except Exception:
        return False


def parse_android_ls(output):
    entries = []
    pattern = re.compile(
        r"^([dl\-cbps][rwxstST\-+@.]{9,11})\s+\d+\s+\S+\s+\S+\s+(\d+)?\s*"
        r"(\d{4}-\d{2}-\d{2}\s+\d{2}:\d{2}|\w{3}\s+\d+\s+[\d:]{4,5})\s+(.+)$"
    )
    for raw_line in output.splitlines():
        line = raw_line.strip()
        if not line or line.startswith("total "):
            continue
        m = pattern.match(line)
        if not m:
            continue
        perms, size_str, date_str, name_part = m.groups()
        kind = perms[0]
        if kind == "l" and " -> " in name_part:
            name, _ = name_part.split(" -> ", 1)
            is_dir = True
        else:
            name = name_part
            is_dir = kind == "d"
        name = name.strip()
        if not name or name in (".", ".."):
            continue
        size_val = int(size_str) if (size_str and size_str.isdigit()) else 0
        entries.append(
            {"name": name, "is_dir": is_dir, "size": size_val, "date": date_str.strip()}
        )
    entries.sort(key=lambda x: (not x["is_dir"], x["name"].lower()))
    return entries


# Harmless cyber drama HTML animation pushed locally for fun friend pranks
CYBER_DRAMA_HTML = """<!DOCTYPE html>
<html>
<head>
<meta charset="utf-8"/>
<meta name="viewport" content="width=device-width,initial-scale=1,maximum-scale=1,user-scalable=no"/>
<title>SYSTEM OVERRIDE</title>
<style>
  body { margin:0; background:#020617; color:#22c55e; font-family:monospace; overflow:hidden; display:flex; flex-direction:column; justify-content:center; align-items:center; height:100vh; text-align:center; }
  .glitch { font-size:28px; font-weight:bold; color:#ef4444; text-shadow:2px 0 #22c55e, -2px 0 #3b82f6; animation:blink 0.45s infinite; margin-bottom:12px; }
  .box { border:2px solid #ef4444; background:rgba(15,23,42,0.92); padding:20px; width:84%; border-radius:12px; box-shadow:0 0 28px rgba(239,68,68,0.5); }
  .bar-wrap { width:100%; background:#1e293b; height:18px; border-radius:9px; overflow:hidden; margin:14px 0; border:1px solid #22c55e; }
  .bar { height:100%; width:0%; background:linear-gradient(90deg,#ef4444,#f59e0b,#22c55e); animation:fillup 9s infinite; }
  .log { font-size:13px; color:#38bdf8; text-align:left; height:110px; overflow:hidden; line-height:1.5; }
  .pin-card { margin-top:14px; padding-top:10px; border-top:1px dashed #475569; color:#facc15; font-size:14px; }
  @keyframes blink { 0%,100%{opacity:1;} 50%{opacity:0.45;} }
  @keyframes fillup { 0%{width:5%;} 50%{width:78%;} 90%{width:99%;} 100%{width:100%;} }
</style>
</head>
<body>
  <div class="box">
    <div class="glitch">⚠ AD CYBER OVERRIDE ⚠</div>
    <div>REMOTE TERMINAL SYNC IN PROGRESS...</div>
    <div class="bar-wrap"><div class="bar"></div></div>
    <div class="log" id="logbox">
      > Mounting /sdcard/ partition... OK<br/>
      > Cloning WhatsApp stickers... 88%<br/>
      > Activating Matrix Visual Engine...<br/>
      > Fun Prank Mode Active (AD Studio)!
    </div>
    <div class="pin-card">🔒 FUN PRANK SCREEN ACTIVE<br/>Ask your friend on PC to release!</div>
  </div>
</body>
</html>
"""


DEFAULT_CONFIG = {
    "theme": "Dark",
    "accent_preset": "Cyber Emerald",
    "custom_engine_dir": "",
    "last_wireless_ip": "",
    "auto_reconnect_startup": True,
    "keep_alive_wireless": True,
    "recent_wireless": [],
    "lockscreen_pin": "",
    "auto_unlock_on_start": True,
    "stealth_screen_off": True,
    "smart_intercept_phone_dl": True,
    "watch_pc_downloads_prompt": True,
    "pc_download_dir": "",
    "profile": "Balanced (Default)",
    "max_size": "Default (Original)",
    "bitrate": "8M",
    "max_fps": "60",
    "video_codec": "h264",
    "audio_enabled": True,
    "audio_source": "output",
    "stay_awake": True,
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

ACCENT_COLORS = {
    "Cyber Emerald": ("#10B981", "#059669", "#064E3B"),
    "Royal Indigo": ("#6366F1", "#4F46E5", "#1E1B4B"),
    "Crimson Neon": ("#F43F5E", "#E11D48", "#4C0519"),
}


class FloatingRemoteWindow(ctk.CTkToplevel):
    """Floating Cyber Remote Bar with Screen-Off Blackout, Scroll/Reels & Quick Keys."""

    def __init__(self, master):
        super().__init__(master)
        self.app = master
        self.title("AD Remote")
        self.geometry("172x590")
        self.resizable(False, False)
        self.attributes("-topmost", True)
        self.configure(fg_color="#0B0F19")

        ctk.CTkLabel(
            self, text="⚡ AD Remote", font=ctk.CTkFont(size=14, weight="bold"), text_color="#10B981"
        ).pack(pady=(10, 4))

        ctk.CTkButton(
            self,
            text="☀ Wake + Unlock",
            height=30,
            width=145,
            fg_color="#10B981",
            hover_color="#059669",
            text_color="#022C22",
            font=ctk.CTkFont(weight="bold"),
            command=self.app.wake_and_unlock_phone,
        ).pack(pady=2, padx=8)

        ctk.CTkButton(
            self,
            text="🕶 Blackout Screen",
            height=30,
            width=145,
            fg_color="#6366F1",
            hover_color="#4F46E5",
            command=self.app.apply_stealth_blackout_now,
        ).pack(pady=2, padx=8)

        ctk.CTkButton(
            self,
            text="🔆 Restore Screen",
            height=28,
            width=145,
            fg_color="#334155",
            hover_color="#475569",
            command=self.app.restore_phone_display_normal,
        ).pack(pady=2, padx=8)

        ctk.CTkLabel(
            self, text="Reels & Page Scroll", font=ctk.CTkFont(size=11, weight="bold"), text_color="#94A3B8"
        ).pack(pady=(6, 2))

        ctk.CTkButton(
            self,
            text="⬆ Prev Reel / Up",
            height=32,
            width=145,
            fg_color="#059669",
            hover_color="#047857",
            command=lambda: self.app.swipe_screen("up_page"),
        ).pack(pady=2, padx=8)

        ctk.CTkButton(
            self,
            text="⬇ Next Reel / Down",
            height=32,
            width=145,
            fg_color="#059669",
            hover_color="#047857",
            command=lambda: self.app.swipe_screen("down_page"),
        ).pack(pady=2, padx=8)

        lr = ctk.CTkFrame(self, fg_color="transparent")
        lr.pack(pady=2, padx=8, fill="x")
        ctk.CTkButton(
            lr, text="⬅", height=28, width=68, fg_color="#1E293B", command=lambda: self.app.swipe_screen("left")
        ).pack(side="left", padx=(0, 4))
        ctk.CTkButton(
            lr, text="➡", height=28, width=68, fg_color="#1E293B", command=lambda: self.app.swipe_screen("right")
        ).pack(side="right", padx=(4, 0))

        ctk.CTkLabel(
            self, text="Hardware Keys", font=ctk.CTkFont(size=11, weight="bold"), text_color="#94A3B8"
        ).pack(pady=(6, 2))

        for label, code in [
            ("Home", "3"),
            ("Back", "4"),
            ("Recent Apps", "187"),
            ("Vol +", "24"),
            ("Vol -", "25"),
        ]:
            ctk.CTkButton(
                self,
                text=label,
                height=28,
                width=145,
                fg_color="#1E293B",
                hover_color="#334155",
                command=lambda k=code: self.app.send_keyevent(k),
            ).pack(pady=2, padx=8)

        ctk.CTkButton(
            self,
            text="📸 Screenshot to PC",
            height=30,
            width=145,
            fg_color="#2563EB",
            hover_color="#1D4ED8",
            command=self.app.capture_screenshot_to_pc,
        ).pack(pady=(6, 8), padx=8)


class ADWirelessStudioApp(ctk.CTk):
    def __init__(self):
        super().__init__()
        self.config_path = os.path.join(get_appdata_dir(), "config_v3.json")
        self.preview_cache_dir = os.path.join(get_appdata_dir(), "preview_cache")
        self.clipboard_stage_dir = os.path.join(get_appdata_dir(), "clipboard_stage")
        os.makedirs(self.preview_cache_dir, exist_ok=True)
        os.makedirs(self.clipboard_stage_dir, exist_ok=True)

        self.cfg = self.load_config()
        ctk.set_appearance_mode(self.cfg.get("theme", "Dark"))

        self.title(f"{APP_NAME} v{APP_VERSION} — By Asad Watto")
        self.geometry("1240x760")
        self.minsize(1060, 660)
        self.configure(fg_color=("#F1F5F9", "#090D16"))
        self.apply_window_icon()

        custom_dir = self.cfg.get("custom_engine_dir", "")
        if custom_dir and os.path.isfile(os.path.join(custom_dir, "scrcpy.exe")):
            self.engine_dir = custom_dir
        else:
            self.engine_dir = resolve_bundled_engine()

        self.adb_path = os.path.join(self.engine_dir, "adb.exe")
        self.scrcpy_path = os.path.join(self.engine_dir, "scrcpy.exe")

        self.current_remote_dir = "/sdcard/"
        self.current_pc_dir = os.path.join(os.path.expanduser("~"), "Desktop")
        if not os.path.isdir(self.current_pc_dir):
            self.current_pc_dir = os.path.expanduser("~")

        default_dl = os.path.join(os.path.expanduser("~"), "Downloads", "AD_Phone_Downloads")
        self.pc_download_dir = self.cfg.get("pc_download_dir") or default_dl
        os.makedirs(self.pc_download_dir, exist_ok=True)

        self.pc_main_downloads_folder = os.path.join(os.path.expanduser("~"), "Downloads")
        self.known_pc_downloads = set()
        if os.path.isdir(self.pc_main_downloads_folder):
            try:
                self.known_pc_downloads = set(os.listdir(self.pc_main_downloads_folder))
            except Exception:
                pass

        self.known_phone_downloads = set()
        self.phone_dl_initialized = False

        self.remote_entries_cache = []
        self.pc_entries_cache = []
        self.floating_remote = None
        self.auto_scroll_job = None
        self.prank_guard_active = False
        self.prank_pin_code = "1234"
        self.saved_orig_brightness = None
        self.saved_orig_mode = None
        self.preview_ctk_img = None
        self.current_preview_local_path = None
        self.alive = True
        self.nav_buttons = {}
        self.pages = {}

        self.recordings_dir = os.path.join(
            os.path.expanduser("~"), "Videos", "ADWirelessStudio"
        )
        os.makedirs(self.recordings_dir, exist_ok=True)

        self.configure_treeview_style()
        self.build_modern_shell()

        self.protocol("WM_DELETE_WINDOW", self.on_close)
        self.after(250, self.startup_sequence)
        self.after(15000, self.wireless_keepalive_tick)
        self.after(4500, self.smart_download_watcher_tick)

    def get_accent(self):
        return ACCENT_COLORS.get(self.cfg.get("accent_preset", "Cyber Emerald"), ACCENT_COLORS["Cyber Emerald"])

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
        primary, hover, dark_bg = self.get_accent()
        style.configure(
            "ZArchiver.Treeview",
            background="#0F172A",
            foreground="#F8FAFC",
            fieldbackground="#0F172A",
            borderwidth=0,
            rowheight=29,
            font=("Segoe UI", 10),
        )
        style.configure(
            "ZArchiver.Treeview.Heading",
            background=dark_bg,
            foreground="#ECFDF5",
            relief="flat",
            font=("Segoe UI", 10, "bold"),
        )
        style.map(
            "ZArchiver.Treeview",
            background=[("selected", hover)],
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
        try:
            self.cfg["last_wireless_ip"] = self.connect_ip_entry.get().strip()
            self.cfg["auto_reconnect_startup"] = bool(self.sw_auto_reconnect.get())
            self.cfg["keep_alive_wireless"] = bool(self.sw_keepalive.get())
            self.cfg["stealth_screen_off"] = bool(self.sw_header_screen_off.get())
            self.cfg["lockscreen_pin"] = self.pin_entry.get().strip()
            self.cfg["auto_unlock_on_start"] = bool(self.sw_auto_unlock.get())
            self.cfg["smart_intercept_phone_dl"] = bool(self.sw_intercept_phone_dl.get())
            self.cfg["watch_pc_downloads_prompt"] = bool(self.sw_watch_pc_dl.get())
            self.cfg["pc_download_dir"] = self.pc_download_dir
            self.cfg["profile"] = self.profile_var.get()
            self.cfg["max_size"] = self.res_var.get()
            self.cfg["bitrate"] = self.bitrate_var.get()
            self.cfg["max_fps"] = self.fps_var.get()
            self.cfg["video_codec"] = self.codec_var.get()
            self.cfg["audio_enabled"] = bool(self.sw_audio.get())
            self.cfg["audio_source"] = self.audio_src_var.get()
            self.cfg["stay_awake"] = bool(self.sw_awake.get())
            self.cfg["always_on_top"] = bool(self.sw_top.get())
            self.cfg["fullscreen"] = bool(self.sw_fullscreen.get())
            self.cfg["borderless"] = bool(self.sw_borderless.get())
            self.cfg["show_touches"] = bool(self.sw_touches.get())
            self.cfg["read_only"] = bool(self.sw_readonly.get())
            self.cfg["record_mp4"] = bool(self.sw_record.get())
            with open(self.config_path, "w", encoding="utf-8") as f:
                json.dump(self.cfg, f, indent=2)
        except Exception:
            pass

    def on_close(self):
        self.alive = False
        self.prank_guard_active = False
        # Safely restore screen if dimmed before closing
        if self.saved_orig_brightness is not None and self.get_selected_serial():
            try:
                self.restore_phone_display_normal(blocking=True)
            except Exception:
                pass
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
        if self.alive:
            self.after(0, lambda: self.status_label.configure(text=text))

    # =========================================================================
    # MODERN SIDEBAR STUDIO SHELL & MULTI-LAYOUT NAVIGATION
    # =========================================================================
    def build_modern_shell(self):
        primary, hover, dark_bg = self.get_accent()

        # Root Grid: Left Sidebar (col 0) + Main Workspace (col 1)
        self.grid_columnconfigure(0, weight=0)
        self.grid_columnconfigure(1, weight=1)
        self.grid_rowconfigure(0, weight=1)
        self.grid_rowconfigure(1, weight=0)

        # --- LEFT SIDEBAR RAIL ---
        self.sidebar = ctk.CTkFrame(
            self, width=235, corner_radius=0, fg_color=("#E2E8F0", "#0F172A")
        )
        self.sidebar.grid(row=0, column=0, rowspan=2, sticky="nsew")
        self.sidebar.grid_propagate(False)

        brand_box = ctk.CTkFrame(self.sidebar, fg_color="transparent")
        brand_box.pack(fill="x", padx=14, pady=(18, 12))

        png_path = resource_path(os.path.join("assets", "icon.png"))
        if os.path.isfile(png_path):
            try:
                pil_img = Image.open(png_path)
                self.logo_img = ctk.CTkImage(light_image=pil_img, dark_image=pil_img, size=(42, 42))
                ctk.CTkLabel(brand_box, image=self.logo_img, text="").pack(side="left", padx=(0, 10))
            except Exception:
                pass

        b_txt = ctk.CTkFrame(brand_box, fg_color="transparent")
        b_txt.pack(side="left", fill="x")
        ctk.CTkLabel(
            b_txt, text="AD Wireless", font=ctk.CTkFont(size=18, weight="bold"), text_color=primary
        ).pack(anchor="w")
        ctk.CTkLabel(
            b_txt, text="STUDIO v3.0 • ASAD", font=ctk.CTkFont(size=10, weight="bold"), text_color="gray55"
        ).pack(anchor="w")

        # Sidebar Navigation Items
        nav_items = [
            ("hub", "📡  Wireless & Wi-Fi Hub"),
            ("downloads", "⚡  Smart Download Router"),
            ("files", "🗂️  ZArchiver PC ⇄ Phone"),
            ("controls", "🎮  Screen-Off & Scroll Pad"),
            ("pranks", "🎭  Fun Prank & Lock Lab"),
            ("quality", "🎬  Mirror Quality & Audio"),
            ("terminal", "💻  ADB Shell & About AD"),
        ]
        for key, title in nav_items:
            btn = ctk.CTkButton(
                self.sidebar,
                text=title,
                anchor="w",
                height=40,
                corner_radius=10,
                fg_color="transparent",
                text_color=("gray15", "#E2E8F0"),
                hover_color=("gray75", "#1E293B"),
                font=ctk.CTkFont(size=13, weight="bold"),
                command=lambda k=key: self.switch_page(k),
            )
            btn.pack(fill="x", padx=12, pady=3)
            self.nav_buttons[key] = btn

        # Emergency Unfreeze / Restore Card at Bottom of Sidebar
        emerg_card = ctk.CTkFrame(self.sidebar, corner_radius=10, fg_color=("#CBD5E1", "#1E293B"))
        emerg_card.pack(side="bottom", fill="x", padx=12, pady=14)
        ctk.CTkLabel(
            emerg_card, text="🛡 Quick Safety Reset", font=ctk.CTkFont(size=11, weight="bold")
        ).pack(pady=(8, 2))
        ctk.CTkButton(
            emerg_card,
            text="Restore Screen & Stop Pranks",
            height=30,
            fg_color="#EF4444",
            hover_color="#DC2626",
            font=ctk.CTkFont(size=11, weight="bold"),
            command=self.stop_all_pranks_and_restore,
        ).pack(fill="x", padx=8, pady=(2, 8))

        # --- RIGHT MAIN WORKSPACE ---
        self.right_area = ctk.CTkFrame(self, fg_color="transparent")
        self.right_area.grid(row=0, column=1, sticky="nsew", padx=14, pady=(12, 6))
        self.right_area.grid_rowconfigure(1, weight=1)
        self.right_area.grid_columnconfigure(0, weight=1)

        # Top Command Header Bar
        self.topbar = ctk.CTkFrame(
            self.right_area, corner_radius=14, fg_color=("#FFFFFF", "#111827")
        )
        self.topbar.grid(row=0, column=0, sticky="ew", pady=(0, 10))

        self.device_var = ctk.StringVar(value="No Device Connected")
        self.device_menu = ctk.CTkOptionMenu(
            self.topbar,
            variable=self.device_var,
            values=["No Device Connected"],
            width=225,
            height=36,
            fg_color="#1E293B",
            button_color="#334155",
        )
        self.device_menu.pack(side="left", padx=(14, 6), pady=10)

        ctk.CTkButton(
            self.topbar,
            text="🔄 Refresh",
            width=88,
            height=36,
            fg_color="#334155",
            hover_color="#475569",
            command=self.refresh_devices,
        ).pack(side="left", padx=4, pady=10)

        self.sw_header_screen_off = ctk.CTkSwitch(
            self.topbar,
            text="Stealth Screen-OFF Mode (Phone Black, Backend 100% ON)",
            progress_color=primary,
            font=ctk.CTkFont(size=12, weight="bold"),
        )
        if self.cfg.get("stealth_screen_off", True):
            self.sw_header_screen_off.select()
        self.sw_header_screen_off.pack(side="left", padx=14, pady=10)

        ctk.CTkButton(
            self.topbar,
            text="▶ Launch Mirror",
            width=155,
            height=38,
            fg_color=primary,
            hover_color=hover,
            text_color="#022C22" if self.cfg.get("accent_preset") == "Cyber Emerald" else "#FFFFFF",
            font=ctk.CTkFont(size=14, weight="bold"),
            command=self.launch_scrcpy,
        ).pack(side="right", padx=(6, 14), pady=10)

        # Page Container
        self.page_container = ctk.CTkFrame(self.right_area, fg_color="transparent")
        self.page_container.grid(row=1, column=0, sticky="nsew")
        self.page_container.grid_rowconfigure(0, weight=1)
        self.page_container.grid_columnconfigure(0, weight=1)

        for key in ["hub", "downloads", "files", "controls", "pranks", "quality", "terminal"]:
            frame = ctk.CTkFrame(self.page_container, fg_color="transparent")
            frame.grid(row=0, column=0, sticky="nsew")
            self.pages[key] = frame

        self.setup_hub_page(self.pages["hub"])
        self.setup_downloads_page(self.pages["downloads"])
        self.setup_files_page(self.pages["files"])
        self.setup_controls_page(self.pages["controls"])
        self.setup_pranks_page(self.pages["pranks"])
        self.setup_quality_page(self.pages["quality"])
        self.setup_terminal_about_page(self.pages["terminal"])

        # Footer Status Bar
        footer = ctk.CTkFrame(self, height=28, corner_radius=8, fg_color=("#E2E8F0", "#0F172A"))
        footer.grid(row=1, column=1, sticky="ew", padx=14, pady=(0, 10))
        engine_ok = os.path.isfile(self.scrcpy_path) and os.path.isfile(self.adb_path)
        msg = (
            f"{APP_NAME} Ready — Stealth Screen-Off Engine & Smart PC⇄Phone Download Router Active!"
            if engine_ok
            else "Engine check: Built-in scrcpy/adb not detected yet (select folder in ADB & About tab if running raw .py)."
        )
        self.status_label = ctk.CTkLabel(footer, text=msg, font=ctk.CTkFont(size=12), anchor="w")
        self.status_label.pack(side="left", padx=12, pady=3)

        self.switch_page("hub")

    def switch_page(self, key):
        primary, hover, _ = self.get_accent()
        for k, btn in self.nav_buttons.items():
            if k == key:
                btn.configure(fg_color=primary, text_color="#022C22" if primary == "#10B981" else "#FFFFFF")
            else:
                btn.configure(fg_color="transparent", text_color=("gray15", "#E2E8F0"))
        self.pages[key].tkraise()

    # =========================================================================
    # PAGE 1: WIRELESS & WI-FI HUB
    # =========================================================================
    def setup_hub_page(self, parent):
        parent.columnconfigure(0, weight=5)
        parent.columnconfigure(1, weight=6)
        parent.rowconfigure(0, weight=1)

        left_col = ctk.CTkFrame(parent, fg_color="transparent")
        left_col.grid(row=0, column=0, sticky="nsew", padx=(0, 6))

        conn_card = ctk.CTkFrame(left_col, corner_radius=14, fg_color=("#FFFFFF", "#111827"))
        conn_card.pack(fill="x", pady=(0, 8))

        ctk.CTkLabel(
            conn_card,
            text="📡 Wireless ADB Connect (Auto-Saved History)",
            font=ctk.CTkFont(size=14, weight="bold"),
        ).pack(anchor="w", padx=14, pady=(12, 4))

        ip_row = ctk.CTkFrame(conn_card, fg_color="transparent")
        ip_row.pack(fill="x", padx=14, pady=4)
        self.connect_ip_entry = ctk.CTkEntry(ip_row, placeholder_text="e.g. 192.168.1.15:5555", height=34)
        if self.cfg.get("last_wireless_ip"):
            self.connect_ip_entry.insert(0, self.cfg["last_wireless_ip"])
        self.connect_ip_entry.pack(side="left", fill="x", expand=True, padx=(0, 6))
        self.connect_ip_entry.bind("<Return>", lambda _e: self.wireless_connect())

        ctk.CTkButton(
            ip_row,
            text="Connect & Save",
            width=125,
            height=34,
            fg_color="#10B981",
            hover_color="#059669",
            text_color="#022C22",
            font=ctk.CTkFont(weight="bold"),
            command=self.wireless_connect,
        ).pack(side="right")

        sw_row = ctk.CTkFrame(conn_card, fg_color="transparent")
        sw_row.pack(fill="x", padx=14, pady=4)
        self.sw_auto_reconnect = ctk.CTkSwitch(sw_row, text="Auto-Connect on Startup")
        if self.cfg.get("auto_reconnect_startup", True):
            self.sw_auto_reconnect.select()
        self.sw_auto_reconnect.pack(side="left", padx=(0, 12))

        self.sw_keepalive = ctk.CTkSwitch(sw_row, text="Keep Backend Awake (Screen OFF)")
        if self.cfg.get("keep_alive_wireless", True):
            self.sw_keepalive.select()
        self.sw_keepalive.pack(side="left")

        btn_row = ctk.CTkFrame(conn_card, fg_color="transparent")
        btn_row.pack(fill="x", padx=14, pady=(6, 12))
        ctk.CTkButton(
            btn_row,
            text="⚡ 1-Click USB ➔ Wi-Fi Permanent Switch",
            height=34,
            fg_color="#2563EB",
            hover_color="#1D4ED8",
            command=self.auto_switch_usb_to_wifi,
        ).pack(side="left", expand=True, fill="x", padx=(0, 4))
        ctk.CTkButton(
            btn_row,
            text="Disconnect",
            width=100,
            height=34,
            fg_color="#EF4444",
            hover_color="#DC2626",
            command=self.disconnect_all,
        ).pack(side="right", padx=(4, 0))

        # Recent Saved IPs Card
        rec_card = ctk.CTkFrame(left_col, corner_radius=14, fg_color=("#FFFFFF", "#111827"))
        rec_card.pack(fill="both", expand=True, pady=(0, 8))
        rec_hdr = ctk.CTkFrame(rec_card, fg_color="transparent")
        rec_hdr.pack(fill="x", padx=14, pady=(10, 2))
        ctk.CTkLabel(
            rec_hdr,
            text="🕒 Recent & Saved Phones (1-Click Connect)",
            font=ctk.CTkFont(size=13, weight="bold"),
        ).pack(side="left")
        ctk.CTkButton(
            rec_hdr,
            text="Clear",
            width=65,
            height=24,
            fg_color="#334155",
            command=self.clear_recent_ips,
        ).pack(side="right")

        self.recent_list_frame = ctk.CTkScrollableFrame(rec_card, height=130, fg_color="transparent")
        self.recent_list_frame.pack(fill="both", expand=True, padx=10, pady=(2, 8))
        self.render_recent_ips()

        # Android 11+ Pairing Card
        pair_card = ctk.CTkFrame(left_col, corner_radius=14, fg_color=("#FFFFFF", "#111827"))
        pair_card.pack(fill="x")
        ctk.CTkLabel(
            pair_card,
            text="🔑 Android 11+ First-Time 6-Digit Pairing",
            font=ctk.CTkFont(size=13, weight="bold"),
        ).pack(anchor="w", padx=14, pady=(10, 2))
        p_row = ctk.CTkFrame(pair_card, fg_color="transparent")
        p_row.pack(fill="x", padx=14, pady=(2, 12))
        self.pair_ip_entry = ctk.CTkEntry(p_row, placeholder_text="Pairing IP:Port")
        self.pair_ip_entry.pack(side="left", fill="x", expand=True, padx=(0, 4))
        self.pair_code_entry = ctk.CTkEntry(p_row, placeholder_text="6-Digit Code", width=105)
        self.pair_code_entry.pack(side="left", padx=4)
        ctk.CTkButton(p_row, text="Pair", width=75, fg_color="#6366F1", command=self.wireless_pair).pack(
            side="right", padx=(4, 0)
        )

        # RIGHT COLUMN: HOME WI-FI RADAR
        right_col = ctk.CTkFrame(parent, fg_color="transparent")
        right_col.grid(row=0, column=1, sticky="nsew", padx=(6, 0))

        wifi_card = ctk.CTkFrame(right_col, corner_radius=14, fg_color=("#FFFFFF", "#111827"))
        wifi_card.pack(fill="both", expand=True, pady=(0, 8))

        w_hdr = ctk.CTkFrame(wifi_card, fg_color="transparent")
        w_hdr.pack(fill="x", padx=14, pady=(12, 4))
        ctk.CTkLabel(
            w_hdr,
            text="🌐 Home Wi-Fi Device Radar",
            font=ctk.CTkFont(size=14, weight="bold"),
        ).pack(side="left")

        self.btn_scan_wifi = ctk.CTkButton(
            w_hdr,
            text="🔍 Scan Home Wi-Fi",
            width=145,
            height=32,
            fg_color="#10B981",
            hover_color="#059669",
            text_color="#022C22",
            font=ctk.CTkFont(weight="bold"),
            command=self.scan_home_wifi_devices,
        )
        self.btn_scan_wifi.pack(side="right")

        ctk.CTkLabel(
            wifi_card,
            text="Discovers active phones on your Wi-Fi router. Click any phone to trigger the ADB Allow prompt or connection notification.",
            font=ctk.CTkFont(size=11),
            text_color="gray55",
            wraplength=500,
            justify="left",
        ).pack(anchor="w", padx=14, pady=(0, 4))

        self.wifi_scan_frame = ctk.CTkScrollableFrame(wifi_card, height=220, fg_color="transparent")
        self.wifi_scan_frame.pack(fill="both", expand=True, padx=10, pady=(2, 10))
        ctk.CTkLabel(
            self.wifi_scan_frame,
            text="Click 'Scan Home Wi-Fi' above to list devices connected to your router.",
            text_color="gray55",
        ).pack(pady=30)

        self.device_status_box = ctk.CTkTextbox(
            right_col, height=110, corner_radius=12, font=ctk.CTkFont(family="Consolas", size=11)
        )
        self.device_status_box.pack(fill="x")

    # =========================================================================
    # PAGE 2: SMART CROSS-DEVICE DOWNLOAD ROUTER (PHONE ➔ PC & PC ➔ PHONE)
    # =========================================================================
    def setup_downloads_page(self, parent):
        parent.columnconfigure((0, 1), weight=1)
        parent.rowconfigure(1, weight=1)

        # TOP CARD: DIRECT SMART URL DOWNLOAD LAUNCHER (ASK WHERE TO SAVE!)
        url_card = ctk.CTkFrame(parent, corner_radius=14, fg_color=("#FFFFFF", "#111827"))
        url_card.grid(row=0, column=0, columnspan=2, sticky="ew", pady=(0, 10))

        ctk.CTkLabel(
            url_card,
            text="⚡ AD Smart Cross-Device Download Center (Zero Mobile Storage Waste!)",
            font=ctk.CTkFont(size=15, weight="bold"),
            text_color="#10B981",
        ).pack(anchor="w", padx=16, pady=(12, 2))

        ctk.CTkLabel(
            url_card,
            text="Paste any file URL (or grab link copied on your Phone) and choose whether to save it directly on PC, directly on Phone, or Both!",
            font=ctk.CTkFont(size=11),
            text_color="gray55",
        ).pack(anchor="w", padx=16, pady=(0, 8))

        u_row = ctk.CTkFrame(url_card, fg_color="transparent")
        u_row.pack(fill="x", padx=16, pady=(0, 8))
        self.dl_url_entry = ctk.CTkEntry(
            u_row, placeholder_text="Paste direct download link (https://...) or click 'Grab Link from Phone'", height=36
        )
        self.dl_url_entry.pack(side="left", fill="x", expand=True, padx=(0, 8))

        ctk.CTkButton(
            u_row,
            text="📱 Grab Phone Clipboard Link",
            height=36,
            fg_color="#334155",
            hover_color="#475569",
            command=self.grab_phone_link_for_download,
        ).pack(side="right")

        act_row = ctk.CTkFrame(url_card, fg_color="transparent")
        act_row.pack(fill="x", padx=16, pady=(2, 14))
        act_row.columnconfigure((0, 1, 2), weight=1)

        ctk.CTkButton(
            act_row,
            text="💻 Download Direct to PC (Skip Phone Storage)",
            height=40,
            fg_color="#10B981",
            hover_color="#059669",
            text_color="#022C22",
            font=ctk.CTkFont(weight="bold"),
            command=lambda: self.start_smart_url_download(target="pc"),
        ).grid(row=0, column=0, sticky="ew", padx=(0, 6))

        ctk.CTkButton(
            act_row,
            text="📱 Download Direct to Phone (/sdcard/Download)",
            height=40,
            fg_color="#2563EB",
            hover_color="#1D4ED8",
            font=ctk.CTkFont(weight="bold"),
            command=lambda: self.start_smart_url_download(target="phone"),
        ).grid(row=0, column=1, sticky="ew", padx=6)

        ctk.CTkButton(
            act_row,
            text="❓ Ask Me Every Time (Smart Choice Popup)",
            height=40,
            fg_color="#6366F1",
            hover_color="#4F46E5",
            font=ctk.CTkFont(weight="bold"),
            command=lambda: self.start_smart_url_download(target="ask"),
        ).grid(row=0, column=2, sticky="ew", padx=(6, 0))

        # BOTTOM LEFT: AUTO INTERCEPT PHONE DOWNLOADS -> MOVE TO PC!
        ph_intercept = ctk.CTkFrame(parent, corner_radius=14, fg_color=("#FFFFFF", "#111827"))
        ph_intercept.grid(row=1, column=0, sticky="nsew", padx=(0, 6))

        ctk.CTkLabel(
            ph_intercept,
            text="📲 Phone ➔ PC Direct Download Interceptor",
            font=ctk.CTkFont(size=14, weight="bold"),
        ).pack(anchor="w", padx=14, pady=(12, 4))

        ctk.CTkLabel(
            ph_intercept,
            text="Whenever you download ANY file on your mobile browser/apps, AD Studio detects it automatically, moves it straight into your PC Downloads folder, and cleans it from your mobile storage!",
            font=ctk.CTkFont(size=11),
            text_color="gray55",
            wraplength=440,
            justify="left",
        ).pack(anchor="w", padx=14, pady=(0, 8))

        self.sw_intercept_phone_dl = ctk.CTkSwitch(
            ph_intercept,
            text="Auto-Redirect Phone Downloads Straight to PC (Remove from Phone)",
            font=ctk.CTkFont(size=12, weight="bold"),
            progress_color="#10B981",
        )
        if self.cfg.get("smart_intercept_phone_dl", True):
            self.sw_intercept_phone_dl.select()
        self.sw_intercept_phone_dl.pack(anchor="w", padx=14, pady=6)

        dir_row = ctk.CTkFrame(ph_intercept, fg_color="transparent")
        dir_row.pack(fill="x", padx=14, pady=6)
        self.pc_dl_dir_lbl = ctk.CTkLabel(
            dir_row,
            text=f"PC Target: {self.pc_download_dir}",
            font=ctk.CTkFont(size=11),
            text_color="#38BDF8",
            anchor="w",
        )
        self.pc_dl_dir_lbl.pack(side="left", fill="x", expand=True)
        ctk.CTkButton(
            dir_row, text="Change Folder", width=110, height=28, fg_color="#334155", command=self.choose_pc_dl_dir
        ).pack(side="right", padx=4)
        ctk.CTkButton(
            dir_row,
            text="Open Folder",
            width=95,
            height=28,
            fg_color="#059669",
            command=lambda: os.startfile(self.pc_download_dir) if hasattr(os, "startfile") else None,
        ).pack(side="right")

        # BOTTOM RIGHT: PC DOWNLOAD WATCHER -> PROMPT TO SEND TO PHONE + LOG
        pc_watch = ctk.CTkFrame(parent, corner_radius=14, fg_color=("#FFFFFF", "#111827"))
        pc_watch.grid(row=1, column=1, sticky="nsew", padx=(6, 0))

        ctk.CTkLabel(
            pc_watch,
            text="💻 PC ➔ Phone Smart Download Prompt",
            font=ctk.CTkFont(size=14, weight="bold"),
        ).pack(anchor="w", padx=14, pady=(12, 4))

        ctk.CTkLabel(
            pc_watch,
            text="When a new file finishes downloading in your PC 'Downloads' folder (from Chrome/Edge), AD Studio pops up asking: 'Send this file to your Android Phone too?'",
            font=ctk.CTkFont(size=11),
            text_color="gray55",
            wraplength=440,
            justify="left",
        ).pack(anchor="w", padx=14, pady=(0, 8))

        self.sw_watch_pc_dl = ctk.CTkSwitch(
            pc_watch,
            text="Ask 'Send to Mobile?' When PC Downloads a New File",
            font=ctk.CTkFont(size=12, weight="bold"),
            progress_color="#3B82F6",
        )
        if self.cfg.get("watch_pc_downloads_prompt", True):
            self.sw_watch_pc_dl.select()
        self.sw_watch_pc_dl.pack(anchor="w", padx=14, pady=6)

        self.dl_log_box = ctk.CTkTextbox(
            pc_watch, height=150, corner_radius=10, font=ctk.CTkFont(family="Consolas", size=11)
        )
        self.dl_log_box.pack(fill="both", expand=True, padx=14, pady=(6, 12))
        self.dl_log_box.insert(
            "end",
            "[AD Router Active] Monitoring Phone /sdcard/Download & PC Downloads folder...\n",
        )

    def log_dl(self, msg):
        if not self.alive:
            return
        stamp = datetime.datetime.now().strftime("%H:%M:%S")
        self.after(
            0,
            lambda: (
                self.dl_log_box.insert("end", f"[{stamp}] {msg}\n"),
                self.dl_log_box.see("end"),
            ),
        )

    def choose_pc_dl_dir(self):
        d = filedialog.askdirectory(title="Select PC Folder for Redirected Mobile Downloads")
        if d:
            self.pc_download_dir = d
            self.pc_dl_dir_lbl.configure(text=f"PC Target: {d}")
            self.save_config()

    def grab_phone_link_for_download(self):
        if not self.get_selected_serial():
            messagebox.showwarning("No Phone", "Connect your phone first.")
            return

        def worker():
            _, out = self.run_cmd(self.adb_base() + ["shell", "cmd", "clipboard", "get-primary-clip"], timeout=5)
            m = re.search(r"(https?://\S+)", out)
            if m:
                url = m.group(1).strip()
                self.after(
                    0,
                    lambda: (
                        self.dl_url_entry.delete(0, "end"),
                        self.dl_url_entry.insert(0, url),
                        self.set_status("Grabbed download link from Phone clipboard!"),
                    ),
                )
            else:
                self.set_status("No http/https link found in Phone clipboard — paste URL manually.")

        threading.Thread(target=worker, daemon=True).start()

    def start_smart_url_download(self, target="ask"):
        url = self.dl_url_entry.get().strip()
        if not url or not url.startswith(("http://", "https://")):
            messagebox.showinfo("Enter URL", "Paste a valid http:// or https:// download link first.")
            return

        if target == "ask":
            ans = messagebox.askyesnocancel(
                "AD Smart Download Destination",
                "Where do you want to download this file?\n\n"
                "• Click YES  ➔ Save DIRECTLY on PC (Zero mobile storage used!)\n"
                "• Click NO   ➔ Save DIRECTLY on Mobile (/sdcard/Download/)\n"
                "• Click CANCEL ➔ Abort",
            )
            if ans is None:
                return
            target = "pc" if ans else "phone"

        parsed_path = urllib.parse.unquote(urllib.parse.urlparse(url).path)
        filename = os.path.basename(parsed_path) or f"AD_Download_{int(time.time())}.bin"
        filename = re.sub(r'[<>:"/\\|?*]', "_", filename)

        def worker():
            os.makedirs(self.pc_download_dir, exist_ok=True)
            local_file = os.path.join(self.pc_download_dir, filename)
            self.log_dl(f"Downloading {filename} from URL...")
            self.set_status(f"Downloading {filename}...")
            try:
                req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 ADWirelessStudio/3.0"})
                with urllib.request.urlopen(req, timeout=60) as resp, open(local_file, "wb") as out_f:
                    shutil.copyfileobj(resp, out_f)
            except Exception as e:
                self.log_dl(f"Download error: {e}")
                self.set_status(f"Download failed: {e}")
                return

            if target == "pc":
                self.log_dl(f"Saved directly to PC: {local_file}")
                self.set_status(f"Downloaded directly to PC: {filename}")
                if hasattr(os, "startfile"):
                    os.startfile(self.pc_download_dir)
            else:
                if not self.get_selected_serial():
                    self.log_dl("Phone not connected — kept file safely on PC instead.")
                    return
                self.log_dl(f"Pushing {filename} directly to Phone /sdcard/Download/...")
                # Temporarily mark known so interceptor doesn't bounce it back
                self.known_phone_downloads.add(filename)
                ok, _ = self.run_cmd(
                    self.adb_base() + ["push", local_file, f"/sdcard/Download/{filename}"], timeout=600
                )
                if ok:
                    try:
                        os.remove(local_file)
                    except Exception:
                        pass
                    self.log_dl(f"Delivered directly to Phone /sdcard/Download/{filename}!")
                    self.set_status(f"Saved {filename} to Mobile /sdcard/Download!")

        threading.Thread(target=worker, daemon=True).start()

    def smart_download_watcher_tick(self):
        """Background daemon that routes Phone Downloads -> PC and prompts PC Downloads -> Phone."""
        if not self.alive:
            return

        def worker():
            serial = self.get_selected_serial()
            # 1. Watch PC Downloads folder for newly completed downloads -> offer to push to Phone
            if serial and self.sw_watch_pc_dl.get() and os.path.isdir(self.pc_main_downloads_folder):
                try:
                    cur_pc = set(os.listdir(self.pc_main_downloads_folder))
                    new_pc = cur_pc - self.known_pc_downloads
                    temp_exts = (".crdownload", ".part", ".tmp", ".opdownload", ".download")
                    ready_new = [
                        f for f in new_pc
                        if not f.lower().endswith(temp_exts)
                        and os.path.isfile(os.path.join(self.pc_main_downloads_folder, f))
                    ]
                    # Update known set for completed files
                    for f in ready_new:
                        self.known_pc_downloads.add(f)
                        full_p = os.path.join(self.pc_main_downloads_folder, f)
                        self.after(0, lambda fp=full_p, fn=f: self.prompt_send_new_pc_download_to_phone(fp, fn))
                except Exception:
                    pass

            # 2. Watch Phone /sdcard/Download/ -> auto-pull completed downloads to PC & delete from Phone!
            if serial and self.sw_intercept_phone_dl.get():
                ok, out = self.run_cmd(
                    [self.adb_path, "-s", serial, "shell", "ls -la /sdcard/Download/"], timeout=8
                )
                if ok:
                    entries = parse_android_ls(out)
                    temp_exts = (".crdownload", ".part", ".tmp", ".download")
                    files_now = {
                        e["name"]: e["size"]
                        for e in entries
                        if not e["is_dir"] and not e["name"].lower().endswith(temp_exts) and e["size"] > 0
                    }
                    if not self.phone_dl_initialized:
                        self.known_phone_downloads = set(files_now.keys())
                        self.phone_dl_initialized = True
                    else:
                        new_ph = [nm for nm in files_now if nm not in self.known_phone_downloads]
                        for nm in new_ph:
                            # Wait 1.5s and re-verify size isn't still growing (active download)
                            sz1 = files_now[nm]
                            time.sleep(1.5)
                            _, out_chk = self.run_cmd(
                                [self.adb_path, "-s", serial, "shell", f"ls -la {shlex.quote('/sdcard/Download/' + nm)}"],
                                timeout=6,
                            )
                            chk_parsed = parse_android_ls(out_chk)
                            if chk_parsed and chk_parsed[0]["size"] != sz1:
                                continue  # Still downloading, catch on next tick!
                            self.known_phone_downloads.add(nm)
                            os.makedirs(self.pc_download_dir, exist_ok=True)
                            dst_pc = os.path.join(self.pc_download_dir, nm)
                            self.log_dl(f"Intercepted Phone download '{nm}' ➔ Moving directly to PC...")
                            ok_pull, _ = self.run_cmd(
                                [self.adb_path, "-s", serial, "pull", f"/sdcard/Download/{nm}", dst_pc],
                                timeout=600,
                            )
                            if ok_pull and os.path.isfile(dst_pc):
                                self.run_cmd(
                                    [self.adb_path, "-s", serial, "shell", f"rm -f {shlex.quote('/sdcard/Download/' + nm)}"],
                                    timeout=6,
                                )
                                self.run_cmd(
                                    [
                                        self.adb_path, "-s", serial, "shell",
                                        f"cmd notification post -t 'AD Download Router' 'ad_dl' {shlex.quote(nm + ' moved directly to PC!')}"
                                    ],
                                    timeout=5,
                                )
                                self.log_dl(f"Moved '{nm}' to PC ({self.pc_download_dir}) & freed Phone storage!")
                                self.set_status(f"Phone download '{nm}' saved directly on PC!")

        threading.Thread(target=worker, daemon=True).start()
        self.after(6000, self.smart_download_watcher_tick)

    def prompt_send_new_pc_download_to_phone(self, filepath, filename):
        if not os.path.isfile(filepath) or not self.get_selected_serial():
            return
        ans = messagebox.askyesno(
            "AD Download Router — New PC Download",
            f"You just downloaded on PC:\n\n📄 {filename}\n\nDo you want to send a copy directly to your Mobile (/sdcard/Download/)?",
        )
        if ans:
            def _push():
                self.known_phone_downloads.add(filename)
                self.log_dl(f"Sending PC download '{filename}' to Mobile...")
                ok, _ = self.run_cmd(
                    self.adb_base() + ["push", filepath, f"/sdcard/Download/{filename}"], timeout=600
                )
                if ok:
                    self.log_dl(f"Delivered '{filename}' to Mobile /sdcard/Download/!")
                    self.set_status(f"Sent '{filename}' to Mobile!")
            threading.Thread(target=_push, daemon=True).start()

    # =========================================================================
    # PAGE 3: ZARCHIVER DUAL-PANE FILE MANAGER (PC ⇄ PHONE + PREVIEW)
    # =========================================================================
    def setup_files_page(self, parent):
        parent.rowconfigure(1, weight=1)
        parent.columnconfigure(0, weight=1)

        banner = ctk.CTkFrame(parent, corner_radius=12, fg_color=("#047857", "#064E3B"))
        banner.grid(row=0, column=0, sticky="ew", pady=(0, 8))

        ctk.CTkLabel(
            banner,
            text="🗂️ ZArchiver Dual Explorer (Ctrl+C / Ctrl+V Between PC & Phone)",
            font=ctk.CTkFont(size=14, weight="bold"),
            text_color="#ECFDF5",
        ).pack(side="left", padx=14, pady=8)

        ctk.CTkButton(
            banner,
            text="📥 Paste PC Clipboard to Phone (Ctrl+V)",
            height=28,
            fg_color="#10B981",
            hover_color="#059669",
            text_color="#022C22",
            font=ctk.CTkFont(size=12, weight="bold"),
            command=self.paste_pc_clipboard_to_phone,
        ).pack(side="right", padx=(4, 12), pady=6)

        ctk.CTkButton(
            banner,
            text="📋 Copy Phone File to PC Clipboard (Ctrl+C)",
            height=28,
            fg_color="#F59E0B",
            hover_color="#D97706",
            text_color="#111827",
            font=ctk.CTkFont(size=12, weight="bold"),
            command=self.copy_selected_phone_to_pc_clipboard,
        ).pack(side="right", padx=4, pady=6)

        body = ctk.CTkFrame(parent, fg_color="transparent")
        body.grid(row=1, column=0, sticky="nsew")
        body.columnconfigure(0, weight=4)
        body.columnconfigure(1, weight=6)
        body.columnconfigure(2, weight=3)
        body.rowconfigure(0, weight=1)

        # PANE 1: PC EXPLORER
        pc_card = ctk.CTkFrame(body, corner_radius=12, fg_color=("#FFFFFF", "#111827"))
        pc_card.grid(row=0, column=0, sticky="nsew", padx=(0, 4))

        pc_top = ctk.CTkFrame(pc_card, fg_color="transparent")
        pc_top.pack(fill="x", padx=8, pady=(8, 4))
        ctk.CTkLabel(pc_top, text="💻 Computer", font=ctk.CTkFont(size=13, weight="bold")).pack(side="left")
        ctk.CTkButton(
            pc_top,
            text="Send to Phone ➡",
            width=120,
            height=26,
            fg_color="#10B981",
            text_color="#022C22",
            font=ctk.CTkFont(weight="bold"),
            command=self.send_selected_pc_to_phone,
        ).pack(side="right")

        pc_places = ctk.CTkFrame(pc_card, fg_color="transparent")
        pc_places.pack(fill="x", padx=6, pady=2)
        home = os.path.expanduser("~")
        for lbl, pth in [
            ("Desktop", os.path.join(home, "Desktop")),
            ("Downloads", os.path.join(home, "Downloads")),
            ("Pictures", os.path.join(home, "Pictures")),
        ]:
            ctk.CTkButton(
                pc_places,
                text=lbl,
                height=24,
                width=68,
                fg_color="#334155",
                command=lambda p=pth: self.jump_pc_dir(p),
            ).pack(side="left", padx=2)

        drives = [f"{d}:\\" for d in "CDEFGHIJ" if os.path.exists(f"{d}:\\")] or [home]
        self.drive_var = ctk.StringVar(value=drives[0])
        ctk.CTkOptionMenu(
            pc_places, variable=self.drive_var, values=drives, width=68, height=24, command=self.jump_pc_dir
        ).pack(side="right", padx=2)

        pc_nav = ctk.CTkFrame(pc_card, fg_color="transparent")
        pc_nav.pack(fill="x", padx=8, pady=4)
        self.pc_path_entry = ctk.CTkEntry(pc_nav, height=28)
        self.pc_path_entry.insert(0, self.current_pc_dir)
        self.pc_path_entry.pack(side="left", fill="x", expand=True, padx=(0, 4))
        self.pc_path_entry.bind("<Return>", lambda _e: self.jump_pc_dir(self.pc_path_entry.get()))
        ctk.CTkButton(pc_nav, text="⬆", width=32, height=28, command=self.go_up_pc_dir).pack(side="left", padx=2)
        ctk.CTkButton(pc_nav, text="🔄", width=32, height=28, command=self.refresh_pc_files).pack(side="left")

        pc_tree_wrap = tk.Frame(pc_card, bg="#0F172A")
        pc_tree_wrap.pack(fill="both", expand=True, padx=8, pady=(2, 8))
        self.pc_tree = ttk.Treeview(
            pc_tree_wrap, columns=("name", "size"), show="headings", style="ZArchiver.Treeview", selectmode="extended"
        )
        self.pc_tree.heading("name", text="PC File / Folder")
        self.pc_tree.heading("size", text="Size")
        self.pc_tree.column("name", width=180, anchor="w")
        self.pc_tree.column("size", width=65, anchor="e")
        pc_scroll = ttk.Scrollbar(pc_tree_wrap, orient="vertical", command=self.pc_tree.yview)
        self.pc_tree.configure(yscrollcommand=pc_scroll.set)
        self.pc_tree.pack(side="left", fill="both", expand=True)
        pc_scroll.pack(side="right", fill="y")
        self.pc_tree.bind("<Double-1>", self.on_pc_double_click)
        self.pc_tree.bind("<<TreeviewSelect>>", self.on_pc_select)

        # PANE 2: PHONE ZARCHIVER EXPLORER
        ph_card = ctk.CTkFrame(body, corner_radius=12, fg_color=("#FFFFFF", "#111827"))
        ph_card.grid(row=0, column=1, sticky="nsew", padx=4)

        ph_top = ctk.CTkFrame(ph_card, fg_color="transparent")
        ph_top.pack(fill="x", padx=8, pady=(8, 4))
        ctk.CTkLabel(
            ph_top, text="📱 Phone ZArchiver", font=ctk.CTkFont(size=13, weight="bold"), text_color="#10B981"
        ).pack(side="left")
        ctk.CTkButton(
            ph_top,
            text="⬅ Send to PC",
            width=110,
            height=26,
            fg_color="#2563EB",
            command=self.send_selected_phone_to_pc_pane,
        ).pack(side="right", padx=2)

        ph_places = ctk.CTkFrame(ph_card, fg_color="transparent")
        ph_places.pack(fill="x", padx=6, pady=2)
        for lbl, pth in [
            ("Internal", "/sdcard/"),
            ("Camera", "/sdcard/DCIM/Camera/"),
            ("Download", "/sdcard/Download/"),
            ("Pictures", "/sdcard/Pictures/"),
            ("WhatsApp", "/sdcard/Android/media/com.whatsapp/WhatsApp/Media/"),
        ]:
            ctk.CTkButton(
                ph_places,
                text=lbl,
                height=24,
                width=74,
                fg_color="#065F46",
                hover_color="#047857",
                command=lambda p=pth: self.jump_to_remote_path(p),
            ).pack(side="left", padx=2)

        ph_nav = ctk.CTkFrame(ph_card, fg_color="transparent")
        ph_nav.pack(fill="x", padx=8, pady=4)
        self.path_entry = ctk.CTkEntry(ph_nav, height=28)
        self.path_entry.insert(0, self.current_remote_dir)
        self.path_entry.pack(side="left", fill="x", expand=True, padx=(0, 4))
        self.path_entry.bind("<Return>", lambda _e: self.list_remote_files())
        ctk.CTkButton(ph_nav, text="⬆", width=32, height=28, command=self.go_up_folder).pack(side="left", padx=2)
        ctk.CTkButton(ph_nav, text="🔄", width=32, height=28, command=self.list_remote_files).pack(side="left", padx=2)
        ctk.CTkButton(ph_nav, text="+ Folder", width=66, height=28, command=self.create_remote_folder).pack(
            side="left", padx=2
        )

        z_bar = ctk.CTkFrame(ph_card, fg_color="transparent")
        z_bar.pack(fill="x", padx=8, pady=(0, 4))
        self.search_var = ctk.StringVar()
        self.search_var.trace_add("write", lambda *_: self.populate_phone_tree())
        ctk.CTkEntry(
            z_bar, textvariable=self.search_var, placeholder_text="🔍 Filter...", height=26, width=120
        ).pack(side="left", padx=(0, 4))
        ctk.CTkButton(
            z_bar, text="📦 Extract ZIP", width=90, height=25, fg_color="#334155", command=self.extract_selected_zip
        ).pack(side="left", padx=2)
        ctk.CTkButton(
            z_bar, text="🗜️ Make ZIP", width=84, height=25, fg_color="#334155", command=self.compress_selected_to_zip
        ).pack(side="left", padx=2)
        ctk.CTkButton(
            z_bar, text="🗑️ Delete", width=70, height=25, fg_color="#EF4444", command=self.delete_selected_remote
        ).pack(side="right", padx=2)

        ph_tree_wrap = tk.Frame(ph_card, bg="#0F172A")
        ph_tree_wrap.pack(fill="both", expand=True, padx=8, pady=(2, 8))
        self.phone_tree = ttk.Treeview(
            ph_tree_wrap,
            columns=("name", "size", "date"),
            show="headings",
            style="ZArchiver.Treeview",
            selectmode="extended",
        )
        self.phone_tree.heading("name", text="Phone File / Folder")
        self.phone_tree.heading("size", text="Size")
        self.phone_tree.heading("date", text="Modified")
        self.phone_tree.column("name", width=215, anchor="w")
        self.phone_tree.column("size", width=70, anchor="e")
        self.phone_tree.column("date", width=110, anchor="w")
        ph_scroll = ttk.Scrollbar(ph_tree_wrap, orient="vertical", command=self.phone_tree.yview)
        self.phone_tree.configure(yscrollcommand=ph_scroll.set)
        self.phone_tree.pack(side="left", fill="both", expand=True)
        ph_scroll.pack(side="right", fill="y")

        self.phone_tree.bind("<Double-1>", self.on_phone_double_click)
        self.phone_tree.bind("<<TreeviewSelect>>", self.on_phone_select)
        self.phone_tree.bind("<Control-c>", lambda _e: self.copy_selected_phone_to_pc_clipboard())
        self.phone_tree.bind("<Control-C>", lambda _e: self.copy_selected_phone_to_pc_clipboard())
        self.phone_tree.bind("<Control-v>", lambda _e: self.paste_pc_clipboard_to_phone())
        self.phone_tree.bind("<Control-V>", lambda _e: self.paste_pc_clipboard_to_phone())
        self.phone_tree.bind("<Delete>", lambda _e: self.delete_selected_remote())
        self.phone_tree.bind("<Button-3>", self.show_phone_context_menu)

        self.phone_ctx_menu = tk.Menu(self, tearoff=0, bg="#1E293B", fg="#F8FAFC", activebackground="#059669")
        self.phone_ctx_menu.add_command(label="👁️ Open / Preview on PC", command=self.open_selected_phone_file_on_pc)
        self.phone_ctx_menu.add_command(label="📋 Copy to PC Clipboard (Ctrl+C)", command=self.copy_selected_phone_to_pc_clipboard)
        self.phone_ctx_menu.add_command(label="📥 Paste PC Clipboard Here (Ctrl+V)", command=self.paste_pc_clipboard_to_phone)
        self.phone_ctx_menu.add_command(label="⬅ Send to Open PC Folder", command=self.send_selected_phone_to_pc_pane)
        self.phone_ctx_menu.add_separator()
        self.phone_ctx_menu.add_command(label="📦 Extract Archive (.zip)", command=self.extract_selected_zip)
        self.phone_ctx_menu.add_command(label="🗜️ Compress to .zip", command=self.compress_selected_to_zip)
        self.phone_ctx_menu.add_command(label="🤖 Install APK on Phone", command=self.install_remote_apk)
        self.phone_ctx_menu.add_separator()
        self.phone_ctx_menu.add_command(label="✏️ Rename", command=self.rename_selected_remote)
        self.phone_ctx_menu.add_command(label="🗑️ Delete", command=self.delete_selected_remote)

        # PANE 3: LIVE PREVIEW
        prev_card = ctk.CTkFrame(body, corner_radius=12, fg_color=("#FFFFFF", "#111827"))
        prev_card.grid(row=0, column=2, sticky="nsew", padx=(4, 0))
        ctk.CTkLabel(prev_card, text="🖼️ Live Preview", font=ctk.CTkFont(size=13, weight="bold")).pack(pady=(10, 4))
        self.preview_box = ctk.CTkLabel(
            prev_card,
            text="Select any Photo/File\nto preview instantly",
            width=195,
            height=210,
            corner_radius=8,
            fg_color=("#E2E8F0", "#0F172A"),
            text_color="gray55",
        )
        self.preview_box.pack(padx=10, pady=6, fill="both", expand=True)
        self.preview_meta_lbl = ctk.CTkLabel(
            prev_card, text="No file selected", font=ctk.CTkFont(size=11), wraplength=185, justify="center"
        )
        self.preview_meta_lbl.pack(padx=8, pady=4)
        ctk.CTkButton(
            prev_card, text="Open / Play on PC", height=30, fg_color="#059669", command=self.open_previewed_or_selected
        ).pack(fill="x", padx=10, pady=(4, 4))
        ctk.CTkButton(
            prev_card, text="Save to PC Desktop", height=30, fg_color="#2563EB", command=self.save_selected_phone_to_desktop
        ).pack(fill="x", padx=10, pady=(2, 10))

    # =========================================================================
    # PAGE 4: TRUE SCREEN-OFF ENGINE, VIRTUAL BUTTONS & SCROLL PAD
    # =========================================================================
    def setup_controls_page(self, parent):
        parent.columnconfigure((0, 1), weight=1)
        parent.rowconfigure(0, weight=1)

        # LEFT CARD: FIXED SCREEN-OFF ENGINE (PHONE BLACK, CPU & APPS 100% AWAKE!)
        left_card = ctk.CTkFrame(parent, corner_radius=14, fg_color=("#FFFFFF", "#111827"))
        left_card.grid(row=0, column=0, sticky="nsew", padx=(0, 6))

        ctk.CTkLabel(
            left_card,
            text="🕶 True Stealth Screen-Off Engine (Fixed Backend)",
            font=ctk.CTkFont(size=14, weight="bold"),
            text_color="#10B981",
        ).pack(anchor="w", padx=14, pady=(12, 2))

        ctk.CTkLabel(
            left_card,
            text="Why normal Screen-Off froze before: Pressing Power puts Android CPU to sleep! Our new Dual-Layer Engine keeps Android CPU 100% AWAKE (Stay-On + Scrcpy Display-Off + Ultra-Dim 0 Fallback) so touch, reels, downloads & backend work smoothly while the phone looks completely OFF!",
            font=ctk.CTkFont(size=11),
            text_color="gray55",
            wraplength=450,
            justify="left",
        ).pack(anchor="w", padx=14, pady=(0, 8))

        st_grid = ctk.CTkFrame(left_card, fg_color="transparent")
        st_grid.pack(fill="x", padx=10, pady=4)
        st_grid.columnconfigure((0, 1, 2), weight=1)

        ctk.CTkButton(
            st_grid,
            text="🕶 Mirror (Screen OFF)",
            height=40,
            fg_color="#6366F1",
            hover_color="#4F46E5",
            font=ctk.CTkFont(weight="bold"),
            command=lambda: (self.sw_header_screen_off.select(), self.launch_scrcpy()),
        ).grid(row=0, column=0, sticky="ew", padx=4, pady=4)

        ctk.CTkButton(
            st_grid,
            text="🌑 Instant Blackout",
            height=40,
            fg_color="#0F172A",
            hover_color="#1E293B",
            border_width=1,
            border_color="#6366F1",
            command=self.apply_stealth_blackout_now,
        ).grid(row=0, column=1, sticky="ew", padx=4, pady=4)

        ctk.CTkButton(
            st_grid,
            text="🔆 Restore Brightness",
            height=40,
            fg_color="#10B981",
            text_color="#022C22",
            font=ctk.CTkFont(weight="bold"),
            command=self.restore_phone_display_normal,
        ).grid(row=0, column=2, sticky="ew", padx=4, pady=4)

        pin_row = ctk.CTkFrame(left_card, fg_color="transparent")
        pin_row.pack(fill="x", padx=14, pady=6)
        ctk.CTkLabel(pin_row, text="Phone Lock PIN:").pack(side="left", padx=(0, 6))
        self.pin_entry = ctk.CTkEntry(
            pin_row, placeholder_text="Saved PIN to wake & unlock sleeping phone", show="*", width=150
        )
        if self.cfg.get("lockscreen_pin"):
            self.pin_entry.insert(0, self.cfg["lockscreen_pin"])
        self.pin_entry.pack(side="left", fill="x", expand=True, padx=4)

        self.sw_auto_unlock = ctk.CTkSwitch(pin_row, text="Auto-Unlock")
        if self.cfg.get("auto_unlock_on_start", True):
            self.sw_auto_unlock.select()
        self.sw_auto_unlock.pack(side="right", padx=4)

        hw_grid = ctk.CTkFrame(left_card, fg_color="transparent")
        hw_grid.pack(fill="x", padx=10, pady=6)
        hw_grid.columnconfigure((0, 1, 2), weight=1)
        for idx, (label, keycode) in enumerate(
            [
                ("☀ Wake + Unlock", "WAKE_UNLOCK"),
                ("Home", "3"),
                ("Back", "4"),
                ("Recent Apps", "187"),
                ("Volume +", "24"),
                ("Volume -", "25"),
                ("Mute", "164"),
                ("Notifications", "83"),
                ("🔒 Sleep / Lock", "223"),
            ]
        ):
            r, c = divmod(idx, 3)
            cmd_fn = (
                self.wake_and_unlock_phone
                if keycode == "WAKE_UNLOCK"
                else (lambda k=keycode: self.send_keyevent(k))
            )
            ctk.CTkButton(hw_grid, text=label, height=35, fg_color="#1E293B", hover_color="#334155", command=cmd_fn).grid(
                row=r, column=c, sticky="ew", padx=4, pady=4
            )

        extra_row = ctk.CTkFrame(left_card, fg_color="transparent")
        extra_row.pack(fill="x", padx=10, pady=(6, 12))
        extra_row.columnconfigure((0, 1, 2), weight=1)
        ctk.CTkButton(
            extra_row, text="📸 Screenshot", height=36, fg_color="#059669", command=self.capture_screenshot_to_pc
        ).grid(row=0, column=0, sticky="ew", padx=4)
        ctk.CTkButton(
            extra_row, text="🤖 Install APK", height=36, fg_color="#2563EB", command=self.install_apk_to_phone
        ).grid(row=0, column=1, sticky="ew", padx=4)
        ctk.CTkButton(
            extra_row, text="📱 Floating Remote", height=36, fg_color="#7C3AED", command=self.open_floating_remote
        ).grid(row=0, column=2, sticky="ew", padx=4)

        # RIGHT CARD: REELS SCROLL PAD & CLIPBOARD SYNC
        right_card = ctk.CTkFrame(parent, corner_radius=14, fg_color=("#FFFFFF", "#111827"))
        right_card.grid(row=0, column=1, sticky="nsew", padx=(6, 0))

        ctk.CTkLabel(
            right_card, text="📲 Reels, TikTok & Reading Scroll Pad", font=ctk.CTkFont(size=14, weight="bold")
        ).pack(anchor="w", padx=14, pady=(12, 4))

        scroll_pad = ctk.CTkFrame(right_card, fg_color="transparent")
        scroll_pad.pack(fill="x", padx=12, pady=4)
        scroll_pad.columnconfigure((0, 1, 2), weight=1)

        ctk.CTkButton(
            scroll_pad,
            text="⬆ Scroll Up (Previous Reel / Page Up)",
            height=42,
            fg_color="#059669",
            font=ctk.CTkFont(weight="bold"),
            command=lambda: self.swipe_screen("up_page"),
        ).grid(row=0, column=0, columnspan=3, sticky="ew", padx=4, pady=4)

        ctk.CTkButton(scroll_pad, text="⬅ Swipe Left", height=38, command=lambda: self.swipe_screen("left")).grid(
            row=1, column=0, sticky="ew", padx=4, pady=4
        )
        ctk.CTkButton(scroll_pad, text="⏯ Tap Center", height=38, fg_color="#334155", command=self.tap_center_screen).grid(
            row=1, column=1, sticky="ew", padx=4, pady=4
        )
        ctk.CTkButton(scroll_pad, text="Swipe Right ➡", height=38, command=lambda: self.swipe_screen("right")).grid(
            row=1, column=2, sticky="ew", padx=4, pady=4
        )

        ctk.CTkButton(
            scroll_pad,
            text="⬇ Scroll Down (Next Reel / Read Further)",
            height=42,
            fg_color="#059669",
            font=ctk.CTkFont(weight="bold"),
            command=lambda: self.swipe_screen("down_page"),
        ).grid(row=2, column=0, columnspan=3, sticky="ew", padx=4, pady=4)

        auto_row = ctk.CTkFrame(right_card, fg_color="transparent")
        auto_row.pack(fill="x", padx=14, pady=6)
        ctk.CTkLabel(auto_row, text="Hands-Free Auto-Scroll:").pack(side="left", padx=(0, 8))
        self.autoscroll_var = ctk.StringVar(value="Off")
        ctk.CTkOptionMenu(
            auto_row,
            variable=self.autoscroll_var,
            values=["Off", "Every 4s", "Every 8s", "Every 15s"],
            width=130,
            command=self.toggle_auto_scroll,
        ).pack(side="left")

        ctk.CTkLabel(
            right_card, text="💬 Send Text & Clipboard (PC ⇄ Phone)", font=ctk.CTkFont(size=14, weight="bold")
        ).pack(anchor="w", padx=14, pady=(12, 4))

        self.inject_entry = ctk.CTkEntry(right_card, placeholder_text="Type message, URL or text...")
        self.inject_entry.pack(fill="x", padx=14, pady=4)
        self.inject_entry.bind("<Return>", lambda _e: self.inject_text(press_enter=True))

        clip_btns = ctk.CTkFrame(right_card, fg_color="transparent")
        clip_btns.pack(fill="x", padx=10, pady=6)
        clip_btns.columnconfigure((0, 1, 2), weight=1)
        ctk.CTkButton(
            clip_btns, text="Type on Phone", height=34, fg_color="#10B981", text_color="#022C22", command=lambda: self.inject_text(False)
        ).grid(row=0, column=0, sticky="ew", padx=4)
        ctk.CTkButton(
            clip_btns, text="PC Clip ➔ Phone", height=34, fg_color="#2563EB", command=self.push_pc_text_clipboard_to_phone
        ).grid(row=0, column=1, sticky="ew", padx=4)
        ctk.CTkButton(
            clip_btns, text="Phone Clip ➔ PC", height=34, fg_color="#D97706", command=self.pull_phone_clipboard_to_pc
        ).grid(row=0, column=2, sticky="ew", padx=4)

    # =========================================================================
    # PAGE 5: FUN PRANK & TEMPORARY PLAYFUL GUARD LAB (100% REVERSIBLE & SAFE!)
    # =========================================================================
    def setup_pranks_page(self, parent):
        parent.columnconfigure((0, 1), weight=1)
        parent.rowconfigure(0, weight=1)

        # LEFT CARD: DRAMATIC VIDEO / CYBER MATRIX PRANK & GLITCH FX
        left_p = ctk.CTkFrame(parent, corner_radius=14, fg_color=("#FFFFFF", "#111827"))
        left_p.grid(row=0, column=0, sticky="nsew", padx=(0, 6))

        ctk.CTkLabel(
            left_p,
            text="🎭 Fun Prank Theater (100% Harmless & Instant Reset)",
            font=ctk.CTkFont(size=15, weight="bold"),
            text_color="#F43F5E",
        ).pack(anchor="w", padx=14, pady=(12, 2))

        ctk.CTkLabel(
            left_p,
            text="Play harmless visual pranks on your own connected phone or friends! Never alters real system security — click 'STOP ALL PRANKS' anytime to restore normal phone settings in 1 second.",
            font=ctk.CTkFont(size=11),
            text_color="gray55",
            wraplength=445,
            justify="left",
        ).pack(anchor="w", padx=14, pady=(0, 10))

        ctk.CTkButton(
            left_p,
            text="💀 Launch Cyber Matrix Override Drama Screen",
            height=42,
            fg_color="#E11D48",
            hover_color="#BE123C",
            font=ctk.CTkFont(weight="bold"),
            command=self.launch_cyber_drama_prank,
        ).pack(fill="x", padx=14, pady=5)

        ctk.CTkButton(
            left_p,
            text="🎬 Push & Play Custom Prank Video (.mp4) on Phone",
            height=40,
            fg_color="#7C3AED",
            hover_color="#6D28D9",
            font=ctk.CTkFont(weight="bold"),
            command=self.play_custom_prank_video_on_phone,
        ).pack(fill="x", padx=14, pady=5)

        fx_grid = ctk.CTkFrame(left_p, fg_color="transparent")
        fx_grid.pack(fill="x", padx=10, pady=6)
        fx_grid.columnconfigure((0, 1), weight=1)

        ctk.CTkButton(
            fx_grid,
            text="🐌 Slow-Motion Lag Prank (10x)",
            height=38,
            fg_color="#D97706",
            hover_color="#B45309",
            command=lambda: self.set_animation_scale_prank("10.0"),
        ).grid(row=0, column=0, sticky="ew", padx=4, pady=4)

        ctk.CTkButton(
            fx_grid,
            text="🙃 Upside-Down Screen Flip",
            height=38,
            fg_color="#2563EB",
            hover_color="#1D4ED8",
            command=self.upside_down_flip_prank,
        ).grid(row=0, column=1, sticky="ew", padx=4, pady=4)

        ctk.CTkButton(
            fx_grid,
            text="👻 Show Ghost Touch Dots",
            height=38,
            fg_color="#334155",
            hover_color="#475569",
            command=self.ghost_touch_prank,
        ).grid(row=1, column=0, sticky="ew", padx=4, pady=4)

        ctk.CTkButton(
            fx_grid,
            text="📳 Funny Notification Ping",
            height=38,
            fg_color="#059669",
            hover_color="#047857",
            command=self.send_funny_prank_alert,
        ).grid(row=1, column=1, sticky="ew", padx=4, pady=4)

        # RIGHT CARD: TEMPORARY PC-CONTROLLED PRANK FREEZE / GUARD MODE
        right_p = ctk.CTkFrame(parent, corner_radius=14, fg_color=("#FFFFFF", "#111827"))
        right_p.grid(row=0, column=1, sticky="nsew", padx=(6, 0))

        ctk.CTkLabel(
            right_p,
            text="🔒 Temporary Prank Freeze / PC Unlock Guard",
            font=ctk.CTkFont(size=15, weight="bold"),
            text_color="#F59E0B",
        ).pack(anchor="w", padx=14, pady=(12, 2))

        ctk.CTkLabel(
            right_p,
            text="Keeps the phone temporarily stuck on the Prank Drama screen (or re-locks the screen if someone tries to open apps) until YOU enter your Prank Release PIN here on PC or click Release!",
            font=ctk.CTkFont(size=11),
            text_color="gray55",
            wraplength=445,
            justify="left",
        ).pack(anchor="w", padx=14, pady=(0, 10))

        p_row = ctk.CTkFrame(right_p, fg_color="transparent")
        p_row.pack(fill="x", padx=14, pady=6)
        ctk.CTkLabel(p_row, text="Prank Release Code:").pack(side="left", padx=(0, 8))
        self.prank_pin_entry = ctk.CTkEntry(p_row, placeholder_text="e.g. 1234", width=120)
        self.prank_pin_entry.insert(0, "1234")
        self.prank_pin_entry.pack(side="left", fill="x", expand=True)

        self.prank_mode_var = ctk.StringVar(value="Keep Stuck on Drama Screen")
        ctk.CTkOptionMenu(
            right_p,
            variable=self.prank_mode_var,
            values=["Keep Stuck on Drama Screen", "Keep Phone Screen Re-Locking"],
        ).pack(fill="x", padx=14, pady=6)

        self.btn_start_guard = ctk.CTkButton(
            right_p,
            text="🚨 Activate Temporary Prank Freeze Guard",
            height=42,
            fg_color="#F59E0B",
            hover_color="#D97706",
            text_color="#111827",
            font=ctk.CTkFont(weight="bold"),
            command=self.start_prank_freeze_guard,
        )
        self.btn_start_guard.pack(fill="x", padx=14, pady=8)

        ctk.CTkButton(
            right_p,
            text="✅ STOP ALL PRANKS & RESTORE NORMAL PHONE",
            height=46,
            fg_color="#10B981",
            hover_color="#059669",
            text_color="#022C22",
            font=ctk.CTkFont(size=13, weight="bold"),
            command=self.stop_all_pranks_and_restore,
        ).pack(fill="x", padx=14, pady=(8, 12))

        self.prank_status_lbl = ctk.CTkLabel(
            right_p,
            text="Status: Idle (Normal Phone Operation)",
            font=ctk.CTkFont(size=12, weight="bold"),
            text_color="#10B981",
        )
        self.prank_status_lbl.pack(pady=6)

    def push_cyber_html_to_phone(self):
        local_html = os.path.join(self.preview_cache_dir, "ad_cyber_prank.html")
        with open(local_html, "w", encoding="utf-8") as f:
            f.write(CYBER_DRAMA_HTML)
        remote_html = "/sdcard/Download/ad_cyber_prank.html"
        self.known_phone_downloads.add("ad_cyber_prank.html")
        self.run_cmd(self.adb_base() + ["push", local_html, remote_html], timeout=10)
        return remote_html

    def launch_cyber_drama_prank(self):
        if not self.get_selected_serial():
            messagebox.showwarning("No Phone", "Connect your phone first.")
            return

        def worker():
            self.set_status("Launching Cyber Matrix Override prank screen on phone...")
            self.push_cyber_html_to_phone()
            # Open in browser or HTML viewer
            self.run_cmd(
                self.adb_base()
                + [
                    "shell",
                    "am",
                    "start",
                    "-a",
                    "android.intent.action.VIEW",
                    "-d",
                    "https://pranx.com/hacker/",
                ],
                timeout=6,
            )
            self.prank_status_lbl.configure(text="Status: Cyber Matrix Drama Active!", text_color="#F43F5E")
            self.set_status("Cyber Drama launched on phone! Click 'STOP ALL PRANKS' anytime to exit.")

        threading.Thread(target=worker, daemon=True).start()

    def play_custom_prank_video_on_phone(self):
        if not self.get_selected_serial():
            messagebox.showwarning("No Phone", "Connect your phone first.")
            return
        vid_path = filedialog.askopenfilename(
            title="Select Dramatic / Funny Prank Video (.mp4) to Play on Phone",
            filetypes=[("Video Files", "*.mp4 *.mkv *.webm *.3gp"), ("All Files", "*.*")],
        )
        if not vid_path:
            return

        def worker():
            fname = re.sub(r"[^a-zA-Z0-9._-]", "_", os.path.basename(vid_path))
            remote_vid = f"/sdcard/Download/{fname}"
            self.known_phone_downloads.add(fname)
            self.set_status(f"Uploading prank video {fname} to phone...")
            ok, _ = self.run_cmd(self.adb_base() + ["push", vid_path, remote_vid], timeout=300)
            if ok:
                # Wake screen & launch video player
                self.run_cmd(self.adb_base() + ["shell", "input", "keyevent", "224"], timeout=4)
                self.run_cmd(
                    self.adb_base()
                    + [
                        "shell",
                        "am",
                        "start",
                        "-a",
                        "android.intent.action.VIEW",
                        "-d",
                        f"file://{remote_vid}",
                        "-t",
                        "video/*",
                    ],
                    timeout=6,
                )
                # Fallback via content media scan if file:// restricted
                self.run_cmd(
                    self.adb_base()
                    + [
                        "shell",
                        "am",
                        "broadcast",
                        "-a",
                        "android.intent.action.MEDIA_SCANNER_SCAN_FILE",
                        "-d",
                        f"file://{remote_vid}",
                    ],
                    timeout=5,
                )
                self.set_status(f"Playing prank video '{fname}' on phone!")
                self.prank_status_lbl.configure(text=f"Status: Playing {fname}", text_color="#A855F7")

        threading.Thread(target=worker, daemon=True).start()

    def set_animation_scale_prank(self, scale_val):
        if not self.get_selected_serial():
            return

        def worker():
            for key in ("window_animation_scale", "transition_animation_scale", "animator_duration_scale"):
                self.run_cmd(self.adb_base() + ["shell", "settings", "put", "global", key, scale_val], timeout=4)
            self.prank_status_lbl.configure(text=f"Status: Slow-Motion {scale_val}x Active!", text_color="#F59E0B")
            self.set_status("Slow-Motion Lag Prank active! Click 'STOP ALL PRANKS' to restore 1x speed.")

        threading.Thread(target=worker, daemon=True).start()

    def upside_down_flip_prank(self):
        if not self.get_selected_serial():
            return

        def worker():
            self.run_cmd(self.adb_base() + ["shell", "settings", "put", "system", "accelerometer_rotation", "0"], timeout=4)
            self.run_cmd(self.adb_base() + ["shell", "settings", "put", "system", "user_rotation", "2"], timeout=4)
            self.prank_status_lbl.configure(text="Status: Upside-Down Screen Active!", text_color="#3B82F6")
            self.set_status("Phone flipped upside-down! Click 'STOP ALL PRANKS' to restore normal rotation.")

        threading.Thread(target=worker, daemon=True).start()

    def ghost_touch_prank(self):
        if not self.get_selected_serial():
            return

        def worker():
            self.run_cmd(self.adb_base() + ["shell", "settings", "put", "system", "show_touches", "1"], timeout=4)
            self.run_cmd(self.adb_base() + ["shell", "settings", "put", "system", "pointer_location", "1"], timeout=4)
            w, h = self.get_phone_resolution()
            for _ in range(3):
                self.run_cmd(
                    self.adb_base()
                    + ["shell", "input", "swipe", str(w // 3), str(h // 3), str((w * 2) // 3), str((h * 2) // 3), "250"],
                    timeout=4,
                )
            self.prank_status_lbl.configure(text="Status: Ghost Touch Overlay Active!", text_color="#F43F5E")
            self.set_status("Ghost touch lines active! Click 'STOP ALL PRANKS' to hide overlay.")

        threading.Thread(target=worker, daemon=True).start()

    def send_funny_prank_alert(self):
        if not self.get_selected_serial():
            return
        threading.Thread(
            target=lambda: (
                self.run_cmd(
                    self.adb_base()
                    + [
                        "shell",
                        "cmd notification post -S bigtext -t '⚠ SYSTEM AI ALERT' 'ad_prank' 'AD Wireless Studio detected excess chai levels near phone! ☕😂'",
                    ],
                    timeout=5,
                ),
                self.set_status("Sent funny notification alert to phone!"),
            ),
            daemon=True,
        ).start()

    def start_prank_freeze_guard(self):
        if not self.get_selected_serial():
            messagebox.showwarning("No Phone", "Connect your phone first.")
            return
        if self.prank_guard_active:
            self.stop_all_pranks_and_restore()
            return

        self.prank_pin_code = self.prank_pin_entry.get().strip() or "1234"
        self.prank_guard_active = True
        mode = self.prank_mode_var.get()
        self.btn_start_guard.configure(text="⏹ Prank Freeze Running (Click Green Button Below to Stop)", fg_color="#EF4444")
        self.prank_status_lbl.configure(
            text=f"Status: Prank Freeze Active ({mode}) — Release PIN: {self.prank_pin_code}",
            text_color="#EF4444",
        )

        def guard_loop():
            while self.prank_guard_active and self.alive and self.get_selected_serial():
                if "Re-Locking" in mode:
                    self.run_cmd(self.adb_base() + ["shell", "input", "keyevent", "223"], timeout=4)
                else:
                    self.run_cmd(
                        self.adb_base()
                        + [
                            "shell",
                            "am",
                            "start",
                            "-a",
                            "android.intent.action.VIEW",
                            "-d",
                            "https://pranx.com/hacker/",
                        ],
                        timeout=5,
                    )
                time.sleep(2.4)

        threading.Thread(target=guard_loop, daemon=True).start()

    def stop_all_pranks_and_restore(self):
        self.prank_guard_active = False
        self.btn_start_guard.configure(text="🚨 Activate Temporary Prank Freeze Guard", fg_color="#F59E0B")
        self.prank_status_lbl.configure(text="Status: Restoring All Phone Settings to Normal...", text_color="#10B981")

        def worker():
            if self.get_selected_serial():
                for key in ("window_animation_scale", "transition_animation_scale", "animator_duration_scale"):
                    self.run_cmd(self.adb_base() + ["shell", "settings", "put", "global", key, "1.0"], timeout=4)
                self.run_cmd(self.adb_base() + ["shell", "settings", "put", "system", "user_rotation", "0"], timeout=4)
                self.run_cmd(self.adb_base() + ["shell", "settings", "put", "system", "accelerometer_rotation", "1"], timeout=4)
                self.run_cmd(self.adb_base() + ["shell", "settings", "put", "system", "show_touches", "0"], timeout=4)
                self.run_cmd(self.adb_base() + ["shell", "settings", "put", "system", "pointer_location", "0"], timeout=4)
                self.restore_phone_display_normal(blocking=True)
                self.run_cmd(self.adb_base() + ["shell", "input", "keyevent", "3"], timeout=4)
            self.after(
                0,
                lambda: (
                    self.prank_status_lbl.configure(
                        text="Status: All Pranks Stopped — Phone 100% Normal!", text_color="#10B981"
                    ),
                    self.set_status("All prank effects cleared and normal display/speed restored!"),
                ),
            )

        threading.Thread(target=worker, daemon=True).start()

    # =========================================================================
    # PAGE 6 & 7: QUALITY OPTIONS, ADB SHELL & ABOUT ASAD WATTO
    # =========================================================================
    def setup_quality_page(self, parent):
        frame = ctk.CTkScrollableFrame(parent, corner_radius=14, fg_color=("#FFFFFF", "#111827"))
        frame.pack(fill="both", expand=True)
        frame.columnconfigure((0, 1), weight=1)

        ctk.CTkLabel(
            frame, text="🎬 Scrcpy Mirroring Quality & Audio Engine", font=ctk.CTkFont(size=15, weight="bold")
        ).grid(row=0, column=0, columnspan=2, sticky="w", padx=16, pady=(14, 8))

        ctk.CTkLabel(frame, text="Quick Preset Profile:", font=ctk.CTkFont(weight="bold")).grid(
            row=1, column=0, sticky="w", padx=16, pady=7
        )
        self.profile_var = ctk.StringVar(value=self.cfg.get("profile", "Balanced (Default)"))
        ctk.CTkOptionMenu(
            frame, variable=self.profile_var, values=list(PROFILES.keys()), command=self.apply_profile_preset
        ).grid(row=1, column=1, sticky="ew", padx=16, pady=7)

        ctk.CTkLabel(frame, text="Max Video Resolution:").grid(row=2, column=0, sticky="w", padx=16, pady=7)
        self.res_var = ctk.StringVar(value=self.cfg.get("max_size", "Default (Original)"))
        ctk.CTkOptionMenu(
            frame,
            variable=self.res_var,
            values=["Default (Original)", "720", "1080", "1280", "1600", "1920", "2160", "2560"],
        ).grid(row=2, column=1, sticky="ew", padx=16, pady=7)

        ctk.CTkLabel(frame, text="Video Bitrate:").grid(row=3, column=0, sticky="w", padx=16, pady=7)
        self.bitrate_var = ctk.StringVar(value=self.cfg.get("bitrate", "8M"))
        ctk.CTkOptionMenu(
            frame, variable=self.bitrate_var, values=["2M", "4M", "8M", "12M", "16M", "24M", "32M"]
        ).grid(row=3, column=1, sticky="ew", padx=16, pady=7)

        ctk.CTkLabel(frame, text="Max Frame Rate (FPS):").grid(row=4, column=0, sticky="w", padx=16, pady=7)
        self.fps_var = ctk.StringVar(value=self.cfg.get("max_fps", "60"))
        ctk.CTkOptionMenu(frame, variable=self.fps_var, values=["24", "30", "45", "60", "90", "120"]).grid(
            row=4, column=1, sticky="ew", padx=16, pady=7
        )

        ctk.CTkLabel(frame, text="Video Codec:").grid(row=5, column=0, sticky="w", padx=16, pady=7)
        self.codec_var = ctk.StringVar(value=self.cfg.get("video_codec", "h264"))
        ctk.CTkOptionMenu(frame, variable=self.codec_var, values=["h264", "h265", "av1"]).grid(
            row=5, column=1, sticky="ew", padx=16, pady=7
        )

        ctk.CTkLabel(frame, text="Audio Capture Source:").grid(row=6, column=0, sticky="w", padx=16, pady=7)
        self.audio_src_var = ctk.StringVar(value=self.cfg.get("audio_source", "output"))
        ctk.CTkOptionMenu(frame, variable=self.audio_src_var, values=["output", "mic"]).grid(
            row=6, column=1, sticky="ew", padx=16, pady=7
        )

        self.sw_audio = ctk.CTkSwitch(frame, text="Forward Phone Audio to PC")
        if self.cfg.get("audio_enabled", True):
            self.sw_audio.select()
        self.sw_audio.grid(row=7, column=0, sticky="w", padx=16, pady=8)

        self.sw_awake = ctk.CTkSwitch(frame, text="Keep Phone CPU Awake While Connected")
        if self.cfg.get("stay_awake", True):
            self.sw_awake.select()
        self.sw_awake.grid(row=7, column=1, sticky="w", padx=16, pady=8)

        self.sw_top = ctk.CTkSwitch(frame, text="Always on Top Window")
        if self.cfg.get("always_on_top", False):
            self.sw_top.select()
        self.sw_top.grid(row=8, column=0, sticky="w", padx=16, pady=8)

        self.sw_fullscreen = ctk.CTkSwitch(frame, text="Launch in Fullscreen")
        if self.cfg.get("fullscreen", False):
            self.sw_fullscreen.select()
        self.sw_fullscreen.grid(row=8, column=1, sticky="w", padx=16, pady=8)

        self.sw_borderless = ctk.CTkSwitch(frame, text="Frameless / Borderless Window")
        if self.cfg.get("borderless", False):
            self.sw_borderless.select()
        self.sw_borderless.grid(row=9, column=0, sticky="w", padx=16, pady=8)

        self.sw_touches = ctk.CTkSwitch(frame, text="Show Finger Touches")
        if self.cfg.get("show_touches", False):
            self.sw_touches.select()
        self.sw_touches.grid(row=9, column=1, sticky="w", padx=16, pady=8)

        self.sw_readonly = ctk.CTkSwitch(frame, text="View-Only Mode")
        if self.cfg.get("read_only", False):
            self.sw_readonly.select()
        self.sw_readonly.grid(row=10, column=0, sticky="w", padx=16, pady=8)

        self.sw_record = ctk.CTkSwitch(frame, text="Auto-Record Session to MP4")
        if self.cfg.get("record_mp4", False):
            self.sw_record.select()
        self.sw_record.grid(row=10, column=1, sticky="w", padx=16, pady=8)

        ctk.CTkButton(
            frame,
            text="📂 Open Saved Recordings Folder",
            fg_color="#334155",
            command=lambda: os.startfile(self.recordings_dir) if hasattr(os, "startfile") else None,
        ).grid(row=11, column=0, columnspan=2, sticky="ew", padx=16, pady=12)

    def apply_profile_preset(self, choice):
        preset = PROFILES.get(choice)
        if not preset:
            return
        self.res_var.set(preset["max_size"])
        self.bitrate_var.set(preset["bitrate"])
        self.fps_var.set(preset["max_fps"])
        self.codec_var.set(preset["video_codec"])
        self.set_status(f"Applied preset: {choice}")

    def setup_terminal_about_page(self, parent):
        parent.columnconfigure(0, weight=6)
        parent.columnconfigure(1, weight=4)
        parent.rowconfigure(0, weight=1)

        # LEFT: ADB TERMINAL
        term_card = ctk.CTkFrame(parent, corner_radius=14, fg_color=("#FFFFFF", "#111827"))
        term_card.grid(row=0, column=0, sticky="nsew", padx=(0, 6))

        chips = ctk.CTkFrame(term_card, fg_color="transparent")
        chips.pack(fill="x", padx=10, pady=(10, 4))
        for label, cmd in [
            ("Device Info", "getprop ro.product.manufacturer && getprop ro.product.model"),
            ("Battery", "dumpsys battery"),
            ("Wi-Fi IP", "ip route"),
            ("Power State", "dumpsys power | grep mWakefulness"),
        ]:
            ctk.CTkButton(
                chips,
                text=label,
                height=26,
                width=95,
                fg_color="#334155",
                command=lambda c=cmd: self.execute_shell_preset(c),
            ).pack(side="left", padx=3)

        cmd_bar = ctk.CTkFrame(term_card, fg_color="transparent")
        cmd_bar.pack(fill="x", padx=10, pady=6)
        self.term_entry = ctk.CTkEntry(cmd_bar, placeholder_text="Enter ADB shell command...")
        self.term_entry.pack(side="left", fill="x", expand=True, padx=(0, 6))
        self.term_entry.bind("<Return>", lambda _e: self.run_terminal_cmd())
        ctk.CTkButton(cmd_bar, text="Run", width=80, fg_color="#10B981", text_color="#022C22", command=self.run_terminal_cmd).pack(
            side="right"
        )

        self.term_output = ctk.CTkTextbox(
            term_card, font=ctk.CTkFont(family="Consolas", size=12), corner_radius=10
        )
        self.term_output.pack(fill="both", expand=True, padx=10, pady=(2, 10))

        # RIGHT: UI LAYOUT / ACCENT CUSTOMIZER & AUTHOR BRANDING CARD
        about_card = ctk.CTkFrame(parent, corner_radius=14, fg_color=("#FFFFFF", "#111827"))
        about_card.grid(row=0, column=1, sticky="nsew", padx=(6, 0))

        ctk.CTkLabel(
            about_card, text="🎨 Studio UI & Layout Settings", font=ctk.CTkFont(size=14, weight="bold")
        ).pack(anchor="w", padx=14, pady=(12, 6))

        t_row = ctk.CTkFrame(about_card, fg_color="transparent")
        t_row.pack(fill="x", padx=14, pady=4)
        ctk.CTkLabel(t_row, text="Appearance:").pack(side="left")
        self.theme_var = ctk.StringVar(value=self.cfg.get("theme", "Dark"))
        ctk.CTkOptionMenu(
            t_row, variable=self.theme_var, values=["Dark", "Light", "System"], width=140, command=self.change_theme
        ).pack(side="right")

        a_row = ctk.CTkFrame(about_card, fg_color="transparent")
        a_row.pack(fill="x", padx=14, pady=4)
        ctk.CTkLabel(a_row, text="Studio Accent:").pack(side="left")
        self.accent_var = ctk.StringVar(value=self.cfg.get("accent_preset", "Cyber Emerald"))
        ctk.CTkOptionMenu(
            a_row,
            variable=self.accent_var,
            values=list(ACCENT_COLORS.keys()),
            width=140,
            command=self.change_accent_preset,
        ).pack(side="right")

        ctk.CTkButton(
            about_card,
            text="Select Custom scrcpy Folder (Optional)",
            fg_color="#334155",
            command=self.select_engine_folder,
        ).pack(fill="x", padx=14, pady=10)

        # Author Profile Card (AD Wireless Studio by Asad Watto)
        dev_box = ctk.CTkFrame(about_card, corner_radius=12, fg_color=("#E2E8F0", "#0F172A"))
        dev_box.pack(fill="both", expand=True, padx=14, pady=(4, 14))

        ctk.CTkLabel(
            dev_box,
            text="⚡ AD Wireless Studio v3.0",
            font=ctk.CTkFont(size=16, weight="bold"),
            text_color="#10B981",
        ).pack(pady=(14, 2))
        ctk.CTkLabel(
            dev_box,
            text="Designed & Published by Asad Watto",
            font=ctk.CTkFont(size=12, weight="bold"),
        ).pack(pady=2)
        ctk.CTkLabel(
            dev_box,
            text=f"Contact: {AUTHOR_EMAIL}",
            font=ctk.CTkFont(size=11),
            text_color="gray55",
        ).pack(pady=(2, 10))

        import webbrowser
        ctk.CTkButton(
            dev_box,
            text="🌐 GitHub (@asadwatto)",
            height=32,
            fg_color="#1E293B",
            hover_color="#334155",
            command=lambda: webbrowser.open(AUTHOR_GITHUB),
        ).pack(fill="x", padx=16, pady=4)
        ctk.CTkButton(
            dev_box,
            text="✈ Telegram (@rubymods)",
            height=32,
            fg_color="#0284C7",
            hover_color="#0369A1",
            command=lambda: webbrowser.open(AUTHOR_TELEGRAM),
        ).pack(fill="x", padx=16, pady=4)

    # =========================================================================
    # CORE METHODS: THEME, TRUE SCREEN-OFF ENGINE, ADB & ZARCHIVER ACTIONS
    # =========================================================================
    def change_theme(self, mode):
        ctk.set_appearance_mode(mode)
        self.cfg["theme"] = mode
        self.save_config()

    def change_accent_preset(self, preset_name):
        self.cfg["accent_preset"] = preset_name
        self.save_config()
        self.configure_treeview_style()
        self.switch_page("terminal")
        self.set_status(f"Applied '{preset_name}' layout accent! Restart app anytime for full header refresh.")

    def select_engine_folder(self):
        folder = filedialog.askdirectory(title="Select folder containing scrcpy.exe and adb.exe")
        if folder and os.path.isfile(os.path.join(folder, "scrcpy.exe")):
            self.engine_dir = folder
            self.adb_path = os.path.join(folder, "adb.exe")
            self.scrcpy_path = os.path.join(folder, "scrcpy.exe")
            self.cfg["custom_engine_dir"] = folder
            self.save_config()
            self.refresh_devices()

    def startup_sequence(self):
        self.refresh_pc_files()
        last_ip = self.cfg.get("last_wireless_ip", "").strip()
        if last_ip and self.cfg.get("auto_reconnect_startup", True) and os.path.isfile(self.adb_path):
            def _auto_conn():
                self.set_status(f"Auto-reconnecting to last saved phone ({last_ip})...")
                self.run_cmd([self.adb_path, "connect", last_ip], timeout=6)
                self.refresh_devices()
            threading.Thread(target=_auto_conn, daemon=True).start()
        else:
            self.refresh_devices()

    def wireless_keepalive_tick(self):
        """Prevents Android OS & Wi-Fi chip from sleeping when physical screen looks OFF."""
        if not self.alive:
            return
        serial = self.get_selected_serial()
        if serial and self.sw_keepalive.get():
            def _ping():
                if ":" in serial:
                    self.run_cmd([self.adb_path, "-s", serial, "shell", "echo", "ad_awake"], timeout=5)
                if self.sw_header_screen_off.get():
                    # Keep Android power manager awake without turning on backlight unnecessarily
                    self.run_cmd([self.adb_path, "-s", serial, "shell", "svc", "power", "stayon", "true"], timeout=5)
            threading.Thread(target=_ping, daemon=True).start()
        self.after(18000, self.wireless_keepalive_tick)

    def get_selected_serial(self):
        val = self.device_var.get()
        if not val or val.startswith("No Device"):
            return None
        return val.split(" ")[0].strip()

    def adb_base(self):
        serial = self.get_selected_serial()
        return [self.adb_path, "-s", serial] if serial else [self.adb_path]

    def log_device_box(self, msg):
        if not self.alive:
            return
        self.after(
            0,
            lambda: (
                self.device_status_box.insert("end", msg + "\n"),
                self.device_status_box.see("end"),
            ),
        )

    def record_recent_ip(self, addr, model_name=""):
        addr = addr.strip()
        if not addr:
            return
        now_str = datetime.datetime.now().strftime("%d %b %H:%M")
        items = [x for x in self.cfg.get("recent_wireless", []) if isinstance(x, dict)]
        existing_name = ""
        filtered = []
        for item in items:
            if item.get("addr") == addr:
                existing_name = item.get("name", "")
            else:
                filtered.append(item)
        final_name = model_name or existing_name or "Android Phone"
        filtered.insert(0, {"addr": addr, "name": final_name, "time": now_str})
        self.cfg["recent_wireless"] = filtered[:15]
        self.cfg["last_wireless_ip"] = addr
        self.save_config()
        self.after(0, self.render_recent_ips)

    def render_recent_ips(self):
        for w in self.recent_list_frame.winfo_children():
            w.destroy()
        items = self.cfg.get("recent_wireless", [])
        if not items:
            ctk.CTkLabel(
                self.recent_list_frame,
                text="Connect once via Wi-Fi and your IP stays saved here permanently!",
                text_color="gray55",
                font=ctk.CTkFont(size=11),
            ).pack(pady=14)
            return

        for entry in items:
            addr = entry.get("addr", "")
            name = entry.get("name", "Phone")
            tm = entry.get("time", "")
            row = ctk.CTkFrame(self.recent_list_frame, corner_radius=8, fg_color=("#F1F5F9", "#1E293B"))
            row.pack(fill="x", pady=3, padx=2)
            ctk.CTkLabel(row, text=f"{name}  •  {addr}", font=ctk.CTkFont(size=12, weight="bold")).pack(
                side="left", padx=10, pady=6
            )
            if tm:
                ctk.CTkLabel(row, text=tm, font=ctk.CTkFont(size=10), text_color="gray55").pack(side="left", padx=4)
            ctk.CTkButton(
                row, text="✕", width=28, height=26, fg_color="#475569", hover_color="#EF4444",
                command=lambda a=addr: self.remove_recent_ip(a),
            ).pack(side="right", padx=(2, 6), pady=4)
            ctk.CTkButton(
                row, text="Connect", width=82, height=26, fg_color="#10B981", text_color="#022C22",
                font=ctk.CTkFont(weight="bold"), command=lambda a=addr: self.quick_reconnect(a),
            ).pack(side="right", padx=3, pady=4)

    def quick_reconnect(self, addr):
        self.connect_ip_entry.delete(0, "end")
        self.connect_ip_entry.insert(0, addr)
        self.wireless_connect(addr)

    def remove_recent_ip(self, addr):
        self.cfg["recent_wireless"] = [x for x in self.cfg.get("recent_wireless", []) if x.get("addr") != addr]
        self.save_config()
        self.render_recent_ips()

    def clear_recent_ips(self):
        self.cfg["recent_wireless"] = []
        self.save_config()
        self.render_recent_ips()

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
                    serial = parts[0]
                    model = ""
                    for p in parts[2:]:
                        if p.startswith("model:"):
                            model = p.split(":", 1)[1]
                    label = f"{serial} ({model})" if model else serial
                    devices.append(label)
                    if ":" in serial:
                        self.record_recent_ip(serial, model)

            def update_ui():
                cur = self.device_var.get()
                if devices:
                    self.device_menu.configure(values=devices)
                    if cur not in devices:
                        self.device_var.set(devices[0])
                    self.set_status(f"Connected: {devices[0]} — All Backend Systems Active!")
                    self.list_remote_files()
                else:
                    self.device_menu.configure(values=["No Device Connected"])
                    self.device_var.set("No Device Connected")
                    self.set_status("No phone connected — click a Saved IP, Scan Wi-Fi, or plug USB.")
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
        self.connect_ip_entry.delete(0, "end")
        self.connect_ip_entry.insert(0, addr)
        self.record_recent_ip(addr)

        def worker():
            self.set_status(f"Connecting to {addr}...")
            _, out = self.run_cmd([self.adb_path, "connect", addr], timeout=10)
            self.log_device_box(out)
            self.refresh_devices()

        threading.Thread(target=worker, daemon=True).start()

    def auto_switch_usb_to_wifi(self):
        serial = self.get_selected_serial()
        if not serial:
            messagebox.showinfo("Connect USB Once", "Plug in your phone via USB cable once to configure permanent Wi-Fi mode!")
            return

        def worker():
            self.set_status("Configuring phone Wi-Fi port 5555...")
            _, route_out = self.run_cmd(self.adb_base() + ["shell", "ip", "route"])
            ip_match = re.search(r"src\s+(\d+\.\d+\.\d+\.\d+)", route_out)
            _, tcp_out = self.run_cmd(self.adb_base() + ["tcpip", "5555"])
            self.log_device_box(tcp_out)
            time.sleep(1.0)
            if ip_match:
                phone_ip = f"{ip_match.group(1)}:5555"
                self.after(0, lambda: (self.connect_ip_entry.delete(0, "end"), self.connect_ip_entry.insert(0, phone_ip)))
                _, conn_out = self.run_cmd([self.adb_path, "connect", phone_ip], timeout=8)
                self.record_recent_ip(phone_ip)
                self.log_device_box(f"Wi-Fi Connected & Saved: {conn_out}")
                self.set_status(f"Wi-Fi active ({phone_ip})! Unplug the USB cable now.")
                self.refresh_devices()
            else:
                self.set_status("TCP/IP 5555 enabled! Click 'Scan Home Wi-Fi' to connect.")

        threading.Thread(target=worker, daemon=True).start()

    def disconnect_all(self):
        threading.Thread(
            target=lambda: (self.log_device_box(self.run_cmd([self.adb_path, "disconnect"])[1]), self.refresh_devices()),
            daemon=True,
        ).start()

    def wireless_pair(self):
        addr = self.pair_ip_entry.get().strip()
        code = self.pair_code_entry.get().strip()
        if not addr or not code:
            messagebox.showwarning("Missing Info", "Enter both Pairing IP:Port and 6-digit code.")
            return
        threading.Thread(
            target=lambda: (
                self.set_status(f"Pairing with {addr}..."),
                self.log_device_box(self.run_cmd([self.adb_path, "pair", addr, code])[1]),
                self.set_status("Paired! Click 'Scan Home Wi-Fi' to connect."),
            ),
            daemon=True,
        ).start()

    def get_local_lan_ip(self):
        try:
            s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            s.settimeout(1.0)
            s.connect(("8.8.8.8", 80))
            ip = s.getsockname()[0]
            s.close()
            return ip
        except Exception:
            try:
                return socket.gethostbyname(socket.gethostname())
            except Exception:
                return ""

    def scan_home_wifi_devices(self):
        self.btn_scan_wifi.configure(state="disabled", text="Scanning...")
        for w in self.wifi_scan_frame.winfo_children():
            w.destroy()
        ctk.CTkLabel(self.wifi_scan_frame, text="Scanning your home Wi-Fi router...", text_color="#10B981").pack(pady=20)

        def worker():
            local_ip = self.get_local_lan_ip()
            if not local_ip or "." not in local_ip or local_ip.startswith("127."):
                self.after(0, lambda: self.finish_wifi_scan([], "Could not detect PC Wi-Fi IP."))
                return
            prefix = ".".join(local_ip.split(".")[:3]) + "."
            found_map = {}

            if os.path.isfile(self.adb_path):
                ok_m, mdns_out = self.run_cmd([self.adb_path, "mdns", "services"], timeout=4)
                if ok_m and mdns_out:
                    for line in mdns_out.splitlines():
                        m = re.search(r"(\d+\.\d+\.\d+\.\d+):(\d+)", line)
                        if m:
                            dip, dport = m.group(1), int(m.group(2))
                            is_pair = "pairing" in line.lower()
                            found_map[dip] = {
                                "ip": dip,
                                "port": dport,
                                "badge": f"Android Pairing :{dport}" if is_pair else f"Wireless ADB :{dport}",
                                "mac": "mDNS Android",
                                "is_pair": is_pair,
                                "priority": 0,
                            }

            def probe_host(host_ip):
                if host_ip == local_ip:
                    return None
                s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
                s.settimeout(0.22)
                rc = s.connect_ex((host_ip, 5555))
                s.close()
                if rc == 0:
                    return (host_ip, 5555, "ADB Ready (:5555)", 1)
                for p in (62078, 80, 443):
                    s2 = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
                    s2.settimeout(0.11)
                    rc2 = s2.connect_ex((host_ip, p))
                    s2.close()
                    if rc2 in (0, 10061):
                        return (host_ip, 5555, "Online on Wi-Fi", 2)
                return None

            all_ips = [f"{prefix}{i}" for i in range(1, 255)]
            with ThreadPoolExecutor(max_workers=64) as pool:
                for fut in as_completed([pool.submit(probe_host, hip) for hip in all_ips]):
                    res = fut.result()
                    if res:
                        hip, prt, bdg, prio = res
                        if hip not in found_map or prio < found_map[hip]["priority"]:
                            found_map[hip] = {"ip": hip, "port": prt, "badge": bdg, "mac": "", "is_pair": False, "priority": prio}

            ok_arp, arp_out = self.run_cmd(["arp", "-a"], timeout=5)
            if ok_arp and arp_out:
                for line in arp_out.splitlines():
                    m = re.search(r"(\d+\.\d+\.\d+\.\d+)\s+([0-9a-fA-F\-:]{17})\s+(\w+)", line)
                    if m:
                        aip, mac, kind = m.group(1), m.group(2), m.group(3).lower()
                        if not aip.startswith(prefix) or aip == local_ip or aip.endswith(".255") or kind == "static":
                            continue
                        if mac.lower() in ("ff-ff-ff-ff-ff-ff", "00-00-00-00-00-00"):
                            continue
                        if aip in found_map:
                            if not found_map[aip]["mac"]:
                                found_map[aip]["mac"] = mac
                        else:
                            found_map[aip] = {"ip": aip, "port": 5555, "badge": "Active on Wi-Fi", "mac": mac, "is_pair": False, "priority": 3}

            results = sorted(found_map.values(), key=lambda d: (d["priority"], [int(x) for x in d["ip"].split(".")]))
            self.after(0, lambda: self.finish_wifi_scan(results, f"Found {len(results)} active devices on Wi-Fi."))

        threading.Thread(target=worker, daemon=True).start()

    def finish_wifi_scan(self, devices, status_msg):
        self.btn_scan_wifi.configure(state="normal", text="🔍 Scan Home Wi-Fi")
        self.set_status(status_msg)
        for w in self.wifi_scan_frame.winfo_children():
            w.destroy()
        if not devices:
            ctk.CTkLabel(self.wifi_scan_frame, text="No devices found — verify PC & Phone share the same Wi-Fi.", text_color="gray55").pack(pady=18)
            return

        for dev in devices:
            ip, port, badge, mac = dev["ip"], dev["port"], dev["badge"], dev["mac"]
            is_adb = dev["priority"] in (0, 1)
            row = ctk.CTkFrame(
                self.wifi_scan_frame, corner_radius=8, fg_color=("#ECFDF5" if is_adb else "#F1F5F9", "#064E3B" if is_adb else "#1E293B")
            )
            row.pack(fill="x", pady=3, padx=2)
            ctk.CTkLabel(
                row, text=f"{ip}:{port}  [{badge}]" + (f"  • {mac}" if mac else ""), font=ctk.CTkFont(size=12, weight="bold" if is_adb else "normal")
            ).pack(side="left", padx=10, pady=7)
            if dev.get("is_pair"):
                ctk.CTkButton(
                    row, text="Use Pair IP", width=95, height=26, fg_color="#6366F1",
                    command=lambda a=f"{ip}:{port}": (self.pair_ip_entry.delete(0, "end"), self.pair_ip_entry.insert(0, a)),
                ).pack(side="right", padx=6, pady=5)
            else:
                ctk.CTkButton(
                    row, text="Connect / Ping", width=125, height=26, fg_color="#10B981" if is_adb else "#2563EB",
                    text_color="#022C22" if is_adb else "#FFFFFF",
                    command=lambda i=ip, p=port: self.connect_and_ping_wifi_device(i, p),
                ).pack(side="right", padx=6, pady=5)

    def connect_and_ping_wifi_device(self, ip, port):
        target = f"{ip}:{port}"
        self.connect_ip_entry.delete(0, "end")
        self.connect_ip_entry.insert(0, target)

        def worker():
            self.set_status(f"Connecting & sending Allow notification to {target}...")
            _, out = self.run_cmd([self.adb_path, "connect", target], timeout=8)
            self.log_device_box(out)
            low = out.lower()
            if "connected to" in low or "already connected" in low:
                self.record_recent_ip(target)
                self.run_cmd(
                    [self.adb_path, "-s", target, "shell", "cmd notification post -t 'AD Wireless Studio' 'ad_conn' 'Connected to Laptop!'"],
                    timeout=5,
                )
                self.refresh_devices()
            elif "unauthorized" in low:
                self.record_recent_ip(target)
                self.set_status(f"Allow prompt triggered on {ip}! Tap 'Allow' on phone screen.")
                self.refresh_devices()
            else:
                self.set_status(f"{ip} is online, but ADB port {port} is closed — connect USB once & click '1-Click USB ➔ Wi-Fi'.")

        threading.Thread(target=worker, daemon=True).start()

    # =========================================================================
    # FIXED TRUE SCREEN-OFF ENGINE: CPU 100% AWAKE + BLACKOUT DISPLAY!
    # =========================================================================
    def get_phone_resolution(self):
        _, out = self.run_cmd(self.adb_base() + ["shell", "wm", "size"], timeout=4)
        m = re.search(r"(\d+)x(\d+)", out)
        return (int(m.group(1)), int(m.group(2))) if m else (1080, 2400)

    def wake_and_unlock_phone(self, blocking=False):
        if not self.get_selected_serial():
            return

        def _do_wake():
            self.set_status("Waking Android CPU & unlocking lockscreen...")
            # Keep CPU & WindowManager awake even on battery/AC/USB/Wireless!
            self.run_cmd(self.adb_base() + ["shell", "svc", "power", "stayon", "true"], timeout=4)
            self.run_cmd(self.adb_base() + ["shell", "input", "keyevent", "224"], timeout=4)
            time.sleep(0.4)
            self.run_cmd(self.adb_base() + ["shell", "wm", "dismiss-keyguard"], timeout=4)
            _, win_out = self.run_cmd(self.adb_base() + ["shell", "dumpsys", "window", "policy"], timeout=4)
            w, h = self.get_phone_resolution()
            cx = w // 2
            self.run_cmd(
                self.adb_base() + ["shell", "input", "swipe", str(cx), str(int(h * 0.78)), str(cx), str(int(h * 0.22)), "220"],
                timeout=4,
            )
            pin = self.pin_entry.get().strip()
            if pin and ("Keyguard" in win_out or "showing=true" in win_out.lower() or self.sw_auto_unlock.get()):
                time.sleep(0.35)
                safe_pin = pin.replace(" ", "%s")
                self.run_cmd(self.adb_base() + ["shell", "input", "text", safe_pin], timeout=4)
                self.run_cmd(self.adb_base() + ["shell", "input", "keyevent", "66"], timeout=4)
            self.set_status("Phone OS is 100% AWAKE & unlocked for full backend control!")

        if blocking:
            _do_wake()
        else:
            threading.Thread(target=_do_wake, daemon=True).start()

    def apply_stealth_blackout_now(self, blocking=False):
        """
        True Stealth Blackout WITHOUT putting Android CPU to sleep!
        1. Forces Android `svc power stayon true` so apps, touches, Wi-Fi & downloads NEVER freeze.
        2. Saves current brightness & sets backlight to 0 (ultra-dark stealth fallback for standalone ADB buttons).
        (When Scrcpy Mirror is launched, `--turn-screen-off --stay-awake` also shuts off OLED/LCD panel hardware!)
        """
        if not self.get_selected_serial():
            return

        def _blackout():
            if self.saved_orig_brightness is None:
                _, b_out = self.run_cmd(self.adb_base() + ["shell", "settings", "get", "system", "screen_brightness"], timeout=4)
                _, m_out = self.run_cmd(self.adb_base() + ["shell", "settings", "get", "system", "screen_brightness_mode"], timeout=4)
                if b_out.strip().isdigit():
                    self.saved_orig_brightness = b_out.strip()
                else:
                    self.saved_orig_brightness = "120"
                self.saved_orig_mode = m_out.strip() if m_out.strip() in ("0", "1") else "1"

            # Ensure OS is awake first (never in KEYCODE_SLEEP!)
            self.wake_and_unlock_phone(blocking=True)
            self.run_cmd(self.adb_base() + ["shell", "svc", "power", "stayon", "true"], timeout=4)
            self.run_cmd(self.adb_base() + ["shell", "settings", "put", "system", "screen_brightness_mode", "0"], timeout=4)
            self.run_cmd(self.adb_base() + ["shell", "settings", "put", "system", "screen_brightness", "0"], timeout=4)
            self.set_status("Stealth Blackout Active — Phone looks dark, Backend & Touch 100% WORKING!")

        if blocking:
            _blackout()
        else:
            threading.Thread(target=_blackout, daemon=True).start()

    def restore_phone_display_normal(self, blocking=False):
        if not self.get_selected_serial():
            return

        def _restore():
            br = self.saved_orig_brightness or "130"
            md = self.saved_orig_mode or "1"
            self.run_cmd(self.adb_base() + ["shell", "input", "keyevent", "224"], timeout=4)
            self.run_cmd(self.adb_base() + ["shell", "settings", "put", "system", "screen_brightness", br], timeout=4)
            self.run_cmd(self.adb_base() + ["shell", "settings", "put", "system", "screen_brightness_mode", md], timeout=4)
            self.run_cmd(self.adb_base() + ["shell", "svc", "power", "stayon", "false"], timeout=4)
            self.saved_orig_brightness = None
            self.set_status("Phone normal screen brightness restored!")

        if blocking:
            _restore()
        else:
            threading.Thread(target=_restore, daemon=True).start()

    def launch_scrcpy(self):
        self.save_config()
        if not os.path.isfile(self.scrcpy_path):
            messagebox.showerror("Engine Missing", "Built-in scrcpy.exe was not found.")
            return
        serial = self.get_selected_serial()
        if not serial:
            messagebox.showwarning("No Device Connected", "Connect an Android phone via Wi-Fi or USB first.")
            return

        def _launch_worker():
            # CRITICAL FIX: Always wake Android OS & unlock BEFORE turning physical panel off!
            # Otherwise Scrcpy mirrors a dead sleeping framebuffer where touches/backend don't respond.
            self.set_status("Preparing active Android session (waking CPU & unlocking)...")
            self.wake_and_unlock_phone(blocking=True)

            if self.sw_header_screen_off.get():
                # Also dim backlight to 0 as a rock-solid fallback for Xiaomi/Vivo/Samsung panels
                if self.saved_orig_brightness is None:
                    _, b_out = self.run_cmd([self.adb_path, "-s", serial, "shell", "settings", "get", "system", "screen_brightness"], timeout=4)
                    self.saved_orig_brightness = b_out.strip() if b_out.strip().isdigit() else "125"
                self.run_cmd([self.adb_path, "-s", serial, "shell", "settings", "put", "system", "screen_brightness_mode", "0"], timeout=4)
                self.run_cmd([self.adb_path, "-s", serial, "shell", "settings", "put", "system", "screen_brightness", "0"], timeout=4)

            cmd = [
                self.scrcpy_path,
                "-s",
                serial,
                f"--window-title={APP_NAME} — {serial}",
            ]
            if self.res_var.get() != "Default (Original)":
                cmd += ["-m", self.res_var.get()]
            cmd += ["-b", self.bitrate_var.get()]
            cmd += [f"--max-fps={self.fps_var.get()}"]
            cmd += [f"--video-codec={self.codec_var.get()}"]

            if not self.sw_audio.get():
                cmd.append("--no-audio")
            elif self.audio_src_var.get() == "mic":
                cmd.append("--audio-source=mic")

            if self.sw_awake.get() or self.sw_header_screen_off.get():
                cmd.append("--stay-awake")
            if self.sw_header_screen_off.get():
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
                rec_name = f"AD_Mirror_{datetime.datetime.now().strftime('%Y%m%d_%H%M%S')}.mp4"
                rec_path = os.path.join(self.recordings_dir, rec_name)
                cmd.append(f"--record={rec_path}")
                self.set_status(f"Mirroring + Recording to {rec_path}")
            else:
                lbl = " [Stealth Screen-OFF Active — Backend 100% Running!]" if self.sw_header_screen_off.get() else ""
                self.set_status(f"Mirroring active on {serial}{lbl}")

            env = os.environ.copy()
            env["ADB"] = self.adb_path
            try:
                proc = subprocess.Popen(
                    cmd,
                    cwd=self.engine_dir,
                    env=env,
                    stdin=subprocess.DEVNULL,
                    creationflags=NO_WINDOW,
                )
                # Wait in background thread and auto-restore brightness when user closes Scrcpy window!
                proc.wait()
                if self.sw_header_screen_off.get() and self.alive:
                    self.restore_phone_display_normal(blocking=True)
            except Exception as exc:
                self.after(0, lambda: messagebox.showerror("Launch Error", str(exc)))

        threading.Thread(target=_launch_worker, daemon=True).start()

    # =========================================================================
    # SCROLL, INPUT, SCREENSHOT & ZARCHIVER OPERATIONS
    # =========================================================================
    def send_keyevent(self, keycode):
        if not self.get_selected_serial():
            return
        threading.Thread(
            target=lambda: self.run_cmd(self.adb_base() + ["shell", "input", "keyevent", keycode]),
            daemon=True,
        ).start()

    def swipe_screen(self, direction):
        if not self.get_selected_serial():
            return

        def worker():
            # Ensure CPU isn't dozing so background swipes always work even with screen blacked out!
            if self.sw_header_screen_off.get():
                self.run_cmd(self.adb_base() + ["shell", "svc", "power", "stayon", "true"], timeout=3)
            w, h = self.get_phone_resolution()
            cx, cy = w // 2, h // 2
            if direction == "down_page":
                coords = (cx, int(h * 0.76), cx, int(h * 0.24), "210")
            elif direction == "up_page":
                coords = (cx, int(h * 0.25), cx, int(h * 0.77), "210")
            elif direction == "left":
                coords = (int(w * 0.82), cy, int(w * 0.18), cy, "190")
            else:
                coords = (int(w * 0.18), cy, int(w * 0.82), cy, "190")
            self.run_cmd(self.adb_base() + ["shell", "input", "swipe"] + [str(v) for v in coords], timeout=4)

        threading.Thread(target=worker, daemon=True).start()

    def tap_center_screen(self):
        if not self.get_selected_serial():
            return
        threading.Thread(
            target=lambda: (
                w_h := self.get_phone_resolution(),
                self.run_cmd(self.adb_base() + ["shell", "input", "tap", str(w_h[0] // 2), str(w_h[1] // 2)], timeout=4),
            ),
            daemon=True,
        ).start()

    def toggle_auto_scroll(self, val):
        if self.auto_scroll_job:
            self.after_cancel(self.auto_scroll_job)
            self.auto_scroll_job = None
        if val == "Off":
            self.set_status("Auto-Scroll Off.")
            return
        sec = int(re.search(r"(\d+)", val).group(1))
        self.set_status(f"Hands-Free Auto-Scroll active ({val}).")

        def _loop():
            if self.autoscroll_var.get() == val and self.alive:
                self.swipe_screen("down_page")
                self.auto_scroll_job = self.after(sec * 1000, _loop)

        self.auto_scroll_job = self.after(sec * 1000, _loop)

    def inject_text(self, press_enter=False):
        txt = self.inject_entry.get()
        if not txt or not self.get_selected_serial():
            return
        safe_txt = txt.replace(" ", "%s")

        def worker():
            self.run_cmd(self.adb_base() + ["shell", "input", "text", safe_txt])
            if press_enter:
                self.run_cmd(self.adb_base() + ["shell", "input", "keyevent", "66"])
            self.set_status("Text sent to phone!")

        threading.Thread(target=worker, daemon=True).start()

    def push_pc_text_clipboard_to_phone(self):
        if not self.get_selected_serial():
            return
        try:
            clip_txt = self.clipboard_get()
        except Exception:
            clip_txt = self.inject_entry.get()
        if not clip_txt:
            return

        def worker():
            quoted = shlex.quote(clip_txt)
            self.run_cmd(self.adb_base() + ["shell", f"cmd clipboard set-text {quoted}"], timeout=5)
            ok_p, _ = self.run_cmd(self.adb_base() + ["shell", "input", "keyevent", "279"], timeout=4)
            if not ok_p:
                self.run_cmd(self.adb_base() + ["shell", "input", "text", clip_txt.replace(" ", "%s")], timeout=6)
            self.set_status("PC clipboard pasted onto phone!")

        threading.Thread(target=worker, daemon=True).start()

    def pull_phone_clipboard_to_pc(self):
        if not self.get_selected_serial():
            return

        def worker():
            _, out = self.run_cmd(self.adb_base() + ["shell", "cmd", "clipboard", "get-primary-clip"], timeout=5)
            cleaned = out.strip()
            if cleaned and "not found" not in cleaned.lower() and "exception" not in cleaned.lower():
                self.after(
                    0,
                    lambda: (
                        self.clipboard_clear(),
                        self.clipboard_append(cleaned),
                        self.inject_entry.delete(0, "end"),
                        self.inject_entry.insert(0, cleaned),
                        self.set_status("Copied phone clipboard text to PC!"),
                    ),
                )
            else:
                self.set_status("Tip: Pressing Ctrl+C inside the Mirror window copies phone text directly to PC!")

        threading.Thread(target=worker, daemon=True).start()

    def capture_screenshot_to_pc(self):
        if not self.get_selected_serial():
            return
        pics_dir = os.path.join(os.path.expanduser("~"), "Pictures", "ADScreenshots")
        os.makedirs(pics_dir, exist_ok=True)
        out_file = os.path.join(pics_dir, f"Shot_{datetime.datetime.now().strftime('%Y%m%d_%H%M%S')}.png")

        def worker():
            self.set_status("Capturing phone screenshot...")
            remote_tmp = "/sdcard/__ad_shot_tmp.png"
            ok1, _ = self.run_cmd(self.adb_base() + ["shell", "screencap", "-p", remote_tmp])
            ok2, _ = self.run_cmd(self.adb_base() + ["pull", remote_tmp, out_file])
            self.run_cmd(self.adb_base() + ["shell", "rm", "-f", remote_tmp])
            if ok1 and ok2 and os.path.isfile(out_file):
                self.set_status(f"Screenshot saved: {out_file}")
                self.after(0, lambda: self.show_local_file_preview(out_file, os.path.basename(out_file)))

        threading.Thread(target=worker, daemon=True).start()

    def install_apk_to_phone(self):
        if not self.get_selected_serial():
            return
        apk_path = filedialog.askopenfilename(title="Select APK", filetypes=[("Android APK", "*.apk"), ("All", "*.*")])
        if not apk_path:
            return
        threading.Thread(
            target=lambda: (
                self.set_status(f"Installing {os.path.basename(apk_path)}..."),
                res := self.run_cmd(self.adb_base() + ["install", "-r", apk_path], timeout=180),
                self.set_status(f"APK Install: {res[1].splitlines()[-1] if res[1] else ('Success' if res[0] else 'Failed')}"),
            ),
            daemon=True,
        ).start()

    def open_floating_remote(self):
        if self.floating_remote is None or not self.floating_remote.winfo_exists():
            self.floating_remote = FloatingRemoteWindow(self)
        else:
            self.floating_remote.focus()

    # --- ZARCHIVER FILE MANAGER ---
    def jump_pc_dir(self, path):
        path = os.path.abspath(path.strip())
        if os.path.isdir(path):
            self.current_pc_dir = path
            self.pc_path_entry.delete(0, "end")
            self.pc_path_entry.insert(0, path)
            self.refresh_pc_files()

    def go_up_pc_dir(self):
        parent = os.path.dirname(self.current_pc_dir.rstrip("\\/"))
        if parent and os.path.isdir(parent):
            self.jump_pc_dir(parent)

    def refresh_pc_files(self):
        self.pc_tree.delete(*self.pc_tree.get_children())
        self.pc_entries_cache = []
        try:
            items = []
            for entry in os.scandir(self.current_pc_dir):
                if entry.name.startswith("."):
                    continue
                is_dir = entry.is_dir()
                sz = entry.stat().st_size if not is_dir else 0
                items.append({"name": entry.name, "path": entry.path, "is_dir": is_dir, "size": sz})
            items.sort(key=lambda x: (not x["is_dir"], x["name"].lower()))
            self.pc_entries_cache = items
            for idx, it in enumerate(items):
                icon = file_icon_for(it["name"], it["is_dir"])
                sz_txt = "<DIR>" if it["is_dir"] else format_size(it["size"])
                self.pc_tree.insert("", "end", iid=str(idx), values=(f"{icon} {it['name']}", sz_txt))
        except Exception as e:
            self.set_status(f"PC folder error: {e}")

    def on_pc_double_click(self, _event):
        sel = self.pc_tree.selection()
        if not sel:
            return
        item = self.pc_entries_cache[int(sel[0])]
        if item["is_dir"]:
            self.jump_pc_dir(item["path"])
        elif hasattr(os, "startfile"):
            os.startfile(item["path"])

    def on_pc_select(self, _event):
        sel = self.pc_tree.selection()
        if sel:
            item = self.pc_entries_cache[int(sel[0])]
            if not item["is_dir"]:
                self.show_local_file_preview(item["path"], item["name"])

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
            quoted = shlex.quote(path)
            ok, out = self.run_cmd(self.adb_base() + ["shell", f"ls -la {quoted}"], timeout=15)
            entries = parse_android_ls(out) if ok else []
            if not entries:
                _, out2 = self.run_cmd(self.adb_base() + ["shell", f"ls -1pA {quoted}"], timeout=12)
                for line in out2.splitlines():
                    nm = line.strip()
                    if not nm or "No such file" in nm or "Permission denied" in nm:
                        continue
                    entries.append({"name": nm.rstrip("/"), "is_dir": nm.endswith("/"), "size": 0, "date": ""})
                entries.sort(key=lambda x: (not x["is_dir"], x["name"].lower()))
            self.remote_entries_cache = entries
            self.after(0, self.populate_phone_tree)

        threading.Thread(target=worker, daemon=True).start()

    def populate_phone_tree(self):
        self.phone_tree.delete(*self.phone_tree.get_children())
        q = self.search_var.get().strip().lower()
        for idx, it in enumerate(self.remote_entries_cache):
            if q and q not in it["name"].lower():
                continue
            icon = file_icon_for(it["name"], it["is_dir"])
            sz_txt = "<Folder>" if it["is_dir"] else format_size(it["size"])
            self.phone_tree.insert("", "end", iid=str(idx), values=(f"{icon} {it['name']}", sz_txt, it["date"]))

    def get_selected_remote_items(self):
        return [
            self.remote_entries_cache[int(iid)]
            for iid in self.phone_tree.selection()
            if int(iid) < len(self.remote_entries_cache)
        ]

    def on_phone_double_click(self, _event):
        items = self.get_selected_remote_items()
        if not items:
            return
        if items[0]["is_dir"]:
            self.jump_to_remote_path(self.current_remote_dir + items[0]["name"] + "/")
        else:
            self.open_selected_phone_file_on_pc()

    def on_phone_select(self, _event):
        items = self.get_selected_remote_items()
        if not items:
            return
        it = items[0]
        if it["is_dir"]:
            self.current_preview_local_path = None
            self.preview_box.configure(image="", text=f"📁\n{it['name']}\nFolder")
            self.preview_meta_lbl.configure(text=f"Folder: {it['name']}")
            return
        ext = os.path.splitext(it["name"])[1].lower()
        remote_full = self.current_remote_dir + it["name"]
        if ext in IMAGE_EXTS:
            safe_cache = re.sub(r"[^a-zA-Z0-9._-]", "_", f"{it['date']}_{it['size']}_{it['name']}")
            local_cache = os.path.join(self.preview_cache_dir, safe_cache)

            def _pull():
                if not os.path.isfile(local_cache):
                    self.run_cmd(self.adb_base() + ["pull", remote_full, local_cache], timeout=25)
                if os.path.isfile(local_cache):
                    self.after(0, lambda: self.show_local_file_preview(local_cache, it["name"]))

            threading.Thread(target=_pull, daemon=True).start()
        else:
            self.current_preview_local_path = None
            icon = file_icon_for(it["name"], False)
            self.preview_box.configure(image="", text=f"{icon}\n{it['name']}\n({format_size(it['size'])})")
            self.preview_meta_lbl.configure(text=f"{it['name']} • {format_size(it['size'])}")

    def show_local_file_preview(self, local_path, display_name):
        self.current_preview_local_path = local_path
        ext = os.path.splitext(local_path)[1].lower()
        sz_str = format_size(os.path.getsize(local_path)) if os.path.isfile(local_path) else ""
        if ext in IMAGE_EXTS and os.path.isfile(local_path):
            try:
                pil_img = Image.open(local_path)
                orig_w, orig_h = pil_img.size
                pil_copy = pil_img.copy()
                pil_copy.thumbnail((200, 200))
                self.preview_ctk_img = ctk.CTkImage(light_image=pil_copy, dark_image=pil_copy, size=pil_copy.size)
                self.preview_box.configure(image=self.preview_ctk_img, text="")
                self.preview_meta_lbl.configure(text=f"{display_name}\n{orig_w}×{orig_h} • {sz_str}")
                return
            except Exception:
                pass
        icon = file_icon_for(display_name, False)
        self.preview_box.configure(image="", text=f"{icon}\n{display_name}\n{sz_str}")
        self.preview_meta_lbl.configure(text=f"{display_name} • {sz_str}")

    def open_previewed_or_selected(self):
        if self.current_preview_local_path and os.path.isfile(self.current_preview_local_path):
            if hasattr(os, "startfile"):
                os.startfile(self.current_preview_local_path)
            return
        self.open_selected_phone_file_on_pc()

    def open_selected_phone_file_on_pc(self):
        items = self.get_selected_remote_items()
        if not items or items[0]["is_dir"] or not self.get_selected_serial():
            return
        it = items[0]
        local_dst = os.path.join(self.preview_cache_dir, it["name"])

        def worker():
            self.set_status(f"Opening {it['name']} on PC...")
            self.run_cmd(self.adb_base() + ["pull", self.current_remote_dir + it["name"], local_dst], timeout=180)
            if os.path.isfile(local_dst):
                self.after(0, lambda: self.show_local_file_preview(local_dst, it["name"]))
                if hasattr(os, "startfile"):
                    os.startfile(local_dst)

        threading.Thread(target=worker, daemon=True).start()

    def save_selected_phone_to_desktop(self):
        items = self.get_selected_remote_items()
        if items and self.get_selected_serial():
            desktop = os.path.join(os.path.expanduser("~"), "Desktop")
            os.makedirs(desktop, exist_ok=True)
            self.pull_remote_items_to_folder(items, desktop)

    def go_up_folder(self):
        parts = self.current_remote_dir.rstrip("/").split("/")
        parent = "/".join(parts[:-1]) + "/" if len(parts) > 1 else "/"
        self.jump_to_remote_path(parent)

    def show_phone_context_menu(self, event):
        row = self.phone_tree.identify_row(event.y)
        if row and row not in self.phone_tree.selection():
            self.phone_tree.selection_set(row)
        self.phone_ctx_menu.tk_popup(event.x_root, event.y_root)

    def send_selected_pc_to_phone(self):
        if not self.get_selected_serial():
            return
        sel = self.pc_tree.selection()
        if sel:
            self.push_local_paths_to_phone([self.pc_entries_cache[int(i)]["path"] for i in sel])

    def paste_pc_clipboard_to_phone(self):
        if not self.get_selected_serial():
            return
        files = get_windows_clipboard_files()
        if not files:
            picked = filedialog.askopenfilenames(title="Select PC files to paste to Phone")
            files = list(picked) if picked else []
        if files:
            self.push_local_paths_to_phone(files)

    def push_local_paths_to_phone(self, paths):
        dest = self.current_remote_dir
        if dest.rstrip("/") == "/sdcard/Download":
            for p in paths:
                self.known_phone_downloads.add(os.path.basename(p))

        def worker():
            for idx, p in enumerate(paths, 1):
                self.set_status(f"Sending to Phone ({idx}/{len(paths)}): {os.path.basename(p)}...")
                self.run_cmd(self.adb_base() + ["push", p, dest], timeout=600)
            self.set_status(f"Pasted {len(paths)} item(s) to Phone {dest}!")
            self.list_remote_files()

        threading.Thread(target=worker, daemon=True).start()

    def copy_selected_phone_to_pc_clipboard(self):
        items = self.get_selected_remote_items()
        if not items or not self.get_selected_serial():
            return

        def worker():
            pulled = []
            for idx, it in enumerate(items, 1):
                local_t = os.path.join(self.clipboard_stage_dir, it["name"])
                if os.path.exists(local_t):
                    shutil.rmtree(local_t, ignore_errors=True) if os.path.isdir(local_t) else os.remove(local_t)
                self.set_status(f"Copying to PC Clipboard ({idx}/{len(items)}): {it['name']}...")
                ok, _ = self.run_cmd(self.adb_base() + ["pull", self.current_remote_dir + it["name"], local_t], timeout=600)
                if ok and os.path.exists(local_t):
                    pulled.append(local_t)
            if pulled and set_windows_clipboard_files(pulled):
                self.set_status("Copied to Windows Clipboard! Press Ctrl+V on PC Desktop or any folder!")

        threading.Thread(target=worker, daemon=True).start()

    def send_selected_phone_to_pc_pane(self):
        items = self.get_selected_remote_items()
        if items and self.get_selected_serial():
            self.pull_remote_items_to_folder(items, self.current_pc_dir)

    def pull_remote_items_to_folder(self, items, target_pc_dir):
        def worker():
            for idx, it in enumerate(items, 1):
                self.set_status(f"Saving to PC ({idx}/{len(items)}): {it['name']}...")
                self.run_cmd(self.adb_base() + ["pull", self.current_remote_dir + it["name"], target_pc_dir], timeout=600)
            self.set_status(f"Saved {len(items)} item(s) to PC: {target_pc_dir}")
            self.after(0, self.refresh_pc_files)

        threading.Thread(target=worker, daemon=True).start()

    def create_remote_folder(self):
        if not self.get_selected_serial():
            return
        nm = simpledialog.askstring("New Folder", "Enter folder name:")
        if nm:
            target = shlex.quote(self.current_remote_dir + nm.strip("/"))
            threading.Thread(
                target=lambda: (self.run_cmd(self.adb_base() + ["shell", f"mkdir -p {target}"]), self.list_remote_files()),
                daemon=True,
            ).start()

    def rename_selected_remote(self):
        items = self.get_selected_remote_items()
        if not items or not self.get_selected_serial():
            return
        old = items[0]["name"]
        new = simpledialog.askstring("Rename", "New name:", initialvalue=old)
        if new and new != old:
            s, d = shlex.quote(self.current_remote_dir + old), shlex.quote(self.current_remote_dir + new)
            threading.Thread(
                target=lambda: (self.run_cmd(self.adb_base() + ["shell", f"mv {s} {d}"]), self.list_remote_files()),
                daemon=True,
            ).start()

    def delete_selected_remote(self):
        items = self.get_selected_remote_items()
        if not items or not self.get_selected_serial():
            return
        if messagebox.askyesno("Confirm Delete", f"Delete {len(items)} selected item(s) from phone?"):
            def worker():
                for it in items:
                    self.run_cmd(self.adb_base() + ["shell", f"rm -rf {shlex.quote(self.current_remote_dir + it['name'])}"])
                self.list_remote_files()
            threading.Thread(target=worker, daemon=True).start()

    def extract_selected_zip(self):
        items = self.get_selected_remote_items()
        if not items or not items[0]["name"].lower().endswith(".zip"):
            messagebox.showinfo("Select ZIP", "Select a .zip archive on the phone first.")
            return
        it = items[0]
        r_zip = self.current_remote_dir + it["name"]
        out_f = self.current_remote_dir + os.path.splitext(it["name"])[0] + "/"

        def worker():
            self.set_status(f"Extracting {it['name']}...")
            ok, out = self.run_cmd(
                self.adb_base() + ["shell", f"mkdir -p {shlex.quote(out_f)} && unzip -o {shlex.quote(r_zip)} -d {shlex.quote(out_f)}"],
                timeout=180,
            )
            if not ok or "not found" in out.lower():
                tmp_z = os.path.join(self.preview_cache_dir, "__tmp.zip")
                tmp_d = os.path.join(self.preview_cache_dir, "__tmp_ext")
                shutil.rmtree(tmp_d, ignore_errors=True)
                self.run_cmd(self.adb_base() + ["pull", r_zip, tmp_z], timeout=180)
                if os.path.isfile(tmp_z):
                    with zipfile.ZipFile(tmp_z, "r") as zf:
                        zf.extractall(tmp_d)
                    self.run_cmd(self.adb_base() + ["push", tmp_d, out_f], timeout=300)
                    shutil.rmtree(tmp_d, ignore_errors=True)
                    os.remove(tmp_z)
            self.set_status(f"Extracted to {out_f}")
            self.list_remote_files()

        threading.Thread(target=worker, daemon=True).start()

    def compress_selected_to_zip(self):
        items = self.get_selected_remote_items()
        if not items or not self.get_selected_serial():
            return
        z_name = simpledialog.askstring("Make ZIP", "ZIP file name:", initialvalue=f"{items[0]['name']}.zip")
        if not z_name:
            return
        if not z_name.lower().endswith(".zip"):
            z_name += ".zip"

        def worker():
            self.set_status(f"Creating {z_name}...")
            stage = os.path.join(self.preview_cache_dir, "__zstage")
            shutil.rmtree(stage, ignore_errors=True)
            os.makedirs(stage, exist_ok=True)
            loc_z = os.path.join(self.preview_cache_dir, z_name)
            for it in items:
                self.run_cmd(self.adb_base() + ["pull", self.current_remote_dir + it["name"], os.path.join(stage, it["name"])], timeout=300)
            with zipfile.ZipFile(loc_z, "w", zipfile.ZIP_DEFLATED) as zf:
                for r, _, fs in os.walk(stage):
                    for fn in fs:
                        ap = os.path.join(r, fn)
                        zf.write(ap, os.path.relpath(ap, stage))
            self.run_cmd(self.adb_base() + ["push", loc_z, self.current_remote_dir + z_name], timeout=300)
            shutil.rmtree(stage, ignore_errors=True)
            if os.path.isfile(loc_z):
                os.remove(loc_z)
            self.set_status(f"Created {z_name} on phone!")
            self.list_remote_files()

        threading.Thread(target=worker, daemon=True).start()

    def install_remote_apk(self):
        items = self.get_selected_remote_items()
        if items and items[0]["name"].lower().endswith(".apk"):
            r_apk = self.current_remote_dir + items[0]["name"]
            threading.Thread(
                target=lambda: (
                    self.set_status(f"Installing {items[0]['name']}..."),
                    res := self.run_cmd(self.adb_base() + ["shell", "pm", "install", "-r", shlex.quote(r_apk)], timeout=180),
                    self.set_status(f"Install: {res[1] or ('Success' if res[0] else 'Failed')}"),
                ),
                daemon=True,
            ).start()

    def execute_shell_preset(self, cmd_text):
        self.term_entry.delete(0, "end")
        self.term_entry.insert(0, cmd_text)
        self.run_terminal_cmd()

    def run_terminal_cmd(self):
        cmd_text = self.term_entry.get().strip()
        if not cmd_text:
            return
        self.term_entry.delete(0, "end")
        threading.Thread(
            target=lambda: (
                res := self.run_cmd(self.adb_base() + ["shell", cmd_text], timeout=30),
                self.after(0, lambda: (self.term_output.insert("end", f"$ {cmd_text}\n{res[1]}\n\n"), self.term_output.see("end"))),
            ),
            daemon=True,
        ).start()


if __name__ == "__main__":
    app = ADWirelessStudioApp()
    app.mainloop()
