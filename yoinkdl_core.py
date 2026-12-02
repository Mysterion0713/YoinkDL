"""
YoinkDL Core — чистий headless Python-движок (0 імпортів tkinter, customtkinter, webview).
Містить 100% бізнес-логіки завантаження, локальної обробки FFmpeg, gallery-dl, Suno,
TikTok, покадрового прев'ю ffplay, Win32-трею, IPC-мосту та автооновлення з GitHub Releases.
"""

from __future__ import annotations

from collections import deque
import argparse
import base64
import concurrent.futures
import ctypes
import hashlib
import hmac
import html
import http.server
import io
import json
import os
import re
import secrets
import shutil
import stat
import struct
import subprocess
import sys
import tempfile
import threading
import time
import traceback
import urllib.error
import urllib.parse
import urllib.request
import webbrowser
import zipfile
from dataclasses import asdict, dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any, Callable

if sys.platform == "win32":
    from ctypes import wintypes
    import winreg



APP_NAME = "YoinkDL"
APP_VERSION = "10.1"
GITHUB_REPO = "Mysterion0713/YoinkDL"
GITHUB_REPO_URL = f"https://github.com/{GITHUB_REPO}"
GITHUB_RELEASES_URL = f"https://github.com/{GITHUB_REPO}/releases"
GITHUB_LATEST_API_URL = f"https://api.github.com/repos/{GITHUB_REPO}/releases/latest"
GALLERY_DL_API_URLS: tuple[str, ...] = (
    "https://api.github.com/repos/mikf/gallery-dl/releases/latest",
    "https://api.github.com/repos/gdl-org/builds/releases/latest",
)
GALLERY_DL_FALLBACK_URL = (
    "https://github.com/gdl-org/builds/releases/latest/download/gallery-dl_windows.exe"
)
UPDATE_PRESERVE_FILES: frozenset[str] = frozenset(
    {
        "config.json",
        "history.json",
        "yt-dlp.exe",
        "gallery-dl.exe",
        "ffmpeg.exe",
        "ffprobe.exe",
        "ffplay.exe",
        "deno.exe",
        "yoinkdl_native_host.json",
    }
)
LOCAL_VIDEO_EXTS: frozenset[str] = frozenset(
    {".mp4", ".mkv", ".mov", ".webm", ".avi", ".ts"}
)
LOCAL_AUDIO_EXTS: frozenset[str] = frozenset(
    {".mp3", ".m4a", ".wav", ".flac", ".ogg", ".opus"}
)
LOCAL_MEDIA_EXTS: frozenset[str] = LOCAL_VIDEO_EXTS | LOCAL_AUDIO_EXTS
APP_USER_MODEL_ID = "YoinkDL.App.1"
NATIVE_HOST_NAME = "com.yoinkdl.host"
FIXED_EXTENSION_ID = "jlbboiacdkdmghgmnhkkjabilhlkdnjh"
NATIVE_HOST_REGISTRY_KEYS = (
    rf"Software\Google\Chrome\NativeMessagingHosts\{NATIVE_HOST_NAME}",
    rf"Software\Microsoft\Edge\NativeMessagingHosts\{NATIVE_HOST_NAME}",
    rf"Software\Opera Software\NativeMessagingHosts\{NATIVE_HOST_NAME}",
    rf"Software\BraveSoftware\Brave-Browser\NativeMessagingHosts\{NATIVE_HOST_NAME}",
    rf"Software\Chromium\NativeMessagingHosts\{NATIVE_HOST_NAME}",
)
MAX_CONTENT_WIDTH = 1160
MIN_CLIP_DURATION_SEC = 0.5
WINGET_FFMPEG_CMD = "winget install Gyan.FFmpeg"
YTDLP_RELEASE_URL = (
    "https://github.com/yt-dlp/yt-dlp/releases/latest/download/yt-dlp.exe"
)
MAX_HISTORY_ITEMS = 15

CHROME_COOKIE_LOCK_HINT = (
    "Браузер (Chrome / Opera) відкритий і блокує базу cookies. "
    "Закрийте браузер або оберіть файл cookies.txt у «Додатково ▾»"
)

# Палітра темної теми
COLORS = {
    "bg": "#0F1117",
    "card": "#181B24",
    "card_border": "#262B38",
    "input_bg": "#11131A",
    "accent": "#6366F1",
    "accent_hover": "#4F46E5",
    "telegram": "#0EA5E9",
    "telegram_hover": "#0284C7",
    "secondary": "#252A38",
    "secondary_hover": "#32384A",
    "danger": "#DC2626",
    "danger_hover": "#B91C1C",
    "success": "#22C55E",
    "success_bg": "#12291C",
    "warning": "#F59E0B",
    "warning_bg": "#2B2010",
    "warning_border": "#784C12",
    "text": "#F8FAFC",
    "text_muted": "#94A3B8",
}

MODE_VIDEO = "🎬 Відео (MP4 · H.264)"
MODE_AUDIO = "🎵 Аудіо"
# Старі константи збережені для зворотної сумісності зі старим config.json
MODE_AUDIO_MP3 = "🎵 Аудіо (MP3 · 320 kbps)"
MODE_AUDIO_M4A = "🎵 Аудіо (Оригінал M4A)"
ALL_MODES = [MODE_VIDEO, MODE_AUDIO]

# Якість аудіо (підміняє список якості, коли обрано вкладку «🎵 Аудіо»)
AUDIO_Q_MP3_320 = "MP3 · 320 kbps"
AUDIO_Q_MP3_192 = "MP3 · 192 kbps"
AUDIO_Q_M4A = "Оригінал (M4A)"
AUDIO_QUALITY_OPTIONS = [AUDIO_Q_MP3_320, AUDIO_Q_MP3_192, AUDIO_Q_M4A]

# Шкала якості відео
QUALITY_360 = "360p"
QUALITY_480 = "480p"
QUALITY_720 = "720p"
QUALITY_1080 = "1080p"
QUALITY_BEST = "Оригінал"
QUALITY_STEPS = [QUALITY_360, QUALITY_480, QUALITY_720, QUALITY_1080, QUALITY_BEST]
QUALITY_OPTIONS = [QUALITY_BEST, QUALITY_1080, QUALITY_720, QUALITY_480, QUALITY_360]
QUALITY_HEIGHT_MAP: dict[str, int | None] = {
    QUALITY_360: 360,
    QUALITY_480: 480,
    QUALITY_720: 720,
    QUALITY_1080: 1080,
    QUALITY_BEST: None,
    "Найкраща": None,
}

CLIP_OUT_MP4 = "MP4"
CLIP_OUT_GIF = "GIF"
CLIP_OUT_10MB = "Стиснути ≤ 10 МБ"
CLIP_OUT_OPTIONS = [CLIP_OUT_MP4, CLIP_OUT_GIF, CLIP_OUT_10MB]

COOKIES_NONE = "Без cookies"
COOKIES_OPTIONS = [COOKIES_NONE, "Chrome", "Opera", "Firefox"]

TEMPLATE_TITLE = "Назва"
TEMPLATE_AUTHOR_TITLE = "Автор — Назва"
TEMPLATE_DATE_TITLE = "Дата — Назва"
TEMPLATE_OPTIONS = [TEMPLATE_TITLE, TEMPLATE_AUTHOR_TITLE, TEMPLATE_DATE_TITLE]
TEMPLATE_MAP = {
    TEMPLATE_TITLE: "%(title).180B.%(ext)s",
    TEMPLATE_AUTHOR_TITLE: "%(uploader).70B - %(title).130B.%(ext)s",
    TEMPLATE_DATE_TITLE: "%(upload_date)s - %(title).150B.%(ext)s",
}

SPEED_UNLIMITED = "Без обмежень"
SPEED_2M = "2 МБ/с"
SPEED_5M = "5 МБ/с"
SPEED_10M = "10 МБ/с"
SPEED_OPTIONS = [SPEED_UNLIMITED, SPEED_2M, SPEED_5M, SPEED_10M]
SPEED_MAP = {
    SPEED_UNLIMITED: None,
    SPEED_2M: "2M",
    SPEED_5M: "5M",
    SPEED_10M: "10M",
}

PARALLEL_OPTIONS = ["1", "2", "3"]

QUEUE_WAITING = "Очікує"
QUEUE_RUNNING = "Завантажується"
QUEUE_DONE = "Готово"
QUEUE_ERROR = "Помилка"

CREATE_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)

TEMP_FILE_REGEX = re.compile(
    r"(\.part(?:-Frag\d+)?$|\.ytdl$|\.temp\.(?:mp4|gif|mkv|webm|m4a|mp3)$|"
    r"(?:^|[._-])palette[._-]?\w*\.png$|\.f\d+\.(?:mp4|m4a|webm|mkv|mp3|opus)$|"
    r"\.(?:webp|image)$|^\.suno_(?:src|cover)|^yoinkdl_(?:prev|suno_prev)_)",
    re.IGNORECASE,
)



# Лінивий кеш для Pillow (без PIL.ImageTk — 0 залежностей від Tkinter!)
_PIL_IMAGE_CACHE: Any = None
_PIL_PROBED: bool = False


def _get_pil() -> tuple[Any, Any]:
    """Лінивий імпорт PIL.Image для headless-обробки мініатюр і кадрів."""
    global _PIL_IMAGE_CACHE, _PIL_PROBED
    if not _PIL_PROBED:
        _PIL_PROBED = True
        try:
            from PIL import Image

            _PIL_IMAGE_CACHE = Image
        except ImportError:
            _PIL_IMAGE_CACHE = None
    return _PIL_IMAGE_CACHE, None


def pil_image_to_data_uri(pil_img: Any, fmt: str = "JPEG", quality: int = 84) -> str:
    """Кодує PIL.Image у компактний data:image/jpeg;base64,... рядок для передачі у WebView."""
    if pil_img is None:
        return ""
    try:
        buf = io.BytesIO()
        img = pil_img.convert("RGB") if fmt.upper() == "JPEG" else pil_img
        if fmt.upper() == "JPEG":
            img.save(buf, format="JPEG", quality=quality, optimize=True)
            mime = "image/jpeg"
        else:
            img.save(buf, format="PNG")
            mime = "image/png"
        b64 = base64.b64encode(buf.getvalue()).decode("ascii")
        return f"data:{mime};base64,{b64}"
    except Exception:
        return ""


def get_clipboard_text() -> str:
    """Зчитує Unicode-текст із буфера обміну Windows через Win32 API (без Tkinter)."""
    if sys.platform != "win32":
        return ""
    user32 = ctypes.windll.user32
    kernel32 = ctypes.windll.kernel32
    CF_UNICODETEXT = 13

    user32.OpenClipboard.argtypes = [wintypes.HWND]
    user32.OpenClipboard.restype = wintypes.BOOL
    user32.CloseClipboard.argtypes = []
    user32.CloseClipboard.restype = wintypes.BOOL
    user32.GetClipboardData.argtypes = [wintypes.UINT]
    user32.GetClipboardData.restype = wintypes.HANDLE
    kernel32.GlobalLock.argtypes = [wintypes.HGLOBAL]
    kernel32.GlobalLock.restype = ctypes.c_void_p
    kernel32.GlobalUnlock.argtypes = [wintypes.HGLOBAL]
    kernel32.GlobalUnlock.restype = wintypes.BOOL

    for _ in range(5):
        if user32.OpenClipboard(None):
            try:
                handle = user32.GetClipboardData(CF_UNICODETEXT)
                if not handle:
                    return ""
                ptr = kernel32.GlobalLock(handle)
                if not ptr:
                    return ""
                try:
                    return str(ctypes.wstring_at(ptr) or "")
                finally:
                    kernel32.GlobalUnlock(handle)
            finally:
                user32.CloseClipboard()
        time.sleep(0.03)
    return ""


def set_clipboard_text(text: str) -> bool:
    """Записує Unicode-текст у буфер обміну Windows через Win32 API (без Tkinter)."""
    if sys.platform != "win32":
        return False
    user32 = ctypes.windll.user32
    kernel32 = ctypes.windll.kernel32
    CF_UNICODETEXT = 13
    GMEM_MOVEABLE = 0x0002

    user32.OpenClipboard.argtypes = [wintypes.HWND]
    user32.OpenClipboard.restype = wintypes.BOOL
    user32.EmptyClipboard.argtypes = []
    user32.EmptyClipboard.restype = wintypes.BOOL
    user32.SetClipboardData.argtypes = [wintypes.UINT, wintypes.HANDLE]
    user32.SetClipboardData.restype = wintypes.HANDLE
    user32.CloseClipboard.argtypes = []
    user32.CloseClipboard.restype = wintypes.BOOL
    kernel32.GlobalAlloc.argtypes = [wintypes.UINT, ctypes.c_size_t]
    kernel32.GlobalAlloc.restype = wintypes.HGLOBAL
    kernel32.GlobalLock.argtypes = [wintypes.HGLOBAL]
    kernel32.GlobalLock.restype = ctypes.c_void_p
    kernel32.GlobalUnlock.argtypes = [wintypes.HGLOBAL]
    kernel32.GlobalUnlock.restype = wintypes.BOOL

    raw = (str(text or "") + "\0").encode("utf-16-le")
    for _ in range(5):
        if user32.OpenClipboard(None):
            try:
                user32.EmptyClipboard()
                hmem = kernel32.GlobalAlloc(GMEM_MOVEABLE, len(raw))
                if not hmem:
                    return False
                ptr = kernel32.GlobalLock(hmem)
                if not ptr:
                    return False
                try:
                    ctypes.memmove(ptr, raw, len(raw))
                finally:
                    kernel32.GlobalUnlock(hmem)
                return bool(user32.SetClipboardData(CF_UNICODETEXT, hmem))
            finally:
                user32.CloseClipboard()
        time.sleep(0.03)
    return False


@dataclass
class QueueItem:
    item_id: int
    url: str
    title: str = ""
    mode: str = MODE_VIDEO
    quality: str = QUALITY_BEST
    audio_quality: str = AUDIO_Q_MP3_320
    mute_audio: bool = False
    output_dir: str = ""
    allow_overwrite: bool = False
    allow_playlist: bool = False
    clip_enabled: bool = False
    clip_start: str = ""
    clip_end: str = ""
    clip_output_mode: str = CLIP_OUT_MP4
    cookies_browser: str = COOKIES_NONE
    cookies_file: str = ""
    sponsorblock: bool = False
    gpu_accel: bool = True
    fast_cut: bool = False
    filename_template: str = TEMPLATE_TITLE
    speed_limit: str = SPEED_UNLIMITED
    clean_filenames: bool = False
    status: str = QUEUE_WAITING

    def to_ui_dict(self) -> dict[str, Any]:
        return {
            "item_id": self.item_id,
            "url": self.url,
            "title": self.title,
            "mode": self.mode,
            "quality": self.quality,
            "audio_quality": self.audio_quality,
            "mute_audio": self.mute_audio,
            "clip_enabled": self.clip_enabled,
            "clip_start": self.clip_start,
            "clip_end": self.clip_end,
            "clip_output_mode": self.clip_output_mode,
            "status": self.status,
            "badge": format_task_badge(self),
        }


def format_task_badge(item: QueueItem) -> str:
    if is_audio_mode(item.mode):
        if item.mode == MODE_AUDIO_M4A or item.audio_quality == AUDIO_Q_M4A:
            fmt = "M4A Ориг."
        elif item.audio_quality == AUDIO_Q_MP3_192:
            fmt = "MP3 192k"
        else:
            fmt = "MP3 320k"
    else:
        fmt = f"MP4 {item.quality}"
        if item.mute_audio:
            fmt += " 🔇"
    if item.clip_enabled:
        fmt += f" · {item.clip_output_mode} [{item.clip_start}-{item.clip_end}]"
    return fmt


def get_app_dir() -> Path:
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent


def resource_path(relative_path: str) -> Path:
    meipass = getattr(sys, "_MEIPASS", None)
    base_dir = Path(meipass) if meipass else Path(__file__).resolve().parent
    candidate = base_dir / relative_path
    if candidate.exists():
        return candidate
    return get_app_dir() / relative_path


def get_config_path() -> Path:
    return get_app_dir() / "config.json"


def get_history_path() -> Path:
    return get_app_dir() / "history.json"


def get_debug_log_path() -> Path:
    return get_app_dir() / "debug.log"


def get_ipc_runtime_path(app_dir: Path | None = None) -> Path:
    base = (app_dir or get_app_dir()).resolve()
    h = hashlib.sha1(os.path.normcase(str(base)).encode("utf-8")).hexdigest()[:12]
    return Path(tempfile.gettempdir()) / f"yoinkdl_ipc_{h}.json"


def is_pid_running(pid: int) -> bool:
    """Швидка перевірка існування процесу за PID у Windows через OpenProcess + GetExitCodeProcess."""
    if pid <= 0:
        return False
    if pid == os.getpid():
        return True
    if sys.platform != "win32":
        try:
            os.kill(pid, 0)
            return True
        except OSError:
            return False
    try:
        kernel32 = ctypes.windll.kernel32
        PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
        STILL_ACTIVE = 259
        ERROR_ACCESS_DENIED = 5
        handle = kernel32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, int(pid))
        if not handle:
            return int(ctypes.get_last_error() or kernel32.GetLastError()) == ERROR_ACCESS_DENIED
        try:
            exit_code = wintypes.DWORD(0)
            if kernel32.GetExitCodeProcess(handle, ctypes.byref(exit_code)):
                return int(exit_code.value) == STILL_ACTIVE
            return False
        finally:
            kernel32.CloseHandle(handle)
    except Exception:
        return False


def cleanup_orphan_temp_files() -> tuple[int, int]:
    """
    Перевіряє %TEMP% на старі «сирітські» файли yoinkdl_prev_<pid>_*, yoinkdl_suno_prev_<pid>_*,
    yoinkdl_ipc_*.json від процесів, яких уже не існує, і тихо прибирає їх.
    Повертає (кількість_видалених_файлів, звільнено_байт).
    """
    removed_count = 0
    freed_bytes = 0
    cur_pid = os.getpid()
    pid_re = re.compile(
        r"^yoinkdl_(?:prev|suno_prev|host)_(\d+)_", re.IGNORECASE
    )
    try:
        tmp_root = Path(tempfile.gettempdir())
        for fn in os.listdir(tmp_root):
            low = fn.lower()
            fp = tmp_root / fn
            if not fp.is_file():
                continue

            m = pid_re.match(fn)
            if m:
                owner_pid = int(m.group(1))
                if owner_pid != cur_pid and not is_pid_running(owner_pid):
                    try:
                        sz = fp.stat().st_size
                        fp.unlink(missing_ok=True)
                        removed_count += 1
                        freed_bytes += sz
                    except OSError:
                        pass
                continue

            if low.startswith("yoinkdl_ipc_") and low.endswith(".json"):
                try:
                    meta = json.loads(fp.read_text(encoding="utf-8"))
                    ipc_pid = int(meta.get("pid") or 0)
                    if ipc_pid != cur_pid and not is_pid_running(ipc_pid):
                        sz = fp.stat().st_size
                        fp.unlink(missing_ok=True)
                        removed_count += 1
                        freed_bytes += sz
                except Exception:
                    pass
    except OSError:
        pass
    return removed_count, freed_bytes


def get_browser_extension_dir() -> Path:
    cand_app = get_app_dir() / "browser_extension"
    if cand_app.is_dir():
        return cand_app
    cand_res = resource_path("browser_extension")
    if cand_res.is_dir():
        return cand_res
    return cand_app


def get_native_host_manifest_path() -> Path:
    return get_app_dir() / "yoinkdl_native_host.json"


def resolve_native_host_executable() -> Path:
    """Повертає абсолютний шлях до yoinkdl_host.exe (або створює .cmd-обгортку при запуску з сирців)."""
    app_dir = get_app_dir()
    direct_exe = app_dir / "yoinkdl_host.exe"
    if direct_exe.is_file():
        return direct_exe.resolve()

    dist_exe = app_dir / "dist" / "YoinkDL" / "yoinkdl_host.exe"
    if dist_exe.is_file():
        return dist_exe.resolve()

    host_py = app_dir / "yoinkdl_host.py"
    dev_cmd = app_dir / "yoinkdl_host_dev.cmd"
    py_exe = Path(sys.executable).resolve()
    cmd_body = f'@echo off\r\n"{py_exe}" "{host_py.resolve()}" %*\r\n'
    try:
        if not dev_cmd.is_file() or dev_cmd.read_text(encoding="utf-8") != cmd_body:
            dev_cmd.write_text(cmd_body, encoding="utf-8")
    except OSError:
        pass
    return dev_cmd.resolve()


def build_native_host_manifest_dict(
    host_exe_path: Path, extra_ext_id: str = ""
) -> dict[str, Any]:
    origins = [f"chrome-extension://{FIXED_EXTENSION_ID}/"]
    clean_extra = (extra_ext_id or "").strip().lower()
    if re.fullmatch(r"[a-p]{32}", clean_extra):
        extra_origin = f"chrome-extension://{clean_extra}/"
        if extra_origin not in origins:
            origins.append(extra_origin)
    return {
        "name": NATIVE_HOST_NAME,
        "description": "YoinkDL Native Messaging Host",
        "path": str(host_exe_path.resolve()),
        "type": "stdio",
        "allowed_origins": origins,
    }


def register_native_host_hkcu(extra_ext_id: str = "") -> tuple[bool, str, Path]:
    """Записує yoinkdl_native_host.json та реєструє його у HKCU для Chrome, Opera/GX, Edge, Brave."""
    manifest_path = get_native_host_manifest_path().resolve()
    if sys.platform != "win32":
        return False, "Реєстрація Native Host у реєстрі підтримується лише на Windows.", manifest_path

    try:
        host_bin = resolve_native_host_executable()
        manifest_data = build_native_host_manifest_dict(host_bin, extra_ext_id=extra_ext_id)
        manifest_path.write_text(
            json.dumps(manifest_data, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        for subkey in NATIVE_HOST_REGISTRY_KEYS:
            with winreg.CreateKey(winreg.HKEY_CURRENT_USER, subkey) as reg_k:
                winreg.SetValueEx(reg_k, "", 0, winreg.REG_SZ, str(manifest_path))
        return (
            True,
            f"Native Host підключено ({host_bin.name})",
            manifest_path,
        )
    except Exception as exc:
        return False, f"Помилка реєстрації Native Host: {exc}", manifest_path


def get_native_host_registration_status() -> tuple[bool, str]:
    """Перевіряє, чи зареєстрований com.yoinkdl.host у HKCU і чи вказує на чинний бінарник."""
    if sys.platform != "win32":
        return False, "Лише для Windows"
    try:
        with winreg.OpenKey(
            winreg.HKEY_CURRENT_USER, NATIVE_HOST_REGISTRY_KEYS[0]
        ) as reg_k:
            reg_val, _ = winreg.QueryValueEx(reg_k, "")
        m_path = Path(str(reg_val or ""))
        if not m_path.is_file():
            return False, "Маніфест Native Host не знайдено за шляхом із реєстру"
        raw = json.loads(m_path.read_text(encoding="utf-8"))
        bin_p = Path(str(raw.get("path") or ""))
        if not bin_p.is_file():
            return False, f"Не знайдено виконуваний файл хоста: {bin_p.name}"
        expected_manifest = get_native_host_manifest_path().resolve()
        if os.path.normcase(str(m_path.resolve())) != os.path.normcase(str(expected_manifest)):
            return True, f"Підключено (інша папка: {m_path.parent.name})"
        return True, f"Підключено ({bin_p.name})"
    except FileNotFoundError:
        return False, "Native Host ще не підключено"
    except Exception as exc:
        return False, f"Помилка перевірки: {exc}"


def auto_sync_native_host_if_registered(
    extra_ext_id: str = "",
    debug_log_fn: Callable[[str, str], None] | None = None,
) -> bool:
    """
    Якщо користувач раніше вже підключав плагін, але переніс портативну папку YoinkDL в інше місце —
    тихо оновлює шлях у yoinkdl_native_host.json та гілках HKCU при старті YoinkDL.
    """
    if sys.platform != "win32":
        return False
    manifest_local = get_native_host_manifest_path().resolve()
    reg_exists = False
    reg_val_str = ""
    try:
        with winreg.OpenKey(
            winreg.HKEY_CURRENT_USER, NATIVE_HOST_REGISTRY_KEYS[0]
        ) as reg_k:
            val, _ = winreg.QueryValueEx(reg_k, "")
            reg_val_str = str(val or "")
            reg_exists = bool(reg_val_str)
    except FileNotFoundError:
        reg_exists = False
    except Exception:
        reg_exists = False

    if not reg_exists and not manifest_local.is_file():
        return False

    expected_bin = resolve_native_host_executable()
    needs_update = False
    if os.path.normcase(reg_val_str) != os.path.normcase(str(manifest_local)):
        needs_update = True
    elif not manifest_local.is_file():
        needs_update = True
    else:
        try:
            cur_data = json.loads(manifest_local.read_text(encoding="utf-8"))
            cur_path = str(cur_data.get("path") or "")
            if os.path.normcase(cur_path) != os.path.normcase(str(expected_bin)):
                needs_update = True
        except Exception:
            needs_update = True

    if needs_update:
        ok, msg, _ = register_native_host_hkcu(extra_ext_id=extra_ext_id)
        if debug_log_fn is not None:
            debug_log_fn(
                "NATIVE_HOST",
                f"Автосинхронізація шляху портативної папки: ok={ok} ({msg})",
            )
        return ok
    return False


def send_ipc_to_running_instance(
    endpoint: str,
    payload: dict[str, Any] | None = None,
    ignore_pid: int = 0,
    timeout: float = 0.7,
) -> bool:
    """Перевіряє активний екземпляр YoinkDL через локальний IPC-міст (127.0.0.1) і передає йому команду."""
    ipc_file = get_ipc_runtime_path()
    if not ipc_file.is_file():
        return False
    try:
        meta = json.loads(ipc_file.read_text(encoding="utf-8"))
        pid = int(meta.get("pid") or 0)
        port = int(meta.get("port") or 0)
        token = str(meta.get("token") or "")
        if pid <= 0 or pid == os.getpid() or pid == ignore_pid or port <= 0 or not token:
            return False
        if not is_pid_running(pid):
            return False
    except Exception:
        return False

    url = f"http://127.0.0.1:{port}{endpoint}"
    headers = {"X-Yoink-Token": token}
    body: bytes | None = None
    method = "GET"
    if payload is not None:
        method = "POST"
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        headers["Content-Type"] = "application/json; charset=utf-8"

    req = urllib.request.Request(url, data=body, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return resp.status == 200
    except Exception:
        return False


def get_ytdlp_exe_path() -> Path:
    return get_app_dir() / "yt-dlp.exe"


def find_ytdlp_exe() -> Path | None:
    local_exe = get_ytdlp_exe_path()
    if local_exe.is_file():
        return local_exe
    in_path = shutil.which("yt-dlp")
    if in_path:
        return Path(in_path)
    return None


def _find_winget_tool(exe_name: str) -> str | None:
    if sys.platform != "win32":
        return None
    local_app_data = os.environ.get("LOCALAPPDATA", "")
    if not local_app_data:
        return None
    winget_link = (
        Path(local_app_data) / "Microsoft" / "WinGet" / "Links" / exe_name
    )
    if winget_link.is_file():
        return str(winget_link)
    packages_dir = Path(local_app_data) / "Microsoft" / "WinGet" / "Packages"
    if packages_dir.is_dir():
        for match in packages_dir.glob(f"Gyan.FFmpeg*/*/bin/{exe_name}"):
            if match.is_file():
                return str(match)
        for match in packages_dir.glob(f"Gyan.FFmpeg*/**/{exe_name}"):
            if match.is_file():
                return str(match)
    return None


def find_ffmpeg() -> str | None:
    local_ffmpeg = get_app_dir() / "ffmpeg.exe"
    if local_ffmpeg.is_file():
        return str(local_ffmpeg)
    in_path = shutil.which("ffmpeg")
    if in_path:
        return in_path
    return _find_winget_tool("ffmpeg.exe")


def find_ffprobe() -> str | None:
    local_ffprobe = get_app_dir() / "ffprobe.exe"
    if local_ffprobe.is_file():
        return str(local_ffprobe)
    in_path = shutil.which("ffprobe")
    if in_path:
        return in_path
    return _find_winget_tool("ffprobe.exe")


def prepend_app_dir_to_path() -> None:
    """Додає папку програми на початок PATH, щоб yt-dlp і FFmpeg бачили локальні deno.exe / ffmpeg.exe."""
    app_dir_str = str(get_app_dir())
    cur_path = os.environ.get("PATH", "")
    parts = [p for p in cur_path.split(os.pathsep) if p]
    if not parts or os.path.normcase(parts[0]) != os.path.normcase(app_dir_str):
        os.environ["PATH"] = app_dir_str + (os.pathsep + cur_path if cur_path else "")


def find_deno_exe() -> Path | None:
    local_deno = get_app_dir() / "deno.exe"
    if local_deno.is_file():
        return local_deno
    in_path = shutil.which("deno")
    if in_path:
        return Path(in_path)
    return None


def build_js_runtime_args() -> list[str]:
    """Якщо поруч є deno.exe (або в PATH), повертає прапорець --js-runtimes deno:<шлях> для yt-dlp.exe."""
    local_deno = get_app_dir() / "deno.exe"
    if local_deno.is_file():
        return ["--js-runtimes", f"deno:{local_deno}"]
    in_path = shutil.which("deno")
    if in_path:
        return ["--js-runtimes", f"deno:{in_path}"]
    return []


def find_ffplay() -> str | None:
    local_ffplay = get_app_dir() / "ffplay.exe"
    if local_ffplay.is_file():
        return str(local_ffplay)
    in_path = shutil.which("ffplay")
    if in_path:
        return in_path
    return _find_winget_tool("ffplay.exe")


def is_tiktok_url(url: str) -> bool:
    return "tiktok.com" in url.lower()


def get_gallery_dl_exe_path() -> Path:
    return get_app_dir() / "gallery-dl.exe"


def find_gallery_dl_exe() -> Path | None:
    local_exe = get_gallery_dl_exe_path()
    if local_exe.is_file():
        return local_exe
    in_path = shutil.which("gallery-dl")
    if in_path:
        return Path(in_path)
    return None


def resolve_gallery_dl_download_url(timeout: float = 10.0) -> str:
    """Шукає актуальний Windows x64 бінарник gallery-dl у GitHub Releases (mikf/gallery-dl та gdl-org/builds)."""
    headers = {
        "Accept": "application/vnd.github+json",
        "User-Agent": f"{APP_NAME}/{APP_VERSION}",
    }
    for api_url in GALLERY_DL_API_URLS:
        try:
            req = urllib.request.Request(api_url, headers=headers)
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                data = json.loads(resp.read().decode("utf-8", errors="replace"))
            assets = data.get("assets")
            if not isinstance(assets, list):
                continue
            for item in assets:
                if not isinstance(item, dict):
                    continue
                nm = str(item.get("name") or "").strip().lower()
                dl = str(item.get("browser_download_url") or "").strip()
                if not dl.startswith("https://") or not nm.endswith(".exe"):
                    continue
                if "x86" in nm and "x86_64" not in nm:
                    continue
                if nm in ("gallery-dl.exe", "gallery-dl_windows.exe") or "gallery-dl" in nm:
                    return dl
        except Exception:
            continue
    return GALLERY_DL_FALLBACK_URL


def ensure_gallery_dl_exe(
    progress_cb: Callable[[str], None] | None = None,
    cancel_check: Callable[[], bool] | None = None,
) -> Path:
    """
    Повертає шлях до gallery-dl.exe (поруч із YoinkDL.exe або в PATH).
    Якщо відсутній — автоматично завантажує останній Windows-бінарник із GitHub Releases у папку програми.
    """
    existing = find_gallery_dl_exe()
    if existing is not None:
        return existing

    target = get_gallery_dl_exe_path()
    part_path = target.with_name(f"gallery-dl.{os.getpid()}.part")
    if progress_cb is not None:
        progress_cb("Пошук gallery-dl.exe на GitHub Releases...")
    dl_url = resolve_gallery_dl_download_url(timeout=10.0)

    try:
        req = urllib.request.Request(dl_url, headers={"User-Agent": f"{APP_NAME}/{APP_VERSION}"})
        downloaded = 0
        last_ui = 0.0
        with urllib.request.urlopen(req, timeout=25) as resp:
            total = int(resp.headers.get("Content-Length") or 0)
            with part_path.open("wb") as out_f:
                while True:
                    if cancel_check is not None and cancel_check():
                        raise InterruptedError("Завантаження gallery-dl.exe скасовано.")
                    chunk = resp.read(65536)
                    if not chunk:
                        break
                    out_f.write(chunk)
                    downloaded += len(chunk)
                    now = time.monotonic()
                    if progress_cb is not None and now - last_ui >= 0.12:
                        last_ui = now
                        mb = downloaded / (1024 * 1024)
                        if total > 0:
                            pct = min(99, int((downloaded / total) * 100))
                            progress_cb(f"Завантаження gallery-dl.exe з GitHub: {pct}% ({mb:.1f} МБ)...")
                        else:
                            progress_cb(f"Завантаження gallery-dl.exe з GitHub ({mb:.1f} МБ)...")

        if not part_path.is_file() or part_path.stat().st_size < 512_000:
            raise RuntimeError("Завантажений файл gallery-dl.exe неповний або пошкоджений.")
        with part_path.open("rb") as chk_f:
            if chk_f.read(2) != b"MZ":
                raise RuntimeError("Некоректний PE-заголовок gallery-dl.exe.")

        safe_atomic_replace(part_path, target)
        return target
    except Exception:
        part_path.unlink(missing_ok=True)
        raise


def is_direct_gallery_url(url: str) -> bool:
    """
    Повертає True для явних фото-URL (tiktok.com/.../photo/, reddit.com/gallery/, imgur/a/, pixiv/artworks/),
    не перехоплюючи YouTube та TikTok /video/.
    """
    s = str(url or "").strip().lower()
    if not s.startswith(("http://", "https://")):
        return False
    if any(dom in s for dom in ("youtube.com/", "youtu.be/", "music.youtube.com/", "suno.com/", "suno.ai/")):
        return False
    if re.search(r"tiktok\.com/(?:@[^/?#\s]+/)?photo/\d+", s):
        return True
    if "reddit.com/gallery/" in s:
        return True
    if re.search(r"imgur\.com/(?:a|gallery)/[a-z0-9]+", s):
        return True
    if "pixiv.net/" in s and "/artworks/" in s:
        return True
    return False


def should_fallback_to_gallery_dl(err_text: str, url: str) -> bool:
    """Повертає True, коли yt-dlp.exe повідомив про відсутність відео у фото-пості / галереї."""
    s = str(url or "").strip().lower()
    if not s.startswith(("http://", "https://")):
        return False
    if any(dom in s for dom in ("youtube.com/", "youtu.be/", "music.youtube.com/", "suno.com/", "suno.ai/")):
        return False
    low_err = str(err_text or "").lower()
    if any(
        marker in low_err
        for marker in (
            "no video formats found",
            "there is no video",
            "there's no video",
            "no video could be found",
        )
    ):
        return True
    if "unsupported url" in low_err and "tiktok.com/" not in s:
        return True
    return False


def derive_gallery_folder_name(
    url: str,
    preferred_title: str = "",
    *,
    clean_names: bool = False,
) -> str:
    """Формує охайну назву підпапки для збереження 2+ зображень галереї."""
    raw = str(preferred_title or "").strip()
    if not raw or raw.startswith(("http://", "https://")):
        m_tt = re.search(r"tiktok\.com/@([^/?#\s]+)/(?:photo|video)/(\d+)", url, re.IGNORECASE)
        m_rd = re.search(r"reddit\.com/gallery/([A-Za-z0-9_]+)", url, re.IGNORECASE)
        if m_tt:
            author = m_tt.group(1)
            vid_id = m_tt.group(2)
            raw = f"TikTok_{author}_{vid_id}" if author != "_" else f"TikTok_photo_{vid_id}"
        elif m_rd:
            raw = f"Reddit_gallery_{m_rd.group(1)}"
        else:
            parsed = urllib.parse.urlparse(url)
            host = (parsed.netloc or "gallery").replace("www.", "").split(":")[0]
            tail = [seg for seg in (parsed.path or "").split("/") if seg]
            slug = "_".join(tail[-2:]) if tail else "images"
            raw = f"{host}_{slug}"

    if clean_names:
        safe = clean_title_string(raw)
    else:
        safe = re.sub(r'[<>:"/\\|?*]', "_", raw).strip(" .")
    return (safe[:110] if safe else "Gallery").strip(" .") or "Gallery"


def resolve_cookies_browser_arg(browser_name: str) -> str:
    """
    Повертає значення для прапорця `--cookies-from-browser`.
    Для Opera на Windows автоматично обирає найсвіжіший профіль між Opera GX Stable та Opera Stable,
    оскільки yt-dlp за замовчуванням перевіряє лише Opera Stable.
    """
    name = (browser_name or "").strip().lower()
    if name != "opera":
        return name
    appdata = os.environ.get("APPDATA", "").strip()
    if not appdata:
        return "opera"
    opera_root = Path(appdata) / "Opera Software"
    gx_dir = opera_root / "Opera GX Stable"
    std_dir = opera_root / "Opera Stable"

    def _latest_cookies_mtime(profile_dir: Path) -> float | None:
        if not profile_dir.is_dir():
            return None
        candidates = (
            profile_dir / "Default" / "Network" / "Cookies",
            profile_dir / "Network" / "Cookies",
            profile_dir / "Default" / "Cookies",
            profile_dir / "Cookies",
        )
        mtimes = [p.stat().st_mtime for p in candidates if p.is_file()]
        return max(mtimes) if mtimes else 0.0

    gx_mtime = _latest_cookies_mtime(gx_dir)
    std_mtime = _latest_cookies_mtime(std_dir)
    if gx_mtime is not None and (std_mtime is None or gx_mtime >= std_mtime):
        return f"opera:{gx_dir}"
    return "opera"


def build_cookies_args(cookies_browser: str, cookies_file: str) -> list[str]:
    """Повертає прапорці cookies: пріоритет за локальним файлом cookies.txt."""
    c_file = (cookies_file or "").strip()
    if c_file and os.path.isfile(c_file):
        return ["--cookies", c_file]
    if cookies_browser and cookies_browser != COOKIES_NONE and cookies_browser.strip().lower() != "edge":
        return ["--cookies-from-browser", resolve_cookies_browser_arg(cookies_browser)]
    return []


def build_gallery_dl_command(
    gdl_exe: Path,
    url: str,
    stage_dir: Path,
    *,
    allow_playlist: bool = False,
    cookies_browser: str = COOKIES_NONE,
    cookies_file: str = "",
) -> list[str]:
    """Формує команду gallery-dl.exe із плоским виводом -D <stage_dir>, лімітом --range 1-50 та cookies."""
    cmd = [
        str(gdl_exe),
        "--no-colors",
        "-D",
        str(stage_dir),
    ]
    if not allow_playlist:
        cmd.extend(["--range", "1-50"])
    cmd.extend(build_cookies_args(cookies_browser, cookies_file))
    cmd.append(url)
    return cmd


def organize_downloaded_gallery_files(
    stage_dir: Path,
    output_dir: Path,
    gallery_folder_name: str,
    *,
    clean_names: bool = False,
    allow_overwrite: bool = False,
) -> tuple[list[Path], Path | None]:
    """
    Переносить завантажені gallery-dl файли з тимчасової папки у output_dir:
    - 1 файл  -> прямо в output_dir;
    - 2+ файлів -> в одну чисту підпапку <output_dir>/<gallery_folder_name>/ без глибоких дерев.
    """
    candidates: list[tuple[float, str, Path]] = []
    for p in stage_dir.rglob("*"):
        if not p.is_file():
            continue
        low_n = p.name.lower()
        if low_n.endswith((".part", ".temp", ".ytdl", ".tmp")):
            continue
        try:
            st = p.stat()
        except OSError:
            continue
        if st.st_size <= 0:
            continue
        candidates.append((st.st_mtime, p.name, p))

    if not candidates:
        return [], None

    candidates.sort(key=lambda t: (t[0], t[1]))
    src_files = [t[2] for t in candidates]
    output_dir.mkdir(parents=True, exist_ok=True)

    def _safe_target_file(dest_folder: Path, orig_file: Path) -> Path:
        ext = orig_file.suffix or ".jpg"
        stem_raw = orig_file.stem
        if clean_names:
            stem = clean_title_string(stem_raw)
        else:
            stem = re.sub(r'[<>:"/\\|?*]', "_", stem_raw).strip(" .")
        stem = (stem[:135] if stem else "image").strip(" .") or "image"
        cand = dest_folder / f"{stem}{ext}"
        if allow_overwrite or not cand.exists():
            return cand
        idx = 1
        while True:
            alt = dest_folder / f"{stem}_{idx}{ext}"
            if not alt.exists():
                return alt
            idx += 1

    if len(src_files) == 1:
        dest_one = _safe_target_file(output_dir, src_files[0])
        if dest_one.exists() and allow_overwrite:
            dest_one.unlink(missing_ok=True)
        shutil.move(str(src_files[0]), str(dest_one))
        return [dest_one], None

    safe_folder = re.sub(r'[<>:"/\\|?*]', "_", gallery_folder_name).strip(" .") or "Gallery"
    gal_dir = output_dir / safe_folder
    if gal_dir.exists() and not allow_overwrite:
        try:
            has_existing = any(gal_dir.iterdir())
        except OSError:
            has_existing = False
        if has_existing:
            idx_d = 1
            while True:
                alt_dir = output_dir / f"{safe_folder}_{idx_d}"
                if not alt_dir.exists():
                    gal_dir = alt_dir
                    break
                idx_d += 1
    gal_dir.mkdir(parents=True, exist_ok=True)

    moved_list: list[Path] = []
    for idx_f, sf in enumerate(src_files, start=1):
        dest_f = _safe_target_file(gal_dir, sf)
        # Якщо всередині однієї галереї імена збіглися, додаємо індекс навіть при allow_overwrite
        if dest_f in moved_list:
            dest_f = gal_dir / f"{dest_f.stem}_{idx_f:02d}{dest_f.suffix}"
        elif dest_f.exists() and allow_overwrite:
            dest_f.unlink(missing_ok=True)
        shutil.move(str(sf), str(dest_f))
        moved_list.append(dest_f)

    return moved_list, gal_dir


def normalize_local_media_path(raw: str) -> str | None:
    """
    Нормалізує локальний шлях медіафайлу з ПК:
    знімає зовнішні {...} (tkinterdnd2), "..." / '...' («Копіювати як шлях»),
    розкодовує file:/// URI та перевіряє os.path.isfile(...) і розширення LOCAL_MEDIA_EXTS.
    """
    if not raw:
        return None
    s = str(raw).strip()
    if not s:
        return None
    lines = [ln.strip() for ln in s.splitlines() if ln.strip()]
    if not lines:
        return None
    s = lines[0]

    # Якщо перетягнуто кілька шляхів tkinterdnd2 у форматі "{C:/path 1.mp4} {C:/path 2.mp4}"
    if s.startswith("{") and "}" in s:
        m_brace = re.match(r"^\{([^}]+)\}", s)
        if m_brace:
            s = m_brace.group(1).strip()

    for _ in range(4):
        if len(s) >= 2 and (
            (s[0] == "{" and s[-1] == "}")
            or (s[0] == '"' and s[-1] == '"')
            or (s[0] == "'" and s[-1] == "'")
        ):
            s = s[1:-1].strip()
        else:
            break

    low = s.lower()
    if low.startswith(("http://", "https://")):
        return None

    if low.startswith("file://"):
        try:
            parsed_uri = urllib.parse.urlparse(s)
            uri_path = urllib.parse.unquote(parsed_uri.path or "")
            if parsed_uri.netloc and parsed_uri.netloc.lower() != "localhost":
                s = f"//{parsed_uri.netloc}{uri_path}"
            elif re.match(r"^/[A-Za-z]:", uri_path):
                s = uri_path[1:]
            else:
                s = uri_path
        except Exception:
            return None

    if not s:
        return None
    cand = os.path.normpath(os.path.expanduser(s))
    ext = os.path.splitext(cand)[1].lower()
    if ext not in LOCAL_MEDIA_EXTS:
        return None
    try:
        if not os.path.isfile(cand):
            return None
        return str(Path(cand).resolve())
    except OSError:
        return os.path.abspath(cand) if os.path.isfile(cand) else None


def is_safe_temp_preview_file(filepath: Path | str) -> bool:
    """
    ЗАПОБІЖНИК №1: дозволяє видалення ТІЛЬКИ тимчасових прев'ю-файлів YoinkDL
    всередині системної папки tempfile.gettempdir() з префіксом yoinkdl_prev_ / yoinkdl_suno_prev_.
    """
    try:
        tmp_root = Path(tempfile.gettempdir()).resolve()
        cand = Path(filepath).resolve()
    except OSError:
        return False
    if tmp_root not in cand.parents:
        return False
    return cand.name.lower().startswith(("yoinkdl_prev_", "yoinkdl_suno_prev_"))


def build_safe_local_output_path(
    src_path: Path,
    output_dir: Path,
    suffix_tag: str,
    out_ext: str,
    *,
    clean_names: bool = False,
    allow_overwrite: bool = False,
) -> Path:
    """
    ЗАПОБІЖНИК №2: формує безпечне вихідне ім'я файлу з обов'язковим суфіксом
    і ГАРАНТОВАНО ніколи не повертає шлях, що збігається з оригінальним src_path.
    """
    try:
        src_resolved_norm = os.path.normcase(str(src_path.resolve()))
    except OSError:
        src_resolved_norm = os.path.normcase(os.path.abspath(str(src_path)))

    raw_stem = src_path.stem
    if clean_names:
        base_stem = clean_title_string(raw_stem)
    else:
        base_stem = re.sub(r'[<>:"/\\|?*]', "_", raw_stem).strip(" .")
    base_stem = (base_stem[:135] if base_stem else "media").strip(" .") or "media"

    eff_suffix = suffix_tag if suffix_tag else "_converted"
    if not out_ext.startswith("."):
        out_ext = "." + out_ext

    def _collides_with_source(p: Path) -> bool:
        try:
            cand_norm = os.path.normcase(str(p.resolve()))
        except OSError:
            cand_norm = os.path.normcase(os.path.abspath(str(p)))
        return cand_norm == src_resolved_norm

    first_cand = output_dir / f"{base_stem}{eff_suffix}{out_ext}"
    if not _collides_with_source(first_cand) and (allow_overwrite or not first_cand.exists()):
        return first_cand

    idx = 1
    while True:
        cand = output_dir / f"{base_stem}{eff_suffix}_{idx}{out_ext}"
        if not _collides_with_source(cand) and (allow_overwrite or not cand.exists()):
            return cand
        idx += 1


def inspect_local_media_file(
    filepath: str,
    ffprobe_exe: str | None,
    ffmpeg_exe: str | None,
) -> tuple[dict[str, Any], Any, str | None, str | None, bool]:
    """
    Аналізує локальний медіафайл через ffprobe.exe (назва, кодек, роздільність, тривалість,
    реальний розмір у байтах, наявність відео/аудіо) та витягує мініатюру першого кадру або обкладинки.
    """
    p = Path(filepath)
    if not p.is_file():
        raise FileNotFoundError(f"Локальний файл не знайдено: {filepath}")

    file_bytes = p.stat().st_size
    ext_low = p.suffix.lower()
    ext_label = ext_low.lstrip(".").upper() or "MEDIA"

    duration_sec = 0.0
    has_video = ext_low in LOCAL_VIDEO_EXTS
    has_audio = ext_low in LOCAL_AUDIO_EXTS
    has_attached_cover = False
    v_codec = ""
    a_codec = ""
    width = 0
    height = 0

    if ffprobe_exe:
        res = subprocess.run(
            [
                ffprobe_exe,
                "-v",
                "error",
                "-show_format",
                "-show_streams",
                "-of",
                "json",
                str(p),
            ],
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            encoding="utf-8",
            errors="replace",
            creationflags=CREATE_NO_WINDOW,
            timeout=15,
        )
        if res.returncode == 0 and res.stdout.strip():
            probe_data = json.loads(res.stdout)
            fmt_obj = probe_data.get("format") or {}
            streams = probe_data.get("streams") or []

            try:
                duration_sec = max(0.0, float(fmt_obj.get("duration") or 0.0))
            except (TypeError, ValueError):
                duration_sec = 0.0

            real_v_streams: list[dict[str, Any]] = []
            a_streams: list[dict[str, Any]] = []
            for st in streams:
                if not isinstance(st, dict):
                    continue
                ctype = str(st.get("codec_type") or "").lower()
                cname = str(st.get("codec_name") or "").lower()
                disp = st.get("disposition") or {}
                attached = int(disp.get("attached_pic") or 0) == 1
                if duration_sec <= 0.0:
                    try:
                        st_dur = float(st.get("duration") or 0.0)
                        if st_dur > duration_sec:
                            duration_sec = st_dur
                    except (TypeError, ValueError):
                        pass

                if ctype == "video":
                    if attached or (ext_low in LOCAL_AUDIO_EXTS and cname in ("mjpeg", "png", "bmp", "webp")):
                        has_attached_cover = True
                    else:
                        real_v_streams.append(st)
                elif ctype == "audio":
                    a_streams.append(st)

            has_video = len(real_v_streams) > 0
            has_audio = len(a_streams) > 0
            if has_video:
                vs0 = real_v_streams[0]
                v_codec = str(vs0.get("codec_name") or "").upper()
                width = int(vs0.get("width") or 0)
                height = int(vs0.get("height") or 0)
            if has_audio:
                as0 = a_streams[0]
                a_codec = str(as0.get("codec_name") or "").upper()

    meta_parts = [f"Локальний {ext_label}"]
    if has_video:
        if v_codec:
            meta_parts.append(v_codec)
        if width > 0 and height > 0:
            meta_parts.append(f"{width}×{height}")
        if not has_audio:
            meta_parts.append("без звуку")
    elif has_audio:
        if a_codec:
            meta_parts.append(a_codec)

    pil_thumb = None
    Image, _ = _get_pil()
    if ffmpeg_exe and Image is not None and (has_video or has_attached_cover):
        seek_pos = min(1.0, max(0.0, duration_sec * 0.08)) if (has_video and duration_sec > 0.4) else 0.0
        thumb_cmd = [ffmpeg_exe, "-hide_banner", "-loglevel", "error"]
        if seek_pos > 0.02:
            thumb_cmd.extend(["-ss", f"{seek_pos:.2f}"])
        thumb_cmd.extend(
            [
                "-i",
                str(p),
                "-an",
                "-frames:v",
                "1",
                "-vf",
                "scale=224:128:force_original_aspect_ratio=decrease,pad=224:128:(ow-iw)/2:(oh-ih)/2",
                "-f",
                "image2pipe",
                "-vcodec",
                "mjpeg",
                "-",
            ]
        )
        try:
            t_res = subprocess.run(
                thumb_cmd,
                stdin=subprocess.DEVNULL,
                stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL,
                creationflags=CREATE_NO_WINDOW,
                timeout=10,
            )
            if t_res.returncode == 0 and t_res.stdout:
                pil_thumb = Image.open(io.BytesIO(t_res.stdout)).convert("RGB")
                pil_thumb.thumbnail((224, 128), Image.Resampling.LANCZOS)
        except Exception:
            pil_thumb = None

    info: dict[str, Any] = {
        "id": p.stem,
        "title": p.name,
        "uploader": " · ".join(meta_parts),
        "duration": duration_sec,
        "filesize": file_bytes,
        "webpage_url": str(p),
        "_is_local_file": True,
        "_local_path": str(p),
        "_local_has_video": has_video,
        "_local_has_audio": has_audio,
        "_local_has_cover": has_attached_cover,
        "_local_file_bytes": file_bytes,
        "_local_v_codec": v_codec.lower(),
        "_local_a_codec": a_codec.lower(),
        "_local_width": width,
        "_local_height": height,
    }
    v_url = str(p) if has_video else None
    a_url = str(p) if (has_audio or not has_video) else None
    is_combined = bool(has_video and has_audio)
    return info, pil_thumb, v_url, a_url, is_combined


SUNO_BROWSER_UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/131.0.0.0 Safari/537.36"
)


def is_suno_url(url: str) -> bool:
    """Розпізнає публічні треки Suno: suno.com/song/<uuid>, suno.ai/song/<uuid>, suno.com/s/<id>."""
    try:
        parsed = urllib.parse.urlparse((url or "").strip())
    except Exception:
        return False
    host = (parsed.netloc or "").lower().split(":")[0]
    if host not in ("suno.com", "www.suno.com", "suno.ai", "www.suno.ai", "app.suno.ai"):
        return False
    path = parsed.path or ""
    return bool(re.match(r"^/(?:song|s)/[A-Za-z0-9_-]+/?$", path))


def extract_suno_uuid(url: str) -> str | None:
    m = re.search(
        r"/song/([0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12})",
        url or "",
    )
    if m:
        return m.group(1).lower()
    m2 = re.search(
        r"([0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12})",
        url or "",
    )
    return m2.group(1).lower() if m2 else None


def _extract_html_meta(html_text: str, names: tuple[str, ...]) -> str:
    for meta_tag in re.findall(r"<meta\b[^>]*>", html_text, flags=re.IGNORECASE):
        prop_m = re.search(
            r'(?:property|name)\s*=\s*["\']([^"\']+)["\']',
            meta_tag,
            flags=re.IGNORECASE,
        )
        if not prop_m:
            continue
        prop_val = prop_m.group(1).strip().lower()
        if prop_val not in names:
            continue
        cont_m = re.search(
            r'content\s*=\s*["\']([^"\']*)["\']',
            meta_tag,
            flags=re.IGNORECASE,
        )
        if cont_m and cont_m.group(1).strip():
            return html.unescape(cont_m.group(1).strip())
    return ""


def _has_valid_media_magic(head_bytes: bytes) -> bool:
    """Перевіряє сигнатуру перших байтів (MP4/M4A ftyp, MP3 ID3/sync, WAV, OGG, FLAC), щоб відсіювати зашифровані/HTML-заглушки."""
    if not head_bytes or len(head_bytes) < 12:
        return False
    # MP4 / M4A container (ISO Base Media)
    if head_bytes[4:8] in (b"ftyp", b"moov", b"mdat", b"free", b"wide"):
        return True
    # MP3 (ID3 tag or MPEG frame sync)
    if head_bytes[:3] == b"ID3":
        return True
    if head_bytes[0] == 0xFF and (head_bytes[1] & 0xE0) == 0xE0:
        return True
    # WAV / OGG / FLAC / WebM / Matroska
    if head_bytes[:4] in (b"RIFF", b"OggS", b"fLaC", b"\x1a\x45\xdf\xa3"):
        return True
    return False


def _probe_remote_url_head(url: str, timeout: float = 5.0) -> tuple[bool, int]:
    """Перевіряє доступність і валідність прямого CDN-посилання (Range 0-1023 із Referer: https://suno.com/) і повертає (ok, content_length)."""
    if not url or not url.startswith("http"):
        return False, 0
    low = url.lower()
    if "/api/forbidden" in low or "sil-100.mp3" in low:
        return False, 0
    base_hdrs = {
        "User-Agent": SUNO_BROWSER_UA,
        "Referer": "https://suno.com/",
        "Origin": "https://suno.com",
    }
    for method, extra_hdrs in (
        ("GET", {"Range": "bytes=0-1023"}),
        ("HEAD", {}),
    ):
        try:
            req = urllib.request.Request(
                url,
                headers={**base_hdrs, **extra_hdrs},
                method=method,
            )
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                status = getattr(resp, "status", 200) or 200
                if 200 <= status < 400:
                    if method == "GET":
                        sample = resp.read(64)
                        if not _has_valid_media_magic(sample):
                            return False, 0
                    cl = resp.headers.get("Content-Length")
                    cr = resp.headers.get("Content-Range")
                    size_b = 0
                    if cr and "/" in cr:
                        try:
                            size_b = int(cr.rsplit("/", 1)[1].strip())
                        except Exception:
                            size_b = 0
                    elif cl:
                        try:
                            size_b = int(cl)
                        except Exception:
                            size_b = 0
                    return True, size_b
        except urllib.error.HTTPError as exc:
            if exc.code in (405, 416, 501) and method == "GET":
                continue
            return False, 0
        except Exception:
            if method == "GET":
                continue
            return False, 0
    return False, 0


def download_suno_url_to_file(
    src_url: str,
    dest_path: Path,
    *,
    cancel_check: Callable[[], bool] | None = None,
    progress_cb: Callable[[int, int], None] | None = None,
    timeout: float = 25.0,
) -> bool:
    """
    Надійно завантажує медіа або обкладинку Suno через Python urllib з браузерним
    User-Agent та Referer: https://suno.com/ у локальний файл (обходячи 403 у HTTP-клієнті FFmpeg).
    """
    req = urllib.request.Request(
        src_url,
        headers={
            "User-Agent": SUNO_BROWSER_UA,
            "Referer": "https://suno.com/",
            "Origin": "https://suno.com",
            "Accept": "*/*",
        },
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        total = 0
        cl = resp.headers.get("Content-Length")
        if cl:
            try:
                total = int(cl)
            except Exception:
                total = 0
        downloaded = 0
        with dest_path.open("wb") as fh:
            while True:
                if cancel_check is not None and cancel_check():
                    return False
                chunk = resp.read(65536)
                if not chunk:
                    break
                fh.write(chunk)
                downloaded += len(chunk)
                if progress_cb is not None:
                    progress_cb(downloaded, total)
    return dest_path.is_file() and dest_path.stat().st_size > 0


def probe_media_duration_ffprobe(
    media_url: str,
    ffprobe_exe: str | None = None,
    timeout: float = 12.0,
) -> float:
    """Визначає тривалість потоку/файлу в секундах через ffprobe.exe."""
    exe = ffprobe_exe or find_ffprobe()
    if not exe or not media_url:
        return 0.0
    cmd = [
        exe,
        "-v",
        "error",
    ]
    if media_url.startswith(("http://", "https://")):
        cmd.extend(["-user_agent", SUNO_BROWSER_UA])
    cmd.extend(
        [
            "-show_entries",
            "format=duration",
            "-of",
            "default=noprint_wrappers=1:nokey=1",
            media_url,
        ]
    )
    try:
        res = subprocess.run(
            cmd,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            text=True,
            encoding="utf-8",
            errors="replace",
            creationflags=CREATE_NO_WINDOW,
            timeout=timeout,
        )
        if res.returncode == 0:
            raw = (res.stdout or "").strip().splitlines()
            if raw:
                val = float(raw[0].strip())
                if val > 0:
                    return val
    except Exception:
        pass
    return 0.0


def fetch_suno_track_info(
    url: str,
    ffprobe_exe: str | None = None,
    debug_log_fn: Callable[[str, str], None] | None = None,
) -> dict[str, Any]:
    """
    Завантажує HTML-сторінку публічного треку Suno (з переходом за редиректами /s/<id> → /song/<uuid>)
    та формує стандартний словник метаданих, сумісний із прев'ю, таймлайном і завантажувачем YoinkDL.
    """
    req = urllib.request.Request(
        url,
        headers={
            "User-Agent": SUNO_BROWSER_UA,
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
            "Accept-Language": "en-US,en;q=0.9",
        },
    )
    with urllib.request.urlopen(req, timeout=15) as resp:
        final_url = resp.geturl() or url
        raw_html = resp.read().decode("utf-8", errors="replace")

    if debug_log_fn is not None:
        debug_log_fn("SUNO", f"HTML завантажено ({len(raw_html)} б), final_url={final_url}")

    og_url = _extract_html_meta(raw_html, ("og:url",))
    og_title = _extract_html_meta(raw_html, ("og:title", "twitter:title"))
    og_image = _extract_html_meta(raw_html, ("og:image", "twitter:image"))
    og_audio = _extract_html_meta(raw_html, ("og:audio", "og:audio:secure_url"))
    og_video = _extract_html_meta(raw_html, ("og:video", "og:video:secure_url"))

    if not og_title:
        m_title = re.search(r"<title[^>]*>(.*?)</title>", raw_html, flags=re.IGNORECASE | re.DOTALL)
        if m_title:
            og_title = html.unescape(re.sub(r"\s+", " ", m_title.group(1)).strip())

    # Витягуємо UUID із фінального URL, og:url або HTML
    uuid_str = (
        extract_suno_uuid(final_url)
        or extract_suno_uuid(og_url)
        or extract_suno_uuid(og_audio)
        or extract_suno_uuid(og_image)
    )
    if not uuid_str:
        m_cdn = re.search(
            r"cdn[0-9]*\.suno\.ai/(?:image_)?([0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12})",
            raw_html,
        )
        if m_cdn:
            uuid_str = m_cdn.group(1).lower()

    # Назва та автор
    title = og_title or (f"Suno Track {uuid_str[:8]}" if uuid_str else "Suno Track")
    title = re.sub(r"\s*[\|\-–—]\s*Suno\s*$", "", title, flags=re.IGNORECASE).strip()

    uploader = ""
    # Формат "Track Name by Author" у og:title
    m_by = re.match(r"^(.+?)\s+by\s+(@?[^\|]+)$", title, flags=re.IGNORECASE)
    if m_by:
        title = m_by.group(1).strip()
        uploader = m_by.group(2).strip()

    if not uploader:
        skip_names = {"v2", "v3", "v3.5", "v4", "v4.5", "v5", "v6", "v6-mini", "chirp"}
        for pat in (
            r'\\"handle\\":\\"([^"\\]{1,60})\\"',
            r'"handle"\s*:\s*"([^"]{1,60})"',
            r'\\"display_name\\":\\"([^"\\]{1,80})\\"',
            r'"display_name"\s*:\s*"([^"]{1,80})"',
        ):
            for m_u in re.finditer(pat, raw_html):
                cand_u = html.unescape(m_u.group(1).strip())
                if cand_u and cand_u.lower() not in skip_names and not re.match(r"^v\d", cand_u.lower()):
                    uploader = cand_u
                    break
            if uploader:
                break
    if not uploader:
        uploader = "Suno"

    # Збираємо всі реальні медіа-URL зі сторінки (__next_f / JSON / og:audio / og:video)
    all_page_urls = [
        u.replace("\\/", "/")
        for u in re.findall(
            r'https://[^\s"\'\\<>]+\.(?:m4a|mp3|wav|mp4)(?:\?[^\s"\'\\<>]*)?',
            raw_html,
            flags=re.IGNORECASE,
        )
    ]

    def _is_valid_suno_media_url(u: str) -> bool:
        if not u or not u.startswith("http"):
            return False
        low_u = u.lower()
        if "/api/forbidden" in low_u or "sil-100.mp3" in low_u:
            return False
        return True

    audio_candidates: list[str] = []
    video_candidates: list[str] = []

    def _add_unique(lst: list[str], u: str) -> None:
        if _is_valid_suno_media_url(u) and u not in lst:
            lst.append(u)

    # 1) Пріоритет: реальні URL зі сторінки, які містять UUID треку (наприклад cloudfront.net/.../<uuid>.m4a)
    if uuid_str:
        for u in all_page_urls:
            if uuid_str in u.lower():
                if re.search(r"\.(?:m4a|mp3|wav)(?:\?|$)", u, re.I):
                    _add_unique(audio_candidates, u)
                elif re.search(r"\.mp4(?:\?|$)", u, re.I):
                    _add_unique(video_candidates, u)

    # 2) og:audio / JSON audio_url / og:video / JSON video_url
    _add_unique(audio_candidates, og_audio)
    for m_aud in re.finditer(
        r'\\?"audio_url\\?"\s*:\s*\\?"(https://[^"\\]+)\\?"', raw_html
    ):
        _add_unique(audio_candidates, m_aud.group(1).replace("\\/", "/"))

    _add_unique(video_candidates, og_video)
    for m_vid in re.finditer(
        r'\\?"video_url\\?"\s*:\s*\\?"(https://[^"\\]+)\\?"', raw_html
    ):
        _add_unique(video_candidates, m_vid.group(1).replace("\\/", "/"))

    # 3) Fallback CDN домени (cdn1 / cdn2 / audiopipe)
    if uuid_str:
        for dom in ("cdn1.suno.ai", "cdn2.suno.ai", "audiopipe.suno.ai"):
            _add_unique(audio_candidates, f"https://{dom}/{uuid_str}.mp3")
            _add_unique(audio_candidates, f"https://{dom}/{uuid_str}.m4a")
        for dom in ("cdn1.suno.ai", "cdn2.suno.ai"):
            _add_unique(video_candidates, f"https://{dom}/{uuid_str}.mp4")

    audio_url = ""
    audio_size = 0
    for cand in audio_candidates:
        ok, sz = _probe_remote_url_head(cand, timeout=6.0)
        if debug_log_fn is not None:
            debug_log_fn("SUNO_PROBE", f"audio {'200 OK' if ok else 'FAIL'} ({sz} б): {cand}")
        if ok:
            audio_url = cand
            audio_size = sz
            break

    video_url = ""
    video_size = 0
    for cand in video_candidates:
        ok, sz = _probe_remote_url_head(cand, timeout=6.0)
        if debug_log_fn is not None:
            debug_log_fn("SUNO_PROBE", f"video {'200 OK' if ok else 'FAIL'} ({sz} б): {cand}")
        if ok:
            video_url = cand
            video_size = sz
            break

    # Якщо прямий аудіо-URL віддав 403/404, але video_url (.mp4) доступний — беремо аудіодоріжку з video_url!
    if not audio_url and video_url:
        audio_url = video_url
        audio_size = video_size
        if debug_log_fn is not None:
            debug_log_fn("SUNO_PROBE", f"audio fallback → video_url: {video_url}")

    if not audio_url and not video_url:
        raise ValueError("Не вдалося знайти доступний публічний аудіо/відео потік Suno (403/404).")

    # Обкладинка
    thumbnail = og_image
    if not thumbnail and uuid_str:
        thumbnail = f"https://cdn2.suno.ai/image_large_{uuid_str}.jpeg"

    # Тривалість: спочатку з JSON у HTML, інакше через ffprobe.exe
    duration_sec = 0.0
    for d_pat in (
        r'\\"duration\\":\s*([0-9]+(?:\.[0-9]+)?)',
        r'"duration"\s*:\s*([0-9]+(?:\.[0-9]+)?)',
    ):
        m_dur = re.search(d_pat, raw_html)
        if m_dur:
            try:
                val = float(m_dur.group(1))
                if 1.0 <= val <= 7200.0:
                    duration_sec = val
                    break
            except Exception:
                pass

    if duration_sec <= 0 and (audio_url or video_url):
        duration_sec = probe_media_duration_ffprobe(
            audio_url or video_url, ffprobe_exe=ffprobe_exe
        )

    if debug_log_fn is not None:
        debug_log_fn(
            "SUNO",
            f"Розпарсено: title={title!r}, uploader={uploader!r}, dur={duration_sec:.1f}с, "
            f"audio={audio_url or 'none'}, video={video_url or 'none'}",
        )

    suno_headers = {
        "User-Agent": SUNO_BROWSER_UA,
        "Referer": "https://suno.com/",
    }
    formats: list[dict[str, Any]] = []
    if video_url:
        formats.append(
            {
                "format_id": "suno-mp4",
                "url": video_url,
                "ext": "mp4",
                "vcodec": "h264",
                "acodec": "aac",
                "height": 720,
                "filesize": video_size or None,
                "http_headers": suno_headers,
            }
        )
    if audio_url:
        a_ext = "m4a" if ".m4a" in audio_url.lower() else ("mp4" if ".mp4" in audio_url.lower() else "mp3")
        formats.append(
            {
                "format_id": f"suno-{a_ext}",
                "url": audio_url,
                "ext": a_ext,
                "vcodec": "none",
                "acodec": "aac" if a_ext in ("m4a", "mp4") else "mp3",
                "abr": 192,
                "filesize": audio_size or None,
                "http_headers": suno_headers,
            }
        )

    return {
        "_yoink_source": "suno",
        "_suno_uuid": uuid_str or "",
        "_suno_audio_url": audio_url or "",
        "_suno_video_url": video_url or "",
        "id": uuid_str or "suno",
        "title": title,
        "uploader": uploader,
        "artist": uploader,
        "duration": duration_sec,
        "thumbnail": thumbnail,
        "webpage_url": final_url,
        "http_headers": suno_headers,
        "formats": formats,
        "filesize": video_size or audio_size or None,
    }


def is_audio_mode(mode: str) -> bool:
    return mode in (MODE_AUDIO, MODE_AUDIO_MP3, MODE_AUDIO_M4A)


def is_chrome_cookie_lock_error(text: str) -> bool:
    low = text.lower()
    return (
        "could not copy chrome cookie database" in low
        or ("could not copy" in low and "cookie database" in low)
    )


def is_preprocessing_conversion_error(text: str) -> bool:
    """Перевіряє, чи сталася помилка конвертації на етапі Preprocessing у yt-dlp."""
    return "preprocessing: conversion failed" in (text or "").lower()


def summarize_ytdlp_error_badge(
    err_text: str, return_code: int | None = None, chrome_cookie_locked: bool = False
) -> str:
    """Формує короткий інформативний код/опис помилки для правої мітки стану."""
    if chrome_cookie_locked or is_chrome_cookie_lock_error(err_text or ""):
        return "Cookies заблоковано"
    raw = (err_text or "").strip()
    low = raw.lower()
    m_http = re.search(r"http error\s+(\d{3})", low)
    if m_http:
        return f"HTTP {m_http.group(1)}"
    if is_preprocessing_conversion_error(low):
        return f"Preprocessing (код {return_code})" if return_code else "Preprocessing"
    if "account authentication is required" in low or "login required" in low or "sign in" in low:
        return "Потрібен вхід (Cookies)"
    if "private video" in low or "is private" in low:
        return "Приватне медіа"
    if "unavailable" in low or "has been removed" in low:
        return "Медіа недоступне"
    if "unsupported url" in low:
        return "Непідтримуваний URL"
    if "too many requests" in low:
        return "HTTP 429 (ліміт)"
    if "403 forbidden" in low:
        return "HTTP 403"
    if "timed out" in low or "timeout" in low:
        return "Таймаут"
    if return_code is not None and return_code != 0:
        return f"Код {return_code}"
    return "Збій виконання"


def is_log_error_message(message: str) -> bool:
    """Визначає, чи є рядок журналу повідомленням про помилку (для підсвічування згорнутого журналу)."""
    stripped = (message or "").strip()
    if not stripped:
        return False
    low = stripped.lower()
    if stripped.startswith(("✕", "ERROR:", "Помилка", "УВАГА:")):
        return True
    return (
        "error:" in low
        or "не вдалося" in low
        or "відкритий і блокує" in low
    )


def compute_centered_side_padding(
    logical_width: int,
    max_content_width: int = MAX_CONTENT_WIDTH,
    min_pad: int = 24,
) -> int:
    """Обчислює симетричний горизонтальний відступ для центрування робочої колонки на широких екранах."""
    if logical_width <= max_content_width + min_pad * 2:
        return min_pad
    return max(min_pad, (logical_width - max_content_width) // 2)


def safe_atomic_replace(
    src_tmp: Path | str,
    dst_final: Path | str,
    retries: int = 8,
    base_delay: float = 0.12,
) -> None:
    """
    Атомарно замінює цільовий файл через os.replace() із короткими повторними спробами
    на випадок тимчасового блокування файлу Windows Explorer / Defender / індексатором.
    """
    src_p = Path(src_tmp)
    dst_p = Path(dst_final)
    last_exc: Exception | None = None
    for attempt in range(retries):
        try:
            if dst_p.exists():
                try:
                    os.chmod(dst_p, stat.S_IWRITE | stat.S_IREAD)
                except OSError:
                    pass
            os.replace(src_p, dst_p)
            return
        except OSError as exc:
            last_exc = exc
            time.sleep(base_delay * (attempt + 1))
    if last_exc is not None:
        raise last_exc


def format_clip_filename_tag(clip_start: str, clip_end: str) -> str:
    """Формує безпечний для Windows таймкод-суфікс фрагмента, наприклад '_00-50p3_00-52p4' або '_00-38_00-56'."""
    s_sec = parse_timecode_to_seconds(clip_start)
    e_sec = parse_timecode_to_seconds(clip_end)

    def _fmt_tc(val: float | None, raw: str) -> str:
        if val is None or val < 0:
            cleaned = re.sub(r"[^0-9]+", "-", (raw or "00-00").strip()).strip("-")
            return cleaned or "00-00"
        tenths_total = int(round(float(val) * 10.0))
        whole = tenths_total // 10
        tenths = tenths_total % 10
        hrs = whole // 3600
        mins = (whole % 3600) // 60
        secs = whole % 60
        frac_sfx = f"p{tenths}" if tenths > 0 else ""
        if hrs > 0:
            return f"{hrs:02d}-{mins:02d}-{secs:02d}{frac_sfx}"
        return f"{mins:02d}-{secs:02d}{frac_sfx}"

    return f"_{_fmt_tc(s_sec, clip_start)}_{_fmt_tc(e_sec, clip_end)}"


def mask_sensitive_log_text(text: str) -> str:
    """Маскує заголовки Cookie / Set-Cookie та чутливі токени перед записом у debug.log."""
    if not text:
        return ""
    masked = re.sub(
        r"(?i)(cookie\s*:\s*)([^\r\n]+)",
        r"\1<MASKED_COOKIES>",
        text,
    )
    masked = re.sub(
        r"(?i)(--cookies(?:-from-browser)?\s+)(\S+)",
        r"\1<MASKED>",
        masked,
    )
    masked = re.sub(
        r"(?i)((?:ttwid|sessionid|sid_tt|odin_tt|msToken|auth_token)=)([^;&\s\"']+)",
        r"\1***",
        masked,
    )
    return masked


def format_log_tail(lines_or_text: str | list[str] | deque[str], max_lines: int = 8) -> str:
    """Повертає останні max_lines непорожніх рядків виводу (із маскуванням cookies) для debug.log."""
    if isinstance(lines_or_text, str):
        raw_lines = lines_or_text.splitlines()
    else:
        raw_lines = list(lines_or_text)
    non_empty = [
        mask_sensitive_log_text(ln.strip())
        for ln in raw_lines
        if ln and ln.strip() and not ln.strip().startswith("YOINK_PROGRESS|")
    ]
    if not non_empty:
        return "немає виводу stderr"
    tail = non_empty[-max_lines:]
    return " | ".join(tail)[:900]


def humanize_ytdlp_error(err_text: str, url: str = "") -> str:
    """Перетворює сирі помилки yt-dlp (включно з Google Drive, 403, 429, приватними відео) у зрозумілі українські підказки."""
    raw = (err_text or "").strip()
    if is_chrome_cookie_lock_error(raw):
        return CHROME_COOKIE_LOCK_HINT

    url_low = (url or "").lower()
    extracted_err = ""
    for line in reversed(raw.splitlines()):
        if "ERROR:" in line:
            extracted_err = line.split("ERROR:", 1)[1].strip()
            break
    target_msg = extracted_err or raw
    low = target_msg.lower()

    if is_chrome_cookie_lock_error(target_msg):
        return CHROME_COOKIE_LOCK_HINT

    if "drive.google.com" in url_low or "docs.google.com" in url_low or "[googledrive]" in low:
        if "quota" in low or "too many users" in low:
            return "Перевищено ліміт завантажень файлу Google Диска. Увімкніть Cookies браузера у «Додатково ▾» або спробуйте пізніше."
        if "unsupported url" in low:
            return "Посилання Google Диска веде на папку або документ, а не на медіафайл."
        return "Файл Google Диска закритий або потребує авторизації — відкрийте доступ «Усі, хто має посилання» або оберіть Cookies у «Додатково ▾»."

    if "private video" in low or "is private" in low or "private" in low:
        return "Це приватне медіа (увімкніть Cookies браузера або файл cookies.txt у «Додатково ▾»)."
    if "not available in your country" in low or "geo" in low and "restricted" in low:
        return "Медіа недоступне у вашому регіоні (гео-обмеження)."
    if "sign in to confirm" in low or "not a bot" in low or "http error 429" in low or "too many requests" in low:
        return "Сайт запросив перевірку від ботів (HTTP 429). Увімкніть Cookies браузера або cookies.txt у «Додатково ▾»."
    if "sign in" in low or "age-restricted" in low or "confirm your age" in low or "login required" in low:
        return "Медіа вимагає входу в акаунт або підтвердження віку (оберіть Cookies у «Додатково ▾»)."
    if "video unavailable" in low or "unavailable" in low or "has been removed" in low or "http error 404" in low:
        return "Відео недоступне або було видалене автором."
    if "http error 403" in low or "403 forbidden" in low:
        return "Доступ до потоку заборонено (HTTP 403). Спробуйте оновити yt-dlp або увімкнути Cookies у «Додатково ▾»."
    if "unsupported url" in low:
        return "Це посилання не підтримується (перевірте, чи це пряма адреса відео/треку)."

    if extracted_err:
        return mask_sensitive_log_text(extracted_err)[:170]
    return "Медіа недоступне, приватне або посилання некоректне."


def parse_ytdlp_cookies_header(cookies_raw: Any) -> str:
    """
    Витягує коректний заголовок 'name=value; name2=value2' із поля 'cookies' JSON yt-dlp
    (відсікаючи службові атрибути Domain, Path, Expires, Max-Age, Secure, HttpOnly, SameSite).
    """
    if not cookies_raw or not isinstance(cookies_raw, str):
        return ""
    cleaned = re.sub(r"(?i)\bExpires=[^;]+", "", cookies_raw)
    skip_attrs = {
        "domain",
        "path",
        "expires",
        "max-age",
        "samesite",
        "secure",
        "httponly",
        "priority",
        "partitioned",
        "version",
        "comment",
    }
    cookie_pairs: dict[str, str] = {}
    for token in re.split(r"[;,]", cleaned):
        part = token.strip()
        if not part or "=" not in part:
            continue
        k, v = part.split("=", 1)
        k = k.strip()
        v = v.strip().strip('"')
        if " " in k:
            k = k.rsplit(" ", 1)[-1].strip()
        if not k or k.lower() in skip_attrs:
            continue
        if re.match(r"^[A-Za-z0-9_.\-]+$", k):
            cookie_pairs[k] = v
    return "; ".join(f"{k}={v}" for k, v in cookie_pairs.items())


def clean_title_string(stem: str) -> str:
    """Видаляє хештеги (#...), емодзі та проблемні спецсимволи з назви файлу."""
    no_hashtags = re.sub(r"#[\wіїєґІЇЄҐа-яА-ЯёЁ\-]+", "", stem, flags=re.UNICODE)
    cleaned = re.sub(
        r"[^\w\s\-\.,()\[\]іїєґІЇЄҐа-яА-ЯёЁ']",
        " ",
        no_hashtags,
        flags=re.UNICODE,
    )
    cleaned = re.sub(r"\.{2,}", ".", cleaned)
    cleaned = re.sub(r"\s+", " ", cleaned).strip(" .-_")
    return cleaned


def sanitize_clean_filename(filepath: str, allow_overwrite: bool = False) -> str:
    p = Path(filepath)
    if not p.is_file():
        return filepath
    stem = p.stem
    cleaned = clean_title_string(stem)
    if not cleaned:
        cleaned = f"video_{int(time.time()) % 100000}"
    if cleaned == stem:
        return filepath
    target = p.with_name(cleaned + p.suffix)
    if target.exists() and target != p and not allow_overwrite:
        target = p.with_name(f"{cleaned}_{int(time.time()) % 10000}{p.suffix}")
    try:
        safe_atomic_replace(p, target)
        return str(target)
    except OSError:
        return filepath


# ----------------------------------------------------------------------
# Витягування прямого URL потоку, Storyboards та HTTP-заголовків із JSON yt-dlp
# ----------------------------------------------------------------------
def extract_preview_streams_and_headers(
    info: dict[str, Any]
) -> tuple[str | None, str | None, dict[str, str], bool]:
    """
    Витягує URL для прев'ю та повертає (video_url, audio_url, headers, is_combined).
    Додає і http_headers, і Cookie із полів cookies формату/JSON yt-dlp.
    """
    base_headers: dict[str, str] = {}
    if isinstance(info.get("http_headers"), dict):
        for k, v in info["http_headers"].items():
            if k and v:
                base_headers[str(k)] = str(v)

    formats = info.get("formats")
    combined_le_720: list[tuple[int, int, int, int, dict[str, Any]]] = []
    combined_any: list[tuple[int, int, int, dict[str, Any]]] = []
    video_only_le_720: list[tuple[int, int, dict[str, Any]]] = []
    video_only_any: list[tuple[int, int, dict[str, Any]]] = []
    audio_streams: list[tuple[int, float, dict[str, Any]]] = []

    if isinstance(formats, list):
        for f in formats:
            if not isinstance(f, dict):
                continue
            f_url = f.get("url")
            if not isinstance(f_url, str) or not f_url.startswith("http"):
                continue
            proto = str(f.get("protocol") or "").lower()
            is_direct_http = 1 if proto in ("https", "http") else 0
            ext = str(f.get("ext") or "").lower()
            is_mp4 = 1 if ext == "mp4" else 0
            fmt_id = str(f.get("format_id") or "")
            is_yt18 = 1 if fmt_id == "18" else 0

            vcodec = str(f.get("vcodec") or "none")
            acodec = str(f.get("acodec") or "none")
            height = int(f.get("height") or 0)
            abr = float(f.get("abr") or f.get("tbr") or 0.0)

            if vcodec != "none" and acodec != "none":
                if 0 < height <= 720:
                    combined_le_720.append(
                        (is_direct_http, is_mp4, height, is_yt18, f)
                    )
                else:
                    combined_any.append(
                        (is_direct_http, is_mp4, -abs(height - 720), f)
                    )
            elif vcodec != "none" and acodec == "none":
                if 0 < height <= 720:
                    video_only_le_720.append((is_direct_http, height, f))
                else:
                    video_only_any.append((is_direct_http, -abs(height - 720), f))
            elif acodec != "none" and vcodec == "none":
                audio_streams.append((is_direct_http, abr, f))

    chosen_video_fmt: dict[str, Any] | None = None
    is_combined = False

    if combined_le_720:
        combined_le_720.sort(key=lambda x: (x[0], x[1], x[2], x[3]), reverse=True)
        chosen_video_fmt = combined_le_720[0][4]
        is_combined = True
    elif combined_any:
        combined_any.sort(key=lambda x: (x[0], x[1], x[2]), reverse=True)
        chosen_video_fmt = combined_any[0][3]
        is_combined = True
    elif video_only_le_720:
        video_only_le_720.sort(key=lambda x: (x[0], x[1]), reverse=True)
        chosen_video_fmt = video_only_le_720[0][2]
        is_combined = False
    elif video_only_any:
        video_only_any.sort(key=lambda x: (x[0], x[1]), reverse=True)
        chosen_video_fmt = video_only_any[0][2]
        is_combined = False

    chosen_audio_fmt: dict[str, Any] | None = None
    if audio_streams:
        audio_streams.sort(key=lambda x: (x[0], x[1]), reverse=True)
        chosen_audio_fmt = audio_streams[0][2]

    video_url: str | None = None
    audio_url: str | None = None
    headers = dict(base_headers)

    if chosen_audio_fmt is not None and isinstance(chosen_audio_fmt.get("http_headers"), dict):
        for k, v in chosen_audio_fmt["http_headers"].items():
            if k and v:
                headers[str(k)] = str(v)

    if chosen_video_fmt is not None:
        video_url = str(chosen_video_fmt.get("url"))
        if isinstance(chosen_video_fmt.get("http_headers"), dict):
            for k, v in chosen_video_fmt["http_headers"].items():
                if k and v:
                    headers[str(k)] = str(v)
    elif isinstance(info.get("url"), str) and info["url"].startswith("http"):
        video_url = str(info["url"])
        vcodec_top = str(info.get("vcodec") or "unknown")
        acodec_top = str(info.get("acodec") or "unknown")
        is_combined = vcodec_top != "none" and acodec_top != "none"

    if chosen_audio_fmt is not None:
        audio_url = str(chosen_audio_fmt.get("url"))
    else:
        audio_url = video_url

    if not video_url and audio_url:
        video_url = audio_url

    # Додаємо Cookie з JSON yt-dlp (критично для TikTok та авторизованих потоків)
    has_cookie_hdr = any(k.lower() == "cookie" for k in headers)
    if not has_cookie_hdr:
        raw_cookies = (
            (chosen_video_fmt.get("cookies") if isinstance(chosen_video_fmt, dict) else None)
            or (chosen_audio_fmt.get("cookies") if isinstance(chosen_audio_fmt, dict) else None)
            or info.get("cookies")
        )
        parsed_cookie = parse_ytdlp_cookies_header(raw_cookies)
        if parsed_cookie:
            headers["Cookie"] = parsed_cookie

    if not any(k.lower() == "referer" for k in headers):
        wp = info.get("webpage_url")
        if isinstance(wp, str) and wp.startswith("http"):
            headers["Referer"] = wp

    return video_url, audio_url, headers, is_combined


def fetch_storyboard_frames(
    info: dict[str, Any],
    num_tiles: int = 9,
    should_cancel: Callable[[], bool] | None = None,
) -> list[Any]:
    Image, _ = _get_pil()
    if Image is None:
        return []
    formats = info.get("formats")
    if not isinstance(formats, list):
        return []

    sb_candidates: list[tuple[int, int, dict[str, Any]]] = []
    for f in formats:
        if not isinstance(f, dict):
            continue
        fid = str(f.get("format_id") or "")
        rows = int(f.get("rows") or 0)
        cols = int(f.get("columns") or 0)
        frags = f.get("fragments")
        if rows > 0 and cols > 0 and isinstance(frags, list) and frags:
            height = int(f.get("height") or 0)
            pref = 2 if fid in ("sb1", "sb2") else 1
            sb_candidates.append((pref, height, f))

    if not sb_candidates:
        return []

    sb_candidates.sort(key=lambda x: (x[0], x[1]), reverse=True)
    chosen_sb = sb_candidates[0][2]
    rows = int(chosen_sb.get("rows") or 1)
    cols = int(chosen_sb.get("columns") or 1)
    fragments = chosen_sb.get("fragments") or []
    if not fragments:
        return []

    hdrs = {"User-Agent": f"{APP_NAME}/{APP_VERSION}"}
    if isinstance(chosen_sb.get("http_headers"), dict):
        for k, v in chosen_sb["http_headers"].items():
            if k and v:
                hdrs[str(k)] = str(v)

    cells_per_sheet = max(1, rows * cols)
    total_sheets = len(fragments)
    total_duration = float(info.get("duration") or 0)
    fps = float(chosen_sb.get("fps") or 0)
    if total_duration > 0 and fps > 0:
        total_cells = max(
            1, min(total_sheets * cells_per_sheet, int(round(total_duration * fps)))
        )
    else:
        total_cells = total_sheets * cells_per_sheet

    target_indices = [
        min(total_cells - 1, int(i * total_cells / num_tiles))
        for i in range(num_tiles)
    ]

    sheet_cache: dict[int, Any] = {}
    tiles: list[Any] = []

    for cell_idx in target_indices:
        if should_cancel is not None and should_cancel():
            return []
        sheet_idx = min(total_sheets - 1, cell_idx // cells_per_sheet)
        local_idx = cell_idx % cells_per_sheet
        r_idx = min(rows - 1, local_idx // cols)
        c_idx = min(cols - 1, local_idx % cols)

        if sheet_idx not in sheet_cache:
            frag = fragments[sheet_idx]
            frag_url = frag.get("url") if isinstance(frag, dict) else None
            if not isinstance(frag_url, str) or not frag_url.startswith("http"):
                sheet_cache[sheet_idx] = None
            else:
                try:
                    req = urllib.request.Request(frag_url, headers=hdrs)
                    with urllib.request.urlopen(req, timeout=5) as resp:
                        raw = resp.read()
                    if should_cancel is not None and should_cancel():
                        return []
                    sheet_cache[sheet_idx] = Image.open(io.BytesIO(raw)).convert("RGB")
                except Exception:
                    sheet_cache[sheet_idx] = None

        sheet_img = sheet_cache.get(sheet_idx)
        if sheet_img is None:
            continue

        sw, sh = sheet_img.size
        cw = max(1, sw // cols)
        ch = max(1, sh // rows)
        x0 = c_idx * cw
        y0 = r_idx * ch
        tile = sheet_img.crop((x0, y0, min(sw, x0 + cw), min(sh, y0 + ch)))
        tiles.append(tile)

    return tiles


def format_ffmpeg_headers_arg(headers: dict[str, str] | None) -> str | None:
    if not headers:
        return None
    lines = []
    for k, v in headers.items():
        k_clean = str(k).strip()
        v_clean = str(v).strip()
        if k_clean and v_clean:
            lines.append(f"{k_clean}: {v_clean}")
    if not lines:
        return None
    return "\r\n".join(lines) + "\r\n"

def copy_file_to_clipboard_cf_hdrop(filepath: str) -> bool:
    abs_path = os.path.abspath(filepath)
    if not os.path.isfile(abs_path) or sys.platform != "win32":
        return False

    try:
        CF_HDROP = 15
        GMEM_MOVEABLE = 0x0002
        GMEM_ZEROINIT = 0x0040

        kernel32 = ctypes.windll.kernel32
        user32 = ctypes.windll.user32

        kernel32.GlobalAlloc.argtypes = [ctypes.c_uint, ctypes.c_size_t]
        kernel32.GlobalAlloc.restype = ctypes.c_void_p
        kernel32.GlobalLock.argtypes = [ctypes.c_void_p]
        kernel32.GlobalLock.restype = ctypes.c_void_p
        kernel32.GlobalUnlock.argtypes = [ctypes.c_void_p]
        kernel32.GlobalUnlock.restype = ctypes.c_int
        kernel32.GlobalFree.argtypes = [ctypes.c_void_p]

        user32.OpenClipboard.argtypes = [ctypes.c_void_p]
        user32.OpenClipboard.restype = ctypes.c_int
        user32.EmptyClipboard.restype = ctypes.c_int
        user32.SetClipboardData.argtypes = [ctypes.c_uint, ctypes.c_void_p]
        user32.SetClipboardData.restype = ctypes.c_void_p
        user32.CloseClipboard.restype = ctypes.c_int

        dropfiles_header = struct.pack("<IIIII", 20, 0, 0, 0, 1)
        path_bytes = abs_path.encode("utf-16le") + b"\x00\x00\x00\x00"
        payload = dropfiles_header + path_bytes

        h_global = kernel32.GlobalAlloc(GMEM_MOVEABLE | GMEM_ZEROINIT, len(payload))
        if h_global:
            ptr = kernel32.GlobalLock(h_global)
            if ptr:
                ctypes.memmove(ptr, payload, len(payload))
                kernel32.GlobalUnlock(h_global)
                opened = False
                for _ in range(5):
                    if user32.OpenClipboard(None):
                        opened = True
                        break
                    time.sleep(0.02)
                if opened:
                    user32.EmptyClipboard()
                    res = user32.SetClipboardData(CF_HDROP, h_global)
                    user32.CloseClipboard()
                    if res:
                        return True
            kernel32.GlobalFree(h_global)
    except Exception:
        pass

    try:
        escaped = abs_path.replace("'", "''")
        res = subprocess.run(
            [
                "powershell",
                "-NoProfile",
                "-NonInteractive",
                "-Command",
                f"Set-Clipboard -LiteralPath '{escaped}'",
            ],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            creationflags=CREATE_NO_WINDOW,
            timeout=6,
        )
        return res.returncode == 0
    except Exception:
        return False


def focus_telegram_window() -> bool:
    """
    Знаходить запущений Telegram Desktop (включно з прихованим у системному треї або згорнутим),
    розгортає його з першого разу та виводить на передній план поверх активного вікна.
    """
    if sys.platform != "win32":
        return False

    try:
        user32 = ctypes.windll.user32
        kernel32 = ctypes.windll.kernel32

        WNDENUMPROC = ctypes.WINFUNCTYPE(ctypes.c_bool, wintypes.HWND, wintypes.LPARAM)
        user32.EnumWindows.argtypes = [WNDENUMPROC, wintypes.LPARAM]
        user32.EnumWindows.restype = wintypes.BOOL
        user32.IsWindowVisible.argtypes = [wintypes.HWND]
        user32.IsWindowVisible.restype = wintypes.BOOL
        user32.IsIconic.argtypes = [wintypes.HWND]
        user32.IsIconic.restype = wintypes.BOOL
        user32.GetWindowTextLengthW.argtypes = [wintypes.HWND]
        user32.GetWindowTextLengthW.restype = ctypes.c_int
        user32.GetWindowTextW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
        user32.GetWindowTextW.restype = ctypes.c_int
        user32.GetClassNameW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
        user32.GetClassNameW.restype = ctypes.c_int
        user32.GetWindowThreadProcessId.argtypes = [
            wintypes.HWND,
            ctypes.POINTER(wintypes.DWORD),
        ]
        user32.GetWindowThreadProcessId.restype = wintypes.DWORD
        user32.GetForegroundWindow.argtypes = []
        user32.GetForegroundWindow.restype = wintypes.HWND
        user32.AttachThreadInput.argtypes = [wintypes.DWORD, wintypes.DWORD, wintypes.BOOL]
        user32.AttachThreadInput.restype = wintypes.BOOL
        user32.ShowWindow.argtypes = [wintypes.HWND, ctypes.c_int]
        user32.ShowWindow.restype = wintypes.BOOL
        user32.SetWindowPos.argtypes = [
            wintypes.HWND,
            wintypes.HWND,
            ctypes.c_int,
            ctypes.c_int,
            ctypes.c_int,
            ctypes.c_int,
            wintypes.UINT,
        ]
        user32.SetWindowPos.restype = wintypes.BOOL
        user32.SetForegroundWindow.argtypes = [wintypes.HWND]
        user32.SetForegroundWindow.restype = wintypes.BOOL
        user32.BringWindowToTop.argtypes = [wintypes.HWND]
        user32.BringWindowToTop.restype = wintypes.BOOL

        PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
        TH32CS_SNAPPROCESS = 0x00000002
        CREATE_NEW_PROCESS_GROUP = 0x00000200
        SW_RESTORE = 9
        SW_SHOW = 5
        SWP_NOMOVE = 0x0002
        SWP_NOSIZE = 0x0001
        SWP_SHOWWINDOW = 0x0040
        HWND_TOPMOST = wintypes.HWND(-1)
        HWND_NOTOPMOST = wintypes.HWND(-2)

        telegram_exes = {
            "telegram.exe",
            "64gram.exe",
            "ayugram.exe",
            "kotatogram.exe",
            "unigram.exe",
        }

        def _scan_windows() -> tuple[list[int], list[int], str]:
            vis_hwnds: list[int] = []
            hid_hwnds: list[int] = []
            vis_fallback: list[int] = []
            exe_found = ""

            def enum_cb(hwnd: int, _lparam: int) -> bool:
                nonlocal exe_found
                h_w = wintypes.HWND(hwnd)
                is_vis = bool(user32.IsWindowVisible(h_w))
                length = int(user32.GetWindowTextLengthW(h_w) or 0)
                title = ""
                if length > 0:
                    title_buf = ctypes.create_unicode_buffer(length + 1)
                    user32.GetWindowTextW(h_w, title_buf, length + 1)
                    title = title_buf.value.strip()

                cls_buf = ctypes.create_unicode_buffer(128)
                user32.GetClassNameW(h_w, cls_buf, 128)
                cls_name = cls_buf.value

                pid = wintypes.DWORD(0)
                user32.GetWindowThreadProcessId(h_w, ctypes.byref(pid))
                if pid.value:
                    h_proc = kernel32.OpenProcess(
                        PROCESS_QUERY_LIMITED_INFORMATION, False, pid.value
                    )
                    if h_proc:
                        try:
                            exe_buf = ctypes.create_unicode_buffer(512)
                            size = wintypes.DWORD(512)
                            if kernel32.QueryFullProcessImageNameW(
                                h_proc, 0, exe_buf, ctypes.byref(size)
                            ):
                                full_p = exe_buf.value
                                exe_name = Path(full_p).name.lower()
                                if exe_name in telegram_exes:
                                    if not exe_found and os.path.isfile(full_p):
                                        exe_found = full_p
                                    if is_vis and length > 0:
                                        vis_hwnds.append(int(hwnd))
                                    elif not is_vis and (
                                        "Qt" in cls_name
                                        or title == "Telegram"
                                        or "Telegram" in title
                                    ):
                                        hid_hwnds.append(int(hwnd))
                        finally:
                            kernel32.CloseHandle(h_proc)

                if is_vis and "Qt" in cls_name and (
                    title == "Telegram"
                    or title.startswith("Telegram (")
                    or title.endswith("– Telegram")
                    or title.endswith("- Telegram")
                ):
                    vis_fallback.append(int(hwnd))
                return True

            cb_ref = WNDENUMPROC(enum_cb)
            user32.EnumWindows(cb_ref, 0)
            if not vis_hwnds and vis_fallback:
                vis_hwnds.extend(vis_fallback)
            return vis_hwnds, hid_hwnds, exe_found

        def _find_telegram_exe_via_snapshot() -> str:
            class PROCESSENTRY32W(ctypes.Structure):
                _fields_ = [
                    ("dwSize", wintypes.DWORD),
                    ("cntUsage", wintypes.DWORD),
                    ("th32ProcessID", wintypes.DWORD),
                    ("th32DefaultHeapID", ctypes.c_size_t),
                    ("th32ModuleID", wintypes.DWORD),
                    ("cntThreads", wintypes.DWORD),
                    ("th32ParentProcessID", wintypes.DWORD),
                    ("pcPriClassBase", ctypes.c_long),
                    ("dwFlags", wintypes.DWORD),
                    ("szExeFile", wintypes.WCHAR * 260),
                ]

            kernel32.CreateToolhelp32Snapshot.argtypes = [wintypes.DWORD, wintypes.DWORD]
            kernel32.CreateToolhelp32Snapshot.restype = wintypes.HANDLE
            h_snap = kernel32.CreateToolhelp32Snapshot(TH32CS_SNAPPROCESS, 0)
            if not h_snap or h_snap == wintypes.HANDLE(-1).value:
                return ""
            try:
                pe = PROCESSENTRY32W()
                pe.dwSize = ctypes.sizeof(PROCESSENTRY32W)
                if not kernel32.Process32FirstW(h_snap, ctypes.byref(pe)):
                    return ""
                while True:
                    name_low = str(pe.szExeFile or "").lower()
                    if name_low in telegram_exes and pe.th32ProcessID:
                        h_p = kernel32.OpenProcess(
                            PROCESS_QUERY_LIMITED_INFORMATION, False, pe.th32ProcessID
                        )
                        if h_p:
                            try:
                                buf = ctypes.create_unicode_buffer(512)
                                sz = wintypes.DWORD(512)
                                if kernel32.QueryFullProcessImageNameW(
                                    h_p, 0, buf, ctypes.byref(sz)
                                ):
                                    if os.path.isfile(buf.value):
                                        return buf.value
                            finally:
                                kernel32.CloseHandle(h_p)
                    if not kernel32.Process32NextW(h_snap, ctypes.byref(pe)):
                        break
            finally:
                kernel32.CloseHandle(h_snap)
            return ""

        def _bring_hwnd_to_front(raw_hwnd: int) -> None:
            h_target = wintypes.HWND(raw_hwnd)
            fg_hwnd = user32.GetForegroundWindow()
            cur_tid = int(kernel32.GetCurrentThreadId() or 0)
            fg_tid = (
                int(user32.GetWindowThreadProcessId(fg_hwnd, None) or 0)
                if fg_hwnd
                else 0
            )
            tgt_tid = int(user32.GetWindowThreadProcessId(h_target, None) or 0)

            attached_fg = False
            attached_tgt = False
            if fg_tid and fg_tid != cur_tid:
                attached_fg = bool(user32.AttachThreadInput(fg_tid, cur_tid, True))
            if tgt_tid and tgt_tid not in (0, cur_tid, fg_tid):
                attached_tgt = bool(user32.AttachThreadInput(tgt_tid, cur_tid, True))
            try:
                if user32.IsIconic(h_target):
                    user32.ShowWindow(h_target, SW_RESTORE)
                else:
                    user32.ShowWindow(h_target, SW_SHOW)
                user32.keybd_event(0x12, 0, 0, 0)
                user32.SetWindowPos(
                    h_target,
                    HWND_TOPMOST,
                    0,
                    0,
                    0,
                    0,
                    SWP_NOMOVE | SWP_NOSIZE | SWP_SHOWWINDOW,
                )
                user32.SetWindowPos(
                    h_target,
                    HWND_NOTOPMOST,
                    0,
                    0,
                    0,
                    0,
                    SWP_NOMOVE | SWP_NOSIZE | SWP_SHOWWINDOW,
                )
                user32.BringWindowToTop(h_target)
                user32.SetForegroundWindow(h_target)
                user32.keybd_event(0x12, 0, 2, 0)
            finally:
                if attached_tgt:
                    user32.AttachThreadInput(tgt_tid, cur_tid, False)
                if attached_fg:
                    user32.AttachThreadInput(fg_tid, cur_tid, False)

        vis_list, hid_list, tg_exe = _scan_windows()
        if vis_list:
            _bring_hwnd_to_front(vis_list[0])
            return True

        if not tg_exe:
            tg_exe = _find_telegram_exe_via_snapshot()

        if tg_exe and os.path.isfile(tg_exe):
            # Telegram запущений, але схований у системному треї — будимо штатним повторним викликом .exe
            # з повністю ізольованими дескрипторами (DEVNULL + close_fds=True)
            try:
                subprocess.Popen(
                    [tg_exe],
                    stdin=subprocess.DEVNULL,
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    close_fds=True,
                    creationflags=CREATE_NEW_PROCESS_GROUP | CREATE_NO_WINDOW,
                )
            except Exception:
                pass
            for _ in range(12):
                time.sleep(0.08)
                vis_after, _, _ = _scan_windows()
                if vis_after:
                    _bring_hwnd_to_front(vis_after[0])
                    return True
            if hid_list:
                _bring_hwnd_to_front(hid_list[0])
            return True

        if hid_list:
            _bring_hwnd_to_front(hid_list[0])
            return True
        return False
    except Exception:
        return False

HW_ENCODER_ORDER: tuple[str, ...] = ("h264_nvenc", "h264_amf", "h264_qsv")


def detect_ffmpeg_hw_encoder(
    ffmpeg_exe: str,
    debug_log_fn: Callable[[str, str], None] | None = None,
) -> str:
    """
    Перевіряє робочий апаратний H.264 кодер у порядку:
    h264_nvenc → h264_amf → h264_qsv → фолбек libx264.
    Використовує кадр 256x256, явний -pix_fmt yuv420p (із fallback на nv12 для h264_qsv)
    та таймаут 8 с на кожен кодек, щоб дискретний GPU ноутбука встиг прокинутися.
    """
    if not ffmpeg_exe or not os.path.isfile(ffmpeg_exe):
        return "libx264"

    for enc in HW_ENCODER_ORDER:
        pix_fmts = ("yuv420p", "nv12") if enc == "h264_qsv" else ("yuv420p",)
        for pix_fmt in pix_fmts:
            cmd = [
                ffmpeg_exe,
                "-hide_banner",
                "-loglevel",
                "error",
                "-f",
                "lavfi",
                "-i",
                "color=c=black:s=256x256:d=0.1",
                "-pix_fmt",
                pix_fmt,
                "-c:v",
                enc,
                "-f",
                "null",
                "-",
            ]
            try:
                res = subprocess.run(
                    cmd,
                    stdin=subprocess.DEVNULL,
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.PIPE,
                    text=True,
                    encoding="utf-8",
                    errors="replace",
                    creationflags=CREATE_NO_WINDOW,
                    timeout=8,
                )
                if res.returncode == 0:
                    if debug_log_fn is not None:
                        debug_log_fn("GPU_PROBE", f"{enc} ({pix_fmt}) — OK")
                    return enc
                short_err = " ".join((res.stderr or "").strip().splitlines())[:220]
                if debug_log_fn is not None:
                    debug_log_fn(
                        "GPU_PROBE",
                        f"{enc} ({pix_fmt}) failed (code={res.returncode}): {short_err or 'no stderr'}",
                    )
            except subprocess.TimeoutExpired:
                if debug_log_fn is not None:
                    debug_log_fn("GPU_PROBE", f"{enc} ({pix_fmt}) timeout (8 с)")
            except Exception as exc:
                if debug_log_fn is not None:
                    debug_log_fn("GPU_PROBE", f"{enc} ({pix_fmt}) error: {exc}")
    return "libx264"


def build_video_encoder_args(
    encoder: str, video_kbps: int | None = None
) -> list[str]:
    """Формує прапорці FFmpeg для обраного відеокодера (GPU або CPU libx264)."""
    if encoder == "h264_nvenc":
        args = ["-c:v", "h264_nvenc", "-preset", "p4", "-pix_fmt", "yuv420p"]
    elif encoder == "h264_qsv":
        args = ["-c:v", "h264_qsv", "-preset", "fast", "-pix_fmt", "nv12"]
    elif encoder == "h264_amf":
        args = ["-c:v", "h264_amf", "-quality", "balanced", "-pix_fmt", "yuv420p"]
    else:
        args = ["-c:v", "libx264", "-preset", "fast", "-pix_fmt", "yuv420p"]

    if video_kbps is not None and video_kbps > 0:
        maxrate_kbps = max(video_kbps, int(video_kbps * 1.15))
        bufsize_kbps = max(maxrate_kbps, int(video_kbps * 2))
        if encoder == "h264_nvenc":
            args.extend(["-rc", "vbr"])
        args.extend(
            [
                "-b:v",
                f"{video_kbps}k",
                "-maxrate",
                f"{maxrate_kbps}k",
                "-bufsize",
                f"{bufsize_kbps}k",
            ]
        )
    else:
        if encoder == "h264_nvenc":
            args.extend(["-cq", "21"])
        elif encoder == "h264_qsv":
            args.extend(["-global_quality", "21"])
        elif encoder == "h264_amf":
            args.extend(["-rc", "cqp", "-qp_i", "21", "-qp_p", "21"])
        else:
            args.extend(["-crf", "20"])
    return args


def plan_under_10mb_encode(
    duration_sec: float,
    mute_audio: bool = False,
    *,
    user_max_h: int | None = None,
    target_mb: float = 9.3,
) -> dict[str, Any]:
    """
    Calculate adaptive audio bitrate/channels, video bitrate, and downscale height
    for fast, predictable <= 10 MB compression (even on 1 GB+ sources).
    """
    dur = max(0.5, float(duration_sec or 0.5))
    if mute_audio:
        audio_kbps = 0
        audio_channels = 0
    elif dur <= 120.0:
        audio_kbps = 96
        audio_channels = 2
    elif dur <= 300.0:
        audio_kbps = 64
        audio_channels = 2
    else:
        audio_kbps = 48
        audio_channels = 1

    raw_video_kbps = int((target_mb * 8192.0) / dur) - audio_kbps
    low_quality_warning = raw_video_kbps < 80
    video_kbps = max(64, min(12_000, raw_video_kbps))

    if low_quality_warning or video_kbps < 350:
        scale_h: int | None = 360
    elif video_kbps < 700:
        scale_h = 480
    elif video_kbps < 1400:
        scale_h = 720
    else:
        scale_h = None

    if user_max_h is not None and user_max_h > 0:
        scale_h = min(scale_h, user_max_h) if scale_h is not None else user_max_h

    return {
        "duration": dur,
        "audio_kbps": audio_kbps,
        "audio_channels": audio_channels,
        "video_kbps": video_kbps,
        "scale_max_h": scale_h,
        "low_quality_warning": low_quality_warning,
    }


def step_down_height(cur_max_h: int | None) -> int:
    """Lower target video height by one tier for <= 10 MB auto-retry pass."""
    if cur_max_h is None or cur_max_h > 720:
        return 720
    if cur_max_h > 480:
        return 480
    return 360


def build_under_10mb_vf(scale_max_h: int | None) -> str:
    """Build FFmpeg video filter with adaptive height clamp and even dimensions for H.264."""
    if scale_max_h is not None and scale_max_h > 0:
        return f"scale=-2:'min({int(scale_max_h)},ih)',pad=ceil(iw/2)*2:ceil(ih/2)*2"
    return "pad=ceil(iw/2)*2:ceil(ih/2)*2"


def get_default_downloads_dir() -> str:
    if sys.platform == "win32":
        try:
            import winreg

            subkey = r"Software\Microsoft\Windows\CurrentVersion\Explorer\User Shell Folders"
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, subkey) as key:
                raw_path, _ = winreg.QueryValueEx(
                    key, "{374DE290-123F-4565-9164-39C4925E467B}"
                )
                expanded = os.path.expandvars(raw_path)
                if os.path.isdir(expanded):
                    return expanded
        except OSError:
            pass

    downloads = Path.home() / "Downloads"
    downloads.mkdir(parents=True, exist_ok=True)
    return str(downloads)


def make_utf8_env() -> dict[str, str]:
    prepend_app_dir_to_path()
    env = os.environ.copy()
    env["PYTHONIOENCODING"] = "utf-8"
    env["PYTHONUTF8"] = "1"
    return env


def _kill_tree_sync(proc: subprocess.Popen) -> None:
    try:
        pid = proc.pid
    except Exception:
        return
    if sys.platform == "win32" and pid:
        try:
            subprocess.run(
                ["taskkill", "/F", "/T", "/PID", str(pid)],
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                creationflags=CREATE_NO_WINDOW,
                timeout=4,
            )
        except Exception:
            pass
    try:
        if proc.poll() is None:
            proc.kill()
    except Exception:
        pass


def kill_process_tree(proc: subprocess.Popen, non_blocking: bool = False) -> None:
    """
    Гарантовано завершує процес і все його дерево дочірніх процесів (yt-dlp -> deno / ffmpeg).
    На Windows спочатку викликає taskkill /F /T /PID, поки батьківський PID ще живий,
    щоб дочірні процеси не залишалися сиротами з відкритими pipe-дескрипторами.
    """
    if non_blocking:
        threading.Thread(
            target=_kill_tree_sync, args=(proc,), daemon=True
        ).start()
    else:
        _kill_tree_sync(proc)


def check_impersonate_chrome_support(ytdlp_exe: Path) -> bool:
    if not ytdlp_exe.is_file():
        return False
    try:
        res = subprocess.run(
            [str(ytdlp_exe), "--list-impersonate-targets"],
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            encoding="utf-8",
            errors="replace",
            creationflags=CREATE_NO_WINDOW,
            timeout=15,
        )
        if res.returncode != 0:
            return False
        for line in res.stdout.splitlines():
            low = line.lower()
            if "chrome" in low and "unavailable" not in low:
                return True
    except Exception:
        pass
    return False


def format_duration(seconds: int | float | None) -> str:
    if seconds is None or seconds < 0:
        return "00:00:00"
    total = int(round(seconds))
    hrs = total // 3600
    mins = (total % 3600) // 60
    secs = total % 60
    return f"{hrs:02d}:{mins:02d}:{secs:02d}"


def format_clip_timecode(seconds: int | float | None) -> str:
    """Форматує таймкод фрагмента зі збереженням десятих часток секунди (напр. 00:00:50.3 або 00:00:50)."""
    if seconds is None or seconds < 0:
        return "00:00:00"
    tenths_total = int(round(max(0.0, float(seconds)) * 10.0))
    whole = tenths_total // 10
    tenths = tenths_total % 10
    hrs = whole // 3600
    mins = (whole % 3600) // 60
    secs = whole % 60
    if tenths > 0:
        return f"{hrs:02d}:{mins:02d}:{secs:02d}.{tenths}"
    return f"{hrs:02d}:{mins:02d}:{secs:02d}"


def format_clip_short_duration(seconds: float) -> str:
    sec = max(0.0, float(seconds))
    mins = int(sec) // 60
    rem = sec - mins * 60
    if mins >= 60:
        hrs = mins // 60
        mins = mins % 60
        return f"{hrs:02d}:{mins:02d}:{rem:04.1f}"
    return f"{mins:02d}:{rem:04.1f}"


def parse_timecode_to_seconds(text: str) -> float | None:
    """Парсить таймкод із підтримкою десятих/сотих часток секунди (SS, SS.d, MM:SS.d, HH:MM:SS.d)."""
    cleaned = (text or "").strip().replace(",", ".")
    if not cleaned:
        return None
    if re.fullmatch(r"\d+(?:\.\d+)?", cleaned):
        val = float(cleaned)
        return val if val >= 0.0 else None
    parts = cleaned.split(":")
    if len(parts) == 2 and re.fullmatch(r"\d+", parts[0]) and re.fullmatch(r"\d{1,2}(?:\.\d+)?", parts[1]):
        mins = int(parts[0])
        secs = float(parts[1])
        if secs >= 60.0:
            return None
        return mins * 60.0 + secs
    if (
        len(parts) == 3
        and re.fullmatch(r"\d+", parts[0])
        and re.fullmatch(r"\d{1,2}", parts[1])
        and re.fullmatch(r"\d{1,2}(?:\.\d+)?", parts[2])
    ):
        hrs = int(parts[0])
        mins = int(parts[1])
        secs = float(parts[2])
        if mins >= 60 or secs >= 60.0:
            return None
        return hrs * 3600.0 + mins * 60.0 + secs
    return None


def parse_url_timestamp(url: str) -> float | None:
    if not url:
        return None
    try:
        parsed = urllib.parse.urlparse(url)
        query_params = urllib.parse.parse_qs(parsed.query)
        raw_val = None
        for key in ("t", "start", "time_continue"):
            if key in query_params and query_params[key]:
                raw_val = query_params[key][0]
                break
        if not raw_val and parsed.fragment:
            frag_match = re.search(r"(?:^|&|\?)t=([^&]+)", parsed.fragment)
            if frag_match:
                raw_val = frag_match.group(1)
        if not raw_val:
            return None

        raw_val = raw_val.strip().lower().replace(",", ".")
        if re.fullmatch(r"\d+(?:\.\d+)?", raw_val):
            sec = float(raw_val)
            return sec if sec > 0.0 else None

        hms_match = re.fullmatch(
            r"(?:(\d+)h)?(?:(\d+)m)?(?:(\d+(?:\.\d+)?)s?)?", raw_val
        )
        if hms_match and any(hms_match.groups()):
            h = int(hms_match.group(1) or 0)
            m = int(hms_match.group(2) or 0)
            s = float(hms_match.group(3) or 0.0)
            total = h * 3600.0 + m * 60.0 + s
            return total if total > 0.0 else None

        tc = parse_timecode_to_seconds(raw_val)
        return tc if (tc is not None and tc > 0.0) else None
    except Exception:
        return None


def estimate_full_media_bytes(
    info: dict[str, Any],
    mode: str,
    quality: str,
    mute_audio: bool = False,
    audio_quality: str = AUDIO_Q_MP3_320,
) -> int:
    duration = float(info.get("duration") or 0.0)
    formats = info.get("formats")

    if is_audio_mode(mode):
        eff_aq = audio_quality
        if mode == MODE_AUDIO_M4A:
            eff_aq = AUDIO_Q_M4A
        elif mode == MODE_AUDIO_MP3 and eff_aq not in AUDIO_QUALITY_OPTIONS:
            eff_aq = AUDIO_Q_MP3_320

        if eff_aq == AUDIO_Q_MP3_320:
            return int(duration * 320_000.0 / 8.0) if duration > 0 else 0
        if eff_aq == AUDIO_Q_MP3_192:
            return int(duration * 192_000.0 / 8.0) if duration > 0 else 0

        if isinstance(formats, list):
            m4a_candidates = []
            for f in formats:
                if not isinstance(f, dict):
                    continue
                if str(f.get("vcodec") or "none") == "none" and str(f.get("acodec") or "none") != "none":
                    is_m4a = 1 if str(f.get("ext") or "") == "m4a" else 0
                    abr = float(f.get("abr") or f.get("tbr") or 0.0)
                    sz = int(f.get("filesize") or f.get("filesize_approx") or 0)
                    if not sz and duration > 0 and abr > 0:
                        sz = int(duration * abr * 1000.0 / 8.0)
                    m4a_candidates.append((is_m4a, abr, sz))
            if m4a_candidates:
                m4a_candidates.sort(reverse=True)
                if m4a_candidates[0][2] > 0:
                    return int(m4a_candidates[0][2])
        if duration > 0:
            return int(duration * 130_000.0 / 8.0)
        return 0

    max_h = QUALITY_HEIGHT_MAP.get(quality)

    if isinstance(formats, list) and formats:
        video_candidates = []
        audio_candidates = []
        combined_candidates = []

        for f in formats:
            if not isinstance(f, dict):
                continue
            vcodec = str(f.get("vcodec") or "none")
            acodec = str(f.get("acodec") or "none")
            height = int(f.get("height") or 0)
            size = int(f.get("filesize") or f.get("filesize_approx") or 0)
            tbr = float(f.get("tbr") or f.get("vbr") or f.get("abr") or 0.0)
            if not size and duration > 0 and tbr > 0:
                size = int(duration * tbr * 1000.0 / 8.0)

            if vcodec != "none" and acodec == "none":
                if max_h is None or (0 < height <= max_h):
                    is_h264 = 1 if ("avc" in vcodec.lower() or "h264" in vcodec.lower()) else 0
                    video_candidates.append((height, is_h264, size))
            elif acodec != "none" and vcodec == "none":
                is_m4a = 1 if str(f.get("ext") or "") == "m4a" else 0
                abr = float(f.get("abr") or f.get("tbr") or 0.0)
                audio_candidates.append((is_m4a, abr, size))
            elif vcodec != "none" and acodec != "none":
                if max_h is None or (0 < height <= max_h):
                    is_h264 = 1 if ("avc" in vcodec.lower() or "h264" in vcodec.lower()) else 0
                    combined_candidates.append((height, is_h264, size))

        best_v_size = 0
        if video_candidates:
            video_candidates.sort(key=lambda x: (x[0], x[1], x[2]), reverse=True)
            best_v_size = video_candidates[0][2]

        best_a_size = 0
        if not mute_audio and audio_candidates:
            audio_candidates.sort(key=lambda x: (x[0], x[1], x[2]), reverse=True)
            best_a_size = audio_candidates[0][2]

        if best_v_size > 0:
            return int(best_v_size + best_a_size)

        if combined_candidates:
            combined_candidates.sort(key=lambda x: (x[0], x[1], x[2]), reverse=True)
            c_size = combined_candidates[0][2]
            if c_size > 0:
                return int(c_size)

    for key in ("filesize", "filesize_approx"):
        val = info.get(key)
        if isinstance(val, (int, float)) and val > 0:
            return int(val)
    return 0


def estimate_media_size_str(
    info: dict[str, Any],
    mode: str,
    quality: str,
    mute_audio: bool = False,
    audio_quality: str = AUDIO_Q_MP3_320,
) -> str:
    if info.get("_is_local_file"):
        local_b = int(info.get("_local_file_bytes") or info.get("filesize") or 0)
        if local_b > 0:
            return format_archive_size(local_b)
    total_bytes = estimate_full_media_bytes(
        info, mode, quality, mute_audio=mute_audio, audio_quality=audio_quality
    )
    if total_bytes > 0:
        return f"~{total_bytes / (1024 * 1024):.1f} МБ"
    return "розмір невідомий"

def parse_version_tuple(ver_str: str) -> tuple[int, ...]:
    """Перетворює рядок версії ('v8.3', 'ver. 8.3', '8.4.1') на кортеж цілих чисел (8, 3)."""
    cleaned = str(ver_str or "").strip()
    if not cleaned:
        return ()
    cleaned = re.sub(r"^(?:ver\.?|version|v)\s*", "", cleaned, flags=re.IGNORECASE).strip()
    m = re.match(r"(\d+(?:\.\d+)*)", cleaned)
    if not m:
        return ()
    try:
        return tuple(int(part) for part in m.group(1).split("."))
    except ValueError:
        return ()


def is_newer_version(remote_ver: str, local_ver: str = APP_VERSION) -> bool:
    """Повертає True, якщо remote_ver строго новіша за local_ver (з нормалізацією '8.3' == '8.3.0')."""
    rv = parse_version_tuple(remote_ver)
    lv = parse_version_tuple(local_ver)
    if not rv or not lv:
        return False
    max_len = max(len(rv), len(lv))
    rv_pad = rv + (0,) * (max_len - len(rv))
    lv_pad = lv + (0,) * (max_len - len(lv))
    return rv_pad > lv_pad


def format_archive_size(num_bytes: int) -> str:
    """Форматує розмір архіву в людиночитаний вигляд (КБ / МБ)."""
    if num_bytes <= 0:
        return "розмір невідомий"
    mb = num_bytes / (1024 * 1024)
    if mb >= 1.0:
        return f"{mb:.1f} МБ"
    kb = max(1, round(num_bytes / 1024))
    return f"{kb} КБ"


def open_external_url(url: str) -> None:
    """Безпечно відкриває зовнішнє HTTPS/HTTP-посилання в браузері за замовчуванням."""
    target = str(url or "").strip()
    if not target.startswith(("https://", "http://")):
        return
    try:
        if sys.platform == "win32":
            os.startfile(target)  # type: ignore[attr-defined]
        else:
            webbrowser.open(target)
    except Exception:
        try:
            webbrowser.open(target)
        except Exception:
            pass


@dataclass
class ReleaseUpdateInfo:
    tag_name: str
    version_str: str
    version_tuple: tuple[int, ...]
    is_newer: bool
    name: str
    body: str
    html_url: str
    published_at: str
    asset_name: str
    asset_url: str
    asset_size: int
    is_light_update: bool
    asset_sha256: str = ""


def extract_sha256_digest(raw_digest: str | None) -> str:
    """Extract normalized 64-char hex SHA-256 from GitHub asset digest ('sha256:<hex>')."""
    s = str(raw_digest or "").strip()
    if s.lower().startswith("sha256:"):
        s = s[7:].strip()
    if len(s) == 64 and all(ch in "0123456789abcdefABCDEF" for ch in s):
        return s.lower()
    return ""


def verify_file_sha256(file_path: Path, expected_sha256: str | None) -> bool:
    """Compute SHA-256 of file_path and compare via hmac.compare_digest when expected hash is present."""
    expected = extract_sha256_digest(expected_sha256)
    if not expected:
        return True
    if not file_path.is_file():
        return False
    h = hashlib.sha256()
    with file_path.open("rb") as f:
        while True:
            chunk = f.read(65536)
            if not chunk:
                break
            h.update(chunk)
    return hmac.compare_digest(h.hexdigest().lower(), expected)


def parse_github_release_payload(
    data: dict[str, Any],
    current_version: str = APP_VERSION,
) -> ReleaseUpdateInfo | None:
    """Парсить JSON-відповідь GitHub Releases API та пріоритетно обирає YoinkDL_Update.zip."""
    if not isinstance(data, dict) or bool(data.get("draft")):
        return None
    raw_tag = str(data.get("tag_name") or data.get("name") or "").strip()
    v_tuple = parse_version_tuple(raw_tag)
    if not v_tuple:
        return None

    ver_str = ".".join(str(x) for x in v_tuple)
    rel_name = str(data.get("name") or raw_tag).strip()
    body = str(data.get("body") or "").strip()
    html_url = str(data.get("html_url") or GITHUB_RELEASES_URL).strip()
    if not html_url.startswith(("https://", "http://")):
        html_url = GITHUB_RELEASES_URL
    pub_raw = str(data.get("published_at") or "").strip()
    pub_date = pub_raw[:10] if len(pub_raw) >= 10 else ""

    assets = data.get("assets")
    valid_zips: list[dict[str, Any]] = []
    if isinstance(assets, list):
        for item in assets:
            if not isinstance(item, dict):
                continue
            a_name = str(item.get("name") or "").strip()
            a_url = str(item.get("browser_download_url") or "").strip()
            if a_name.lower().endswith(".zip") and a_url.startswith("https://"):
                valid_zips.append(item)

    chosen: dict[str, Any] | None = None
    for candidate in valid_zips:
        if str(candidate.get("name") or "").strip().lower() == "yoinkdl_update.zip":
            chosen = candidate
            break
    if chosen is None:
        for candidate in valid_zips:
            if "update" in str(candidate.get("name") or "").strip().lower():
                chosen = candidate
                break
    if chosen is None:
        for candidate in valid_zips:
            if str(candidate.get("name") or "").strip().lower() == "yoinkdl_portable.zip":
                chosen = candidate
                break
    if chosen is None and valid_zips:
        chosen = valid_zips[0]

    asset_name = str(chosen.get("name") or "").strip() if chosen else ""
    asset_url = str(chosen.get("browser_download_url") or "").strip() if chosen else ""
    asset_sha256 = extract_sha256_digest(chosen.get("digest")) if chosen else ""
    try:
        asset_size = int(chosen.get("size") or 0) if chosen else 0
    except (TypeError, ValueError):
        asset_size = 0
    is_light = "update" in asset_name.lower()

    return ReleaseUpdateInfo(
        tag_name=raw_tag,
        version_str=ver_str,
        version_tuple=v_tuple,
        is_newer=is_newer_version(raw_tag, current_version),
        name=rel_name,
        body=body,
        html_url=html_url,
        published_at=pub_date,
        asset_name=asset_name,
        asset_url=asset_url,
        asset_size=max(0, asset_size),
        is_light_update=is_light,
        asset_sha256=asset_sha256,
    )


def fetch_github_latest_release(
    current_version: str = APP_VERSION,
    timeout: float = 8.0,
) -> tuple[ReleaseUpdateInfo | None, str]:
    """
    Виконує запит до GitHub Releases API (/releases/latest).
    Повертає (info, status), де status in {'ok', 'no_releases', 'rate_limit', 'error'}.
    """
    req = urllib.request.Request(
        GITHUB_LATEST_API_URL,
        headers={
            "Accept": "application/vnd.github+json",
            "User-Agent": f"YoinkDL/{current_version}",
            "X-GitHub-Api-Version": "2022-11-28",
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw = resp.read().decode("utf-8", errors="replace")
        payload = json.loads(raw)
        info = parse_github_release_payload(payload, current_version=current_version)
        if info is None:
            return None, "no_releases"
        return info, "ok"
    except urllib.error.HTTPError as http_err:
        if http_err.code == 404:
            return None, "no_releases"
        if http_err.code in (403, 429):
            return None, "rate_limit"
        return None, "error"
    except Exception:
        return None, "error"


def check_github_latest_release(
    current_version: str = APP_VERSION,
    timeout: float = 8.0,
) -> ReleaseUpdateInfo | None:
    """Перевіряє останній реліз на GitHub і повертає ReleaseUpdateInfo або None при помилці/404."""
    info, _ = fetch_github_latest_release(current_version=current_version, timeout=timeout)
    return info


def extract_and_prepare_update_stage(
    zip_path: Path,
    stage_dir: Path,
    target_app_dir: Path,
) -> Path:
    """
    Перевіряє цілісність ZIP (testzip() is None), безпечно розпаковує у stage_dir,
    знаходить корінь із YoinkDL.exe та прибирає зі stage файли з UPDATE_PRESERVE_FILES,
    щоб гарантовано не перезаписати конфігурацію і зовнішні утиліти користувача.
    """
    if not zip_path.is_file() or not zipfile.is_zipfile(zip_path):
        raise ValueError("Завантажений файл не є коректним ZIP-архівом.")

    if stage_dir.exists():
        shutil.rmtree(stage_dir, ignore_errors=True)
    stage_dir.mkdir(parents=True, exist_ok=True)
    stage_resolved = stage_dir.resolve()

    with zipfile.ZipFile(zip_path, "r") as zf:
        corrupt_member = zf.testzip()
        if corrupt_member is not None:
            raise ValueError(f"Архів оновлення пошкоджено ({corrupt_member}).")
        for member in zf.infolist():
            rel_parts = Path(member.filename).parts
            if ".." in rel_parts or member.filename.startswith(("/", "\\")):
                raise ValueError(f"Небезпечний шлях в архіві: {member.filename}")
            dest_check = (stage_resolved / member.filename).resolve()
            if stage_resolved not in dest_check.parents and dest_check != stage_resolved:
                raise ValueError(f"Вихід за межі тимчасової папки: {member.filename}")
        zf.extractall(stage_resolved)

    payload_root: Path | None = None
    if (stage_resolved / "YoinkDL.exe").is_file():
        payload_root = stage_resolved
    elif (stage_resolved / "YoinkDL" / "YoinkDL.exe").is_file():
        payload_root = stage_resolved / "YoinkDL"
    else:
        for child in stage_resolved.iterdir():
            if child.is_dir() and (child / "YoinkDL.exe").is_file():
                payload_root = child
                break

    if payload_root is None or not (payload_root / "YoinkDL.exe").is_file():
        raise ValueError("В архіві оновлення не знайдено YoinkDL.exe.")

    always_strip = {"config.json", "history.json", "debug.log", "yoinkdl_native_host.json", "cookies.txt"}
    for fname in always_strip:
        cand = payload_root / fname
        if cand.is_file():
            cand.unlink(missing_ok=True)

    for preserve_name in UPDATE_PRESERVE_FILES:
        if (target_app_dir / preserve_name).exists():
            cand = payload_root / preserve_name
            if cand.is_file():
                cand.unlink(missing_ok=True)

    return payload_root


def _escape_bat_percent(value: str) -> str:
    """Escape literal '%' as '%%' for safe use inside cmd.exe .bat `set` lines (with DelayedExpansion disabled)."""
    return str(value).replace("%", "%%")


def build_apply_update_bat_script(
    old_pid: int,
    stage_dir: Path,
    payload_root: Path,
    target_app_dir: Path,
    zip_path: Path | None = None,
    *,
    relaunch: bool = True,
    kill_host: bool = True,
) -> str:
    """Генерує від'єднаний Windows .bat скрипт безпечного самооновлення (UTF-8 без BOM)."""
    excl_list = " ".join(sorted(UPDATE_PRESERVE_FILES | {"debug.log", "cookies.txt"}))
    stage_s = _escape_bat_percent(str(stage_dir.resolve()))
    payload_s = _escape_bat_percent(str(payload_root.resolve()))
    app_s = _escape_bat_percent(str(target_app_dir.resolve()))
    zip_s = _escape_bat_percent(str(zip_path.resolve())) if zip_path is not None else ""
    lines = [
        "@echo off",
        "chcp 65001 >nul",
        "setlocal EnableExtensions DisableDelayedExpansion",
        f'set "OLD_PID={int(old_pid)}"',
        f'set "STAGE_DIR={stage_s}"',
        f'set "PAYLOAD_ROOT={payload_s}"',
        f'set "APP_DIR={app_s}"',
        f'set "ZIP_FILE={zip_s}"',
        "",
        'if "%OLD_PID%" NEQ "0" (',
        "    for /L %%I in (1,1,8) do (",
        '        tasklist /FI "PID eq %OLD_PID%" /NH 2>nul | findstr /C:"%OLD_PID%" >nul',
        "        if errorlevel 1 goto :pid_done",
        "        ping 127.0.0.1 -n 2 >nul",
        "    )",
        '    taskkill /F /T /PID %OLD_PID% >nul 2>&1',
        "    ping 127.0.0.1 -n 2 >nul",
        ")",
        ":pid_done",
    ]
    if kill_host:
        lines.extend(
            [
                "taskkill /F /IM yoinkdl_host.exe >nul 2>&1",
                "if not errorlevel 1 ping 127.0.0.1 -n 2 >nul",
            ]
        )
    lines.extend(
        [
            f'robocopy "%PAYLOAD_ROOT%" "%APP_DIR%" /E /IS /IT /IM /R:8 /W:1 /NFL /NDL /NJH /NJS /NP /XD "_internal" "browser_extension" /XF {excl_list} >nul',
            'if exist "%PAYLOAD_ROOT%\\_internal" (',
            '    robocopy "%PAYLOAD_ROOT%\\_internal" "%APP_DIR%\\_internal" /MIR /IS /IT /IM /R:3 /W:1 /NFL /NDL /NJH /NJS /NP >nul',
            ")",
            'if exist "%PAYLOAD_ROOT%\\browser_extension" (',
            '    robocopy "%PAYLOAD_ROOT%\\browser_extension" "%APP_DIR%\\browser_extension" /MIR /IS /IT /IM /R:3 /W:1 /NFL /NDL /NJH /NJS /NP >nul',
            ")",
        ]
    )
    if relaunch:
        lines.extend(
            [
                'if exist "%APP_DIR%\\YoinkDL.exe" (',
                '    cd /d "%APP_DIR%"',
                '    explorer.exe "%APP_DIR%\\YoinkDL.exe"',
                ")",
            ]
        )
    lines.extend(
        [
            'if exist "%STAGE_DIR%" rmdir /S /Q "%STAGE_DIR%" >nul 2>&1',
            'if not "%ZIP_FILE%"=="" if exist "%ZIP_FILE%" del /F /Q "%ZIP_FILE%" >nul 2>&1',
            '(goto) 2>nul & del /F /Q "%~f0"',
            "",
        ]
    )
    return "\r\n".join(lines)

class Win32TrayController:
    """Нативний контролер іконки в системному треї Windows (Shell_NotifyIconW через ctypes без сторонніх пакетів)."""

    WM_DESTROY = 0x0002
    WM_CLOSE = 0x0010
    WM_QUIT = 0x0012
    WM_NULL = 0x0000
    WM_USER = 0x0400
    WM_TRAYICON = WM_USER + 44
    WM_LBUTTONUP = 0x0202
    WM_LBUTTONDBLCLK = 0x0203
    WM_RBUTTONUP = 0x0205
    WM_CONTEXTMENU = 0x007B

    NIM_ADD = 0x00000000
    NIM_MODIFY = 0x00000001
    NIM_DELETE = 0x00000002
    NIF_MESSAGE = 0x00000001
    NIF_ICON = 0x00000002
    NIF_TIP = 0x00000004

    MF_STRING = 0x00000000
    MF_SEPARATOR = 0x00000800
    TPM_LEFTALIGN = 0x0000
    TPM_BOTTOMALIGN = 0x0020
    TPM_RIGHTBUTTON = 0x0002
    TPM_RETURNCMD = 0x0100
    TPM_NONOTIFY = 0x0080

    IMAGE_ICON = 1
    LR_LOADFROMFILE = 0x0010
    SM_CXSMICON = 49
    SM_CYSMICON = 50
    IDI_APPLICATION = 32512

    ID_OPEN = 1001
    ID_PASTE_OPEN = 1002
    ID_EXIT = 1003

    def __init__(
        self,
        ico_path: Path,
        tooltip: str,
        on_open: Callable[[], None],
        on_paste_open: Callable[[], None],
        on_exit: Callable[[], None],
    ) -> None:
        self.ico_path = ico_path
        self.tooltip = tooltip[:120]
        self.on_open = on_open
        self.on_paste_open = on_paste_open
        self.on_exit = on_exit
        self._hwnd: int = 0
        self._hicon: int = 0
        self._owns_icon: bool = False
        self._thread: threading.Thread | None = None
        self._ready = threading.Event()
        self._stopping = False
        self._wndproc_ref: Any = None
        self._nid_data: Any = None
        self._nid_lock = threading.Lock()
        self._msg_taskbar_created: int = 0

    def remove_icon_sync(self) -> None:
        """Synchronously delete tray icon (< 1 ms) to prevent ghost icons before os._exit(0)."""
        if sys.platform != "win32":
            return
        with self._nid_lock:
            nid = self._nid_data
            self._nid_data = None
        if nid is not None:
            try:
                ctypes.windll.shell32.Shell_NotifyIconW(self.NIM_DELETE, ctypes.byref(nid))
            except Exception:
                pass

    def start(self) -> None:
        if sys.platform != "win32":
            return
        if self._thread is not None and self._thread.is_alive():
            return
        self._stopping = False
        self._ready.clear()
        self._thread = threading.Thread(target=self._win32_loop, name="YoinkTrayThread", daemon=True)
        self._thread.start()
        self._ready.wait(timeout=1.5)

    def stop(self) -> None:
        if sys.platform != "win32":
            return
        self._stopping = True
        self.remove_icon_sync()
        hwnd = self._hwnd
        if hwnd:
            try:
                ctypes.windll.user32.PostMessageW(wintypes.HWND(hwnd), self.WM_CLOSE, 0, 0)
            except Exception:
                pass
        if self._thread is not None and self._thread.is_alive():
            self._thread.join(timeout=1.2)
        self._hwnd = 0

    def _win32_loop(self) -> None:
        user32 = ctypes.windll.user32
        shell32 = ctypes.windll.shell32
        kernel32 = ctypes.windll.kernel32

        LRESULT = ctypes.c_ssize_t
        WNDPROC = ctypes.WINFUNCTYPE(
            LRESULT, wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM
        )
        user32.DefWindowProcW.argtypes = [
            wintypes.HWND,
            wintypes.UINT,
            wintypes.WPARAM,
            wintypes.LPARAM,
        ]
        user32.DefWindowProcW.restype = LRESULT
        kernel32.GetModuleHandleW.argtypes = [wintypes.LPCWSTR]
        kernel32.GetModuleHandleW.restype = wintypes.HMODULE
        user32.CreateWindowExW.argtypes = [
            wintypes.DWORD,
            wintypes.LPCWSTR,
            wintypes.LPCWSTR,
            wintypes.DWORD,
            ctypes.c_int,
            ctypes.c_int,
            ctypes.c_int,
            ctypes.c_int,
            wintypes.HWND,
            wintypes.HMENU,
            wintypes.HINSTANCE,
            wintypes.LPVOID,
        ]
        user32.CreateWindowExW.restype = wintypes.HWND
        user32.DestroyWindow.argtypes = [wintypes.HWND]
        user32.DestroyWindow.restype = wintypes.BOOL
        user32.PostMessageW.argtypes = [
            wintypes.HWND,
            wintypes.UINT,
            wintypes.WPARAM,
            wintypes.LPARAM,
        ]
        user32.PostMessageW.restype = wintypes.BOOL
        user32.CreatePopupMenu.argtypes = []
        user32.CreatePopupMenu.restype = wintypes.HMENU
        user32.AppendMenuW.argtypes = [
            wintypes.HMENU,
            wintypes.UINT,
            ctypes.c_size_t,
            wintypes.LPCWSTR,
        ]
        user32.AppendMenuW.restype = wintypes.BOOL
        user32.TrackPopupMenu.argtypes = [
            wintypes.HMENU,
            wintypes.UINT,
            ctypes.c_int,
            ctypes.c_int,
            ctypes.c_int,
            wintypes.HWND,
            wintypes.LPVOID,
        ]
        user32.TrackPopupMenu.restype = wintypes.BOOL
        user32.DestroyMenu.argtypes = [wintypes.HMENU]
        user32.DestroyMenu.restype = wintypes.BOOL
        user32.SetForegroundWindow.argtypes = [wintypes.HWND]
        user32.SetForegroundWindow.restype = wintypes.BOOL
        user32.DestroyIcon.argtypes = [wintypes.HICON]
        user32.DestroyIcon.restype = wintypes.BOOL
        user32.UnregisterClassW.argtypes = [wintypes.LPCWSTR, wintypes.HINSTANCE]
        user32.UnregisterClassW.restype = wintypes.BOOL
        user32.LoadIconW.argtypes = [wintypes.HINSTANCE, ctypes.c_void_p]
        user32.LoadIconW.restype = wintypes.HICON
        shell32.Shell_NotifyIconW.argtypes = [wintypes.DWORD, ctypes.c_void_p]
        shell32.Shell_NotifyIconW.restype = wintypes.BOOL

        class WNDCLASSEXW(ctypes.Structure):
            _fields_ = [
                ("cbSize", wintypes.UINT),
                ("style", wintypes.UINT),
                ("lpfnWndProc", WNDPROC),
                ("cbClsExtra", ctypes.c_int),
                ("cbWndExtra", ctypes.c_int),
                ("hInstance", wintypes.HINSTANCE),
                ("hIcon", wintypes.HICON),
                ("hCursor", wintypes.HANDLE),
                ("hbrBackground", wintypes.HBRUSH),
                ("lpszMenuName", wintypes.LPCWSTR),
                ("lpszClassName", wintypes.LPCWSTR),
                ("hIconSm", wintypes.HICON),
            ]

        class NOTIFYICONDATAW(ctypes.Structure):
            _fields_ = [
                ("cbSize", wintypes.DWORD),
                ("hWnd", wintypes.HWND),
                ("uID", wintypes.UINT),
                ("uFlags", wintypes.UINT),
                ("uCallbackMessage", wintypes.UINT),
                ("hIcon", wintypes.HICON),
                ("szTip", wintypes.WCHAR * 128),
                ("dwState", wintypes.DWORD),
                ("dwStateMask", wintypes.DWORD),
                ("szInfo", wintypes.WCHAR * 256),
                ("uTimeoutOrVersion", wintypes.UINT),
                ("szInfoTitle", wintypes.WCHAR * 64),
                ("dwInfoFlags", wintypes.DWORD),
            ]

        self._msg_taskbar_created = int(
            user32.RegisterWindowMessageW("TaskbarCreated") or 0
        )

        def _show_popup_menu(hwnd: int) -> None:
            hmenu = user32.CreatePopupMenu()
            if not hmenu:
                return
            try:
                user32.AppendMenuW(hmenu, self.MF_STRING, self.ID_OPEN, "Відкрити YoinkDL")
                user32.AppendMenuW(
                    hmenu,
                    self.MF_STRING,
                    self.ID_PASTE_OPEN,
                    "Вставити URL із буфера та відкрити",
                )
                user32.AppendMenuW(hmenu, self.MF_SEPARATOR, 0, None)
                user32.AppendMenuW(hmenu, self.MF_STRING, self.ID_EXIT, "Вийти повністю")

                pt = wintypes.POINT()
                user32.GetCursorPos(ctypes.byref(pt))
                user32.SetForegroundWindow(wintypes.HWND(hwnd))
                flags = (
                    self.TPM_LEFTALIGN
                    | self.TPM_BOTTOMALIGN
                    | self.TPM_RIGHTBUTTON
                    | self.TPM_RETURNCMD
                    | self.TPM_NONOTIFY
                )
                cmd = int(
                    user32.TrackPopupMenu(
                        hmenu, flags, pt.x, pt.y, 0, wintypes.HWND(hwnd), None
                    )
                )
                user32.PostMessageW(wintypes.HWND(hwnd), self.WM_NULL, 0, 0)
                if cmd == self.ID_OPEN:
                    self.on_open()
                elif cmd == self.ID_PASTE_OPEN:
                    self.on_paste_open()
                elif cmd == self.ID_EXIT:
                    self.on_exit()
            finally:
                user32.DestroyMenu(hmenu)

        def _wnd_proc(
            hwnd: int, msg: int, wparam: int, lparam: int
        ) -> int:
            if msg == self.WM_TRAYICON:
                ev = lparam & 0xFFFF
                if ev in (self.WM_LBUTTONUP, self.WM_LBUTTONDBLCLK):
                    self.on_open()
                    return 0
                if ev in (self.WM_RBUTTONUP, self.WM_CONTEXTMENU):
                    _show_popup_menu(hwnd)
                    return 0
            elif self._msg_taskbar_created and msg == self._msg_taskbar_created:
                if self._nid_data is not None and not self._stopping:
                    shell32.Shell_NotifyIconW(self.NIM_ADD, ctypes.byref(self._nid_data))
                return 0
            elif msg == self.WM_CLOSE:
                self.remove_icon_sync()
                user32.DestroyWindow(wintypes.HWND(hwnd))
                return 0
            elif msg == self.WM_DESTROY:
                user32.PostQuitMessage(0)
                return 0
            return int(user32.DefWindowProcW(hwnd, msg, wparam, lparam))

        self._wndproc_ref = WNDPROC(_wnd_proc)
        hinst = kernel32.GetModuleHandleW(None)
        cls_name = f"YoinkDLTrayWnd_{os.getpid()}_{id(self)}"

        wc = WNDCLASSEXW()
        wc.cbSize = ctypes.sizeof(WNDCLASSEXW)
        wc.lpfnWndProc = self._wndproc_ref
        wc.hInstance = hinst
        wc.lpszClassName = cls_name
        user32.RegisterClassExW(ctypes.byref(wc))

        hwnd = user32.CreateWindowExW(
            0, cls_name, "YoinkDLTrayHost", 0, 0, 0, 0, 0, None, None, hinst, None
        )
        self._hwnd = int(hwnd or 0)
        if not self._hwnd:
            self._ready.set()
            return

        cx = int(user32.GetSystemMetrics(self.SM_CXSMICON) or 16)
        cy = int(user32.GetSystemMetrics(self.SM_CYSMICON) or 16)
        hicon = 0
        if self.ico_path.is_file():
            user32.LoadImageW.argtypes = [
                wintypes.HINSTANCE,
                wintypes.LPCWSTR,
                wintypes.UINT,
                ctypes.c_int,
                ctypes.c_int,
                wintypes.UINT,
            ]
            user32.LoadImageW.restype = wintypes.HANDLE
            hicon = int(
                user32.LoadImageW(
                    None,
                    str(self.ico_path),
                    self.IMAGE_ICON,
                    cx,
                    cy,
                    self.LR_LOADFROMFILE,
                )
                or 0
            )
            if hicon:
                self._owns_icon = True
        if not hicon:
            hicon = int(user32.LoadIconW(None, ctypes.c_void_p(self.IDI_APPLICATION)) or 0)
        self._hicon = hicon

        nid = NOTIFYICONDATAW()
        nid.cbSize = ctypes.sizeof(NOTIFYICONDATAW)
        nid.hWnd = wintypes.HWND(self._hwnd)
        nid.uID = 1
        nid.uFlags = self.NIF_MESSAGE | self.NIF_ICON | self.NIF_TIP
        nid.uCallbackMessage = self.WM_TRAYICON
        nid.hIcon = wintypes.HICON(self._hicon)
        nid.szTip = self.tooltip
        self._nid_data = nid
        shell32.Shell_NotifyIconW(self.NIM_ADD, ctypes.byref(nid))
        self._ready.set()

        msg_struct = wintypes.MSG()
        while user32.GetMessageW(ctypes.byref(msg_struct), None, 0, 0) > 0:
            user32.TranslateMessage(ctypes.byref(msg_struct))
            user32.DispatchMessageW(ctypes.byref(msg_struct))

        if self._nid_data is not None:
            shell32.Shell_NotifyIconW(self.NIM_DELETE, ctypes.byref(self._nid_data))
            self._nid_data = None
        if self._owns_icon and self._hicon:
            user32.DestroyIcon(wintypes.HICON(self._hicon))
            self._hicon = 0
        user32.UnregisterClassW(cls_name, hinst)



def get_default_config() -> dict[str, Any]:
    """Повертає словник конфігурації за замовчуванням із 100% сумісністю ключів v9.1."""
    return {
        "output_dir": get_default_downloads_dir(),
        "mode": MODE_VIDEO,
        "quality": QUALITY_BEST,
        "audio_quality": AUDIO_Q_MP3_320,
        "mute_audio": False,
        "overwrite": False,
        "playlist": False,
        "clip_output_mode": CLIP_OUT_MP4,
        "cookies_browser": COOKIES_NONE,
        "cookies_file": "",
        "filename_template": TEMPLATE_TITLE,
        "speed_limit": SPEED_UNLIMITED,
        "parallel_downloads": "1",
        "sound_finish": True,
        "auto_copy_clipboard": False,
        "clean_filenames": False,
        "sponsorblock": False,
        "gpu_accel": True,
        "fast_cut": False,
        "close_to_tray": False,
        "extra_extension_id": "",
        "log_collapsed": False,
        "window_width": 980,
        "window_height": 820,
        "window_maximized": False,
        "window_x": None,
        "window_y": None,
    }


def normalize_loaded_config(raw: dict[str, Any]) -> dict[str, Any]:
    """Мігрує та валідує завантажений config.json (сумісність із v7.x–v9.1)."""
    cfg = get_default_config()
    if not isinstance(raw, dict):
        return cfg

    saved_dir = raw.get("output_dir")
    if isinstance(saved_dir, str) and saved_dir.strip():
        cfg["output_dir"] = saved_dir.strip()

    saved_mode = raw.get("mode")
    if saved_mode in (MODE_AUDIO_MP3, MODE_AUDIO_M4A):
        cfg["mode"] = MODE_AUDIO
        cfg["audio_quality"] = AUDIO_Q_M4A if saved_mode == MODE_AUDIO_M4A else AUDIO_Q_MP3_320
    elif saved_mode in ALL_MODES:
        cfg["mode"] = saved_mode

    saved_aq = raw.get("audio_quality")
    if saved_aq in AUDIO_QUALITY_OPTIONS:
        cfg["audio_quality"] = saved_aq

    saved_q = raw.get("quality")
    if saved_q == "Найкраща":
        saved_q = QUALITY_BEST
    if saved_q in QUALITY_OPTIONS:
        cfg["quality"] = saved_q

    saved_clip_out = raw.get("clip_output_mode")
    if saved_clip_out in CLIP_OUT_OPTIONS:
        cfg["clip_output_mode"] = saved_clip_out

    saved_cookies = raw.get("cookies_browser")
    if saved_cookies in COOKIES_OPTIONS:
        cfg["cookies_browser"] = saved_cookies

    saved_cfile = raw.get("cookies_file")
    if isinstance(saved_cfile, str) and saved_cfile.strip() and os.path.isfile(saved_cfile.strip()):
        cfg["cookies_file"] = saved_cfile.strip()

    saved_tmpl = raw.get("filename_template")
    if saved_tmpl in TEMPLATE_OPTIONS:
        cfg["filename_template"] = saved_tmpl

    saved_speed = raw.get("speed_limit")
    if saved_speed in SPEED_OPTIONS:
        cfg["speed_limit"] = saved_speed

    saved_par = str(raw.get("parallel_downloads", ""))
    if saved_par in PARALLEL_OPTIONS:
        cfg["parallel_downloads"] = saved_par

    for bkey in (
        "mute_audio",
        "overwrite",
        "playlist",
        "sound_finish",
        "auto_copy_clipboard",
        "clean_filenames",
        "sponsorblock",
        "gpu_accel",
        "fast_cut",
        "close_to_tray",
        "log_collapsed",
        "window_maximized",
    ):
        if isinstance(raw.get(bkey), bool):
            cfg[bkey] = raw[bkey]

    extra_id = raw.get("extra_extension_id")
    if isinstance(extra_id, str):
        cfg["extra_extension_id"] = extra_id.strip()

    for ikey, lo, hi in (
        ("window_width", 760, 3840),
        ("window_height", 620, 2160),
    ):
        val = raw.get(ikey)
        if isinstance(val, int) and lo <= val <= hi:
            cfg[ikey] = val

    for pos_key in ("window_x", "window_y"):
        val = raw.get(pos_key)
        if isinstance(val, int) and -4000 <= val <= 8000:
            cfg[pos_key] = val

    return cfg


class LocalIPCServer:
    """
    Легкий локальний HTTP-міст строго на 127.0.0.1 для Single-Instance та зв'язку з yoinkdl_host.exe.
    Повністю відв'язаний від GUI — працює через передані колбеки.
    """

    def __init__(
        self,
        *,
        get_status: Callable[[], dict[str, Any]],
        on_focus: Callable[[], None],
        on_open_url: Callable[[str, str], None],
        on_add_to_queue: Callable[[str, str], int],
        on_reload_history: Callable[[], None],
        debug_log_fn: Callable[[str, str], None] | None = None,
    ) -> None:
        self._get_status = get_status
        self._on_focus = on_focus
        self._on_open_url = on_open_url
        self._on_add_to_queue = on_add_to_queue
        self._on_reload_history = on_reload_history
        self._debug_log_fn = debug_log_fn
        self.token = secrets.token_hex(24)
        self.port: int = 0
        self._server: http.server.ThreadingHTTPServer | None = None
        self._thread: threading.Thread | None = None

    def start(self) -> None:
        parent_ipc = self

        class _Handler(http.server.BaseHTTPRequestHandler):
            def log_message(self, format: str, *args: Any) -> None:
                return

            def _send_json(self, code: int, body: dict[str, Any]) -> None:
                raw = json.dumps(body, ensure_ascii=False).encode("utf-8")
                self.send_response(code)
                self.send_header("Content-Type", "application/json; charset=utf-8")
                self.send_header("Content-Length", str(len(raw)))
                self.end_headers()
                self.wfile.write(raw)

            def _check_auth(self) -> bool:
                tok = self.headers.get("X-Yoink-Token", "")
                if not secrets.compare_digest(tok, parent_ipc.token):
                    self._send_json(403, {"ok": False, "error": "Forbidden"})
                    return False
                return True

            def _read_body_json(self) -> dict[str, Any]:
                try:
                    n = int(self.headers.get("Content-Length") or 0)
                    if n <= 0 or n > 65536:
                        return {}
                    raw = self.rfile.read(n).decode("utf-8", errors="replace")
                    parsed = json.loads(raw)
                    return parsed if isinstance(parsed, dict) else {}
                except Exception:
                    return {}

            def do_GET(self) -> None:
                if not self._check_auth():
                    return
                if self.path == "/ping":
                    st = parent_ipc._get_status()
                    self._send_json(
                        200,
                        {
                            "ok": True,
                            "pid": os.getpid(),
                            "version": APP_VERSION,
                            "hidden_in_tray": bool(st.get("hidden_in_tray", False)),
                            "is_downloading": bool(st.get("is_downloading", False)),
                        },
                    )
                    return
                self._send_json(404, {"ok": False, "error": "Not found"})

            def do_POST(self) -> None:
                if not self._check_auth():
                    return
                data = self._read_body_json()
                if self.path == "/focus":
                    parent_ipc._on_focus()
                    self._send_json(200, {"ok": True})
                    return
                if self.path == "/open_url":
                    url = str(data.get("url") or "").strip()
                    mode_str = str(data.get("mode") or "").strip()
                    parent_ipc._on_open_url(url, mode_str)
                    self._send_json(200, {"ok": True})
                    return
                if self.path == "/add_to_queue":
                    url = str(data.get("url") or "").strip()
                    mode_str = str(data.get("mode") or "video").strip()
                    q_cnt = parent_ipc._on_add_to_queue(url, mode_str)
                    self._send_json(200, {"ok": True, "queue_count": q_cnt})
                    return
                if self.path == "/reload_history":
                    parent_ipc._on_reload_history()
                    self._send_json(200, {"ok": True})
                    return
                self._send_json(404, {"ok": False, "error": "Not found"})

        try:
            srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), _Handler)
            self._server = srv
            self.port = int(srv.server_address[1])
            ipc_file = get_ipc_runtime_path()
            tmp_ipc = ipc_file.with_suffix(".tmp")
            tmp_ipc.write_text(
                json.dumps(
                    {
                        "pid": os.getpid(),
                        "port": self.port,
                        "token": self.token,
                        "version": APP_VERSION,
                        "started_at": time.time(),
                    },
                    indent=2,
                ),
                encoding="utf-8",
            )
            safe_atomic_replace(tmp_ipc, ipc_file)
            self._thread = threading.Thread(
                target=srv.serve_forever, name="YoinkIPCServer", daemon=True
            )
            self._thread.start()
        except Exception as exc:
            if self._debug_log_fn is not None:
                self._debug_log_fn("IPC_ERR", f"Не вдалося запустити локальний IPC-міст: {exc}")

    def stop(self) -> None:
        ipc_file = get_ipc_runtime_path()
        try:
            if ipc_file.is_file():
                meta = json.loads(ipc_file.read_text(encoding="utf-8"))
                if int(meta.get("pid") or 0) == os.getpid():
                    ipc_file.unlink(missing_ok=True)
        except Exception:
            pass
        srv = self._server
        self._server = None
        if srv is not None:
            try:
                srv.shutdown()
                srv.server_close()
            except Exception:
                pass


def parse_cli_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(add_help=False)
    parser.add_argument("--minimized-tray", action="store_true", default=False)
    parser.add_argument("--open-url", type=str, default="")
    parser.add_argument("--queue-url", type=str, default="")
    parser.add_argument("--mode", type=str, default="")
    parser.add_argument("--ignore-pid", type=int, default=0)
    args, _ = parser.parse_known_args(argv)
    return args


# ----------------------------------------------------------------------
# Headless-движок YoinkEngine (уся бізнес-логіка v9.1 → v10.0 без GUI)
# ----------------------------------------------------------------------
class YoinkEngine:
    """
    Повністю автономний headless-движок YoinkDL (0 імпортів tkinter/customtkinter/webview).
    Керує конфігурацією, історією, інспекцією, розкадровкою, ffplay, чергами,
    локальною обробкою FFmpeg, gallery-dl, Suno, оновленнями та життєвим циклом процесів.
    """

    def __init__(
        self,
        emit_cb: Callable[[str, dict[str, Any]], None] | None = None,
    ) -> None:
        self._emit_cb = emit_cb
        self._closing = False
        self._hidden_in_tray = False
        self._session_start_time = time.time()
        self._debug_log_lock = threading.Lock()
        self._proc_lock = threading.Lock()
        self._preview_cache_lock = threading.Lock()
        self._state_lock = threading.Lock()

        # Конфігурація та історія
        self.config: dict[str, Any] = get_default_config()
        self.history_items: list[dict[str, Any]] = []
        self.load_config()
        self.load_history()

        # Стан інструментів
        self.ffmpeg_path: str | None = None
        self.ffprobe_path: str | None = None
        self.ffplay_path: str | None = None
        self.deno_path: str | None = None
        self._detected_hw_encoder: str | None = None
        self._hw_probe_started = False
        self._impersonate_chrome_supported: bool | None = None

        # Стан активних операцій
        self.is_downloading = False
        self.is_updating = False
        self.is_bootstrapping_ytdlp = False
        self.is_inspecting = False
        self.cancel_requested = False
        self.cancel_event = threading.Event()
        self._update_cancel_event = threading.Event()
        self._is_installing_update = False
        self._manual_update_checking = False

        # Процеси та кеші
        self.current_process: subprocess.Popen | None = None
        self.active_processes: set[subprocess.Popen] = set()
        self.preview_processes: set[subprocess.Popen] = set()
        self.ffplay_process: subprocess.Popen | None = None
        self.ffplay_pipe_process: subprocess.Popen | None = None
        self._session_output_dirs: set[str] = set()
        self._temp_preview_files: set[Path] = set()
        self._preview_cache_map: dict[str, str] = {}

        # Лічильники поколінь (захист від гонок)
        self._inspect_req_id = 0
        self._filmstrip_gen_id = 0
        self._thumb_req_id = 0
        self._ffplay_req_id = 0
        self._ffplay_active = False

        # Кеш інспекції та потоків
        self.last_preview_info: dict[str, Any] | None = None
        self._currently_inspecting_url: str | None = None
        self._last_inspected_url: str | None = None
        self.cached_stream_webpage_url: str | None = None
        self.cached_video_stream_url: str | None = None
        self.cached_audio_stream_url: str | None = None
        self.cached_video_has_audio = False
        self.cached_http_headers: dict[str, str] = {}
        self.preview_duration: float = 0.0

        # Завантаження, черга, прогрес, оновлення
        self.last_downloaded_file: str | None = None
        self.download_queue: list[QueueItem] = []
        self._queue_id_counter = 0
        self._playlist_current_idx = 0
        self._playlist_total_count = 0
        self._last_download_warning = ""
        self._last_download_err_badge = ""
        self._last_progress_emit_ts = 0.0
        self._latest_update_info: ReleaseUpdateInfo | None = None

    # ------------------------------------------------------------------
    # Події та логування
    # ------------------------------------------------------------------
    def set_emitter(self, emit_cb: Callable[[str, dict[str, Any]], None] | None) -> None:
        self._emit_cb = emit_cb

    def _emit(self, event_type: str, payload: dict[str, Any]) -> None:
        if self._closing or self._emit_cb is None:
            return
        try:
            self._emit_cb(event_type, payload)
        except Exception:
            pass

    def _debug_log(self, stage: str, detail: str = "", *, also_ui: bool = False) -> None:
        ts = datetime.now().strftime("%Y-%m-%d %H:%M:%S.%f")[:-3]
        tid = threading.get_ident()
        safe_detail = mask_sensitive_log_text(detail)
        line = f"[{ts}] [tid={tid}] [{stage}] {safe_detail}\n"
        try:
            with self._debug_log_lock:
                with get_debug_log_path().open("a", encoding="utf-8", errors="replace") as f:
                    f.write(line)
        except Exception:
            pass
        if also_ui and not self._closing:
            self._log(f"[{stage}] {safe_detail}")

    def _log(self, text: str) -> None:
        s = str(text or "").rstrip()
        if not s:
            return
        self._emit("log", {"text": s, "is_error": is_log_error_message(s)})

    def _set_status(self, text: str, tone: str = "text") -> None:
        self._emit("status", {"text": text, "tone": tone})

    def _emit_busy(self) -> None:
        busy = bool(self.is_downloading or self.is_updating or self.is_bootstrapping_ytdlp)
        self._emit(
            "busy",
            {
                "busy": busy,
                "downloading": self.is_downloading,
                "updating": self.is_updating,
                "bootstrapping": self.is_bootstrapping_ytdlp,
            },
        )

    def _emit_progress(
        self,
        percent: float,
        *,
        indeterminate: bool = False,
        stats: str = "",
        force: bool = False,
    ) -> None:
        now = time.monotonic()
        if not force and not indeterminate and 0.0 < percent < 99.5 and (now - self._last_progress_emit_ts) < 0.055:
            return
        self._last_progress_emit_ts = now
        self._emit(
            "progress",
            {
                "percent": round(max(0.0, min(100.0, float(percent))), 1),
                "indeterminate": indeterminate,
                "stats": stats,
                "playlist_idx": self._playlist_current_idx,
                "playlist_total": self._playlist_total_count,
            },
        )

    def _emit_queue(self) -> None:
        self._emit("queue_updated", {"items": [it.to_ui_dict() for it in self.download_queue]})

    def _emit_history(self) -> None:
        self._emit("history_updated", {"items": list(self.history_items)})

    def _enable_post_download(self, filepath: str) -> None:
        self.last_downloaded_file = filepath
        self._emit(
            "post_download",
            {"enabled": True, "filepath": filepath, "filename": Path(filepath).name},
        )

    def _disable_post_download(self) -> None:
        self.last_downloaded_file = None
        self._emit("post_download", {"enabled": False, "filepath": "", "filename": ""})

    # ------------------------------------------------------------------
    # Конфігурація (config.json) та Історія (history.json)
    # ------------------------------------------------------------------
    def load_config(self) -> dict[str, Any]:
        cfg_path = get_config_path()
        if cfg_path.is_file():
            try:
                raw = json.loads(cfg_path.read_text(encoding="utf-8"))
                self.config = normalize_loaded_config(raw)
                return dict(self.config)
            except Exception as exc:
                self._debug_log("CONFIG_ERR", f"Помилка читання config.json: {exc}")
        self.config = get_default_config()
        return dict(self.config)

    def save_config(self, updates: dict[str, Any] | None = None) -> dict[str, Any]:
        if isinstance(updates, dict):
            merged = dict(self.config)
            merged.update(updates)
            self.config = normalize_loaded_config(merged)
        try:
            cfg_path = get_config_path()
            tmp_cfg = cfg_path.with_suffix(".tmp")
            tmp_cfg.write_text(
                json.dumps(self.config, ensure_ascii=False, indent=2),
                encoding="utf-8",
            )
            safe_atomic_replace(tmp_cfg, cfg_path)
        except Exception as exc:
            self._debug_log("CONFIG_ERR", f"Не вдалося зберегти config.json: {exc}")
        return dict(self.config)

    def reset_config_to_defaults(self) -> dict[str, Any]:
        cfg_path = get_config_path()
        try:
            if cfg_path.is_file():
                cfg_path.unlink(missing_ok=True)
        except OSError:
            pass
        self.config = get_default_config()
        self.save_config()
        self._emit("config_updated", {"config": dict(self.config)})
        self._set_status("Налаштування скинуто до стандартних.", "success")
        self._log("↺ Налаштування скинуто до заводських значень.")
        return dict(self.config)

    def load_history(self) -> list[dict[str, Any]]:
        hist_path = get_history_path()
        if not hist_path.is_file():
            self.history_items = []
            return []
        try:
            raw = json.loads(hist_path.read_text(encoding="utf-8"))
            if isinstance(raw, list):
                self.history_items = [x for x in raw if isinstance(x, dict)][:MAX_HISTORY_ITEMS]
        except Exception:
            self.history_items = []
        return list(self.history_items)

    def save_history(self) -> None:
        try:
            hist_path = get_history_path()
            tmp_h = hist_path.with_suffix(".tmp")
            tmp_h.write_text(
                json.dumps(self.history_items[:MAX_HISTORY_ITEMS], ensure_ascii=False, indent=2),
                encoding="utf-8",
            )
            safe_atomic_replace(tmp_h, hist_path)
        except Exception:
            pass

    def add_to_history(self, title: str, url: str, fmt_badge: str, filepath: str | None) -> None:
        entry = {
            "time": datetime.now().strftime("%d.%m %H:%M"),
            "title": (title or url)[:110],
            "url": url,
            "format": fmt_badge,
            "filepath": filepath or "",
        }
        self.history_items = [e for e in self.history_items if e.get("url") != url]
        self.history_items.insert(0, entry)
        self.history_items = self.history_items[:MAX_HISTORY_ITEMS]
        self.save_history()
        self._emit_history()

    def clear_history(self) -> list[dict[str, Any]]:
        self.history_items = []
        self.save_history()
        self._emit_history()
        return []

    def get_initial_state(self) -> dict[str, Any]:
        return {
            "app_name": APP_NAME,
            "app_version": APP_VERSION,
            "github_repo": GITHUB_REPO,
            "github_repo_url": GITHUB_REPO_URL,
            "winget_ffmpeg_cmd": WINGET_FFMPEG_CMD,
            "config": dict(self.config),
            "history": list(self.history_items),
            "queue": [it.to_ui_dict() for it in self.download_queue],
            "ffmpeg": self._get_ffmpeg_status_dict(),
            "native_host": self.get_native_host_status(),
            "last_downloaded_file": self.last_downloaded_file or "",
            "update_info": self._release_info_to_dict(self._latest_update_info) if self._latest_update_info else None,
            "is_frozen": bool(getattr(sys, "frozen", False)),
            "options": {
                "modes": ALL_MODES,
                "mode_video": MODE_VIDEO,
                "mode_audio": MODE_AUDIO,
                "video_qualities": QUALITY_OPTIONS,
                "quality_steps": QUALITY_STEPS,
                "audio_qualities": AUDIO_QUALITY_OPTIONS,
                "clip_outputs": CLIP_OUT_OPTIONS,
                "cookies": COOKIES_OPTIONS,
                "templates": TEMPLATE_OPTIONS,
                "speeds": SPEED_OPTIONS,
                "parallels": PARALLEL_OPTIONS,
            },
        }

    # ------------------------------------------------------------------
    # Старт, інструменти FFmpeg / GPU / yt-dlp та обслуговування
    # ------------------------------------------------------------------
    def _get_ffmpeg_status_dict(self) -> dict[str, Any]:
        return {
            "found": bool(self.ffmpeg_path),
            "path": self.ffmpeg_path or "",
            "ffprobe": self.ffprobe_path or "",
            "ffplay": self.ffplay_path or "",
            "deno": self.deno_path or "",
            "hw_encoder": self._detected_hw_encoder or "",
        }

    def check_ffmpeg_tools(self) -> dict[str, Any]:
        self.ffmpeg_path = find_ffmpeg()
        self.ffprobe_path = find_ffprobe()
        self.ffplay_path = find_ffplay()
        deno_p = find_deno_exe()
        self.deno_path = str(deno_p) if deno_p else None
        status = self._get_ffmpeg_status_dict()
        self._emit("ffmpeg_status", status)
        if self.ffmpeg_path:
            self._log(f"FFmpeg знайдено: {self.ffmpeg_path}")
            if self.ffprobe_path:
                self._log(f"FFprobe знайдено: {self.ffprobe_path}")
            if self.ffplay_path:
                self._log(f"FFplay знайдено: {self.ffplay_path}")
            if self.deno_path:
                self._log(f"JS-рушій YouTube (deno.exe): {self.deno_path}")
            self.start_hw_encoder_probe()
        else:
            self._log(f"УВАГА: FFmpeg не знайдено. Встановіть командою: {WINGET_FFMPEG_CMD}")
        return status

    def start_hw_encoder_probe(self, force: bool = False, announce_toggle: bool = False) -> None:
        if not force and self._hw_probe_started:
            return
        ffmpeg_exe = self.ffmpeg_path or find_ffmpeg()
        if not ffmpeg_exe:
            if announce_toggle:
                self._log("Апаратний GPU не знайдено (FFmpeg відсутній), буде використано CPU libx264")
            return
        self.ffmpeg_path = ffmpeg_exe
        self._hw_probe_started = True

        def _worker() -> None:
            enc = detect_ffmpeg_hw_encoder(ffmpeg_exe, debug_log_fn=self._debug_log)
            self._detected_hw_encoder = enc
            self._emit("ffmpeg_status", self._get_ffmpeg_status_dict())
            if announce_toggle:
                if enc != "libx264":
                    self._log(f"Апаратне прискорення GPU увімкнено ({enc})")
                else:
                    self._log("Апаратний GPU не знайдено, буде використано CPU libx264")
            else:
                label_map = {
                    "h264_nvenc": "NVIDIA NVENC (h264_nvenc)",
                    "h264_qsv": "Intel QuickSync (h264_qsv)",
                    "h264_amf": "AMD AMF (h264_amf)",
                    "libx264": "CPU (libx264 — апаратний GPU не знайдено)",
                }
                self._log(f"Апаратне прискорення FFmpeg: {label_map.get(enc, enc)}")

        threading.Thread(target=_worker, daemon=True).start()

    def toggle_gpu(self, enabled: bool) -> None:
        self.save_config({"gpu_accel": bool(enabled)})
        if enabled:
            enc = self._detected_hw_encoder
            if enc and enc != "libx264":
                self._log(f"Апаратне прискорення GPU увімкнено ({enc})")
            else:
                self._log("Перевірка доступних GPU-кодеків FFmpeg...")
                self.start_hw_encoder_probe(force=True, announce_toggle=True)
        else:
            self._log("Апаратне прискорення GPU вимкнено (буде використано CPU libx264)")

    def _get_active_video_encoder(self, use_gpu: bool) -> str:
        if not use_gpu:
            return "libx264"
        if self._detected_hw_encoder is None and self.ffmpeg_path:
            self._detected_hw_encoder = detect_ffmpeg_hw_encoder(
                self.ffmpeg_path, debug_log_fn=self._debug_log
            )
        return self._detected_hw_encoder or "libx264"

    def run_startup_tasks(self) -> None:
        """Запускається один раз після готовності UI."""
        self.check_ffmpeg_tools()
        ytdlp_exe = find_ytdlp_exe()
        if ytdlp_exe is not None:
            self._log(f"yt-dlp.exe знайдено: {ytdlp_exe}")
        else:
            self._start_ytdlp_bootstrap(on_ready=None)

        extra_id = str(self.config.get("extra_extension_id") or "").strip()
        threading.Thread(target=self._startup_maintenance_worker, args=(extra_id,), daemon=True).start()
        threading.Thread(target=self._silent_update_check_delayed, daemon=True).start()

    def _startup_maintenance_worker(self, extra_ext_id: str) -> None:
        try:
            removed = cleanup_orphan_temp_files(debug_log_fn=self._debug_log)
            if removed > 0:
                self._debug_log("CLEANUP", f"Автоприбирання %TEMP% на старті: видалено {removed} файл(ів)")
        except Exception:
            pass
        try:
            synced = auto_sync_native_host_if_registered(extra_ext_id)
            if synced:
                self._debug_log("NATIVE_HOST", "Маніфест Native Host автоматично синхронізовано")
        except Exception:
            pass

    def _start_ytdlp_bootstrap(self, on_ready: Callable[[], None] | None) -> None:
        if self.is_bootstrapping_ytdlp:
            return
        self.is_bootstrapping_ytdlp = True
        self._emit_busy()
        self._set_status("Завантаження yt-dlp.exe з GitHub...", "text")
        self._log("yt-dlp.exe не знайдено поруч із програмою — завантаження з GitHub Releases...")
        self._emit_progress(0.0, indeterminate=False, stats="0%", force=True)

        def _worker() -> None:
            ok, msg = self._download_ytdlp_binary()
            self.is_bootstrapping_ytdlp = False
            self._emit_busy()
            if ok:
                self._emit_progress(100.0, indeterminate=False, stats="Готово", force=True)
                self._set_status(msg, "success")
                self._log(f"✓ {msg}")
                if on_ready is not None:
                    on_ready()
            else:
                self._emit_progress(0.0, indeterminate=False, stats="Помилка", force=True)
                self._set_status(msg, "danger")
                self._log(f"✕ {msg}")

        threading.Thread(target=_worker, daemon=True).start()

    def _download_ytdlp_binary(self) -> tuple[bool, str]:
        target = get_ytdlp_exe_path()
        tmp_path = target.with_suffix(".exe.part")
        try:
            req = urllib.request.Request(
                YTDLP_RELEASE_URL,
                headers={"User-Agent": f"{APP_NAME}/{APP_VERSION}"},
            )
            with urllib.request.urlopen(req, timeout=30) as resp:
                total = int(resp.headers.get("Content-Length") or 0)
                downloaded = 0
                with tmp_path.open("wb") as f:
                    while True:
                        chunk = resp.read(65536)
                        if not chunk:
                            break
                        f.write(chunk)
                        downloaded += len(chunk)
                        if total > 0:
                            pct = min(100.0, (downloaded / total) * 100.0)
                            self._emit_progress(pct, stats=f"{pct:.0f}%")
            safe_atomic_replace(tmp_path, target)
            self._impersonate_chrome_supported = None
            return True, f"yt-dlp.exe завантажено: {target}"
        except Exception as exc:
            tmp_path.unlink(missing_ok=True)
            return False, f"Не вдалося завантажити yt-dlp.exe: {exc}"

    # ------------------------------------------------------------------
    # Управління процесами та очищення (ЗАПОБІЖНИК №1)
    # ------------------------------------------------------------------
    def _register_proc(self, proc: subprocess.Popen) -> None:
        with self._proc_lock:
            self.current_process = proc
            self.active_processes.add(proc)

    def _unregister_proc(self, proc: subprocess.Popen) -> None:
        with self._proc_lock:
            self.active_processes.discard(proc)
            if self.current_process is proc:
                self.current_process = next(iter(self.active_processes)) if self.active_processes else None

    def _register_preview_proc(self, proc: subprocess.Popen) -> None:
        with self._proc_lock:
            self.preview_processes.add(proc)

    def _unregister_preview_proc(self, proc: subprocess.Popen) -> None:
        with self._proc_lock:
            self.preview_processes.discard(proc)

    def _kill_all_preview_processes(self) -> None:
        self.stop_preview()
        with self._proc_lock:
            procs = list(self.preview_processes)
            self.preview_processes.clear()
        for p in procs:
            kill_process_tree(p, non_blocking=True)

    def _cleanup_preview_cache_files(self, keep_urls: set[str] | None = None) -> None:
        """Видаляє ВИКЛЮЧНО тимчасові прев'ю-файли у %TEMP% з префіксом yoinkdl_prev_* (ЗАПОБІЖНИК №1)."""
        protected_paths: set[Path] = set()
        if keep_urls:
            clean_keep = {u.strip() for u in keep_urls if u and u.strip()}
            for u in clean_keep:
                mapped = self._preview_cache_map.get(u)
                if mapped:
                    try:
                        protected_paths.add(Path(mapped).resolve())
                    except OSError:
                        protected_paths.add(Path(mapped))
            for cand_stream in (self.cached_video_stream_url, self.cached_audio_stream_url):
                if cand_stream and os.path.isfile(cand_stream):
                    try:
                        protected_paths.add(Path(cand_stream).resolve())
                    except OSError:
                        protected_paths.add(Path(cand_stream))
                elif cand_stream and any(is_suno_url(u) for u in clean_keep):
                    h = hashlib.sha1(cand_stream.encode("utf-8", errors="ignore")).hexdigest()[:12]
                    for ext in (".m4a", ".mp4", ".mp3"):
                        sp = Path(tempfile.gettempdir()) / f"yoinkdl_suno_prev_{os.getpid()}_{h}{ext}"
                        if sp.is_file():
                            try:
                                protected_paths.add(sp.resolve())
                            except OSError:
                                protected_paths.add(sp)

        def _is_protected(p: Path) -> bool:
            if not protected_paths:
                return False
            try:
                return p.resolve() in protected_paths or p in protected_paths
            except OSError:
                return p in protected_paths

        tracked = list(self._temp_preview_files)
        remaining: set[Path] = set()
        for p in tracked:
            if not is_safe_temp_preview_file(p):
                continue
            if _is_protected(p):
                remaining.add(p)
                continue
            try:
                if p.is_file():
                    p.unlink(missing_ok=True)
            except OSError:
                pass
        self._temp_preview_files = remaining

        if keep_urls:
            clean_keep = {u.strip() for u in keep_urls if u and u.strip()}
            self._preview_cache_map = {
                k: v for k, v in self._preview_cache_map.items() if k in clean_keep and os.path.isfile(v)
            }
        else:
            self._preview_cache_map.clear()

        try:
            tmp_root = Path(tempfile.gettempdir())
            for fn in os.listdir(tmp_root):
                if not fn.lower().startswith(("yoinkdl_prev_", "yoinkdl_suno_prev_")):
                    continue
                fp = tmp_root / fn
                if not is_safe_temp_preview_file(fp) or _is_protected(fp):
                    continue
                if fp.is_file():
                    try:
                        if fp.stat().st_mtime >= self._session_start_time - 5.0:
                            fp.unlink(missing_ok=True)
                    except OSError:
                        pass
        except OSError:
            pass

    def _cleanup_temp_files(self, output_dir: str, pre_existing_files: set[str], start_time: float) -> None:
        try:
            current_files = os.listdir(output_dir)
        except OSError:
            return
        for fname in current_files:
            fpath = Path(output_dir) / fname
            if not fpath.is_file():
                continue
            is_new = fname not in pre_existing_files
            is_temp_pattern = bool(TEMP_FILE_REGEX.search(fname))
            if is_new and is_temp_pattern:
                fpath.unlink(missing_ok=True)
            elif is_temp_pattern:
                try:
                    if fpath.stat().st_mtime >= start_time - 2.0:
                        fpath.unlink(missing_ok=True)
                except OSError:
                    pass

    def _cleanup_session_junk(self, extra_dir: str | None = None, preserve_active_preview: bool = False) -> None:
        if preserve_active_preview:
            active_urls = {
                u.strip()
                for u in (self.cached_stream_webpage_url, self._last_inspected_url)
                if u and u.strip()
            }
            self._cleanup_preview_cache_files(keep_urls=active_urls)
        else:
            self._cleanup_preview_cache_files()

        dirs_to_scan = set(self._session_output_dirs)
        if extra_dir:
            dirs_to_scan.add(extra_dir)
        cur_dir = str(self.config.get("output_dir") or "").strip()
        if cur_dir:
            dirs_to_scan.add(cur_dir)

        for d in dirs_to_scan:
            if not d or not os.path.isdir(d):
                continue
            try:
                for fname in os.listdir(d):
                    if not TEMP_FILE_REGEX.search(fname):
                        continue
                    fpath = Path(d) / fname
                    if not fpath.is_file():
                        continue
                    try:
                        if fpath.stat().st_mtime >= self._session_start_time - 2.0:
                            fpath.unlink(missing_ok=True)
                    except OSError:
                        pass
            except OSError:
                pass

    def full_reset(self, clear_url: bool = True) -> None:
        self._inspect_req_id += 1
        self._filmstrip_gen_id += 1
        self._thumb_req_id += 1
        self._kill_all_preview_processes()
        self._debug_log(
            "RESET",
            f"Скидання стану (clear_url={clear_url}, req_id={self._inspect_req_id}, filmstrip_id={self._filmstrip_gen_id})",
        )
        self.is_inspecting = False
        self._currently_inspecting_url = None
        self._last_inspected_url = None
        self.last_preview_info = None
        self.cached_stream_webpage_url = None
        self.cached_video_stream_url = None
        self.cached_audio_stream_url = None
        self.cached_video_has_audio = False
        self.cached_http_headers = {}
        self.preview_duration = 0.0
        self._cleanup_preview_cache_files()
        if not self.is_downloading:
            self._emit_progress(0.0, indeterminate=False, stats="0%", force=True)
            self._set_status("Готово до роботи", "muted")
            self._cleanup_session_junk()
        self._disable_post_download()
        self._emit("inspect_state", {"inspecting": False, "url": ""})
        self._emit("reset_ui", {"clear_url": clear_url})

    # ------------------------------------------------------------------
    # Інспекція URL / локального файлу / галереї / Suno + розкадровка
    # ------------------------------------------------------------------
    def _run_preview_subproc_with_timeout(
        self, cmd: list[str], timeout_sec: float
    ) -> tuple[int, str, str]:
        proc: subprocess.Popen | None = None
        try:
            proc = subprocess.Popen(
                cmd,
                stdin=subprocess.DEVNULL,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                encoding="utf-8",
                errors="replace",
                env=make_utf8_env(),
                creationflags=CREATE_NO_WINDOW,
            )
            self._register_preview_proc(proc)
            try:
                out_s, err_s = proc.communicate(timeout=timeout_sec)
                return int(proc.returncode or 0), out_s or "", err_s or ""
            except subprocess.TimeoutExpired:
                kill_process_tree(proc, non_blocking=False)
                return -9, "", f"Таймаут ({int(timeout_sec)} с)"
        except Exception as exc:
            if proc is not None and proc.poll() is None:
                kill_process_tree(proc, non_blocking=True)
            return -1, "", str(exc)
        finally:
            if proc is not None:
                self._unregister_preview_proc(proc)

    def _ensure_local_preview_file(
        self,
        webpage_url: str,
        cookies_browser: str = COOKIES_NONE,
        cookies_file: str = "",
        cancel_check: Callable[[], bool] | None = None,
    ) -> str | None:
        if not webpage_url or not webpage_url.startswith(("http://", "https://")):
            return None
        cached_existing = self._preview_cache_map.get(webpage_url)
        if cached_existing and os.path.isfile(cached_existing) and os.path.getsize(cached_existing) > 1024:
            return cached_existing
        if cancel_check is not None and cancel_check():
            return None

        with self._preview_cache_lock:
            cached_existing = self._preview_cache_map.get(webpage_url)
            if cached_existing and os.path.isfile(cached_existing) and os.path.getsize(cached_existing) > 1024:
                return cached_existing
            if cancel_check is not None and cancel_check():
                return None

            ytdlp_exe = find_ytdlp_exe()
            if ytdlp_exe is None:
                return None

            h = hashlib.sha1(webpage_url.encode("utf-8", errors="ignore")).hexdigest()[:12]
            cache_path = Path(tempfile.gettempdir()) / f"yoinkdl_prev_{os.getpid()}_{h}.mp4"
            self._temp_preview_files.add(cache_path)

            cmd = [
                str(ytdlp_exe),
                "--encoding",
                "utf-8",
                "--no-playlist",
                "--no-warnings",
                "--force-overwrites",
                "--no-part",
                "--concurrent-fragments",
                "4",
            ]
            cmd.extend(build_js_runtime_args())
            if self.ffmpeg_path:
                cmd.extend(["--ffmpeg-location", str(Path(self.ffmpeg_path).parent)])
            if is_tiktok_url(webpage_url):
                if self._impersonate_chrome_supported is None:
                    self._impersonate_chrome_supported = check_impersonate_chrome_support(ytdlp_exe)
                if self._impersonate_chrome_supported:
                    cmd.extend(["--impersonate", "chrome"])
            cmd.extend(build_cookies_args(cookies_browser, cookies_file))
            cmd.extend(
                [
                    "-f",
                    "b[height<=480][ext=mp4][vcodec!=none][acodec!=none]/"
                    "b[height<=720][ext=mp4][vcodec!=none][acodec!=none]/"
                    "b[height<=720][vcodec!=none][acodec!=none]/"
                    "bv*[height<=480]+ba/b[height<=720]/b",
                    "-S",
                    "vcodec:h264,ext:mp4:m4a",
                    "--merge-output-format",
                    "mp4",
                    "-o",
                    str(cache_path),
                    webpage_url,
                ]
            )

            self._debug_log("PREVIEW_CACHE", f"Кешування прев'ю через yt-dlp.exe: {webpage_url}")
            rc, _out_s, _err_s = self._run_preview_subproc_with_timeout(cmd, timeout_sec=35.0)
            if cancel_check is not None and cancel_check():
                cache_path.unlink(missing_ok=True)
                return None
            if rc == 0 and cache_path.is_file() and cache_path.stat().st_size > 1024:
                local_str = str(cache_path)
                self._preview_cache_map[webpage_url] = local_str
                if self.cached_stream_webpage_url == webpage_url:
                    self.cached_video_stream_url = local_str
                    self.cached_audio_stream_url = local_str
                    self.cached_video_has_audio = True
                    self.cached_http_headers = {}
                return local_str
            cache_path.unlink(missing_ok=True)
            return None

    def inspect_source(self, raw_input: str, force: bool = False) -> dict[str, Any]:
        if self.is_bootstrapping_ytdlp:
            return {"ok": False, "error": "Триває завантаження yt-dlp.exe..."}

        raw = str(raw_input or "").strip()
        if not raw:
            self._set_status("Вставте посилання або оберіть медіафайл для перевірки.", "warning")
            return {"ok": False, "error": "Порожній рядок"}

        local_media = normalize_local_media_path(raw)
        url = local_media if local_media is not None else raw

        if not force and self.is_inspecting and self._currently_inspecting_url == url:
            return {"ok": True, "url": url, "skipped": True}
        if not force and self._last_inspected_url == url and self.last_preview_info is not None:
            return {"ok": True, "url": url, "cached": True}

        ytdlp_exe = find_ytdlp_exe()
        if ytdlp_exe is None and local_media is None:
            self._start_ytdlp_bootstrap(on_ready=lambda: self.inspect_source(url, force=True))
            return {"ok": True, "url": url, "bootstrapping": True}

        # Скидаємо попередній стан перед новим аналізом
        self._inspect_req_id += 1
        self._filmstrip_gen_id += 1
        self._thumb_req_id += 1
        self._kill_all_preview_processes()
        self.last_preview_info = None
        self.cached_stream_webpage_url = None
        self.cached_video_stream_url = None
        self.cached_audio_stream_url = None
        self.cached_video_has_audio = False
        self.cached_http_headers = {}
        self.preview_duration = 0.0
        self._cleanup_preview_cache_files()

        req_id = self._inspect_req_id
        self.is_inspecting = True
        self._currently_inspecting_url = url
        self._debug_log("INSPECT", f"req#{req_id} старт перевірки: {url}", also_ui=True)
        self._emit("inspect_state", {"inspecting": True, "url": url})
        self._set_status("Отримання метаданих...", "text")

        cookies_browser = str(self.config.get("cookies_browser") or COOKIES_NONE)
        cookies_file = str(self.config.get("cookies_file") or "")
        threading.Thread(
            target=self._inspect_url_worker,
            args=(req_id, ytdlp_exe, url, cookies_browser, cookies_file),
            daemon=True,
        ).start()
        return {"ok": True, "url": url, "req_id": req_id}

    def _inspect_url_worker(
        self,
        req_id: int,
        ytdlp_exe: Path | None,
        url: str,
        cookies_browser: str,
        cookies_file: str,
    ) -> None:
        try:
            if req_id != self._inspect_req_id:
                return

            local_media = normalize_local_media_path(url)
            if local_media is not None:
                self._debug_log("INSPECT", f"req#{req_id} Локальний файл (ffprobe): {local_media}")
                info_loc, thumb_loc, v_loc, a_loc, comb_loc = inspect_local_media_file(
                    local_media,
                    ffprobe_exe=find_ffprobe(),
                    ffmpeg_exe=self.ffmpeg_path or find_ffmpeg(),
                )
                if req_id == self._inspect_req_id:
                    self._finish_inspect_success(
                        req_id, local_media, info_loc, thumb_loc, v_loc, a_loc, {}, comb_loc
                    )
                return

            if is_direct_gallery_url(url):
                gal_title = derive_gallery_folder_name(url)
                info_gal: dict[str, Any] = {
                    "id": gal_title,
                    "title": gal_title,
                    "uploader": "Фото-галерея / Зображення (gallery-dl)",
                    "duration": 0.0,
                    "webpage_url": url,
                    "_is_gallery": True,
                }
                if req_id == self._inspect_req_id:
                    self._finish_inspect_success(req_id, url, info_gal, None, None, None, {}, False)
                return

            info: dict[str, Any] | None = None
            if is_suno_url(url):
                try:
                    info = fetch_suno_track_info(
                        url, ffprobe_exe=find_ffprobe(), debug_log_fn=self._debug_log
                    )
                except urllib.error.HTTPError as http_exc:
                    self._finish_inspect_error(
                        req_id, f"Suno повернув HTTP {http_exc.code}. Перевірте, що трек публічний."
                    )
                    return
                except Exception as suno_exc:
                    self._finish_inspect_error(req_id, f"Не вдалося отримати дані треку Suno: {suno_exc}")
                    return
            else:
                assert ytdlp_exe is not None
                cmd = [
                    str(ytdlp_exe),
                    "--encoding",
                    "utf-8",
                    "--dump-single-json",
                    "--no-playlist",
                    "--no-warnings",
                ]
                cmd.extend(build_js_runtime_args())
                if is_tiktok_url(url):
                    if self._impersonate_chrome_supported is None:
                        self._impersonate_chrome_supported = check_impersonate_chrome_support(ytdlp_exe)
                    if self._impersonate_chrome_supported:
                        cmd.extend(["--impersonate", "chrome"])
                cmd.extend(build_cookies_args(cookies_browser, cookies_file))
                cmd.append(url)

                self._debug_log("INSPECT", f"req#{req_id} запуск yt-dlp.exe (--dump-single-json)")
                ret_code, out_str, err_str = self._run_preview_subproc_with_timeout(cmd, timeout_sec=60.0)
                if req_id != self._inspect_req_id:
                    return
                if ret_code == -9:
                    self._finish_inspect_error(
                        req_id, "Час очікування вичерпано (60 с). Перевірте з'єднання або посилання."
                    )
                    return
                if ret_code != 0 or not (out_str or "").strip():
                    err_text = (err_str or "").strip()
                    if should_fallback_to_gallery_dl(err_text or out_str or "", url):
                        gal_title = derive_gallery_folder_name(url)
                        info_fb: dict[str, Any] = {
                            "id": gal_title,
                            "title": gal_title,
                            "uploader": "Фото-галерея / Зображення (gallery-dl)",
                            "duration": 0.0,
                            "webpage_url": url,
                            "_is_gallery": True,
                        }
                        self._finish_inspect_success(req_id, url, info_fb, None, None, None, {}, False)
                        return
                    self._finish_inspect_error(req_id, humanize_ytdlp_error(err_text, url=url))
                    return

                for line in reversed(out_str.strip().splitlines()):
                    ln = line.strip()
                    if ln.startswith("{") and ln.endswith("}"):
                        try:
                            info = json.loads(ln)
                            break
                        except Exception:
                            continue
                if not isinstance(info, dict):
                    self._finish_inspect_error(req_id, "Не вдалося розпізнати метадані з відповіді сайту.")
                    return

            v_url, a_url, hdrs, is_comb = extract_preview_streams_and_headers(info)
            pil_thumb = None
            Image, _ = _get_pil()
            thumb_url = info.get("thumbnail")
            if (
                req_id == self._inspect_req_id
                and isinstance(thumb_url, str)
                and thumb_url.startswith("http")
                and Image is not None
            ):
                try:
                    req = urllib.request.Request(
                        thumb_url, headers={"User-Agent": f"{APP_NAME}/{APP_VERSION}"}
                    )
                    with urllib.request.urlopen(req, timeout=7) as resp:
                        raw_b = resp.read()
                    if req_id == self._inspect_req_id:
                        im = Image.open(io.BytesIO(raw_b)).convert("RGB")
                        im.thumbnail((224, 128), Image.Resampling.LANCZOS)
                        pil_thumb = im
                except Exception:
                    pil_thumb = None

            if req_id == self._inspect_req_id:
                self._finish_inspect_success(req_id, url, info, pil_thumb, v_url, a_url, hdrs, is_comb)
        except Exception as exc:
            self._debug_log("INSPECT_ERR", f"req#{req_id} виняток: {traceback.format_exc()}")
            self._finish_inspect_error(req_id, f"Помилка обробки метаданих: {exc}")

    def _finish_inspect_error(self, req_id: int, error_msg: str) -> None:
        if req_id != self._inspect_req_id:
            return
        self.is_inspecting = False
        self._currently_inspecting_url = None
        self.last_preview_info = None
        self._emit("inspect_state", {"inspecting": False, "url": ""})
        self._emit("preview_error", {"message": error_msg})
        self._set_status(error_msg, "warning")
        self._log(f"✕ Прев'ю: {error_msg}")

    def _finish_inspect_success(
        self,
        req_id: int,
        inspected_url: str,
        info: dict[str, Any],
        pil_thumb: Any,
        v_url: str | None,
        a_url: str | None,
        hdrs: dict[str, str],
        is_combined: bool = False,
    ) -> None:
        if req_id != self._inspect_req_id:
            return
        self.is_inspecting = False
        self._currently_inspecting_url = None
        self._last_inspected_url = inspected_url
        self.last_preview_info = info

        self.cached_stream_webpage_url = inspected_url
        self.cached_video_stream_url = v_url
        self.cached_audio_stream_url = a_url or v_url
        self.cached_video_has_audio = is_combined
        self.cached_http_headers = hdrs

        is_gallery = bool(info.get("_is_gallery"))
        is_local = bool(info.get("_is_local_file"))
        local_audio_only = is_local and not bool(info.get("_local_has_video"))
        is_suno = bool(info.get("_yoink_source") == "suno" or is_suno_url(inspected_url))

        duration_raw = info.get("duration")
        duration_sec = float(duration_raw) if isinstance(duration_raw, (int, float)) and duration_raw > 0 else 0.0
        self.preview_duration = duration_sec

        has_cover = bool(
            (isinstance(info.get("thumbnail"), str) and info["thumbnail"].startswith("http"))
            or (isinstance(info.get("thumbnails"), list) and info["thumbnails"])
        )
        title = str(info.get("title") or "Без назви").strip()
        uploader = str(
            info.get("uploader")
            or info.get("channel")
            or info.get("artist")
            or info.get("creator")
            or "Невідомий автор"
        ).strip()

        mode = MODE_AUDIO if local_audio_only else str(self.config.get("mode") or MODE_VIDEO)
        if is_gallery:
            dur_str = "Фото-пост / Галерея"
            size_str = "Зображення"
        else:
            dur_str = format_duration(duration_sec) if duration_sec > 0 else "Прямий ефір / ∞"
            size_str = estimate_media_size_str(
                info,
                mode=mode,
                quality=str(self.config.get("quality") or QUALITY_BEST),
                mute_audio=bool(self.config.get("mute_audio", False)),
                audio_quality=str(self.config.get("audio_quality") or AUDIO_Q_MP3_320),
            )

        ts_sec = None if is_local else parse_url_timestamp(inspected_url)
        thumb_data = pil_image_to_data_uri(pil_thumb, fmt="JPEG", quality=85) if pil_thumb is not None else ""

        self._emit("inspect_state", {"inspecting": False, "url": inspected_url})
        self._emit(
            "preview_ready",
            {
                "url": inspected_url,
                "title": title,
                "uploader": uploader,
                "duration": duration_sec,
                "duration_str": dur_str,
                "size_str": size_str,
                "thumb_data": thumb_data,
                "has_cover": has_cover,
                "is_local": is_local,
                "local_audio_only": local_audio_only,
                "is_gallery": is_gallery,
                "is_suno": is_suno,
                "timestamp_sec": ts_sec,
                "has_video_stream": bool(v_url),
            },
        )
        self._set_status("Інформацію про медіа успішно отримано.", "success")

        if v_url and duration_sec > 0:
            self._start_filmstrip_generation(info, v_url, hdrs, duration_sec)
        else:
            self._filmstrip_gen_id += 1
            self._emit("filmstrip", {"tiles": []})

    def estimate_size_for_ui(
        self,
        mode: str,
        quality: str,
        mute_audio: bool,
        audio_quality: str,
        clip_enabled: bool = False,
        clip_start: str = "",
        clip_end: str = "",
        clip_output_mode: str = CLIP_OUT_MP4,
    ) -> dict[str, Any]:
        info = self.last_preview_info
        if not isinstance(info, dict):
            return {"size_str": "", "clip_size_str": ""}
        if info.get("_is_gallery"):
            return {"size_str": "Зображення", "clip_size_str": ""}

        size_str = estimate_media_size_str(
            info,
            mode=mode,
            quality=quality,
            mute_audio=mute_audio,
            audio_quality=audio_quality,
        )
        clip_size_str = ""
        if clip_enabled:
            s_sec = parse_timecode_to_seconds(clip_start)
            e_sec = parse_timecode_to_seconds(clip_end)
            if s_sec is not None and e_sec is not None and e_sec > s_sec:
                cdur = e_sec - s_sec
                if not is_audio_mode(mode) and clip_output_mode == CLIP_OUT_10MB:
                    clip_size_str = "≤ 10 МБ"
                elif not is_audio_mode(mode) and clip_output_mode == CLIP_OUT_GIF:
                    clip_size_str = f"~{max(0.2, cdur * 0.45):.1f} МБ (GIF)"
                else:
                    full_b = estimate_full_media_bytes(
                        info, mode, quality, mute_audio=mute_audio, audio_quality=audio_quality
                    )
                    if full_b > 0 and self.preview_duration > 0:
                        est_mb = (full_b * (cdur / self.preview_duration)) / (1024 * 1024)
                        clip_size_str = f"~{max(0.1, est_mb):.1f} МБ"
        return {"size_str": size_str, "clip_size_str": clip_size_str}

    def _start_filmstrip_generation(
        self,
        info: dict[str, Any],
        v_url: str | None,
        hdrs: dict[str, str],
        duration_sec: float,
    ) -> None:
        self._filmstrip_gen_id += 1
        gen_id = self._filmstrip_gen_id
        self._emit("filmstrip", {"tiles": []})
        Image, _ = _get_pil()
        if duration_sec <= 0 or Image is None:
            return
        ffmpeg_exe = self.ffmpeg_path or find_ffmpeg()
        webpage_url = str(info.get("webpage_url") or self._last_inspected_url or "")
        cookies_browser = str(self.config.get("cookies_browser") or COOKIES_NONE)
        cookies_file = str(self.config.get("cookies_file") or "")
        threading.Thread(
            target=self._filmstrip_worker,
            args=(gen_id, info, v_url, dict(hdrs), duration_sec, ffmpeg_exe, webpage_url, cookies_browser, cookies_file),
            daemon=True,
        ).start()

    def _filmstrip_worker(
        self,
        gen_id: int,
        info: dict[str, Any],
        v_url: str | None,
        hdrs: dict[str, str],
        duration_sec: float,
        ffmpeg_exe: str | None,
        webpage_url: str,
        cookies_browser: str,
        cookies_file: str,
    ) -> None:
        def _publish_tiles(pil_tiles: list[Any]) -> None:
            if gen_id != self._filmstrip_gen_id or not pil_tiles:
                return
            uris = [pil_image_to_data_uri(im, fmt="JPEG", quality=76) for im in pil_tiles]
            uris = [u for u in uris if u]
            if uris and gen_id == self._filmstrip_gen_id:
                self._emit("filmstrip", {"tiles": uris})

        sb_tiles = fetch_storyboard_frames(
            info, num_tiles=9, should_cancel=lambda: gen_id != self._filmstrip_gen_id
        )
        if gen_id != self._filmstrip_gen_id:
            return
        if sb_tiles:
            _publish_tiles(sb_tiles)
            return

        Image, _ = _get_pil()
        if not ffmpeg_exe or Image is None:
            return
        if is_suno_url(webpage_url) and not info.get("_suno_video_url"):
            return

        num_frames = 8

        def _extract_tiles(src_media: str, use_headers: str | None) -> list[Any]:
            tiles_arr: list[Any] = [None] * num_frames

            def grab_one(idx: int) -> tuple[int, Any]:
                if gen_id != self._filmstrip_gen_id:
                    return idx, None
                t_sec = min(max(0.0, float(duration_sec) - 0.5), (idx + 0.5) * float(duration_sec) / num_frames)
                cmd = [ffmpeg_exe, "-hide_banner", "-loglevel", "error"]
                if use_headers:
                    cmd.extend(["-headers", use_headers])
                cmd.extend(
                    [
                        "-ss", f"{t_sec:.2f}",
                        "-i", src_media,
                        "-frames:v", "1",
                        "-vf", "scale=120:68",
                        "-f", "image2pipe",
                        "-vcodec", "mjpeg",
                        "-",
                    ]
                )
                proc: subprocess.Popen | None = None
                try:
                    proc = subprocess.Popen(
                        cmd,
                        stdin=subprocess.DEVNULL,
                        stdout=subprocess.PIPE,
                        stderr=subprocess.DEVNULL,
                        creationflags=CREATE_NO_WINDOW,
                    )
                    self._register_preview_proc(proc)
                    out_bytes, _ = proc.communicate(timeout=10)
                    if proc.returncode == 0 and out_bytes and gen_id == self._filmstrip_gen_id:
                        return idx, Image.open(io.BytesIO(out_bytes)).convert("RGB")
                except Exception:
                    if proc is not None and proc.poll() is None:
                        kill_process_tree(proc, non_blocking=True)
                finally:
                    if proc is not None:
                        self._unregister_preview_proc(proc)
                return idx, None

            pool = concurrent.futures.ThreadPoolExecutor(max_workers=4)
            try:
                futs = [pool.submit(grab_one, i) for i in range(num_frames)]
                for fut in concurrent.futures.as_completed(futs):
                    if gen_id != self._filmstrip_gen_id:
                        for pf in futs:
                            pf.cancel()
                        return []
                    try:
                        idx, im = fut.result()
                        if im is not None:
                            tiles_arr[idx] = im
                    except Exception:
                        pass
            finally:
                pool.shutdown(wait=False, cancel_futures=True)
            return [im for im in tiles_arr if im is not None]

        if is_tiktok_url(webpage_url):
            local_tt = self._ensure_local_preview_file(
                webpage_url, cookies_browser, cookies_file,
                cancel_check=lambda: gen_id != self._filmstrip_gen_id,
            )
            if gen_id != self._filmstrip_gen_id:
                return
            if local_tt:
                t_list = _extract_tiles(local_tt, None)
                if t_list:
                    _publish_tiles(t_list)
                    return

        if not v_url:
            return
        is_already_local = os.path.isfile(v_url)
        headers_arg = None if is_already_local else format_ffmpeg_headers_arg(hdrs)
        tiles_direct = _extract_tiles(v_url, headers_arg)
        if tiles_direct:
            _publish_tiles(tiles_direct)
            return

        if not is_already_local and webpage_url and not is_suno_url(webpage_url):
            fb_local = self._ensure_local_preview_file(
                webpage_url, cookies_browser, cookies_file,
                cancel_check=lambda: gen_id != self._filmstrip_gen_id,
            )
            if fb_local and gen_id == self._filmstrip_gen_id:
                tiles_fb = _extract_tiles(fb_local, None)
                if tiles_fb:
                    _publish_tiles(tiles_fb)

    def extract_active_frame(self, seek_sec: float, which: str = "start") -> None:
        ffmpeg_exe = self.ffmpeg_path or find_ffmpeg()
        Image, _ = _get_pil()
        stream_url = self.cached_video_stream_url
        if not ffmpeg_exe or Image is None or not stream_url:
            return

        t_val = max(0.0, round(float(seek_sec), 1))
        tc_str = format_clip_timecode(t_val)
        if self.preview_duration > 0.3 and t_val >= self.preview_duration - 0.05:
            eff_seek = max(0.0, float(self.preview_duration) - 0.15)
        else:
            eff_seek = t_val

        prefix_lbl = "Старт" if which == "start" else ("Фініш" if which == "end" else "Кадр")
        caption = f"{prefix_lbl} ({tc_str})"
        self._thumb_req_id += 1
        req_id = self._thumb_req_id

        headers_copy = dict(self.cached_http_headers)
        webpage_url = str(self.cached_stream_webpage_url or self._last_inspected_url or "")
        cookies_browser = str(self.config.get("cookies_browser") or COOKIES_NONE)
        cookies_file = str(self.config.get("cookies_file") or "")

        def _worker() -> None:
            if req_id != self._thumb_req_id:
                return

            def _grab(src_in: str, hdrs_s: str | None) -> Any:
                pre_ss = max(0.0, eff_seek - 3.0)
                post_ss = max(0.0, eff_seek - pre_ss)
                cmd = [ffmpeg_exe, "-hide_banner", "-loglevel", "error"]
                if pre_ss > 0.001:
                    cmd.extend(["-ss", f"{pre_ss:.3f}"])
                if hdrs_s:
                    cmd.extend(["-headers", hdrs_s])
                cmd.extend(["-i", src_in])
                if post_ss > 0.001:
                    cmd.extend(["-ss", f"{post_ss:.3f}"])
                cmd.extend(
                    [
                        "-frames:v", "1",
                        "-vf", "scale=320:180:force_original_aspect_ratio=decrease,pad=320:180:(ow-iw)/2:(oh-ih)/2",
                        "-f", "image2pipe",
                        "-vcodec", "mjpeg",
                        "-",
                    ]
                )
                proc: subprocess.Popen | None = None
                try:
                    proc = subprocess.Popen(
                        cmd,
                        stdin=subprocess.DEVNULL,
                        stdout=subprocess.PIPE,
                        stderr=subprocess.DEVNULL,
                        creationflags=CREATE_NO_WINDOW,
                    )
                    self._register_preview_proc(proc)
                    out_b, _ = proc.communicate(timeout=10)
                    if req_id == self._thumb_req_id and proc.returncode == 0 and out_b:
                        im = Image.open(io.BytesIO(out_b)).convert("RGB")
                        return im.resize((160, 90), Image.Resampling.LANCZOS)
                except Exception:
                    if proc is not None and proc.poll() is None:
                        kill_process_tree(proc, non_blocking=True)
                finally:
                    if proc is not None:
                        self._unregister_preview_proc(proc)
                return None

            target_src = stream_url
            if not os.path.isfile(target_src) and is_tiktok_url(webpage_url):
                local_tt = self._ensure_local_preview_file(
                    webpage_url, cookies_browser, cookies_file,
                    cancel_check=lambda: req_id != self._thumb_req_id,
                )
                if local_tt:
                    target_src = local_tt

            is_local = os.path.isfile(target_src)
            hdrs_arg = None if is_local else format_ffmpeg_headers_arg(headers_copy)
            pil_res = _grab(target_src, hdrs_arg)
            if pil_res is None and not is_local and webpage_url and not is_suno_url(webpage_url) and req_id == self._thumb_req_id:
                fb_local = self._ensure_local_preview_file(
                    webpage_url, cookies_browser, cookies_file,
                    cancel_check=lambda: req_id != self._thumb_req_id,
                )
                if fb_local and req_id == self._thumb_req_id:
                    pil_res = _grab(fb_local, None)

            if pil_res is not None and req_id == self._thumb_req_id:
                uri = pil_image_to_data_uri(pil_res, fmt="JPEG", quality=86)
                if uri:
                    self._emit("active_frame", {"caption": caption, "image_data": uri})

        threading.Thread(target=_worker, daemon=True).start()

    def save_cover(self) -> dict[str, Any]:
        info = self.last_preview_info
        if not isinstance(info, dict):
            self._set_status("Спочатку перевірте посилання («🔍 Перевірити»).", "warning")
            return {"ok": False}

        thumb_url = info.get("thumbnail")
        thumbs_list = info.get("thumbnails")
        if isinstance(thumbs_list, list) and thumbs_list:
            best_t = None
            best_score = -1
            for t in thumbs_list:
                if not isinstance(t, dict):
                    continue
                u = t.get("url")
                if not isinstance(u, str) or not u.startswith("http"):
                    continue
                score = int(t.get("width") or 0) * int(t.get("height") or 0) + int(t.get("preference") or 0) * 1000
                if score >= best_score:
                    best_score = score
                    best_t = u
            if best_t:
                thumb_url = best_t

        if not isinstance(thumb_url, str) or not thumb_url.startswith("http"):
            self._set_status("Обкладинка для цього посилання недоступна.", "warning")
            return {"ok": False}

        output_dir = str(self.config.get("output_dir") or get_default_downloads_dir()).strip()
        os.makedirs(output_dir, exist_ok=True)
        raw_title = str(info.get("title") or "cover").strip()
        safe_stem = (
            clean_title_string(raw_title)
            if bool(self.config.get("clean_filenames", False))
            else re.sub(r'[<>:"/\\|?*]', "_", raw_title).strip(" .")
        )
        target_path = Path(output_dir) / f"{(safe_stem[:110] if safe_stem else 'video')}_cover.jpg"

        def _worker() -> None:
            try:
                req = urllib.request.Request(thumb_url, headers={"User-Agent": f"{APP_NAME}/{APP_VERSION}"})
                with urllib.request.urlopen(req, timeout=12) as resp:
                    raw_bytes = resp.read()
                Image, _ = _get_pil()
                if Image is not None:
                    Image.open(io.BytesIO(raw_bytes)).convert("RGB").save(str(target_path), format="JPEG", quality=95)
                else:
                    target_path.write_bytes(raw_bytes)
                self._enable_post_download(str(target_path))
                self._set_status(f"Обкладинку збережено: {target_path.name}", "success")
                self._log(f"🖼 Обкладинку збережено: {target_path}")
            except Exception as exc:
                self._set_status(f"Не вдалося зберегти обкладинку: {exc}", "danger")

        threading.Thread(target=_worker, daemon=True).start()
        return {"ok": True}

    # ------------------------------------------------------------------
    # Попередній перегляд фрагмента (ffplay.exe — покадровий пайп + waves)
    # ------------------------------------------------------------------
    def stop_preview(self) -> None:
        self._ffplay_req_id += 1
        self._ffplay_active = False
        if self.ffplay_process is not None:
            kill_process_tree(self.ffplay_process, non_blocking=True)
            self.ffplay_process = None
        if self.ffplay_pipe_process is not None:
            kill_process_tree(self.ffplay_pipe_process, non_blocking=True)
            self.ffplay_pipe_process = None
        self._emit("ffplay_state", {"playing": False, "loading": False})

    def _ensure_cached_stream_for_url(
        self,
        url: str,
        force_refresh: bool = False,
        cookies_browser: str = COOKIES_NONE,
        cookies_file: str = "",
    ) -> tuple[str | None, str | None, dict[str, str], bool, str]:
        if (
            not force_refresh
            and self.cached_stream_webpage_url == url
            and (self.cached_video_stream_url or self.cached_audio_stream_url)
        ):
            return (
                self.cached_video_stream_url or self.cached_audio_stream_url,
                self.cached_audio_stream_url or self.cached_video_stream_url,
                self.cached_http_headers,
                self.cached_video_has_audio,
                "",
            )
        if is_suno_url(url):
            try:
                info = fetch_suno_track_info(url, ffprobe_exe=find_ffprobe(), debug_log_fn=self._debug_log)
                v_u, a_u, hdrs, is_c = extract_preview_streams_and_headers(info)
                eff_v, eff_a = v_u or a_u, a_u or v_u
                if eff_v or eff_a:
                    self.cached_stream_webpage_url = url
                    self.cached_video_stream_url = eff_v
                    self.cached_audio_stream_url = eff_a
                    self.cached_video_has_audio = bool(is_c)
                    self.cached_http_headers = hdrs
                    return eff_v, eff_a, hdrs, bool(is_c), ""
                return None, None, {}, False, "Не вдалося знайти потік Suno."
            except Exception as exc:
                return None, None, {}, False, f"Помилка Suno: {exc}"

        ytdlp_exe = find_ytdlp_exe()
        if ytdlp_exe is None:
            return None, None, {}, False, "Не знайдено yt-dlp.exe."

        cookies_args = build_cookies_args(cookies_browser, cookies_file)
        imp_args: list[str] = []
        if is_tiktok_url(url):
            if self._impersonate_chrome_supported is None:
                self._impersonate_chrome_supported = check_impersonate_chrome_support(ytdlp_exe)
            if self._impersonate_chrome_supported:
                imp_args = ["--impersonate", "chrome"]

        if not is_tiktok_url(url):
            g_cmd = [
                str(ytdlp_exe), "--encoding", "utf-8", "-g",
                "-f", "b[height<=720][vcodec!=none][acodec!=none]/b[vcodec!=none][acodec!=none]/b",
                "--no-playlist", "--no-warnings",
            ] + build_js_runtime_args() + imp_args + cookies_args + [url]
            code_g, out_g, _err_g = self._run_preview_subproc_with_timeout(g_cmd, timeout_sec=18.0)
            if code_g == 0 and out_g.strip():
                lines_g = [ln.strip() for ln in out_g.strip().splitlines() if ln.strip().startswith("http")]
                if lines_g:
                    direct = lines_g[0]
                    self.cached_stream_webpage_url = url
                    self.cached_video_stream_url = direct
                    self.cached_audio_stream_url = direct
                    self.cached_video_has_audio = True
                    return direct, direct, dict(self.cached_http_headers), True, ""

        j_cmd = [
            str(ytdlp_exe), "--encoding", "utf-8", "--dump-single-json",
            "--no-playlist", "--no-warnings",
        ] + build_js_runtime_args() + imp_args + cookies_args + [url]
        code_j, out_j, err_j = self._run_preview_subproc_with_timeout(j_cmd, timeout_sec=25.0)
        if code_j == 0 and out_j.strip():
            for line in reversed(out_j.strip().splitlines()):
                ln = line.strip()
                if ln.startswith("{") and ln.endswith("}"):
                    try:
                        info = json.loads(ln)
                        v_u, a_u, hdrs, is_c = extract_preview_streams_and_headers(info)
                        if v_u:
                            self.cached_stream_webpage_url = url
                            self.cached_video_stream_url = v_u
                            self.cached_audio_stream_url = a_u or v_u
                            self.cached_video_has_audio = is_c
                            self.cached_http_headers = hdrs
                            return v_u, a_u or v_u, hdrs, is_c, ""
                    except Exception:
                        continue
        if is_chrome_cookie_lock_error(err_j):
            return None, None, {}, False, CHROME_COOKIE_LOCK_HINT
        return None, None, {}, False, "Не вдалося отримати прямий потік для попереднього перегляду."

    def toggle_preview(
        self,
        url: str,
        start_tc: str,
        end_tc: str,
        audio_only: bool,
        mute_requested: bool,
    ) -> dict[str, Any]:
        if self._ffplay_active:
            self.stop_preview()
            self._set_status("Попередній перегляд зупинено.", "muted")
            return {"ok": True, "playing": False}

        ffplay_exe = self.ffplay_path or find_ffplay()
        if not ffplay_exe:
            self._set_status("FFplay не знайдено. Встановіть FFmpeg із ffplay.exe.", "warning")
            return {"ok": False, "error": "ffplay not found"}

        clean_url = normalize_local_media_path(url) or str(url or "").strip()
        if not clean_url:
            self._set_status("Вставте посилання або локальний файл.", "warning")
            return {"ok": False}

        s_sec = parse_timecode_to_seconds(start_tc)
        e_sec = parse_timecode_to_seconds(end_tc)
        if s_sec is None or e_sec is None or e_sec <= s_sec:
            self._set_status("Некоректний діапазон обрізки для прев'ю.", "warning")
            return {"ok": False}

        self._ffplay_req_id += 1
        req_id = self._ffplay_req_id
        self._ffplay_active = True
        self._emit("ffplay_state", {"playing": True, "loading": True})
        self._set_status("Підготовка прев'ю фрагмента...", "text")

        cookies_browser = str(self.config.get("cookies_browser") or COOKIES_NONE)
        cookies_file = str(self.config.get("cookies_file") or "")
        threading.Thread(
            target=self._run_ffplay_preview_worker,
            args=(req_id, ffplay_exe, clean_url, s_sec, e_sec - s_sec, audio_only, cookies_browser, cookies_file, mute_requested),
            daemon=True,
        ).start()
        return {"ok": True, "playing": True}

    def _run_ffplay_preview_worker(
        self,
        req_id: int,
        ffplay_exe: str,
        url: str,
        start_sec: float,
        clip_dur: float,
        audio_only: bool,
        cookies_browser: str,
        cookies_file: str,
        mute_requested: bool,
    ) -> None:
        start_sec = max(0.0, float(start_sec))
        clip_dur = max(MIN_CLIP_DURATION_SEC, float(clip_dur))
        local_media = normalize_local_media_path(url)
        had_cached = self.cached_stream_webpage_url == url and bool(self.cached_video_stream_url or self.cached_audio_stream_url)

        if local_media is not None:
            has_vid = bool((self.last_preview_info or {}).get("_local_has_video", Path(local_media).suffix.lower() in LOCAL_VIDEO_EXTS))
            v_url = local_media if has_vid else None
            a_url = local_media
            headers: dict[str, str] = {}
            is_combined = has_vid
            err_reason = ""
            had_cached = False
        elif is_tiktok_url(url):
            local_tt = self._ensure_local_preview_file(
                url, cookies_browser, cookies_file, cancel_check=lambda: req_id != self._ffplay_req_id
            )
            if req_id != self._ffplay_req_id:
                return
            if local_tt:
                v_url, a_url, headers, is_combined, err_reason = local_tt, local_tt, {}, True, ""
            else:
                v_url, a_url, headers, is_combined, err_reason = self._ensure_cached_stream_for_url(
                    url, False, cookies_browser, cookies_file
                )
        else:
            v_url, a_url, headers, is_combined, err_reason = self._ensure_cached_stream_for_url(
                url, False, cookies_browser, cookies_file
            )

        if req_id != self._ffplay_req_id:
            return

        stream_url = a_url if audio_only else v_url
        if not stream_url:
            msg = err_reason or "Не вдалося отримати потік для прев'ю."
            self._ffplay_active = False
            self._emit("ffplay_state", {"playing": False, "loading": False})
            self._set_status(msg, "danger")
            self._log(f"✕ Прев'ю (ffplay): {msg}")
            return

        self._emit("ffplay_state", {"playing": True, "loading": False})
        self._set_status("Відтворення прев'ю фрагмента у вікні ffplay...", "text")

        def _launch_once(cur_v: str | None, cur_a: str | None, cur_h: dict[str, str], cur_comb: bool) -> tuple[int, str, float]:
            t0 = time.time()
            headers_arg = format_ffmpeg_headers_arg(cur_h)
            ffmpeg_exe = self.ffmpeg_path or find_ffmpeg()
            target_stream = (cur_a or cur_v) if audio_only else cur_v
            if not target_stream:
                return -1, "Порожній URL потоку", 0.0

            play_input = target_stream
            is_local_in = os.path.isfile(target_stream)
            if not is_local_in and is_suno_url(url) and target_stream.startswith(("http://", "https://")):
                h = hashlib.sha1(target_stream.encode("utf-8", errors="ignore")).hexdigest()[:12]
                ext = ".m4a" if ".m4a" in target_stream.lower() else (".mp4" if ".mp4" in target_stream.lower() else ".mp3")
                cache_p = Path(tempfile.gettempdir()) / f"yoinkdl_suno_prev_{os.getpid()}_{h}{ext}"
                self._temp_preview_files.add(cache_p)
                if not cache_p.is_file() or cache_p.stat().st_size == 0:
                    try:
                        download_suno_url_to_file(target_stream, cache_p, cancel_check=lambda: req_id != self._ffplay_req_id, timeout=20.0)
                    except Exception:
                        cache_p.unlink(missing_ok=True)
                if cache_p.is_file() and cache_p.stat().st_size > 0:
                    play_input = str(cache_p)
                    is_local_in = True

            win_title = "YoinkDL — Прев'ю аудіо" if audio_only else "YoinkDL — Прев'ю"
            pre_ss = max(0.0, start_sec - 4.0)
            post_ss = max(0.0, start_sec - pre_ss)

            if ffmpeg_exe:
                need_mux = (
                    (not audio_only) and (not mute_requested) and (not cur_comb)
                    and bool(cur_a) and (cur_a != cur_v) and (not is_local_in)
                )
                ff_cmd = [ffmpeg_exe, "-hide_banner", "-loglevel", "error"]
                if pre_ss > 0.001:
                    ff_cmd.extend(["-ss", f"{pre_ss:.3f}"])
                if headers_arg and not is_local_in:
                    ff_cmd.extend(["-headers", headers_arg])
                ff_cmd.extend(["-i", play_input])
                if need_mux and cur_a:
                    if pre_ss > 0.001:
                        ff_cmd.extend(["-ss", f"{pre_ss:.3f}"])
                    if headers_arg and not os.path.isfile(cur_a):
                        ff_cmd.extend(["-headers", headers_arg])
                    ff_cmd.extend(["-i", cur_a])
                if post_ss > 0.001:
                    ff_cmd.extend(["-ss", f"{post_ss:.3f}"])
                ff_cmd.extend(["-t", f"{clip_dur:.3f}"])

                if audio_only:
                    ff_cmd.extend(["-vn", "-ac", "2", "-ar", "48000", "-c:a", "pcm_s16le", "-f", "wav", "pipe:1"])
                    play_cmd = [
                        ffplay_exe, "-hide_banner", "-loglevel", "error", "-autoexit",
                        "-window_title", win_title, "-vn", "-showmode", "waves", "-x", "640", "-y", "200", "-i", "pipe:0",
                    ]
                else:
                    if need_mux and cur_a:
                        ff_cmd.extend(["-map", "0:v:0", "-map", "1:a:0?"])
                    elif mute_requested:
                        ff_cmd.extend(["-map", "0:v:0", "-an"])
                    else:
                        ff_cmd.extend(["-map", "0:v:0", "-map", "0:a:0?"])
                    ff_cmd.extend([
                        "-vf", "scale='min(640,iw)':-2", "-c:v", "libx264", "-preset", "ultrafast",
                        "-tune", "zerolatency", "-crf", "23", "-pix_fmt", "yuv420p",
                    ])
                    if not mute_requested:
                        ff_cmd.extend(["-c:a", "aac", "-b:a", "128k"])
                    ff_cmd.extend(["-f", "matroska", "pipe:1"])
                    play_cmd = [
                        ffplay_exe, "-hide_banner", "-loglevel", "error", "-autoexit",
                        "-window_title", win_title, "-x", "640", "-y", "360", "-i", "pipe:0",
                    ]

                ff_p: subprocess.Popen | None = None
                pl_p: subprocess.Popen | None = None
                try:
                    ff_p = subprocess.Popen(
                        ff_cmd, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                        creationflags=CREATE_NO_WINDOW,
                    )
                    self.ffplay_pipe_process = ff_p
                    pl_p = subprocess.Popen(
                        play_cmd, stdin=ff_p.stdout, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE,
                        text=True, encoding="utf-8", errors="replace", creationflags=CREATE_NO_WINDOW,
                    )
                    if ff_p.stdout is not None:
                        ff_p.stdout.close()
                    self.ffplay_process = pl_p
                    _, perr = pl_p.communicate()
                    try:
                        ff_p.wait(timeout=1.5)
                    except Exception:
                        kill_process_tree(ff_p, non_blocking=True)
                    return int(pl_p.returncode or 0), (perr or "").strip(), time.time() - t0
                except Exception as exc:
                    return -1, str(exc), time.time() - t0
                finally:
                    if pl_p is not None and pl_p.poll() is None:
                        kill_process_tree(pl_p, non_blocking=True)
                    if ff_p is not None and ff_p.poll() is None:
                        kill_process_tree(ff_p, non_blocking=True)

            cmd = [
                ffplay_exe, "-hide_banner", "-loglevel", "error",
                "-ss", f"{start_sec:.3f}", "-t", f"{clip_dur:.3f}",
                "-autoexit", "-window_title", win_title,
            ]
            if headers_arg and not is_local_in:
                cmd.extend(["-headers", headers_arg])
            if mute_requested and not audio_only:
                cmd.append("-an")
            if audio_only:
                cmd.extend(["-vn", "-showmode", "waves", "-x", "640", "-y", "200"])
            else:
                cmd.extend(["-x", "640", "-y", "360"])
            cmd.append(play_input)
            proc: subprocess.Popen | None = None
            try:
                proc = subprocess.Popen(
                    cmd, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE,
                    text=True, encoding="utf-8", errors="replace", creationflags=CREATE_NO_WINDOW,
                )
                self.ffplay_process = proc
                _, err_t = proc.communicate()
                return int(proc.returncode or 0), (err_t or "").strip(), time.time() - t0
            except Exception as exc:
                return -1, str(exc), time.time() - t0
            finally:
                if proc is not None and proc.poll() is None:
                    kill_process_tree(proc, non_blocking=True)

        try:
            rc, err_out, elapsed = _launch_once(v_url, a_url, headers, is_combined)
            if req_id == self._ffplay_req_id and rc != 0 and had_cached and elapsed < 2.5:
                v2, a2, h2, c2, _ = self._ensure_cached_stream_for_url(url, True, cookies_browser, cookies_file)
                if req_id == self._ffplay_req_id and v2:
                    rc, err_out, elapsed = _launch_once(v2, a2, h2, c2)
            if req_id == self._ffplay_req_id and rc != 0 and local_media is None and not is_suno_url(url) and not (v_url and os.path.isfile(v_url)):
                fb = self._ensure_local_preview_file(url, cookies_browser, cookies_file, cancel_check=lambda: req_id != self._ffplay_req_id)
                if req_id == self._ffplay_req_id and fb:
                    rc, err_out, elapsed = _launch_once(fb, fb, {}, True)
            if req_id == self._ffplay_req_id:
                if rc == 0:
                    self._set_status("Попередній перегляд фрагмента завершено.", "muted")
                elif err_out:
                    self._set_status(f"Помилка прев'ю (ffplay): {err_out[:120]}", "warning")
        finally:
            if req_id == self._ffplay_req_id:
                self._ffplay_active = False
                self.ffplay_process = None
                self.ffplay_pipe_process = None
                self._emit("ffplay_state", {"playing": False, "loading": False})

    # ------------------------------------------------------------------
    # Черга та завантаження / локальна обробка / Suno / gallery-dl
    # ------------------------------------------------------------------
    def make_task_from_payload(self, payload: dict[str, Any]) -> QueueItem:
        self._queue_id_counter += 1
        raw_url = str(payload.get("url") or "").strip()
        local_norm = normalize_local_media_path(raw_url)
        url = local_norm if local_norm is not None else raw_url

        title = str(payload.get("title") or "").strip()
        if not title and isinstance(self.last_preview_info, dict) and self._last_inspected_url == url:
            title = str(self.last_preview_info.get("title") or "")

        out_dir = str(payload.get("output_dir") or self.config.get("output_dir") or get_default_downloads_dir()).strip()
        return QueueItem(
            item_id=self._queue_id_counter,
            url=url,
            title=title,
            mode=str(payload.get("mode") or self.config.get("mode") or MODE_VIDEO),
            quality=str(payload.get("quality") or self.config.get("quality") or QUALITY_BEST),
            audio_quality=str(payload.get("audio_quality") or self.config.get("audio_quality") or AUDIO_Q_MP3_320),
            mute_audio=bool(payload.get("mute_audio", self.config.get("mute_audio", False))),
            output_dir=out_dir,
            allow_overwrite=bool(payload.get("overwrite", self.config.get("overwrite", False))),
            allow_playlist=bool(payload.get("playlist", self.config.get("playlist", False))),
            clip_enabled=bool(payload.get("clip_enabled", False)),
            clip_start=str(payload.get("clip_start") or "").strip(),
            clip_end=str(payload.get("clip_end") or "").strip(),
            clip_output_mode=str(payload.get("clip_output_mode") or self.config.get("clip_output_mode") or CLIP_OUT_MP4),
            cookies_browser=str(payload.get("cookies_browser") or self.config.get("cookies_browser") or COOKIES_NONE),
            cookies_file=str(payload.get("cookies_file") or self.config.get("cookies_file") or "").strip(),
            sponsorblock=bool(payload.get("sponsorblock", self.config.get("sponsorblock", False))),
            gpu_accel=bool(payload.get("gpu_accel", self.config.get("gpu_accel", True))),
            fast_cut=bool(payload.get("fast_cut", self.config.get("fast_cut", False))),
            filename_template=str(payload.get("filename_template") or self.config.get("filename_template") or TEMPLATE_TITLE),
            speed_limit=str(payload.get("speed_limit") or self.config.get("speed_limit") or SPEED_UNLIMITED),
            clean_filenames=bool(payload.get("clean_filenames", self.config.get("clean_filenames", False))),
            status=QUEUE_WAITING,
        )

    def add_to_queue(self, payload: dict[str, Any]) -> dict[str, Any]:
        raw_url = str(payload.get("url") or "").strip()
        if not raw_url:
            self._set_status("Вставте посилання або файл, щоб додати в чергу.", "warning")
            return {"ok": False}
        item = self.make_task_from_payload(payload)
        self.download_queue.append(item)
        self._emit_queue()
        self._set_status(f"Додано в чергу ({len(self.download_queue)}).", "text")
        return {"ok": True, "count": len(self.download_queue), "item": item.to_ui_dict()}

    def remove_queue_item(self, item_id: int) -> dict[str, Any]:
        for idx, it in enumerate(self.download_queue):
            if it.item_id == int(item_id):
                if it.status.startswith(QUEUE_RUNNING):
                    self._set_status("Неможливо видалити активний елемент черги.", "warning")
                    return {"ok": False}
                self.download_queue.pop(idx)
                break
        self._emit_queue()
        return {"ok": True}

    def clear_queue(self) -> dict[str, Any]:
        self.download_queue = [it for it in self.download_queue if it.status.startswith(QUEUE_RUNNING)]
        self._emit_queue()
        return {"ok": True}

    def start_download(self, payload: dict[str, Any] | None = None, run_queue_only: bool = False) -> dict[str, Any]:
        if self.is_downloading or self.is_updating or self.is_bootstrapping_ytdlp:
            return {"ok": False, "error": "Зараз виконується інша операція."}

        self.stop_preview()
        payload = dict(payload or {})
        raw_url = str(payload.get("url") or "").strip()
        waiting_items = [it for it in self.download_queue if it.status == QUEUE_WAITING]

        if not run_queue_only and not raw_url and waiting_items:
            run_queue_only = True
        if not run_queue_only and not raw_url:
            self._set_status("Вставте посилання, оберіть локальний файл або додайте елементи в чергу.", "warning")
            return {"ok": False}

        local_direct = normalize_local_media_path(raw_url) if (not run_queue_only and raw_url) else None
        all_tasks_local = (
            (run_queue_only or local_direct is not None)
            and all(normalize_local_media_path(it.url) is not None for it in waiting_items)
            and (local_direct is not None or bool(waiting_items))
        )

        ytdlp_exe = find_ytdlp_exe()
        if ytdlp_exe is None and not all_tasks_local:
            self._start_ytdlp_bootstrap(on_ready=lambda: self.start_download(payload, run_queue_only=run_queue_only))
            return {"ok": True, "bootstrapping": True}
        if ytdlp_exe is None:
            ytdlp_exe = get_ytdlp_exe_path()

        if not self.ffmpeg_path:
            self.ffmpeg_path = find_ffmpeg()

        direct_task: QueueItem | None = None
        if not run_queue_only and raw_url:
            direct_task = self.make_task_from_payload(payload)
            if direct_task.clip_enabled:
                s_v = parse_timecode_to_seconds(direct_task.clip_start)
                e_v = parse_timecode_to_seconds(direct_task.clip_end)
                if s_v is None or e_v is None or e_v - s_v < 0.2:
                    self._set_status("Некоректний діапазон обрізки («Кінець» має бути більшим за «Початок»).", "warning")
                    return {"ok": False}
            try:
                os.makedirs(direct_task.output_dir, exist_ok=True)
            except OSError as exc:
                self._set_status(f"Не вдалося створити папку: {exc}", "danger")
                return {"ok": False}

        self._inspect_req_id += 1
        self._filmstrip_gen_id += 1
        self._thumb_req_id += 1
        self._kill_all_preview_processes()
        self.is_inspecting = False
        self._currently_inspecting_url = None
        self._emit("inspect_state", {"inspecting": False, "url": ""})

        try:
            parallel_workers = max(1, min(3, int(self.config.get("parallel_downloads") or 1)))
        except ValueError:
            parallel_workers = 1
        auto_copy = bool(self.config.get("auto_copy_clipboard", False))

        self.is_downloading = True
        self.cancel_requested = False
        self.cancel_event.clear()
        self._playlist_current_idx = 0
        self._playlist_total_count = 0
        self._emit_busy()
        self._emit_progress(0.0, indeterminate=True, stats="0%", force=True)

        threading.Thread(
            target=self._download_orchestrator_worker,
            args=(ytdlp_exe, direct_task, parallel_workers, auto_copy),
            daemon=True,
        ).start()
        return {"ok": True}

    def cancel_download(self) -> dict[str, Any]:
        if not self.is_downloading and not self.active_processes:
            return {"ok": False}
        self.cancel_requested = True
        self.cancel_event.set()
        self._set_status("Скасування та очищення тимчасових файлів...", "warning")
        self._log("⏹ Скасування завантаження користувачем...")

        with self._proc_lock:
            procs = list(self.active_processes)
        for p in procs:
            kill_process_tree(p, non_blocking=True)
            try:
                if p.stdout is not None:
                    p.stdout.close()
            except Exception:
                pass

        for it in self.download_queue:
            if it.status.startswith(QUEUE_RUNNING):
                it.status = QUEUE_WAITING
        self._emit_queue()

        self.is_downloading = False
        self._emit_busy()
        self._emit_progress(0.0, indeterminate=False, stats="Скасовано", force=True)
        self._set_status("Скасовано. Тимчасові файли видалено.", "warning")

        def _late_clean() -> None:
            time.sleep(0.5)
            self._cleanup_session_junk(preserve_active_preview=True)

        threading.Thread(target=_late_clean, daemon=True).start()
        return {"ok": True}

    def _build_ytdlp_command(
        self,
        ytdlp_exe: Path,
        task: QueueItem,
        use_impersonate_chrome: bool,
        embed_thumbnail: bool = True,
    ) -> list[str]:
        tmpl_str = TEMPLATE_MAP.get(task.filename_template, "%(title).180B.%(ext)s")
        if task.clip_enabled and task.clip_start and task.clip_end and not task.allow_playlist:
            clip_tag = format_clip_filename_tag(task.clip_start, task.clip_end)
            tmpl_str = tmpl_str.replace(".180B", ".150B").replace(".150B", ".140B")
            if tmpl_str.endswith(".%(ext)s"):
                tmpl_str = tmpl_str[: -len(".%(ext)s")] + f"{clip_tag}.%(ext)s"
        output_template = os.path.join(task.output_dir, tmpl_str)
        audio_only = is_audio_mode(task.mode)

        cmd = [
            str(ytdlp_exe), "--encoding", "utf-8", "--progress", "--newline", "--no-colors",
            "--windows-filenames", "--no-simulate",
            "--print", "before_dl:YOINK_TARGET_FILE|%(filename)s",
            "--print", "after_move:YOINK_FINAL_FILE|%(filepath)s",
            "--embed-metadata",
        ]
        if embed_thumbnail:
            cmd.extend(["--embed-thumbnail", "--convert-thumbnails", "jpg"])
        cmd.extend([
            "--concurrent-fragments", "4", "--retries", "5", "--fragment-retries", "5",
            "--progress-template", "download:YOINK_PROGRESS|%(progress._percent_str)s|%(progress._speed_str)s|%(progress._eta_str)s",
            "-o", output_template,
        ])
        cmd.extend(build_js_runtime_args())
        cmd.append("--ignore-errors" if task.allow_playlist else "--no-playlist")
        if task.allow_overwrite:
            cmd.extend(["--force-overwrites", "--no-continue"])
        else:
            cmd.extend(["--continue", "--no-overwrites", "--no-post-overwrites"])
        if use_impersonate_chrome:
            cmd.extend(["--impersonate", "chrome"])
        if self.ffmpeg_path:
            cmd.extend(["--ffmpeg-location", str(Path(self.ffmpeg_path).parent)])
        rate_val = SPEED_MAP.get(task.speed_limit)
        if rate_val:
            cmd.extend(["--limit-rate", rate_val])
        if task.clip_enabled and task.clip_start and task.clip_end:
            cmd.extend(["--no-embed-chapters", "--download-sections", f"*{task.clip_start}-{task.clip_end}"])
            use_fast = task.fast_cut and task.clip_output_mode == CLIP_OUT_MP4 and not audio_only
            if not use_fast:
                cmd.append("--force-keyframes-at-cuts")
        cmd.extend(build_cookies_args(task.cookies_browser, task.cookies_file))
        if task.sponsorblock:
            cmd.extend(["--sponsorblock-remove", "sponsor,selfpromo"])

        if audio_only:
            eff_aq = AUDIO_Q_M4A if task.mode == MODE_AUDIO_M4A else task.audio_quality
            if eff_aq == AUDIO_Q_M4A:
                cmd.extend(["-f", "ba[ext=m4a]/ba", "-x", "--audio-format", "m4a"])
            elif eff_aq == AUDIO_Q_MP3_192:
                cmd.extend(["-x", "--audio-format", "mp3", "--audio-quality", "192K"])
            else:
                cmd.extend(["-x", "--audio-format", "mp3", "--audio-quality", "320K"])
        else:
            max_h = QUALITY_HEIGHT_MAP.get(task.quality)
            if task.mute_audio:
                fmt = f"bv*[height<={max_h}]/b[height<={max_h}]/bv*/b" if max_h else "bv*/b"
            else:
                fmt = f"bv*[height<={max_h}]+ba/b[height<={max_h}]/bv*+ba/b" if max_h else "bv*+ba/b"
            pp_arg = "Merger+ffmpeg:-an -movflags +faststart" if task.mute_audio else "Merger+ffmpeg:-movflags +faststart"
            cmd.extend(["-f", fmt, "-S", "res,vcodec:h264,acodec:aac,ext:mp4:m4a", "--merge-output-format", "mp4", "--postprocessor-args", pp_arg])

        cmd.append(task.url)
        return cmd

    def _handle_progress_line(self, line: str, queued_task: QueueItem | None = None) -> None:
        if self.cancel_requested or self.cancel_event.is_set():
            return
        parts = line.split("|")
        if len(parts) < 4:
            return
        m_pct = re.search(r"(\d+(?:\.\d+)?)", parts[1].strip())
        pct = max(0.0, min(100.0, float(m_pct.group(1)))) if m_pct else 0.0
        spd = parts[2].strip()
        eta = parts[3].strip()
        stats_parts = []
        if self._playlist_total_count > 1 and self._playlist_current_idx > 0:
            stats_parts.append(f"{self._playlist_current_idx}/{self._playlist_total_count}")
        stats_parts.append(f"{pct:.1f}%")
        if spd and spd not in ("NA", "Unknown") and "Unknown" not in spd:
            stats_parts.append(spd)
        if eta and eta not in ("NA", "Unknown") and "Unknown" not in eta:
            stats_parts.append(f"ETA {eta}")
        self._emit_progress(pct, indeterminate=False, stats=" · ".join(stats_parts))
        if queued_task is not None:
            queued_task.status = f"{QUEUE_RUNNING} {pct:.0f}%"
            self._emit_queue()

    def _download_orchestrator_worker(
        self,
        ytdlp_exe: Path,
        direct_task: QueueItem | None,
        max_workers: int = 1,
        auto_copy_enabled: bool = False,
    ) -> None:
        last_success = False
        last_msg = "Завантаження завершено успішно!"
        last_already_exists = False
        self._last_download_warning = ""
        self._last_download_err_badge = ""
        max_workers = max(1, min(3, int(max_workers)))

        try:
            if direct_task is not None and not (self.cancel_requested or self.cancel_event.is_set()):
                last_success, last_msg, last_already_exists = self._execute_single_task(
                    ytdlp_exe, direct_task, is_queued=False, auto_copy_enabled=auto_copy_enabled
                )

            while not (self.cancel_requested or self.cancel_event.is_set()):
                waiting = [it for it in self.download_queue if it.status == QUEUE_WAITING]
                if not waiting:
                    break

                def _run_q(q_item: QueueItem) -> tuple[bool, str, bool, bool]:
                    if self.cancel_requested or self.cancel_event.is_set() or q_item not in self.download_queue:
                        return False, "Скасовано.", False, True
                    q_item.status = QUEUE_RUNNING
                    self._emit_queue()
                    ok_i, msg_i, ex_i = self._execute_single_task(ytdlp_exe, q_item, True, auto_copy_enabled)
                    return ok_i, msg_i, ex_i, False

                executor = concurrent.futures.ThreadPoolExecutor(max_workers=max_workers)
                try:
                    fut_map = {executor.submit(_run_q, it): it for it in waiting}
                    for fut in concurrent.futures.as_completed(fut_map):
                        item = fut_map[fut]
                        if self.cancel_requested or self.cancel_event.is_set():
                            for pf, pi in fut_map.items():
                                pf.cancel()
                                if pi.status.startswith(QUEUE_RUNNING):
                                    pi.status = QUEUE_WAITING
                            self._emit_queue()
                            break
                        try:
                            ok, msg, already_ex, skipped = fut.result()
                        except Exception as exc:
                            ok, msg, already_ex, skipped = False, str(exc), False, False
                        if skipped:
                            continue
                        if self.cancel_requested or self.cancel_event.is_set():
                            item.status = QUEUE_WAITING
                            self._emit_queue()
                            break
                        item.status = QUEUE_DONE if ok else QUEUE_ERROR
                        self._emit_queue()
                        last_success, last_msg, last_already_exists = ok, msg, already_ex
                finally:
                    executor.shutdown(wait=False, cancel_futures=True)
        except Exception as exc:
            self._debug_log("DOWNLOAD_EXC", f"Неочікуваний збій воркера: {traceback.format_exc()}")
            last_success = False
            last_msg = f"Внутрішня помилка завантаження: {exc}"
            last_already_exists = False
            self._last_download_warning = ""
            self._last_download_err_badge = type(exc).__name__
        finally:
            self._finish_download(
                last_success,
                last_msg,
                last_already_exists,
                self._last_download_warning,
                self._last_download_err_badge,
            )

    def _finish_download(
        self,
        success: bool,
        message: str,
        already_exists: bool = False,
        warning_detail: str = "",
        error_badge: str = "",
    ) -> None:
        was_cancelled = self.cancel_requested or self.cancel_event.is_set()
        self.is_downloading = False
        self._emit_busy()
        self._cleanup_session_junk(preserve_active_preview=True)
        self._debug_log("DOWNLOAD", f"Завершено (success={success}, cancelled={was_cancelled}, exists={already_exists}, warning={bool(warning_detail)})")

        if was_cancelled:
            self._emit_progress(0.0, indeterminate=False, stats="Скасовано", force=True)
            self._set_status("Скасовано. Тимчасові файли видалено.", "warning")
            return
        if success and already_exists:
            self._emit_progress(100.0, indeterminate=False, stats="Вже існує", force=True)
            self._set_status(message, "warning")
            self._log(f"ℹ {message}")
        elif success:
            base_stats = f"{self._playlist_total_count}/{self._playlist_total_count} · 100%" if self._playlist_total_count > 1 else "100%"
            if self._playlist_total_count > 1:
                message = f"Плейлист ({self._playlist_total_count} медіа) завантажено успішно!"
            if bool(self.config.get("auto_copy_clipboard", False)) and self.last_downloaded_file:
                message = "Завершено! Файл автоматично скопійовано в буфер (Ctrl+V)."
            if warning_detail:
                self._emit_progress(100.0, indeterminate=False, stats=f"{base_stats} · {warning_detail}", force=True)
                self._set_status("Завантаження завершено успішно. Під час завантаження виникла незначна помилка (деталі в журналі).", "warning")
                self._log(f"~ {message}")
            else:
                self._emit_progress(100.0, indeterminate=False, stats=base_stats, force=True)
                self._set_status(message, "success")
                self._log(f"✓ {message}")
            if bool(self.config.get("sound_finish", True)) and sys.platform == "win32":
                try:
                    import winsound
                    winsound.MessageBeep(winsound.MB_OK)
                except Exception:
                    pass
        else:
            badge_txt = (error_badge or "").strip() or summarize_ytdlp_error_badge(message)
            self._emit_progress(0.0, indeterminate=False, stats=badge_txt, force=True)
            tone = "warning" if message == CHROME_COOKIE_LOCK_HINT else "danger"
            self._set_status(message, tone)
            self._log(f"✕ {message}")

    def _run_ffmpeg_with_progress(
        self, cmd_without_output: list[str], tmp_out: Path, target_dur: float, queued_task: QueueItem | None
    ) -> tuple[int, str]:
        full_cmd = list(cmd_without_output) + ["-progress", "pipe:1", "-nostats", str(tmp_out)]
        err_lines: deque[str] = deque(maxlen=15)
        proc: subprocess.Popen | None = None

        def _drain_stderr(stream: Any) -> None:
            try:
                for ln in stream:
                    s = ln.strip()
                    if s:
                        err_lines.append(s)
            except Exception:
                pass
            finally:
                try:
                    stream.close()
                except Exception:
                    pass

        try:
            proc = subprocess.Popen(
                full_cmd, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                text=True, encoding="utf-8", errors="replace", bufsize=1, env=make_utf8_env(), creationflags=CREATE_NO_WINDOW,
            )
            self._register_proc(proc)
            if proc.stderr is not None:
                threading.Thread(target=_drain_stderr, args=(proc.stderr,), daemon=True).start()

            cur_sec = 0.0
            speed_str = ""
            speed_mult = 0.0
            last_emit = 0.0
            eff_dur = max(0.1, float(target_dur))

            assert proc.stdout is not None
            for raw_line in proc.stdout:
                if self.cancel_requested or self.cancel_event.is_set():
                    kill_process_tree(proc, non_blocking=False)
                    break
                line = raw_line.strip()
                if "=" not in line:
                    continue
                k, v = line.split("=", 1)
                k, v = k.strip(), v.strip()
                if k == "out_time_us":
                    try:
                        us_val = int(v)
                        if us_val >= 0:
                            cur_sec = us_val / 1_000_000.0
                    except ValueError:
                        pass
                elif k == "out_time" and cur_sec <= 0.0:
                    parsed_tc = parse_timecode_to_seconds(v)
                    if parsed_tc is not None and parsed_tc >= 0:
                        cur_sec = float(parsed_tc)
                elif k == "speed":
                    if v and v != "N/A":
                        speed_str = v
                        m_sp = re.match(r"(\d+(?:\.\d+)?)x", v)
                        speed_mult = float(m_sp.group(1)) if m_sp else 0.0
                elif k == "progress":
                    now = time.monotonic()
                    if v == "end":
                        self._handle_progress_line(f"YOINK_PROGRESS|99.5%|{speed_str or 'NA'}|00:00", queued_task)
                    elif now - last_emit >= 0.08:
                        last_emit = now
                        pct = min(99.0, max(0.0, (cur_sec / eff_dur) * 100.0))
                        eta_txt = format_duration(max(0.0, (eff_dur - cur_sec) / speed_mult)) if (speed_mult > 0.05 and eff_dur > cur_sec) else "NA"
                        self._handle_progress_line(f"YOINK_PROGRESS|{pct:.1f}%|{speed_str or 'NA'}|{eta_txt}", queued_task)

            if self.cancel_requested or self.cancel_event.is_set():
                kill_process_tree(proc, non_blocking=False)
                rc = -1
            else:
                rc = int(proc.wait() or 0)
            return rc, "\n".join(err_lines)
        except Exception as exc:
            if proc is not None and proc.poll() is None:
                kill_process_tree(proc, non_blocking=False)
            return -1, str(exc)
        finally:
            if proc is not None:
                self._unregister_proc(proc)
            if self.cancel_requested or self.cancel_event.is_set():
                tmp_out.unlink(missing_ok=True)

    def _execute_local_media_task(
        self, local_src: str, task: QueueItem, is_queued: bool, auto_copy_enabled: bool = False
    ) -> tuple[bool, str, bool]:
        src_path = Path(local_src)
        if not src_path.is_file():
            return False, f"Локальний файл не знайдено: {local_src}", False
        ffmpeg_exe = self.ffmpeg_path or find_ffmpeg()
        if not ffmpeg_exe:
            return False, f"Для обробки локальних файлів потрібен FFmpeg ({WINGET_FFMPEG_CMD}).", False

        os.makedirs(task.output_dir, exist_ok=True)
        self._session_output_dirs.add(task.output_dir)
        self._last_download_warning = ""
        self._last_download_err_badge = ""
        out_dir_path = Path(task.output_dir)

        info_loc, _, _, _, _ = inspect_local_media_file(str(src_path), ffprobe_exe=find_ffprobe(), ffmpeg_exe=None)
        total_dur = max(0.1, float(info_loc.get("duration") or 0.0))
        has_video = bool(info_loc.get("_local_has_video"))
        has_audio = bool(info_loc.get("_local_has_audio"))
        has_cover = bool(info_loc.get("_local_has_cover"))
        v_codec = str(info_loc.get("_local_v_codec") or "").lower()
        a_codec = str(info_loc.get("_local_a_codec") or "").lower()
        src_height = int(info_loc.get("_local_height") or 0)

        audio_only = is_audio_mode(task.mode) or not has_video
        s_sec, e_sec = 0.0, total_dur
        if task.clip_enabled:
            ps = parse_timecode_to_seconds(task.clip_start)
            pe = parse_timecode_to_seconds(task.clip_end)
            if ps is not None and pe is not None and pe > ps:
                s_sec = max(0.0, float(ps))
                e_sec = min(total_dur, float(pe)) if total_dur > 0.2 else float(pe)
                if e_sec <= s_sec:
                    e_sec = float(pe)
        clip_dur = max(0.1, e_sec - s_sec) if task.clip_enabled else total_dur

        max_h = QUALITY_HEIGHT_MAP.get(task.quality) if not audio_only else None
        need_scale = bool(max_h is not None and src_height > max_h)
        eff_aq = AUDIO_Q_M4A if task.mode == MODE_AUDIO_M4A else task.audio_quality

        if audio_only:
            out_ext = ".m4a" if eff_aq == AUDIO_Q_M4A else ".mp3"
            suffix_parts = [format_clip_filename_tag(task.clip_start, task.clip_end)] if task.clip_enabled else ["_converted"]
        elif task.clip_enabled and task.clip_output_mode == CLIP_OUT_GIF:
            out_ext = ".gif"
            suffix_parts = [format_clip_filename_tag(task.clip_start, task.clip_end)]
        elif task.clip_enabled and task.clip_output_mode == CLIP_OUT_10MB:
            out_ext = ".mp4"
            suffix_parts = [format_clip_filename_tag(task.clip_start, task.clip_end), "_10mb"]
        else:
            out_ext = ".mp4"
            suffix_parts = []
            if task.clip_enabled:
                suffix_parts.append(format_clip_filename_tag(task.clip_start, task.clip_end))
            if need_scale and max_h is not None:
                suffix_parts.append(f"_{max_h}p")
            if task.mute_audio:
                suffix_parts.append("_muted")
            if not suffix_parts:
                suffix_parts.append("_converted")

        out_path = build_safe_local_output_path(
            src_path=src_path, output_dir=out_dir_path, suffix_tag="".join(suffix_parts), out_ext=out_ext,
            clean_names=task.clean_filenames, allow_overwrite=task.allow_overwrite,
        )
        tmp_out = out_path.with_name(f"{out_path.stem}.{os.getpid()}_{threading.get_ident()}.temp{out_ext}")
        queued_ref = task if is_queued else None

        self._emit_progress(0.0, indeterminate=False, stats="0%", force=True)
        self._log("─" * 56)
        self._log(f"{'[Черга] ' if is_queued else ''}Локальний файл: {src_path.name} → {out_path.name}")
        self._set_status(f"Обробка локального файлу: {src_path.name}...", "text")

        rc, err_msg = -1, ""
        try:
            if audio_only:
                if not has_audio and has_video:
                    return False, "У вибраному відеофайлі відсутня аудіодоріжка.", False
                cmd = [ffmpeg_exe, "-y", "-hide_banner", "-loglevel", "error"]
                if task.clip_enabled:
                    cmd.extend(["-ss", f"{s_sec:.3f}", "-i", str(src_path), "-t", f"{clip_dur:.3f}"])
                else:
                    cmd.extend(["-i", str(src_path)])
                cmd.extend(["-map", "0:a:0"])
                if not has_video and has_cover:
                    cmd.extend(["-map", "0:v:0?", "-c:v", "copy"])
                else:
                    cmd.append("-vn")
                cmd.extend(["-map_metadata", "0", "-map_chapters", "-1", "-metadata", "TLEN=", "-metadata", "duration="])
                if out_ext == ".mp3":
                    cmd.extend(["-c:a", "libmp3lame", "-b:a", "192k" if eff_aq == AUDIO_Q_MP3_192 else "320k", "-id3v2_version", "3", "-write_xing", "1"])
                else:
                    cmd.extend(["-c:a", "copy"] if (a_codec == "aac" and not task.clip_enabled) else ["-c:a", "aac", "-b:a", "256k"])
                    cmd.extend(["-avoid_negative_ts", "make_zero", "-movflags", "+faststart"])
                rc, err_msg = self._run_ffmpeg_with_progress(cmd, tmp_out, clip_dur, queued_ref)
            elif task.clip_enabled and task.clip_output_mode == CLIP_OUT_GIF:
                pre_ss = max(0.0, s_sec - 4.0)
                post_ss = max(0.0, s_sec - pre_ss)
                vf_gif = "fps=15,scale=480:-1:flags=lanczos,split[s0][s1];[s0]palettegen=stats_mode=diff[p];[s1][p]paletteuse=dither=bayer:bayer_scale=5"
                cmd = [ffmpeg_exe, "-y", "-hide_banner", "-loglevel", "error"]
                if pre_ss > 0.001:
                    cmd.extend(["-ss", f"{pre_ss:.3f}"])
                cmd.extend(["-i", str(src_path)])
                if post_ss > 0.001:
                    cmd.extend(["-ss", f"{post_ss:.3f}"])
                cmd.extend(["-t", f"{clip_dur:.3f}", "-vf", vf_gif, "-loop", "0"])
                rc, err_msg = self._run_ffmpeg_with_progress(cmd, tmp_out, clip_dur, queued_ref)
            elif task.clip_enabled and task.clip_output_mode == CLIP_OUT_10MB:
                mute_eff = bool(task.mute_audio or not has_audio)
                plan = plan_under_10mb_encode(
                    clip_dur,
                    mute_audio=mute_eff,
                    user_max_h=max_h if (need_scale and max_h) else None,
                )
                audio_kbps = int(plan["audio_kbps"])
                audio_ch = int(plan["audio_channels"])
                video_kbps = int(plan["video_kbps"])
                eff_max_h: int | None = plan["scale_max_h"]
                if plan["low_quality_warning"]:
                    self._log(
                        f"⚠ [Стиснення ≤ 10 МБ] Відео дуже довге ({clip_dur:.0f} с): "
                        f"для ліміту 10 МБ якість буде мінімальною ({video_kbps} kbps, ≤360p)."
                    )
                primary_enc = self._get_active_video_encoder(task.gpu_accel)
                encoders = [primary_enc] if primary_enc == "libx264" else [primary_enc, "libx264"]
                pre_ss = max(0.0, s_sec - 4.0)
                post_ss = max(0.0, s_sec - pre_ss)

                def _run_local_10mb_pass(pass_v_kbps: int, pass_max_h: int | None, pass_label: str) -> tuple[int, str, str]:
                    vf_arg = build_under_10mb_vf(pass_max_h)
                    scale_note = f", ≤{pass_max_h}p" if pass_max_h else ""
                    self._set_status(f"Стиснення ≤ 10 МБ {pass_label}({primary_enc}, ~{pass_v_kbps} kbps{scale_note})...", "text")
                    last_rc, last_err, used_enc = -1, "", primary_enc
                    for idx_e, enc in enumerate(encoders):
                        if idx_e > 0:
                            self._log(f"[Стиснення ≤ 10 МБ] Кодер {encoders[0]} не спрацював — fallback на libx264...")
                        cmd = [ffmpeg_exe, "-y", "-hide_banner", "-loglevel", "error"]
                        if pre_ss > 0.001:
                            cmd.extend(["-ss", f"{pre_ss:.3f}"])
                        cmd.extend(["-i", str(src_path)])
                        if post_ss > 0.001:
                            cmd.extend(["-ss", f"{post_ss:.3f}"])
                        cmd.extend(["-t", f"{clip_dur:.3f}", "-map", "0:v:0", "-vf", vf_arg])
                        cmd.extend(build_video_encoder_args(enc, video_kbps=pass_v_kbps))
                        if mute_eff:
                            cmd.append("-an")
                        else:
                            a_args = ["-map", "0:a:0?", "-c:a", "aac", "-b:a", f"{audio_kbps}k"]
                            if audio_ch == 1:
                                a_args.extend(["-ac", "1"])
                            cmd.extend(a_args)
                        cmd.extend(["-map_metadata", "0", "-map_chapters", "-1", "-movflags", "+faststart"])
                        last_rc, last_err = self._run_ffmpeg_with_progress(cmd, tmp_out, clip_dur, queued_ref)
                        used_enc = enc
                        if (last_rc == 0 and tmp_out.is_file() and tmp_out.stat().st_size > 0) or self.cancel_requested or self.cancel_event.is_set():
                            break
                        tmp_out.unlink(missing_ok=True)
                    return last_rc, last_err, used_enc

                rc, err_msg, used_enc = _run_local_10mb_pass(video_kbps, eff_max_h, "")
                if rc == 0 and tmp_out.is_file() and not (self.cancel_requested or self.cancel_event.is_set()):
                    actual_mb = os.path.getsize(tmp_out) / (1024 * 1024)
                    if actual_mb > 9.90:
                        retry_kbps = max(64, int(video_kbps * (9.2 / actual_mb)))
                        retry_h = step_down_height(eff_max_h)
                        self._log(
                            f"[Стиснення ≤ 10 МБ] Прохід 1: {actual_mb:.2f} МБ (> 9.90 МБ) — "
                            f"авто-повтор ({retry_kbps} kbps, ≤{retry_h}p)..."
                        )
                        tmp_out.unlink(missing_ok=True)
                        rc, err_msg, used_enc = _run_local_10mb_pass(retry_kbps, retry_h, "[повтор] ")
                    if rc == 0 and tmp_out.is_file():
                        final_mb = os.path.getsize(tmp_out) / (1024 * 1024)
                        self._log(f"[Стиснення ≤ 10 МБ] Фінальний розмір ({used_enc}): {final_mb:.2f} МБ")
            else:
                mute_eff = bool(task.mute_audio or not has_audio)
                can_copy = v_codec in ("h264", "avc1") and not need_scale and (not task.clip_enabled or bool(task.fast_cut))
                if can_copy:
                    self._log("[FFmpeg] Кодування: stream copy (+faststart)")
                    cmd = [ffmpeg_exe, "-y", "-hide_banner", "-loglevel", "error"]
                    if task.clip_enabled:
                        cmd.extend(["-ss", f"{s_sec:.3f}", "-i", str(src_path), "-t", f"{clip_dur:.3f}"])
                    else:
                        cmd.extend(["-i", str(src_path)])
                    cmd.extend(["-map", "0:v:0"])
                    cmd.extend(["-an"] if mute_eff else ["-map", "0:a:0?"])
                    cmd.extend(["-c:v", "copy"])
                    if not mute_eff:
                        cmd.extend(["-c:a", "copy"] if a_codec in ("aac", "mp3") else ["-c:a", "aac", "-b:a", "192k"])
                    cmd.extend(["-map_metadata", "0", "-map_chapters", "-1", "-avoid_negative_ts", "make_zero", "-movflags", "+faststart"])
                    rc, err_msg = self._run_ffmpeg_with_progress(cmd, tmp_out, clip_dur, queued_ref)
                else:
                    primary_enc = self._get_active_video_encoder(task.gpu_accel)
                    encoders = [primary_enc] if primary_enc == "libx264" else [primary_enc, "libx264"]
                    pre_ss = max(0.0, s_sec - 4.0) if task.clip_enabled else 0.0
                    post_ss = max(0.0, s_sec - pre_ss) if task.clip_enabled else 0.0
                    self._log(f"[FFmpeg] Кодування: {primary_enc} (точна обробка H.264 +faststart)")
                    for idx_e, enc in enumerate(encoders):
                        if idx_e > 0:
                            self._log(f"[FFmpeg] Кодер {encoders[0]} не спрацював — fallback на libx264...")
                        cmd = [ffmpeg_exe, "-y", "-hide_banner", "-loglevel", "error"]
                        if task.clip_enabled and pre_ss > 0.001:
                            cmd.extend(["-ss", f"{pre_ss:.3f}"])
                        cmd.extend(["-i", str(src_path)])
                        if task.clip_enabled and post_ss > 0.001:
                            cmd.extend(["-ss", f"{post_ss:.3f}"])
                        if task.clip_enabled:
                            cmd.extend(["-t", f"{clip_dur:.3f}"])
                        cmd.extend(["-map", "0:v:0", "-vf", f"scale=-2:{max_h}" if (need_scale and max_h) else "pad=ceil(iw/2)*2:ceil(ih/2)*2"])
                        cmd.extend(build_video_encoder_args(enc, video_kbps=None))
                        cmd.extend(["-an"] if mute_eff else ["-map", "0:a:0?", "-c:a", "aac", "-b:a", "192k"])
                        cmd.extend(["-map_metadata", "0", "-map_chapters", "-1", "-movflags", "+faststart"])
                        rc, err_msg = self._run_ffmpeg_with_progress(cmd, tmp_out, clip_dur, queued_ref)
                        if (rc == 0 and tmp_out.is_file() and tmp_out.stat().st_size > 0) or self.cancel_requested or self.cancel_event.is_set():
                            break
                        tmp_out.unlink(missing_ok=True)

            if self.cancel_requested or self.cancel_event.is_set():
                tmp_out.unlink(missing_ok=True)
                return False, "Скасовано. Недописаний вихідний файл видалено.", False

            if rc == 0 and tmp_out.is_file() and tmp_out.stat().st_size > 0:
                safe_atomic_replace(tmp_out, out_path)
                final_str = str(out_path)
                self._enable_post_download(final_str)
                if auto_copy_enabled:
                    copy_file_to_clipboard_cf_hdrop(final_str)
                    self._log(f"📋 Автокопіювання: «{out_path.name}» у буфері обміну")
                self.add_to_history(out_path.stem, str(src_path), f"Локальний · {format_task_badge(task)}", final_str)
                self._log(f"✓ Збережено: {out_path.name} ({out_path.stat().st_size / (1024 * 1024):.2f} МБ) · оригінал недоторканий")
                return True, f"Локальний файл оброблено: {out_path.name}", False

            tmp_out.unlink(missing_ok=True)
            short_err = format_log_tail(err_msg or f"FFmpeg код {rc}", 2)
            self._debug_log("LOCAL_ERR", f"FFmpeg code={rc}, src={src_path}: {err_msg}")
            return False, f"Помилка обробки локального файлу: {short_err}", False
        finally:
            if tmp_out.exists():
                tmp_out.unlink(missing_ok=True)

    def _execute_suno_task(self, task: QueueItem, is_queued: bool, auto_copy_enabled: bool = False) -> tuple[bool, str, bool]:
        os.makedirs(task.output_dir, exist_ok=True)
        self._session_output_dirs.add(task.output_dir)
        self._last_download_warning = ""
        self._last_download_err_badge = ""
        ffmpeg_exe = self.ffmpeg_path or find_ffmpeg()
        if not ffmpeg_exe:
            return False, "Для завантаження треків Suno потрібен FFmpeg.", False

        self._emit_progress(0.0, indeterminate=True, stats="Suno", force=True)
        self._set_status("Отримання метаданих треку Suno...", "text")
        self._log("─" * 56)
        self._log(f"{'[Черга] ' if is_queued else ''}Старт (Suno): {task.url}")

        info: dict[str, Any] | None = None
        if isinstance(self.last_preview_info, dict) and self.last_preview_info.get("_yoink_source") == "suno" and self._last_inspected_url == task.url:
            info = self.last_preview_info
        else:
            try:
                info = fetch_suno_track_info(task.url, ffprobe_exe=find_ffprobe(), debug_log_fn=self._debug_log)
            except Exception as exc:
                return False, f"Не вдалося отримати метадані Suno: {exc}", False

        if self.cancel_requested or self.cancel_event.is_set():
            return False, "Скасовано.", False

        title = str(info.get("title") or "Suno Track").strip()
        uploader = str(info.get("uploader") or "Suno").strip()
        audio_url = str(info.get("_suno_audio_url") or "").strip()
        video_url = str(info.get("_suno_video_url") or "").strip()
        thumb_url = str(info.get("thumbnail") or "").strip()
        total_dur = float(info.get("duration") or 0.0)

        audio_only = is_audio_mode(task.mode) or (not video_url)
        if audio_only and not audio_url:
            audio_url = video_url
        if not (audio_url if audio_only else video_url):
            return False, "Не знайдено аудіопотік Suno.", False

        raw_base = f"{uploader} - {title}" if (task.filename_template == TEMPLATE_AUTHOR_TITLE and uploader) else (
            f"{datetime.now().strftime('%Y%m%d')} - {title}" if task.filename_template == TEMPLATE_DATE_TITLE else title
        )
        safe_base = (re.sub(r'[<>:"/\\|?*\x00-\x1f]+', "_", raw_base).strip(" .") or "Suno_Track")[:160]
        eff_aq = AUDIO_Q_M4A if task.mode == MODE_AUDIO_M4A else (task.audio_quality if task.audio_quality in AUDIO_QUALITY_OPTIONS else AUDIO_Q_MP3_320)
        out_ext = (".m4a" if eff_aq == AUDIO_Q_M4A else ".mp3") if audio_only else ".mp4"

        clip_start_sec: float | None = None
        clip_dur_sec: float | None = None
        if task.clip_enabled and task.clip_start and task.clip_end:
            sv = parse_timecode_to_seconds(task.clip_start)
            ev = parse_timecode_to_seconds(task.clip_end)
            if sv is not None and ev is not None and ev > sv:
                clip_start_sec, clip_dur_sec = float(sv), float(ev - sv)
                safe_base = f"{safe_base[:140]}{format_clip_filename_tag(task.clip_start, task.clip_end)}"

        out_path = Path(task.output_dir) / f"{safe_base}{out_ext}"
        if out_path.is_file() and not task.allow_overwrite:
            self._enable_post_download(str(out_path))
            return True, "Файл уже існує в папці (увімкніть перезапис, щоб завантажити знову)", True

        uid = f"{os.getpid()}_{threading.get_ident()}_{int(time.time() * 1000)}"
        tmp_out = out_path.with_name(f"{out_path.stem}.{uid}.temp{out_ext}")
        src_url = audio_url if audio_only else video_url
        src_ext = ".m4a" if ".m4a" in src_url.lower() else (".mp4" if ".mp4" in src_url.lower() else ".mp3")
        local_src = Path(task.output_dir) / f".suno_src_{uid}{src_ext}"
        cover_tmp: Path | None = None
        target_dur = clip_dur_sec if (clip_dur_sec and clip_dur_sec > 0) else max(0.1, total_dur)

        try:
            self._set_status(f"Завантаження потоку Suno: {title[:44]}...", "text")
            dl_ok = False
            dl_err = ""
            for cand_u in ([src_url, video_url] if (audio_only and video_url and video_url != src_url) else [src_url]):
                if not cand_u:
                    continue
                try:
                    dl_ok = download_suno_url_to_file(
                        cand_u, local_src,
                        cancel_check=lambda: self.cancel_requested or self.cancel_event.is_set(),
                        progress_cb=lambda d, t: self._handle_progress_line(f"YOINK_PROGRESS|{min(65.0, d / t * 65.0):.1f}%|HTTP|—", task if is_queued else None) if t > 0 else None,
                    )
                    if dl_ok:
                        break
                except Exception as exc:
                    dl_err = str(exc)
            if self.cancel_requested or self.cancel_event.is_set():
                return False, "Скасовано.", False
            if not dl_ok:
                return False, f"Не вдалося завантажити потік Suno: {dl_err or 'порожня відповідь'}", False

            if thumb_url.startswith("http"):
                raw_cov = Path(task.output_dir) / f".suno_cover_raw_{uid}.img"
                try:
                    if download_suno_url_to_file(thumb_url, raw_cov, timeout=10.0):
                        cover_tmp = Path(task.output_dir) / f".suno_cover_{uid}.jpg"
                        Image, _ = _get_pil()
                        if Image is not None:
                            with Image.open(raw_cov) as im_c:
                                im_c.convert("RGB").save(cover_tmp, format="JPEG", quality=92)
                        else:
                            os.replace(raw_cov, cover_tmp)
                except Exception:
                    cover_tmp = None
                finally:
                    raw_cov.unlink(missing_ok=True)

            cmd = [ffmpeg_exe, "-y", "-hide_banner", "-loglevel", "error"]
            has_clip = bool(clip_dur_sec and clip_dur_sec > 0)
            eff_start = float(clip_start_sec or 0.0)
            pre_ss = max(0.0, eff_start - 4.0) if has_clip else 0.0
            post_ss = max(0.0, eff_start - pre_ss) if has_clip else 0.0
            if pre_ss > 0.001:
                cmd.extend(["-ss", f"{pre_ss:.3f}"])
            cmd.extend(["-i", str(local_src)])

            has_cov = cover_tmp is not None and cover_tmp.is_file()
            if audio_only:
                if has_cov:
                    cmd.extend(["-i", str(cover_tmp), "-map", "0:a:0", "-map", "1:v:0", "-c:v", "mjpeg", "-disposition:v:0", "attached_pic"])
                else:
                    cmd.extend(["-map", "0:a:0"])
                if has_clip:
                    cmd.extend(["-af", f"atrim=start={post_ss:.3f}:duration={clip_dur_sec:.3f},asetpts=PTS-STARTPTS"])
                if eff_aq == AUDIO_Q_M4A:
                    cmd.extend(["-c:a", "aac", "-b:a", "256k", "-movflags", "+faststart"])
                else:
                    cmd.extend(["-c:a", "libmp3lame", "-b:a", "192k" if eff_aq == AUDIO_Q_MP3_192 else "320k", "-id3v2_version", "3", "-write_xing", "1"])
            else:
                if post_ss > 0.001:
                    cmd.extend(["-ss", f"{post_ss:.3f}"])
                if clip_dur_sec:
                    cmd.extend(["-t", f"{clip_dur_sec:.3f}"])
                if task.clip_enabled and not task.fast_cut:
                    cmd.extend(build_video_encoder_args(self._get_active_video_encoder(task.gpu_accel)))
                else:
                    cmd.extend(["-c:v", "copy"])
                cmd.extend(["-an"] if task.mute_audio else ["-c:a", "aac", "-b:a", "192k"])
                cmd.extend(["-movflags", "+faststart"])

            cmd.extend(["-metadata", f"title={title}", "-metadata", f"artist={uploader}", "-map_chapters", "-1"])
            rc, err_msg = self._run_ffmpeg_with_progress(cmd, tmp_out, target_dur, task if is_queued else None)
            if self.cancel_requested or self.cancel_event.is_set():
                return False, "Скасовано.", False
            if rc != 0 or not tmp_out.is_file() or tmp_out.stat().st_size <= 0:
                return False, f"Помилка завантаження Suno: {err_msg[:160]}", False

            safe_atomic_replace(tmp_out, out_path)
            final_file = str(out_path)
            if not audio_only and task.clip_enabled and self.ffmpeg_path:
                if task.clip_output_mode == CLIP_OUT_GIF:
                    final_file = self._convert_clip_to_gif(final_file, self.ffmpeg_path) or final_file
                elif task.clip_output_mode == CLIP_OUT_10MB:
                    final_file = self._compress_clip_under_10mb(final_file, self.ffmpeg_path, task.clip_start, task.clip_end, task.mute_audio, task.gpu_accel) or final_file
            if task.clean_filenames:
                final_file = sanitize_clean_filename(final_file, allow_overwrite=task.allow_overwrite)

            self._enable_post_download(final_file)
            if auto_copy_enabled:
                copy_file_to_clipboard_cf_hdrop(final_file)
            self.add_to_history(title, task.url, f"Suno · {eff_aq}" if audio_only else "Suno · MP4", final_file)
            self._log(f"Файл (Suno): {Path(final_file).name}")
            return True, "Трек Suno завантажено успішно!", False
        finally:
            local_src.unlink(missing_ok=True)
            if cover_tmp is not None:
                cover_tmp.unlink(missing_ok=True)
            tmp_out.unlink(missing_ok=True)

    def _execute_gallery_task(self, task: QueueItem, is_queued: bool, auto_copy_enabled: bool = False) -> tuple[bool, str, bool]:
        if self.cancel_requested or self.cancel_event.is_set():
            return False, "Скасовано.", False
        os.makedirs(task.output_dir, exist_ok=True)
        self._session_output_dirs.add(task.output_dir)
        self._last_download_warning = ""
        self._last_download_err_badge = ""

        self._emit_progress(0.0, indeterminate=True, stats="Галерея", force=True)
        self._log("─" * 56)
        self._log(f"{'[Черга] ' if is_queued else ''}Фото / галерея (gallery-dl): {task.url}")

        try:
            gdl_exe = ensure_gallery_dl_exe(
                progress_cb=lambda s: self._set_status(s, "text"),
                cancel_check=lambda: self.cancel_requested or self.cancel_event.is_set(),
            )
        except InterruptedError:
            return False, "Скасовано.", False
        except Exception as exc:
            return False, f"Не вдалося завантажити gallery-dl.exe: {exc}", False

        tmp_gal_dir = Path(tempfile.mkdtemp(prefix=f"yoinkdl_gal_{os.getpid()}_"))
        cmd = build_gallery_dl_command(
            gdl_exe, task.url, tmp_gal_dir,
            allow_playlist=task.allow_playlist,
            cookies_browser=task.cookies_browser,
            cookies_file=task.cookies_file,
        )
        proc: subprocess.Popen | None = None
        err_tail: deque[str] = deque(maxlen=12)
        dl_count = 0
        try:
            self._set_status("Завантаження зображень через gallery-dl...", "text")
            proc = subprocess.Popen(
                cmd, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                text=True, encoding="utf-8", errors="replace", bufsize=1, env=make_utf8_env(), creationflags=CREATE_NO_WINDOW,
            )
            self._register_proc(proc)
            assert proc.stdout is not None
            for raw_line in proc.stdout:
                if self.cancel_requested or self.cancel_event.is_set():
                    kill_process_tree(proc, non_blocking=False)
                    break
                line = raw_line.strip()
                if not line:
                    continue
                err_tail.append(line)
                if str(tmp_gal_dir) in line or line.startswith("#"):
                    dl_count += 1
                    self._set_status(f"Завантажено зображень: {dl_count}...", "text")
                self._log(f"[gallery-dl] {line}")

            if self.cancel_requested or self.cancel_event.is_set():
                kill_process_tree(proc, non_blocking=False)
                return False, "Скасовано.", False

            rc = int(proc.wait() or 0)
            gal_folder = derive_gallery_folder_name(task.url, preferred_title=task.title, clean_names=task.clean_filenames)
            moved, created_sub = organize_downloaded_gallery_files(
                tmp_gal_dir, Path(task.output_dir), gal_folder,
                clean_names=task.clean_filenames, allow_overwrite=task.allow_overwrite,
            )
            if not moved:
                return False, f"Не вдалося завантажити зображення ({format_log_tail(err_tail, 2) or f'код {rc}'}).", False

            primary = str(moved[0])
            self._enable_post_download(primary)
            if len(moved) == 1:
                if auto_copy_enabled:
                    copy_file_to_clipboard_cf_hdrop(primary)
                self.add_to_history(moved[0].stem, task.url, "🖼 Зображення", primary)
                self._log(f"✓ Збережено зображення: {moved[0].name}")
                return True, f"Зображення збережено: {moved[0].name}", False

            assert created_sub is not None
            self.add_to_history(f"{created_sub.name} ({len(moved)} фото)", task.url, f"🖼 Галерея ({len(moved)})", primary)
            self._log(f"✓ Збережено {len(moved)} фото в підпапку: {created_sub}")
            return True, f"Галерею збережено ({len(moved)} фото) у папку «{created_sub.name}»!", False
        except Exception as exc:
            if proc is not None and proc.poll() is None:
                kill_process_tree(proc, non_blocking=False)
            return False, f"Помилка завантаження галереї: {exc}", False
        finally:
            if proc is not None:
                self._unregister_proc(proc)
            shutil.rmtree(tmp_gal_dir, ignore_errors=True)

    def _execute_single_task(
        self, ytdlp_exe: Path, task: QueueItem, is_queued: bool, auto_copy_enabled: bool = False
    ) -> tuple[bool, str, bool]:
        if self.cancel_requested or self.cancel_event.is_set():
            return False, "Скасовано.", False

        local_src = normalize_local_media_path(task.url)
        if local_src is not None:
            return self._execute_local_media_task(local_src, task, is_queued, auto_copy_enabled)
        if is_suno_url(task.url):
            return self._execute_suno_task(task, is_queued, auto_copy_enabled)
        if is_direct_gallery_url(task.url):
            return self._execute_gallery_task(task, is_queued, auto_copy_enabled)

        os.makedirs(task.output_dir, exist_ok=True)
        self._session_output_dirs.add(task.output_dir)
        self._last_download_warning = ""
        self._last_download_err_badge = ""

        try:
            pre_existing = set(os.listdir(task.output_dir))
        except OSError:
            pre_existing = set()
        start_time = time.time()
        audio_only = is_audio_mode(task.mode)

        self._emit_progress(0.0, indeterminate=True, stats="...", force=True)
        self._set_status("Підготовка плейлиста..." if task.allow_playlist else "Отримання інформації про відео...", "text")
        self._log("─" * 56)
        self._log(f"{'[Черга] ' if is_queued else ''}Старт: {task.url}")

        use_impersonate = False
        if is_tiktok_url(task.url):
            if self._impersonate_chrome_supported is None:
                self._impersonate_chrome_supported = check_impersonate_chrome_support(ytdlp_exe)
            if self._impersonate_chrome_supported:
                use_impersonate = True
                self._log("TikTok: увімкнено --impersonate chrome")

        def _expected_final_candidates(raw_t: str) -> list[Path]:
            p = Path(raw_t)
            sc = re.sub(r"\.f\d+$", "", p.stem)
            ext = (".m4a" if (task.mode == MODE_AUDIO_M4A or task.audio_quality == AUDIO_Q_M4A) else ".mp3") if audio_only else (
                ".gif" if (task.clip_enabled and task.clip_output_mode == CLIP_OUT_GIF) else ".mp4"
            )
            cands = [p.with_name(sc + ext)]
            if task.clean_filenames:
                cl = clean_title_string(sc)
                if cl:
                    cands.append(p.with_name(cl + ext))
            return cands

        def _run_attempt(embed_thumb: bool = True) -> dict[str, Any]:
            cmd = self._build_ytdlp_command(ytdlp_exe, task, use_impersonate, embed_thumbnail=embed_thumb)
            st: dict[str, Any] = {
                "return_code": -1, "early_exists_abort": False, "already_downloaded": False,
                "chrome_cookie_locked": False, "detected_filepath": None, "detected_title": task.title,
                "last_error_line": "", "recent_output": deque(maxlen=15), "launch_error": None,
            }
            proc: subprocess.Popen | None = None
            try:
                proc = subprocess.Popen(
                    cmd, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                    text=True, encoding="utf-8", errors="replace", bufsize=1, env=make_utf8_env(), creationflags=CREATE_NO_WINDOW,
                )
                self._register_proc(proc)
                assert proc.stdout is not None
                for raw_line in proc.stdout:
                    if self.cancel_requested or self.cancel_event.is_set():
                        kill_process_tree(proc, non_blocking=False)
                        break
                    line = raw_line.strip()
                    if not line:
                        continue
                    if line.startswith("YOINK_PROGRESS|"):
                        self._handle_progress_line(line, task if is_queued else None)
                        continue
                    if line.startswith("YOINK_TARGET_FILE|"):
                        tgt = line.split("|", 1)[1].strip()
                        if tgt:
                            st["detected_filepath"] = tgt
                            stem_t = re.sub(r"\.f\d+$", "", Path(tgt).stem)
                            if stem_t:
                                st["detected_title"] = stem_t
                            if not task.allow_overwrite and not task.allow_playlist:
                                for cp in _expected_final_candidates(tgt):
                                    if cp.name in pre_existing and cp.is_file():
                                        st["already_downloaded"] = True
                                        st["early_exists_abort"] = True
                                        st["detected_filepath"] = str(cp)
                                        kill_process_tree(proc, non_blocking=False)
                                        break
                                if st["early_exists_abort"]:
                                    break
                        continue
                    if line.startswith("YOINK_FINAL_FILE|"):
                        fin = line.split("|", 1)[1].strip()
                        if fin:
                            st["detected_filepath"] = fin
                            st["detected_title"] = Path(fin).stem
                        continue

                    st["recent_output"].append(line)
                    m_pl = re.search(r"\[download\]\s+Downloading\s+(?:item|video)\s+(\d+)\s+of\s+(\d+)", line, re.IGNORECASE)
                    if m_pl:
                        self._playlist_current_idx = int(m_pl.group(1))
                        self._playlist_total_count = int(m_pl.group(2))
                        self._set_status(f"Завантаження плейлиста: відео {self._playlist_current_idx} з {self._playlist_total_count}...", "text")
                        continue
                    if is_chrome_cookie_lock_error(line):
                        st["chrome_cookie_locked"] = True
                    if "has already been downloaded" in line or "File is already downloaded" in line:
                        st["already_downloaded"] = True
                    if "[Merger] Merging formats into" in line:
                        m_m = re.search(r'Merging formats into\s+"(.+?)"', line)
                        if m_m:
                            st["detected_filepath"] = m_m.group(1)
                        self._set_status("Об'єднання відео та аудіо в MP4...", "text")
                    elif "[ExtractAudio] Destination:" in line:
                        st["detected_filepath"] = line.split("Destination:", 1)[1].strip()
                        self._set_status("Конвертація аудіо...", "text")
                    elif "[download] Destination:" in line:
                        dest = line.split("Destination:", 1)[1].strip()
                        st["detected_filepath"] = dest
                        st["detected_title"] = re.sub(r"\.f\d+$", "", Path(dest).stem)
                    if line.startswith("ERROR:"):
                        st["last_error_line"] = line
                    self._log(line)

                if self.cancel_requested or self.cancel_event.is_set():
                    kill_process_tree(proc, non_blocking=False)
                    st["return_code"] = -1
                elif st["early_exists_abort"]:
                    st["return_code"] = 0
                else:
                    st["return_code"] = proc.wait()
            except FileNotFoundError:
                st["launch_error"] = "Не знайдено yt-dlp.exe. Натисніть «Оновити yt-dlp»."
            except Exception as exc:
                if not (self.cancel_requested or self.cancel_event.is_set()):
                    st["launch_error"] = f"Помилка запуску: {exc}"
            finally:
                if proc is not None:
                    self._unregister_proc(proc)
            return st

        att = _run_attempt(embed_thumb=True)
        if att["launch_error"]:
            return False, str(att["launch_error"]), False
        if self.cancel_requested or self.cancel_event.is_set():
            time.sleep(0.25)
            self._cleanup_temp_files(task.output_dir, pre_existing, start_time)
            return False, "Скасовано. Тимчасові файли видалено.", False

        rc = int(att["return_code"])
        early_exists = bool(att["early_exists_abort"])
        already_dl = bool(att["already_downloaded"])
        cookie_locked = bool(att["chrome_cookie_locked"])
        det_file = att["detected_filepath"]
        det_title = str(att["detected_title"] or task.title)
        recent_out: deque[str] = att["recent_output"]
        err_combined = "\n".join(recent_out)

        # Обробка Preprocessing: Conversion failed! (v9.1)
        if rc != 0 and is_preprocessing_conversion_error(err_combined):
            assembled = self._resolve_fresh_assembled_file(task.output_dir, pre_existing, det_file, start_time)
            if assembled:
                self._log(f"⚠ Помилка обкладинки, але файл успішно зібрано: {Path(assembled).name}")
                self._last_download_warning = f"Preprocessing (код {rc})"
                det_file = assembled
                rc = 0
            else:
                self._log("↻ Preprocessing: Conversion failed! Повтор без обкладинки...")
                self._cleanup_temp_files(task.output_dir, pre_existing, start_time)
                att2 = _run_attempt(embed_thumb=False)
                if att2["launch_error"]:
                    return False, str(att2["launch_error"]), False
                if self.cancel_requested or self.cancel_event.is_set():
                    self._cleanup_temp_files(task.output_dir, pre_existing, start_time)
                    return False, "Скасовано.", False
                rc = int(att2["return_code"])
                early_exists = bool(att2["early_exists_abort"])
                already_dl = bool(att2["already_downloaded"])
                cookie_locked = bool(att2["chrome_cookie_locked"])
                det_file = att2["detected_filepath"]
                det_title = str(att2["detected_title"] or task.title)
                recent_out = att2["recent_output"]
                err_combined = "\n".join(recent_out)
                if rc == 0:
                    self._last_download_warning = "обкладинку пропущено"
                elif is_preprocessing_conversion_error(err_combined):
                    assembled2 = self._resolve_fresh_assembled_file(task.output_dir, pre_existing, det_file, start_time)
                    if assembled2:
                        self._last_download_warning = f"Preprocessing (код {rc})"
                        det_file = assembled2
                        rc = 0

        if rc == 0:
            if early_exists:
                self._cleanup_temp_files(task.output_dir, pre_existing, start_time)
            final_file = (
                det_file if (already_dl and det_file and os.path.isfile(det_file))
                else self._resolve_final_file(task.output_dir, pre_existing, det_file, start_time)
            )
            if final_file and os.path.isfile(final_file) and not self.cancel_requested and not already_dl and self.ffmpeg_path:
                if task.clip_enabled and not audio_only and task.clip_output_mode == CLIP_OUT_GIF:
                    final_file = self._convert_clip_to_gif(final_file, self.ffmpeg_path) or final_file
                elif task.clip_enabled and not audio_only and task.clip_output_mode == CLIP_OUT_10MB:
                    final_file = self._compress_clip_under_10mb(
                        final_file, self.ffmpeg_path, task.clip_start, task.clip_end, task.mute_audio, task.gpu_accel
                    ) or final_file
                elif final_file.lower().endswith(".mp4"):
                    self._ensure_mp4_faststart(final_file, self.ffmpeg_path, mute_audio=task.mute_audio, is_clip=bool(task.clip_enabled))
                elif task.clip_enabled and audio_only and final_file.lower().endswith((".mp3", ".m4a")):
                    self._finalize_audio_clip_metadata(final_file, self.ffmpeg_path)

            if final_file and task.clean_filenames and not already_dl:
                final_file = sanitize_clean_filename(final_file, allow_overwrite=task.allow_overwrite)

            if final_file and os.path.isfile(final_file):
                det_title = det_title or Path(final_file).stem
                self._enable_post_download(final_file)
                if auto_copy_enabled and not already_dl:
                    copy_file_to_clipboard_cf_hdrop(final_file)
                    self._log(f"📋 Автокопіювання: «{Path(final_file).name}» у буфері обміну")
            if not already_dl:
                self.add_to_history(det_title or task.url, task.url, format_task_badge(task), final_file)
            if already_dl and not task.allow_overwrite:
                return True, "Файл уже існує в папці (увімкніть «Перезаписувати існуючі», щоб завантажити знову)", True
            return True, "Завантаження завершено успішно!", False

        err_combined = "\n".join(recent_out)
        self._last_download_err_badge = summarize_ytdlp_error_badge(err_combined, return_code=rc, chrome_cookie_locked=cookie_locked)
        if cookie_locked:
            return False, CHROME_COOKIE_LOCK_HINT, False
        if should_fallback_to_gallery_dl(err_combined, task.url):
            self._log("🖼 yt-dlp не знайшов відеопотоку — перехід на gallery-dl.exe...")
            return self._execute_gallery_task(task, is_queued, auto_copy_enabled)
        return False, humanize_ytdlp_error(err_combined, url=task.url) if recent_out else f"yt-dlp завершився з кодом {rc}", False

    def _convert_clip_to_gif(self, input_video: str, ffmpeg_exe: str) -> str | None:
        self._emit_progress(90.0, indeterminate=True, stats="GIF", force=True)
        self._set_status("Конвертація фрагмента в GIF (генерація палітри)...", "text")
        src = Path(input_video)
        stem = src.stem.rstrip(". ") or "clip"
        out_gif = src.with_name(stem + ".gif")
        tmp_gif = src.with_name(f"{stem}.{os.getpid()}_{threading.get_ident()}.temp.gif")
        vf = "fps=15,scale=480:-1:flags=lanczos,split[s0][s1];[s0]palettegen=stats_mode=diff[p];[s1][p]paletteuse=dither=bayer:bayer_scale=5"
        proc: subprocess.Popen | None = None
        try:
            proc = subprocess.Popen(
                [ffmpeg_exe, "-y", "-hide_banner", "-loglevel", "error", "-i", str(src), "-vf", vf, "-loop", "0", str(tmp_gif)],
                stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                text=True, encoding="utf-8", errors="replace", creationflags=CREATE_NO_WINDOW,
            )
            self._register_proc(proc)
            proc.communicate()
            if int(proc.returncode or 0) == 0 and tmp_gif.is_file() and tmp_gif.stat().st_size > 0:
                safe_atomic_replace(tmp_gif, out_gif)
                if src.is_file() and src != out_gif:
                    src.unlink(missing_ok=True)
                self._log(f"[GIF] Готово: {out_gif.name}")
                return str(out_gif)
        finally:
            if proc is not None:
                self._unregister_proc(proc)
            tmp_gif.unlink(missing_ok=True)
        return None

    def _compress_clip_under_10mb(
        self, input_video: str, ffmpeg_exe: str, clip_start: str, clip_end: str, mute_audio: bool = False, use_gpu: bool = True
    ) -> str | None:
        src = Path(input_video)
        if not src.is_file():
            return None
        duration = max(MIN_CLIP_DURATION_SEC, float((parse_timecode_to_seconds(clip_end) or 0.0) - (parse_timecode_to_seconds(clip_start) or 0.0)))
        probed = probe_media_duration_ffprobe(str(src), find_ffprobe())
        if probed > 0.1:
            duration = probed

        if os.path.getsize(src) / (1024 * 1024) <= 9.5 and src.suffix.lower() == ".mp4":
            self._ensure_mp4_faststart(str(src), ffmpeg_exe, mute_audio=mute_audio, is_clip=True)
            return str(src)

        plan = plan_under_10mb_encode(duration, mute_audio=mute_audio)
        audio_kbps = int(plan["audio_kbps"])
        audio_ch = int(plan["audio_channels"])
        video_kbps = int(plan["video_kbps"])
        eff_max_h: int | None = plan["scale_max_h"]
        if plan["low_quality_warning"]:
            self._log(
                f"⚠ [Стиснення ≤ 10 МБ] Відео дуже довге ({duration:.0f} с): "
                f"для ліміту 10 МБ якість буде мінімальною ({video_kbps} kbps, ≤360p)."
            )

        primary_enc = self._get_active_video_encoder(use_gpu)
        encoders = [primary_enc] if primary_enc == "libx264" else [primary_enc, "libx264"]
        stem = src.stem.rstrip(". ") or "clip"
        tmp_out = src.with_name(f"{stem}.{os.getpid()}_{threading.get_ident()}.temp.mp4")

        def _encode_pass(pass_v_kbps: int, pass_max_h: int | None, pass_label: str) -> str | None:
            vf_arg = build_under_10mb_vf(pass_max_h)
            scale_note = f", ≤{pass_max_h}p" if pass_max_h else ""
            self._emit_progress(85.0, indeterminate=True, stats="≤ 10 МБ", force=True)
            self._set_status(f"Стиснення ≤ 10 МБ {pass_label}({primary_enc}, ~{pass_v_kbps} kbps{scale_note})...", "text")
            for idx_e, enc in enumerate(encoders):
                if idx_e > 0:
                    self._log(f"[Стиснення ≤ 10 МБ] Кодер {encoders[0]} не спрацював — fallback на libx264...")
                tmp_out.unlink(missing_ok=True)
                cmd = [ffmpeg_exe, "-y", "-hide_banner", "-loglevel", "error", "-i", str(src), "-vf", vf_arg]
                cmd.extend(build_video_encoder_args(enc, video_kbps=pass_v_kbps))
                if mute_audio:
                    cmd.append("-an")
                else:
                    a_args = ["-c:a", "aac", "-b:a", f"{audio_kbps}k"]
                    if audio_ch == 1:
                        a_args.extend(["-ac", "1"])
                    cmd.extend(a_args)
                cmd.extend(["-map_chapters", "-1", "-movflags", "+faststart", str(tmp_out)])
                proc: subprocess.Popen | None = None
                try:
                    proc = subprocess.Popen(cmd, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, creationflags=CREATE_NO_WINDOW)
                    self._register_proc(proc)
                    proc.wait()
                    if int(proc.returncode or 0) == 0 and tmp_out.is_file() and os.path.getsize(tmp_out) > 0:
                        return enc
                finally:
                    if proc is not None:
                        self._unregister_proc(proc)
            tmp_out.unlink(missing_ok=True)
            return None

        try:
            used_enc = _encode_pass(video_kbps, eff_max_h, "")
            if used_enc is None:
                return None

            actual_mb = os.path.getsize(tmp_out) / (1024 * 1024)
            if actual_mb > 9.90 and not (self.cancel_requested or self.cancel_event.is_set()):
                retry_kbps = max(64, int(video_kbps * (9.2 / actual_mb)))
                retry_h = step_down_height(eff_max_h)
                self._log(
                    f"[Стиснення ≤ 10 МБ] Прохід 1: {actual_mb:.2f} МБ (> 9.90 МБ) — "
                    f"авто-повтор ({retry_kbps} kbps, ≤{retry_h}p)..."
                )
                retry_enc = _encode_pass(retry_kbps, retry_h, "[повтор] ")
                if retry_enc is None:
                    return None
                used_enc = retry_enc
                actual_mb = os.path.getsize(tmp_out) / (1024 * 1024)

            out_mp4 = src if src.suffix.lower() == ".mp4" else src.with_name(stem + ".mp4")
            safe_atomic_replace(tmp_out, out_mp4)
            if src != out_mp4 and src.exists():
                src.unlink(missing_ok=True)
            final_mb = os.path.getsize(out_mp4) / (1024 * 1024)
            self._log(f"[Стиснення ≤ 10 МБ] Готово ({used_enc}): {out_mp4.name} ({final_mb:.2f} МБ)")
            return str(out_mp4)
        finally:
            tmp_out.unlink(missing_ok=True)

    def _ensure_mp4_faststart(self, mp4_file: str, ffmpeg_exe: str, mute_audio: bool = False, is_clip: bool = False) -> None:
        src = Path(mp4_file)
        if not src.is_file():
            return
        stem = src.stem.rstrip(". ") or "video"
        tmp_out = src.with_name(f"{stem}.{os.getpid()}_{threading.get_ident()}.temp.mp4")
        cmd = [ffmpeg_exe, "-y", "-hide_banner", "-loglevel", "error", "-i", str(src)]
        if is_clip:
            cmd.extend(["-map", "0:v"])
            cmd.extend(["-an"] if mute_audio else ["-map", "0:a?"])
            cmd.extend(["-map_metadata", "0", "-map_chapters", "-1", "-c", "copy", "-avoid_negative_ts", "make_zero"])
        else:
            cmd.extend(["-c:v", "copy"])
            cmd.extend(["-an"] if mute_audio else ["-c:a", "copy"])
        cmd.extend(["-movflags", "+faststart", str(tmp_out)])
        proc: subprocess.Popen | None = None
        try:
            proc = subprocess.Popen(cmd, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, creationflags=CREATE_NO_WINDOW)
            self._register_proc(proc)
            proc.wait(timeout=45)
            if int(proc.returncode or 0) == 0 and tmp_out.is_file() and tmp_out.stat().st_size > 0:
                safe_atomic_replace(tmp_out, src)
        except Exception:
            if proc is not None and proc.poll() is None:
                kill_process_tree(proc)
        finally:
            if proc is not None:
                self._unregister_proc(proc)
            tmp_out.unlink(missing_ok=True)

    def _finalize_audio_clip_metadata(self, audio_file: str, ffmpeg_exe: str) -> None:
        src = Path(audio_file)
        if not src.is_file():
            return
        ext = src.suffix.lower()
        if ext not in (".mp3", ".m4a"):
            return
        stem = src.stem.rstrip(". ") or "audio"
        tmp_out = src.with_name(f"{stem}.{os.getpid()}_{threading.get_ident()}.temp{ext}")
        cmd = [
            ffmpeg_exe, "-y", "-hide_banner", "-loglevel", "error", "-i", str(src),
            "-map", "0:a:0", "-map", "0:v?", "-map_metadata", "0", "-map_chapters", "-1",
            "-metadata", "TLEN=", "-metadata", "duration=", "-c", "copy",
        ]
        if ext == ".mp3":
            cmd.extend(["-id3v2_version", "3", "-write_xing", "1", str(tmp_out)])
        else:
            cmd.extend(["-avoid_negative_ts", "make_zero", "-movflags", "+faststart", str(tmp_out)])
        proc: subprocess.Popen | None = None
        try:
            proc = subprocess.Popen(cmd, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, creationflags=CREATE_NO_WINDOW)
            self._register_proc(proc)
            proc.wait(timeout=35)
            if int(proc.returncode or 0) == 0 and tmp_out.is_file() and tmp_out.stat().st_size > 0:
                safe_atomic_replace(tmp_out, src)
        except Exception:
            if proc is not None and proc.poll() is None:
                kill_process_tree(proc)
        finally:
            if proc is not None:
                self._unregister_proc(proc)
            tmp_out.unlink(missing_ok=True)

    def _resolve_final_file(
        self, output_dir: str, pre_existing: set[str], detected_filepath: str | None, start_time: float
    ) -> str | None:
        if detected_filepath and os.path.isfile(detected_filepath):
            return detected_filepath
        if detected_filepath:
            base = Path(detected_filepath)
            sc = re.sub(r"\.f\d+$", "", base.stem)
            for ext in (".mp4", ".mp3", ".m4a", ".gif", ".mkv", ".webm"):
                cand = base.with_name(sc + ext)
                if cand.is_file():
                    return str(cand)
        try:
            cands: list[tuple[float, str]] = []
            for fn in os.listdir(output_dir):
                if TEMP_FILE_REGEX.search(fn):
                    continue
                fp = Path(output_dir) / fn
                if not fp.is_file():
                    continue
                mt = fp.stat().st_mtime
                if fn not in pre_existing or mt >= start_time - 2.0:
                    cands.append((mt, str(fp)))
            if cands:
                cands.sort(reverse=True)
                return cands[0][1]
        except OSError:
            pass
        return None

    def _resolve_fresh_assembled_file(
        self, output_dir: str, pre_existing: set[str], detected_filepath: str | None, start_time: float
    ) -> str | None:
        cand = self._resolve_final_file(output_dir, pre_existing, detected_filepath, start_time)
        if not cand or not os.path.isfile(cand):
            return None
        cand_p = Path(cand)
        if TEMP_FILE_REGEX.search(cand_p.name):
            return None
        try:
            st = cand_p.stat()
        except OSError:
            return None
        if st.st_size <= 0 or (cand_p.name in pre_existing and st.st_mtime < start_time - 2.0):
            return None
        ffprobe_exe = find_ffprobe()
        if ffprobe_exe and os.path.isfile(ffprobe_exe):
            try:
                pr = subprocess.run(
                    [ffprobe_exe, "-v", "error", "-show_entries", "stream=codec_type", "-of", "default=nw=1:nk=1", str(cand_p)],
                    stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, encoding="utf-8", errors="replace",
                    timeout=10, creationflags=CREATE_NO_WINDOW,
                )
                sts = [ln.strip().lower() for ln in (pr.stdout or "").splitlines() if ln.strip()]
                if pr.returncode != 0 or not any(s in ("video", "audio") for s in sts):
                    return None
            except Exception:
                pass
        return str(cand_p)

    # ------------------------------------------------------------------
    # Пост-дії, оновлення yt-dlp, Native Host та автооновлення GitHub
    # ------------------------------------------------------------------
    def reveal_last_file(self, filepath: str = "") -> dict[str, Any]:
        target = filepath or self.last_downloaded_file or ""
        if not target or not os.path.exists(target):
            self._set_status("Файл не знайдено на диску.", "warning")
            return {"ok": False}
        norm = os.path.normpath(target)
        if sys.platform == "win32":
            subprocess.Popen(f'explorer /select,"{norm}"')
        else:
            subprocess.Popen(["xdg-open", str(Path(norm).parent)])
        return {"ok": True}

    def open_output_dir(self, path: str = "") -> dict[str, Any]:
        target = (path or str(self.config.get("output_dir") or get_default_downloads_dir())).strip()
        if not target:
            return {"ok": False}
        os.makedirs(target, exist_ok=True)
        if sys.platform == "win32":
            os.startfile(target)  # type: ignore[attr-defined]
        else:
            subprocess.Popen(["xdg-open", target])
        return {"ok": True}

    def copy_last_file(self, filepath: str = "") -> dict[str, Any]:
        target = filepath or self.last_downloaded_file or ""
        if not target or not os.path.isfile(target):
            self._set_status("Файл не знайдено на диску.", "warning")
            return {"ok": False}
        ok = copy_file_to_clipboard_cf_hdrop(target)
        if ok:
            self._set_status(f"Скопійовано у буфер: {Path(target).name} (натисніть Ctrl+V)", "success")
            self._log(f"📋 Файл скопійовано у буфер обміну: {Path(target).name}")
        else:
            self._set_status("Не вдалося скопіювати файл у буфер обміну.", "danger")
        return {"ok": ok}

    def send_to_telegram(self, filepath: str = "") -> dict[str, Any]:
        target = filepath or self.last_downloaded_file or ""
        if not target or not os.path.isfile(target):
            self._set_status("Файл не знайдено на диску.", "warning")
            return {"ok": False}
        if not copy_file_to_clipboard_cf_hdrop(target):
            self._set_status("Не вдалося скопіювати файл у буфер обміну.", "danger")
            return {"ok": False}
        focused = focus_telegram_window()
        if focused:
            self._set_status("Файл скопійовано! Вікно Telegram відкрито — натисніть Ctrl+V.", "success")
        else:
            self._set_status("Файл скопійовано! Відкрийте Telegram та натисніть Ctrl+V.", "warning")
        return {"ok": True, "telegram_focused": focused}

    def update_ytdlp(self) -> dict[str, Any]:
        if self.is_downloading or self.is_updating or self.is_bootstrapping_ytdlp:
            return {"ok": False}
        ytdlp_exe = find_ytdlp_exe()
        if ytdlp_exe is None:
            self._start_ytdlp_bootstrap(on_ready=self.update_ytdlp)
            return {"ok": True, "bootstrapping": True}

        self.is_updating = True
        self._emit_busy()
        self._emit_progress(0.0, indeterminate=True, stats="update", force=True)
        self._set_status("Оновлення yt-dlp.exe (nightly)...", "text")
        self._log("─" * 56)
        self._log("Виконується: yt-dlp.exe -U --update-to nightly")

        def _worker() -> None:
            proc: subprocess.Popen | None = None
            code = -1
            try:
                proc = subprocess.Popen(
                    [str(ytdlp_exe), "-U", "--update-to", "nightly"],
                    stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding="utf-8",
                    errors="replace", bufsize=1, env=make_utf8_env(), creationflags=CREATE_NO_WINDOW,
                )
                self._register_proc(proc)
                assert proc.stdout is not None
                for ln in proc.stdout:
                    s = ln.strip()
                    if s:
                        self._log(s)
                code = int(proc.wait() or 0)
            except Exception as exc:
                self._log(f"✕ Помилка оновлення: {exc}")
            finally:
                if proc is not None:
                    self._unregister_proc(proc)
                self._impersonate_chrome_supported = None
                self.is_updating = False
                self._emit_busy()
                if code == 0:
                    self._emit_progress(100.0, indeterminate=False, stats="Оновлено", force=True)
                    self._set_status("yt-dlp.exe успішно оновлено (nightly)!", "success")
                    self._log("✓ yt-dlp.exe успішно оновлено (nightly)!")
                else:
                    self._emit_progress(0.0, indeterminate=False, stats="Помилка", force=True)
                    self._set_status(f"Не вдалося оновити yt-dlp.exe (код {code}).", "danger")

        threading.Thread(target=_worker, daemon=True).start()
        return {"ok": True}

    def get_native_host_status(self) -> dict[str, Any]:
        registered, detail = get_native_host_registration_status()
        ext_dir = get_browser_extension_dir()
        return {
            "registered": registered,
            "detail": detail,
            "manifest_path": str(get_native_host_manifest_path()),
            "host_path": str(resolve_native_host_executable()),
            "extension_dir": str(ext_dir) if ext_dir else str(get_app_dir() / "browser_extension"),
            "fixed_ext_id": FIXED_EXTENSION_ID,
            "extra_ext_id": str(self.config.get("extra_extension_id") or ""),
        }

    def register_native_host(self, extra_ext_id: str = "") -> dict[str, Any]:
        extra = str(extra_ext_id or "").strip()
        self.save_config({"extra_extension_id": extra})
        ok, msg = register_native_host_hkcu(extra)
        status = self.get_native_host_status()
        self._emit("native_host_status", status)
        self._set_status(msg, "success" if ok else "danger")
        self._log(f"{'✓' if ok else '✕'} Плагін: {msg}")
        return {"ok": ok, "message": msg, "status": status}

    def open_extension_dir(self) -> dict[str, Any]:
        ext_dir = get_browser_extension_dir()
        if ext_dir is None or not ext_dir.is_dir():
            self._set_status("Папку browser_extension не знайдено поруч із програмою.", "warning")
            return {"ok": False}
        if sys.platform == "win32":
            os.startfile(str(ext_dir))  # type: ignore[attr-defined]
        else:
            subprocess.Popen(["xdg-open", str(ext_dir)])
        return {"ok": True}

    @staticmethod
    def _release_info_to_dict(info: ReleaseUpdateInfo) -> dict[str, Any]:
        d = asdict(info)
        d["version_tuple"] = list(info.version_tuple)
        d["asset_size_str"] = format_archive_size(info.asset_size)
        d["is_frozen"] = bool(getattr(sys, "frozen", False))
        return d

    def _silent_update_check_delayed(self) -> None:
        time.sleep(2.5)
        if self._closing:
            return
        try:
            info = check_github_latest_release(current_version=APP_VERSION, timeout=8.0)
            if info is not None and info.is_newer and not self._closing:
                self._latest_update_info = info
                self._debug_log("UPDATE", f"Тиха перевірка: доступний реліз {info.tag_name}")
                self._emit("update_available", self._release_info_to_dict(info))
        except Exception:
            pass

    def check_updates_manual(self) -> dict[str, Any]:
        if self._manual_update_checking:
            return {"ok": False}
        self._manual_update_checking = True

        def _worker() -> None:
            try:
                info, st_kind = fetch_github_latest_release(current_version=APP_VERSION, timeout=8.0)
                if info is not None and info.is_newer:
                    self._latest_update_info = info
                    d = self._release_info_to_dict(info)
                    self._emit("update_available", d)
                    self._emit("update_check_result", {"status": "available", "message": f"⬆ Доступна нова версія v{info.version_str}!", "info": d})
                elif st_kind in ("ok", "no_releases"):
                    self._emit("update_check_result", {"status": "up_to_date", "message": f"✓ У вас актуальна версія (ver. {APP_VERSION})", "info": None})
                elif st_kind == "rate_limit":
                    self._emit("update_check_result", {"status": "rate_limit", "message": "Перевищено ліміт запитів GitHub API — спробуйте пізніше.", "info": None})
                else:
                    self._emit("update_check_result", {"status": "error", "message": "Не вдалося з'єднатися з GitHub. Перевірте інтернет.", "info": None})
            finally:
                self._manual_update_checking = False

        threading.Thread(target=_worker, daemon=True).start()
        return {"ok": True}

    def cancel_install_update(self) -> None:
        self._update_cancel_event.set()

    def start_install_update(self, on_ready_bat: Callable[[Path], None]) -> dict[str, Any]:
        info = self._latest_update_info
        if info is None:
            return {"ok": False, "error": "Немає даних релізу."}
        if not getattr(sys, "frozen", False) or not info.asset_url:
            open_external_url(info.html_url or GITHUB_RELEASES_URL)
            return {"ok": True, "opened_browser": True}
        if self._is_installing_update:
            return {"ok": False}

        self._is_installing_update = True
        self._update_cancel_event.clear()

        def _worker() -> None:
            safe_ver = re.sub(r"[^A-Za-z0-9._-]", "_", info.version_str or "latest")
            tmp_root = Path(tempfile.gettempdir())
            zip_path = tmp_root / f"yoinkdl_update_{safe_ver}.zip"
            part_path = tmp_root / f"yoinkdl_update_{safe_ver}.zip.part"
            stage_dir = tmp_root / f"yoinkdl_update_stage_{safe_ver}"
            bat_path = tmp_root / "yoinkdl_apply_update.bat"
            try:
                part_path.unlink(missing_ok=True)
                req = urllib.request.Request(info.asset_url, headers={"User-Agent": f"YoinkDL/{APP_VERSION}"})
                downloaded = 0
                last_ts = 0.0
                with urllib.request.urlopen(req, timeout=25) as resp:
                    hdr_len = int(resp.headers.get("Content-Length") or 0)
                    total_b = hdr_len if hdr_len > 0 else info.asset_size
                    with part_path.open("wb") as out_f:
                        while True:
                            if self._update_cancel_event.is_set():
                                raise InterruptedError("Завантаження скасовано користувачем.")
                            chunk = resp.read(65536)
                            if not chunk:
                                break
                            out_f.write(chunk)
                            downloaded += len(chunk)
                            now = time.monotonic()
                            if now - last_ts >= 0.06:
                                last_ts = now
                                frac = min(0.92, downloaded / total_b) if total_b > 0 else 0.5
                                txt = (
                                    f"Завантаження: {int(downloaded / total_b * 100)}% ({format_archive_size(downloaded)} / {format_archive_size(total_b)})"
                                    if total_b > 0 else f"Завантажено: {format_archive_size(downloaded)}"
                                )
                                self._emit("update_progress", {"fraction": frac, "text": txt, "done": False, "error": "", "cancelled": False})

                if self._update_cancel_event.is_set():
                    raise InterruptedError("Завантаження скасовано користувачем.")
                zip_path.unlink(missing_ok=True)
                part_path.rename(zip_path)

                if info.asset_sha256:
                    self._emit("update_progress", {"fraction": 0.93, "text": "Перевірка SHA-256 цілісності архіву...", "done": False, "error": "", "cancelled": False})
                    if not verify_file_sha256(zip_path, info.asset_sha256):
                        zip_path.unlink(missing_ok=True)
                        raise ValueError("Помилка цілісності SHA-256: контрольна сума архіву оновлення не збігається з GitHub.")

                self._emit("update_progress", {"fraction": 0.95, "text": "Перевірка цілісності ZIP та розпакування...", "done": False, "error": "", "cancelled": False})
                app_dir = get_app_dir()
                payload_root = extract_and_prepare_update_stage(zip_path, stage_dir, app_dir)
                bat_script = build_apply_update_bat_script(
                    old_pid=os.getpid(), stage_dir=stage_dir, payload_root=payload_root,
                    target_app_dir=app_dir, zip_path=zip_path, relaunch=True, kill_host=True,
                )
                bat_path.write_bytes(bat_script.encode("utf-8"))
                self._emit("update_progress", {"fraction": 1.0, "text": "Оновлення готове! Перезапуск YoinkDL...", "done": True, "error": "", "cancelled": False})
                on_ready_bat(bat_path)
            except InterruptedError as ce:
                part_path.unlink(missing_ok=True)
                zip_path.unlink(missing_ok=True)
                shutil.rmtree(stage_dir, ignore_errors=True)
                self._emit("update_progress", {"fraction": 0.0, "text": "", "done": False, "error": str(ce), "cancelled": True})
            except Exception as exc:
                part_path.unlink(missing_ok=True)
                zip_path.unlink(missing_ok=True)
                shutil.rmtree(stage_dir, ignore_errors=True)
                self._emit("update_progress", {"fraction": 0.0, "text": "", "done": False, "error": f"Не вдалося оновити: {exc}", "cancelled": False})
            finally:
                self._is_installing_update = False

        threading.Thread(target=_worker, daemon=True).start()
        return {"ok": True}

    def shutdown_all(self) -> None:
        self._closing = True
        self._inspect_req_id += 1
        self._filmstrip_gen_id += 1
        self._thumb_req_id += 1
        self.cancel_requested = True
        self.cancel_event.set()
        self.save_config()
        self.stop_preview()
        with self._proc_lock:
            procs = list(self.active_processes | self.preview_processes)
        for p in procs:
            kill_process_tree(p, non_blocking=False)
        self._cleanup_session_junk()
