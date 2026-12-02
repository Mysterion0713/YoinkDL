"""
YoinkDL — сучасний десктопний завантажувач відео та аудіо (YouTube, TikTok та 1000+ сайтів)
на базі CustomTkinter, зовнішнього yt-dlp.exe та FFmpeg / FFplay.
"""

from __future__ import annotations

from collections import deque
import argparse
import ctypes
import hashlib
import html
import http.server
import io
import json
import os
import queue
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
import tkinter as tk
import traceback
import urllib.error
import urllib.parse
import urllib.request
import webbrowser
import zipfile
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from tkinter import filedialog, messagebox
from typing import Any, Callable

if sys.platform == "win32":
    from ctypes import wintypes
    import winreg

try:
    import customtkinter as ctk
except ImportError:
    root = tk.Tk()
    root.withdraw()
    messagebox.showerror(
        "YoinkDL — Відсутня бібліотека",
        "Не знайдено бібліотеку customtkinter.\n\n"
        "Встановіть залежності командою:\n"
        "pip install -r requirements.txt",
    )
    sys.exit(1)


APP_NAME = "YoinkDL"
APP_VERSION = "9.0"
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

# Лінивий кеш для Pillow (прискорює холодний старт)
_PIL_CACHE: tuple[Any, Any] | None = None


def _get_pil() -> tuple[Any, Any]:
    """Лінивий імпорт PIL.Image та PIL.ImageTk."""
    global _PIL_CACHE
    if _PIL_CACHE is None:
        try:
            from PIL import Image, ImageTk

            _PIL_CACHE = (Image, ImageTk)
        except ImportError:
            _PIL_CACHE = (None, None)
    return _PIL_CACHE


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
    fast_cut: bool = True
    filename_template: str = TEMPLATE_TITLE
    speed_limit: str = SPEED_UNLIMITED
    clean_filenames: bool = False
    status: str = QUEUE_WAITING
    row_frame: Any = field(default=None, repr=False)
    status_label: Any = field(default=None, repr=False)
    title_label: Any = field(default=None, repr=False)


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


# ----------------------------------------------------------------------
# Оптимізований інтерактивний таймлайн у стилі Telegram (canvas.coords + 150ms debounce)
# ----------------------------------------------------------------------
class TelegramFilmstripTimeline(tk.Canvas):
    """
    Кастомний інтерактивний таймлайн із розкадровкою (Filmstrip).
    При перетягуванні ручок оновлює лише координати фігур (self.coords),
    без перемальовування та ресайзу Pillow. На <Configure> використовує debounce 150 мс.
    """

    def __init__(
        self,
        master: Any,
        on_range_changed: Callable[[float, float, str], None],
        on_handle_released: Callable[[str, float], None],
        height: int = 62,
    ) -> None:
        super().__init__(
            master,
            height=height,
            bg=COLORS["input_bg"],
            highlightthickness=0,
            bd=0,
            cursor="hand2",
        )
        self.on_range_changed = on_range_changed
        self.on_handle_released = on_handle_released

        self.duration: float = 60.0
        self.start_frac: float = 0.0
        self.end_frac: float = 1.0
        self.playhead_frac: float = 0.0

        self.tiles: list[Any] = []
        self._composite_photo: Any = None
        self._last_strip_size: tuple[int, int] = (0, 0)
        self._dragging_mode: str | None = None
        self._resize_debounce_id: str | None = None
        self._pad_x: int = 14
        self._pad_y: int = 9
        self._handle_w: int = 10

        # Постійні ID фігур Canvas (створюються один раз, потім оновлюються через self.coords)
        self._id_bg = self.create_rectangle(
            0, 0, 10, 10, fill="#161922", outline="#262B38", width=1
        )
        self._id_strip = self.create_image(0, 0, anchor="nw")
        self._id_grid_lines: list[int] = [
            self.create_line(0, 0, 0, 0, fill="#222634", width=1)
            for _ in range(8)
        ]
        self._id_dim_left = self.create_rectangle(
            0, 0, 0, 0, fill="#07080C", stipple="gray50", outline=""
        )
        self._id_dim_right = self.create_rectangle(
            0, 0, 0, 0, fill="#07080C", stipple="gray50", outline=""
        )
        self._id_border = self.create_rectangle(
            0, 0, 10, 10, outline="#F8FAFC", width=2
        )
        self._id_left_handle = self.create_rectangle(
            0, 0, 0, 0, fill="#F8FAFC", outline="#6366F1", width=1
        )
        self._id_left_grip = self.create_line(
            0, 0, 0, 0, fill="#0F1117", width=2
        )
        self._id_right_handle = self.create_rectangle(
            0, 0, 0, 0, fill="#F8FAFC", outline="#6366F1", width=1
        )
        self._id_right_grip = self.create_line(
            0, 0, 0, 0, fill="#0F1117", width=2
        )
        self._id_playhead_line = self.create_line(
            0, 0, 0, 0, fill="#38BDF8", width=2
        )
        self._id_playhead_dot = self.create_polygon(
            0, 0, 0, 0, 0, 0, 0, 0, 0, 0, fill="#38BDF8", outline="#F8FAFC", width=1
        )

        self.bind("<Configure>", self._on_configure)
        self.bind("<ButtonPress-1>", self._on_mouse_down)
        self.bind("<B1-Motion>", self._on_mouse_drag)
        self.bind("<ButtonRelease-1>", self._on_mouse_up)
        self.bind("<Motion>", self._on_mouse_move)

    def clear(self) -> None:
        """Повне очищення розкадровки та скид ручок."""
        self.tiles = []
        self._composite_photo = None
        self._last_strip_size = (0, 0)
        self.itemconfigure(self._id_strip, image="")
        self.duration = 60.0
        self.start_frac = 0.0
        self.end_frac = 0.0
        self.playhead_frac = 0.0
        self._update_overlay_coords()

    def _min_gap_frac(self) -> float:
        if self.duration <= MIN_CLIP_DURATION_SEC:
            return 1.0
        return min(0.95, MIN_CLIP_DURATION_SEC / float(self.duration))

    def set_duration_and_range(
        self, duration: float, start_sec: float, end_sec: float
    ) -> None:
        self.duration = max(MIN_CLIP_DURATION_SEC, float(duration))
        gap = self._min_gap_frac()
        if gap >= 1.0 or end_sec <= start_sec:
            s_f = max(0.0, min(1.0, start_sec / self.duration))
            e_f = max(s_f, min(1.0, end_sec / self.duration))
        else:
            s_f = max(0.0, min(1.0 - gap, start_sec / self.duration))
            e_f = max(s_f + gap, min(1.0, end_sec / self.duration))
        self.start_frac = s_f
        self.end_frac = e_f
        self.playhead_frac = self.start_frac
        self._update_overlay_coords()

    def set_range_from_seconds(self, start_sec: float, end_sec: float) -> None:
        if self.duration <= 0:
            return
        gap = self._min_gap_frac()
        if gap >= 1.0:
            s_f, e_f = 0.0, 1.0
        else:
            s_f = max(0.0, min(1.0 - gap, start_sec / self.duration))
            e_f = max(s_f + gap, min(1.0, end_sec / self.duration))
        self.start_frac = s_f
        self.end_frac = e_f
        self.playhead_frac = max(s_f, min(e_f, self.playhead_frac))
        self._update_overlay_coords()

    def set_tiles(self, pil_tiles: list[Any]) -> None:
        self.tiles = list(pil_tiles)
        self._last_strip_size = (0, 0)
        self._rebuild_filmstrip_image()
        self._update_overlay_coords()

    def get_nearest_tile_for_fraction(self, frac: float) -> Any:
        if not self.tiles:
            return None
        idx = max(0, min(len(self.tiles) - 1, int(frac * len(self.tiles))))
        return self.tiles[idx]

    def _track_bounds(self) -> tuple[int, int, int, int]:
        w = max(120, self.winfo_width())
        h = max(44, self.winfo_height())
        x0 = self._pad_x
        x1 = max(x0 + 60, w - self._pad_x)
        y0 = self._pad_y
        y1 = h - self._pad_y
        return x0, y0, x1, y1

    def _frac_to_x(self, frac: float) -> int:
        x0, _, x1, _ = self._track_bounds()
        return int(round(x0 + frac * (x1 - x0)))

    def _x_to_frac(self, x: int) -> float:
        x0, _, x1, _ = self._track_bounds()
        span = max(1, x1 - x0)
        return max(0.0, min(1.0, (x - x0) / span))

    def _on_configure(self, _event: Any = None) -> None:
        # Миттєво оновлюємо координати ручок і рамок
        self._update_overlay_coords()
        # Перемасштабування стрічки кадрів Pillow виконуємо з debounce 150 мс
        if self._resize_debounce_id is not None:
            try:
                self.after_cancel(self._resize_debounce_id)
            except Exception:
                pass
        self._resize_debounce_id = self.after(150, self._rebuild_filmstrip_image)

    def force_refresh(self) -> None:
        """Миттєвий перерахунок координат та стрічки кадрів (при Maximize / Restore)."""
        if self._resize_debounce_id is not None:
            try:
                self.after_cancel(self._resize_debounce_id)
            except Exception:
                pass
            self._resize_debounce_id = None
        self._update_overlay_coords()
        self._rebuild_filmstrip_image()

    def _rebuild_filmstrip_image(self) -> None:
        self._resize_debounce_id = None
        x0, y0, x1, y1 = self._track_bounds()
        track_w = max(10, x1 - x0)
        track_h = max(10, y1 - y0)

        self.coords(self._id_strip, x0, y0)
        if not self.tiles:
            self._composite_photo = None
            self.itemconfigure(self._id_strip, image="")
            for lid in self._id_grid_lines:
                self.itemconfigure(lid, state="normal")
            return

        if (track_w, track_h) == self._last_strip_size and self._composite_photo is not None:
            return

        Image, ImageTk = _get_pil()
        if Image is None or ImageTk is None:
            return

        try:
            num = len(self.tiles)
            strip = Image.new("RGB", (track_w, track_h), (22, 25, 34))
            tile_w = max(1, track_w // num)
            for i, tile in enumerate(self.tiles):
                tx0 = i * tile_w
                tx1 = track_w if i == num - 1 else (i + 1) * tile_w
                cur_w = max(1, tx1 - tx0)
                resized = tile.resize((cur_w, track_h), Image.Resampling.BILINEAR)
                strip.paste(resized, (tx0, 0))
            self._composite_photo = ImageTk.PhotoImage(strip)
            self._last_strip_size = (track_w, track_h)
            self.itemconfigure(self._id_strip, image=self._composite_photo)
            for lid in self._id_grid_lines:
                self.itemconfigure(lid, state="hidden")
        except Exception:
            pass

    def _update_overlay_coords(self) -> None:
        """Швидке оновлення лише координат фігур без перемальовування картинок."""
        x0, y0, x1, y1 = self._track_bounds()
        track_w = max(10, x1 - x0)
        self.coords(self._id_bg, x0, y0, x1, y1)
        self.coords(self._id_strip, x0, y0)

        if not self.tiles:
            slots = len(self._id_grid_lines) + 1
            slot_w = track_w / slots
            for i, lid in enumerate(self._id_grid_lines, start=1):
                sx = int(x0 + i * slot_w)
                self.coords(lid, sx, y0 + 2, sx, y1 - 2)

        xs = self._frac_to_x(self.start_frac)
        xe = self._frac_to_x(self.end_frac)
        xp = self._frac_to_x(self.playhead_frac)
        mid_y = (y0 + y1) // 2
        hw = self._handle_w

        if xs > x0:
            self.coords(self._id_dim_left, x0, y0, xs, y1)
            self.itemconfigure(self._id_dim_left, state="normal")
        else:
            self.itemconfigure(self._id_dim_left, state="hidden")

        if xe < x1:
            self.coords(self._id_dim_right, xe, y0, x1, y1)
            self.itemconfigure(self._id_dim_right, state="normal")
        else:
            self.itemconfigure(self._id_dim_right, state="hidden")

        self.coords(self._id_border, xs, y0, xe, y1)
        self.coords(self._id_left_handle, xs - hw // 2, y0 - 1, xs + hw // 2, y1 + 1)
        self.coords(self._id_left_grip, xs, mid_y - 7, xs, mid_y + 7)
        self.coords(self._id_right_handle, xe - hw // 2, y0 - 1, xe + hw // 2, y1 + 1)
        self.coords(self._id_right_grip, xe, mid_y - 7, xe, mid_y + 7)
        # Бігунок playhead вищий за білу рамку обрізки + зручний маркер зверху для легкого захоплення
        self.coords(self._id_playhead_line, xp, y0 - 7, xp, y1 + 6)
        self.coords(
            self._id_playhead_dot,
            xp - 6,
            y0 - 8,
            xp + 6,
            y0 - 8,
            xp + 6,
            y0 - 2,
            xp,
            y0 + 3,
            xp - 6,
            y0 - 2,
        )

    def _hit_test(self, x: int, y: int = 30) -> str:
        _, y0, _, _ = self._track_bounds()
        xs = self._frac_to_x(self.start_frac)
        xe = self._frac_to_x(self.end_frac)
        xp = self._frac_to_x(self.playhead_frac)
        # Якщо клік по верхньому маркеру playhead — завжди захоплюємо playhead, навіть впритул до ручки
        if y <= y0 + 4 and abs(x - xp) <= 9:
            return "playhead"
        if abs(x - xs) <= self._handle_w + 4:
            return "start"
        if abs(x - xe) <= self._handle_w + 4:
            return "end"
        return "playhead"

    def _on_mouse_move(self, event: Any) -> None:
        _, y0, _, _ = self._track_bounds()
        xs = self._frac_to_x(self.start_frac)
        xe = self._frac_to_x(self.end_frac)
        xp = self._frac_to_x(self.playhead_frac)
        if event.y <= y0 + 4 and abs(event.x - xp) <= 9:
            self.configure(cursor="hand2")
        elif abs(event.x - xs) <= self._handle_w + 4 or abs(event.x - xe) <= self._handle_w + 4:
            self.configure(cursor="sb_h_double_arrow")
        else:
            self.configure(cursor="hand2")

    def _on_mouse_down(self, event: Any) -> None:
        mode = self._hit_test(event.x, event.y)
        self._dragging_mode = mode
        self._update_from_mouse_x(event.x, mode)

    def _on_mouse_drag(self, event: Any) -> None:
        if not self._dragging_mode:
            return
        self._update_from_mouse_x(event.x, self._dragging_mode)

    def _on_mouse_up(self, _event: Any) -> None:
        if not self._dragging_mode:
            return
        mode = self._dragging_mode
        self._dragging_mode = None
        if mode == "start":
            sec = self.start_frac * self.duration
        elif mode == "end":
            sec = self.end_frac * self.duration
        else:
            sec = self.playhead_frac * self.duration
        self.on_handle_released(mode, sec)

    def _update_from_mouse_x(self, x: int, mode: str) -> None:
        if self.duration <= 0:
            return
        frac = self._x_to_frac(x)
        min_gap = self._min_gap_frac()

        if min_gap >= 1.0:
            self.start_frac = 0.0
            self.end_frac = 1.0
            self.playhead_frac = max(0.0, min(1.0, frac))
        elif mode == "start":
            self.start_frac = max(0.0, min(frac, max(0.0, self.end_frac - min_gap)))
            self.playhead_frac = self.start_frac
        elif mode == "end":
            self.end_frac = min(1.0, max(frac, min(1.0, self.start_frac + min_gap)))
            self.playhead_frac = self.end_frac
        else:
            self.playhead_frac = max(self.start_frac, min(self.end_frac, frac))

        self._update_overlay_coords()
        s_sec = self.start_frac * self.duration
        e_sec = self.end_frac * self.duration
        self.on_range_changed(s_sec, e_sec, mode)


# ----------------------------------------------------------------------
# Копіювання файлу в буфер обміну Windows (CF_HDROP) та інтеграція з Telegram
# ----------------------------------------------------------------------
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


# ----------------------------------------------------------------------
# Легкі спливаючі підказки (ToolTips) у темній темі (~400 мс)
# ----------------------------------------------------------------------
class CTkToolTip:
    """Компактна спливаюча підказка при наведенні (або кліку по ?) на віджет CustomTkinter."""

    def __init__(
        self,
        widget: Any,
        text: str,
        delay_ms: int = 380,
        show_on_click: bool = False,
    ) -> None:
        self.widget = widget
        self.text = text
        self.delay_ms = delay_ms
        self.show_on_click = show_on_click
        self._after_id: str | None = None
        self._tip_win: tk.Toplevel | None = None
        self._last_xy: tuple[int, int] = (0, 0)

        targets = [widget]
        try:
            targets.extend(widget.winfo_children())
        except Exception:
            pass
        for t in targets:
            try:
                t.bind("<Enter>", self._on_enter, add="+")
                t.bind("<Leave>", self._on_leave, add="+")
                t.bind(
                    "<ButtonPress-1>",
                    self._on_click if show_on_click else self._on_leave,
                    add="+",
                )
            except Exception:
                pass
        try:
            widget.bind("<Destroy>", self._on_leave, add="+")
        except Exception:
            pass

    def _on_click(self, event: Any = None) -> None:
        if event is not None:
            self._last_xy = (
                int(getattr(event, "x_root", 0)),
                int(getattr(event, "y_root", 0)),
            )
        self._cancel_timer()
        self._show()

    def _on_enter(self, event: Any = None) -> None:
        if event is not None:
            self._last_xy = (
                int(getattr(event, "x_root", 0)),
                int(getattr(event, "y_root", 0)),
            )
        self._cancel_timer()
        try:
            self._after_id = self.widget.after(self.delay_ms, self._show)
        except Exception:
            self._after_id = None

    def _on_leave(self, _event: Any = None) -> None:
        self._cancel_timer()
        self._hide()

    def _cancel_timer(self) -> None:
        if self._after_id is not None:
            try:
                self.widget.after_cancel(self._after_id)
            except Exception:
                pass
            self._after_id = None

    def _show(self) -> None:
        self._after_id = None
        if self._tip_win is not None:
            return
        try:
            if not self.widget.winfo_exists():
                return
            x, y = self._last_xy
            if x == 0 and y == 0:
                x = self.widget.winfo_pointerx()
                y = self.widget.winfo_pointery()

            tip = tk.Toplevel(self.widget)
            tip.wm_overrideredirect(True)
            tip.attributes("-topmost", True)
            tip.configure(bg="#3B4256")

            inner = tk.Label(
                tip,
                text=self.text,
                justify="left",
                bg="#1E222E",
                fg=COLORS["text"],
                font=("Segoe UI", 9),
                wraplength=320,
                padx=10,
                pady=6,
            )
            inner.pack(padx=1, pady=1)

            tip.update_idletasks()
            tw = tip.winfo_reqwidth()
            th = tip.winfo_reqheight()
            sw = tip.winfo_screenwidth()
            sh = tip.winfo_screenheight()

            px = min(x + 12, max(8, sw - tw - 12))
            py = y + 18
            if py + th > sh - 12:
                py = max(8, y - th - 12)

            tip.wm_geometry(f"+{px}+{py}")
            self._tip_win = tip
        except Exception:
            self._hide()

    def _hide(self) -> None:
        if self._tip_win is not None:
            try:
                self._tip_win.destroy()
            except Exception:
                pass
            self._tip_win = None


# ----------------------------------------------------------------------
# Автовизначення апаратного GPU-кодера FFmpeg (NVENC → QSV → AMF → CPU)
# ----------------------------------------------------------------------
HW_ENCODER_ORDER = ("h264_nvenc", "h264_amf", "h264_qsv")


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
        args.extend(
            [
                "-b:v",
                f"{video_kbps}k",
                "-maxrate",
                f"{video_kbps}k",
                "-bufsize",
                f"{video_kbps * 2}k",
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


def create_telegram_plane_icon(
    color_rgba: tuple[int, int, int, int] = (248, 250, 252, 255),
    size: int = 16,
) -> Any:
    """
    Малює чіткий паперовий літачок у стилі Telegram на прозорому полотні 64×64
    (4x supersampling) і зменшує до size×size через Image.Resampling.LANCZOS.
    """
    Image, _ = _get_pil()
    if Image is None:
        return None
    try:
        from PIL import ImageDraw
    except Exception:
        return None

    canvas = Image.new("RGBA", (64, 64), (0, 0, 0, 0))
    draw = ImageDraw.Draw(canvas)

    # Верхнє ліве крило (нахил у правий верхній кут)
    draw.polygon([(59, 6), (5, 28), (23, 35)], fill=color_rgba)
    # Нижнє праве крило (відокремлене чітким внутрішнім діагональним прорізом)
    draw.polygon([(59, 6), (29, 39), (49, 57)], fill=color_rgba)
    # Нижній внутрішній згин (кіль літачка)
    keel_rgba = (
        color_rgba[0],
        color_rgba[1],
        color_rgba[2],
        max(0, int(color_rgba[3] * 0.78)),
    )
    draw.polygon([(25, 38), (26, 54), (35, 45)], fill=keel_rgba)

    resized = canvas.resize((size, size), Image.Resampling.LANCZOS)
    return ctk.CTkImage(light_image=resized, dark_image=resized, size=(size, size))


class CTkConfirmDialog(ctk.CTkToplevel):
    """Модальне вікно підтвердження у темному стилі CustomTkinter (без системних messagebox)."""

    def __init__(
        self,
        parent: ctk.CTk,
        *,
        title: str,
        message: str,
        confirm_text: str = "Підтвердити",
        cancel_text: str = "Скасувати",
        danger: bool = True,
        icon_emoji: str = "⚠",
    ) -> None:
        super().__init__(parent)
        self.result: bool = False

        self.title(APP_NAME)
        self.configure(fg_color=COLORS["bg"])
        self.resizable(False, False)
        self.transient(parent)
        self.protocol("WM_DELETE_WINDOW", self._on_cancel)

        ico_file = resource_path("icon.ico")
        if sys.platform == "win32" and ico_file.is_file():
            try:
                self.after(150, lambda: self.iconbitmap(str(ico_file)))
            except Exception:
                pass

        card = ctk.CTkFrame(
            self,
            fg_color=COLORS["card"],
            border_color=COLORS["card_border"],
            border_width=1,
            corner_radius=12,
        )
        card.pack(fill="both", expand=True, padx=14, pady=(14, 10))

        header_row = ctk.CTkFrame(card, fg_color="transparent")
        header_row.pack(fill="x", padx=18, pady=(14, 8))

        badge_bg = "#3B1519" if danger else COLORS["secondary"]
        badge_fg = COLORS["danger"] if danger else COLORS["accent"]
        ctk.CTkLabel(
            header_row,
            text=icon_emoji,
            font=ctk.CTkFont(family="Segoe UI Emoji", size=18),
            text_color=badge_fg,
            fg_color=badge_bg,
            width=36,
            height=36,
            corner_radius=10,
        ).pack(side="left", padx=(0, 12))

        ctk.CTkLabel(
            header_row,
            text=title,
            font=ctk.CTkFont(family="Segoe UI", size=15, weight="bold"),
            text_color=COLORS["text"],
            anchor="w",
        ).pack(side="left", fill="x", expand=True)

        ctk.CTkLabel(
            card,
            text=message,
            font=ctk.CTkFont(family="Segoe UI", size=13),
            text_color=COLORS["text_muted"],
            justify="left",
            anchor="w",
            wraplength=400,
        ).pack(fill="x", padx=18, pady=(0, 14))

        btn_row = ctk.CTkFrame(card, fg_color="transparent")
        btn_row.pack(fill="x", padx=18, pady=(0, 12))

        self.confirm_btn = ctk.CTkButton(
            btn_row,
            text=confirm_text,
            font=ctk.CTkFont(family="Segoe UI", size=13, weight="bold"),
            fg_color=COLORS["danger"] if danger else COLORS["accent"],
            hover_color=COLORS["danger_hover"] if danger else COLORS["accent_hover"],
            text_color=COLORS["text"],
            height=36,
            corner_radius=8,
            command=self._on_confirm,
        )
        self.confirm_btn.pack(side="right")

        self.cancel_btn = ctk.CTkButton(
            btn_row,
            text=cancel_text,
            font=ctk.CTkFont(family="Segoe UI", size=13, weight="bold"),
            fg_color=COLORS["secondary"],
            hover_color=COLORS["secondary_hover"],
            text_color=COLORS["text"],
            height=36,
            corner_radius=8,
            command=self._on_cancel,
        )
        self.cancel_btn.pack(side="right", padx=(0, 10))

        self.bind("<Escape>", lambda _e: self._on_cancel())
        self.bind("<Return>", lambda _e: self._on_confirm())

        self.update_idletasks()
        dlg_w = max(440, self.winfo_reqwidth())
        dlg_h = max(145, self.winfo_reqheight())
        try:
            parent.update_idletasks()
            if parent.winfo_viewable():
                px = parent.winfo_rootx() + (parent.winfo_width() - dlg_w) // 2
                py = parent.winfo_rooty() + (parent.winfo_height() - dlg_h) // 2
            else:
                px = (self.winfo_screenwidth() - dlg_w) // 2
                py = (self.winfo_screenheight() - dlg_h) // 2
            px = max(20, px)
            py = max(20, py)
            self.geometry(f"{dlg_w}x{dlg_h}+{px}+{py}")
        except Exception:
            self.geometry(f"{dlg_w}x{dlg_h}")

        self.lift()
        self.focus_force()
        try:
            self.grab_set()
        except Exception:
            pass

    def _on_confirm(self) -> None:
        self.result = True
        try:
            self.grab_release()
        except Exception:
            pass
        self.destroy()

    def _on_cancel(self) -> None:
        self.result = False
        try:
            self.grab_release()
        except Exception:
            pass
        self.destroy()


# ----------------------------------------------------------------------
# Автооновлення з GitHub Releases (Mysterion0713/YoinkDL) та CTkUpdateDialog
# ----------------------------------------------------------------------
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
    zip_str = str(zip_path.resolve()) if zip_path is not None else ""
    lines = [
        "@echo off",
        "chcp 65001 >nul",
        "setlocal EnableExtensions",
        f'set "OLD_PID={int(old_pid)}"',
        f'set "STAGE_DIR={stage_dir.resolve()}"',
        f'set "PAYLOAD_ROOT={payload_root.resolve()}"',
        f'set "APP_DIR={target_app_dir.resolve()}"',
        f'set "ZIP_FILE={zip_str}"',
        "",
        'if "%OLD_PID%" NEQ "0" (',
        "    for /L %%I in (1,1,35) do (",
        '        tasklist /FI "PID eq %OLD_PID%" /NH 2>nul | findstr /R /C:"[ ][ ]*%OLD_PID%[ ]" >nul',
        "        if errorlevel 1 goto :pid_done",
        "        ping 127.0.0.1 -n 2 >nul",
        "    )",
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
            f'robocopy "%PAYLOAD_ROOT%" "%APP_DIR%" /E /IS /IT /IM /R:8 /W:1 /NFL /NDL /NJH /NJS /NP /XF {excl_list} >nul',
        ]
    )
    if relaunch:
        lines.extend(
            [
                'if exist "%APP_DIR%\\YoinkDL.exe" (',
                '    start "" /D "%APP_DIR%" "%APP_DIR%\\YoinkDL.exe" --ignore-pid %OLD_PID%',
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


class CTkUpdateDialog(ctk.CTkToplevel):
    """Темне модальне вікно оновлення YoinkDL з GitHub Releases."""

    def __init__(self, parent: YoinkDLApp, info: ReleaseUpdateInfo) -> None:
        super().__init__(parent)
        self.app_ref = parent
        self.info = info
        self._downloading = False
        self._cancel_event = threading.Event()
        self._ico_after_id: str | None = None

        self.title(f"{APP_NAME} — Оновлення")
        self.configure(fg_color=COLORS["bg"])
        self.resizable(False, False)
        self.transient(parent)
        self.protocol("WM_DELETE_WINDOW", self._on_later_clicked)

        ico_file = resource_path("icon.ico")
        if sys.platform == "win32" and ico_file.is_file():
            try:
                def _set_ico(p: str = str(ico_file)) -> None:
                    self._ico_after_id = None
                    if self.winfo_exists():
                        try:
                            self.iconbitmap(p)
                        except Exception:
                            pass

                self._ico_after_id = self.after(210, _set_ico)
            except Exception:
                pass

        card = ctk.CTkFrame(
            self,
            fg_color=COLORS["card"],
            border_color=COLORS["card_border"],
            border_width=1,
            corner_radius=14,
        )
        card.pack(fill="both", expand=True, padx=14, pady=14)

        header_row = ctk.CTkFrame(card, fg_color="transparent")
        header_row.pack(fill="x", padx=20, pady=(16, 10))

        ctk.CTkLabel(
            header_row,
            text="⬆",
            font=ctk.CTkFont(family="Segoe UI", size=18, weight="bold"),
            text_color=COLORS["success"],
            fg_color=COLORS["success_bg"],
            width=38,
            height=38,
            corner_radius=10,
        ).pack(side="left", padx=(0, 12))

        title_col = ctk.CTkFrame(header_row, fg_color="transparent")
        title_col.pack(side="left", fill="x", expand=True)

        ctk.CTkLabel(
            title_col,
            text="Доступна нова версія YoinkDL",
            font=ctk.CTkFont(family="Segoe UI", size=16, weight="bold"),
            text_color=COLORS["text"],
            anchor="w",
        ).pack(anchor="w")

        ver_sub = f"Поточна: ver. {APP_VERSION}   →   Нова: v{info.version_str}"
        if info.published_at:
            ver_sub += f"  ({info.published_at})"
        ctk.CTkLabel(
            title_col,
            text=ver_sub,
            font=ctk.CTkFont(family="Consolas", size=12, weight="bold"),
            text_color=COLORS["success"],
            anchor="w",
        ).pack(anchor="w", pady=(2, 0))

        is_frozen = bool(getattr(sys, "frozen", False))
        if not is_frozen:
            pkg_text = "Запущено з .py — кнопка «Оновити зараз» відкриє сторінку релізу на GitHub"
        elif info.asset_name:
            kind_lbl = "легкий пакет оновлення" if info.is_light_update else "повний портативний архів"
            pkg_text = f"Пакет: {info.asset_name} ({format_archive_size(info.asset_size)}, {kind_lbl})"
        else:
            pkg_text = "Прямий ZIP-пакет не знайдено — відкриється сторінка релізу на GitHub"

        ctk.CTkLabel(
            card,
            text=pkg_text,
            font=ctk.CTkFont(family="Segoe UI", size=11),
            text_color=COLORS["text_muted"],
            anchor="w",
        ).pack(fill="x", padx=20, pady=(0, 8))

        ctk.CTkLabel(
            card,
            text="Що нового:",
            font=ctk.CTkFont(family="Segoe UI", size=12, weight="bold"),
            text_color=COLORS["text"],
            anchor="w",
        ).pack(fill="x", padx=20, pady=(0, 4))

        notes_box = ctk.CTkTextbox(
            card,
            width=480,
            height=165,
            fg_color=COLORS["input_bg"],
            border_color=COLORS["card_border"],
            border_width=1,
            corner_radius=10,
            text_color=COLORS["text"],
            font=ctk.CTkFont(family="Segoe UI", size=12),
            wrap="word",
        )
        notes_box.pack(fill="both", expand=True, padx=20, pady=(0, 10))
        changelog_text = info.body.strip() if info.body.strip() else f"Реліз {info.tag_name} доступний на GitHub."
        notes_box.insert("1.0", changelog_text)
        notes_box.configure(state="disabled")

        self.progress_frame = ctk.CTkFrame(card, fg_color="transparent")
        self.progress_bar = ctk.CTkProgressBar(
            self.progress_frame,
            height=10,
            corner_radius=5,
            fg_color=COLORS["input_bg"],
            progress_color=COLORS["success"],
        )
        self.progress_bar.set(0.0)
        self.progress_bar.pack(fill="x", pady=(0, 4))

        self.status_lbl = ctk.CTkLabel(
            self.progress_frame,
            text="",
            font=ctk.CTkFont(family="Segoe UI", size=11),
            text_color=COLORS["text_muted"],
            anchor="w",
        )
        self.status_lbl.pack(fill="x")

        btn_row = ctk.CTkFrame(card, fg_color="transparent")
        btn_row.pack(fill="x", padx=20, pady=(4, 16))

        self.github_btn = ctk.CTkButton(
            btn_row,
            text="Відкрити на GitHub",
            font=ctk.CTkFont(family="Segoe UI", size=12),
            fg_color=COLORS["secondary"],
            hover_color=COLORS["secondary_hover"],
            text_color=COLORS["text"],
            width=148,
            height=34,
            corner_radius=8,
            command=lambda: open_external_url(self.info.html_url or GITHUB_RELEASES_URL),
        )
        self.github_btn.pack(side="left")

        self.update_now_btn = ctk.CTkButton(
            btn_row,
            text="Оновити зараз",
            font=ctk.CTkFont(family="Segoe UI", size=13, weight="bold"),
            fg_color="#16A34A",
            hover_color="#15803D",
            text_color="#FFFFFF",
            width=142,
            height=34,
            corner_radius=8,
            command=self._on_update_now_clicked,
        )
        self.update_now_btn.pack(side="right")

        self.later_btn = ctk.CTkButton(
            btn_row,
            text="Пізніше",
            font=ctk.CTkFont(family="Segoe UI", size=12),
            fg_color=COLORS["secondary"],
            hover_color=COLORS["secondary_hover"],
            text_color=COLORS["text"],
            width=104,
            height=34,
            corner_radius=8,
            command=self._on_later_clicked,
        )
        self.later_btn.pack(side="right", padx=(0, 8))

        self.bind("<Escape>", lambda _e: self._on_later_clicked())

        self.update_idletasks()
        dw = max(530, self.winfo_reqwidth())
        dh = max(370, self.winfo_reqheight())
        try:
            parent.update_idletasks()
            if parent.winfo_viewable():
                px = max(20, parent.winfo_rootx() + (parent.winfo_width() - dw) // 2)
                py = max(20, parent.winfo_rooty() + (parent.winfo_height() - dh) // 2)
            else:
                px = max(20, (self.winfo_screenwidth() - dw) // 2)
                py = max(20, (self.winfo_screenheight() - dh) // 2)
            self.geometry(f"{dw}x{dh}+{px}+{py}")
        except Exception:
            self.geometry(f"{dw}x{dh}")

        self.lift()
        self.focus_force()
        try:
            self.grab_set()
        except Exception:
            pass

    def _close_dialog(self) -> None:
        if self._ico_after_id is not None:
            try:
                self.after_cancel(self._ico_after_id)
            except Exception:
                pass
            self._ico_after_id = None
        try:
            self.grab_release()
        except Exception:
            pass
        if self.app_ref.update_window is self:
            self.app_ref.update_window = None
        if self.winfo_exists():
            self.destroy()

    def _on_later_clicked(self) -> None:
        if self._downloading:
            self._cancel_event.set()
            if self.winfo_exists():
                self.status_lbl.configure(text="Скасування завантаження...", text_color=COLORS["warning"])
            return
        self._close_dialog()

    def _on_update_now_clicked(self) -> None:
        if self._downloading:
            return
        # При запуску з .py або за відсутності прямого ZIP не чіпаємо вихідники — відкриваємо реліз у браузері
        if not getattr(sys, "frozen", False) or not self.info.asset_url:
            open_external_url(self.info.html_url or GITHUB_RELEASES_URL)
            self._close_dialog()
            return

        self._downloading = True
        self._cancel_event.clear()
        self.progress_frame.pack(fill="x", padx=20, pady=(0, 10), before=self.github_btn.master)
        self.progress_bar.set(0.0)
        self.status_lbl.configure(
            text=f"Підключення до GitHub ({self.info.asset_name})...",
            text_color=COLORS["text_muted"],
        )
        self.update_now_btn.configure(state="disabled", text="Завантаження...")
        self.later_btn.configure(text="Скасувати")
        self.update_idletasks()
        try:
            req_h = max(415, self.winfo_reqheight())
            req_w = max(530, self.winfo_width())
            self.geometry(f"{req_w}x{req_h}")
        except Exception:
            pass

        threading.Thread(target=self._download_and_prepare_worker, daemon=True).start()

    def _ui_update_progress(self, fraction: float, status_text: str) -> None:
        if not self.winfo_exists():
            return
        self.progress_bar.set(max(0.0, min(1.0, fraction)))
        self.status_lbl.configure(text=status_text, text_color=COLORS["text_muted"])

    def _ui_update_failed(self, err_msg: str, cancelled: bool = False) -> None:
        self._downloading = False
        if not self.winfo_exists():
            return
        self.update_now_btn.configure(state="normal", text="Оновити зараз")
        self.later_btn.configure(text="Пізніше")
        color = COLORS["warning"] if cancelled else COLORS["danger"]
        self.status_lbl.configure(text=err_msg, text_color=color)

    def _ui_launch_updater_and_exit(self, bat_path_str: str) -> None:
        self._downloading = False
        if self.winfo_exists():
            self.progress_bar.set(1.0)
            self.status_lbl.configure(
                text="Оновлення готове! Перезапуск YoinkDL...",
                text_color=COLORS["success"],
            )
            self.update_idletasks()
        self.app_ref._launch_update_bat_and_exit(Path(bat_path_str))

    def _download_and_prepare_worker(self) -> None:
        safe_ver = re.sub(r"[^A-Za-z0-9._-]", "_", self.info.version_str or "latest")
        tmp_root = Path(tempfile.gettempdir())
        zip_path = tmp_root / f"yoinkdl_update_{safe_ver}.zip"
        part_path = tmp_root / f"yoinkdl_update_{safe_ver}.zip.part"
        stage_dir = tmp_root / f"yoinkdl_update_stage_{safe_ver}"
        bat_path = tmp_root / "yoinkdl_apply_update.bat"

        try:
            if part_path.exists():
                part_path.unlink(missing_ok=True)

            req = urllib.request.Request(
                self.info.asset_url,
                headers={"User-Agent": f"YoinkDL/{APP_VERSION}"},
            )
            downloaded = 0
            last_ui_ts = 0.0
            with urllib.request.urlopen(req, timeout=25) as resp:
                hdr_len = int(resp.headers.get("Content-Length") or 0)
                total_bytes = hdr_len if hdr_len > 0 else self.info.asset_size
                with part_path.open("wb") as out_f:
                    while True:
                        if self._cancel_event.is_set():
                            raise InterruptedError("Завантаження скасовано користувачем.")
                        chunk = resp.read(65536)
                        if not chunk:
                            break
                        out_f.write(chunk)
                        downloaded += len(chunk)
                        now_ts = time.monotonic()
                        if now_ts - last_ui_ts >= 0.05:
                            last_ui_ts = now_ts
                            if total_bytes > 0:
                                frac = min(0.92, downloaded / total_bytes)
                                pct = int((downloaded / total_bytes) * 100)
                                msg = (
                                    f"Завантаження: {pct}% "
                                    f"({format_archive_size(downloaded)} / {format_archive_size(total_bytes)})"
                                )
                            else:
                                frac = 0.5
                                msg = f"Завантажено: {format_archive_size(downloaded)}"
                            self.app_ref._post_ui(self._ui_update_progress, frac, msg)

            if self._cancel_event.is_set():
                raise InterruptedError("Завантаження скасовано користувачем.")

            if zip_path.exists():
                zip_path.unlink(missing_ok=True)
            part_path.rename(zip_path)

            self.app_ref._post_ui(
                self._ui_update_progress,
                0.95,
                "Перевірка цілісності ZIP та розпакування у тимчасову папку...",
            )
            app_dir = get_app_dir()
            payload_root = extract_and_prepare_update_stage(zip_path, stage_dir, app_dir)

            bat_script = build_apply_update_bat_script(
                old_pid=os.getpid(),
                stage_dir=stage_dir,
                payload_root=payload_root,
                target_app_dir=app_dir,
                zip_path=zip_path,
                relaunch=True,
                kill_host=True,
            )
            bat_path.write_bytes(bat_script.encode("utf-8"))

            self.app_ref._debug_log(
                "UPDATE",
                f"Пакет v{self.info.version_str} перевірено і розпаковано ({payload_root}); запуск {bat_path}",
            )
            self.app_ref._post_ui(self._ui_launch_updater_and_exit, str(bat_path))
        except InterruptedError as cancel_exc:
            part_path.unlink(missing_ok=True)
            zip_path.unlink(missing_ok=True)
            shutil.rmtree(stage_dir, ignore_errors=True)
            self.app_ref._post_ui(self._ui_update_failed, str(cancel_exc), True)
        except Exception as exc:
            part_path.unlink(missing_ok=True)
            zip_path.unlink(missing_ok=True)
            shutil.rmtree(stage_dir, ignore_errors=True)
            self.app_ref._debug_log("UPDATE", f"Помилка завантаження оновлення: {exc}")
            self.app_ref._post_ui(
                self._ui_update_failed,
                f"Не вдалося оновити автоматично: {exc}",
                False,
            )


# ----------------------------------------------------------------------
# Системний трей Windows (Shell_NotifyIconW), локальний IPC-міст та діалог плагіна
# ----------------------------------------------------------------------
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
        self._msg_taskbar_created: int = 0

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
                if self._nid_data is not None:
                    shell32.Shell_NotifyIconW(self.NIM_DELETE, ctypes.byref(self._nid_data))
                    self._nid_data = None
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


class LocalIPCServer:
    """
    Легкий локальний HTTP-міст строго на 127.0.0.1 для Single-Instance та зв'язку з yoinkdl_host.exe.
    Усі дії з інтерфейсом делегуються через app._post_ui(...).
    """

    def __init__(self, app: YoinkDLApp) -> None:
        self.app = app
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
                    self._send_json(
                        200,
                        {
                            "ok": True,
                            "pid": os.getpid(),
                            "version": APP_VERSION,
                            "hidden_in_tray": parent_ipc.app._hidden_in_tray,
                            "is_downloading": parent_ipc.app.is_downloading,
                        },
                    )
                    return
                self._send_json(404, {"ok": False, "error": "Not found"})

            def do_POST(self) -> None:
                if not self._check_auth():
                    return
                data = self._read_body_json()
                if self.path == "/focus":
                    parent_ipc.app._post_ui(parent_ipc.app.restore_from_tray)
                    self._send_json(200, {"ok": True})
                    return
                if self.path == "/open_url":
                    url = str(data.get("url") or "").strip()
                    mode_str = str(data.get("mode") or "").strip()
                    parent_ipc.app._post_ui(
                        parent_ipc.app._ipc_open_url_on_main, url, mode_str
                    )
                    self._send_json(200, {"ok": True})
                    return
                if self.path == "/add_to_queue":
                    url = str(data.get("url") or "").strip()
                    mode_str = str(data.get("mode") or "video").strip()
                    parent_ipc.app._post_ui(
                        parent_ipc.app._ipc_add_to_queue_on_main, url, mode_str
                    )
                    self._send_json(
                        200,
                        {
                            "ok": True,
                            "queue_count": len(parent_ipc.app.download_queue) + 1,
                        },
                    )
                    return
                if self.path == "/reload_history":
                    parent_ipc.app._post_ui(parent_ipc.app._load_history)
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
            self.app._debug_log("IPC_ERR", f"Не вдалося запустити локальний IPC-міст: {exc}")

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


class CTkPluginSetupDialog(ctk.CTkToplevel):
    """Вікно підключення браузерного плагіна YoinkDL (Chrome / Opera / Opera GX / Edge) у темному стилі."""

    def __init__(self, parent: YoinkDLApp) -> None:
        super().__init__(parent)
        self.app = parent
        self.title(f"{APP_NAME} — Плагін для Chrome та Opera / Opera GX")
        self.geometry("690x610")
        self.minsize(620, 520)
        self.configure(fg_color=COLORS["bg"])
        self.transient(parent)

        ico_file = resource_path("icon.ico")
        if sys.platform == "win32" and ico_file.is_file():
            try:
                self.after(60, lambda p=str(ico_file): self.iconbitmap(p))
            except Exception:
                pass

        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(1, weight=1)

        # Верхня картка статусу та кнопки «Підключити Native Host»
        top_card = ctk.CTkFrame(
            self,
            fg_color=COLORS["card"],
            border_color=COLORS["card_border"],
            border_width=1,
            corner_radius=12,
        )
        top_card.grid(row=0, column=0, sticky="ew", padx=16, pady=(14, 10))
        top_card.grid_columnconfigure(0, weight=1)

        ctk.CTkLabel(
            top_card,
            text="🧩 Гібридний плагін браузера (Manifest V3 + Native Messaging)",
            font=ctk.CTkFont(family="Segoe UI", size=15, weight="bold"),
            text_color=COLORS["text"],
            anchor="w",
        ).grid(row=0, column=0, columnspan=2, sticky="w", padx=14, pady=(12, 4))

        self.status_badge = ctk.CTkLabel(
            top_card,
            text="Перевірка статусу...",
            font=ctk.CTkFont(family="Segoe UI", size=12, weight="bold"),
            corner_radius=8,
            padx=10,
            pady=4,
            fg_color=COLORS["secondary"],
            text_color=COLORS["text_muted"],
            anchor="w",
        )
        self.status_badge.grid(row=1, column=0, columnspan=2, sticky="w", padx=14, pady=(0, 8))

        btn_bar = ctk.CTkFrame(top_card, fg_color="transparent")
        btn_bar.grid(row=2, column=0, columnspan=2, sticky="ew", padx=14, pady=(0, 10))

        self.connect_btn = ctk.CTkButton(
            btn_bar,
            text="🔗 Підключити Native Host (Chrome / Opera / Edge)",
            font=ctk.CTkFont(family="Segoe UI", size=12, weight="bold"),
            fg_color=COLORS["accent"],
            hover_color=COLORS["accent_hover"],
            text_color=COLORS["text"],
            height=34,
            corner_radius=8,
            command=self._on_connect_clicked,
        )
        self.connect_btn.pack(side="left", padx=(0, 8))

        self.open_ext_btn = ctk.CTkButton(
            btn_bar,
            text="📂 Відкрити папку плагіна",
            font=ctk.CTkFont(family="Segoe UI", size=12, weight="bold"),
            fg_color=COLORS["secondary"],
            hover_color=COLORS["secondary_hover"],
            text_color=COLORS["text"],
            height=34,
            corner_radius=8,
            command=self._open_extension_folder,
        )
        self.open_ext_btn.pack(side="left")

        copy_bar = ctk.CTkFrame(top_card, fg_color="transparent")
        copy_bar.grid(row=3, column=0, columnspan=2, sticky="ew", padx=14, pady=(0, 12))

        ctk.CTkLabel(
            copy_bar,
            text="Швидке копіювання адреси:",
            font=ctk.CTkFont(family="Segoe UI", size=11),
            text_color=COLORS["text_muted"],
        ).pack(side="left", padx=(0, 8))

        self.copy_chrome_btn = ctk.CTkButton(
            copy_bar,
            text="📋 chrome://extensions",
            font=ctk.CTkFont(family="Consolas", size=11, weight="bold"),
            fg_color=COLORS["input_bg"],
            hover_color=COLORS["secondary_hover"],
            border_color=COLORS["card_border"],
            border_width=1,
            text_color=COLORS["text"],
            height=26,
            width=168,
            corner_radius=6,
            command=lambda: self._copy_text("chrome://extensions", self.copy_chrome_btn, "📋 chrome://extensions"),
        )
        self.copy_chrome_btn.pack(side="left", padx=(0, 6))

        self.copy_opera_btn = ctk.CTkButton(
            copy_bar,
            text="📋 opera://extensions",
            font=ctk.CTkFont(family="Consolas", size=11, weight="bold"),
            fg_color=COLORS["input_bg"],
            hover_color=COLORS["secondary_hover"],
            border_color=COLORS["card_border"],
            border_width=1,
            text_color=COLORS["text"],
            height=26,
            width=164,
            corner_radius=6,
            command=lambda: self._copy_text("opera://extensions", self.copy_opera_btn, "📋 opera://extensions"),
        )
        self.copy_opera_btn.pack(side="left")

        # Основна область із покроковою інструкцією та полем додаткового Extension ID
        body_scroll = ctk.CTkScrollableFrame(
            self,
            fg_color=COLORS["card"],
            border_color=COLORS["card_border"],
            border_width=1,
            corner_radius=12,
        )
        body_scroll.grid(row=1, column=0, sticky="nsew", padx=16, pady=(0, 10))
        body_scroll.grid_columnconfigure(0, weight=1)

        ext_dir_str = str(get_browser_extension_dir())
        guide_text = (
            "Покрокове встановлення (без прав адміністратора):\n\n"
            "• КРОК 1 — Підключіть Native Host:\n"
            "  Натисніть синю кнопку «🔗 Підключити Native Host» вище. Програма автоматично створить\n"
            "  yoinkdl_native_host.json і пропише його в реєстрі поточного користувача (HKCU).\n\n"
            "• КРОК 2А — Для Google Chrome / Microsoft Edge / Brave:\n"
            "  1) Скопіюйте кнопкою вище та вставте в адресний рядок браузера: chrome://extensions\n"
            "  2) Увімкніть перемикач «Режим розробника» (Developer mode) у правому верхньому куті.\n"
            "  3) Натисніть «Завантажити розпаковане» (Load unpacked) та оберіть папку:\n"
            f"     {ext_dir_str}\n"
            "  4) Натисніть значок пазла (🧩) біля адресного рядка → закріпіть YoinkDL шпилькою (📌).\n\n"
            "• КРОК 2Б — Для Opera та Opera GX:\n"
            "  1) Відкрийте в адресному рядку: opera://extensions (або натисніть Ctrl+Shift+E).\n"
            "  2) Увімкніть «Режим розробника» (Developer mode) зверху праворуч.\n"
            "  3) Натисніть «Завантажити розпаковане» (Load unpacked) та оберіть папку browser_extension.\n"
            "  4) Натисніть значок кубика розширень у панелі Opera → закріпіть YoinkDL шпилькою (📌).\n\n"
            f"• Фіксований ID плагіна: {FIXED_EXTENSION_ID}\n"
            "• Автономна робота: завантаження у фоні працює навіть коли вікно YoinkDL закрите.\n"
            "• Перенесення папки: якщо ви перемістите портативну папку YoinkDL в інше місце —\n"
            "  достатньо один раз запустити YoinkDL.exe або повторно натиснути «Підключити Native Host»."
        )

        ctk.CTkLabel(
            body_scroll,
            text=guide_text,
            font=ctk.CTkFont(family="Segoe UI", size=12),
            text_color=COLORS["text"],
            justify="left",
            anchor="w",
        ).grid(row=0, column=0, sticky="ew", padx=12, pady=(8, 12))

        extra_box = ctk.CTkFrame(
            body_scroll,
            fg_color=COLORS["input_bg"],
            border_color=COLORS["card_border"],
            border_width=1,
            corner_radius=8,
        )
        extra_box.grid(row=1, column=0, sticky="ew", padx=10, pady=(0, 8))
        extra_box.grid_columnconfigure(1, weight=1)

        ctk.CTkLabel(
            extra_box,
            text="Додатковий Extension ID (необов'язково):",
            font=ctk.CTkFont(family="Segoe UI", size=11, weight="bold"),
            text_color=COLORS["text_muted"],
        ).grid(row=0, column=0, padx=(10, 8), pady=8, sticky="w")

        self.extra_id_entry = ctk.CTkEntry(
            extra_box,
            textvariable=parent.extra_ext_id_var,
            placeholder_text="32 символи a–p (якщо браузер видав інший ID)",
            font=ctk.CTkFont(family="Consolas", size=11),
            fg_color=COLORS["card"],
            border_color=COLORS["card_border"],
            text_color=COLORS["text"],
            height=28,
        )
        self.extra_id_entry.grid(row=0, column=1, padx=(0, 10), pady=8, sticky="ew")

        footer = ctk.CTkFrame(self, fg_color="transparent")
        footer.grid(row=2, column=0, sticky="ew", padx=16, pady=(0, 14))

        ctk.CTkButton(
            footer,
            text="Закрити",
            font=ctk.CTkFont(family="Segoe UI", size=12, weight="bold"),
            fg_color=COLORS["secondary"],
            hover_color=COLORS["secondary_hover"],
            text_color=COLORS["text"],
            width=110,
            height=32,
            corner_radius=8,
            command=self.destroy,
        ).pack(side="right")

        self.bind("<Escape>", lambda _e: self.destroy())
        self._refresh_status_ui()
        self.lift()
        self.focus_force()

    def _refresh_status_ui(self) -> None:
        ok, detail = get_native_host_registration_status()
        if ok:
            self.status_badge.configure(
                text=f"✓ Native Host активний: {detail}   ·   ID: {FIXED_EXTENSION_ID[:12]}...",
                fg_color=COLORS["success_bg"],
                text_color=COLORS["success"],
            )
        else:
            self.status_badge.configure(
                text=f"⚠ {detail} — натисніть «Підключити Native Host» нижче",
                fg_color=COLORS["warning_bg"],
                text_color=COLORS["warning"],
            )

    def _on_connect_clicked(self) -> None:
        extra_id = self.app.extra_ext_id_var.get().strip().lower()
        if extra_id and not re.fullmatch(r"[a-p]{32}", extra_id):
            self.status_badge.configure(
                text="⚠ Додатковий Extension ID має складатися рівно з 32 літер a–p (або залиште порожнім).",
                fg_color=COLORS["warning_bg"],
                text_color=COLORS["warning"],
            )
            return
        ok, msg, m_path = register_native_host_hkcu(extra_ext_id=extra_id)
        self.app._save_config()
        if ok:
            self.app._log(f"🧩 {msg}: {m_path}")
            self.app._set_status(f"Плагін підключено: {msg}", COLORS["success"])
        else:
            self.app._log(f"✕ {msg}")
            self.app._set_status(msg, COLORS["danger"])
        self._refresh_status_ui()

    def _open_extension_folder(self) -> None:
        ext_dir = get_browser_extension_dir()
        if not ext_dir.is_dir():
            self.status_badge.configure(
                text=f"⚠ Папку browser_extension не знайдено: {ext_dir}",
                fg_color=COLORS["warning_bg"],
                text_color=COLORS["warning"],
            )
            return
        if sys.platform == "win32":
            os.startfile(str(ext_dir))
        else:
            subprocess.Popen(["xdg-open", str(ext_dir)])

    def _copy_text(self, text: str, btn: ctk.CTkButton, orig_label: str) -> None:
        self.clipboard_clear()
        self.clipboard_append(text)
        btn.configure(text="✓ Скопійовано")
        self.after(1600, lambda: btn.configure(text=orig_label) if btn.winfo_exists() else None)


class YoinkDLApp(ctk.CTk):
    def __init__(
        self,
        start_in_tray: bool = False,
        initial_open_url: str = "",
        initial_queue_url: str = "",
        initial_mode: str = "",
    ) -> None:
        prepend_app_dir_to_path()
        if sys.platform == "win32":
            try:
                ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(
                    APP_USER_MODEL_ID
                )
            except Exception:
                pass

        super().__init__()
        if start_in_tray:
            self.withdraw()

        ctk.set_appearance_mode("dark")
        ctk.set_default_color_theme("blue")

        self.title(f"{APP_NAME} — Завантажувач відео та аудіо")
        self.geometry("890x790")
        self.minsize(780, 620)
        self.configure(fg_color=COLORS["bg"])

        # Стан програми
        self.ffmpeg_path: str | None = None
        self.ffplay_path: str | None = None
        self.is_downloading: bool = False
        self.is_updating: bool = False
        self.is_bootstrapping_ytdlp: bool = False
        self.is_inspecting: bool = False
        self.cancel_requested: bool = False
        self.cancel_event = threading.Event()
        self.current_process: subprocess.Popen | None = None
        self.active_processes: set[subprocess.Popen] = set()
        self.preview_processes: set[subprocess.Popen] = set()
        self._proc_lock = threading.Lock()
        self._debug_log_lock = threading.Lock()
        self._ui_queue: queue.SimpleQueue[tuple[Callable[..., Any], tuple[Any, ...]]] = (
            queue.SimpleQueue()
        )
        self._ui_pump_after_id: str | None = None
        self._ui_closing: bool = False
        self.ffplay_process: subprocess.Popen | None = None
        self.ffplay_pipe_process: subprocess.Popen | None = None
        self._is_preparing_ffplay: bool = False
        self._ffplay_req_id: int = 0
        self._playlist_current_idx: int = 0
        self._playlist_total_count: int = 0
        self._current_download_filename: str = ""
        self._indeterminate_active: bool = False
        self._icon_photo: tk.PhotoImage | None = None
        self._header_logo: ctk.CTkImage | None = None
        self._preview_thumb_img: ctk.CTkImage | None = None
        self._active_frame_ctk_img: ctk.CTkImage | None = None
        self._impersonate_chrome_supported: bool | None = None
        self._detected_hw_encoder: str | None = None
        self._hw_probe_started: bool = False
        self._tooltips: list[CTkToolTip] = []

        # Трекінг сесії для автоприбирання тимчасового «сміття» (.part, .ytdl, палітри GIF, прев'ю-кешу)
        self._session_start_time: float = time.time()
        self._session_output_dirs: set[str] = set()
        self._preview_cache_lock = threading.Lock()
        self._preview_cache_map: dict[str, str] = {}
        self._temp_preview_files: set[Path] = set()

        # Лічильники скасування фонових запитів («Чистий лист»)
        self._inspect_req_id: int = 0
        self._filmstrip_gen_id: int = 0
        self._thumb_req_id: int = 0
        self._thumb_debounce_after: str | None = None

        # Кеш прев'ю та потоків
        self.last_preview_info: dict[str, Any] | None = None
        self._currently_inspecting_url: str | None = None
        self._last_inspected_url: str | None = None
        self.cached_stream_webpage_url: str | None = None
        self.cached_video_stream_url: str | None = None
        self.cached_audio_stream_url: str | None = None
        self.cached_video_has_audio: bool = False
        self.cached_http_headers: dict[str, str] = {}

        self.preview_duration: float = 0.0
        self._syncing_clip: bool = False
        self._syncing_quality: bool = False

        # Останній файл, історія, черга, системний трей та плагін
        self.last_downloaded_file: str | None = None
        self.history_items: list[dict[str, Any]] = []
        self.history_window: ctk.CTkToplevel | None = None
        self.plugin_window: ctk.CTkToplevel | None = None
        self.about_window: ctk.CTkToplevel | None = None
        self.update_window: ctk.CTkToplevel | None = None
        self._latest_update_info: ReleaseUpdateInfo | None = None
        self._manual_update_checking: bool = False
        self._about_upd_btn: ctk.CTkButton | None = None
        self._about_upd_lbl: ctk.CTkLabel | None = None
        self.download_queue: list[QueueItem] = []
        self._queue_id_counter: int = 0
        self._active_bottom_tab: str = "log"
        self._log_collapsed: bool = False
        self._log_has_unread_error: bool = False
        self._advanced_open: bool = False
        self._hidden_in_tray: bool = bool(start_in_tray)
        self._was_zoomed_before_tray: bool = False
        self._tray_controller: Win32TrayController | None = None
        self._ipc_server: LocalIPCServer | None = None

        # Стан вікна (для збереження позиції/розміру/maximized та адаптивного центрування)
        self._window_maximized: bool = False
        self._normal_geometry: tuple[int, int, int | None, int | None] = (890, 790, None, None)
        self._last_side_pad: int = 24
        self._last_window_state: str = "normal"
        self._last_log_height: int = 170
        self._layout_after_id: str | None = None

        # Змінні інтерфейсу (усі зберігаються в config.json)
        self.output_dir_var = tk.StringVar(value=get_default_downloads_dir())
        self.playlist_var = tk.BooleanVar(value=False)
        self.overwrite_var = tk.BooleanVar(value=False)
        self.mute_var = tk.BooleanVar(value=False)
        self.quality_var = tk.StringVar(value=QUALITY_BEST)
        self.audio_quality_var = tk.StringVar(value=AUDIO_Q_MP3_320)

        self.clip_var = tk.BooleanVar(value=False)
        self.clip_start_var = tk.StringVar(value="00:00:00")
        self.clip_end_var = tk.StringVar(value="00:00:00")
        self.clip_output_var = tk.StringVar(value=CLIP_OUT_MP4)

        # Опції блоку «Додатково ▾»
        self.cookies_var = tk.StringVar(value=COOKIES_NONE)
        self.cookies_file_var = tk.StringVar(value="")
        self.template_var = tk.StringVar(value=TEMPLATE_TITLE)
        self.speed_limit_var = tk.StringVar(value=SPEED_UNLIMITED)
        self.parallel_var = tk.StringVar(value="1")

        self.sound_finish_var = tk.BooleanVar(value=True)
        self.auto_copy_var = tk.BooleanVar(value=False)
        self.clean_names_var = tk.BooleanVar(value=False)
        self.sponsorblock_var = tk.BooleanVar(value=False)
        self.gpu_accel_var = tk.BooleanVar(value=True)
        self.fast_cut_var = tk.BooleanVar(value=False)
        self.close_to_tray_var = tk.BooleanVar(value=False)
        self.extra_ext_id_var = tk.StringVar(value="")

        self._load_history()

        self._apply_window_icon()
        self.after(250, self._apply_window_icon)

        self._build_ui()
        self._setup_keyboard_shortcuts()
        self._setup_optional_drag_and_drop()
        self._load_config()
        self._bind_auto_save_traces()
        self._start_ui_queue_pump()

        self._check_ffmpeg_on_startup()
        self._ensure_ytdlp_on_startup()
        self.protocol("WM_DELETE_WINDOW", self._on_window_close_requested)

        # Запуск нативної іконки трею, локального IPC-мосту (127.0.0.1), автоприбирання %TEMP% і автосинхронізації Native Host
        self._init_tray_and_ipc(start_in_tray=start_in_tray)
        threading.Thread(
            target=self._startup_maintenance_worker,
            args=(self.extra_ext_id_var.get().strip(),),
            daemon=True,
        ).start()
        self.after(2500, self._start_silent_update_check)

        if initial_queue_url:
            self.after(
                120,
                lambda u=initial_queue_url, m=initial_mode: self._ipc_add_to_queue_on_main(u, m),
            )
        if initial_open_url:
            self.after(
                150,
                lambda u=initial_open_url, m=initial_mode: self._ipc_open_url_on_main(u, m),
            )

    # ------------------------------------------------------------------
    # Потокобезпечна черга UI-колбеків та діагностичне логування (debug.log)
    # ------------------------------------------------------------------
    def _post_ui(self, func: Callable[..., Any], *args: Any) -> None:
        """
        Безпечно передає UI-колбек із будь-якого фонового потоку в MainThread.
        Уникає прямих викликів tk.after() із фонових потоків, які на Windows +
        Python 3.12 / CustomTkinter можуть взаємно блокуватися (deadlock) на Tcl lock.
        """
        if self._ui_closing:
            return
        self._ui_queue.put((func, args))

    def _start_ui_queue_pump(self) -> None:
        if self._ui_closing:
            return
        self._drain_ui_queue()

    def _drain_ui_queue(self) -> None:
        if self._ui_closing:
            return
        processed = 0
        while processed < 64:
            try:
                func, args = self._ui_queue.get_nowait()
            except queue.Empty:
                break
            processed += 1
            try:
                func(*args)
            except Exception as exc:
                self._debug_log(
                    "UI_ERR",
                    f"Помилка в UI-колбеку {getattr(func, '__name__', repr(func))}: {exc}",
                )
        try:
            self._ui_pump_after_id = self.after(20, self._drain_ui_queue)
        except Exception:
            self._ui_pump_after_id = None

    def _debug_log(
        self,
        stage: str,
        detail: str = "",
        also_ui: bool = False,
    ) -> None:
        """Пише короткий діагностичний запис із міткою часу в debug.log (і за потреби в журнал)."""
        now = datetime.now()
        ts_file = now.strftime("%Y-%m-%d %H:%M:%S.%f")[:-3]
        msg_body = f"[{stage}] {detail}".strip()
        line = f"[{ts_file}] {msg_body}\n"
        try:
            log_path = get_debug_log_path()
            with self._debug_log_lock:
                try:
                    if log_path.is_file() and log_path.stat().st_size > 2 * 1024 * 1024:
                        log_path.write_text("", encoding="utf-8")
                except Exception:
                    pass
                with log_path.open("a", encoding="utf-8", errors="replace") as fh:
                    fh.write(line)
        except Exception:
            pass
        if also_ui and hasattr(self, "log_box"):
            ts_short = now.strftime("%H:%M:%S.%f")[:-3]
            self._post_ui(self._log, f"[{ts_short}] {msg_body}")

    def report_callback_exception(self, exc: Any, val: Any, tb: Any) -> None:
        """Перехоплює необроблені винятки Tkinter-колбеків і записує повний traceback у debug.log."""
        tb_str = "".join(traceback.format_exception(exc, val, tb)).strip()
        self._debug_log("TK_EXC", tb_str)
        if hasattr(self, "log_box"):
            self._post_ui(self._log, f"✕ Помилка UI ({exc.__name__}): {val}")

    def _clear_ctk_label_image(self, label: ctk.CTkLabel, text: str) -> None:
        """
        Безпечно відв'язує CTkImage/PhotoImage від внутрішнього tk.Label ДО очищення
        Python-посилання, щоб уникнути TclError: image "pyimageN" doesn't exist.
        """
        inner_lbl = getattr(label, "_label", None)
        if inner_lbl is not None:
            try:
                inner_lbl.configure(image="")
            except Exception:
                pass
        try:
            label.configure(image=None, text=text)
        except Exception:
            if inner_lbl is not None:
                try:
                    inner_lbl.configure(image="", text=text)
                except Exception:
                    pass

    def _apply_window_icon(self) -> None:
        ico_file = resource_path("icon.ico")
        if sys.platform == "win32" and ico_file.is_file():
            try:
                self.iconbitmap(default=str(ico_file))
                self.wm_iconbitmap(str(ico_file))
                return
            except tk.TclError:
                pass

        if self._icon_photo is None:
            Image, ImageTk = _get_pil()
            for candidate in ("icon.png", "image_12.jpg", "image_12.jpeg"):
                img_path = resource_path(candidate)
                if not img_path.is_file():
                    continue
                try:
                    if Image is not None and ImageTk is not None:
                        pil_img = Image.open(img_path).convert("RGBA")
                        pil_img.thumbnail((64, 64), Image.Resampling.LANCZOS)
                        self._icon_photo = ImageTk.PhotoImage(pil_img)
                    elif candidate.endswith(".png"):
                        self._icon_photo = tk.PhotoImage(file=str(img_path))
                    if self._icon_photo is not None:
                        self.iconphoto(True, self._icon_photo)
                        break
                except Exception:
                    continue

    # ------------------------------------------------------------------
    # Керування дочірніми процесами прев'ю, скидання та перезапуск (restart_app)
    # ------------------------------------------------------------------
    def _register_preview_proc(self, proc: subprocess.Popen) -> None:
        with self._proc_lock:
            self.preview_processes.add(proc)
            self.active_processes.add(proc)

    def _unregister_preview_proc(self, proc: subprocess.Popen) -> None:
        with self._proc_lock:
            self.preview_processes.discard(proc)
            self.active_processes.discard(proc)

    def _kill_all_preview_processes(self) -> None:
        """Миттєво вбиває всі активні процеси прев'ю (yt-dlp, ffmpeg, ffplay) без блокування UI."""
        self._stop_ffplay_preview()
        with self._proc_lock:
            procs = list(self.preview_processes)
            self.preview_processes.clear()
            for p in procs:
                self.active_processes.discard(p)
        for p in procs:
            kill_process_tree(p, non_blocking=True)

    def _cleanup_preview_cache_files(
        self, keep_urls: set[str] | None = None
    ) -> None:
        """
        Видаляє тимчасові локальні файли прев'ю (TikTok/Suno/fallback) поточної сесії.
        Якщо передано keep_urls — зберігає кеш активного перевіреного посилання (наприклад після завантаження).
        """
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
        remaining_tracked: set[Path] = set()
        for p in tracked:
            if not is_safe_temp_preview_file(p):
                # ЗАПОБІЖНИК №1: ніколи не видаляємо файли поза %TEMP%\yoinkdl_prev_*
                continue
            if _is_protected(p):
                remaining_tracked.add(p)
                continue
            try:
                if p.is_file():
                    p.unlink(missing_ok=True)
            except OSError:
                pass
        self._temp_preview_files = remaining_tracked

        if keep_urls:
            clean_keep = {u.strip() for u in keep_urls if u and u.strip()}
            self._preview_cache_map = {
                k: v
                for k, v in self._preview_cache_map.items()
                if k in clean_keep and os.path.isfile(v)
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

    def _ensure_local_preview_file(
        self,
        webpage_url: str,
        cookies_browser: str = COOKIES_NONE,
        cookies_file: str = "",
        cancel_check: Callable[[], bool] | None = None,
    ) -> str | None:
        """
        Завантажує легкий локальний прев'ю-файл (<=480p/720p MP4) через yt-dlp.exe
        (із --impersonate chrome для TikTok) у тимчасову папку сесії.
        Використовується одразу для TikTok і як автоматичний fallback при 403/помилці seek у ffmpeg/ffplay.
        """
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
                    self._impersonate_chrome_supported = check_impersonate_chrome_support(
                        ytdlp_exe
                    )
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
            t0 = time.time()
            rc, out_s, err_s = self._run_preview_subproc_with_timeout(cmd, timeout_sec=35.0)
            elapsed = time.time() - t0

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
                size_kb = cache_path.stat().st_size // 1024
                self._debug_log(
                    "PREVIEW_CACHE",
                    f"Готово ({size_kb} КБ за {elapsed:.2f} с): {cache_path.name}",
                )
                return local_str

            cache_path.unlink(missing_ok=True)
            self._debug_log(
                "PREVIEW_ERR",
                f"Не вдалося створити прев'ю-кеш (code={rc}, {elapsed:.2f} с): {format_log_tail(err_s or out_s)}",
            )
            return None

    def _ensure_inspect_state_unlocked(self, req_id: int) -> None:
        """Гарантовано розблоковує кнопку перевірки у finally: після завершення або помилки."""
        if req_id != self._inspect_req_id:
            return
        was_inspecting = self.is_inspecting
        if self.is_inspecting:
            self.is_inspecting = False
            self._currently_inspecting_url = None
        if hasattr(self, "inspect_btn") and self.inspect_btn.winfo_exists():
            self.inspect_btn.configure(text="🔍 Перевірити", state="normal")
        if was_inspecting:
            self._debug_log(
                "INSPECT",
                f"req#{req_id} кнопку «Перевірити» гарантовано розблоковано (finally)",
            )

    def _ask_confirm(
        self,
        title: str,
        message: str,
        *,
        confirm_text: str = "Підтвердити",
        cancel_text: str = "Скасувати",
        danger: bool = True,
        icon_emoji: str = "⚠",
    ) -> bool:
        """Показує темне модальне вікно підтвердження CustomTkinter та повертає True/False."""
        dlg = CTkConfirmDialog(
            self,
            title=title,
            message=message,
            confirm_text=confirm_text,
            cancel_text=cancel_text,
            danger=danger,
            icon_emoji=icon_emoji,
        )
        self.wait_window(dlg)
        return bool(dlg.result)

    def _confirm_and_restart_app(self) -> None:
        if not self._ask_confirm(
            title="Перезапуск YoinkDL",
            message="Ви точно хочете скинути поточну сесію та перезапустити YoinkDL?",
            confirm_text="Так, перезапустити",
            cancel_text="Скасувати",
            danger=True,
            icon_emoji="🔄",
        ):
            return
        self.restart_app(save_current_config=True)

    def restart_app(self, save_current_config: bool = True) -> None:
        """
        Повноцінний чистий перезапуск YoinkDL: вбиває всі дочірні процеси,
        прибирає тимчасові файли, запускає новий процес і завершує поточний (os._exit(0)).
        """
        self._inspect_req_id += 1
        self._filmstrip_gen_id += 1
        self._thumb_req_id += 1
        self.cancel_requested = True

        if save_current_config:
            try:
                cur_state = self.state()
                self._window_maximized = cur_state == "zoomed"
                if cur_state == "normal":
                    self._capture_normal_geometry()
            except Exception:
                pass
            self._save_config()

        self._stop_ffplay_preview()
        if self._ipc_server is not None:
            self._ipc_server.stop()
            self._ipc_server = None
        if self._tray_controller is not None:
            self._tray_controller.stop()
            self._tray_controller = None
        with self._proc_lock:
            procs = list(self.active_processes | self.preview_processes)
            self.active_processes.clear()
            self.preview_processes.clear()
        for p in procs:
            kill_process_tree(p, non_blocking=False)

        self._cleanup_session_junk()

        try:
            app_dir = str(get_app_dir())
            if getattr(sys, "frozen", False):
                cmd = [sys.executable, "--ignore-pid", str(os.getpid())]
            else:
                base_args = [a for a in sys.argv if a not in ("--minimized-tray",)]
                cmd = [sys.executable] + base_args + ["--ignore-pid", str(os.getpid())]
            subprocess.Popen(cmd, cwd=app_dir)
        except Exception:
            pass
        os._exit(0)

    def _reset_settings_to_defaults_and_restart(self) -> None:
        confirm = self._ask_confirm(
            title="Скидання налаштувань",
            message="Ви точно хочете скинути всі налаштування до стандартних і перезапустити YoinkDL?",
            confirm_text="Так, скинути",
            cancel_text="Скасувати",
            danger=True,
            icon_emoji="⚠",
        )
        if not confirm:
            return
        cfg_path = get_config_path()
        try:
            if cfg_path.is_file():
                cfg_path.unlink(missing_ok=True)
        except Exception:
            pass
        self.restart_app(save_current_config=False)

    def _is_state_already_clean(self, clear_url: bool) -> bool:
        """Повертає True, якщо стан прев'ю/обрізки вже чистий і повторний RESET не потрібен."""
        if clear_url and self.url_entry.get().strip():
            return False
        if (
            self.is_inspecting
            or self._currently_inspecting_url is not None
            or self._last_inspected_url is not None
            or self.last_preview_info is not None
            or self.cached_video_stream_url is not None
            or self.cached_audio_stream_url is not None
            or self.preview_duration > 0
            or self._preview_thumb_img is not None
            or self._active_frame_ctk_img is not None
            or self.clip_var.get()
            or self.mute_var.get()
            or self.last_downloaded_file is not None
            or self.ffplay_process is not None
            or self.ffplay_pipe_process is not None
            or self._is_preparing_ffplay
            or self.preview_card.winfo_manager() != ""
            or self.clip_frame.winfo_manager() != ""
        ):
            return False
        with self._proc_lock:
            if self.preview_processes:
                return False
        return True

    def _full_reset(self, clear_url: bool = True) -> None:
        """
        Повністю скидає стан програми без перезапуску: миттєво вбиває всі процеси прев'ю,
        інвалідує фонові запити, чистить кеші, картинки, таймлайн, перемикачі кліпу/mute та кнопки.
        """
        if self._is_state_already_clean(clear_url=clear_url):
            if clear_url:
                self.url_entry.focus_set()
            return

        # Скасовуємо всі активні фонові запити прев'ю, розкадровки та кадрів
        self._inspect_req_id += 1
        self._filmstrip_gen_id += 1
        self._thumb_req_id += 1
        if self._thumb_debounce_after is not None:
            try:
                self.after_cancel(self._thumb_debounce_after)
            except Exception:
                pass
            self._thumb_debounce_after = None

        self._kill_all_preview_processes()
        self._debug_log(
            "RESET",
            f"Скидання стану (clear_url={clear_url}, req_id={self._inspect_req_id}, filmstrip_id={self._filmstrip_gen_id})",
        )

        self.is_inspecting = False
        self._currently_inspecting_url = None
        self._last_inspected_url = None
        self.inspect_btn.configure(text="🔍 Перевірити", state="normal")

        # Очищення URL та кешів метаданих/потоків
        if clear_url:
            self.url_entry.delete(0, "end")

        self.last_preview_info = None
        self.cached_stream_webpage_url = None
        self.cached_video_stream_url = None
        self.cached_audio_stream_url = None
        self.cached_video_has_audio = False
        self.cached_http_headers = {}
        self.preview_duration = 0.0
        self._cleanup_preview_cache_files()

        # Очищення старих об'єктів CTkImage / PhotoImage та Canvas-таймлайну
        # ВАЖЛИВО: спочатку відв'язуємо image від tk.Label, і лише потім обнуляємо посилання,
        # інакше GC видаляє pyimageN до configure() і викликає TclError: image doesn't exist!
        self._clear_ctk_label_image(self.preview_thumb_label, "🎬")
        self._clear_ctk_label_image(self.active_frame_label, "🎬 Прев'ю кадру")
        self._preview_thumb_img = None
        self._active_frame_ctk_img = None
        self.preview_title_label.configure(text="", text_color=COLORS["text"])
        self.preview_meta_label.configure(text="", text_color=COLORS["text_muted"])
        self.save_thumb_btn.grid_remove()
        self.active_frame_caption.configure(text="Активний кадр (00:00:00)")
        self.timeline_canvas.clear()

        # Ховаємо картку прев'ю та знімаємо галочки «Завантажити фрагмент» і «Без звуку»
        self.preview_card.pack_forget()
        self._syncing_clip = True
        self.clip_var.set(False)
        self.clip_frame.pack_forget()
        self.mute_var.set(False)
        self.clip_start_var.set("00:00:00")
        self.clip_end_var.set("00:00:00")
        self._syncing_clip = False
        self._sync_dynamic_panels_host()
        self._update_clip_info_bar()

        # Скидаємо прогрес-бар, статус і деактивуємо кнопки файлу
        if not self.is_downloading:
            self._set_indeterminate(False)
            self.progress_bar.set(0)
            self.stats_label.configure(text="0%")
            self._set_status("Готово до роботи", COLORS["text_muted"])
            if self._log_has_unread_error:
                self._log_has_unread_error = False
                self._update_log_toggle_button_style()
            self._cleanup_session_junk()

        self.last_downloaded_file = None
        self._disable_post_download_file_buttons()
        self.update_idletasks()
        self._refresh_scroll_region()
        if clear_url:
            self.url_entry.focus_set()

    # ------------------------------------------------------------------
    # Глобальний фікс гарячих клавіш (Ctrl+V, Ctrl+C, Ctrl+X, Ctrl+A)
    # ------------------------------------------------------------------
    def _setup_keyboard_shortcuts(self) -> None:
        entry_widgets = [
            self.url_entry,
            self.dir_entry,
            self.clip_start_entry,
            self.clip_end_entry,
            self.cmd_entry,
        ]
        for ctk_entry in entry_widgets:
            inner_entry = getattr(ctk_entry, "_entry", None)
            if inner_entry is not None:
                inner_entry.bind(
                    "<Control-KeyPress>", self._on_ctrl_keypress, add=False
                )

        inner_text = getattr(self.log_box, "_textbox", None)
        if inner_text is not None:
            inner_text.bind(
                "<Control-KeyPress>", self._on_ctrl_keypress, add=False
            )

        url_inner = getattr(self.url_entry, "_entry", None)
        if url_inner is not None:
            url_inner.bind(
                "<<Paste>>",
                lambda _e: self.after(30, self._on_url_pasted),
                add="+",
            )

    def _on_ctrl_keypress(self, event: Any) -> str | None:
        keycode = getattr(event, "keycode", 0)
        widget = event.widget

        if keycode == 86:  # Ctrl + V
            try:
                widget.event_generate("<<Paste>>")
            except Exception:
                pass
            return "break"

        if keycode == 67:  # Ctrl + C
            try:
                widget.event_generate("<<Copy>>")
            except Exception:
                pass
            return "break"

        if keycode == 88:  # Ctrl + X
            try:
                widget.event_generate("<<Cut>>")
            except Exception:
                pass
            return "break"

        if keycode == 65:  # Ctrl + A
            try:
                if isinstance(widget, tk.Entry):
                    widget.select_range(0, "end")
                    widget.icursor("end")
                elif isinstance(widget, tk.Text):
                    widget.tag_add("sel", "1.0", "end")
            except Exception:
                pass
            return "break"

        return None

    def _on_url_pasted(self) -> None:
        raw = self.url_entry.get().strip()
        if not raw:
            return
        local_media = normalize_local_media_path(raw)
        if local_media is not None:
            if raw != local_media:
                self.url_entry.delete(0, "end")
                self.url_entry.insert(0, local_media)
            self._auto_inspect_if_needed(local_media)
            return
        self._check_url_for_timestamp()
        if raw.startswith(("http://", "https://")):
            self._auto_inspect_if_needed(raw)

    def _auto_inspect_if_needed(self, url: str) -> None:
        clean_url = url.strip()
        local_media = normalize_local_media_path(clean_url)
        if local_media is not None:
            clean_url = local_media
        elif not clean_url.startswith(("http://", "https://")):
            return
        if self.is_inspecting and self._currently_inspecting_url == clean_url:
            return
        if (
            self._last_inspected_url == clean_url
            and self.last_preview_info is not None
        ):
            return
        self._start_inspect_url(force=False)

    def _choose_local_media_file(self) -> None:
        if self.is_downloading or self.is_updating or self.is_bootstrapping_ytdlp:
            return
        cur_dir = self.output_dir_var.get().strip()
        init_dir = cur_dir if os.path.isdir(cur_dir) else get_default_downloads_dir()
        chosen = filedialog.askopenfilename(
            title="Оберіть локальний відео- або аудіофайл",
            initialdir=init_dir,
            filetypes=[
                (
                    "Відео та аудіо",
                    "*.mp4 *.mkv *.mov *.webm *.avi *.ts *.mp3 *.m4a *.wav *.flac *.ogg *.opus",
                ),
                ("Відеофайли", "*.mp4 *.mkv *.mov *.webm *.avi *.ts"),
                ("Аудіофайли", "*.mp3 *.m4a *.wav *.flac *.ogg *.opus"),
                ("Усі файли", "*.*"),
            ],
        )
        if not chosen:
            return
        norm = normalize_local_media_path(chosen)
        if norm is None:
            self._set_status(
                "Непідтримуваний формат файлу. Оберіть відео (.mp4/.mkv/.mov/.webm/.avi/.ts) або аудіо (.mp3/.m4a/.wav/.flac/.ogg/.opus).",
                COLORS["warning"],
            )
            return
        self.url_entry.delete(0, "end")
        self.url_entry.insert(0, norm)
        self._start_inspect_url(force=True)

    def _setup_optional_drag_and_drop(self) -> None:
        try:
            import tkinterdnd2  # type: ignore[import-not-found]

            tkinterdnd2.TkinterDnD._require(self)
            for widget in (self, self.url_entry):
                widget.drop_target_register(
                    tkinterdnd2.DND_TEXT, tkinterdnd2.DND_FILES
                )  # type: ignore[attr-defined]
                widget.dnd_bind("<<Drop>>", self._on_dnd_drop)  # type: ignore[attr-defined]
        except Exception:
            pass

    def _on_dnd_drop(self, event: Any) -> None:
        raw_data = str(getattr(event, "data", "") or "").strip()
        if not raw_data:
            return
        local_media = normalize_local_media_path(raw_data)
        if local_media is not None:
            self.url_entry.delete(0, "end")
            self.url_entry.insert(0, local_media)
            self._on_url_pasted()
            return
        first_line = raw_data.strip("{}").splitlines()[0].strip()
        if first_line.startswith(("http://", "https://")):
            self.url_entry.delete(0, "end")
            self.url_entry.insert(0, first_line)
            self._on_url_pasted()

    # ------------------------------------------------------------------
    # Портативні налаштування (config.json) та Історія (history.json)
    # ------------------------------------------------------------------
    def _load_config(self) -> None:
        cfg_path = get_config_path()
        if not cfg_path.is_file():
            return
        try:
            data = json.loads(cfg_path.read_text(encoding="utf-8"))
            if not isinstance(data, dict):
                return

            saved_dir = data.get("output_dir")
            if isinstance(saved_dir, str) and saved_dir.strip():
                self.output_dir_var.set(saved_dir.strip())

            saved_mode = data.get("mode")
            if saved_mode in (MODE_AUDIO_MP3, MODE_AUDIO_M4A):
                if saved_mode == MODE_AUDIO_M4A:
                    self.audio_quality_var.set(AUDIO_Q_M4A)
                else:
                    self.audio_quality_var.set(AUDIO_Q_MP3_320)
                saved_mode = MODE_AUDIO
            if saved_mode in ALL_MODES:
                self.mode_switch.set(saved_mode)

            saved_audio_q = data.get("audio_quality")
            if saved_audio_q in AUDIO_QUALITY_OPTIONS:
                self.audio_quality_var.set(saved_audio_q)

            saved_quality = data.get("quality")
            if saved_quality == "Найкраща":
                saved_quality = QUALITY_BEST
            if saved_quality in QUALITY_OPTIONS:
                self._set_quality_synchronized(saved_quality)

            if isinstance(data.get("overwrite"), bool):
                self.overwrite_var.set(data["overwrite"])

            if isinstance(data.get("playlist"), bool):
                self.playlist_var.set(data["playlist"])

            if isinstance(data.get("mute_audio"), bool):
                self.mute_var.set(data["mute_audio"])

            saved_clip_out = data.get("clip_output_mode")
            if saved_clip_out in CLIP_OUT_OPTIONS:
                self.clip_output_var.set(saved_clip_out)
                self.clip_mode_switch.set(saved_clip_out)

            saved_cookies = data.get("cookies_browser")
            if saved_cookies in COOKIES_OPTIONS:
                self.cookies_var.set(saved_cookies)

            saved_cookies_file = data.get("cookies_file")
            if isinstance(saved_cookies_file, str) and saved_cookies_file.strip():
                cf_clean = saved_cookies_file.strip()
                if os.path.isfile(cf_clean):
                    self.cookies_file_var.set(cf_clean)
                    self.cookies_var.set(COOKIES_NONE)
                else:
                    self._debug_log(
                        "CONFIG",
                        f"Збережений файл cookies не знайдено на диску (скинуто): {cf_clean}",
                    )
                    self.cookies_file_var.set("")
                self._update_cookies_file_label()

            saved_tmpl = data.get("filename_template")
            if saved_tmpl in TEMPLATE_OPTIONS:
                self.template_var.set(saved_tmpl)

            saved_speed = data.get("speed_limit")
            if saved_speed in SPEED_OPTIONS:
                self.speed_limit_var.set(saved_speed)

            saved_par = str(data.get("parallel_downloads", "1"))
            if saved_par in PARALLEL_OPTIONS:
                self.parallel_var.set(saved_par)

            for key, var in (
                ("sound_finish", self.sound_finish_var),
                ("auto_copy_clipboard", self.auto_copy_var),
                ("clean_filenames", self.clean_names_var),
                ("sponsorblock", self.sponsorblock_var),
                ("gpu_accel", self.gpu_accel_var),
                ("fast_cut", self.fast_cut_var),
                ("close_to_tray", self.close_to_tray_var),
            ):
                if isinstance(data.get(key), bool):
                    var.set(data[key])

            if isinstance(data.get("extra_extension_id"), str):
                self.extra_ext_id_var.set(data["extra_extension_id"].strip().lower())

            if isinstance(data.get("log_collapsed"), bool):
                self._log_collapsed = data["log_collapsed"]
                self._apply_log_panel_state()

            # Відновлення розміру, позиції та стану maximized
            scaling = max(0.5, float(self._get_window_scaling()))
            max_logical_w = max(890, int(self.winfo_screenwidth() / scaling))
            max_logical_h = max(720, int(self.winfo_screenheight() / scaling))

            saved_w = data.get("window_width")
            saved_h = data.get("window_height")
            saved_x = data.get("window_x")
            saved_y = data.get("window_y")
            saved_max = bool(data.get("window_maximized", False))

            w = (
                max(780, min(int(saved_w), max_logical_w))
                if isinstance(saved_w, (int, float))
                else 890
            )
            h = (
                max(620, min(int(saved_h), max_logical_h))
                if isinstance(saved_h, (int, float))
                else 790
            )
            x: int | None = None
            y: int | None = None
            if isinstance(saved_x, (int, float)) and isinstance(saved_y, (int, float)):
                ix, iy = int(saved_x), int(saved_y)
                if -50 <= ix <= max_logical_w - 140 and 0 <= iy <= max_logical_h - 100:
                    x, y = ix, iy

            self._normal_geometry = (w, h, x, y)
            if x is not None and y is not None:
                self.geometry(f"{w}x{h}+{x}+{y}")
            else:
                self.geometry(f"{w}x{h}")

            self._window_maximized = saved_max
            if not self._hidden_in_tray:
                if saved_max:
                    self.after(60, self._restore_maximized_state)
                else:
                    self.after(80, lambda: self._refresh_responsive_layout(force_timeline=True))
            else:
                self._was_zoomed_before_tray = saved_max
        except Exception as exc:
            self._debug_log("CONFIG_ERR", f"Пошкоджений config.json, використано стандартні налаштування: {exc}")
        finally:
            try:
                self._on_mode_changed(self.mode_switch.get())
            except Exception:
                pass

    def _save_config(self) -> None:
        cfg_path = get_config_path()
        w, h, x, y = self._normal_geometry
        try:
            if self._hidden_in_tray:
                is_max = self._was_zoomed_before_tray or self._window_maximized
            else:
                is_max = self.state() == "zoomed"
        except Exception:
            is_max = self._window_maximized

        data: dict[str, Any] = {
            "output_dir": self.output_dir_var.get().strip(),
            "mode": self.mode_switch.get(),
            "quality": self.quality_var.get(),
            "audio_quality": self.audio_quality_var.get(),
            "mute_audio": bool(self.mute_var.get()),
            "overwrite": bool(self.overwrite_var.get()),
            "playlist": bool(self.playlist_var.get()),
            "clip_output_mode": self.clip_output_var.get(),
            "cookies_browser": self.cookies_var.get(),
            "cookies_file": self.cookies_file_var.get().strip(),
            "filename_template": self.template_var.get(),
            "speed_limit": self.speed_limit_var.get(),
            "parallel_downloads": self.parallel_var.get(),
            "sound_finish": bool(self.sound_finish_var.get()),
            "auto_copy_clipboard": bool(self.auto_copy_var.get()),
            "clean_filenames": bool(self.clean_names_var.get()),
            "sponsorblock": bool(self.sponsorblock_var.get()),
            "gpu_accel": bool(self.gpu_accel_var.get()),
            "fast_cut": bool(self.fast_cut_var.get()),
            "close_to_tray": bool(self.close_to_tray_var.get()),
            "extra_extension_id": self.extra_ext_id_var.get().strip().lower(),
            "log_collapsed": bool(self._log_collapsed),
            "window_width": int(w),
            "window_height": int(h),
            "window_maximized": bool(is_max),
        }
        if x is not None and y is not None:
            data["window_x"] = int(x)
            data["window_y"] = int(y)
        try:
            cfg_path.write_text(
                json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8"
            )
        except Exception:
            pass

    def _bind_auto_save_traces(self) -> None:
        for var in (
            self.output_dir_var,
            self.playlist_var,
            self.overwrite_var,
            self.mute_var,
            self.quality_var,
            self.audio_quality_var,
            self.clip_output_var,
            self.cookies_var,
            self.cookies_file_var,
            self.template_var,
            self.speed_limit_var,
            self.parallel_var,
            self.sound_finish_var,
            self.auto_copy_var,
            self.clean_names_var,
            self.sponsorblock_var,
            self.gpu_accel_var,
            self.fast_cut_var,
            self.close_to_tray_var,
            self.extra_ext_id_var,
        ):
            var.trace_add("write", lambda *_: self._save_config())

    def _load_history(self) -> None:
        hist_path = get_history_path()
        if not hist_path.is_file():
            self.history_items = []
            return
        try:
            raw = json.loads(hist_path.read_text(encoding="utf-8"))
            if isinstance(raw, list):
                self.history_items = [
                    item for item in raw if isinstance(item, dict)
                ][:MAX_HISTORY_ITEMS]
            else:
                self.history_items = []
        except Exception as exc:
            self._debug_log("HISTORY_ERR", f"Пошкоджений history.json, список скинуто: {exc}")
            self.history_items = []

    def _save_history(self) -> None:
        hist_path = get_history_path()
        try:
            hist_path.write_text(
                json.dumps(
                    self.history_items[:MAX_HISTORY_ITEMS],
                    ensure_ascii=False,
                    indent=2,
                ),
                encoding="utf-8",
            )
        except Exception:
            pass

    def _add_to_history(
        self, title: str, url: str, fmt_label: str, filepath: str | None = None
    ) -> None:
        entry = {
            "title": title or url,
            "url": url,
            "format": fmt_label,
            "date": datetime.now().strftime("%Y-%m-%d %H:%M"),
            "filepath": filepath or "",
        }
        self.history_items = [
            it
            for it in self.history_items
            if not (it.get("url") == url and it.get("format") == fmt_label)
        ]
        self.history_items.insert(0, entry)
        self.history_items = self.history_items[:MAX_HISTORY_ITEMS]
        self._save_history()

    # ------------------------------------------------------------------
    # Значки довідки (?) та побудова інтерфейсу (строго послідовний pack)
    # ------------------------------------------------------------------
    def _create_help_badge(self, parent: Any, tooltip_text: str) -> ctk.CTkLabel:
        """Створює компактний круглий значок довідки ? (~18x18 px) зі спливаючою підказкою."""
        badge = ctk.CTkLabel(
            parent,
            text="?",
            width=18,
            height=18,
            corner_radius=9,
            fg_color=COLORS["secondary"],
            text_color=COLORS["text_muted"],
            font=ctk.CTkFont(family="Segoe UI", size=11, weight="bold"),
            cursor="hand2",
        )
        badge.bind(
            "<Enter>",
            lambda _e, b=badge: b.configure(
                fg_color=COLORS["accent"], text_color=COLORS["text"]
            ),
            add="+",
        )
        badge.bind(
            "<Leave>",
            lambda _e, b=badge: b.configure(
                fg_color=COLORS["secondary"], text_color=COLORS["text_muted"]
            ),
            add="+",
        )
        self._tooltips.append(
            CTkToolTip(badge, tooltip_text, delay_ms=260, show_on_click=True)
        )
        return badge

    def _build_ui(self) -> None:
        self.bind("<Configure>", self._on_window_configure)

        # 1. Верхня фіксована панель (логотип + «🧹 Скинути» + «🕒 Історія» + FFmpeg + Оновити yt-dlp)
        self.header = ctk.CTkFrame(self, fg_color="transparent")
        self.header.pack(side="top", fill="x", padx=24, pady=(12, 6))
        self.header.grid_columnconfigure(0, weight=1)

        title_box = ctk.CTkFrame(self.header, fg_color="transparent")
        title_box.grid(row=0, column=0, sticky="w")

        title_col = 0
        Image, _ = _get_pil()
        if Image is not None:
            for logo_name in ("icon.png", "icon.ico"):
                logo_path = resource_path(logo_name)
                if logo_path.is_file():
                    try:
                        logo_img = Image.open(logo_path).convert("RGBA")
                        self._header_logo = ctk.CTkImage(
                            light_image=logo_img,
                            dark_image=logo_img,
                            size=(42, 42),
                        )
                        ctk.CTkLabel(
                            title_box,
                            text="",
                            image=self._header_logo,
                        ).grid(row=0, column=0, rowspan=2, sticky="w", padx=(0, 12))
                        title_col = 1
                        break
                    except Exception:
                        pass

        ctk.CTkLabel(
            title_box,
            text=APP_NAME,
            font=ctk.CTkFont(family="Segoe UI", size=24, weight="bold"),
            text_color=COLORS["text"],
        ).grid(row=0, column=title_col, sticky="w")

        ver_row = ctk.CTkFrame(title_box, fg_color="transparent")
        ver_row.grid(row=1, column=title_col, sticky="w", pady=(0, 2))

        ctk.CTkLabel(
            ver_row,
            text=f"ver. {APP_VERSION}",
            font=ctk.CTkFont(family="Segoe UI", size=12, weight="bold"),
            text_color=COLORS["text_muted"],
        ).pack(side="left", padx=(0, 6))

        self.about_info_btn = ctk.CTkLabel(
            ver_row,
            text="i",
            width=18,
            height=18,
            corner_radius=9,
            fg_color=COLORS["secondary"],
            text_color=COLORS["text_muted"],
            font=ctk.CTkFont(family="Segoe UI", size=11, weight="bold"),
            cursor="hand2",
        )
        self.about_info_btn.pack(side="left")
        self.about_info_btn.bind(
            "<Enter>",
            lambda _e: self.about_info_btn.configure(
                fg_color=COLORS["accent"], text_color=COLORS["text"]
            ),
            add="+",
        )
        self.about_info_btn.bind(
            "<Leave>",
            lambda _e: self.about_info_btn.configure(
                fg_color=COLORS["secondary"], text_color=COLORS["text_muted"]
            ),
            add="+",
        )
        self.about_info_btn.bind(
            "<Button-1>",
            lambda _e: self._open_about_dialog(),
            add="+",
        )
        self._tooltips.append(
            CTkToolTip(
                self.about_info_btn,
                "Про програму",
                delay_ms=260,
                show_on_click=False,
            )
        )

        self.header_update_btn = ctk.CTkButton(
            ver_row,
            text="⬆ Оновлення",
            height=20,
            width=66,
            corner_radius=10,
            fg_color=COLORS["success_bg"],
            hover_color="#1A3D2A",
            border_width=1,
            border_color=COLORS["success"],
            text_color=COLORS["success"],
            font=ctk.CTkFont(family="Segoe UI", size=11, weight="bold"),
            command=self._open_update_dialog,
        )
        self._tooltips.append(
            CTkToolTip(
                self.header_update_btn,
                "Доступна нова версія на GitHub — натисніть для оновлення",
                delay_ms=240,
                show_on_click=False,
            )
        )

        header_actions = ctk.CTkFrame(self.header, fg_color="transparent")
        header_actions.grid(row=0, column=1, sticky="e")

        self.plugin_btn = ctk.CTkButton(
            header_actions,
            text="🧩 Плагін",
            font=ctk.CTkFont(family="Segoe UI", size=12, weight="bold"),
            fg_color=COLORS["secondary"],
            hover_color=COLORS["accent"],
            text_color=COLORS["text"],
            height=34,
            width=92,
            corner_radius=8,
            command=self._open_plugin_setup_dialog,
        )
        self.plugin_btn.grid(row=0, column=0, padx=(0, 6))
        self._tooltips.append(
            CTkToolTip(
                self.plugin_btn,
                "Підключення та покрокова інструкція браузерного плагіна YoinkDL для Chrome та Opera / Opera GX.",
            )
        )

        self.to_tray_btn = ctk.CTkButton(
            header_actions,
            text="▾ В трей",
            font=ctk.CTkFont(family="Segoe UI", size=12, weight="bold"),
            fg_color=COLORS["secondary"],
            hover_color=COLORS["secondary_hover"],
            text_color=COLORS["text"],
            height=34,
            width=84,
            corner_radius=8,
            command=self.hide_to_tray,
        )
        self.to_tray_btn.grid(row=0, column=1, padx=(0, 6))
        self._tooltips.append(
            CTkToolTip(
                self.to_tray_btn,
                "Згортає вікно YoinkDL у системний трей Windows (область сповіщень біля годинника).",
            )
        )

        self.reset_btn = ctk.CTkButton(
            header_actions,
            text="🧹 Скинути",
            font=ctk.CTkFont(family="Segoe UI", size=12, weight="bold"),
            fg_color=COLORS["secondary"],
            hover_color=COLORS["secondary_hover"],
            text_color=COLORS["text"],
            height=34,
            width=94,
            corner_radius=8,
            command=self._confirm_and_restart_app,
        )
        self.reset_btn.grid(row=0, column=2, padx=(0, 6))
        self._tooltips.append(
            CTkToolTip(
                self.reset_btn,
                "Повністю перезапускає YoinkDL у чистий початковий стан (зупиняє всі процеси та очищає журнал).",
            )
        )

        self.history_btn = ctk.CTkButton(
            header_actions,
            text="🕒 Історія",
            font=ctk.CTkFont(family="Segoe UI", size=12, weight="bold"),
            fg_color=COLORS["secondary"],
            hover_color=COLORS["secondary_hover"],
            text_color=COLORS["text"],
            height=34,
            width=90,
            corner_radius=8,
            command=self._open_history_window,
        )
        self.history_btn.grid(row=0, column=3, padx=(0, 6))

        self.ffmpeg_badge = ctk.CTkLabel(
            header_actions,
            text="FFmpeg ...",
            font=ctk.CTkFont(family="Segoe UI", size=12, weight="bold"),
            corner_radius=8,
            padx=9,
            pady=5,
            fg_color=COLORS["secondary"],
            text_color=COLORS["text_muted"],
        )
        self.ffmpeg_badge.grid(row=0, column=4, padx=(0, 6))

        self.update_btn = ctk.CTkButton(
            header_actions,
            text="↻ Оновити yt-dlp",
            font=ctk.CTkFont(family="Segoe UI", size=12, weight="bold"),
            fg_color=COLORS["secondary"],
            hover_color=COLORS["secondary_hover"],
            text_color=COLORS["text"],
            height=34,
            corner_radius=8,
            command=self._start_update_ytdlp,
        )
        self.update_btn.grid(row=0, column=5)

        # 2. Банер попередження про відсутній FFmpeg (показується під header лише за потреби)
        self.ffmpeg_banner = ctk.CTkFrame(
            self,
            fg_color=COLORS["warning_bg"],
            border_color=COLORS["warning_border"],
            border_width=1,
            corner_radius=12,
        )
        self.ffmpeg_banner.grid_columnconfigure(0, weight=1)

        ctk.CTkLabel(
            self.ffmpeg_banner,
            text="⚠ FFmpeg не знайдено в системі",
            font=ctk.CTkFont(family="Segoe UI", size=13, weight="bold"),
            text_color=COLORS["warning"],
            anchor="w",
        ).grid(row=0, column=0, columnspan=2, sticky="w", padx=14, pady=(10, 2))

        ctk.CTkLabel(
            self.ffmpeg_banner,
            text=(
                "FFmpeg потрібен для об'єднання відео й аудіо в MP4, конвертації в MP3 (320 kbps),\n"
                "створення GIF-кліпів та вшивання обкладинок і метаданих. Встановіть через PowerShell:"
            ),
            font=ctk.CTkFont(family="Segoe UI", size=12),
            text_color=COLORS["text"],
            justify="left",
            anchor="w",
        ).grid(row=1, column=0, columnspan=2, sticky="w", padx=14, pady=(0, 8))

        cmd_row = ctk.CTkFrame(self.ffmpeg_banner, fg_color="transparent")
        cmd_row.grid(row=2, column=0, columnspan=2, sticky="ew", padx=14, pady=(0, 12))
        cmd_row.grid_columnconfigure(0, weight=1)

        self.cmd_entry = ctk.CTkEntry(
            cmd_row,
            font=ctk.CTkFont(family="Consolas", size=12),
            fg_color=COLORS["input_bg"],
            border_color=COLORS["warning_border"],
            text_color=COLORS["warning"],
            height=32,
        )
        self.cmd_entry.insert(0, WINGET_FFMPEG_CMD)
        self.cmd_entry.configure(state="readonly")
        self.cmd_entry.grid(row=0, column=0, sticky="ew", padx=(0, 8))

        self.copy_cmd_btn = ctk.CTkButton(
            cmd_row,
            text="Копіювати",
            width=96,
            height=32,
            corner_radius=8,
            fg_color=COLORS["secondary"],
            hover_color=COLORS["secondary_hover"],
            font=ctk.CTkFont(family="Segoe UI", size=12, weight="bold"),
            command=self._copy_ffmpeg_cmd,
        )
        self.copy_cmd_btn.grid(row=0, column=1, padx=(0, 6))

        ctk.CTkButton(
            cmd_row,
            text="Перевірити",
            width=96,
            height=32,
            corner_radius=8,
            fg_color=COLORS["secondary"],
            hover_color=COLORS["secondary_hover"],
            font=ctk.CTkFont(family="Segoe UI", size=12, weight="bold"),
            command=self._recheck_ffmpeg,
        ).grid(row=0, column=2)

        # 3. Єдиний прокручуваний контейнер (fill="both", expand=True) з центрованою робочою колонкою
        self.main_scroll = ctk.CTkScrollableFrame(
            self,
            fg_color="transparent",
            corner_radius=0,
            scrollbar_button_color=COLORS["secondary"],
            scrollbar_button_hover_color=COLORS["secondary_hover"],
        )
        self.main_scroll.pack(side="top", fill="both", expand=True, padx=(0, 4), pady=(0, 10))

        self.content_column = ctk.CTkFrame(self.main_scroll, fg_color="transparent")
        self.content_column.pack(side="top", fill="x", padx=(24, 14), pady=0)

        # 3a. Картка введення URL
        url_card = ctk.CTkFrame(
            self.content_column,
            fg_color=COLORS["card"],
            border_color=COLORS["card_border"],
            border_width=1,
            corner_radius=12,
        )
        url_card.pack(side="top", fill="x", padx=0, pady=(2, 8))

        ctk.CTkLabel(
            url_card,
            text="Посилання або локальний медіафайл з ПК",
            font=ctk.CTkFont(family="Segoe UI", size=13, weight="bold"),
            text_color=COLORS["text"],
            anchor="w",
        ).pack(side="top", fill="x", padx=16, pady=(10, 4))

        url_row = ctk.CTkFrame(url_card, fg_color="transparent")
        url_row.pack(side="top", fill="x", padx=16, pady=(0, 10))
        url_row.grid_columnconfigure(0, weight=1)

        self.url_entry = ctk.CTkEntry(
            url_row,
            placeholder_text="https://... або оберіть / перетягніть медіафайл з ПК",
            font=ctk.CTkFont(family="Segoe UI", size=13),
            fg_color=COLORS["input_bg"],
            border_color=COLORS["card_border"],
            text_color=COLORS["text"],
            height=38,
            corner_radius=8,
        )
        self.url_entry.grid(row=0, column=0, sticky="ew", padx=(0, 6))
        self.url_entry.bind("<Return>", lambda _e: self._start_download())
        self.url_entry.bind("<KeyRelease>", lambda _e: self._check_url_for_timestamp())

        self.local_file_btn = ctk.CTkButton(
            url_row,
            text="📂 Файл",
            font=ctk.CTkFont(family="Segoe UI", size=12, weight="bold"),
            fg_color=COLORS["secondary"],
            hover_color=COLORS["secondary_hover"],
            height=38,
            width=92,
            corner_radius=8,
            command=self._choose_local_media_file,
        )
        self.local_file_btn.grid(row=0, column=1, padx=(0, 6))

        self.inspect_btn = ctk.CTkButton(
            url_row,
            text="🔍 Перевірити",
            font=ctk.CTkFont(family="Segoe UI", size=12, weight="bold"),
            fg_color=COLORS["secondary"],
            hover_color=COLORS["secondary_hover"],
            height=38,
            width=120,
            corner_radius=8,
            command=lambda: self._start_inspect_url(force=True),
        )
        self.inspect_btn.grid(row=0, column=2, padx=(0, 6))

        self.paste_btn = ctk.CTkButton(
            url_row,
            text="Вставити з буфера",
            font=ctk.CTkFont(family="Segoe UI", size=12, weight="bold"),
            fg_color=COLORS["secondary"],
            hover_color=COLORS["secondary_hover"],
            height=38,
            width=145,
            corner_radius=8,
            command=self._paste_from_clipboard,
        )
        self.paste_btn.grid(row=0, column=3, padx=(0, 6))

        self.clear_btn = ctk.CTkButton(
            url_row,
            text="✕",
            font=ctk.CTkFont(family="Segoe UI", size=14, weight="bold"),
            fg_color=COLORS["secondary"],
            hover_color=COLORS["secondary_hover"],
            height=38,
            width=38,
            corner_radius=8,
            command=lambda: self._full_reset(clear_url=True),
        )
        self.clear_btn.grid(row=0, column=4)

        # 3b. Компактна картка прев'ю (усередині url_card через pack)
        self.preview_card = ctk.CTkFrame(
            url_card,
            fg_color=COLORS["input_bg"],
            border_color=COLORS["card_border"],
            border_width=1,
            corner_radius=10,
        )
        self.preview_card.grid_columnconfigure(1, weight=1)

        self.preview_thumb_label = ctk.CTkLabel(
            self.preview_card,
            text="🎬",
            width=112,
            height=64,
            fg_color=COLORS["card"],
            corner_radius=6,
            font=ctk.CTkFont(family="Segoe UI", size=22),
        )
        self.preview_thumb_label.grid(
            row=0, column=0, rowspan=2, padx=(10, 12), pady=8, sticky="w"
        )

        self.preview_title_label = ctk.CTkLabel(
            self.preview_card,
            text="",
            font=ctk.CTkFont(family="Segoe UI", size=13, weight="bold"),
            text_color=COLORS["text"],
            anchor="w",
            justify="left",
        )
        self.preview_title_label.grid(
            row=0, column=1, sticky="ew", padx=(0, 10), pady=(8, 2)
        )

        self.preview_meta_label = ctk.CTkLabel(
            self.preview_card,
            text="",
            font=ctk.CTkFont(family="Segoe UI", size=12),
            text_color=COLORS["text_muted"],
            anchor="w",
            justify="left",
        )
        self.preview_meta_label.grid(
            row=1, column=1, sticky="ew", padx=(0, 10), pady=(0, 8)
        )

        preview_btns_col = ctk.CTkFrame(self.preview_card, fg_color="transparent")
        preview_btns_col.grid(row=0, column=2, rowspan=2, padx=(0, 8), pady=8, sticky="ne")

        self.preview_close_btn = ctk.CTkButton(
            preview_btns_col,
            text="✕",
            width=26,
            height=24,
            corner_radius=6,
            fg_color="transparent",
            hover_color=COLORS["secondary"],
            text_color=COLORS["text_muted"],
            font=ctk.CTkFont(size=12, weight="bold"),
            command=self._hide_preview_card,
        )
        self.preview_close_btn.grid(row=0, column=1, sticky="e", pady=(0, 6))

        self.save_thumb_btn = ctk.CTkButton(
            preview_btns_col,
            text="🖼 Обкладинка",
            font=ctk.CTkFont(family="Segoe UI", size=11, weight="bold"),
            fg_color=COLORS["secondary"],
            hover_color=COLORS["accent"],
            text_color=COLORS["text"],
            width=108,
            height=26,
            corner_radius=6,
            command=self._save_video_thumbnail_to_folder,
        )
        self.save_thumb_btn.grid(row=1, column=0, columnspan=2, sticky="e")
        self.save_thumb_btn.grid_remove()

        # 4. Картка налаштувань (строго послідовний pack — нічого не наїжджає!)
        opts_card = ctk.CTkFrame(
            self.content_column,
            fg_color=COLORS["card"],
            border_color=COLORS["card_border"],
            border_width=1,
            corner_radius=12,
        )
        opts_card.pack(side="top", fill="x", padx=0, pady=(0, 8))

        ctk.CTkLabel(
            opts_card,
            text="Формат завантаження",
            font=ctk.CTkFont(family="Segoe UI", size=13, weight="bold"),
            text_color=COLORS["text"],
            anchor="w",
        ).pack(side="top", fill="x", padx=16, pady=(10, 4))

        self.mode_switch = ctk.CTkSegmentedButton(
            opts_card,
            values=ALL_MODES,
            font=ctk.CTkFont(family="Segoe UI", size=12, weight="bold"),
            fg_color=COLORS["input_bg"],
            selected_color=COLORS["accent"],
            selected_hover_color=COLORS["accent_hover"],
            unselected_color=COLORS["input_bg"],
            unselected_hover_color=COLORS["secondary"],
            text_color=COLORS["text"],
            height=36,
            corner_radius=8,
            command=self._on_mode_changed,
        )
        self.mode_switch.set(MODE_VIDEO)
        self.mode_switch.pack(side="top", fill="x", padx=16, pady=(0, 8))

        # Рядок 1 під форматом: Якість + інфо + кнопка «Додатково ▾» справа
        top_opts_row = ctk.CTkFrame(opts_card, fg_color="transparent")
        top_opts_row.pack(side="top", fill="x", padx=16, pady=(0, 6))
        top_opts_row.grid_columnconfigure(2, weight=1)

        self.quality_label = ctk.CTkLabel(
            top_opts_row,
            text="Якість відео:",
            font=ctk.CTkFont(family="Segoe UI", size=12, weight="bold"),
            text_color=COLORS["text"],
        )
        self.quality_label.grid(row=0, column=0, sticky="w", padx=(0, 8))

        self.quality_menu = ctk.CTkOptionMenu(
            top_opts_row,
            values=QUALITY_OPTIONS,
            variable=self.quality_var,
            font=ctk.CTkFont(family="Segoe UI", size=12, weight="bold"),
            dropdown_font=ctk.CTkFont(family="Segoe UI", size=12),
            fg_color=COLORS["secondary"],
            button_color=COLORS["secondary_hover"],
            button_hover_color=COLORS["accent"],
            dropdown_fg_color=COLORS["card"],
            dropdown_hover_color=COLORS["secondary_hover"],
            text_color=COLORS["text"],
            width=115,
            height=28,
            corner_radius=8,
            command=self._on_main_quality_menu_changed,
        )
        self.quality_menu.grid(row=0, column=1, sticky="w", padx=(0, 14))

        self.mode_hint_label = ctk.CTkLabel(
            top_opts_row,
            text="✓ Метадані, обкладинка та Faststart для Telegram",
            font=ctk.CTkFont(family="Segoe UI", size=12),
            text_color=COLORS["text_muted"],
            anchor="w",
        )
        self.mode_hint_label.grid(row=0, column=2, sticky="ew")

        self.adv_toggle_btn = ctk.CTkButton(
            top_opts_row,
            text="Додатково ▾",
            font=ctk.CTkFont(family="Segoe UI", size=12, weight="bold"),
            fg_color=COLORS["secondary"],
            hover_color=COLORS["secondary_hover"],
            text_color=COLORS["text"],
            width=115,
            height=28,
            corner_radius=8,
            command=self._toggle_advanced_panel,
        )
        self.adv_toggle_btn.grid(row=0, column=3, sticky="e", padx=(10, 0))

        # Рядок 2 під форматом: чекбокси зі значками довідки (?)
        self.checks_row = ctk.CTkFrame(opts_card, fg_color="transparent")
        self.checks_row.pack(side="top", fill="x", padx=16, pady=(0, 8))
        self.checks_row.grid_columnconfigure(8, weight=1)

        self.overwrite_cb = ctk.CTkCheckBox(
            self.checks_row,
            text="Перезаписувати існуючі",
            variable=self.overwrite_var,
            font=ctk.CTkFont(family="Segoe UI", size=12),
            text_color=COLORS["text_muted"],
            fg_color=COLORS["accent"],
            hover_color=COLORS["accent_hover"],
            checkbox_width=18,
            checkbox_height=18,
            corner_radius=5,
        )
        self.overwrite_cb.grid(row=0, column=0, sticky="w", padx=(0, 4))
        self._create_help_badge(
            self.checks_row,
            "Якщо файл із такою назвою вже є в папці, він буде завантажений заново та замінить старий файл.",
        ).grid(row=0, column=1, sticky="w", padx=(0, 14))

        self.playlist_cb = ctk.CTkCheckBox(
            self.checks_row,
            text="Весь плейлист",
            variable=self.playlist_var,
            font=ctk.CTkFont(family="Segoe UI", size=12),
            text_color=COLORS["text_muted"],
            fg_color=COLORS["accent"],
            hover_color=COLORS["accent_hover"],
            checkbox_width=18,
            checkbox_height=18,
            corner_radius=5,
        )
        self.playlist_cb.grid(row=0, column=2, sticky="w", padx=(0, 4))
        self._create_help_badge(
            self.checks_row,
            "Завантажує всі відео зі списку відтворення за посиланням. Якщо вимкнено — скачає лише поточне відео.",
        ).grid(row=0, column=3, sticky="w", padx=(0, 14))

        self.clip_cb = ctk.CTkCheckBox(
            self.checks_row,
            text="Завантажити фрагмент",
            variable=self.clip_var,
            font=ctk.CTkFont(family="Segoe UI", size=12),
            text_color=COLORS["text_muted"],
            fg_color=COLORS["accent"],
            hover_color=COLORS["accent_hover"],
            checkbox_width=18,
            checkbox_height=18,
            corner_radius=5,
            command=self._toggle_clip_panel,
        )
        self.clip_cb.grid(row=0, column=4, sticky="w", padx=(0, 4))
        self._create_help_badge(
            self.checks_row,
            "Відкриває візуальний таймлайн для вирізання потрібного уривка відео чи аудіо (у MP4, GIF або зі стисненням ≤ 10 МБ).",
        ).grid(row=0, column=5, sticky="w", padx=(0, 14))

        self.mute_cb = ctk.CTkCheckBox(
            self.checks_row,
            text="🔇 Без звуку",
            variable=self.mute_var,
            font=ctk.CTkFont(family="Segoe UI", size=12),
            text_color=COLORS["text_muted"],
            fg_color=COLORS["accent"],
            hover_color=COLORS["accent_hover"],
            checkbox_width=18,
            checkbox_height=18,
            corner_radius=5,
            command=self._on_mute_toggled,
        )
        self.mute_cb.grid(row=0, column=6, sticky="w", padx=(0, 4))
        self.mute_help_badge = self._create_help_badge(
            self.checks_row,
            "Зберігає відео без звукової доріжки — зменшує розмір файлу (у Telegram таке відео відтворюється як GIF-анімація).",
        )
        self.mute_help_badge.grid(row=0, column=7, sticky="w")

        # Контейнер-якор для динамічних панелей кліпування та «Додатково ▾».
        # ВАЖЛИВО: не пакується, поки обидві панелі приховані, щоб не залишати порожньої «діри» 200 px!
        self.dynamic_panels_host = ctk.CTkFrame(
            opts_card, fg_color="transparent", height=1
        )

        # 4b. Блок кліпування у стилі таймлайну Telegram
        self.clip_frame = ctk.CTkFrame(
            self.dynamic_panels_host,
            fg_color=COLORS["input_bg"],
            border_color=COLORS["card_border"],
            border_width=1,
            corner_radius=10,
        )
        self.clip_frame.grid_columnconfigure(0, weight=1)

        tl_info_bar = ctk.CTkFrame(self.clip_frame, fg_color="transparent")
        tl_info_bar.grid(row=0, column=0, sticky="ew", padx=14, pady=(8, 2))
        tl_info_bar.grid_columnconfigure(0, weight=1)
        tl_info_bar.grid_columnconfigure(1, weight=0)
        tl_info_bar.grid_columnconfigure(2, weight=0)
        tl_info_bar.grid_columnconfigure(3, weight=1)

        self.tl_range_label = ctk.CTkLabel(
            tl_info_bar,
            text="✂ Фрагмент: 00:00:00 — 00:00:00",
            font=ctk.CTkFont(family="Segoe UI", size=11, weight="bold"),
            text_color=COLORS["text_muted"],
            anchor="w",
        )
        self.tl_range_label.grid(row=0, column=0, sticky="w")

        self.tl_duration_badge = ctk.CTkLabel(
            tl_info_bar,
            text="00:00.0",
            font=ctk.CTkFont(family="Consolas", size=13, weight="bold"),
            text_color=COLORS["text"],
            fg_color=COLORS["card"],
            corner_radius=6,
            padx=10,
            pady=2,
        )
        self.tl_duration_badge.grid(row=0, column=1, padx=(8, 6))

        self.cut_precision_btn = ctk.CTkButton(
            tl_info_bar,
            text="🎯 Точна (до кадру)",
            font=ctk.CTkFont(family="Segoe UI", size=11, weight="bold"),
            fg_color=COLORS["success_bg"],
            hover_color=COLORS["secondary_hover"],
            text_color=COLORS["success"],
            height=22,
            width=142,
            corner_radius=6,
            command=self._toggle_cut_precision_from_badge,
        )
        self.cut_precision_btn.grid(row=0, column=2, padx=(0, 8))
        self._tooltips.append(
            CTkToolTip(
                self.cut_precision_btn,
                "Натисніть для перемикання режиму обрізки MP4:\n"
                "• 🎯 Точна (до кадру) — перекодування межі з точністю до десятих секунди (збігається з прев'ю ffplay).\n"
                "• ⚡ Швидка (keyframe) — миттєве копіювання потоку (-c copy), але межі зсуваються до найближчого ключового кадру (похибка 1–4 с).",
            )
        )

        self.tl_size_label = ctk.CTkLabel(
            tl_info_bar,
            text="💾 розмір невідомий",
            font=ctk.CTkFont(family="Segoe UI", size=12, weight="bold"),
            text_color=COLORS["telegram"],
            anchor="e",
        )
        self.tl_size_label.grid(row=0, column=3, sticky="e")

        self.timeline_canvas = TelegramFilmstripTimeline(
            self.clip_frame,
            on_range_changed=self._on_timeline_range_dragged,
            on_handle_released=self._on_timeline_handle_released,
            height=66,
        )
        self.timeline_canvas.grid(row=1, column=0, sticky="ew", padx=6, pady=(2, 6))

        clip_bottom_row = ctk.CTkFrame(self.clip_frame, fg_color="transparent")
        clip_bottom_row.grid(row=2, column=0, sticky="ew", padx=12, pady=(0, 10))
        clip_bottom_row.grid_columnconfigure(0, weight=1)

        clip_controls_col = ctk.CTkFrame(clip_bottom_row, fg_color="transparent")
        clip_controls_col.grid(row=0, column=0, sticky="nsew", padx=(0, 12))
        clip_controls_col.grid_columnconfigure(0, weight=1)

        tc_row = ctk.CTkFrame(clip_controls_col, fg_color="transparent")
        tc_row.grid(row=0, column=0, sticky="ew", pady=(2, 8))
        tc_row.grid_columnconfigure(6, weight=1)

        ctk.CTkLabel(
            tc_row,
            text="Початок:",
            font=ctk.CTkFont(family="Segoe UI", size=12, weight="bold"),
            text_color=COLORS["text"],
        ).grid(row=0, column=0, padx=(0, 5), sticky="w")

        self.clip_start_entry = ctk.CTkEntry(
            tc_row,
            textvariable=self.clip_start_var,
            font=ctk.CTkFont(family="Consolas", size=12),
            fg_color=COLORS["card"],
            border_color=COLORS["card_border"],
            text_color=COLORS["text"],
            width=94,
            height=28,
            corner_radius=6,
        )
        self.clip_start_entry.grid(row=0, column=1, padx=(0, 10), sticky="w")
        self.clip_start_entry.bind(
            "<KeyRelease>", lambda _e: self._on_clip_entry_edited("start")
        )
        self.clip_start_entry.bind(
            "<FocusOut>", lambda _e: self._on_clip_entry_committed("start")
        )
        self.clip_start_entry.bind(
            "<Return>", lambda _e: self._on_clip_entry_committed("start")
        )

        ctk.CTkLabel(
            tc_row,
            text="Кінець:",
            font=ctk.CTkFont(family="Segoe UI", size=12, weight="bold"),
            text_color=COLORS["text"],
        ).grid(row=0, column=2, padx=(0, 5), sticky="w")

        self.clip_end_entry = ctk.CTkEntry(
            tc_row,
            textvariable=self.clip_end_var,
            font=ctk.CTkFont(family="Consolas", size=12),
            fg_color=COLORS["card"],
            border_color=COLORS["card_border"],
            text_color=COLORS["text"],
            width=94,
            height=28,
            corner_radius=6,
        )
        self.clip_end_entry.grid(row=0, column=3, padx=(0, 10), sticky="w")
        self.clip_end_entry.bind(
            "<KeyRelease>", lambda _e: self._on_clip_entry_edited("end")
        )
        self.clip_end_entry.bind(
            "<FocusOut>", lambda _e: self._on_clip_entry_committed("end")
        )
        self.clip_end_entry.bind(
            "<Return>", lambda _e: self._on_clip_entry_committed("end")
        )

        self.clip_mode_switch = ctk.CTkSegmentedButton(
            tc_row,
            values=CLIP_OUT_OPTIONS,
            variable=self.clip_output_var,
            font=ctk.CTkFont(family="Segoe UI", size=11, weight="bold"),
            fg_color=COLORS["card"],
            selected_color=COLORS["accent"],
            selected_hover_color=COLORS["accent_hover"],
            unselected_color=COLORS["card"],
            unselected_hover_color=COLORS["secondary"],
            text_color=COLORS["text"],
            height=28,
            corner_radius=6,
            command=lambda _v: self._update_clip_info_bar(),
        )
        self.clip_mode_switch.set(CLIP_OUT_MP4)
        self.clip_mode_switch.grid(row=0, column=4, padx=(0, 4), sticky="w")
        try:
            btn_gif = self.clip_mode_switch._buttons_dict.get(CLIP_OUT_GIF)
            if btn_gif is not None:
                self._tooltips.append(
                    CTkToolTip(
                        btn_gif,
                        "Створює плавну GIF-анімацію (15 fps, 480p) з оптимізованою палітрою кольорів.",
                    )
                )
            btn_10mb = self.clip_mode_switch._buttons_dict.get(CLIP_OUT_10MB)
            if btn_10mb is not None:
                self._tooltips.append(
                    CTkToolTip(
                        btn_10mb,
                        "Автоматично підбирає бітрейт, щоб кліп гарантовано вліз у ліміт 10 МБ для Discord або чатів.",
                    )
                )
        except Exception:
            pass

        self._create_help_badge(
            tc_row,
            "MP4 — звичайний відеокліп.\n"
            "GIF — анімація 15 fps (480p) із власною палітрою.\n"
            "Стиснути ≤ 10 МБ — автоматично розраховує бітрейт, щоб файл гарантовано вліз у 10 МБ для Discord та чатів.",
        ).grid(row=0, column=5, padx=(0, 8), sticky="w")

        self.preview_clip_btn = ctk.CTkButton(
            tc_row,
            text="▶ Перегляд",
            font=ctk.CTkFont(family="Segoe UI", size=11, weight="bold"),
            fg_color=COLORS["secondary"],
            hover_color=COLORS["accent"],
            text_color=COLORS["text"],
            width=96,
            height=28,
            corner_radius=6,
            command=self._toggle_ffplay_preview,
        )
        self.preview_clip_btn.grid(row=0, column=7, sticky="e")

        q_scale_row = ctk.CTkFrame(clip_controls_col, fg_color="transparent")
        q_scale_row.grid(row=1, column=0, sticky="ew", pady=(4, 2))
        q_scale_row.grid_columnconfigure(1, weight=1)

        ctk.CTkLabel(
            q_scale_row,
            text="Шкала якості:",
            font=ctk.CTkFont(family="Segoe UI", size=12, weight="bold"),
            text_color=COLORS["text"],
        ).grid(row=0, column=0, padx=(0, 8), sticky="w")

        slider_col_box = ctk.CTkFrame(q_scale_row, fg_color="transparent")
        slider_col_box.grid(row=0, column=1, rowspan=2, sticky="ew", padx=(4, 10))
        slider_col_box.grid_columnconfigure(0, weight=1)

        self.timeline_quality_slider = ctk.CTkSlider(
            slider_col_box,
            from_=0,
            to=len(QUALITY_STEPS) - 1,
            number_of_steps=len(QUALITY_STEPS) - 1,
            fg_color=COLORS["card"],
            progress_color=COLORS["accent"],
            button_color=COLORS["accent"],
            button_hover_color=COLORS["accent_hover"],
            height=16,
            command=self._on_timeline_quality_slider_moved,
        )
        self.timeline_quality_slider.set(len(QUALITY_STEPS) - 1)
        # Відступ padx=16 + внутрішній радіус ручки CTkSlider (~8 px) = 24 px від країв slider_col_box
        self.timeline_quality_slider.grid(row=0, column=0, sticky="ew", padx=16)

        steps_ticks_row = ctk.CTkFrame(
            slider_col_box, fg_color="transparent", height=18
        )
        steps_ticks_row.grid(row=1, column=0, sticky="ew", pady=(1, 0))
        max_step_idx = max(1, len(QUALITY_STEPS) - 1)
        for s_idx, step_lbl in enumerate(QUALITY_STEPS):
            frac = s_idx / float(max_step_idx)
            # Точне позиціонування по центру кожної позиції ручки: X(f) = 24 + f * (W - 48) = f*W + 24*(1 - 2*f)
            x_offset = int(round(24.0 * (1.0 - 2.0 * frac)))
            lbl = ctk.CTkLabel(
                steps_ticks_row,
                text=step_lbl,
                font=ctk.CTkFont(family="Segoe UI", size=10),
                text_color=COLORS["text_muted"],
                height=16,
            )
            lbl.place(relx=frac, x=x_offset, y=0, anchor="n")

        self.timeline_quality_badge = ctk.CTkLabel(
            q_scale_row,
            text=QUALITY_BEST,
            font=ctk.CTkFont(family="Segoe UI", size=11, weight="bold"),
            text_color=COLORS["text"],
            fg_color=COLORS["secondary"],
            corner_radius=6,
            width=76,
            padx=6,
            pady=2,
        )
        self.timeline_quality_badge.grid(row=0, column=2, sticky="ne")

        self.active_thumb_card = ctk.CTkFrame(
            clip_bottom_row,
            fg_color=COLORS["card"],
            border_color=COLORS["card_border"],
            border_width=1,
            corner_radius=8,
        )
        self.active_thumb_card.grid(row=0, column=1, sticky="e")

        self.active_frame_caption = ctk.CTkLabel(
            self.active_thumb_card,
            text="Активний кадр (00:00:00)",
            font=ctk.CTkFont(family="Segoe UI", size=11, weight="bold"),
            text_color=COLORS["text_muted"],
        )
        self.active_frame_caption.grid(row=0, column=0, padx=8, pady=(4, 2))

        self.active_frame_label = ctk.CTkLabel(
            self.active_thumb_card,
            text="🎬 Прев'ю кадру",
            width=160,
            height=90,
            fg_color=COLORS["input_bg"],
            corner_radius=6,
            font=ctk.CTkFont(family="Segoe UI", size=11),
            text_color=COLORS["text_muted"],
        )
        self.active_frame_label.grid(row=1, column=0, padx=6, pady=(0, 6))

        # 4c. Згорнутий блок «Додатково ▾» (єдина сітка 2 колонки з ідеальним вертикальним вирівнюванням)
        self.advanced_frame = ctk.CTkFrame(
            self.dynamic_panels_host,
            fg_color=COLORS["input_bg"],
            border_color=COLORS["card_border"],
            border_width=1,
            corner_radius=8,
        )
        self.advanced_frame.grid_columnconfigure((0, 1), weight=1, uniform="adv_col")

        # Рядок 0, Колонка 0: Cookies із браузера + ?
        row0_left = ctk.CTkFrame(self.advanced_frame, fg_color="transparent")
        row0_left.grid(row=0, column=0, sticky="ew", padx=12, pady=(10, 4))

        ctk.CTkLabel(
            row0_left,
            text="Cookies:",
            font=ctk.CTkFont(family="Segoe UI", size=12, weight="bold"),
            text_color=COLORS["text"],
        ).grid(row=0, column=0, padx=(0, 4), sticky="w")

        self._create_help_badge(
            row0_left,
            "Дозволяє завантажувати відео 18+, приватні ролики або контент, що вимагає входу в акаунт, беручи cookies із вашого браузера.",
        ).grid(row=0, column=1, padx=(0, 8), sticky="w")

        self.cookies_menu = ctk.CTkOptionMenu(
            row0_left,
            values=COOKIES_OPTIONS,
            variable=self.cookies_var,
            font=ctk.CTkFont(family="Segoe UI", size=12),
            fg_color=COLORS["secondary"],
            button_color=COLORS["secondary_hover"],
            button_hover_color=COLORS["accent"],
            dropdown_fg_color=COLORS["card"],
            width=138,
            height=26,
            corner_radius=6,
            command=self._on_cookies_browser_changed,
        )
        self.cookies_menu.grid(row=0, column=2, sticky="w")

        # Рядок 0, Колонка 1: Файл cookies.txt + ? (вирівняно по одній вертикалі з правою колонкою перемикачів!)
        row0_right = ctk.CTkFrame(self.advanced_frame, fg_color="transparent")
        row0_right.grid(row=0, column=1, sticky="ew", padx=12, pady=(10, 4))
        row0_right.grid_columnconfigure(4, weight=1)

        ctk.CTkLabel(
            row0_right,
            text="Файл cookies.txt:",
            font=ctk.CTkFont(family="Segoe UI", size=12, weight="bold"),
            text_color=COLORS["text"],
        ).grid(row=0, column=0, padx=(0, 4), sticky="w")

        self._create_help_badge(
            row0_right,
            "Використовуйте експортований файл cookies.txt, коли браузер (Chrome / Opera) відкритий і блокує прямий доступ до своєї бази cookies.",
        ).grid(row=0, column=1, padx=(0, 8), sticky="w")

        self.cookies_file_btn = ctk.CTkButton(
            row0_right,
            text="Обрати cookies.txt",
            font=ctk.CTkFont(family="Segoe UI", size=11, weight="bold"),
            fg_color=COLORS["secondary"],
            hover_color=COLORS["accent"],
            height=26,
            width=124,
            corner_radius=6,
            command=self._choose_cookies_file,
        )
        self.cookies_file_btn.grid(row=0, column=2, padx=(0, 5), sticky="w")

        self.clear_cookies_file_btn = ctk.CTkButton(
            row0_right,
            text="✕",
            font=ctk.CTkFont(size=11, weight="bold"),
            fg_color=COLORS["secondary"],
            hover_color=COLORS["danger"],
            height=26,
            width=26,
            corner_radius=6,
            command=self._clear_cookies_file,
        )
        self.clear_cookies_file_btn.grid(row=0, column=3, padx=(0, 6), sticky="w")

        self.cookies_file_status_label = ctk.CTkLabel(
            row0_right,
            text="не обрано",
            font=ctk.CTkFont(family="Segoe UI", size=11),
            text_color=COLORS["text_muted"],
            anchor="w",
        )
        self.cookies_file_status_label.grid(row=0, column=4, sticky="ew")

        # Рядок 1, Колонка 0: Шаблон назви + ?
        row1_left = ctk.CTkFrame(self.advanced_frame, fg_color="transparent")
        row1_left.grid(row=1, column=0, sticky="ew", padx=12, pady=4)

        ctk.CTkLabel(
            row1_left,
            text="Шаблон назви:",
            font=ctk.CTkFont(family="Segoe UI", size=12, weight="bold"),
            text_color=COLORS["text"],
        ).grid(row=0, column=0, padx=(0, 4), sticky="w")

        self._create_help_badge(
            row1_left,
            "Визначає формат імені збереженого файлу: лише назва ролика, «Автор — Назва» або «Дата — Назва».",
        ).grid(row=0, column=1, padx=(0, 8), sticky="w")

        self.template_menu = ctk.CTkOptionMenu(
            row1_left,
            values=TEMPLATE_OPTIONS,
            variable=self.template_var,
            font=ctk.CTkFont(family="Segoe UI", size=12),
            fg_color=COLORS["secondary"],
            button_color=COLORS["secondary_hover"],
            button_hover_color=COLORS["accent"],
            dropdown_fg_color=COLORS["card"],
            width=138,
            height=26,
            corner_radius=6,
        )
        self.template_menu.grid(row=0, column=2, sticky="w")

        # Рядок 1, Колонка 1: Ліміт швидкості + ? та Потоків у черзі + ?
        row1_right = ctk.CTkFrame(self.advanced_frame, fg_color="transparent")
        row1_right.grid(row=1, column=1, sticky="ew", padx=12, pady=4)

        ctk.CTkLabel(
            row1_right,
            text="Ліміт швидкості:",
            font=ctk.CTkFont(family="Segoe UI", size=12, weight="bold"),
            text_color=COLORS["text"],
        ).grid(row=0, column=0, padx=(0, 4), sticky="w")

        self._create_help_badge(
            row1_right,
            "Обмежує максимальну швидкість завантаження, щоб не перевантажувати інтернет-канал під час гри чи дзвінка.",
        ).grid(row=0, column=1, padx=(0, 8), sticky="w")

        self.speed_menu = ctk.CTkOptionMenu(
            row1_right,
            values=SPEED_OPTIONS,
            variable=self.speed_limit_var,
            font=ctk.CTkFont(family="Segoe UI", size=12),
            fg_color=COLORS["secondary"],
            button_color=COLORS["secondary_hover"],
            button_hover_color=COLORS["accent"],
            dropdown_fg_color=COLORS["card"],
            width=120,
            height=26,
            corner_radius=6,
        )
        self.speed_menu.grid(row=0, column=2, padx=(0, 10), sticky="w")

        ctk.CTkLabel(
            row1_right,
            text="Потоків:",
            font=ctk.CTkFont(family="Segoe UI", size=12, weight="bold"),
            text_color=COLORS["text"],
        ).grid(row=0, column=3, padx=(0, 4), sticky="w")

        self._create_help_badge(
            row1_right,
            "Кількість відео з черги, які завантажуються одночасно (1 — послідовно, 2 або 3 — паралельно).",
        ).grid(row=0, column=4, padx=(0, 6), sticky="w")

        self.parallel_menu = ctk.CTkOptionMenu(
            row1_right,
            values=PARALLEL_OPTIONS,
            variable=self.parallel_var,
            font=ctk.CTkFont(family="Segoe UI", size=12),
            fg_color=COLORS["secondary"],
            button_color=COLORS["secondary_hover"],
            button_hover_color=COLORS["accent"],
            dropdown_fg_color=COLORS["card"],
            width=58,
            height=26,
            corner_radius=6,
        )
        self.parallel_menu.grid(row=0, column=5, sticky="w")

        switches_spec = [
            (
                "Звук після завершення",
                self.sound_finish_var,
                "Відтворює короткий системний звуковий сигнал, коли завантаження успішно завершилося.",
            ),
            (
                "Автокопіювати файл у буфер",
                self.auto_copy_var,
                "Одразу після завантаження кладе файл у буфер обміну — можна миттєво вставити в Telegram через Ctrl+V.",
            ),
            (
                "Очищати назви файлів (без #хештегів)",
                self.clean_names_var,
                "Видаляє зайві емодзі, спецсимволи та довгі списки #хештегів (актуально для TikTok).",
            ),
            (
                "Вирізати рекламу (SponsorBlock)",
                self.sponsorblock_var,
                "Автоматично вирізає рекламні інтеграції та саморекламу з YouTube-відео ще під час завантаження.",
            ),
            (
                "Прискорення GPU (NVENC/QSV)",
                self.gpu_accel_var,
                "Використовує відеокарту (NVIDIA/Intel/AMD) замість процесора — прискорює стиснення та перекодування відео у 3–5 разів. Якщо не підтримується, автоматично перейде на CPU.",
            ),
            (
                "Швидка обрізка (без перекодування)",
                self.fast_cut_var,
                "Увімк.: вирізає фрагмент за 1 сек без втрати якості (точність до найближчого ключового кадру). Вимк.: перекодовує фрагмент із точністю до мілісекунди.",
            ),
            (
                "Згортати в трей при закритті",
                self.close_to_tray_var,
                "Коли увімкнено, натискання хрестика закриття вікна (✕) ховає YoinkDL у системний трей біля годинника замість виходу. Звичайна кнопка згортання (—) працює як зазвичай.",
            ),
        ]
        for idx, (label_txt, var, tip_txt) in enumerate(switches_spec):
            r = 2 + (idx // 2)
            c = idx % 2
            cell = ctk.CTkFrame(self.advanced_frame, fg_color="transparent")
            cell.grid(row=r, column=c, sticky="w", padx=12, pady=4)
            if var is self.gpu_accel_var:
                sw_cmd = self._on_gpu_accel_toggled
            elif var is self.fast_cut_var:
                sw_cmd = self._on_fast_cut_toggled
            else:
                sw_cmd = None
            sw = ctk.CTkSwitch(
                cell,
                text=label_txt,
                variable=var,
                command=sw_cmd,
                font=ctk.CTkFont(family="Segoe UI", size=12),
                text_color=COLORS["text"],
                progress_color=COLORS["accent"],
                button_color=COLORS["text"],
                button_hover_color=COLORS["text_muted"],
                switch_width=36,
                switch_height=18,
            )
            sw.grid(row=0, column=0, sticky="w", padx=(0, 6))
            if tip_txt:
                self._tooltips.append(CTkToolTip(sw, tip_txt))
                self._create_help_badge(cell, tip_txt).grid(
                    row=0, column=1, sticky="w"
                )

        # Нижній рядок у «Додатково ▾»: кнопка «↺ Скинути налаштування»
        adv_footer = ctk.CTkFrame(self.advanced_frame, fg_color="transparent")
        adv_footer.grid(
            row=6, column=0, columnspan=2, sticky="ew", padx=12, pady=(4, 10)
        )
        adv_footer.grid_columnconfigure(0, weight=1)

        self.reset_settings_btn = ctk.CTkButton(
            adv_footer,
            text="↺ Скинути налаштування",
            font=ctk.CTkFont(family="Segoe UI", size=11, weight="bold"),
            fg_color=COLORS["secondary"],
            hover_color=COLORS["danger"],
            text_color=COLORS["text_muted"],
            height=26,
            width=168,
            corner_radius=6,
            command=self._reset_settings_to_defaults_and_restart,
        )
        self.reset_settings_btn.grid(row=0, column=1, sticky="e")
        self._tooltips.append(
            CTkToolTip(
                self.reset_settings_btn,
                "Скидає всі налаштування (config.json) до заводських значень за замовчуванням і перезапускає YoinkDL.",
            )
        )

        # Папка збереження + «Обрати...» + «Відкрити» + «Показати файл» + «📋 Копіювати» + «✈ В Telegram»
        self.folder_header_label = ctk.CTkLabel(
            opts_card,
            text="Папка для збереження",
            font=ctk.CTkFont(family="Segoe UI", size=13, weight="bold"),
            text_color=COLORS["text"],
            anchor="w",
        )
        self.folder_header_label.pack(side="top", fill="x", padx=16, pady=(4, 4))

        dir_row = ctk.CTkFrame(opts_card, fg_color="transparent")
        dir_row.pack(side="top", fill="x", padx=16, pady=(0, 12))
        dir_row.grid_columnconfigure(0, weight=1)

        self.dir_entry = ctk.CTkEntry(
            dir_row,
            textvariable=self.output_dir_var,
            font=ctk.CTkFont(family="Segoe UI", size=12),
            fg_color=COLORS["input_bg"],
            border_color=COLORS["card_border"],
            text_color=COLORS["text"],
            height=34,
            corner_radius=8,
        )
        self.dir_entry.grid(row=0, column=0, sticky="ew", padx=(0, 6))

        self.browse_btn = ctk.CTkButton(
            dir_row,
            text="Обрати...",
            font=ctk.CTkFont(family="Segoe UI", size=12, weight="bold"),
            fg_color=COLORS["secondary"],
            hover_color=COLORS["secondary_hover"],
            height=34,
            width=82,
            corner_radius=8,
            command=self._choose_directory,
        )
        self.browse_btn.grid(row=0, column=1, padx=(0, 5))

        self.open_dir_btn = ctk.CTkButton(
            dir_row,
            text="Відкрити",
            font=ctk.CTkFont(family="Segoe UI", size=12, weight="bold"),
            fg_color=COLORS["secondary"],
            hover_color=COLORS["secondary_hover"],
            height=34,
            width=78,
            corner_radius=8,
            command=self._open_output_dir,
        )
        self.open_dir_btn.grid(row=0, column=2, padx=(0, 5))

        self.show_file_btn = ctk.CTkButton(
            dir_row,
            text="Показати файл",
            font=ctk.CTkFont(family="Segoe UI", size=12, weight="bold"),
            fg_color=COLORS["secondary"],
            hover_color=COLORS["secondary_hover"],
            text_color=COLORS["text_muted"],
            height=34,
            width=110,
            corner_radius=8,
            state="disabled",
            command=self._show_file_in_explorer,
        )
        self.show_file_btn.grid(row=0, column=3, padx=(0, 5))

        self.copy_file_btn = ctk.CTkButton(
            dir_row,
            text="📋 Копіювати",
            font=ctk.CTkFont(family="Segoe UI", size=12, weight="bold"),
            fg_color=COLORS["secondary"],
            hover_color=COLORS["secondary_hover"],
            text_color=COLORS["text_muted"],
            height=34,
            width=104,
            corner_radius=8,
            state="disabled",
            command=self._copy_last_file_to_clipboard,
        )
        self.copy_file_btn.grid(row=0, column=4, padx=(0, 5))

        self._tg_icon_active = create_telegram_plane_icon((248, 250, 252, 255), size=16)
        self._tg_icon_disabled = create_telegram_plane_icon((148, 163, 184, 175), size=16)

        self.telegram_btn = ctk.CTkButton(
            dir_row,
            text="В Telegram",
            image=self._tg_icon_disabled,
            compound="left",
            font=ctk.CTkFont(family="Segoe UI", size=12, weight="bold"),
            fg_color=COLORS["secondary"],
            hover_color=COLORS["telegram_hover"],
            text_color=COLORS["text_muted"],
            height=34,
            width=114,
            corner_radius=8,
            state="disabled",
            command=self._send_last_file_to_telegram,
        )
        self.telegram_btn.grid(row=0, column=5)

        # 5. Панель кнопок «Завантажити» + «+ В чергу» + «Скасувати» та прогрес-бар (строго після opts_card!)
        action_frame = ctk.CTkFrame(self.content_column, fg_color="transparent")
        action_frame.pack(side="top", fill="x", padx=0, pady=(2, 8))
        action_frame.grid_columnconfigure(0, weight=1)

        btn_row = ctk.CTkFrame(action_frame, fg_color="transparent")
        btn_row.grid(row=0, column=0, sticky="ew")
        btn_row.grid_columnconfigure(0, weight=1)

        self.download_btn = ctk.CTkButton(
            btn_row,
            text="Завантажити",
            font=ctk.CTkFont(family="Segoe UI", size=15, weight="bold"),
            fg_color=COLORS["accent"],
            hover_color=COLORS["accent_hover"],
            text_color=COLORS["text"],
            height=42,
            corner_radius=10,
            command=self._start_download,
        )
        self.download_btn.grid(row=0, column=0, sticky="ew")

        self.add_queue_btn = ctk.CTkButton(
            btn_row,
            text="+ В чергу",
            font=ctk.CTkFont(family="Segoe UI", size=14, weight="bold"),
            fg_color=COLORS["secondary"],
            hover_color=COLORS["secondary_hover"],
            text_color=COLORS["text"],
            height=42,
            width=125,
            corner_radius=10,
            command=self._add_current_to_queue,
        )
        self.add_queue_btn.grid(row=0, column=1, padx=(8, 0))

        self.cancel_btn = ctk.CTkButton(
            btn_row,
            text="Скасувати",
            font=ctk.CTkFont(family="Segoe UI", size=14, weight="bold"),
            fg_color=COLORS["danger"],
            hover_color=COLORS["danger_hover"],
            text_color=COLORS["text"],
            height=42,
            width=120,
            corner_radius=10,
            command=self._cancel_download,
        )

        self.progress_bar = ctk.CTkProgressBar(
            action_frame,
            height=10,
            corner_radius=5,
            fg_color=COLORS["card"],
            progress_color=COLORS["accent"],
        )
        self.progress_bar.set(0)
        self.progress_bar.grid(row=1, column=0, sticky="ew", pady=(10, 4))

        status_row = ctk.CTkFrame(action_frame, fg_color="transparent")
        status_row.grid(row=2, column=0, sticky="ew")
        status_row.grid_columnconfigure(0, weight=1)

        self.status_label = ctk.CTkLabel(
            status_row,
            text="Готово до роботи",
            font=ctk.CTkFont(family="Segoe UI", size=12),
            text_color=COLORS["text_muted"],
            anchor="w",
        )
        self.status_label.grid(row=0, column=0, sticky="w")

        self.stats_label = ctk.CTkLabel(
            status_row,
            text="0%",
            font=ctk.CTkFont(family="Consolas", size=12),
            text_color=COLORS["text_muted"],
            anchor="e",
        )
        self.stats_label.grid(row=0, column=1, sticky="e")

        # 6. Нижня панель із перемикачем вкладок: «Журнал», «Черга (N)» та кнопкою згортання консолі
        bottom_card = ctk.CTkFrame(
            self.content_column,
            fg_color=COLORS["card"],
            border_color=COLORS["card_border"],
            border_width=1,
            corner_radius=12,
        )
        bottom_card.pack(side="top", fill="x", padx=0, pady=(0, 8))
        bottom_card.grid_columnconfigure(0, weight=1)

        self.tabs_header = ctk.CTkFrame(bottom_card, fg_color="transparent")
        self.tabs_header.grid(row=0, column=0, sticky="ew", padx=12, pady=(10, 4))
        self.tabs_header.grid_columnconfigure(2, weight=1)

        self.tab_log_btn = ctk.CTkButton(
            self.tabs_header,
            text="📋 Журнал",
            font=ctk.CTkFont(family="Segoe UI", size=12, weight="bold"),
            fg_color=COLORS["accent"],
            hover_color=COLORS["accent_hover"],
            text_color=COLORS["text"],
            width=110,
            height=28,
            corner_radius=7,
            command=lambda: self._switch_bottom_tab("log", expand=True),
        )
        self.tab_log_btn.grid(row=0, column=0, padx=(0, 6))

        self.tab_queue_btn = ctk.CTkButton(
            self.tabs_header,
            text="📥 Черга (0)",
            font=ctk.CTkFont(family="Segoe UI", size=12, weight="bold"),
            fg_color=COLORS["secondary"],
            hover_color=COLORS["secondary_hover"],
            text_color=COLORS["text"],
            width=120,
            height=28,
            corner_radius=7,
            command=lambda: self._switch_bottom_tab("queue", expand=True),
        )
        self.tab_queue_btn.grid(row=0, column=1)

        self.queue_actions_box = ctk.CTkFrame(self.tabs_header, fg_color="transparent")
        self.queue_actions_box.grid(row=0, column=3, sticky="e")

        self.run_queue_btn = ctk.CTkButton(
            self.queue_actions_box,
            text="▶ Запустити чергу",
            font=ctk.CTkFont(family="Segoe UI", size=12, weight="bold"),
            fg_color=COLORS["accent"],
            hover_color=COLORS["accent_hover"],
            text_color=COLORS["text"],
            width=140,
            height=28,
            corner_radius=7,
            command=self._start_queue_processing,
        )
        self.run_queue_btn.grid(row=0, column=0, padx=(0, 6))

        self.clear_queue_btn = ctk.CTkButton(
            self.queue_actions_box,
            text="Очистити",
            font=ctk.CTkFont(family="Segoe UI", size=12, weight="bold"),
            fg_color=COLORS["secondary"],
            hover_color=COLORS["secondary_hover"],
            text_color=COLORS["text"],
            width=86,
            height=28,
            corner_radius=7,
            command=self._clear_queue,
        )
        self.clear_queue_btn.grid(row=0, column=1)
        self.queue_actions_box.grid_remove()

        self.log_toggle_btn = ctk.CTkButton(
            self.tabs_header,
            text="▾ Сховати журнал",
            font=ctk.CTkFont(family="Segoe UI", size=12, weight="bold"),
            fg_color=COLORS["secondary"],
            hover_color=COLORS["secondary_hover"],
            text_color=COLORS["text"],
            width=142,
            height=28,
            corner_radius=7,
            command=self._toggle_log_panel,
        )
        self.log_toggle_btn.grid(row=0, column=4, sticky="e", padx=(8, 0))

        self.log_box = ctk.CTkTextbox(
            bottom_card,
            font=ctk.CTkFont(family="Consolas", size=11),
            fg_color=COLORS["input_bg"],
            text_color=COLORS["text_muted"],
            corner_radius=8,
            border_width=0,
            wrap="word",
            height=170,
            state="disabled",
        )
        self.log_box.grid(row=1, column=0, sticky="ew", padx=12, pady=(2, 12))
        try:
            self.log_box._textbox.configure(padx=8, pady=8, spacing1=2, spacing3=2)
        except Exception:
            pass

        self.queue_scroll = ctk.CTkScrollableFrame(
            bottom_card,
            fg_color=COLORS["input_bg"],
            corner_radius=8,
            height=155,
        )
        self.queue_scroll.grid_columnconfigure(0, weight=1)

        self.queue_empty_label = ctk.CTkLabel(
            self.queue_scroll,
            text="Черга порожня. Вставте посилання та натисніть «+ В чергу».",
            font=ctk.CTkFont(family="Segoe UI", size=12),
            text_color=COLORS["text_muted"],
        )
        self.queue_empty_label.grid(row=0, column=0, pady=24)

    def _update_log_toggle_button_style(self) -> None:
        if self._log_collapsed:
            if self._log_has_unread_error:
                self.log_toggle_btn.configure(
                    text="⚠ Показати журнал",
                    fg_color=COLORS["danger"],
                    hover_color=COLORS["danger_hover"],
                    text_color=COLORS["text"],
                )
            else:
                self.log_toggle_btn.configure(
                    text="▴ Показати журнал",
                    fg_color=COLORS["secondary"],
                    hover_color=COLORS["secondary_hover"],
                    text_color=COLORS["text"],
                )
        else:
            self.log_toggle_btn.configure(
                text="▾ Сховати журнал",
                fg_color=COLORS["secondary"],
                hover_color=COLORS["secondary_hover"],
                text_color=COLORS["text"],
            )

    def _apply_log_panel_state(self) -> None:
        self._update_log_toggle_button_style()
        if self._log_collapsed:
            self.log_box.grid_remove()
            self.queue_scroll.grid_remove()
            self.queue_actions_box.grid_remove()
            self.tabs_header.grid(row=0, column=0, sticky="ew", padx=12, pady=(8, 8))
        else:
            self.tabs_header.grid(row=0, column=0, sticky="ew", padx=12, pady=(10, 4))
            if self._active_bottom_tab == "log":
                self.queue_scroll.grid_remove()
                self.queue_actions_box.grid_remove()
                self.log_box.grid(row=1, column=0, sticky="ew", padx=12, pady=(2, 12))
            else:
                self.log_box.grid_remove()
                self.queue_actions_box.grid(row=0, column=3, sticky="e")
                self.queue_scroll.grid(row=1, column=0, sticky="ew", padx=12, pady=(2, 12))
        self.after_idle(self._refresh_scroll_region)

    def _toggle_log_panel(self) -> None:
        self._log_collapsed = not self._log_collapsed
        if not self._log_collapsed:
            self._log_has_unread_error = False
        self._apply_log_panel_state()
        self._save_config()

    def _switch_bottom_tab(self, tab: str, expand: bool = True) -> None:
        self._active_bottom_tab = tab
        if tab == "log":
            self.tab_log_btn.configure(
                fg_color=COLORS["accent"], hover_color=COLORS["accent_hover"]
            )
            self.tab_queue_btn.configure(
                fg_color=COLORS["secondary"], hover_color=COLORS["secondary_hover"]
            )
        else:
            self.tab_queue_btn.configure(
                fg_color=COLORS["accent"], hover_color=COLORS["accent_hover"]
            )
            self.tab_log_btn.configure(
                fg_color=COLORS["secondary"], hover_color=COLORS["secondary_hover"]
            )

        if expand and self._log_collapsed:
            self._log_collapsed = False
            self._log_has_unread_error = False
            self._save_config()
        elif not self._log_collapsed and tab == "log":
            self._log_has_unread_error = False

        self._apply_log_panel_state()

    # ------------------------------------------------------------------
    # Адаптивна верстка, повноекранний режим (Maximize) та центрування
    # ------------------------------------------------------------------
    def _restore_maximized_state(self) -> None:
        try:
            self.state("zoomed")
            self._window_maximized = True
            self._last_window_state = "zoomed"
        except Exception:
            pass
        self.after(40, lambda: self._refresh_responsive_layout(force_timeline=True))

    def _refresh_scroll_region(self) -> None:
        try:
            self.main_scroll.update_idletasks()
            canvas = getattr(self.main_scroll, "_parent_canvas", None)
            if canvas is not None:
                bbox = canvas.bbox("all")
                if bbox is not None:
                    canvas.configure(scrollregion=bbox)
        except Exception:
            pass

    def _capture_normal_geometry(self) -> None:
        try:
            if self.state() != "normal":
                return
            geom = self.geometry()
            m = re.match(r"^(\d+)x(\d+)([+-]\d+)([+-]\d+)$", geom)
            if m:
                w, h, x, y = int(m.group(1)), int(m.group(2)), int(m.group(3)), int(m.group(4))
                if w >= 780 and h >= 620:
                    self._normal_geometry = (w, h, x, y)
        except Exception:
            pass

    def _on_window_configure(self, event: Any = None) -> None:
        if event is not None and event.widget is not self:
            return
        try:
            cur_state = self.state()
        except Exception:
            cur_state = "normal"

        state_changed = cur_state != self._last_window_state
        self._last_window_state = cur_state
        if cur_state == "zoomed":
            self._window_maximized = True
        elif cur_state == "normal":
            self._window_maximized = False
            self._capture_normal_geometry()

        if state_changed:
            if self._layout_after_id is not None:
                try:
                    self.after_cancel(self._layout_after_id)
                except Exception:
                    pass
                self._layout_after_id = None
            self._refresh_responsive_layout(force_timeline=True)
            # Додатковий прохід після завершення системної анімації Maximize/Restore Windows
            self._layout_after_id = self.after(
                60, lambda: self._refresh_responsive_layout(force_timeline=True)
            )
        else:
            if self._layout_after_id is not None:
                try:
                    self.after_cancel(self._layout_after_id)
                except Exception:
                    pass
            self._layout_after_id = self.after(
                25, lambda: self._refresh_responsive_layout(force_timeline=False)
            )

    def _refresh_responsive_layout(self, force_timeline: bool = False) -> None:
        self._layout_after_id = None
        try:
            scaling = max(0.5, float(self._get_window_scaling()))
            phys_w = max(780, int(self.winfo_width()))
            phys_h = max(620, int(self.winfo_height()))
            logical_w = max(780, int(round(phys_w / scaling)))
            logical_h = max(620, int(round(phys_h / scaling)))

            side_pad = compute_centered_side_padding(
                logical_w, max_content_width=MAX_CONTENT_WIDTH, min_pad=24
            )
            if abs(side_pad - self._last_side_pad) >= 2 or force_timeline:
                self._last_side_pad = side_pad
                self.header.pack(side="top", fill="x", padx=side_pad, pady=(12, 6))
                if self.ffmpeg_banner.winfo_manager() == "pack":
                    self.ffmpeg_banner.pack(
                        side="top", fill="x", padx=side_pad, pady=(0, 8), after=self.header
                    )
                right_scroll_pad = max(14, side_pad - 10)
                self.content_column.pack(
                    side="top", fill="x", padx=(side_pad, right_scroll_pad), pady=0
                )

            effective_w = min(MAX_CONTENT_WIDTH, max(720, logical_w - side_pad * 2))
            wrap_w = max(320, effective_w - 300)
            self.preview_title_label.configure(wraplength=wrap_w)
            self.preview_meta_label.configure(wraplength=wrap_w)

            target_log_h = 240 if logical_h >= 900 else 170
            if target_log_h != self._last_log_height:
                self._last_log_height = target_log_h
                self.log_box.configure(height=target_log_h)
                self.queue_scroll.configure(height=max(155, target_log_h - 15))

            self._refresh_scroll_region()
            if force_timeline and self.clip_var.get():
                self.timeline_canvas.force_refresh()
        except Exception:
            pass

    # ------------------------------------------------------------------
    # Взаємовиключний вибір Cookies із браузера або файлу cookies.txt
    # ------------------------------------------------------------------
    def _on_cookies_browser_changed(self, chosen_browser: str) -> None:
        if chosen_browser != COOKIES_NONE and self.cookies_file_var.get().strip():
            self.cookies_file_var.set("")
            self._update_cookies_file_label()

    def _choose_cookies_file(self) -> None:
        chosen = filedialog.askopenfilename(
            title="Оберіть файл cookies.txt (Netscape format)",
            filetypes=[("Cookies file", "*.txt"), ("Усі файли", "*.*")],
        )
        if chosen:
            self.cookies_var.set(COOKIES_NONE)
            self.cookies_file_var.set(chosen)
            self._update_cookies_file_label()
            self._set_status(
                f"Обрано файл cookies: {Path(chosen).name}", COLORS["success"]
            )

    def _clear_cookies_file(self) -> None:
        self.cookies_file_var.set("")
        self._update_cookies_file_label()

    def _update_cookies_file_label(self) -> None:
        path = self.cookies_file_var.get().strip()
        if path and os.path.isfile(path):
            self.cookies_file_status_label.configure(
                text=Path(path).name, text_color=COLORS["success"]
            )
        elif path:
            self.cookies_file_status_label.configure(
                text="файл не знайдено", text_color=COLORS["warning"]
            )
        else:
            self.cookies_file_status_label.configure(
                text="не обрано", text_color=COLORS["text_muted"]
            )

    # ------------------------------------------------------------------
    # Двостороння синхронізація шкали якості та перемикача «🔇 Без звуку»
    # ------------------------------------------------------------------
    def _set_quality_synchronized(self, quality_label: str) -> None:
        if self._syncing_quality:
            return
        self._syncing_quality = True
        try:
            if quality_label not in QUALITY_STEPS:
                quality_label = QUALITY_BEST
            self.quality_var.set(quality_label)
            idx = QUALITY_STEPS.index(quality_label)
            self.timeline_quality_slider.set(idx)
            self.timeline_quality_badge.configure(text=quality_label)
        finally:
            self._syncing_quality = False

    def _on_main_quality_menu_changed(self, value: str) -> None:
        if is_audio_mode(self.mode_switch.get()):
            if value in AUDIO_QUALITY_OPTIONS:
                self.audio_quality_var.set(value)
        else:
            self._set_quality_synchronized(value)
        self._refresh_preview_size_estimate()
        self._update_clip_info_bar()

    def _on_timeline_quality_slider_moved(self, val: float) -> None:
        if self._syncing_quality:
            return
        idx = max(0, min(len(QUALITY_STEPS) - 1, int(round(val))))
        chosen = QUALITY_STEPS[idx]
        self._set_quality_synchronized(chosen)
        self._refresh_preview_size_estimate()
        self._update_clip_info_bar()

    def _on_mute_toggled(self) -> None:
        self._refresh_preview_size_estimate()
        self._update_clip_info_bar()

    # ------------------------------------------------------------------
    # Інтерактивний таймлайн Telegram, розкадровка та прев'ю кадру
    # ------------------------------------------------------------------
    def _sync_dynamic_panels_host(self) -> None:
        """
        Показує dynamic_panels_host лише тоді, коли відкритий блок кліпування або «Додатково ▾».
        Коли обидва приховані — повністю знімає контейнер через pack_forget(), щоб не залишалося порожньої «діри».
        """
        has_any = bool(self.clip_var.get()) or bool(self._advanced_open)
        if has_any:
            if self.dynamic_panels_host.winfo_manager() != "pack":
                self.dynamic_panels_host.pack(
                    side="top",
                    fill="x",
                    padx=16,
                    pady=0,
                    before=self.folder_header_label,
                )
        else:
            if self.dynamic_panels_host.winfo_manager() == "pack":
                self.dynamic_panels_host.pack_forget()
            self.dynamic_panels_host.configure(height=1)
        self.update_idletasks()
        self.after_idle(self._refresh_scroll_region)

    def _toggle_clip_panel(self) -> None:
        if self.clip_var.get():
            self._sync_dynamic_panels_host()
            if self._advanced_open:
                self.clip_frame.pack(
                    side="top", fill="x", pady=(0, 8), before=self.advanced_frame
                )
            else:
                self.clip_frame.pack(side="top", fill="x", pady=(0, 8))
            self._check_url_for_timestamp()
            self._update_clip_thumbs_visibility()
            self._sync_entries_to_timeline()
            self._update_clip_info_bar()
            if self.cached_video_stream_url and self.mode_switch.get() == MODE_VIDEO:
                self._schedule_frame_thumb_update("start", delay_ms=30)
        else:
            self._stop_ffplay_preview()
            self.clip_frame.pack_forget()
            self.clip_frame.configure(height=1)
        self._sync_dynamic_panels_host()

    def _update_clip_thumbs_visibility(self) -> None:
        if not self.clip_var.get():
            return
        if self.mode_switch.get() == MODE_VIDEO:
            self.active_thumb_card.grid(row=0, column=1, sticky="e")
        else:
            self.active_thumb_card.grid_remove()

    def _toggle_advanced_panel(self) -> None:
        self._advanced_open = not self._advanced_open
        if self._advanced_open:
            self._sync_dynamic_panels_host()
            self.adv_toggle_btn.configure(text="Додатково ▴")
            self.advanced_frame.pack(side="top", fill="x", pady=(0, 8))
        else:
            self.adv_toggle_btn.configure(text="Додатково ▾")
            self.advanced_frame.pack_forget()
            self.advanced_frame.configure(height=1)
        self._sync_dynamic_panels_host()

    def _check_url_for_timestamp(self) -> None:
        url = self.url_entry.get().strip()
        ts = parse_url_timestamp(url)
        if ts is not None:
            formatted_start = format_clip_timecode(ts)
            self._syncing_clip = True
            self.clip_start_var.set(formatted_start)
            end_sec = parse_timecode_to_seconds(self.clip_end_var.get()) or 0.0
            if self.preview_duration > ts + MIN_CLIP_DURATION_SEC:
                if end_sec <= ts + MIN_CLIP_DURATION_SEC or end_sec > self.preview_duration:
                    self.clip_end_var.set(format_clip_timecode(self.preview_duration))
            elif end_sec <= ts:
                self.clip_end_var.set(format_clip_timecode(ts + 60.0))
            self._syncing_clip = False
            self._sync_entries_to_timeline()
            self._update_clip_info_bar()

    def _sync_entries_to_timeline(self) -> None:
        dur = float(self.preview_duration if self.preview_duration > 0 else 60.0)
        s_sec = float(parse_timecode_to_seconds(self.clip_start_var.get()) or 0.0)
        e_sec = float(parse_timecode_to_seconds(self.clip_end_var.get()) or 0.0)
        if e_sec < s_sec + MIN_CLIP_DURATION_SEC:
            if self.preview_duration > s_sec + MIN_CLIP_DURATION_SEC:
                e_sec = float(self.preview_duration)
            elif self.preview_duration > 0:
                e_sec = float(self.preview_duration)
                s_sec = max(0.0, e_sec - MIN_CLIP_DURATION_SEC)
            else:
                e_sec = s_sec + 30.0
            self._syncing_clip = True
            self.clip_start_var.set(format_clip_timecode(s_sec))
            self.clip_end_var.set(format_clip_timecode(e_sec))
            self._syncing_clip = False
        if self.preview_duration <= 0 and e_sec > dur:
            dur = e_sec
        self.timeline_canvas.set_duration_and_range(dur, s_sec, e_sec)

    def _update_cut_precision_badge(self) -> None:
        if not hasattr(self, "cut_precision_btn") or not self.cut_precision_btn.winfo_exists():
            return
        audio_only = is_audio_mode(self.mode_switch.get())
        clip_out = self.clip_output_var.get()
        if audio_only:
            self.cut_precision_btn.configure(
                text="🎵 Аудіо-обрізка",
                fg_color=COLORS["card"],
                text_color=COLORS["text_muted"],
                state="disabled",
            )
            return
        if clip_out in (CLIP_OUT_GIF, CLIP_OUT_10MB):
            self.cut_precision_btn.configure(
                text="🎯 Точна (до кадру)",
                fg_color=COLORS["success_bg"],
                text_color=COLORS["success"],
                state="disabled",
            )
            return
        if self.fast_cut_var.get():
            self.cut_precision_btn.configure(
                text="⚡ Швидка (keyframe)",
                fg_color=COLORS["warning_bg"],
                text_color=COLORS["warning"],
                state="normal",
            )
        else:
            self.cut_precision_btn.configure(
                text="🎯 Точна (до кадру)",
                fg_color=COLORS["success_bg"],
                text_color=COLORS["success"],
                state="normal",
            )

    def _toggle_cut_precision_from_badge(self) -> None:
        self.fast_cut_var.set(not bool(self.fast_cut_var.get()))
        self._on_fast_cut_toggled()

    def _on_fast_cut_toggled(self) -> None:
        self._update_cut_precision_badge()
        if self.fast_cut_var.get():
            self._log(
                "⚡ Режим обрізки MP4: Швидка (-c copy, без перекодування — межі зсуваються до найближчого keyframe)"
            )
        else:
            self._log(
                "🎯 Режим обрізки MP4: Точна до кадру (--force-keyframes-at-cuts, збігається з прев'ю ffplay)"
            )

    def _update_clip_info_bar(self, exact_clip_dur: float | None = None) -> None:
        s_txt = self.clip_start_var.get().strip() or "00:00:00"
        e_txt = self.clip_end_var.get().strip() or "00:00:00"
        self.tl_range_label.configure(text=f"✂ Фрагмент: {s_txt} — {e_txt}")
        self._update_cut_precision_badge()

        if exact_clip_dur is not None:
            clip_dur = max(0.0, float(exact_clip_dur))
        else:
            s_sec = parse_timecode_to_seconds(s_txt)
            e_sec = parse_timecode_to_seconds(e_txt)
            if s_sec is not None and e_sec is not None:
                clip_dur = max(0.0, float(e_sec - s_sec))
            else:
                clip_dur = 0.0

        self.tl_duration_badge.configure(text=format_clip_short_duration(clip_dur))

        audio_only = is_audio_mode(self.mode_switch.get())
        clip_out = CLIP_OUT_MP4 if audio_only else self.clip_output_var.get()
        if isinstance(self.last_preview_info, dict) and self.preview_duration > 0 and clip_dur > 0:
            full_bytes = estimate_full_media_bytes(
                self.last_preview_info,
                mode=self.mode_switch.get(),
                quality=self.quality_var.get(),
                mute_audio=bool(self.mute_var.get()),
                audio_quality=self.audio_quality_var.get(),
            )
            if full_bytes > 0:
                ratio = min(1.0, clip_dur / float(self.preview_duration))
                clip_mb = (full_bytes * ratio) / (1024.0 * 1024.0)
                if not audio_only and clip_out == CLIP_OUT_10MB and clip_mb > 9.5:
                    self.tl_size_label.configure(
                        text="💾 ≤ 9.5 МБ (стиснення)",
                        text_color=COLORS["success"],
                    )
                elif not audio_only and clip_out == CLIP_OUT_GIF:
                    gif_mb = clip_dur * 0.45
                    self.tl_size_label.configure(
                        text=f"💾 ~{gif_mb:.1f} МБ (GIF)",
                        text_color=COLORS["telegram"],
                    )
                else:
                    self.tl_size_label.configure(
                        text=f"💾 ~{max(0.1, clip_mb):.1f} МБ",
                        text_color=COLORS["telegram"],
                    )
                return

        if not audio_only and clip_out == CLIP_OUT_10MB:
            self.tl_size_label.configure(text="💾 ≤ 10 МБ", text_color=COLORS["success"])
        else:
            self.tl_size_label.configure(
                text="💾 розмір невідомий", text_color=COLORS["text_muted"]
            )

    def _on_timeline_range_dragged(
        self, start_sec: float, end_sec: float, active_mode: str
    ) -> None:
        if self._syncing_clip:
            return
        self._syncing_clip = True
        s_val = round(max(0.0, float(start_sec)), 1)
        e_val = round(max(s_val + MIN_CLIP_DURATION_SEC, float(end_sec)), 1)
        if self.preview_duration > 0:
            e_val = min(round(float(self.preview_duration), 1), e_val)
            if e_val < s_val + MIN_CLIP_DURATION_SEC:
                s_val = max(0.0, round(e_val - MIN_CLIP_DURATION_SEC, 1))
        self.clip_start_var.set(format_clip_timecode(s_val))
        self.clip_end_var.set(format_clip_timecode(e_val))
        self._syncing_clip = False

        self._update_clip_info_bar(exact_clip_dur=max(0.1, e_val - s_val))

        if active_mode == "start":
            frac = self.timeline_canvas.start_frac
            tc_lbl = f"Старт ({format_clip_timecode(s_val)})"
        elif active_mode == "end":
            frac = self.timeline_canvas.end_frac
            tc_lbl = f"Фініш ({format_clip_timecode(e_val)})"
        else:
            frac = self.timeline_canvas.playhead_frac
            p_val = round(frac * self.timeline_canvas.duration, 1)
            tc_lbl = f"Кадр ({format_clip_timecode(p_val)})"

        self.active_frame_caption.configure(text=tc_lbl)
        tile = self.timeline_canvas.get_nearest_tile_for_fraction(frac)
        Image, _ = _get_pil()
        if tile is not None and Image is not None:
            try:
                preview_pil = tile.resize((160, 90), Image.Resampling.BILINEAR)
                self._active_frame_ctk_img = ctk.CTkImage(
                    light_image=preview_pil,
                    dark_image=preview_pil,
                    size=(160, 90),
                )
                self.active_frame_label.configure(
                    image=self._active_frame_ctk_img, text=""
                )
            except Exception:
                pass

    def _on_timeline_handle_released(self, mode: str, sec: float) -> None:
        self._schedule_frame_thumb_update(mode, delay_ms=15, explicit_sec=sec)

    def _configure_clip_sliders_for_duration(self, duration_sec: float) -> None:
        if duration_sec <= 0:
            self.preview_duration = 0.0
            self.timeline_canvas.set_duration_and_range(60.0, 0.0, 0.0)
            self._update_clip_info_bar()
            return

        self.preview_duration = float(duration_sec)
        max_val = max(MIN_CLIP_DURATION_SEC, float(duration_sec))
        cur_start = parse_timecode_to_seconds(self.clip_start_var.get()) or 0.0
        cur_start = max(0.0, min(float(cur_start), max(0.0, max_val - MIN_CLIP_DURATION_SEC)))
        self._syncing_clip = True
        self.clip_start_var.set(format_clip_timecode(cur_start))
        self.clip_end_var.set(format_clip_timecode(max_val))
        self._syncing_clip = False

        self.timeline_canvas.set_duration_and_range(
            float(max_val), float(cur_start), float(max_val)
        )
        self._update_clip_info_bar()
        self._update_clip_thumbs_visibility()

    def _on_clip_entry_edited(self, which: str) -> None:
        if self._syncing_clip:
            return
        s_sec = parse_timecode_to_seconds(self.clip_start_var.get())
        e_sec = parse_timecode_to_seconds(self.clip_end_var.get())
        if s_sec is not None and e_sec is not None and e_sec >= s_sec + MIN_CLIP_DURATION_SEC:
            if self.preview_duration > 0:
                max_d = float(self.preview_duration)
                s_sec = max(0.0, min(float(s_sec), max(0.0, max_d - MIN_CLIP_DURATION_SEC)))
                e_sec = max(s_sec + min(MIN_CLIP_DURATION_SEC, max_d), min(float(e_sec), max_d))
            self.timeline_canvas.set_range_from_seconds(float(s_sec), float(e_sec))
        self._update_clip_info_bar()
        self._schedule_frame_thumb_update(which, delay_ms=400)

    def _on_clip_entry_committed(self, which: str) -> None:
        """Нормалізує та обмежує вручну введені таймкоди при втраті фокусу або натисканні Enter."""
        if self._syncing_clip:
            return
        s_sec = parse_timecode_to_seconds(self.clip_start_var.get())
        e_sec = parse_timecode_to_seconds(self.clip_end_var.get())
        max_d = float(self.preview_duration) if self.preview_duration > 0 else 0.0

        if s_sec is None or s_sec < 0:
            s_sec = 0.0
        if max_d > 0:
            s_sec = min(s_sec, max(0.0, max_d - min(MIN_CLIP_DURATION_SEC, max_d)))

        if e_sec is None or e_sec <= s_sec:
            if max_d > s_sec:
                e_sec = max_d
            else:
                e_sec = s_sec + max(MIN_CLIP_DURATION_SEC, 5.0)
        elif max_d > 0:
            e_sec = min(e_sec, max_d)

        if max_d >= MIN_CLIP_DURATION_SEC and e_sec - s_sec < MIN_CLIP_DURATION_SEC:
            if e_sec + MIN_CLIP_DURATION_SEC <= max_d:
                e_sec = s_sec + MIN_CLIP_DURATION_SEC
            else:
                e_sec = max_d
                s_sec = max(0.0, e_sec - MIN_CLIP_DURATION_SEC)
        elif max_d <= 0 and e_sec - s_sec < MIN_CLIP_DURATION_SEC:
            e_sec = s_sec + MIN_CLIP_DURATION_SEC

        self._syncing_clip = True
        self.clip_start_var.set(format_clip_timecode(s_sec))
        self.clip_end_var.set(format_clip_timecode(e_sec))
        self._syncing_clip = False

        if max_d > 0:
            self.timeline_canvas.set_range_from_seconds(s_sec, e_sec)
        else:
            self.timeline_canvas.set_duration_and_range(max(60.0, e_sec), s_sec, e_sec)
        self._update_clip_info_bar(exact_clip_dur=max(0.0, e_sec - s_sec))
        self._schedule_frame_thumb_update(which, delay_ms=10)

    def _start_filmstrip_generation(
        self,
        info: dict[str, Any],
        v_url: str | None,
        hdrs: dict[str, str],
        duration_sec: float,
    ) -> None:
        self._filmstrip_gen_id += 1
        gen_id = self._filmstrip_gen_id
        self.timeline_canvas.set_tiles([])
        self._debug_log("FILMSTRIP", f"gen#{gen_id} старт генерації (duration={duration_sec:.1f} с)")

        Image, _ = _get_pil()
        if duration_sec <= 0 or Image is None:
            return

        ffmpeg_exe = self.ffmpeg_path or find_ffmpeg()
        webpage_url = str(info.get("webpage_url") or self._last_inspected_url or "")
        cookies_browser = self.cookies_var.get()
        cookies_file = self.cookies_file_var.get()
        threading.Thread(
            target=self._filmstrip_worker,
            args=(
                gen_id,
                info,
                v_url,
                dict(hdrs),
                duration_sec,
                ffmpeg_exe,
                webpage_url,
                cookies_browser,
                cookies_file,
            ),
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
        webpage_url: str = "",
        cookies_browser: str = COOKIES_NONE,
        cookies_file: str = "",
    ) -> None:
        # 1. Швидкий шлях: YouTube Storyboards прямо з JSON
        sb_tiles = fetch_storyboard_frames(
            info,
            num_tiles=9,
            should_cancel=lambda: gen_id != self._filmstrip_gen_id,
        )
        if gen_id != self._filmstrip_gen_id:
            return
        if sb_tiles:
            self._post_ui(self._apply_filmstrip_tiles, gen_id, sb_tiles)
            return

        Image, _ = _get_pil()
        if not ffmpeg_exe or Image is None:
            return
        if is_suno_url(webpage_url) and not info.get("_suno_video_url"):
            return

        import concurrent.futures

        num_frames = 8

        def _extract_tiles_from_source(
            src_media: str, use_headers: str | None
        ) -> tuple[list[Any], str]:
            tiles_arr: list[Any] = [None] * num_frames
            err_samples: list[str] = []

            def grab_one(idx: int) -> tuple[int, Any, str]:
                if gen_id != self._filmstrip_gen_id:
                    return idx, None, ""
                t_sec = min(
                    max(0.0, float(duration_sec) - 0.5),
                    (idx + 0.5) * float(duration_sec) / num_frames,
                )
                cmd = [ffmpeg_exe, "-hide_banner", "-loglevel", "error"]
                if use_headers:
                    cmd.extend(["-headers", use_headers])
                cmd.extend(
                    [
                        "-ss",
                        f"{t_sec:.2f}",
                        "-i",
                        src_media,
                        "-frames:v",
                        "1",
                        "-vf",
                        "scale=120:68",
                        "-f",
                        "image2pipe",
                        "-vcodec",
                        "mjpeg",
                        "-",
                    ]
                )
                proc: subprocess.Popen | None = None
                try:
                    proc = subprocess.Popen(
                        cmd,
                        stdin=subprocess.DEVNULL,
                        stdout=subprocess.PIPE,
                        stderr=subprocess.PIPE,
                        creationflags=CREATE_NO_WINDOW,
                    )
                    self._register_preview_proc(proc)
                    out_bytes, err_bytes = proc.communicate(timeout=10)
                    if proc.returncode == 0 and out_bytes and gen_id == self._filmstrip_gen_id:
                        return idx, Image.open(io.BytesIO(out_bytes)).convert("RGB"), ""
                    err_txt = (err_bytes or b"").decode("utf-8", errors="replace").strip()
                    return idx, None, f"rc={proc.returncode}: {err_txt}"
                except Exception as exc:
                    if proc is not None and proc.poll() is None:
                        kill_process_tree(proc, non_blocking=True)
                    return idx, None, str(exc)
                finally:
                    if proc is not None:
                        self._unregister_preview_proc(proc)

            pool = concurrent.futures.ThreadPoolExecutor(max_workers=4)
            try:
                futs = [pool.submit(grab_one, i) for i in range(num_frames)]
                for fut in concurrent.futures.as_completed(futs):
                    if gen_id != self._filmstrip_gen_id:
                        for pending in futs:
                            pending.cancel()
                        return [], ""
                    try:
                        idx, im, err_s = fut.result()
                        if im is not None:
                            tiles_arr[idx] = im
                        elif err_s and len(err_samples) < 3:
                            err_samples.append(err_s)
                    except Exception as exc:
                        if len(err_samples) < 3:
                            err_samples.append(str(exc))
            finally:
                pool.shutdown(wait=False, cancel_futures=True)

            valid = [im for im in tiles_arr if im is not None]
            return valid, "\n".join(err_samples)

        # 2. Для TikTok (де CDN блокує TLS ffmpeg з 403) одразу кешуємо легкий локальний прев'ю-файл
        local_preview: str | None = None
        if is_tiktok_url(webpage_url):
            local_preview = self._ensure_local_preview_file(
                webpage_url,
                cookies_browser=cookies_browser,
                cookies_file=cookies_file,
                cancel_check=lambda: gen_id != self._filmstrip_gen_id,
            )
            if gen_id != self._filmstrip_gen_id:
                return
            if local_preview:
                ordered_tiles, local_err = _extract_tiles_from_source(local_preview, None)
                if ordered_tiles and gen_id == self._filmstrip_gen_id:
                    self._post_ui(self._apply_filmstrip_tiles, gen_id, ordered_tiles)
                    return
                if local_err:
                    self._debug_log(
                        "FILMSTRIP_ERR",
                        f"gen#{gen_id} помилка читання локального кешу: {format_log_tail(local_err)}",
                    )

        # 3. Пряме витягування кадрів через ffmpeg із HTTP-заголовками та Cookie
        if not v_url:
            self._debug_log("FILMSTRIP_ERR", f"gen#{gen_id} відсутній video_url для розкадровки")
            return

        is_already_local = os.path.isfile(v_url)
        headers_arg = None if is_already_local else format_ffmpeg_headers_arg(hdrs)
        ordered_tiles, direct_err = _extract_tiles_from_source(v_url, headers_arg)
        if gen_id != self._filmstrip_gen_id:
            return

        if ordered_tiles:
            self._post_ui(self._apply_filmstrip_tiles, gen_id, ordered_tiles)
            return

        # 4. Автоматичний fallback для будь-якого сайту, де прямий потік віддав 403 / помилку seek
        if direct_err:
            self._debug_log(
                "FILMSTRIP",
                f"gen#{gen_id} прямий ffmpeg не дав кадрів ({format_log_tail(direct_err, 3)}) — fallback на локальний кеш",
            )
        if not is_already_local and webpage_url and not is_suno_url(webpage_url):
            fallback_local = self._ensure_local_preview_file(
                webpage_url,
                cookies_browser=cookies_browser,
                cookies_file=cookies_file,
                cancel_check=lambda: gen_id != self._filmstrip_gen_id,
            )
            if gen_id != self._filmstrip_gen_id:
                return
            if fallback_local:
                fb_tiles, fb_err = _extract_tiles_from_source(fallback_local, None)
                if fb_tiles and gen_id == self._filmstrip_gen_id:
                    self._post_ui(self._apply_filmstrip_tiles, gen_id, fb_tiles)
                    return
                if fb_err:
                    self._debug_log(
                        "FILMSTRIP_ERR",
                        f"gen#{gen_id} fallback кеш також не дав кадрів: {format_log_tail(fb_err)}",
                    )
        self._debug_log("FILMSTRIP_ERR", f"gen#{gen_id} не вдалося отримати жодного кадру розкадровки")

    def _apply_filmstrip_tiles(self, gen_id: int, tiles: list[Any]) -> None:
        if gen_id != self._filmstrip_gen_id:
            return
        self._debug_log("FILMSTRIP", f"gen#{gen_id} застосовано {len(tiles)} кадрів у таймлайн")
        self.timeline_canvas.set_tiles(tiles)
        Image, _ = _get_pil()
        if tiles and self._active_frame_ctk_img is None and Image is not None:
            try:
                first_pil = tiles[0].resize((160, 90), Image.Resampling.BILINEAR)
                self._active_frame_ctk_img = ctk.CTkImage(
                    light_image=first_pil,
                    dark_image=first_pil,
                    size=(160, 90),
                )
                self.active_frame_label.configure(
                    image=self._active_frame_ctk_img, text=""
                )
            except Exception:
                pass

    # ------------------------------------------------------------------
    # Попередній перегляд фрагмента через ffplay.exe («▶ Перегляд» / «⏹ Стоп»)
    # ------------------------------------------------------------------
    def _toggle_ffplay_preview(self) -> None:
        is_running = (
            self._is_preparing_ffplay
            or (self.ffplay_process is not None and self.ffplay_process.poll() is None)
            or (
                self.ffplay_pipe_process is not None
                and self.ffplay_pipe_process.poll() is None
            )
        )
        if is_running:
            self._stop_ffplay_preview()
            self._set_status("Попередній перегляд зупинено.", COLORS["text_muted"])
            return

        # Очищуємо залишкові процеси без зайвого інкременту _ffplay_req_id
        self._cleanup_ffplay_procs_and_ui()

        url = self.url_entry.get().strip()
        if not url:
            self._set_status("Вставте посилання для попереднього перегляду.", COLORS["warning"])
            return

        ffplay_exe = find_ffplay()
        if not ffplay_exe:
            self._set_status("Не знайдено ffplay.exe поруч із програмою або в PATH.", COLORS["danger"])
            return

        s_sec_raw = parse_timecode_to_seconds(self.clip_start_var.get().strip())
        e_sec_raw = parse_timecode_to_seconds(self.clip_end_var.get().strip())
        s_sec = max(0.0, float(s_sec_raw) if s_sec_raw is not None else 0.0)
        if e_sec_raw is None or e_sec_raw < s_sec + MIN_CLIP_DURATION_SEC:
            e_sec = (
                float(self.preview_duration)
                if self.preview_duration > s_sec + MIN_CLIP_DURATION_SEC
                else (s_sec + 30.0)
            )
            self._syncing_clip = True
            self.clip_end_var.set(format_clip_timecode(e_sec))
            self._syncing_clip = False
            self._sync_entries_to_timeline()
            self._update_clip_info_bar()
        else:
            e_sec = float(e_sec_raw)

        clip_dur = max(MIN_CLIP_DURATION_SEC, float(e_sec - s_sec))
        audio_only = is_audio_mode(self.mode_switch.get())

        self._ffplay_req_id += 1
        req_id = self._ffplay_req_id
        self._is_preparing_ffplay = True

        has_cached = (
            self.cached_stream_webpage_url == url
            and bool(self.cached_video_stream_url)
        )
        if has_cached:
            self.preview_clip_btn.configure(
                text="⏹ Стоп",
                fg_color=COLORS["danger"],
                hover_color=COLORS["danger_hover"],
            )
            self._set_status("Запуск точного попереднього перегляду фрагмента (ffplay)...", COLORS["text"])
        else:
            self.preview_clip_btn.configure(
                text="⏳ Підготовка...",
                fg_color=COLORS["warning_border"],
                hover_color=COLORS["danger"],
            )
            self._set_status("Підготовка прев'ю (отримання прямого потоку)...", COLORS["text"])

        cookies_browser = self.cookies_var.get()
        cookies_file = self.cookies_file_var.get()
        mute_requested = (not audio_only) and bool(self.mute_var.get())

        threading.Thread(
            target=self._run_ffplay_preview_worker,
            args=(
                req_id,
                ffplay_exe,
                url,
                s_sec,
                clip_dur,
                audio_only,
                cookies_browser,
                cookies_file,
                mute_requested,
            ),
            daemon=True,
        ).start()

    def _cleanup_ffplay_procs_and_ui(self) -> None:
        """Завершує активні процеси ffplay/ffmpeg-pipe та повертає кнопку «▶ Перегляд» без інкременту req_id."""
        self._is_preparing_ffplay = False
        proc = self.ffplay_process
        self.ffplay_process = None
        if proc is not None and proc.poll() is None:
            kill_process_tree(proc, non_blocking=True)
        pipe_proc = self.ffplay_pipe_process
        self.ffplay_pipe_process = None
        if pipe_proc is not None and pipe_proc.poll() is None:
            kill_process_tree(pipe_proc, non_blocking=True)
        if hasattr(self, "preview_clip_btn") and self.preview_clip_btn.winfo_exists():
            self.preview_clip_btn.configure(
                text="▶ Перегляд",
                fg_color=COLORS["secondary"],
                hover_color=COLORS["accent"],
            )

    def _finish_ffplay_preview_ui(self, req_id: int) -> None:
        """Оновлює UI після штатного завершення ffplay без зайвого інкременту _ffplay_req_id."""
        if req_id != self._ffplay_req_id:
            return
        self._cleanup_ffplay_procs_and_ui()

    def _stop_ffplay_preview(self) -> None:
        was_active = (
            self._is_preparing_ffplay
            or self.ffplay_process is not None
            or self.ffplay_pipe_process is not None
        )
        if was_active:
            self._ffplay_req_id += 1
        self._cleanup_ffplay_procs_and_ui()

    def _run_preview_subproc_with_timeout(
        self, cmd: list[str], timeout_sec: float = 25.0
    ) -> tuple[int, str, str]:
        """
        Запускає дочірній процес прев'ю з stdin=DEVNULL та жорстким сторожовим таймером,
        який вбиває все дерево процесів (taskkill /F /T) при таймауті, щоб communicate() ніколи не зависав.
        """
        proc: subprocess.Popen | None = None
        timer: threading.Timer | None = None
        timed_out = False

        def _on_timeout() -> None:
            nonlocal timed_out
            timed_out = True
            if proc is not None:
                kill_process_tree(proc, non_blocking=False)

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
            timer = threading.Timer(timeout_sec, _on_timeout)
            timer.daemon = True
            timer.start()
            out_str, err_str = proc.communicate()
            if timed_out:
                return -9, "", "Час очікування вичерпано (таймаут 30 с)."
            return int(proc.returncode or 0), out_str or "", err_str or ""
        except Exception as exc:
            if proc is not None and proc.poll() is None:
                kill_process_tree(proc, non_blocking=True)
            return -1, "", str(exc)
        finally:
            if timer is not None:
                timer.cancel()
            if proc is not None:
                self._unregister_preview_proc(proc)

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
                info = fetch_suno_track_info(
                    url,
                    ffprobe_exe=find_ffprobe(),
                    debug_log_fn=self._debug_log,
                )
                v_url, a_url, hdrs, is_comb = extract_preview_streams_and_headers(info)
                eff_v = v_url or a_url
                eff_a = a_url or v_url
                if eff_v or eff_a:
                    self.cached_stream_webpage_url = url
                    self.cached_video_stream_url = eff_v
                    self.cached_audio_stream_url = eff_a
                    self.cached_video_has_audio = bool(is_comb)
                    self.cached_http_headers = hdrs
                    return eff_v, eff_a, hdrs, bool(is_comb), ""
                return None, None, {}, False, "Не вдалося знайти аудіо/відео потік Suno."
            except Exception as exc:
                return None, None, {}, False, f"Помилка Suno: {exc}"

        ytdlp_exe = find_ytdlp_exe()
        if ytdlp_exe is None:
            return None, None, {}, False, "Не знайдено yt-dlp.exe."

        cookies_args = build_cookies_args(cookies_browser, cookies_file)
        impersonate_args: list[str] = []
        if is_tiktok_url(url):
            if self._impersonate_chrome_supported is None:
                self._impersonate_chrome_supported = check_impersonate_chrome_support(
                    ytdlp_exe
                )
            if self._impersonate_chrome_supported:
                impersonate_args = ["--impersonate", "chrome"]

        # 1. Швидке отримання прямого комбінованого потоку (відео + аудіо <= 720p) — не для TikTok, де потрібні cookies з JSON
        code_g, out_g, err_g = -1, "", ""
        if not is_tiktok_url(url):
            g_cmd = [
                str(ytdlp_exe),
                "--encoding",
                "utf-8",
                "-g",
                "-f",
                "b[height<=720][vcodec!=none][acodec!=none]/b[vcodec!=none][acodec!=none]/b",
                "--no-playlist",
                "--no-warnings",
            ]
            g_cmd.extend(build_js_runtime_args())
            g_cmd.extend(impersonate_args)
            g_cmd.extend(cookies_args)
            g_cmd.append(url)

            code_g, out_g, err_g = self._run_preview_subproc_with_timeout(
                g_cmd, timeout_sec=18.0
            )
            if code_g == 0 and out_g.strip():
                lines_g = [ln.strip() for ln in out_g.strip().splitlines() if ln.strip().startswith("http")]
                if lines_g:
                    direct = lines_g[0]
                    self.cached_stream_webpage_url = url
                    self.cached_video_stream_url = direct
                    self.cached_audio_stream_url = direct
                    self.cached_video_has_audio = True
                    return direct, direct, dict(self.cached_http_headers), True, ""

        # 2. Повний фолбек через --dump-single-json (отримує і роздільні потоки, і HTTP-заголовки + cookies)
        j_cmd = [
            str(ytdlp_exe),
            "--encoding",
            "utf-8",
            "--dump-single-json",
            "--no-playlist",
            "--no-warnings",
        ]
        j_cmd.extend(build_js_runtime_args())
        j_cmd.extend(impersonate_args)
        j_cmd.extend(cookies_args)
        j_cmd.append(url)

        code_j, out_j, err_j = self._run_preview_subproc_with_timeout(
            j_cmd, timeout_sec=25.0
        )
        if code_j == 0 and out_j.strip():
            for line in reversed(out_j.strip().splitlines()):
                line = line.strip()
                if line.startswith("{") and line.endswith("}"):
                    try:
                        info = json.loads(line)
                        v_url, a_url, hdrs, is_comb = extract_preview_streams_and_headers(info)
                        if v_url:
                            self.cached_stream_webpage_url = url
                            self.cached_video_stream_url = v_url
                            self.cached_audio_stream_url = a_url or v_url
                            self.cached_video_has_audio = is_comb
                            self.cached_http_headers = hdrs
                            return v_url, a_url or v_url, hdrs, is_comb, ""
                    except Exception:
                        continue

        combined_err = (err_j or err_g or "").strip()
        if is_chrome_cookie_lock_error(combined_err):
            return None, None, {}, False, CHROME_COOKIE_LOCK_HINT
        low_err = combined_err.lower()
        if "sign in" in low_err or "age" in low_err or "cookies" in low_err or "private" in low_err:
            return (
                None,
                None,
                {},
                False,
                "Для прев'ю цього відео потрібна авторизація (оберіть Cookies або cookies.txt у «Додатково ▾»).",
            )
        for ln in combined_err.splitlines():
            if "ERROR:" in ln:
                return None, None, {}, False, ln.split("ERROR:", 1)[1].strip()[:140]
        return (
            None,
            None,
            {},
            False,
            "Не вдалося отримати прямий потік для попереднього перегляду.",
        )

    def _mark_ffplay_playing_ui(self, req_id: int) -> None:
        if req_id != self._ffplay_req_id:
            return
        self._is_preparing_ffplay = False
        if hasattr(self, "preview_clip_btn") and self.preview_clip_btn.winfo_exists():
            self.preview_clip_btn.configure(
                text="⏹ Стоп",
                fg_color=COLORS["danger"],
                hover_color=COLORS["danger_hover"],
            )
        self._set_status("Відтворення прев'ю фрагмента у вікні ffplay...", COLORS["text"])

    def _run_ffplay_preview_worker(
        self,
        req_id: int,
        ffplay_exe: str,
        url: str,
        start_sec: float,
        clip_dur: float,
        audio_only: bool,
        cookies_browser: str = COOKIES_NONE,
        cookies_file: str = "",
        mute_requested: bool = False,
    ) -> None:
        start_sec = max(0.0, float(start_sec))
        clip_dur = max(MIN_CLIP_DURATION_SEC, float(clip_dur))
        self._debug_log(
            "PREVIEW",
            f"ffplay req#{req_id} старт (start={start_sec:.2f} с, dur={clip_dur:.2f} с, audio_only={audio_only})",
        )
        had_cached_before = (
            self.cached_stream_webpage_url == url
            and bool(self.cached_video_stream_url or self.cached_audio_stream_url)
        )
        local_media = normalize_local_media_path(url)
        if local_media is not None:
            has_vid = bool(
                (self.last_preview_info or {}).get(
                    "_local_has_video",
                    Path(local_media).suffix.lower() in LOCAL_VIDEO_EXTS,
                )
            )
            v_url = local_media if has_vid else None
            a_url = local_media
            headers = {}
            is_combined = has_vid
            err_reason = ""
            had_cached_before = False
        # Для TikTok одразу готуємо/перевикористовуємо локальний прев'ю-файл (обходить 403 TLS на CDN)
        elif is_tiktok_url(url):
            local_tt = self._ensure_local_preview_file(
                url,
                cookies_browser=cookies_browser,
                cookies_file=cookies_file,
                cancel_check=lambda: req_id != self._ffplay_req_id,
            )
            if req_id != self._ffplay_req_id:
                return
            if local_tt:
                v_url = local_tt
                a_url = local_tt
                headers = {}
                is_combined = True
                err_reason = ""
            else:
                v_url, a_url, headers, is_combined, err_reason = self._ensure_cached_stream_for_url(
                    url,
                    force_refresh=False,
                    cookies_browser=cookies_browser,
                    cookies_file=cookies_file,
                )
        else:
            v_url, a_url, headers, is_combined, err_reason = self._ensure_cached_stream_for_url(
                url,
                force_refresh=False,
                cookies_browser=cookies_browser,
                cookies_file=cookies_file,
            )
        if req_id != self._ffplay_req_id:
            return

        stream_url = a_url if audio_only else v_url
        if not stream_url:
            msg = err_reason or "Не вдалося отримати потік для попереднього перегляду."
            self._debug_log("PREVIEW_ERR", f"ffplay req#{req_id} немає потоку: {msg}")
            self._post_ui(lambda m=msg, rid=req_id: (
                    self._finish_ffplay_preview_ui(rid),
                    self._set_status(m, COLORS["danger"]),
                    self._log(f"✕ Прев'ю (ffplay): {m}"),
                ),
            )
            return

        self._post_ui(self._mark_ffplay_playing_ui, req_id)

        def _launch_once(
            cur_v_url: str | None,
            cur_a_url: str | None,
            cur_headers: dict[str, str],
            cur_is_comb: bool,
        ) -> tuple[int, str, float]:
            t0 = time.time()
            headers_arg = format_ffmpeg_headers_arg(cur_headers)
            ffmpeg_exe = self.ffmpeg_path or find_ffmpeg()

            target_stream = (cur_a_url or cur_v_url) if audio_only else cur_v_url
            if not target_stream:
                return -1, "Порожній URL потоку", 0.0

            # Для локальних файлів (кеш TikTok) або Suno не передаємо HTTP-заголовки
            play_input = target_stream
            is_local_input = os.path.isfile(target_stream)
            if not is_local_input and is_suno_url(url) and target_stream.startswith(("http://", "https://")):
                h = hashlib.sha1(target_stream.encode("utf-8", errors="ignore")).hexdigest()[:12]
                ext = ".m4a" if ".m4a" in target_stream.lower() else (".mp4" if ".mp4" in target_stream.lower() else ".mp3")
                cache_path = Path(tempfile.gettempdir()) / f"yoinkdl_suno_prev_{os.getpid()}_{h}{ext}"
                self._temp_preview_files.add(cache_path)
                if not cache_path.is_file() or cache_path.stat().st_size == 0:
                    try:
                        download_suno_url_to_file(
                            target_stream,
                            cache_path,
                            cancel_check=lambda: req_id != self._ffplay_req_id,
                            timeout=20.0,
                        )
                    except Exception as dl_exc:
                        self._debug_log("PREVIEW_ERR", f"Suno cache download failed: {dl_exc}")
                        cache_path.unlink(missing_ok=True)
                if cache_path.is_file() and cache_path.stat().st_size > 0:
                    play_input = str(cache_path)
                    is_local_input = True

            win_title = "YoinkDL — Прев'ю аудіо" if audio_only else "YoinkDL — Прев'ю"
            pre_ss = max(0.0, start_sec - 4.0)
            post_ss = max(0.0, start_sec - pre_ss)

            # Основний шлях (точність до кадру / мілісекунди): двоступеневий seek у ffmpeg.exe -> pipe:0 у ffplay.exe
            if ffmpeg_exe:
                need_mux_pipe = (
                    (not audio_only)
                    and (not mute_requested)
                    and (not cur_is_comb)
                    and bool(cur_a_url)
                    and (cur_a_url != cur_v_url)
                    and not is_local_input
                )
                ff_cmd: list[str] = [ffmpeg_exe, "-hide_banner", "-loglevel", "error"]
                if pre_ss > 0.001:
                    ff_cmd.extend(["-ss", f"{pre_ss:.3f}"])
                if headers_arg and not is_local_input:
                    ff_cmd.extend(["-headers", headers_arg])
                ff_cmd.extend(["-i", play_input])

                if need_mux_pipe and cur_a_url:
                    if pre_ss > 0.001:
                        ff_cmd.extend(["-ss", f"{pre_ss:.3f}"])
                    if headers_arg and not os.path.isfile(cur_a_url):
                        ff_cmd.extend(["-headers", headers_arg])
                    ff_cmd.extend(["-i", cur_a_url])

                if post_ss > 0.001:
                    ff_cmd.extend(["-ss", f"{post_ss:.3f}"])
                ff_cmd.extend(["-t", f"{clip_dur:.3f}"])

                if audio_only:
                    ff_cmd.extend(
                        [
                            "-vn",
                            "-ac",
                            "2",
                            "-ar",
                            "48000",
                            "-c:a",
                            "pcm_s16le",
                            "-f",
                            "wav",
                            "pipe:1",
                        ]
                    )
                    play_cmd = [
                        ffplay_exe,
                        "-hide_banner",
                        "-loglevel",
                        "error",
                        "-autoexit",
                        "-window_title",
                        win_title,
                        "-vn",
                        "-showmode",
                        "waves",
                        "-x",
                        "640",
                        "-y",
                        "200",
                        "-i",
                        "pipe:0",
                    ]
                else:
                    if need_mux_pipe and cur_a_url:
                        ff_cmd.extend(["-map", "0:v:0", "-map", "1:a:0?"])
                    elif mute_requested:
                        ff_cmd.extend(["-map", "0:v:0", "-an"])
                    else:
                        ff_cmd.extend(["-map", "0:v:0", "-map", "0:a:0?"])

                    ff_cmd.extend(
                        [
                            "-vf",
                            "scale='min(640,iw)':-2",
                            "-c:v",
                            "libx264",
                            "-preset",
                            "ultrafast",
                            "-tune",
                            "zerolatency",
                            "-crf",
                            "23",
                            "-pix_fmt",
                            "yuv420p",
                        ]
                    )
                    if not mute_requested:
                        ff_cmd.extend(["-c:a", "aac", "-b:a", "128k"])
                    ff_cmd.extend(["-f", "matroska", "pipe:1"])

                    play_cmd = [
                        ffplay_exe,
                        "-hide_banner",
                        "-loglevel",
                        "error",
                        "-autoexit",
                        "-window_title",
                        win_title,
                        "-x",
                        "640",
                        "-y",
                        "360",
                        "-i",
                        "pipe:0",
                    ]

                ff_proc: subprocess.Popen | None = None
                play_proc: subprocess.Popen | None = None
                ff_err_lines: list[str] = []

                def _drain_ff_err(pipe_stream: Any) -> None:
                    try:
                        for ln in pipe_stream:
                            s_ln = ln.strip()
                            if s_ln and len(ff_err_lines) < 12:
                                ff_err_lines.append(s_ln)
                    except Exception:
                        pass
                    finally:
                        try:
                            pipe_stream.close()
                        except Exception:
                            pass

                try:
                    ff_proc = subprocess.Popen(
                        ff_cmd,
                        stdin=subprocess.DEVNULL,
                        stdout=subprocess.PIPE,
                        stderr=subprocess.PIPE,
                        creationflags=CREATE_NO_WINDOW,
                    )
                    self.ffplay_pipe_process = ff_proc
                    if ff_proc.stderr is not None:
                        err_text_stream = io.TextIOWrapper(
                            ff_proc.stderr, encoding="utf-8", errors="replace"
                        )
                        threading.Thread(
                            target=_drain_ff_err, args=(err_text_stream,), daemon=True
                        ).start()

                    play_proc = subprocess.Popen(
                        play_cmd,
                        stdin=ff_proc.stdout,
                        stdout=subprocess.DEVNULL,
                        stderr=subprocess.PIPE,
                        text=True,
                        encoding="utf-8",
                        errors="replace",
                        creationflags=CREATE_NO_WINDOW,
                    )
                    if ff_proc.stdout is not None:
                        ff_proc.stdout.close()
                    self.ffplay_process = play_proc
                    _, play_err_txt = play_proc.communicate()
                    try:
                        ff_rc = ff_proc.wait(timeout=1.5)
                    except Exception:
                        kill_process_tree(ff_proc, non_blocking=True)
                        ff_rc = ff_proc.returncode or 0

                    play_rc = int(play_proc.returncode or 0)
                    ff_err_str = "\n".join(ff_err_lines).strip()
                    play_err_clean = (play_err_txt or "").strip()

                    # Якщо користувач просто закрив вікно ffplay вручну, ffmpeg отримує broken pipe — це не помилка
                    if play_rc == 0 and ff_rc != 0 and ff_err_str and "broken pipe" not in ff_err_str.lower():
                        # Якщо сам ffmpeg не зміг прочитати вхідний потік (наприклад 403), повертаємо помилку для фолбеку
                        if time.time() - t0 < 2.0 and ("403" in ff_err_str.lower() or "invalid data" in ff_err_str.lower() or "server returned" in ff_err_str.lower()):
                            return int(ff_rc), ff_err_str, time.time() - t0

                    eff_rc = play_rc if play_rc != 0 else (int(ff_rc) if (ff_rc != 0 and play_err_clean) else 0)
                    comb_err = (ff_err_str + "\n" + play_err_clean).strip()
                    if eff_rc != 0 and comb_err:
                        self._debug_log("PREVIEW_ERR", f"ffplay-pipe code={eff_rc}: {comb_err[:300]}")
                    return eff_rc, comb_err, time.time() - t0
                except Exception as exc:
                    self._debug_log("PREVIEW_ERR", f"ffplay-pipe exception: {exc}")
                    return -1, str(exc), time.time() - t0
                finally:
                    if play_proc is not None and play_proc.poll() is None:
                        kill_process_tree(play_proc, non_blocking=True)
                    if ff_proc is not None and ff_proc.poll() is None:
                        kill_process_tree(ff_proc, non_blocking=True)

            # Резервний шлях (якщо відсутній ffmpeg.exe, є лише ffplay.exe)
            cmd = [
                ffplay_exe,
                "-hide_banner",
                "-loglevel",
                "error",
                "-ss",
                f"{start_sec:.3f}",
                "-t",
                f"{clip_dur:.3f}",
                "-autoexit",
                "-window_title",
                win_title,
            ]
            if headers_arg and not is_local_input:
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
                    cmd,
                    stdin=subprocess.DEVNULL,
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.PIPE,
                    text=True,
                    encoding="utf-8",
                    errors="replace",
                    creationflags=CREATE_NO_WINDOW,
                )
                self.ffplay_process = proc
                _, err_txt = proc.communicate()
                rc = int(proc.returncode or 0)
                err_clean = (err_txt or "").strip()
                if rc != 0 and err_clean:
                    self._debug_log("PREVIEW_ERR", f"ffplay code={rc}: {err_clean[:300]}")
                return rc, err_clean, time.time() - t0
            except Exception as exc:
                self._debug_log("PREVIEW_ERR", f"ffplay exception: {exc}")
                return -1, str(exc), time.time() - t0
            finally:
                if proc is not None and proc.poll() is None:
                    kill_process_tree(proc, non_blocking=True)

        try:
            ret_code, err_out, elapsed = _launch_once(v_url, a_url, headers, is_combined)
            # Якщо використали кешоване посилання і воно протухло (403/помилка за < 2.5 с) — оновлюємо потік і пробуємо ще раз
            if (
                req_id == self._ffplay_req_id
                and ret_code != 0
                and had_cached_before
                and elapsed < 2.5
            ):
                self._post_ui(self._set_status,
                    "Оновлення прямого потоку для прев'ю...",
                    COLORS["text"],
                )
                v2, a2, h2, comb2, err2 = self._ensure_cached_stream_for_url(
                    url,
                    force_refresh=True,
                    cookies_browser=cookies_browser,
                    cookies_file=cookies_file,
                )
                if req_id != self._ffplay_req_id:
                    return
                if v2:
                    self._post_ui(self._mark_ffplay_playing_ui, req_id)
                    ret_code, err_out, elapsed = _launch_once(v2, a2, h2, comb2)
                elif err2:
                    err_out = err2

            # Якщо прямий потік все одно впав (наприклад 403 або помилка seek на CDN) — кешуємо локальний файл через yt-dlp.exe
            if (
                req_id == self._ffplay_req_id
                and ret_code != 0
                and local_media is None
                and not is_suno_url(url)
                and not (v_url and os.path.isfile(v_url))
            ):
                self._debug_log(
                    "PREVIEW",
                    f"ffplay req#{req_id} прямий потік впав (code={ret_code}) — fallback на локальний прев'ю-кеш",
                )
                self._post_ui(
                    self._set_status,
                    "Підготовка локального кешу прев'ю...",
                    COLORS["text"],
                )
                fb_local = self._ensure_local_preview_file(
                    url,
                    cookies_browser=cookies_browser,
                    cookies_file=cookies_file,
                    cancel_check=lambda: req_id != self._ffplay_req_id,
                )
                if req_id != self._ffplay_req_id:
                    return
                if fb_local:
                    self._post_ui(self._mark_ffplay_playing_ui, req_id)
                    ret_code, err_out, elapsed = _launch_once(fb_local, fb_local, {}, True)

            if req_id == self._ffplay_req_id:
                if ret_code == 0:
                    self._debug_log(
                        "PREVIEW",
                        f"ffplay req#{req_id} завершено успішно (code=0, playback={elapsed:.2f} с)",
                    )
                    self._post_ui(
                        self._set_status,
                        "Попередній перегляд фрагмента завершено.",
                        COLORS["text_muted"],
                    )
                elif err_out:
                    self._debug_log(
                        "PREVIEW_ERR",
                        f"ffplay req#{req_id} збій (code={ret_code}, audio_only={audio_only}): {format_log_tail(err_out)}",
                    )
                    low_e = err_out.lower()
                    if "403" in low_e or "forbidden" in low_e:
                        clean_msg = "Прев'ю недоступне: посилання потоку застаріло або потрібні Cookies у «Додатково ▾»."
                    else:
                        first_ln = err_out.splitlines()[-1].strip()[:130]
                        clean_msg = f"Помилка ffplay: {first_ln}"
                    self._post_ui(lambda m=clean_msg: (
                            self._set_status(m, COLORS["danger"]),
                            self._log(f"✕ {m}"),
                        ),
                    )
                else:
                    self._post_ui(self._set_status,
                        "Попередній перегляд фрагмента завершено.",
                        COLORS["text_muted"],
                    )
        finally:
            if req_id == self._ffplay_req_id:
                self._post_ui(self._finish_ffplay_preview_ui, req_id)

    # ------------------------------------------------------------------
    # Компактне прев'ю активного кадру (160x90 px)
    # ------------------------------------------------------------------
    def _schedule_frame_thumb_update(
        self,
        which: str,
        delay_ms: int = 80,
        explicit_sec: float | None = None,
    ) -> None:
        if not self.clip_var.get() or self.mode_switch.get() != MODE_VIDEO:
            return
        if self._thumb_debounce_after is not None:
            try:
                self.after_cancel(self._thumb_debounce_after)
            except Exception:
                pass
        self._thumb_debounce_after = self.after(
            delay_ms,
            lambda w=which, s=explicit_sec: self._trigger_frame_extraction(w, s),
        )

    def _trigger_frame_extraction(
        self, which: str, explicit_sec: float | None = None
    ) -> None:
        self._thumb_debounce_after = None
        if not self.clip_var.get() or self.mode_switch.get() != MODE_VIDEO:
            return

        Image, _ = _get_pil()
        ffmpeg_exe = self.ffmpeg_path or find_ffmpeg()
        if not ffmpeg_exe or Image is None:
            return

        stream_url = self.cached_video_stream_url
        if not stream_url:
            return

        if explicit_sec is not None:
            time_sec = max(0.0, round(float(explicit_sec), 1))
            tc_str = format_clip_timecode(time_sec)
        else:
            tc_str = (
                self.clip_start_var.get().strip()
                if which == "start"
                else self.clip_end_var.get().strip()
            )
            parsed = parse_timecode_to_seconds(tc_str)
            if parsed is None or parsed < 0:
                return
            time_sec = float(parsed)

        if self.preview_duration > 0.3 and time_sec >= self.preview_duration - 0.05:
            seek_sec = max(0.0, float(self.preview_duration) - 0.15)
        else:
            seek_sec = float(time_sec)

        prefix_lbl = (
            "Старт"
            if which == "start"
            else ("Фініш" if which == "end" else "Кадр")
        )
        caption_txt = f"{prefix_lbl} ({tc_str})"
        self.active_frame_caption.configure(text=caption_txt)

        self._thumb_req_id += 1
        req_id = self._thumb_req_id

        headers_copy = dict(self.cached_http_headers)
        webpage_url = str(self.cached_stream_webpage_url or self._last_inspected_url or "")
        cookies_browser = self.cookies_var.get()
        cookies_file = self.cookies_file_var.get()
        threading.Thread(
            target=self._extract_frame_worker,
            args=(
                req_id,
                seek_sec,
                caption_txt,
                ffmpeg_exe,
                stream_url,
                headers_copy,
                webpage_url,
                cookies_browser,
                cookies_file,
            ),
            daemon=True,
        ).start()

    def _extract_frame_worker(
        self,
        req_id: int,
        seek_sec: float,
        caption_txt: str,
        ffmpeg_exe: str,
        stream_url: str,
        headers: dict[str, str],
        webpage_url: str = "",
        cookies_browser: str = COOKIES_NONE,
        cookies_file: str = "",
    ) -> None:
        if req_id != self._thumb_req_id:
            return

        Image, _ = _get_pil()
        if Image is None:
            return

        def _grab_single(src_in: str, use_hdrs: str | None) -> Any:
            pre_ss = max(0.0, float(seek_sec) - 3.0)
            post_ss = max(0.0, float(seek_sec) - pre_ss)
            cmd = [ffmpeg_exe, "-hide_banner", "-loglevel", "error"]
            if pre_ss > 0.001:
                cmd.extend(["-ss", f"{pre_ss:.3f}"])
            if use_hdrs:
                cmd.extend(["-headers", use_hdrs])
            cmd.extend(["-i", src_in])
            if post_ss > 0.001:
                cmd.extend(["-ss", f"{post_ss:.3f}"])
            cmd.extend(
                [
                    "-frames:v",
                    "1",
                    "-vf",
                    "scale=320:180:force_original_aspect_ratio=decrease,pad=320:180:(ow-iw)/2:(oh-ih)/2",
                    "-f",
                    "image2pipe",
                    "-vcodec",
                    "mjpeg",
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
                if req_id != self._thumb_req_id:
                    return None
                if proc.returncode == 0 and out_bytes:
                    pil_img = Image.open(io.BytesIO(out_bytes)).convert("RGB")
                    return pil_img.resize((160, 90), Image.Resampling.LANCZOS)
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
                webpage_url,
                cookies_browser=cookies_browser,
                cookies_file=cookies_file,
                cancel_check=lambda: req_id != self._thumb_req_id,
            )
            if local_tt:
                target_src = local_tt

        is_local = os.path.isfile(target_src)
        hdrs_arg = None if is_local else format_ffmpeg_headers_arg(headers)
        pil_res = _grab_single(target_src, hdrs_arg)

        if pil_res is None and not is_local and webpage_url and not is_suno_url(webpage_url) and req_id == self._thumb_req_id:
            fb_local = self._ensure_local_preview_file(
                webpage_url,
                cookies_browser=cookies_browser,
                cookies_file=cookies_file,
                cancel_check=lambda: req_id != self._thumb_req_id,
            )
            if fb_local and req_id == self._thumb_req_id:
                pil_res = _grab_single(fb_local, None)

        if pil_res is not None and req_id == self._thumb_req_id:
            self._post_ui(
                self._apply_extracted_frame_thumb,
                req_id,
                caption_txt,
                pil_res,
            )

    def _apply_extracted_frame_thumb(
        self,
        req_id: int,
        caption_txt: str,
        pil_img: Any,
    ) -> None:
        if req_id != self._thumb_req_id or pil_img is None:
            return
        self.active_frame_caption.configure(text=caption_txt)
        self._active_frame_ctk_img = ctk.CTkImage(
            light_image=pil_img,
            dark_image=pil_img,
            size=(160, 90),
        )
        self.active_frame_label.configure(
            image=self._active_frame_ctk_img, text=""
        )

    # ------------------------------------------------------------------
    # Прев'ю посилання перед завантаженням (🔍 Перевірити) та збереження обкладинки
    # ------------------------------------------------------------------
    def _hide_preview_card(self) -> None:
        self.preview_card.pack_forget()

    def _save_video_thumbnail_to_folder(self) -> None:
        if not isinstance(self.last_preview_info, dict):
            self._set_status("Спочатку перевірте посилання («🔍 Перевірити»).", COLORS["warning"])
            return

        info = self.last_preview_info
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
                w = int(t.get("width") or 0)
                h = int(t.get("height") or 0)
                pref = int(t.get("preference") or 0)
                score = w * h + pref * 1000
                if score >= best_score:
                    best_score = score
                    best_t = u
            if best_t:
                thumb_url = best_t

        if not isinstance(thumb_url, str) or not thumb_url.startswith("http"):
            self._set_status("Обкладинка для цього посилання недоступна.", COLORS["warning"])
            return

        output_dir = self.output_dir_var.get().strip() or get_default_downloads_dir()
        os.makedirs(output_dir, exist_ok=True)

        raw_title = str(info.get("title") or "cover").strip()
        if self.clean_names_var.get():
            safe_stem = clean_title_string(raw_title)
        else:
            safe_stem = re.sub(r'[<>:"/\\|?*]', "_", raw_title).strip(" .")
        safe_stem = (safe_stem[:110] if safe_stem else "video") + "_cover"
        target_path = Path(output_dir) / f"{safe_stem}.jpg"

        self.save_thumb_btn.configure(text="⏳...", state="disabled")
        threading.Thread(
            target=self._download_cover_worker,
            args=(thumb_url, target_path),
            daemon=True,
        ).start()

    def _download_cover_worker(self, thumb_url: str, target_path: Path) -> None:
        try:
            req = urllib.request.Request(
                thumb_url,
                headers={"User-Agent": f"{APP_NAME}/{APP_VERSION}"},
            )
            with urllib.request.urlopen(req, timeout=12) as resp:
                raw_bytes = resp.read()

            Image, _ = _get_pil()
            if Image is not None:
                im = Image.open(io.BytesIO(raw_bytes)).convert("RGB")
                im.save(str(target_path), format="JPEG", quality=95)
            else:
                target_path.write_bytes(raw_bytes)

            self._post_ui(self._finish_save_cover, True, str(target_path))
        except Exception as exc:
            self._post_ui(self._finish_save_cover, False, str(exc))

    def _finish_save_cover(self, ok: bool, result_str: str) -> None:
        self.save_thumb_btn.configure(text="🖼 Обкладинка", state="normal")
        if ok:
            self._enable_post_download_file_buttons(result_str)
            fname = Path(result_str).name
            self._set_status(f"Обкладинку збережено: {fname}", COLORS["success"])
            self._log(f"🖼 Обкладинку збережено: {result_str}")
        else:
            self._set_status(f"Не вдалося зберегти обкладинку: {result_str}", COLORS["danger"])

    def _start_inspect_url(self, force: bool = False) -> None:
        if self.is_bootstrapping_ytdlp:
            return

        url = self.url_entry.get().strip()
        if not url:
            self._set_status("Вставте посилання або оберіть медіафайл для перевірки.", COLORS["warning"])
            self.url_entry.focus_set()
            return

        local_media = normalize_local_media_path(url)
        if local_media is not None and url != local_media:
            url = local_media
            self.url_entry.delete(0, "end")
            self.url_entry.insert(0, local_media)

        if not force and self.is_inspecting and self._currently_inspecting_url == url:
            return

        ytdlp_exe = find_ytdlp_exe()
        if ytdlp_exe is None and local_media is None:
            self.is_bootstrapping_ytdlp = True
            self._set_controls_busy(True, downloading=False)
            self._set_status("Завантаження yt-dlp.exe з GitHub...", COLORS["text"])
            threading.Thread(
                target=self._bootstrap_ytdlp_worker,
                args=(lambda: self._start_inspect_url(force=True),),
                daemon=True,
            ).start()
            return

        # Перед перевіркою кожного нового URL виконуємо повний скид попереднього стану
        # (_full_reset інкрементує _inspect_req_id та вбиває всі старі процеси прев'ю через taskkill /F /T)
        if self._ui_pump_after_id is None and not self._ui_closing:
            self._start_ui_queue_pump()
        self._full_reset(clear_url=False)
        self.clip_cb.configure(state="normal")
        self._check_url_for_timestamp()

        self._inspect_req_id += 1
        req_id = self._inspect_req_id
        self._debug_log(
            "INSPECT",
            f"req#{req_id} старт перевірки: {url}",
            also_ui=True,
        )

        self.is_inspecting = True
        self._currently_inspecting_url = url
        try:
            self.inspect_btn.configure(text="⏳ Пошук...", state="disabled")
            self._set_status("Отримання метаданих за посиланням...", COLORS["text"])

            self._clear_ctk_label_image(self.preview_thumb_label, "⏳")
            self.preview_title_label.configure(
                text="Завантаження інформації про медіа...",
                text_color=COLORS["text"],
            )
            self.preview_meta_label.configure(
                text="Зачекайте кілька секунд...",
                text_color=COLORS["text_muted"],
            )
            self.save_thumb_btn.grid_remove()
            self.preview_card.pack(side="top", fill="x", padx=16, pady=(0, 12))
            self._on_window_configure()

            cookies_browser = self.cookies_var.get()
            cookies_file = self.cookies_file_var.get()
            threading.Thread(
                target=self._inspect_url_worker,
                args=(
                    req_id,
                    ytdlp_exe,
                    url,
                    cookies_browser,
                    cookies_file,
                ),
                daemon=True,
            ).start()
        except Exception as exc:
            tb_str = traceback.format_exc().strip()
            self._debug_log("INSPECT_ERR", f"req#{req_id} помилка запуску потоку перевірки:\n{tb_str}")
            self._log(f"✕ Помилка запуску перевірки: {exc}")
            self._ensure_inspect_state_unlocked(req_id)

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
                self._debug_log(
                    "INSPECT",
                    f"req#{req_id} пропущено на старті воркера (актуальний req#{self._inspect_req_id})",
                )
                return

            local_media = normalize_local_media_path(url)
            if local_media is not None:
                self._debug_log(
                    "INSPECT",
                    f"req#{req_id} Локальний медіафайл — аналіз через ffprobe.exe (без yt-dlp.exe): {local_media}",
                )
                info_loc, thumb_loc, v_loc, a_loc, comb_loc = inspect_local_media_file(
                    local_media,
                    ffprobe_exe=find_ffprobe(),
                    ffmpeg_exe=self.ffmpeg_path or find_ffmpeg(),
                )
                if req_id == self._inspect_req_id:
                    self._post_ui(
                        self._finish_inspect_success,
                        req_id,
                        local_media,
                        info_loc,
                        thumb_loc,
                        v_loc,
                        a_loc,
                        {},
                        comb_loc,
                    )
                return

            assert ytdlp_exe is not None
            info: dict[str, Any] | None = None
            if is_direct_gallery_url(url):
                self._debug_log("INSPECT", f"req#{req_id} Фото/галерея URL (gallery-dl): {url}")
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
                    self._post_ui(
                        self._finish_inspect_success,
                        req_id,
                        url,
                        info_gal,
                        None,
                        None,
                        None,
                        {},
                        False,
                    )
                return
            if is_suno_url(url):
                self._debug_log(
                    "INSPECT",
                    f"req#{req_id} Suno URL — завантаження HTML-метаданих напряму (без yt-dlp.exe)",
                )
                t_start = time.time()
                try:
                    info = fetch_suno_track_info(
                        url,
                        ffprobe_exe=find_ffprobe(),
                        debug_log_fn=self._debug_log,
                    )
                except urllib.error.HTTPError as http_exc:
                    if req_id == self._inspect_req_id:
                        self._post_ui(
                            self._finish_inspect_error,
                            req_id,
                            f"Suno повернув HTTP {http_exc.code}. Перевірте, що трек публічний.",
                        )
                    return
                except Exception as suno_exc:
                    if req_id == self._inspect_req_id:
                        self._post_ui(
                            self._finish_inspect_error,
                            req_id,
                            f"Не вдалося отримати дані треку Suno: {suno_exc}",
                        )
                    return
                elapsed = time.time() - t_start
                self._debug_log(
                    "INSPECT",
                    f"req#{req_id} Suno метадані отримано ({elapsed:.2f} с): {str(info.get('title') or '')[:60]}",
                )
                if req_id != self._inspect_req_id:
                    self._debug_log("INSPECT", f"req#{req_id} скасовано (застарілий запит)")
                    return
            else:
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
                        self._impersonate_chrome_supported = check_impersonate_chrome_support(
                            ytdlp_exe
                        )
                    if self._impersonate_chrome_supported:
                        cmd.extend(["--impersonate", "chrome"])

                cmd.extend(build_cookies_args(cookies_browser, cookies_file))
                cmd.append(url)

                self._debug_log("INSPECT", f"req#{req_id} запуск yt-dlp.exe (--dump-single-json)")
                t_start = time.time()
                ret_code, out_str, err_str = self._run_preview_subproc_with_timeout(
                    cmd, timeout_sec=60.0
                )
                elapsed = time.time() - t_start
                self._debug_log(
                    "INSPECT",
                    f"req#{req_id} завершення yt-dlp.exe (code={ret_code}, {elapsed:.2f} с, stdout={len(out_str or '')} б)",
                )
                if req_id != self._inspect_req_id:
                    self._debug_log("INSPECT", f"req#{req_id} скасовано (застарілий запит)")
                    return

                if ret_code == -9:
                    self._debug_log("INSPECT_ERR", f"req#{req_id} таймаут 60 с для {url}")
                    self._post_ui(self._finish_inspect_error,
                        req_id,
                        "Час очікування вичерпано (60 с). Перевірте з'єднання або посилання.",
                    )
                    return

                if ret_code != 0 or not (out_str or "").strip():
                    err_text = (err_str or "").strip()
                    if should_fallback_to_gallery_dl(err_text or out_str or "", url):
                        self._debug_log(
                            "INSPECT",
                            f"req#{req_id} yt-dlp повідомив про фото/галерею — показ картки gallery-dl для {url}",
                        )
                        gal_title = derive_gallery_folder_name(url)
                        info_fb: dict[str, Any] = {
                            "id": gal_title,
                            "title": gal_title,
                            "uploader": "Фото-галерея / Зображення (gallery-dl)",
                            "duration": 0.0,
                            "webpage_url": url,
                            "_is_gallery": True,
                        }
                        if req_id == self._inspect_req_id:
                            self._post_ui(
                                self._finish_inspect_success,
                                req_id,
                                url,
                                info_fb,
                                None,
                                None,
                                None,
                                {},
                                False,
                            )
                        return
                    self._debug_log(
                        "INSPECT_ERR",
                        f"req#{req_id} збій перевірки (code={ret_code}, url={url}): {format_log_tail(err_text or out_str)}",
                    )
                    clean_err = humanize_ytdlp_error(err_text, url=url)
                    self._post_ui(self._finish_inspect_error, req_id, clean_err)
                    return

                for line in reversed(out_str.strip().splitlines()):
                    line = line.strip()
                    if line.startswith("{") and line.endswith("}"):
                        try:
                            info = json.loads(line)
                            break
                        except Exception:
                            continue

                if not isinstance(info, dict):
                    self._debug_log("INSPECT", f"req#{req_id} помилка парсингу JSON")
                    self._post_ui(self._finish_inspect_error,
                        req_id,
                        "Не вдалося розпізнати метадані з відповіді сайту.",
                    )
                    return

                self._debug_log(
                    "INSPECT",
                    f"req#{req_id} JSON розпарсено: {str(info.get('title') or '')[:60]}",
                )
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
                        thumb_url,
                        headers={"User-Agent": f"{APP_NAME}/{APP_VERSION}"},
                    )
                    with urllib.request.urlopen(req, timeout=7) as resp:
                        raw_bytes = resp.read()
                    if req_id == self._inspect_req_id:
                        im = Image.open(io.BytesIO(raw_bytes)).convert("RGB")
                        im.thumbnail((224, 128), Image.Resampling.LANCZOS)
                        pil_thumb = im
                except Exception:
                    pil_thumb = None

            if req_id == self._inspect_req_id:
                self._debug_log("INSPECT", f"req#{req_id} передача результату в UI-чергу")
                self._post_ui(self._finish_inspect_success,
                    req_id,
                    url,
                    info,
                    pil_thumb,
                    v_url,
                    a_url,
                    hdrs,
                    is_comb,
                )
        except Exception as exc:
            tb_str = traceback.format_exc().strip()
            self._debug_log("INSPECT_ERR", f"req#{req_id} виняток у воркері:\n{tb_str}")
            if req_id == self._inspect_req_id:
                self._post_ui(self._finish_inspect_error,
                    req_id,
                    f"Помилка обробки метаданих: {exc}",
                )
        finally:
            if req_id == self._inspect_req_id:
                self._post_ui(self._ensure_inspect_state_unlocked, req_id)

    def _finish_inspect_error(self, req_id: int, error_msg: str) -> None:
        if req_id != self._inspect_req_id:
            return
        self.is_inspecting = False
        self._currently_inspecting_url = None
        self.inspect_btn.configure(text="🔍 Перевірити", state="normal")
        self.last_preview_info = None
        self._clear_ctk_label_image(self.preview_thumb_label, "⚠")
        self._preview_thumb_img = None
        self.save_thumb_btn.grid_remove()
        self.preview_title_label.configure(
            text="Помилка перевірки посилання",
            text_color=COLORS["danger"],
        )
        self.preview_meta_label.configure(
            text=error_msg,
            text_color=COLORS["warning"],
        )
        self._set_status(error_msg, COLORS["warning"])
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
        self.inspect_btn.configure(text="🔍 Перевірити", state="normal")
        self._debug_log("INSPECT", f"req#{req_id} UI оновлено, кнопка «Перевірити» активна")
        self.last_preview_info = info

        has_thumb = bool(
            (isinstance(info.get("thumbnail"), str) and info["thumbnail"].startswith("http"))
            or (isinstance(info.get("thumbnails"), list) and info["thumbnails"])
        )
        if has_thumb:
            self.save_thumb_btn.grid(row=1, column=0, columnspan=2, sticky="e")
        else:
            self.save_thumb_btn.grid_remove()

        self.cached_stream_webpage_url = inspected_url
        self.cached_video_stream_url = v_url
        self.cached_audio_stream_url = a_url or v_url
        self.cached_video_has_audio = is_combined
        self.cached_http_headers = hdrs

        title = str(info.get("title") or "Без назви").strip()
        title_display = title if len(title) <= 82 else title[:79] + "..."

        uploader = str(
            info.get("uploader")
            or info.get("channel")
            or info.get("artist")
            or info.get("creator")
            or "Невідомий автор"
        ).strip()

        duration_raw = info.get("duration")
        duration_sec = float(duration_raw) if isinstance(duration_raw, (int, float)) and duration_raw > 0 else 0.0
        dur_str = format_duration(duration_sec) if duration_sec > 0 else "Прямий ефір / ∞"

        is_gallery = bool(info.get("_is_gallery"))
        is_local_file = bool(info.get("_is_local_file"))
        local_audio_only = is_local_file and not bool(info.get("_local_has_video"))
        if local_audio_only and self.mode_switch.get() != MODE_AUDIO:
            self.mode_switch.set(MODE_AUDIO)
            self._on_mode_changed(MODE_AUDIO)

        mode = self.mode_switch.get()
        quality = self.quality_var.get()
        if is_gallery:
            dur_str = "Фото-пост / Галерея"
            size_str = "Зображення"
            if self.clip_var.get():
                self._syncing_clip = True
                self.clip_var.set(False)
                self.clip_frame.pack_forget()
                self._syncing_clip = False
                self._sync_dynamic_panels_host()
            self.clip_cb.configure(state="disabled")
        else:
            size_str = estimate_media_size_str(
                info,
                mode=mode,
                quality=quality,
                mute_audio=bool(self.mute_var.get()),
                audio_quality=self.audio_quality_var.get(),
            )

        if pil_thumb is not None:
            self._preview_thumb_img = ctk.CTkImage(
                light_image=pil_thumb,
                dark_image=pil_thumb,
                size=(112, 64),
            )
            self.preview_thumb_label.configure(image=self._preview_thumb_img, text="")
        else:
            fallback_icon = "🎵" if local_audio_only else ("🖼" if info.get("_is_gallery") else "🎬")
            self._clear_ctk_label_image(self.preview_thumb_label, fallback_icon)
            self._preview_thumb_img = None

        self.preview_title_label.configure(
            text=title_display, text_color=COLORS["text"]
        )
        self.preview_meta_label.configure(
            text=f"👤 {uploader}   ·   ⏱ {dur_str}   ·   💾 {size_str}",
            text_color=COLORS["text_muted"],
        )

        self._configure_clip_sliders_for_duration(duration_sec)
        if not is_local_file:
            self._check_url_for_timestamp()
        self._update_clip_info_bar()

        if v_url:
            self._start_filmstrip_generation(info, v_url, hdrs, duration_sec)
        else:
            self._filmstrip_gen_id += 1
            self.timeline_canvas.set_tiles([])

        if self.clip_var.get() and self.mode_switch.get() == MODE_VIDEO and v_url:
            self._schedule_frame_thumb_update("start", delay_ms=40)

        self._set_status("Інформацію про медіа успішно отримано.", COLORS["success"])

    def _refresh_preview_size_estimate(self) -> None:
        if not isinstance(self.last_preview_info, dict):
            return
        info = self.last_preview_info
        uploader = str(
            info.get("uploader")
            or info.get("channel")
            or info.get("artist")
            or info.get("creator")
            or "Невідомий автор"
        ).strip()
        duration_raw = info.get("duration")
        duration_sec = float(duration_raw) if isinstance(duration_raw, (int, float)) and duration_raw > 0 else 0.0
        dur_str = format_duration(duration_sec) if duration_sec > 0 else "Прямий ефір / ∞"

        mode = self.mode_switch.get()
        quality = self.quality_var.get()
        size_str = estimate_media_size_str(
            info,
            mode=mode,
            quality=quality,
            mute_audio=bool(self.mute_var.get()),
            audio_quality=self.audio_quality_var.get(),
        )

        self.preview_meta_label.configure(
            text=f"👤 {uploader}   ·   ⏱ {dur_str}   ·   💾 {size_str}",
            text_color=COLORS["text_muted"],
        )

    # ------------------------------------------------------------------
    # Перевірка FFmpeg / FFplay та автозавантаження yt-dlp.exe
    # ------------------------------------------------------------------
    def _check_ffmpeg_on_startup(self) -> None:
        self.ffmpeg_path = find_ffmpeg()
        self.ffplay_path = find_ffplay()
        ffprobe_path = find_ffprobe()
        if self.ffmpeg_path:
            self.ffmpeg_badge.configure(
                text="FFmpeg ✓",
                fg_color=COLORS["success_bg"],
                text_color=COLORS["success"],
            )
            self.ffmpeg_banner.pack_forget()
            self._log(f"FFmpeg знайдено: {self.ffmpeg_path}")
            if ffprobe_path:
                self._log(f"FFprobe знайдено: {ffprobe_path}")
            if self.ffplay_path:
                self._log(f"FFplay знайдено: {self.ffplay_path}")
            deno_path = find_deno_exe()
            if deno_path:
                self._log(f"JS-рушій YouTube (deno.exe): {deno_path}")
            self._start_hw_encoder_probe()
        else:
            self.ffmpeg_badge.configure(
                text="FFmpeg ✗",
                fg_color=COLORS["warning_bg"],
                text_color=COLORS["warning"],
            )
            self.ffmpeg_banner.pack(
                side="top", fill="x", padx=self._last_side_pad, pady=(0, 8), after=self.header
            )
            self._log(
                f"УВАГА: FFmpeg не знайдено. Встановіть командою: {WINGET_FFMPEG_CMD}"
            )

    def _recheck_ffmpeg(self) -> None:
        self._check_ffmpeg_on_startup()
        if self.ffmpeg_path:
            self._set_status("FFmpeg успішно знайдено!", COLORS["success"])
        else:
            self._set_status(
                "FFmpeg досі не знайдено. Після встановлення може знадобитися перезапуск.",
                COLORS["warning"],
            )

    def _start_hw_encoder_probe(
        self, force: bool = False, announce_toggle: bool = False
    ) -> None:
        if not force and self._hw_probe_started:
            return
        ffmpeg_exe = self.ffmpeg_path or find_ffmpeg()
        if not ffmpeg_exe:
            if announce_toggle:
                self._log(
                    "Апаратний GPU не знайдено (FFmpeg відсутній), буде використано CPU libx264"
                )
            return
        self.ffmpeg_path = ffmpeg_exe
        self._hw_probe_started = True

        def _worker() -> None:
            enc = detect_ffmpeg_hw_encoder(ffmpeg_exe, debug_log_fn=self._debug_log)
            self._detected_hw_encoder = enc
            if announce_toggle:
                if enc != "libx264":
                    self._post_ui(
                        self._log,
                        f"Апаратне прискорення GPU увімкнено ({enc})",
                    )
                else:
                    self._post_ui(
                        self._log,
                        "Апаратний GPU не знайдено, буде використано CPU libx264",
                    )
            else:
                label_map = {
                    "h264_nvenc": "NVIDIA NVENC (h264_nvenc)",
                    "h264_qsv": "Intel QuickSync (h264_qsv)",
                    "h264_amf": "AMD AMF (h264_amf)",
                    "libx264": "CPU (libx264 — апаратний GPU не знайдено)",
                }
                self._post_ui(
                    self._log,
                    f"Апаратне прискорення FFmpeg: {label_map.get(enc, enc)}",
                )

        threading.Thread(target=_worker, daemon=True).start()

    def _on_gpu_accel_toggled(self) -> None:
        enabled = bool(self.gpu_accel_var.get())
        if enabled:
            enc = self._detected_hw_encoder
            if enc and enc != "libx264":
                self._log(f"Апаратне прискорення GPU увімкнено ({enc})")
            else:
                self._log("Перевірка доступних GPU-кодеків FFmpeg...")
                self._start_hw_encoder_probe(force=True, announce_toggle=True)
        else:
            self._log(
                "Апаратне прискорення GPU вимкнено (буде використано CPU libx264)"
            )

    def _get_active_video_encoder(self, use_gpu: bool) -> str:
        if not use_gpu:
            return "libx264"
        if self._detected_hw_encoder is None and self.ffmpeg_path:
            self._detected_hw_encoder = detect_ffmpeg_hw_encoder(
                self.ffmpeg_path, debug_log_fn=self._debug_log
            )
        return self._detected_hw_encoder or "libx264"

    def _copy_ffmpeg_cmd(self) -> None:
        self.clipboard_clear()
        self.clipboard_append(WINGET_FFMPEG_CMD)
        self.copy_cmd_btn.configure(text="Скопійовано ✓")
        self.after(2000, lambda: self.copy_cmd_btn.configure(text="Копіювати"))

    def _ensure_ytdlp_on_startup(self) -> None:
        ytdlp_exe = find_ytdlp_exe()
        if ytdlp_exe is not None:
            self._log(f"yt-dlp.exe знайдено: {ytdlp_exe}")
            return

        self._log("yt-dlp.exe не знайдено поруч із програмою — завантаження з GitHub Releases...")
        self.is_bootstrapping_ytdlp = True
        self._set_controls_busy(True, downloading=False)
        self._set_status("Завантаження yt-dlp.exe з GitHub...", COLORS["text"])
        self.stats_label.configure(text="0%")
        self.progress_bar.set(0)
        threading.Thread(
            target=self._bootstrap_ytdlp_worker, args=(None,), daemon=True
        ).start()

    def _download_ytdlp_binary(self) -> tuple[bool, str]:
        target = get_ytdlp_exe_path()
        tmp_target = target.with_suffix(".exe.tmp")
        req = urllib.request.Request(
            YTDLP_RELEASE_URL,
            headers={"User-Agent": f"{APP_NAME}/{APP_VERSION}"},
        )
        try:
            with urllib.request.urlopen(req, timeout=60) as resp:
                total_header = resp.headers.get("Content-Length")
                total_bytes = int(total_header) if total_header and total_header.isdigit() else 0
                downloaded = 0
                chunk_size = 65536
                with open(tmp_target, "wb") as out:
                    while True:
                        chunk = resp.read(chunk_size)
                        if not chunk:
                            break
                        out.write(chunk)
                        downloaded += len(chunk)
                        if total_bytes > 0:
                            frac = min(1.0, downloaded / total_bytes)
                            mb_done = downloaded / (1024 * 1024)
                            mb_total = total_bytes / (1024 * 1024)
                            self._post_ui(self._update_bootstrap_progress,
                                frac,
                                f"{frac * 100:.0f}% · {mb_done:.1f}/{mb_total:.1f} MB",
                            )
            os.replace(tmp_target, target)
            self._impersonate_chrome_supported = None
            return True, f"yt-dlp.exe успішно завантажено ({target.name})"
        except urllib.error.URLError as exc:
            if tmp_target.exists():
                tmp_target.unlink(missing_ok=True)
            return False, f"Помилка мережі при завантаженні yt-dlp.exe: {exc.reason}"
        except Exception as exc:
            if tmp_target.exists():
                tmp_target.unlink(missing_ok=True)
            return False, f"Не вдалося завантажити yt-dlp.exe: {exc}"

    def _update_bootstrap_progress(self, fraction: float, label: str) -> None:
        self._set_indeterminate(False)
        self.progress_bar.set(fraction)
        self.stats_label.configure(text=label)

    def _bootstrap_ytdlp_worker(self, on_success_callback) -> None:
        ok, msg = self._download_ytdlp_binary()
        self._post_ui(self._finish_bootstrap_ytdlp, ok, msg, on_success_callback)

    def _finish_bootstrap_ytdlp(self, ok: bool, msg: str, on_success_callback) -> None:
        self.is_bootstrapping_ytdlp = False
        self._set_indeterminate(False)
        self._set_controls_busy(False, downloading=False)

        if ok:
            self.progress_bar.set(1.0)
            self.stats_label.configure(text="Готово")
            self._set_status(msg, COLORS["success"])
            self._log(f"✓ {msg}")
            if on_success_callback is not None:
                on_success_callback()
        else:
            self.progress_bar.set(0)
            self.stats_label.configure(text="Помилка")
            self._set_status("Не вдалося завантажити yt-dlp.exe.", COLORS["danger"])
            self._log(f"✕ {msg}")

    # ------------------------------------------------------------------
    # Допоміжні дії інтерфейсу, Показати файл, Копіювати, Telegram та Історія
    # ------------------------------------------------------------------
    def _on_mode_changed(self, value: str) -> None:
        is_video = value == MODE_VIDEO
        busy = self.is_downloading or self.is_updating or self.is_bootstrapping_ytdlp
        if is_video:
            self.quality_label.configure(
                text="Якість відео:", text_color=COLORS["text"]
            )
            self.quality_menu.configure(
                values=QUALITY_OPTIONS,
                variable=self.quality_var,
                width=118,
                state="disabled" if busy else "normal",
            )
            self.quality_menu.set(self.quality_var.get())
            self.mode_hint_label.configure(
                text="✓ Метадані, обкладинка та Faststart для Telegram"
            )
            self.mute_cb.grid(row=0, column=6, sticky="w", padx=(0, 4))
            self.mute_help_badge.grid(row=0, column=7, sticky="w")
        else:
            self.quality_label.configure(
                text="Якість аудіо:", text_color=COLORS["text"]
            )
            self.quality_menu.configure(
                values=AUDIO_QUALITY_OPTIONS,
                variable=self.audio_quality_var,
                width=155,
                state="disabled" if busy else "normal",
            )
            self.quality_menu.set(self.audio_quality_var.get())
            self.mode_hint_label.configure(text="✓ Метадані та обкладинка")
            self.mute_cb.grid_remove()
            self.mute_help_badge.grid_remove()

        if not busy:
            self.timeline_quality_slider.configure(
                state="normal" if is_video else "disabled"
            )
            self.mute_cb.configure(state="normal" if is_video else "disabled")
            self.clip_mode_switch.configure(state="normal" if is_video else "disabled")

        self._update_cut_precision_badge()
        self._update_clip_thumbs_visibility()
        if is_video and self.clip_var.get() and self.cached_video_stream_url:
            self._schedule_frame_thumb_update("start", delay_ms=40)
        self._refresh_preview_size_estimate()
        self._update_clip_info_bar()
        self._save_config()

    def _paste_from_clipboard(self) -> None:
        try:
            text = self.clipboard_get().strip()
        except tk.TclError:
            self._set_status("Буфер обміну порожній або не містить тексту.", COLORS["warning"])
            return
        if text:
            self.url_entry.delete(0, "end")
            self.url_entry.insert(0, text)
            self._set_status("Посилання вставлено з буфера обміну.", COLORS["text_muted"])
            self._on_url_pasted()

    def _choose_directory(self) -> None:
        current = self.output_dir_var.get().strip()
        initial = current if os.path.isdir(current) else get_default_downloads_dir()
        chosen = filedialog.askdirectory(
            title="Оберіть папку для збереження", initialdir=initial
        )
        if chosen:
            self.output_dir_var.set(chosen)

    def _open_output_dir(self) -> None:
        path = self.output_dir_var.get().strip()
        if not path:
            return
        os.makedirs(path, exist_ok=True)
        if sys.platform == "win32":
            os.startfile(path)
        else:
            subprocess.Popen(["xdg-open", path])

    def _enable_post_download_file_buttons(self, filepath: str) -> None:
        self.last_downloaded_file = filepath
        for btn in (self.show_file_btn, self.copy_file_btn):
            btn.configure(
                state="normal",
                fg_color=COLORS["secondary"],
                text_color=COLORS["text"],
            )
        self.telegram_btn.configure(
            state="normal",
            image=self._tg_icon_active,
            fg_color=COLORS["telegram"],
            hover_color=COLORS["telegram_hover"],
            text_color=COLORS["text"],
        )

    def _disable_post_download_file_buttons(self) -> None:
        for btn in (self.show_file_btn, self.copy_file_btn):
            btn.configure(
                state="disabled",
                fg_color=COLORS["secondary"],
                text_color=COLORS["text_muted"],
            )
        self.telegram_btn.configure(
            state="disabled",
            image=self._tg_icon_disabled,
            fg_color=COLORS["secondary"],
            text_color=COLORS["text_muted"],
        )

    def _show_file_in_explorer(self) -> None:
        if not self.last_downloaded_file:
            return
        norm_path = os.path.normpath(self.last_downloaded_file)
        if not os.path.exists(norm_path):
            self._set_status("Файл більше не існує за цим шляхом.", COLORS["warning"])
            self._disable_post_download_file_buttons()
            return
        if sys.platform == "win32":
            subprocess.Popen(f'explorer /select,"{norm_path}"')
        else:
            subprocess.Popen(["xdg-open", str(Path(norm_path).parent)])

    def _copy_last_file_to_clipboard(self) -> None:
        if not self.last_downloaded_file or not os.path.isfile(self.last_downloaded_file):
            self._set_status("Файл не знайдено на диску.", COLORS["warning"])
            self._disable_post_download_file_buttons()
            return
        ok = copy_file_to_clipboard_cf_hdrop(self.last_downloaded_file)
        if ok:
            fname = Path(self.last_downloaded_file).name
            self._set_status(
                f"Файл «{fname}» скопійовано в буфер (вставте через Ctrl+V).",
                COLORS["success"],
            )
            self.copy_file_btn.configure(text="✓ Скопійовано")
            self.after(2000, lambda: self.copy_file_btn.configure(text="📋 Копіювати"))
        else:
            self._set_status("Не вдалося скопіювати файл у буфер обміну.", COLORS["danger"])

    def _send_last_file_to_telegram(self) -> None:
        if not self.last_downloaded_file or not os.path.isfile(self.last_downloaded_file):
            self._set_status("Файл не знайдено на диску.", COLORS["warning"])
            self._disable_post_download_file_buttons()
            return

        ok = copy_file_to_clipboard_cf_hdrop(self.last_downloaded_file)
        if not ok:
            self._set_status("Не вдалося скопіювати файл у буфер обміну.", COLORS["danger"])
            return

        focused = focus_telegram_window()
        if focused:
            self._set_status(
                "Файл скопійовано! Вікно Telegram активовано — натисніть Ctrl+V.",
                COLORS["success"],
            )
        else:
            self._set_status(
                "Файл скопійовано. Відкрийте Telegram і натисніть Ctrl+V.",
                COLORS["warning"],
            )

    def _open_history_window(self) -> None:
        if self.history_window is not None and self.history_window.winfo_exists():
            self.history_window.focus_force()
            self.history_window.lift()
            return

        win = ctk.CTkToplevel(self)
        win.title(f"{APP_NAME} — Історія завантажень")
        win.geometry("640x450")
        win.minsize(540, 340)
        win.configure(fg_color=COLORS["bg"])
        win.transient(self)
        self.history_window = win

        win.grid_columnconfigure(0, weight=1)
        win.grid_rowconfigure(1, weight=1)

        top_bar = ctk.CTkFrame(win, fg_color="transparent")
        top_bar.grid(row=0, column=0, sticky="ew", padx=16, pady=(14, 8))
        top_bar.grid_columnconfigure(0, weight=1)

        ctk.CTkLabel(
            top_bar,
            text=f"Останні завантаження ({len(self.history_items)}/{MAX_HISTORY_ITEMS})",
            font=ctk.CTkFont(family="Segoe UI", size=15, weight="bold"),
            text_color=COLORS["text"],
        ).grid(row=0, column=0, sticky="w")

        ctk.CTkButton(
            top_bar,
            text="Очистити історію",
            font=ctk.CTkFont(family="Segoe UI", size=12, weight="bold"),
            fg_color=COLORS["secondary"],
            hover_color=COLORS["secondary_hover"],
            width=130,
            height=30,
            corner_radius=8,
            command=lambda: self._clear_history_and_refresh(win),
        ).grid(row=0, column=1, sticky="e")

        scroll = ctk.CTkScrollableFrame(
            win,
            fg_color=COLORS["card"],
            border_color=COLORS["card_border"],
            border_width=1,
            corner_radius=10,
        )
        scroll.grid(row=1, column=0, sticky="nsew", padx=16, pady=(0, 16))
        scroll.grid_columnconfigure(0, weight=1)

        if not self.history_items:
            ctk.CTkLabel(
                scroll,
                text="Історія завантажень порожня.",
                font=ctk.CTkFont(family="Segoe UI", size=13),
                text_color=COLORS["text_muted"],
            ).grid(row=0, column=0, pady=40)
            return

        for idx, item in enumerate(self.history_items):
            row_card = ctk.CTkFrame(
                scroll,
                fg_color=COLORS["input_bg"],
                border_color=COLORS["card_border"],
                border_width=1,
                corner_radius=8,
            )
            row_card.grid(row=idx, column=0, sticky="ew", padx=6, pady=4)
            row_card.grid_columnconfigure(0, weight=1)

            title = str(item.get("title") or item.get("url") or "Без назви")
            url = str(item.get("url") or "")
            fmt = str(item.get("format") or "")
            dt = str(item.get("date") or "")

            info_lbl = ctk.CTkLabel(
                row_card,
                text=title if len(title) <= 68 else title[:65] + "...",
                font=ctk.CTkFont(family="Segoe UI", size=12, weight="bold"),
                text_color=COLORS["text"],
                anchor="w",
            )
            info_lbl.grid(row=0, column=0, sticky="ew", padx=10, pady=(6, 0))

            sub_lbl = ctk.CTkLabel(
                row_card,
                text=f"{fmt}   ·   {dt}   ·   {url if len(url) <= 55 else url[:52] + '...'}",
                font=ctk.CTkFont(family="Segoe UI", size=11),
                text_color=COLORS["text_muted"],
                anchor="w",
            )
            sub_lbl.grid(row=1, column=0, sticky="ew", padx=10, pady=(0, 6))

            use_btn = ctk.CTkButton(
                row_card,
                text="Підставити URL",
                font=ctk.CTkFont(family="Segoe UI", size=11, weight="bold"),
                fg_color=COLORS["secondary"],
                hover_color=COLORS["accent"],
                width=115,
                height=28,
                corner_radius=6,
                command=lambda u=url: self._select_url_from_history(u),
            )
            use_btn.grid(row=0, column=1, rowspan=2, padx=10, pady=6)

            for widget in (row_card, info_lbl, sub_lbl):
                widget.bind(
                    "<Button-1>",
                    lambda _e, u=url: self._select_url_from_history(u),
                )

    def _select_url_from_history(self, url: str) -> None:
        if not url:
            return
        self.url_entry.delete(0, "end")
        self.url_entry.insert(0, url)
        self._set_status("Посилання підставлено з історії.", COLORS["text"])
        if self.history_window is not None and self.history_window.winfo_exists():
            self.history_window.destroy()
        self._on_url_pasted()

    def _clear_history_and_refresh(self, win: ctk.CTkToplevel) -> None:
        self.history_items.clear()
        self._save_history()
        win.destroy()
        self._open_history_window()

    def _log(self, message: str) -> None:
        self.log_box.configure(state="normal")
        self.log_box.insert("end", message + "\n")
        self.log_box.see("end")
        self.log_box.configure(state="disabled")
        if self._log_collapsed and is_log_error_message(message):
            if not self._log_has_unread_error:
                self._log_has_unread_error = True
                self._update_log_toggle_button_style()

    def _set_status(self, text: str, color: str | None = None) -> None:
        self.status_label.configure(
            text=text, text_color=color or COLORS["text_muted"]
        )

    def _set_indeterminate(self, active: bool) -> None:
        if active and not self._indeterminate_active:
            self._indeterminate_active = True
            self.progress_bar.configure(mode="indeterminate")
            self.progress_bar.start()
        elif not active and self._indeterminate_active:
            self._indeterminate_active = False
            self.progress_bar.stop()
            self.progress_bar.configure(mode="determinate")

    def _set_controls_busy(self, busy: bool, downloading: bool = False) -> None:
        state = "disabled" if busy else "normal"
        self.dir_entry.configure(state=state)
        self.browse_btn.configure(state=state)
        self.local_file_btn.configure(state=state)
        self.download_btn.configure(state=state)
        self.update_btn.configure(state=state)
        self.run_queue_btn.configure(state=state)
        self.quality_menu.configure(state=state)
        if not busy and not self.is_inspecting:
            self.inspect_btn.configure(text="🔍 Перевірити", state="normal")

        if downloading:
            self.download_btn.configure(text="Завантаження...")
            self.cancel_btn.grid(row=0, column=2, padx=(8, 0))
        else:
            self.download_btn.configure(text="Завантажити")
            self.cancel_btn.grid_forget()

    # ------------------------------------------------------------------
    # Черга завантажень
    # ------------------------------------------------------------------
    def _make_task_from_current_ui(self, url: str) -> QueueItem:
        self._queue_id_counter += 1
        title = ""
        if (
            isinstance(self.last_preview_info, dict)
            and self._last_inspected_url == url
        ):
            title = str(self.last_preview_info.get("title") or "")
        return QueueItem(
            item_id=self._queue_id_counter,
            url=url,
            title=title,
            mode=self.mode_switch.get(),
            quality=self.quality_var.get(),
            audio_quality=self.audio_quality_var.get(),
            mute_audio=bool(self.mute_var.get()),
            output_dir=self.output_dir_var.get().strip() or get_default_downloads_dir(),
            allow_overwrite=bool(self.overwrite_var.get()),
            allow_playlist=bool(self.playlist_var.get()),
            clip_enabled=bool(self.clip_var.get()),
            clip_start=self.clip_start_var.get().strip(),
            clip_end=self.clip_end_var.get().strip(),
            clip_output_mode=self.clip_output_var.get(),
            cookies_browser=self.cookies_var.get(),
            cookies_file=self.cookies_file_var.get().strip(),
            sponsorblock=bool(self.sponsorblock_var.get()),
            gpu_accel=bool(self.gpu_accel_var.get()),
            fast_cut=bool(self.fast_cut_var.get()),
            filename_template=self.template_var.get(),
            speed_limit=self.speed_limit_var.get(),
            clean_filenames=bool(self.clean_names_var.get()),
            status=QUEUE_WAITING,
        )

    def _update_queue_tab_counter(self) -> None:
        self.tab_queue_btn.configure(text=f"📥 Черга ({len(self.download_queue)})")
        if self.download_queue:
            self.queue_empty_label.grid_remove()
        else:
            self.queue_empty_label.grid(row=0, column=0, pady=24)

    def _add_current_to_queue(self) -> None:
        url = self.url_entry.get().strip()
        if not url:
            self._set_status("Вставте посилання, щоб додати його в чергу.", COLORS["warning"])
            self.url_entry.focus_set()
            return

        if self.clip_var.get() and not self._validate_clip_range():
            return

        item = self._make_task_from_current_ui(url)
        self.download_queue.append(item)
        self._render_queue_item_row(item)
        self._update_queue_tab_counter()

        self._full_reset(clear_url=True)
        self._switch_bottom_tab("queue")
        self._set_status(
            f"Додано в чергу ({len(self.download_queue)}). Натисніть «Завантажити» або «▶ Запустити чергу».",
            COLORS["text"],
        )

    def _format_task_badge(self, item: QueueItem) -> str:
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

    def _render_queue_item_row(self, item: QueueItem) -> None:
        row_frame = ctk.CTkFrame(
            self.queue_scroll,
            fg_color=COLORS["card"],
            border_color=COLORS["card_border"],
            border_width=1,
            corner_radius=8,
        )
        row_frame.grid(
            row=len(self.download_queue),
            column=0,
            sticky="ew",
            padx=4,
            pady=3,
        )
        row_frame.grid_columnconfigure(0, weight=1)

        fmt_short = self._format_task_badge(item)
        display_text = item.title or item.url
        if len(display_text) > 55:
            display_text = display_text[:52] + "..."

        title_lbl = ctk.CTkLabel(
            row_frame,
            text=f"{display_text}   ({fmt_short})",
            font=ctk.CTkFont(family="Segoe UI", size=12),
            text_color=COLORS["text"],
            anchor="w",
        )
        title_lbl.grid(row=0, column=0, sticky="ew", padx=10, pady=6)

        status_lbl = ctk.CTkLabel(
            row_frame,
            text=item.status,
            font=ctk.CTkFont(family="Segoe UI", size=11, weight="bold"),
            text_color=COLORS["text_muted"],
            width=125,
            anchor="e",
        )
        status_lbl.grid(row=0, column=1, padx=(6, 6), pady=6)

        del_btn = ctk.CTkButton(
            row_frame,
            text="✕",
            width=26,
            height=26,
            corner_radius=6,
            fg_color=COLORS["secondary"],
            hover_color=COLORS["danger"],
            font=ctk.CTkFont(size=12, weight="bold"),
            command=lambda iid=item.item_id: self._remove_queue_item(iid),
        )
        del_btn.grid(row=0, column=2, padx=(0, 8), pady=6)

        item.row_frame = row_frame
        item.status_label = status_lbl
        item.title_label = title_lbl

    def _set_queue_item_status(self, item: QueueItem, status: str) -> None:
        item.status = status
        if item.status_label is None or not item.status_label.winfo_exists():
            return
        color = COLORS["text_muted"]
        if status.startswith(QUEUE_RUNNING):
            color = COLORS["accent"]
        elif status == QUEUE_DONE:
            color = COLORS["success"]
        elif status == QUEUE_ERROR:
            color = COLORS["danger"]
        item.status_label.configure(text=status, text_color=color)

    def _remove_queue_item(self, item_id: int) -> None:
        for idx, it in enumerate(self.download_queue):
            if it.item_id == item_id:
                if it.status.startswith(QUEUE_RUNNING):
                    self._set_status(
                        "Неможливо видалити елемент, який зараз завантажується.",
                        COLORS["warning"],
                    )
                    return
                if it.row_frame is not None and it.row_frame.winfo_exists():
                    it.row_frame.destroy()
                self.download_queue.pop(idx)
                break
        self._update_queue_tab_counter()

    def _clear_queue(self) -> None:
        remaining = []
        for it in self.download_queue:
            if it.status.startswith(QUEUE_RUNNING):
                remaining.append(it)
            else:
                if it.row_frame is not None and it.row_frame.winfo_exists():
                    it.row_frame.destroy()
        self.download_queue = remaining
        self._update_queue_tab_counter()

    def _start_queue_processing(self) -> None:
        if self.is_downloading or self.is_updating or self.is_bootstrapping_ytdlp:
            return
        waiting = [it for it in self.download_queue if it.status == QUEUE_WAITING]
        if not waiting:
            self._set_status("У черзі немає елементів зі статусом «Очікує».", COLORS["warning"])
            return
        self._start_download(run_queue_only=True)

    # ------------------------------------------------------------------
    # Завантаження відео / аудіо, GIF-кліпів, стиснення ≤ 10 МБ та ThreadPoolExecutor черги
    # ------------------------------------------------------------------
    def _validate_clip_range(self) -> bool:
        s_str = self.clip_start_var.get().strip()
        e_str = self.clip_end_var.get().strip()
        s_sec = parse_timecode_to_seconds(s_str)
        e_sec = parse_timecode_to_seconds(e_str)
        if s_sec is None or e_sec is None or s_sec < 0 or e_sec < 0:
            self._set_status(
                "Некоректний формат часу фрагмента (використовуйте ХХ:СС, ХХ:СС.д або ГГ:ХХ:СС.д).",
                COLORS["warning"],
            )
            return False
        if self.preview_duration > 0 and e_sec > self.preview_duration + 0.5:
            e_sec = float(self.preview_duration)
            self._syncing_clip = True
            self.clip_end_var.set(format_clip_timecode(e_sec))
            self._syncing_clip = False
        min_allowed = min(MIN_CLIP_DURATION_SEC, float(self.preview_duration)) if self.preview_duration > 0 else MIN_CLIP_DURATION_SEC
        if e_sec - s_sec < min_allowed - 1e-6:
            self._set_status(
                f"Тривалість фрагмента має бути не меншою за {min_allowed:.1f} с («Кінець» > «Початок»).",
                COLORS["warning"],
            )
            return False
        return True

    def _start_download(self, run_queue_only: bool = False) -> None:
        if self.is_downloading or self.is_updating or self.is_bootstrapping_ytdlp:
            return

        self._stop_ffplay_preview()

        url = self.url_entry.get().strip()
        waiting_items = [
            it for it in self.download_queue if it.status == QUEUE_WAITING
        ]

        if not run_queue_only and not url and waiting_items:
            run_queue_only = True

        if not run_queue_only and not url:
            self._set_status("Вставте посилання або додайте елементи в чергу.", COLORS["warning"])
            self.url_entry.focus_set()
            return

        if not run_queue_only and self.clip_var.get() and not self._validate_clip_range():
            return

        local_direct = normalize_local_media_path(url) if (not run_queue_only and url) else None
        if local_direct is not None and url != local_direct:
            url = local_direct
            self.url_entry.delete(0, "end")
            self.url_entry.insert(0, local_direct)

        all_tasks_local = (
            (run_queue_only or local_direct is not None)
            and all(normalize_local_media_path(it.url) is not None for it in waiting_items)
            and (local_direct is not None or bool(waiting_items))
        )

        ytdlp_exe = find_ytdlp_exe()
        if ytdlp_exe is None and not all_tasks_local:
            self.is_bootstrapping_ytdlp = True
            self._set_controls_busy(True, downloading=False)
            self._set_status("Завантаження yt-dlp.exe з GitHub...", COLORS["text"])
            self._log("yt-dlp.exe відсутній — автоматичне завантаження перед стартом...")
            threading.Thread(
                target=self._bootstrap_ytdlp_worker,
                args=(lambda: self._start_download(run_queue_only=run_queue_only),),
                daemon=True,
            ).start()
            return
        if ytdlp_exe is None:
            ytdlp_exe = get_ytdlp_exe_path()

        if not self.ffmpeg_path:
            self.ffmpeg_path = find_ffmpeg()
            if self.ffmpeg_path:
                self._check_ffmpeg_on_startup()

        if not self.ffmpeg_path:
            proceed = self._ask_confirm(
                title="FFmpeg не знайдено",
                message=(
                    "FFmpeg не знайдено в системі. Без нього конвертація аудіо, "
                    "об'єднання відео й аудіо в MP4, створення GIF-кліпів та вшивання обкладинки можуть завершитися помилкою.\n\n"
                    f"Встановіть його командою:\n{WINGET_FFMPEG_CMD}\n\n"
                    "Спробувати завантажити все одно?"
                ),
                confirm_text="Так, продовжити",
                cancel_text="Скасувати",
                danger=False,
                icon_emoji="⚠",
            )
            if not proceed:
                return

        direct_task: QueueItem | None = None
        if not run_queue_only and url:
            output_dir = self.output_dir_var.get().strip() or get_default_downloads_dir()
            self.output_dir_var.set(output_dir)
            try:
                os.makedirs(output_dir, exist_ok=True)
            except OSError as exc:
                self._set_status(f"Не вдалося створити папку: {exc}", COLORS["danger"])
                return
            direct_task = self._make_task_from_current_ui(url)

        # Зупиняємо будь-які фонові процеси прев'ю / розкадровки / перевірки, щоб вони не конкурували з завантаженням
        self._inspect_req_id += 1
        self._filmstrip_gen_id += 1
        self._thumb_req_id += 1
        self._kill_all_preview_processes()
        self.is_inspecting = False
        self._currently_inspecting_url = None
        self.inspect_btn.configure(text="🔍 Перевірити", state="normal")

        try:
            parallel_workers = max(1, min(3, int(self.parallel_var.get())))
        except ValueError:
            parallel_workers = 1
        auto_copy_enabled = bool(self.auto_copy_var.get())

        self.is_downloading = True
        self.cancel_requested = False
        self.cancel_event.clear()
        self._playlist_current_idx = 0
        self._playlist_total_count = 0
        self._current_download_filename = ""
        self._set_controls_busy(True, downloading=True)
        self.stats_label.configure(text="0%")
        self.progress_bar.set(0)
        self._set_indeterminate(True)

        threading.Thread(
            target=self._download_orchestrator_worker,
            args=(ytdlp_exe, direct_task, parallel_workers, auto_copy_enabled),
            daemon=True,
        ).start()

    def _build_ytdlp_command(
        self,
        ytdlp_exe: Path,
        task: QueueItem,
        use_impersonate_chrome: bool,
        embed_thumbnail: bool = True,
    ) -> list[str]:
        tmpl_str = TEMPLATE_MAP.get(task.filename_template, "%(title).180B.%(ext)s")
        if (
            task.clip_enabled
            and task.clip_start
            and task.clip_end
            and not task.allow_playlist
        ):
            clip_tag = format_clip_filename_tag(task.clip_start, task.clip_end)
            tmpl_str = tmpl_str.replace(".180B", ".150B").replace(".150B", ".140B")
            if tmpl_str.endswith(".%(ext)s"):
                tmpl_str = tmpl_str[: -len(".%(ext)s")] + f"{clip_tag}.%(ext)s"
        output_template = os.path.join(task.output_dir, tmpl_str)
        audio_only = is_audio_mode(task.mode)

        cmd = [
            str(ytdlp_exe),
            "--encoding",
            "utf-8",
            "--progress",
            "--newline",
            "--no-colors",
            "--windows-filenames",
            "--no-simulate",
            "--print",
            "before_dl:YOINK_TARGET_FILE|%(filename)s",
            "--print",
            "after_move:YOINK_FINAL_FILE|%(filepath)s",
            "--embed-metadata",
        ]
        if embed_thumbnail:
            cmd.extend(
                [
                    "--embed-thumbnail",
                    "--convert-thumbnails",
                    "jpg",
                ]
            )
        cmd.extend(
            [
                "--concurrent-fragments",
                "4",
                "--retries",
                "5",
                "--fragment-retries",
                "5",
                "--progress-template",
                (
                    "download:YOINK_PROGRESS|"
                    "%(progress._percent_str)s|"
                    "%(progress._speed_str)s|"
                    "%(progress._eta_str)s"
                ),
                "-o",
                output_template,
            ]
        )
        cmd.extend(build_js_runtime_args())

        if task.allow_playlist:
            cmd.append("--ignore-errors")
        else:
            cmd.append("--no-playlist")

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
            cmd.extend(
                [
                    "--no-embed-chapters",
                    "--download-sections",
                    f"*{task.clip_start}-{task.clip_end}",
                ]
            )
            use_fast_copy_cut = (
                task.fast_cut
                and task.clip_output_mode == CLIP_OUT_MP4
                and not audio_only
            )
            if not use_fast_copy_cut:
                cmd.append("--force-keyframes-at-cuts")

        cmd.extend(build_cookies_args(task.cookies_browser, task.cookies_file))

        if task.sponsorblock:
            cmd.extend(["--sponsorblock-remove", "sponsor,selfpromo"])

        if audio_only:
            eff_aq = task.audio_quality
            if task.mode == MODE_AUDIO_M4A:
                eff_aq = AUDIO_Q_M4A
            elif task.mode == MODE_AUDIO_MP3 and eff_aq not in AUDIO_QUALITY_OPTIONS:
                eff_aq = AUDIO_Q_MP3_320

            if eff_aq == AUDIO_Q_M4A:
                cmd.extend(
                    [
                        "-f",
                        "ba[ext=m4a]/ba",
                        "-x",
                        "--audio-format",
                        "m4a",
                    ]
                )
            elif eff_aq == AUDIO_Q_MP3_192:
                cmd.extend(
                    [
                        "-x",
                        "--audio-format",
                        "mp3",
                        "--audio-quality",
                        "192K",
                    ]
                )
            else:
                cmd.extend(
                    [
                        "-x",
                        "--audio-format",
                        "mp3",
                        "--audio-quality",
                        "320K",
                    ]
                )
        else:
            max_h = QUALITY_HEIGHT_MAP.get(task.quality)
            if task.mute_audio:
                if max_h is not None:
                    fmt = f"bv*[height<={max_h}]/b[height<={max_h}]/bv*/b"
                else:
                    fmt = "bv*/b"
            else:
                if max_h is not None:
                    fmt = f"bv*[height<={max_h}]+ba/b[height<={max_h}]/bv*+ba/b"
                else:
                    fmt = "bv*+ba/b"

            pp_arg = (
                "Merger+ffmpeg:-an -movflags +faststart"
                if task.mute_audio
                else "Merger+ffmpeg:-movflags +faststart"
            )
            cmd.extend(
                [
                    "-f",
                    fmt,
                    "-S",
                    "vcodec:h264,ext:mp4:m4a",
                    "--merge-output-format",
                    "mp4",
                    "--postprocessor-args",
                    pp_arg,
                ]
            )

        cmd.append(task.url)
        return cmd

    def _download_orchestrator_worker(
        self,
        ytdlp_exe: Path,
        direct_task: QueueItem | None,
        max_workers: int = 1,
        auto_copy_enabled: bool = False,
    ) -> None:
        import concurrent.futures

        last_success = False
        last_msg = "Завантаження завершено успішно!"
        last_already_exists = False
        self._last_download_warning = ""
        self._last_download_err_badge = ""
        max_workers = max(1, min(3, int(max_workers)))

        try:
            if direct_task is not None and not (
                self.cancel_requested or self.cancel_event.is_set()
            ):
                ok, msg, already_ex = self._execute_single_task(
                    ytdlp_exe,
                    direct_task,
                    is_queued=False,
                    auto_copy_enabled=auto_copy_enabled,
                )
                last_success, last_msg, last_already_exists = ok, msg, already_ex

            while not (self.cancel_requested or self.cancel_event.is_set()):
                waiting = [
                    it for it in self.download_queue if it.status == QUEUE_WAITING
                ]
                if not waiting:
                    break

                def _run_queued_item(q_item: QueueItem) -> tuple[bool, str, bool, bool]:
                    if (
                        self.cancel_requested
                        or self.cancel_event.is_set()
                        or q_item not in self.download_queue
                    ):
                        return False, "Скасовано.", False, True
                    q_item.status = QUEUE_RUNNING
                    self._post_ui(self._set_queue_item_status, q_item, QUEUE_RUNNING)
                    ok_i, msg_i, ex_i = self._execute_single_task(
                        ytdlp_exe,
                        q_item,
                        True,
                        auto_copy_enabled,
                    )
                    return ok_i, msg_i, ex_i, False

                executor = concurrent.futures.ThreadPoolExecutor(
                    max_workers=max_workers
                )
                try:
                    future_to_item = {
                        executor.submit(_run_queued_item, it): it
                        for it in waiting
                    }
                    for future in concurrent.futures.as_completed(future_to_item):
                        item = future_to_item[future]
                        if self.cancel_requested or self.cancel_event.is_set():
                            for pending_fut, pending_item in future_to_item.items():
                                pending_fut.cancel()
                                if pending_item.status.startswith(QUEUE_RUNNING):
                                    pending_item.status = QUEUE_WAITING
                                    self._post_ui(
                                        self._set_queue_item_status,
                                        pending_item,
                                        QUEUE_WAITING,
                                    )
                            break
                        try:
                            ok, msg, already_ex, skipped = future.result()
                        except Exception as exc:
                            ok, msg, already_ex, skipped = False, str(exc), False, False

                        if skipped:
                            continue

                        if self.cancel_requested or self.cancel_event.is_set():
                            item.status = QUEUE_WAITING
                            self._post_ui(
                                self._set_queue_item_status, item, QUEUE_WAITING
                            )
                            break

                        final_q_status = QUEUE_DONE if ok else QUEUE_ERROR
                        item.status = final_q_status
                        self._post_ui(
                            self._set_queue_item_status,
                            item,
                            final_q_status,
                        )
                        last_success, last_msg, last_already_exists = (
                            ok,
                            msg,
                            already_ex,
                        )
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
            self._post_ui(
                self._finish_download,
                last_success,
                last_msg,
                last_already_exists,
                getattr(self, "_last_download_warning", ""),
                getattr(self, "_last_download_err_badge", ""),
            )

    def _register_proc(self, proc: subprocess.Popen) -> None:
        with self._proc_lock:
            self.current_process = proc
            self.active_processes.add(proc)

    def _unregister_proc(self, proc: subprocess.Popen) -> None:
        with self._proc_lock:
            self.active_processes.discard(proc)
            if self.current_process is proc:
                self.current_process = (
                    next(iter(self.active_processes))
                    if self.active_processes
                    else None
                )

    def _execute_suno_task(
        self,
        task: QueueItem,
        is_queued: bool,
        auto_copy_enabled: bool = False,
    ) -> tuple[bool, str, bool]:
        """Завантаження публічного треку Suno (повний трек або фрагмент) через ffmpeg.exe з обкладинкою та метаданими."""
        os.makedirs(task.output_dir, exist_ok=True)
        self._session_output_dirs.add(task.output_dir)
        self._last_download_warning = ""
        self._last_download_err_badge = ""

        ffmpeg_exe = self.ffmpeg_path or find_ffmpeg()
        if not ffmpeg_exe:
            return False, "Для завантаження треків Suno потрібен FFmpeg.", False

        prefix = "[Черга] " if is_queued else ""
        self._post_ui(self._set_indeterminate, True)
        self._post_ui(self._set_status, "Отримання метаданих треку Suno...", COLORS["text"])
        self._post_ui(self._log, "─" * 56)
        self._post_ui(self._log, f"{prefix}Старт (Suno): {task.url}")

        info: dict[str, Any] | None = None
        if (
            isinstance(self.last_preview_info, dict)
            and self.last_preview_info.get("_yoink_source") == "suno"
            and (
                self._last_inspected_url == task.url
                or self.last_preview_info.get("webpage_url") == task.url
            )
        ):
            info = self.last_preview_info
        else:
            try:
                info = fetch_suno_track_info(
                    task.url,
                    ffprobe_exe=find_ffprobe(),
                    debug_log_fn=self._debug_log,
                )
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

        audio_only = is_audio_mode(task.mode)
        if not audio_only and not video_url:
            audio_only = True
            self._post_ui(
                self._log,
                "ℹ Suno: відеопотік недоступний для цього треку — зберігаю аудіо з обкладинкою та метаданими.",
            )

        if audio_only and not audio_url:
            if video_url:
                audio_url = video_url
            else:
                return False, "Не знайдено аудіопотік Suno.", False

        # Формуємо безпечну назву файлу
        if task.filename_template == TEMPLATE_AUTHOR_TITLE and uploader:
            raw_base = f"{uploader} - {title}"
        elif task.filename_template == TEMPLATE_DATE_TITLE:
            raw_base = f"{datetime.now().strftime('%Y%m%d')} - {title}"
        else:
            raw_base = title
        safe_base = re.sub(r'[<>:"/\\|?*\x00-\x1f]+', "_", raw_base).strip(" .") or "Suno_Track"
        safe_base = safe_base[:160]

        eff_aq = task.audio_quality
        if task.mode == MODE_AUDIO_M4A:
            eff_aq = AUDIO_Q_M4A
        elif eff_aq not in AUDIO_QUALITY_OPTIONS:
            eff_aq = AUDIO_Q_MP3_320

        if audio_only:
            out_ext = ".m4a" if eff_aq == AUDIO_Q_M4A else ".mp3"
            mode_desc = f"{MODE_AUDIO} ({eff_aq})"
        else:
            out_ext = ".mp4"
            mode_desc = f"{task.mode} (Suno MP4)"
            if task.mute_audio:
                mode_desc += " · Без звуку 🔇"

        clip_start_sec: float | None = None
        clip_dur_sec: float | None = None
        if task.clip_enabled and task.clip_start and task.clip_end:
            s_val = parse_timecode_to_seconds(task.clip_start)
            e_val = parse_timecode_to_seconds(task.clip_end)
            if s_val is not None and e_val is not None and e_val > s_val:
                clip_start_sec = float(s_val)
                clip_dur_sec = float(e_val - s_val)
                mode_desc += f" · Кліп: {task.clip_start}-{task.clip_end}"
                clip_tag = format_clip_filename_tag(task.clip_start, task.clip_end)
                safe_base = f"{safe_base[:140]}{clip_tag}"

        self._post_ui(self._log, f"Режим: {mode_desc}")

        out_path = Path(task.output_dir) / f"{safe_base}{out_ext}"
        if out_path.is_file() and not task.allow_overwrite:
            self._post_ui(self._enable_post_download_file_buttons, str(out_path))
            return (
                True,
                "Файл уже існує в папці (увімкніть перезапис, щоб завантажити знову)",
                True,
            )

        uid_tag = f"{os.getpid()}_{threading.get_ident()}_{int(time.time() * 1000)}"
        tmp_out = out_path.with_name(f"{out_path.stem}.{uid_tag}.temp{out_ext}")
        local_src: Path | None = None
        cover_tmp: Path | None = None

        src_url = audio_url if audio_only else video_url
        target_dur = clip_dur_sec if (clip_dur_sec and clip_dur_sec > 0) else total_dur

        # 1. Завантажуємо медіа-джерело Suno у локальний тимчасовий файл через Python urllib
        #    (із User-Agent та Referer: https://suno.com/), щоб уникнути 403 у HTTP-клієнті FFmpeg.
        if src_url.startswith(("http://", "https://")):
            src_ext = ".m4a" if ".m4a" in src_url.lower() else (".mp4" if ".mp4" in src_url.lower() else ".mp3")
            local_src = Path(task.output_dir) / f".suno_src_{uid_tag}{src_ext}"
            self._post_ui(self._set_status, f"Завантаження потоку Suno: {title[:44]}...", COLORS["text"])
            self._post_ui(self._log, f"[Suno] Завантаження джерела: {src_url}")

            def _dl_prog(dl_bytes: int, tot_bytes: int) -> None:
                if tot_bytes > 0:
                    pct = min(65.0, dl_bytes / tot_bytes * 65.0)
                    self._post_ui(
                        self._handle_progress_line,
                        f"YOINK_PROGRESS|{pct:.1f}%|HTTP|—",
                        task if is_queued else None,
                    )

            dl_ok = False
            dl_err = ""
            for cand_u in ([src_url, video_url] if (audio_only and video_url and video_url != src_url) else [src_url]):
                if not cand_u:
                    continue
                try:
                    dl_ok = download_suno_url_to_file(
                        cand_u,
                        local_src,
                        cancel_check=lambda: self.cancel_requested or self.cancel_event.is_set(),
                        progress_cb=_dl_prog,
                    )
                    if dl_ok:
                        src_url = cand_u
                        break
                except Exception as exc:
                    dl_err = str(exc)
                    self._debug_log("SUNO_DL", f"Помилка завантаження {cand_u}: {exc}")
                    continue

            if self.cancel_requested or self.cancel_event.is_set():
                if local_src.exists():
                    local_src.unlink(missing_ok=True)
                return False, "Скасовано. Тимчасові файли видалено.", False

            if not dl_ok:
                if local_src.exists():
                    local_src.unlink(missing_ok=True)
                return False, f"Не вдалося завантажити потік Suno: {dl_err or 'порожня відповідь'}", False

            ffmpeg_input = str(local_src)
        else:
            ffmpeg_input = src_url

        # 2. Обкладинка (og:image) → тимчасовий RGB JPEG через Pillow (якщо недоступна — зберігаємо без неї)
        if thumb_url.startswith("http"):
            raw_cover_tmp = Path(task.output_dir) / f".suno_cover_raw_{uid_tag}.img"
            try:
                if download_suno_url_to_file(thumb_url, raw_cover_tmp, timeout=10.0):
                    cover_tmp = Path(task.output_dir) / f".suno_cover_{uid_tag}.jpg"
                    Image, _ = _get_pil()
                    if Image is not None:
                        with Image.open(raw_cover_tmp) as im_cov:
                            im_cov.convert("RGB").save(cover_tmp, format="JPEG", quality=92)
                    else:
                        os.replace(raw_cover_tmp, cover_tmp)
            except Exception as cov_exc:
                self._debug_log("SUNO_COVER", f"Обкладинку пропущено: {cov_exc}")
                cover_tmp = None
            finally:
                if raw_cover_tmp.exists():
                    raw_cover_tmp.unlink(missing_ok=True)

        # 3. Збірка команди FFmpeg: точний seek застосовується ЛИШЕ до медіа-входу, НЕ до обкладинки (1:v:0)!
        cmd: list[str] = [
            ffmpeg_exe,
            "-y",
            "-hide_banner",
            "-loglevel",
            "error",
        ]
        has_clip = (clip_start_sec is not None and clip_start_sec > 0) or (
            clip_dur_sec is not None and clip_dur_sec > 0
        )
        eff_start = float(clip_start_sec or 0.0)
        pre_ss_suno = max(0.0, eff_start - 4.0) if has_clip else 0.0
        post_ss_suno = max(0.0, eff_start - pre_ss_suno) if has_clip else 0.0

        if not audio_only and task.clip_enabled and task.fast_cut:
            if eff_start > 0.001:
                cmd.extend(["-ss", f"{eff_start:.3f}"])
            if clip_dur_sec is not None and clip_dur_sec > 0:
                cmd.extend(["-t", f"{clip_dur_sec:.3f}"])
            cmd.extend(["-i", ffmpeg_input])
        else:
            if pre_ss_suno > 0.001:
                cmd.extend(["-ss", f"{pre_ss_suno:.3f}"])
            cmd.extend(["-i", ffmpeg_input])

        has_cover = cover_tmp is not None and cover_tmp.is_file()
        if audio_only:
            if has_cover:
                cmd.extend(["-i", str(cover_tmp)])
                cmd.extend(
                    [
                        "-map",
                        "0:a:0",
                        "-map",
                        "1:v:0",
                        "-c:v",
                        "mjpeg",
                        "-disposition:v:0",
                        "attached_pic",
                    ]
                )
            else:
                cmd.extend(["-map", "0:a:0"])

            if has_clip:
                atrim_parts = [f"start={post_ss_suno:.3f}"]
                if clip_dur_sec is not None and clip_dur_sec > 0:
                    atrim_parts.append(f"duration={clip_dur_sec:.3f}")
                cmd.extend(["-af", f"atrim={':'.join(atrim_parts)},asetpts=PTS-STARTPTS"])

            if eff_aq == AUDIO_Q_M4A:
                is_already_m4a = ffmpeg_input.lower().endswith(".m4a")
                if is_already_m4a and not has_clip:
                    cmd.extend(["-c:a", "copy", "-movflags", "+faststart"])
                    self._post_ui(self._log, "[FFmpeg] Кодування: stream copy (M4A оригінал)")
                else:
                    cmd.extend(["-c:a", "aac", "-b:a", "256k", "-movflags", "+faststart"])
                    self._post_ui(self._log, "[FFmpeg] Кодування: AAC 256k (M4A)")
            elif eff_aq == AUDIO_Q_MP3_192:
                cmd.extend(["-c:a", "libmp3lame", "-b:a", "192k", "-id3v2_version", "3"])
                self._post_ui(self._log, "[FFmpeg] Кодування: MP3 192 kbps")
            else:
                cmd.extend(["-c:a", "libmp3lame", "-b:a", "320k", "-id3v2_version", "3"])
                self._post_ui(self._log, "[FFmpeg] Кодування: MP3 320 kbps")
        else:
            if not (task.clip_enabled and task.fast_cut):
                if post_ss_suno > 0.001:
                    cmd.extend(["-ss", f"{post_ss_suno:.3f}"])
                if clip_dur_sec is not None and clip_dur_sec > 0:
                    cmd.extend(["-t", f"{clip_dur_sec:.3f}"])
            if task.clip_enabled and not task.fast_cut:
                enc = self._get_active_video_encoder(task.gpu_accel)
                cmd.extend(build_video_encoder_args(enc))
                self._post_ui(self._log, f"[FFmpeg] Кодування: {enc} (точна обрізка)")
            else:
                cmd.extend(["-c:v", "copy"])
                self._post_ui(self._log, "[FFmpeg] Кодування: stream copy")
            if task.mute_audio:
                cmd.append("-an")
            else:
                cmd.extend(["-c:a", "aac", "-b:a", "192k"])
            cmd.extend(["-movflags", "+faststart"])

        cmd.extend(
            [
                "-metadata",
                f"title={title}",
                "-metadata",
                f"artist={uploader}",
                "-progress",
                "pipe:1",
                "-nostats",
                str(tmp_out),
            ]
        )

        self._post_ui(self._set_status, f"Обробка Suno (FFmpeg): {title[:44]}...", COLORS["text"])
        proc: subprocess.Popen | None = None
        err_lines: list[str] = []
        try:
            proc = subprocess.Popen(
                cmd,
                stdin=subprocess.DEVNULL,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                encoding="utf-8",
                errors="replace",
                bufsize=1,
                creationflags=CREATE_NO_WINDOW,
            )
            self._register_proc(proc)
            assert proc.stdout is not None
            for raw_line in proc.stdout:
                if self.cancel_requested or self.cancel_event.is_set():
                    kill_process_tree(proc, non_blocking=False)
                    break
                ln = raw_line.strip()
                if ln.startswith("out_time_us=") and target_dur > 0:
                    try:
                        us = int(ln.split("=", 1)[1].strip())
                        pct = max(65.0, min(99.0, 65.0 + (us / 1_000_000.0) / target_dur * 34.0))
                        self._post_ui(
                            self._handle_progress_line,
                            f"YOINK_PROGRESS|{pct:.1f}%|FFmpeg|—",
                            task if is_queued else None,
                        )
                    except Exception:
                        pass
                elif ln == "progress=end":
                    self._post_ui(
                        self._handle_progress_line,
                        "YOINK_PROGRESS|100.0%|FFmpeg|00:00",
                        task if is_queued else None,
                    )

            err_out = proc.stderr.read() if proc.stderr is not None else ""
            if err_out:
                err_lines.append(err_out.strip())

            if self.cancel_requested or self.cancel_event.is_set():
                kill_process_tree(proc, non_blocking=False)
                ret_code = -1
            else:
                ret_code = proc.wait()
        except Exception as exc:
            return False, f"Помилка FFmpeg (Suno): {exc}", False
        finally:
            if proc is not None:
                self._unregister_proc(proc)
            if local_src is not None and local_src.exists():
                local_src.unlink(missing_ok=True)
            if cover_tmp is not None and cover_tmp.exists():
                cover_tmp.unlink(missing_ok=True)

        if self.cancel_requested or self.cancel_event.is_set():
            tmp_out.unlink(missing_ok=True)
            return False, "Скасовано. Тимчасові файли видалено.", False

        if ret_code != 0 or not tmp_out.is_file() or tmp_out.stat().st_size <= 0:
            tmp_out.unlink(missing_ok=True)
            err_msg = " ".join(err_lines)[:180] or f"FFmpeg завершився з кодом {ret_code}"
            self._debug_log(
                "DOWNLOAD_ERR",
                f"Suno FFmpeg збій (code={ret_code}, mode={mode_desc}, target={out_path}): {format_log_tail(err_lines)}",
            )
            return False, f"Помилка завантаження Suno: {err_msg}", False

        safe_atomic_replace(tmp_out, out_path)
        final_file = str(out_path)

        if not audio_only and task.clip_enabled and self.ffmpeg_path:
            if task.clip_output_mode == CLIP_OUT_GIF:
                gif_file = self._convert_clip_to_gif(final_file, self.ffmpeg_path)
                if gif_file:
                    final_file = gif_file
            elif task.clip_output_mode == CLIP_OUT_10MB:
                comp_file = self._compress_clip_under_10mb(
                    final_file,
                    self.ffmpeg_path,
                    task.clip_start,
                    task.clip_end,
                    mute_audio=task.mute_audio,
                    use_gpu=task.gpu_accel,
                )
                if comp_file:
                    final_file = comp_file

        if task.clean_filenames:
            final_file = sanitize_clean_filename(final_file, allow_overwrite=task.allow_overwrite)

        self._post_ui(self._enable_post_download_file_buttons, final_file)
        if auto_copy_enabled:
            copy_file_to_clipboard_cf_hdrop(final_file)
            self._post_ui(
                self._log,
                f"📋 Автокопіювання: «{Path(final_file).name}» у буфері обміну",
            )
        fmt_badge = f"Suno · {eff_aq}" if audio_only else "Suno · MP4"
        self._post_ui(self._add_to_history, title, task.url, fmt_badge, final_file)
        self._post_ui(self._log, f"Файл (Suno): {Path(final_file).name}")
        return True, "Трек Suno завантажено успішно!", False

    def _run_ffmpeg_with_progress(
        self,
        cmd_without_output: list[str],
        tmp_out: Path,
        target_dur: float,
        queued_task: QueueItem | None,
    ) -> tuple[int, str]:
        """
        Запускає FFmpeg із -progress pipe:1 -nostats, оновлюючи прогрес-бар через _post_ui,
        підтримуючи миттєве скасування та гарантоване видалення недописаного tmp_out при збої/скасуванні.
        """
        full_cmd = list(cmd_without_output) + [
            "-progress",
            "pipe:1",
            "-nostats",
            str(tmp_out),
        ]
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
                full_cmd,
                stdin=subprocess.DEVNULL,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                encoding="utf-8",
                errors="replace",
                bufsize=1,
                env=make_utf8_env(),
                creationflags=CREATE_NO_WINDOW,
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
                k = k.strip()
                v = v.strip()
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
                        self._post_ui(
                            self._handle_progress_line,
                            f"YOINK_PROGRESS|99.5%|{speed_str or 'NA'}|00:00",
                            queued_task,
                        )
                    elif now - last_emit >= 0.08:
                        last_emit = now
                        pct = min(99.0, max(0.0, (cur_sec / eff_dur) * 100.0))
                        if speed_mult > 0.05 and eff_dur > cur_sec:
                            eta_s = max(0.0, (eff_dur - cur_sec) / speed_mult)
                            eta_txt = format_duration(eta_s)
                        else:
                            eta_txt = "NA"
                        self._post_ui(
                            self._handle_progress_line,
                            f"YOINK_PROGRESS|{pct:.1f}%|{speed_str or 'NA'}|{eta_txt}",
                            queued_task,
                        )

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
        self,
        local_src: str,
        task: QueueItem,
        is_queued: bool,
        auto_copy_enabled: bool = False,
    ) -> tuple[bool, str, bool]:
        """
        Обробка локального відео- або аудіофайлу з ПК у всіх режимах YoinkDL
        (MP4 faststart, покадрова GPU/CPU або keyframe обрізка, GIF, ≤ 10 МБ, без звуку,
        зміна роздільності, MP3 320/192 / M4A) з жорстким захистом оригінального файлу.
        """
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

        info_loc, _, _, _, _ = inspect_local_media_file(
            str(src_path), ffprobe_exe=find_ffprobe(), ffmpeg_exe=None
        )
        total_dur = max(0.1, float(info_loc.get("duration") or 0.0))
        has_video = bool(info_loc.get("_local_has_video"))
        has_audio = bool(info_loc.get("_local_has_audio"))
        has_cover = bool(info_loc.get("_local_has_cover"))
        v_codec = str(info_loc.get("_local_v_codec") or "").lower()
        a_codec = str(info_loc.get("_local_a_codec") or "").lower()
        src_height = int(info_loc.get("_local_height") or 0)

        audio_only = is_audio_mode(task.mode) or not has_video
        if not audio_only and not has_video:
            audio_only = True

        s_sec = 0.0
        e_sec = total_dur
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

        # Визначення розширення та обов'язкового суфікса (ЗАПОБІЖНИК №2)
        eff_aq = task.audio_quality
        if task.mode == MODE_AUDIO_M4A:
            eff_aq = AUDIO_Q_M4A

        if audio_only:
            out_ext = ".m4a" if eff_aq == AUDIO_Q_M4A else ".mp3"
            suffix_parts: list[str] = []
            if task.clip_enabled:
                suffix_parts.append(format_clip_filename_tag(task.clip_start, task.clip_end))
            else:
                suffix_parts.append("_converted")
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

        suffix_tag = "".join(suffix_parts)
        out_path = build_safe_local_output_path(
            src_path=src_path,
            output_dir=out_dir_path,
            suffix_tag=suffix_tag,
            out_ext=out_ext,
            clean_names=task.clean_filenames,
            allow_overwrite=task.allow_overwrite,
        )
        tmp_out = out_path.with_name(
            f"{out_path.stem}.{os.getpid()}_{threading.get_ident()}.temp{out_ext}"
        )

        queued_ref = task if is_queued else None
        prefix = "[Черга] " if is_queued else ""
        self._post_ui(self._set_indeterminate, False)
        self._post_ui(self._log, "─" * 56)
        self._post_ui(self._log, f"{prefix}Локальний файл: {src_path.name} → {out_path.name}")
        self._post_ui(self._set_status, f"Обробка локального файлу: {src_path.name}...", COLORS["text"])

        rc = -1
        err_msg = ""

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

                cmd.extend(
                    [
                        "-map_metadata",
                        "0",
                        "-map_chapters",
                        "-1",
                        "-metadata",
                        "TLEN=",
                        "-metadata",
                        "duration=",
                    ]
                )
                if out_ext == ".mp3":
                    br = "192k" if eff_aq == AUDIO_Q_MP3_192 else "320k"
                    cmd.extend(
                        [
                            "-c:a",
                            "libmp3lame",
                            "-b:a",
                            br,
                            "-id3v2_version",
                            "3",
                            "-write_xing",
                            "1",
                        ]
                    )
                else:
                    if a_codec == "aac" and not task.clip_enabled:
                        cmd.extend(["-c:a", "copy"])
                    else:
                        cmd.extend(["-c:a", "aac", "-b:a", "256k"])
                    cmd.extend(["-avoid_negative_ts", "make_zero", "-movflags", "+faststart"])

                rc, err_msg = self._run_ffmpeg_with_progress(cmd, tmp_out, clip_dur, queued_ref)

            elif task.clip_enabled and task.clip_output_mode == CLIP_OUT_GIF:
                pre_ss = max(0.0, s_sec - 4.0)
                post_ss = max(0.0, s_sec - pre_ss)
                vf_gif = (
                    "fps=15,scale=480:-1:flags=lanczos,"
                    "split[s0][s1];[s0]palettegen=stats_mode=diff[p];[s1][p]paletteuse=dither=bayer:bayer_scale=5"
                )
                cmd = [ffmpeg_exe, "-y", "-hide_banner", "-loglevel", "error"]
                if pre_ss > 0.001:
                    cmd.extend(["-ss", f"{pre_ss:.3f}"])
                cmd.extend(["-i", str(src_path)])
                if post_ss > 0.001:
                    cmd.extend(["-ss", f"{post_ss:.3f}"])
                cmd.extend(["-t", f"{clip_dur:.3f}", "-vf", vf_gif, "-loop", "0"])
                self._post_ui(self._log, "[GIF] Генерація палітри та конвертація у GIF (15 fps, 480p)...")
                rc, err_msg = self._run_ffmpeg_with_progress(cmd, tmp_out, clip_dur, queued_ref)

            elif task.clip_enabled and task.clip_output_mode == CLIP_OUT_10MB:
                target_total_kbits = 9.4 * 8192.0
                mute_eff = bool(task.mute_audio or not has_audio)
                audio_kbps = 0 if mute_eff else (96 if clip_dur <= 180 else 64)
                video_kbps = max(120, min(12_000, int(target_total_kbits / max(0.5, clip_dur)) - audio_kbps))

                primary_enc = self._get_active_video_encoder(task.gpu_accel)
                encoders_to_try = [primary_enc] if primary_enc == "libx264" else [primary_enc, "libx264"]
                pre_ss = max(0.0, s_sec - 4.0)
                post_ss = max(0.0, s_sec - pre_ss)

                for idx_e, enc in enumerate(encoders_to_try):
                    if idx_e > 0:
                        self._post_ui(
                            self._log,
                            f"[Стиснення ≤ 10 МБ] Кодер {encoders_to_try[0]} не спрацював — fallback на libx264...",
                        )
                    cmd = [ffmpeg_exe, "-y", "-hide_banner", "-loglevel", "error"]
                    if pre_ss > 0.001:
                        cmd.extend(["-ss", f"{pre_ss:.3f}"])
                    cmd.extend(["-i", str(src_path)])
                    if post_ss > 0.001:
                        cmd.extend(["-ss", f"{post_ss:.3f}"])
                    cmd.extend(["-t", f"{clip_dur:.3f}", "-map", "0:v:0"])
                    if need_scale and max_h is not None:
                        cmd.extend(["-vf", f"scale=-2:{max_h}"])
                    else:
                        cmd.extend(["-vf", "pad=ceil(iw/2)*2:ceil(ih/2)*2"])
                    cmd.extend(build_video_encoder_args(enc, video_kbps=video_kbps))
                    if mute_eff:
                        cmd.append("-an")
                    else:
                        cmd.extend(["-map", "0:a:0?", "-c:a", "aac", "-b:a", f"{audio_kbps}k"])
                    cmd.extend(
                        [
                            "-map_metadata",
                            "0",
                            "-map_chapters",
                            "-1",
                            "-movflags",
                            "+faststart",
                        ]
                    )
                    rc, err_msg = self._run_ffmpeg_with_progress(cmd, tmp_out, clip_dur, queued_ref)
                    if (
                        rc == 0
                        and tmp_out.is_file()
                        and tmp_out.stat().st_size > 0
                    ) or self.cancel_requested or self.cancel_event.is_set():
                        break
                    tmp_out.unlink(missing_ok=True)

            else:
                # Звичайний або обрізаний MP4 (stream copy або перекодування H.264)
                mute_eff = bool(task.mute_audio or not has_audio)
                can_copy_video = (
                    v_codec in ("h264", "avc1")
                    and not need_scale
                    and (not task.clip_enabled or bool(task.fast_cut))
                )
                if can_copy_video:
                    self._post_ui(self._log, "[FFmpeg] Кодування: stream copy (+faststart)")
                    cmd = [ffmpeg_exe, "-y", "-hide_banner", "-loglevel", "error"]
                    if task.clip_enabled:
                        cmd.extend(["-ss", f"{s_sec:.3f}", "-i", str(src_path), "-t", f"{clip_dur:.3f}"])
                    else:
                        cmd.extend(["-i", str(src_path)])
                    cmd.extend(["-map", "0:v:0"])
                    if mute_eff:
                        cmd.append("-an")
                    else:
                        cmd.extend(["-map", "0:a:0?"])
                    cmd.extend(["-c:v", "copy"])
                    if not mute_eff:
                        if a_codec in ("aac", "mp3"):
                            cmd.extend(["-c:a", "copy"])
                        else:
                            cmd.extend(["-c:a", "aac", "-b:a", "192k"])
                    cmd.extend(
                        [
                            "-map_metadata",
                            "0",
                            "-map_chapters",
                            "-1",
                            "-avoid_negative_ts",
                            "make_zero",
                            "-movflags",
                            "+faststart",
                        ]
                    )
                    rc, err_msg = self._run_ffmpeg_with_progress(cmd, tmp_out, clip_dur, queued_ref)
                else:
                    primary_enc = self._get_active_video_encoder(task.gpu_accel)
                    encoders_to_try = [primary_enc] if primary_enc == "libx264" else [primary_enc, "libx264"]
                    pre_ss = max(0.0, s_sec - 4.0) if task.clip_enabled else 0.0
                    post_ss = max(0.0, s_sec - pre_ss) if task.clip_enabled else 0.0
                    self._post_ui(
                        self._log,
                        f"[FFmpeg] Кодування: {primary_enc} (точна обробка H.264 +faststart)",
                    )
                    for idx_e, enc in enumerate(encoders_to_try):
                        if idx_e > 0:
                            self._post_ui(
                                self._log,
                                f"[FFmpeg] Кодер {encoders_to_try[0]} не спрацював — перехід на CPU (libx264)...",
                            )
                        cmd = [ffmpeg_exe, "-y", "-hide_banner", "-loglevel", "error"]
                        if task.clip_enabled and pre_ss > 0.001:
                            cmd.extend(["-ss", f"{pre_ss:.3f}"])
                        cmd.extend(["-i", str(src_path)])
                        if task.clip_enabled and post_ss > 0.001:
                            cmd.extend(["-ss", f"{post_ss:.3f}"])
                        if task.clip_enabled:
                            cmd.extend(["-t", f"{clip_dur:.3f}"])
                        cmd.extend(["-map", "0:v:0"])
                        if need_scale and max_h is not None:
                            cmd.extend(["-vf", f"scale=-2:{max_h}"])
                        else:
                            cmd.extend(["-vf", "pad=ceil(iw/2)*2:ceil(ih/2)*2"])
                        cmd.extend(build_video_encoder_args(enc, video_kbps=None))
                        if mute_eff:
                            cmd.append("-an")
                        else:
                            cmd.extend(["-map", "0:a:0?", "-c:a", "aac", "-b:a", "192k"])
                        cmd.extend(
                            [
                                "-map_metadata",
                                "0",
                                "-map_chapters",
                                "-1",
                                "-movflags",
                                "+faststart",
                            ]
                        )
                        rc, err_msg = self._run_ffmpeg_with_progress(cmd, tmp_out, clip_dur, queued_ref)
                        if (
                            rc == 0
                            and tmp_out.is_file()
                            and tmp_out.stat().st_size > 0
                        ) or self.cancel_requested or self.cancel_event.is_set():
                            break
                        tmp_out.unlink(missing_ok=True)

            if self.cancel_requested or self.cancel_event.is_set():
                tmp_out.unlink(missing_ok=True)
                return False, "Скасовано. Недописаний вихідний файл видалено.", False

            if rc == 0 and tmp_out.is_file() and tmp_out.stat().st_size > 0:
                safe_atomic_replace(tmp_out, out_path)
                final_str = str(out_path)
                self._post_ui(self._enable_post_download_file_buttons, final_str)
                if auto_copy_enabled:
                    copy_file_to_clipboard_cf_hdrop(final_str)
                    self._post_ui(
                        self._log,
                        f"📋 Автокопіювання: «{out_path.name}» у буфері обміну",
                    )
                fmt_badge = f"Локальний · {self._format_task_badge(task)}"
                self._post_ui(
                    self._add_to_history,
                    out_path.stem,
                    str(src_path),
                    fmt_badge,
                    final_str,
                )
                out_mb = out_path.stat().st_size / (1024 * 1024)
                self._post_ui(
                    self._log,
                    f"✓ Збережено: {out_path.name} ({out_mb:.2f} МБ) · оригінал недоторканий",
                )
                return True, f"Локальний файл оброблено: {out_path.name}", False

            tmp_out.unlink(missing_ok=True)
            short_err = format_log_tail(err_msg or f"FFmpeg код {rc}", 2)
            self._debug_log("LOCAL_ERR", f"FFmpeg code={rc}, src={src_path}: {err_msg}")
            return False, f"Помилка обробки локального файлу: {short_err}", False
        finally:
            if tmp_out.exists():
                tmp_out.unlink(missing_ok=True)

    def _execute_gallery_task(
        self,
        task: QueueItem,
        is_queued: bool,
        auto_copy_enabled: bool = False,
    ) -> tuple[bool, str, bool]:
        """Завантаження фото-галерей та зображень через gallery-dl.exe (з автозавантаженням бінарника при потребі)."""
        if self.cancel_requested or self.cancel_event.is_set():
            return False, "Скасовано.", False

        os.makedirs(task.output_dir, exist_ok=True)
        self._session_output_dirs.add(task.output_dir)
        self._last_download_warning = ""
        self._last_download_err_badge = ""

        prefix = "[Черга] " if is_queued else ""
        self._post_ui(self._set_indeterminate, True)
        self._post_ui(self._log, "─" * 56)
        self._post_ui(self._log, f"{prefix}Фото / галерея (gallery-dl): {task.url}")
        range_note = "без ліміту (плейлист)" if task.allow_playlist else "ліміт 1–50 зображень"
        self._post_ui(self._log, f"[gallery-dl] Режим: {range_note}")

        try:
            gdl_exe = ensure_gallery_dl_exe(
                progress_cb=lambda s: self._post_ui(self._set_status, s, COLORS["text"]),
                cancel_check=lambda: self.cancel_requested or self.cancel_event.is_set(),
            )
        except InterruptedError:
            return False, "Скасовано.", False
        except Exception as exc:
            self._debug_log("GALLERY_ERR", f"Не вдалося підготувати gallery-dl.exe: {exc}")
            return False, f"Не вдалося завантажити gallery-dl.exe: {exc}", False

        tmp_gal_dir = Path(tempfile.mkdtemp(prefix=f"yoinkdl_gal_{os.getpid()}_"))
        cmd = build_gallery_dl_command(
            gdl_exe,
            task.url,
            tmp_gal_dir,
            allow_playlist=task.allow_playlist,
            cookies_browser=task.cookies_browser,
            cookies_file=task.cookies_file,
        )

        proc: subprocess.Popen | None = None
        err_tail: deque[str] = deque(maxlen=12)
        dl_count = 0
        try:
            self._post_ui(self._set_status, "Завантаження зображень через gallery-dl...", COLORS["text"])
            proc = subprocess.Popen(
                cmd,
                stdin=subprocess.DEVNULL,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                encoding="utf-8",
                errors="replace",
                bufsize=1,
                env=make_utf8_env(),
                creationflags=CREATE_NO_WINDOW,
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
                    self._post_ui(
                        self._set_status,
                        f"Завантажено зображень: {dl_count}...",
                        COLORS["text"],
                    )
                self._post_ui(self._log, f"[gallery-dl] {line}")

            if self.cancel_requested or self.cancel_event.is_set():
                kill_process_tree(proc, non_blocking=False)
                return False, "Скасовано. Тимчасові файли галереї видалено.", False

            rc = int(proc.wait() or 0)
            gal_folder_name = derive_gallery_folder_name(
                task.url,
                preferred_title=task.title,
                clean_names=task.clean_filenames,
            )
            moved_files, created_subdir = organize_downloaded_gallery_files(
                tmp_gal_dir,
                Path(task.output_dir),
                gal_folder_name,
                clean_names=task.clean_filenames,
                allow_overwrite=task.allow_overwrite,
            )

            if not moved_files:
                tail_str = format_log_tail(err_tail, 2) or f"код {rc}"
                self._debug_log("GALLERY_ERR", f"0 файлів (rc={rc}, url={task.url}): {tail_str}")
                return False, f"Не вдалося завантажити зображення ({tail_str}).", False

            primary_file = str(moved_files[0])
            self._post_ui(self._enable_post_download_file_buttons, primary_file)

            if len(moved_files) == 1:
                if auto_copy_enabled:
                    copy_file_to_clipboard_cf_hdrop(primary_file)
                    self._post_ui(
                        self._log,
                        f"📋 Автокопіювання: «{moved_files[0].name}» у буфері обміну",
                    )
                self._post_ui(
                    self._add_to_history,
                    moved_files[0].stem,
                    task.url,
                    "🖼 Зображення",
                    primary_file,
                )
                self._post_ui(self._log, f"✓ Збережено зображення: {moved_files[0].name}")
                return True, f"Зображення збережено: {moved_files[0].name}", False

            assert created_subdir is not None
            self._post_ui(
                self._add_to_history,
                f"{created_subdir.name} ({len(moved_files)} фото)",
                task.url,
                f"🖼 Галерея ({len(moved_files)})",
                primary_file,
            )
            self._post_ui(
                self._log,
                f"✓ Збережено {len(moved_files)} фото в підпапку: {created_subdir}",
            )
            return True, f"Галерею збережено ({len(moved_files)} фото) у папку «{created_subdir.name}»!", False
        except Exception as exc:
            if proc is not None and proc.poll() is None:
                kill_process_tree(proc, non_blocking=False)
            self._debug_log("GALLERY_ERR", f"Виняток gallery-dl ({task.url}): {exc}")
            return False, f"Помилка завантаження галереї: {exc}", False
        finally:
            if proc is not None:
                self._unregister_proc(proc)
            shutil.rmtree(tmp_gal_dir, ignore_errors=True)

    def _execute_single_task(
        self,
        ytdlp_exe: Path,
        task: QueueItem,
        is_queued: bool,
        auto_copy_enabled: bool = False,
    ) -> tuple[bool, str, bool]:
        if self.cancel_requested or self.cancel_event.is_set():
            return False, "Скасовано.", False

        local_src = normalize_local_media_path(task.url)
        if local_src is not None:
            return self._execute_local_media_task(
                local_src,
                task,
                is_queued=is_queued,
                auto_copy_enabled=auto_copy_enabled,
            )

        if is_suno_url(task.url):
            return self._execute_suno_task(
                task, is_queued=is_queued, auto_copy_enabled=auto_copy_enabled
            )

        if is_direct_gallery_url(task.url):
            return self._execute_gallery_task(
                task, is_queued=is_queued, auto_copy_enabled=auto_copy_enabled
            )

        os.makedirs(task.output_dir, exist_ok=True)
        self._session_output_dirs.add(task.output_dir)
        self._last_download_warning = ""
        self._last_download_err_badge = ""

        try:
            pre_existing_files = set(os.listdir(task.output_dir))
        except OSError:
            pre_existing_files = set()
        start_time = time.time()

        audio_only = is_audio_mode(task.mode)
        if audio_only:
            mode_desc = f"{MODE_AUDIO} ({task.audio_quality})"
        else:
            mode_desc = f"{task.mode} · Якість: {task.quality}"
        if not audio_only and task.mute_audio:
            mode_desc += " · Без звуку 🔇"
        if task.clip_enabled:
            mode_desc += f" · Кліп ({task.clip_output_mode}): {task.clip_start}-{task.clip_end}"

        self._post_ui(self._set_indeterminate, True)
        init_status = (
            "Підготовка плейлиста та підрахунок елементів..."
            if task.allow_playlist
            else "Отримання інформації про відео..."
        )
        self._post_ui(self._set_status,
            init_status,
            COLORS["text"],
        )
        self._post_ui(self._log, "─" * 56)
        prefix = "[Черга] " if is_queued else ""
        self._post_ui(self._log, f"{prefix}Старт: {task.url}")
        self._post_ui(self._log, f"Режим: {mode_desc}")
        if not audio_only:
            if task.clip_enabled and task.clip_output_mode == CLIP_OUT_10MB:
                active_enc = self._get_active_video_encoder(task.gpu_accel)
                self._post_ui(self._log, f"[FFmpeg] Кодування: {active_enc} (стиснення ≤ 10 МБ)")
            elif task.clip_enabled and task.clip_output_mode == CLIP_OUT_GIF:
                self._post_ui(self._log, "[FFmpeg] Кодування: GIF (палітра)")
            elif task.clip_enabled and not task.fast_cut:
                self._post_ui(
                    self._log,
                    "[FFmpeg] Кодування: точна покадрова обрізка (--force-keyframes-at-cuts)",
                )
            elif task.clip_enabled and task.fast_cut:
                self._post_ui(
                    self._log,
                    "[FFmpeg] Кодування: stream copy (швидка обрізка по ключових кадрах — для точності до кадру натисніть «⚡ Швидка» або вимкніть у «Додатково ▾»)",
                )
            else:
                self._post_ui(self._log, "[FFmpeg] Кодування: stream copy")

        use_impersonate = False
        if is_tiktok_url(task.url):
            if self._impersonate_chrome_supported is None:
                self._impersonate_chrome_supported = check_impersonate_chrome_support(
                    ytdlp_exe
                )
            if self._impersonate_chrome_supported:
                use_impersonate = True
                self._post_ui(self._log, "TikTok: увімкнено --impersonate chrome")

        def _expected_final_candidates(raw_target: str) -> list[Path]:
            p = Path(raw_target)
            stem_clean = re.sub(r"\.f\d+$", "", p.stem)
            if audio_only:
                eff_aq = task.audio_quality
                if task.mode == MODE_AUDIO_M4A:
                    eff_aq = AUDIO_Q_M4A
                ext = ".m4a" if eff_aq == AUDIO_Q_M4A else ".mp3"
            elif task.clip_enabled and task.clip_output_mode == CLIP_OUT_GIF:
                ext = ".gif"
            else:
                ext = ".mp4"
            cands = [p.with_name(stem_clean + ext)]
            if task.clean_filenames:
                cl = clean_title_string(stem_clean)
                if cl:
                    cands.append(p.with_name(cl + ext))
            return cands

        def _run_ytdlp_attempt(embed_thumbnail: bool = True) -> dict[str, Any]:
            cmd = self._build_ytdlp_command(
                ytdlp_exe=ytdlp_exe,
                task=task,
                use_impersonate_chrome=use_impersonate,
                embed_thumbnail=embed_thumbnail,
            )
            state: dict[str, Any] = {
                "return_code": -1,
                "early_exists_abort": False,
                "already_downloaded": False,
                "chrome_cookie_locked": False,
                "detected_filepath": None,
                "detected_title": task.title,
                "last_error_line": "",
                "recent_output": deque(maxlen=15),
                "launch_error": None,
            }
            proc: subprocess.Popen | None = None
            try:
                proc = subprocess.Popen(
                    cmd,
                    stdin=subprocess.DEVNULL,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.STDOUT,
                    text=True,
                    encoding="utf-8",
                    errors="replace",
                    bufsize=1,
                    env=make_utf8_env(),
                    creationflags=CREATE_NO_WINDOW,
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
                        self._post_ui(self._handle_progress_line, line, task if is_queued else None)
                        continue

                    if line.startswith("YOINK_TARGET_FILE|"):
                        tgt_str = line.split("|", 1)[1].strip()
                        if tgt_str:
                            state["detected_filepath"] = tgt_str
                            stem_t = re.sub(r"\.f\d+$", "", Path(tgt_str).stem)
                            if stem_t:
                                state["detected_title"] = stem_t
                            if not task.allow_overwrite and not task.allow_playlist:
                                for cand_p in _expected_final_candidates(tgt_str):
                                    if cand_p.name in pre_existing_files and cand_p.is_file():
                                        state["already_downloaded"] = True
                                        state["early_exists_abort"] = True
                                        state["detected_filepath"] = str(cand_p)
                                        kill_process_tree(proc, non_blocking=False)
                                        break
                                if state["early_exists_abort"]:
                                    break
                        continue

                    if line.startswith("YOINK_FINAL_FILE|"):
                        fin_str = line.split("|", 1)[1].strip()
                        if fin_str:
                            state["detected_filepath"] = fin_str
                            stem_f = Path(fin_str).stem
                            if stem_f:
                                state["detected_title"] = stem_f
                        continue

                    state["recent_output"].append(line)

                    # Визначення кількості елементів плейлиста та поточного номера (X/Y)
                    m_pl_item = re.search(
                        r"\[download\]\s+Downloading\s+(?:item|video)\s+(\d+)\s+of\s+(\d+)",
                        line,
                        re.IGNORECASE,
                    )
                    if m_pl_item:
                        cur_idx = int(m_pl_item.group(1))
                        tot_cnt = int(m_pl_item.group(2))
                        self._post_ui(self._on_playlist_item_progress, cur_idx, tot_cnt)
                        continue

                    m_pl_total = re.search(
                        r"Playlist\s+.+?:\s+Downloading\s+(\d+)\s+(?:items|videos)",
                        line,
                        re.IGNORECASE,
                    )
                    if m_pl_total:
                        tot_cnt = int(m_pl_total.group(1))
                        if tot_cnt > 0:
                            self._post_ui(self._on_playlist_item_progress, 0, tot_cnt)

                    if is_chrome_cookie_lock_error(line):
                        state["chrome_cookie_locked"] = True

                    if (
                        "has already been downloaded" in line
                        or "File is already downloaded" in line
                        or ("already exists" in line.lower() and not task.allow_overwrite)
                    ):
                        state["already_downloaded"] = True
                        m_already = re.search(
                            r"\[download\]\s+(.+?)\s+has already been downloaded", line
                        )
                        if m_already:
                            cand = m_already.group(1).strip().strip('"')
                            if os.path.exists(cand):
                                state["detected_filepath"] = cand

                    if "[Merger] Merging formats into" in line:
                        m_merge = re.search(r'Merging formats into\s+"(.+?)"', line)
                        if m_merge:
                            state["detected_filepath"] = m_merge.group(1)
                    elif "[ExtractAudio] Destination:" in line:
                        state["detected_filepath"] = line.split("Destination:", 1)[1].strip()
                    elif "[download] Destination:" in line:
                        dest = line.split("Destination:", 1)[1].strip()
                        state["detected_filepath"] = dest
                        stem = Path(dest).stem
                        clean_stem = re.sub(r"\.f\d+$", "", stem)
                        if clean_stem:
                            state["detected_title"] = clean_stem

                    if line.startswith("ERROR:"):
                        state["last_error_line"] = line

                    self._post_ui(self._handle_ytdlp_log_line, line)

                if self.cancel_requested or self.cancel_event.is_set():
                    kill_process_tree(proc, non_blocking=False)
                    state["return_code"] = -1
                elif state["early_exists_abort"]:
                    state["return_code"] = 0
                else:
                    state["return_code"] = proc.wait()
            except FileNotFoundError:
                state["launch_error"] = "Не знайдено yt-dlp.exe. Натисніть «Оновити yt-dlp»."
            except Exception as exc:
                if not (self.cancel_requested or self.cancel_event.is_set()):
                    state["launch_error"] = f"Помилка запуску: {exc}"
                state["return_code"] = -1
            finally:
                if proc is not None:
                    self._unregister_proc(proc)
            return state

        attempt = _run_ytdlp_attempt(embed_thumbnail=True)
        if attempt["launch_error"]:
            return False, str(attempt["launch_error"]), False

        if self.cancel_requested or self.cancel_event.is_set():
            time.sleep(0.3)
            self._cleanup_temp_files(task.output_dir, pre_existing_files, start_time)
            self._cleanup_session_junk(
                extra_dir=task.output_dir, preserve_active_preview=True
            )
            return False, "Скасовано. Тимчасові файли видалено.", False

        return_code = int(attempt["return_code"])
        early_exists_abort = bool(attempt["early_exists_abort"])
        already_downloaded = bool(attempt["already_downloaded"])
        chrome_cookie_locked = bool(attempt["chrome_cookie_locked"])
        detected_filepath = attempt["detected_filepath"]
        detected_title = str(attempt["detected_title"] or task.title)
        last_error_line = str(attempt["last_error_line"] or "")
        recent_output: deque[str] = attempt["recent_output"]

        err_combined = "\n".join(recent_output)
        if return_code != 0 and is_preprocessing_conversion_error(err_combined):
            assembled_file = self._resolve_fresh_assembled_file(
                task.output_dir, pre_existing_files, detected_filepath, start_time
            )
            if assembled_file:
                self._debug_log(
                    "DOWNLOAD_WARN",
                    f"yt-dlp повернув code={return_code}, але цільовий файл зібрано ({assembled_file}): "
                    f"{format_log_tail(recent_output)}",
                )
                self._post_ui(
                    self._log,
                    f"⚠ Помилка підготовчої обробки обкладинки збережена в журналі, "
                    f"але цільовий файл успішно зібрано: {Path(assembled_file).name}",
                )
                self._last_download_warning = f"Preprocessing (код {return_code})"
                detected_filepath = assembled_file
                return_code = 0
            else:
                self._debug_log(
                    "DOWNLOAD_WARN",
                    f"Preprocessing Conversion failed (code={return_code}); повтор без обкладинки: "
                    f"{format_log_tail(recent_output)}",
                )
                self._post_ui(
                    self._log,
                    "↻ Помилка конвертації обкладинки (Preprocessing: Conversion failed!). "
                    "Повторне завантаження без --embed-thumbnail --convert-thumbnails jpg...",
                )
                self._cleanup_temp_files(task.output_dir, pre_existing_files, start_time)
                retry_attempt = _run_ytdlp_attempt(embed_thumbnail=False)
                if retry_attempt["launch_error"]:
                    return False, str(retry_attempt["launch_error"]), False

                if self.cancel_requested or self.cancel_event.is_set():
                    time.sleep(0.3)
                    self._cleanup_temp_files(task.output_dir, pre_existing_files, start_time)
                    self._cleanup_session_junk(
                        extra_dir=task.output_dir, preserve_active_preview=True
                    )
                    return False, "Скасовано. Тимчасові файли видалено.", False

                return_code = int(retry_attempt["return_code"])
                early_exists_abort = bool(retry_attempt["early_exists_abort"])
                already_downloaded = bool(retry_attempt["already_downloaded"])
                chrome_cookie_locked = bool(retry_attempt["chrome_cookie_locked"])
                detected_filepath = retry_attempt["detected_filepath"]
                detected_title = str(retry_attempt["detected_title"] or task.title)
                last_error_line = str(retry_attempt["last_error_line"] or "")
                recent_output = retry_attempt["recent_output"]
                err_combined = "\n".join(recent_output)
                if return_code == 0:
                    self._last_download_warning = "обкладинку пропущено"
                elif is_preprocessing_conversion_error(err_combined):
                    assembled_retry = self._resolve_fresh_assembled_file(
                        task.output_dir, pre_existing_files, detected_filepath, start_time
                    )
                    if assembled_retry:
                        self._debug_log(
                            "DOWNLOAD_WARN",
                            f"Повторне завантаження повернуло code={return_code}, але файл зібрано ({assembled_retry}): "
                            f"{format_log_tail(recent_output)}",
                        )
                        self._post_ui(
                            self._log,
                            f"⚠ Цільовий файл успішно зібрано попри помилку в журналі: {Path(assembled_retry).name}",
                        )
                        self._last_download_warning = f"Preprocessing (код {return_code})"
                        detected_filepath = assembled_retry
                        return_code = 0

        if return_code == 0:
            if early_exists_abort:
                self._cleanup_temp_files(task.output_dir, pre_existing_files, start_time)
            final_file = (
                detected_filepath
                if (already_downloaded and detected_filepath and os.path.isfile(detected_filepath))
                else self._resolve_final_file(
                    task.output_dir, pre_existing_files, detected_filepath, start_time
                )
            )

            if (
                final_file
                and os.path.isfile(final_file)
                and not self.cancel_requested
                and not already_downloaded
                and self.ffmpeg_path
            ):
                if (
                    task.clip_enabled
                    and not audio_only
                    and task.clip_output_mode == CLIP_OUT_GIF
                ):
                    gif_file = self._convert_clip_to_gif(final_file, self.ffmpeg_path)
                    if gif_file:
                        final_file = gif_file
                elif (
                    task.clip_enabled
                    and not audio_only
                    and task.clip_output_mode == CLIP_OUT_10MB
                ):
                    comp_file = self._compress_clip_under_10mb(
                        final_file,
                        self.ffmpeg_path,
                        task.clip_start,
                        task.clip_end,
                        mute_audio=task.mute_audio,
                        use_gpu=task.gpu_accel,
                    )
                    if comp_file:
                        final_file = comp_file
                elif final_file.lower().endswith(".mp4"):
                    self._ensure_mp4_faststart(
                        final_file,
                        self.ffmpeg_path,
                        mute_audio=task.mute_audio,
                        is_clip=bool(task.clip_enabled),
                    )
                elif task.clip_enabled and audio_only and final_file.lower().endswith((".mp3", ".m4a")):
                    self._finalize_audio_clip_metadata(final_file, self.ffmpeg_path)

            if final_file and task.clean_filenames and not already_downloaded:
                final_file = sanitize_clean_filename(
                    final_file, allow_overwrite=task.allow_overwrite
                )

            if self.cancel_requested:
                time.sleep(0.4)
                self._cleanup_temp_files(task.output_dir, pre_existing_files, start_time)
                return False, "Скасовано. Тимчасові файли видалено.", False

            if final_file and os.path.isfile(final_file):
                if not detected_title:
                    detected_title = Path(final_file).stem
                self._post_ui(self._enable_post_download_file_buttons, final_file)
                if auto_copy_enabled and not already_downloaded:
                    copy_file_to_clipboard_cf_hdrop(final_file)
                    self._post_ui(self._log,
                        f"📋 Автокопіювання: «{Path(final_file).name}» у буфері обміну",
                    )

            fmt_badge = self._format_task_badge(task)
            if not already_downloaded:
                self._post_ui(self._add_to_history,
                    detected_title or task.url,
                    task.url,
                    fmt_badge,
                    final_file,
                )
            if detected_title and task.title_label is not None:
                short_t = (
                    detected_title
                    if len(detected_title) <= 55
                    else detected_title[:52] + "..."
                )
                self._post_ui(lambda lbl=task.title_label, t=short_t, fb=fmt_badge: (
                        lbl.configure(text=f"{t}   ({fb})")
                        if lbl.winfo_exists()
                        else None
                    ),
                )

            if already_downloaded and not task.allow_overwrite:
                return (
                    True,
                    "Файл уже існує в папці (увімкніть «Перезаписувати існуючі», щоб завантажити знову)",
                    True,
                )
            return True, "Завантаження завершено успішно!", False

        self._debug_log(
            "DOWNLOAD_ERR",
            f"yt-dlp збій (code={return_code}, mode={mode_desc}, target={detected_filepath or task.output_dir}): "
            f"{format_log_tail(recent_output)}",
        )
        err_combined = "\n".join(recent_output)
        self._last_download_err_badge = summarize_ytdlp_error_badge(
            err_combined, return_code=return_code, chrome_cookie_locked=chrome_cookie_locked
        )
        if chrome_cookie_locked:
            return False, CHROME_COOKIE_LOCK_HINT, False

        if should_fallback_to_gallery_dl(err_combined, task.url):
            self._post_ui(
                self._log,
                "🖼 yt-dlp не знайшов відеопотоку — перехід на завантаження зображень через gallery-dl.exe...",
            )
            return self._execute_gallery_task(
                task, is_queued=is_queued, auto_copy_enabled=auto_copy_enabled
            )

        msg = (
            humanize_ytdlp_error(err_combined, url=task.url)
            if (last_error_line or recent_output)
            else f"yt-dlp завершився з кодом {return_code}"
        )
        return False, msg, False

    def _convert_clip_to_gif(self, input_video: str, ffmpeg_exe: str) -> str | None:
        self._post_ui(self._set_indeterminate, True)
        self._post_ui(self._set_status,
            "Конвертація фрагмента в GIF (генерація палітри)...",
            COLORS["text"],
        )
        self._post_ui(self._log, "[GIF] Генерація палітри та конвертація у GIF (15 fps, 480p)...")

        src = Path(input_video)
        safe_tmp_stem = src.stem.rstrip(". ") or "clip"
        out_gif = src.with_name(safe_tmp_stem + ".gif")
        tmp_gif = src.with_name(f"{safe_tmp_stem}.{os.getpid()}_{threading.get_ident()}.temp.gif")

        vf_filter = (
            "fps=15,scale=480:-1:flags=lanczos,"
            "split[s0][s1];[s0]palettegen=stats_mode=diff[p];[s1][p]paletteuse=dither=bayer:bayer_scale=5"
        )
        cmd = [
            ffmpeg_exe,
            "-y",
            "-hide_banner",
            "-loglevel",
            "error",
            "-i",
            str(src),
            "-vf",
            vf_filter,
            "-loop",
            "0",
            str(tmp_gif),
        ]
        proc: subprocess.Popen | None = None
        try:
            proc = subprocess.Popen(
                cmd,
                stdin=subprocess.DEVNULL,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                encoding="utf-8",
                errors="replace",
                creationflags=CREATE_NO_WINDOW,
            )
            self._register_proc(proc)
            out_txt, _ = proc.communicate()
            code = int(proc.returncode or 0)
            if code == 0 and tmp_gif.is_file() and tmp_gif.stat().st_size > 0:
                safe_atomic_replace(tmp_gif, out_gif)
                if src.is_file() and src != out_gif:
                    src.unlink(missing_ok=True)
                self._post_ui(self._log, f"[GIF] Готово: {out_gif.name}")
                return str(out_gif)
            self._debug_log(
                "DOWNLOAD_ERR",
                f"GIF FFmpeg збій (code={code}, src={src}): {format_log_tail(out_txt or '')}",
            )
        except Exception as exc:
            self._debug_log("DOWNLOAD_ERR", f"GIF FFmpeg виняток: {exc}")
            self._post_ui(self._log, f"✕ Помилка створення GIF: {exc}")
        finally:
            if proc is not None:
                self._unregister_proc(proc)
            if tmp_gif.exists():
                tmp_gif.unlink(missing_ok=True)
        return None

    def _compress_clip_under_10mb(
        self,
        input_video: str,
        ffmpeg_exe: str,
        clip_start: str,
        clip_end: str,
        mute_audio: bool = False,
        use_gpu: bool = True,
    ) -> str | None:
        src = Path(input_video)
        if not src.is_file():
            return None

        s_sec = parse_timecode_to_seconds(clip_start) or 0.0
        e_sec = parse_timecode_to_seconds(clip_end) or 0.0
        duration = max(MIN_CLIP_DURATION_SEC, float(e_sec - s_sec))

        ffprobe_exe = find_ffprobe()
        if ffprobe_exe:
            try:
                res = subprocess.run(
                    [
                        ffprobe_exe,
                        "-v",
                        "error",
                        "-show_entries",
                        "format=duration",
                        "-of",
                        "default=noprint_wrappers=1:nokey=1",
                        str(src),
                    ],
                    stdin=subprocess.DEVNULL,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.DEVNULL,
                    text=True,
                    encoding="utf-8",
                    errors="replace",
                    creationflags=CREATE_NO_WINDOW,
                    timeout=10,
                )
                if res.returncode == 0 and res.stdout.strip():
                    probed = float(res.stdout.strip())
                    if probed > 0.1:
                        duration = probed
            except Exception:
                pass

        cur_size_mb = src.stat().st_size / (1024 * 1024)
        if cur_size_mb <= 9.5 and src.suffix.lower() == ".mp4":
            self._ensure_mp4_faststart(str(src), ffmpeg_exe, mute_audio=mute_audio)
            final_mb = src.stat().st_size / (1024 * 1024)
            self._post_ui(
                self._log,
                f"[Стиснення ≤ 10 МБ] Файл уже ≤ 9.5 МБ ({final_mb:.2f} МБ) — втратне перекодування пропущено.",
            )
            return str(src)

        target_total_kbits = 9.4 * 8192.0
        audio_kbps = 0 if mute_audio else (96 if duration <= 180 else 64)
        video_kbps = max(120, min(12_000, int(target_total_kbits / max(0.5, duration)) - audio_kbps))

        if cur_size_mb <= 9.5:
            cur_v_kbps = int((cur_size_mb * 8192.0) / max(0.5, duration))
            video_kbps = min(video_kbps, max(200, min(12_000, cur_v_kbps)))

        primary_enc = self._get_active_video_encoder(use_gpu)
        encoders_to_try = [primary_enc] if primary_enc == "libx264" else [primary_enc, "libx264"]

        self._post_ui(self._set_indeterminate, True)
        self._post_ui(self._set_status,
            f"Стиснення фрагмента ≤ 10 МБ ({primary_enc}, ~{video_kbps} kbps)...",
            COLORS["text"],
        )
        self._post_ui(self._log,
            f"[Стиснення ≤ 10 МБ] Кодер: {primary_enc} · Тривалість {duration:.1f}с → відео {video_kbps}k"
            + (" (без звуку)" if mute_audio else f", аудіо {audio_kbps}k"),
        )

        safe_tmp_stem = src.stem.rstrip(". ") or "clip"
        tmp_out = src.with_name(f"{safe_tmp_stem}.{os.getpid()}_{threading.get_ident()}.temp.mp4")

        for idx, enc in enumerate(encoders_to_try):
            if idx > 0:
                self._post_ui(self._log,
                    f"[Стиснення ≤ 10 МБ] Апаратний кодер {encoders_to_try[0]} не спрацював — перехід на CPU (libx264)...",
                )
            cmd = [
                ffmpeg_exe,
                "-y",
                "-hide_banner",
                "-loglevel",
                "error",
                "-i",
                str(src),
            ]
            cmd.extend(build_video_encoder_args(enc, video_kbps=video_kbps))
            if mute_audio:
                cmd.append("-an")
            else:
                cmd.extend(["-c:a", "aac", "-b:a", f"{audio_kbps}k"])
            cmd.extend(["-movflags", "+faststart", str(tmp_out)])

            proc: subprocess.Popen | None = None
            try:
                proc = subprocess.Popen(
                    cmd,
                    stdin=subprocess.DEVNULL,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.STDOUT,
                    text=True,
                    encoding="utf-8",
                    errors="replace",
                    creationflags=CREATE_NO_WINDOW,
                )
                self._register_proc(proc)
                out_txt, _ = proc.communicate()
                code = int(proc.returncode or 0)
                if code == 0 and tmp_out.is_file() and tmp_out.stat().st_size > 0:
                    new_mb = tmp_out.stat().st_size / (1024 * 1024)
                    out_mp4 = src if src.suffix.lower() == ".mp4" else src.with_name(safe_tmp_stem + ".mp4")
                    safe_atomic_replace(tmp_out, out_mp4)
                    if src != out_mp4 and src.exists():
                        src.unlink(missing_ok=True)
                    self._post_ui(self._log,
                        f"[Стиснення ≤ 10 МБ] Готово ({enc}): {out_mp4.name} ({new_mb:.2f} МБ)",
                    )
                    return str(out_mp4)
                self._debug_log(
                    "DOWNLOAD_ERR",
                    f"Стиснення ≤10МБ ({enc}) збій (code={code}, src={src}): {format_log_tail(out_txt or '')}",
                )
            except Exception as exc:
                self._debug_log("DOWNLOAD_ERR", f"Стиснення ≤10МБ ({enc}) виняток: {exc}")
                self._post_ui(self._log, f"✕ Помилка стиснення ({enc}): {exc}")
            finally:
                if proc is not None:
                    self._unregister_proc(proc)
                if tmp_out.exists():
                    tmp_out.unlink(missing_ok=True)
        return None

    def _ensure_mp4_faststart(
        self,
        mp4_file: str,
        ffmpeg_exe: str,
        mute_audio: bool = False,
        is_clip: bool = False,
    ) -> None:
        src = Path(mp4_file)
        if not src.is_file():
            return
        safe_tmp_stem = src.stem.rstrip(". ") or "video"
        tmp_out = src.with_name(f"{safe_tmp_stem}.{os.getpid()}_{threading.get_ident()}.temp.mp4")
        cmd = [
            ffmpeg_exe,
            "-y",
            "-hide_banner",
            "-loglevel",
            "error",
            "-i",
            str(src),
        ]
        if is_clip:
            # Зберігаємо відео + обкладинку (0:v містить і основний відеопотік, і attached_pic),
            # але відкидаємо доріжки чаптерів повного відео та нормалізуємо PTS до 0 без -shortest!
            cmd.extend(["-map", "0:v"])
            if mute_audio:
                cmd.append("-an")
            else:
                cmd.extend(["-map", "0:a?"])
            cmd.extend(
                [
                    "-map_metadata",
                    "0",
                    "-map_chapters",
                    "-1",
                    "-c",
                    "copy",
                    "-avoid_negative_ts",
                    "make_zero",
                ]
            )
        else:
            cmd.extend(["-c:v", "copy"])
            if mute_audio:
                cmd.append("-an")
            else:
                cmd.extend(["-c:a", "copy"])
        cmd.extend(["-movflags", "+faststart", str(tmp_out)])

        proc: subprocess.Popen | None = None
        try:
            proc = subprocess.Popen(
                cmd,
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.PIPE,
                text=True,
                encoding="utf-8",
                errors="replace",
                creationflags=CREATE_NO_WINDOW,
            )
            self._register_proc(proc)
            _, err_txt = proc.communicate(timeout=45)
            code = int(proc.returncode or 0)
            if code == 0 and tmp_out.is_file() and tmp_out.stat().st_size > 0:
                safe_atomic_replace(tmp_out, src)
            elif code != 0:
                self._debug_log(
                    "DOWNLOAD_ERR",
                    f"faststart FFmpeg збій (code={code}, src={src}): {format_log_tail(err_txt or '')}",
                )
        except Exception as exc:
            self._debug_log("DOWNLOAD_ERR", f"faststart виняток ({src}): {exc}")
            if proc is not None and proc.poll() is None:
                kill_process_tree(proc)
        finally:
            if proc is not None:
                self._unregister_proc(proc)
            if tmp_out.exists():
                tmp_out.unlink(missing_ok=True)

    def _finalize_audio_clip_metadata(self, audio_file: str, ffmpeg_exe: str) -> None:
        """
        Прибирає чаптери повного відео та застарілий тег TLEN із обрізаних аудіо-кліпів (MP3 / M4A)
        і перезаписує коректний Xing / mvhd заголовок тривалості зі збереженням обкладинки.
        """
        src = Path(audio_file)
        if not src.is_file():
            return
        ext = src.suffix.lower()
        if ext not in (".mp3", ".m4a"):
            return
        safe_tmp_stem = src.stem.rstrip(". ") or "audio"
        tmp_out = src.with_name(
            f"{safe_tmp_stem}.{os.getpid()}_{threading.get_ident()}.temp{ext}"
        )
        cmd = [
            ffmpeg_exe,
            "-y",
            "-hide_banner",
            "-loglevel",
            "error",
            "-i",
            str(src),
            "-map",
            "0:a:0",
            "-map",
            "0:v?",
            "-map_metadata",
            "0",
            "-map_chapters",
            "-1",
            "-metadata",
            "TLEN=",
            "-metadata",
            "duration=",
            "-c",
            "copy",
        ]
        if ext == ".mp3":
            cmd.extend(["-id3v2_version", "3", "-write_xing", "1", str(tmp_out)])
        else:
            cmd.extend(
                [
                    "-avoid_negative_ts",
                    "make_zero",
                    "-movflags",
                    "+faststart",
                    str(tmp_out),
                ]
            )

        proc: subprocess.Popen | None = None
        try:
            proc = subprocess.Popen(
                cmd,
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.PIPE,
                text=True,
                encoding="utf-8",
                errors="replace",
                creationflags=CREATE_NO_WINDOW,
            )
            self._register_proc(proc)
            _, err_txt = proc.communicate(timeout=35)
            code = int(proc.returncode or 0)
            if code == 0 and tmp_out.is_file() and tmp_out.stat().st_size > 0:
                safe_atomic_replace(tmp_out, src)
            elif code != 0:
                self._debug_log(
                    "DOWNLOAD_ERR",
                    f"audio clip finalize збій (code={code}, src={src}): {format_log_tail(err_txt or '')}",
                )
        except Exception as exc:
            self._debug_log("DOWNLOAD_ERR", f"audio clip finalize виняток ({src}): {exc}")
            if proc is not None and proc.poll() is None:
                kill_process_tree(proc)
        finally:
            if proc is not None:
                self._unregister_proc(proc)
            if tmp_out.exists():
                tmp_out.unlink(missing_ok=True)

    def _cleanup_temp_files(
        self,
        output_dir: str,
        pre_existing_files: set[str],
        start_time: float,
    ) -> None:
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
                try:
                    fpath.unlink(missing_ok=True)
                except OSError:
                    pass
            elif is_temp_pattern:
                try:
                    if fpath.stat().st_mtime >= start_time - 2.0:
                        fpath.unlink(missing_ok=True)
                except OSError:
                    pass

    def _cleanup_session_junk(
        self,
        extra_dir: str | None = None,
        preserve_active_preview: bool = False,
    ) -> None:
        """Автоприбирання тимчасових файлів (.part, .ytdl, палітр GIF, .temp.*, прев'ю-кешу) поточної сесії."""
        if preserve_active_preview:
            active_urls: set[str] = set()
            for u in (self.cached_stream_webpage_url, self._last_inspected_url):
                if u and u.strip():
                    active_urls.add(u.strip())
            if threading.current_thread() is threading.main_thread():
                cur_u = self.url_entry.get().strip()
                if cur_u:
                    active_urls.add(cur_u)
            self._cleanup_preview_cache_files(keep_urls=active_urls)
        else:
            self._cleanup_preview_cache_files()
        dirs_to_scan = set(self._session_output_dirs)
        if extra_dir:
            dirs_to_scan.add(extra_dir)
        if threading.current_thread() is threading.main_thread():
            cur_dir = self.output_dir_var.get().strip()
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

    def _resolve_final_file(
        self,
        output_dir: str,
        pre_existing_files: set[str],
        detected_filepath: str | None,
        start_time: float,
    ) -> str | None:
        if detected_filepath and os.path.isfile(detected_filepath):
            return detected_filepath

        if detected_filepath:
            base = Path(detected_filepath)
            stem_clean = re.sub(r"\.f\d+$", "", base.stem)
            for ext in (".mp4", ".mp3", ".m4a", ".gif", ".mkv", ".webm"):
                cand = base.with_name(stem_clean + ext)
                if cand.is_file():
                    return str(cand)

        try:
            candidates = []
            for fname in os.listdir(output_dir):
                if TEMP_FILE_REGEX.search(fname):
                    continue
                fpath = Path(output_dir) / fname
                if not fpath.is_file():
                    continue
                mtime = fpath.stat().st_mtime
                if fname not in pre_existing_files or mtime >= start_time - 2.0:
                    candidates.append((mtime, str(fpath)))
            if candidates:
                candidates.sort(reverse=True)
                return candidates[0][1]
        except OSError:
            pass
        return None

    def _resolve_fresh_assembled_file(
        self,
        output_dir: str,
        pre_existing_files: set[str],
        detected_filepath: str | None,
        start_time: float,
    ) -> str | None:
        """
        Перевіряє, чи зібрано валідний цільовий медіафайл під час поточного завантаження
        (на випадок, коли yt-dlp повернув помилку Preprocessing: Conversion failed!, але файл уже створено).
        """
        cand = self._resolve_final_file(
            output_dir, pre_existing_files, detected_filepath, start_time
        )
        if not cand or not os.path.isfile(cand):
            return None
        cand_path = Path(cand)
        if TEMP_FILE_REGEX.search(cand_path.name):
            return None
        try:
            st = cand_path.stat()
        except OSError:
            return None
        if st.st_size <= 0:
            return None
        if cand_path.name in pre_existing_files and st.st_mtime < start_time - 2.0:
            return None

        ffprobe_exe = find_ffprobe()
        if ffprobe_exe and os.path.isfile(ffprobe_exe):
            try:
                probe = subprocess.run(
                    [
                        ffprobe_exe,
                        "-v",
                        "error",
                        "-show_entries",
                        "stream=codec_type",
                        "-of",
                        "default=nw=1:nk=1",
                        str(cand_path),
                    ],
                    stdout=subprocess.PIPE,
                    stderr=subprocess.PIPE,
                    text=True,
                    encoding="utf-8",
                    errors="replace",
                    timeout=10,
                    creationflags=CREATE_NO_WINDOW,
                )
                streams = [
                    ln.strip().lower()
                    for ln in (probe.stdout or "").splitlines()
                    if ln.strip()
                ]
                if probe.returncode != 0 or not any(
                    s in ("video", "audio") for s in streams
                ):
                    return None
            except Exception:
                pass
        return str(cand_path)

    def _on_playlist_item_progress(self, current_idx: int, total_count: int) -> None:
        if self.cancel_requested or self.cancel_event.is_set():
            return
        if total_count > 0:
            self._playlist_total_count = total_count
        if current_idx > 0:
            self._playlist_current_idx = current_idx
            self._current_download_filename = ""
            status_txt = f"Завантаження плейлиста: {current_idx}/{self._playlist_total_count}"
            self._set_status(status_txt, COLORS["text"])
            self.stats_label.configure(text=f"{current_idx}/{self._playlist_total_count} · 0%")
            self._log(
                f"📥 Плейлист: елемент {current_idx} із {self._playlist_total_count}"
            )
        elif self._playlist_total_count > 0:
            self._set_status(
                f"Плейлист: знайдено {self._playlist_total_count} медіа. Початок завантаження...",
                COLORS["text"],
            )
            self.stats_label.configure(text=f"0/{self._playlist_total_count}")

    def _handle_progress_line(
        self, line: str, queued_task: QueueItem | None = None
    ) -> None:
        if self.cancel_requested or self.cancel_event.is_set():
            return
        parts = line.split("|")
        if len(parts) < 4:
            return

        percent_raw = parts[1].strip()
        speed_raw = parts[2].strip()
        eta_raw = parts[3].strip()

        pl_prefix = ""
        if self._playlist_total_count > 0 and self._playlist_current_idx > 0:
            pl_prefix = f"{self._playlist_current_idx}/{self._playlist_total_count}"

        match = re.search(r"(\d+(?:\.\d+)?)", percent_raw)
        if match:
            pct = max(0.0, min(100.0, float(match.group(1))))
            self._set_indeterminate(False)
            self.progress_bar.set(pct / 100.0)
            pct_display = f"{pct:.1f}%"
            if queued_task is not None:
                q_lbl = (
                    f"{QUEUE_RUNNING} [{pl_prefix}] ({pct:.0f}%)"
                    if pl_prefix
                    else f"{QUEUE_RUNNING} ({pct:.0f}%)"
                )
                self._set_queue_item_status(queued_task, q_lbl)
        else:
            pct_display = percent_raw

        stats_parts = []
        if pl_prefix:
            stats_parts.append(pl_prefix)
        stats_parts.append(pct_display)
        if speed_raw and speed_raw != "NA" and "Unknown" not in speed_raw:
            stats_parts.append(speed_raw)
        if eta_raw and eta_raw != "NA" and "Unknown" not in eta_raw:
            stats_parts.append(f"ETA {eta_raw}")

        self.stats_label.configure(text=" · ".join(stats_parts))
        if pl_prefix:
            fn_suffix = (
                f" · {self._current_download_filename}"
                if self._current_download_filename
                else ""
            )
            self._set_status(
                f"Завантаження плейлиста: {pl_prefix}{fn_suffix}", COLORS["text"]
            )
        else:
            self._set_status("Завантаження файлу...", COLORS["text"])

    def _handle_ytdlp_log_line(self, line: str) -> None:
        if self.cancel_requested or self.cancel_event.is_set():
            return
        pl_prefix = (
            f" ({self._playlist_current_idx}/{self._playlist_total_count})"
            if (self._playlist_total_count > 0 and self._playlist_current_idx > 0)
            else ""
        )
        if "[ExtractAudio]" in line:
            self._set_indeterminate(True)
            self._set_status(f"Обробка аудіопотоку{pl_prefix}...", COLORS["text"])
            self.stats_label.configure(text=f"Обробка{pl_prefix}...")
        elif "[Merger]" in line:
            self._set_indeterminate(True)
            self._set_status(
                f"Об'єднання відео та аудіо в MP4 (faststart){pl_prefix}...",
                COLORS["text"],
            )
            self.stats_label.configure(text=f"Обробка{pl_prefix}...")
        elif "[ModifyChapters]" in line:
            self._set_indeterminate(True)
            self._set_status(f"Вирізання реклами (SponsorBlock){pl_prefix}...", COLORS["text"])
        elif "[ThumbnailsConvertor]" in line or "[EmbedThumbnail]" in line:
            self._set_indeterminate(True)
            self._set_status(f"Вшивання обкладинки у файл{pl_prefix}...", COLORS["text"])
        elif "[Metadata]" in line:
            self._set_indeterminate(True)
            self._set_status(
                f"Вшивання метаданих (назва, автор, дата){pl_prefix}...", COLORS["text"]
            )
        elif "[download] Destination:" in line:
            filename = Path(line.split("Destination:", 1)[1].strip()).name
            clean_fn = re.sub(r"\.f\d+(?=\.[^.]+$)", "", filename)
            self._current_download_filename = (
                clean_fn if len(clean_fn) <= 48 else clean_fn[:45] + "..."
            )
            if self._playlist_total_count > 0 and self._playlist_current_idx > 0:
                self._set_status(
                    f"Завантаження плейлиста: {self._playlist_current_idx}/{self._playlist_total_count} · {self._current_download_filename}",
                    COLORS["text"],
                )
            self._log(f"Файл: {filename}")
            return

        if any(
            line.startswith(prefix)
            for prefix in (
                "[Merger]",
                "[ExtractAudio]",
                "[Metadata]",
                "[EmbedThumbnail]",
                "[ThumbnailsConvertor]",
                "[ModifyChapters]",
                "ERROR:",
                "WARNING:",
            )
        ) or "has already been downloaded" in line:
            self._log(line)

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
        self.cancel_requested = False
        self.cancel_event.clear()
        self.is_inspecting = False
        self._currently_inspecting_url = None
        self._is_preparing_ffplay = False
        self._set_indeterminate(False)
        self._set_controls_busy(False, downloading=False)
        self.inspect_btn.configure(text="🔍 Перевірити", state="normal")
        self.clip_cb.configure(state="normal")
        self._cleanup_session_junk(preserve_active_preview=True)
        self._debug_log(
            "DOWNLOAD",
            f"Завершено (success={success}, cancelled={was_cancelled}, exists={already_exists}, warning={bool(warning_detail)})",
        )

        if was_cancelled:
            self.progress_bar.set(0)
            self.stats_label.configure(text="Скасовано")
            cancel_msg = "Скасовано. Тимчасові файли видалено."
            self._set_status(cancel_msg, COLORS["warning"])
            return

        if success and already_exists:
            self.progress_bar.set(1.0)
            self.stats_label.configure(text="100%")
            self._set_status(message, COLORS["warning"])
            self._log(f"ℹ {message}")
        elif success:
            self.progress_bar.set(1.0)
            if self._playlist_total_count > 1:
                base_stats = f"{self._playlist_total_count}/{self._playlist_total_count} · 100%"
                message = f"Плейлист ({self._playlist_total_count} медіа) завантажено успішно!"
            else:
                base_stats = "100%"
            if self.auto_copy_var.get() and self.last_downloaded_file:
                message = "Завершено! Файл автоматично скопійовано в буфер (Ctrl+V)."
            if warning_detail:
                self.stats_label.configure(text=f"{base_stats} · {warning_detail}")
                self._set_status(
                    "Завантаження завершено успішно. Під час завантаження виникла незначна помилка (деталі в журналі).",
                    COLORS["warning"],
                )
                self._log(f"~ {message}")
            else:
                self.stats_label.configure(text=base_stats)
                self._set_status(message, COLORS["success"])
                self._log(f"✓ {message}")
        else:
            self.progress_bar.set(0)
            badge_txt = (error_badge or "").strip() or summarize_ytdlp_error_badge(message)
            self.stats_label.configure(text=badge_txt)
            if message == CHROME_COOKIE_LOCK_HINT:
                self._set_status(CHROME_COOKIE_LOCK_HINT, COLORS["warning"])
            else:
                self._set_status("Помилка завантаження (деталі в журналі).", COLORS["danger"])
            self._log(f"✕ {message}")

        if success and self.sound_finish_var.get() and sys.platform == "win32":
            try:
                import winsound

                winsound.MessageBeep(winsound.MB_OK)
            except Exception:
                pass

    def _cancel_download(self) -> None:
        if not self.is_downloading and not self.active_processes:
            return
        if not self._ask_confirm(
            title="Зупинка завантаження",
            message="Зупинити поточне завантаження?",
            confirm_text="Так, зупинити",
            cancel_text="Продовжити",
            danger=True,
            icon_emoji="⏹",
        ):
            return
        if not self.is_downloading and not self.active_processes:
            return
        self.cancel_requested = True
        self.cancel_event.set()
        self._set_status("Скасування та очищення тимчасових файлів...", COLORS["warning"])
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
                self._set_queue_item_status(it, QUEUE_WAITING)

        # Миттєво повертаємо інтерфейс у робочий стан, не чекаючи завершення фонового потоку
        self.is_downloading = False
        self._set_indeterminate(False)
        self._set_controls_busy(False, downloading=False)
        self.progress_bar.set(0)
        self.stats_label.configure(text="Скасовано")
        self._set_status("Скасовано. Тимчасові файли видалено.", COLORS["warning"])

        self.after(400, lambda: self._cleanup_session_junk(preserve_active_preview=True))
        self.after(1000, lambda: self._cleanup_session_junk(preserve_active_preview=True))

    # ------------------------------------------------------------------
    # Оновлення yt-dlp (yt-dlp.exe -U --update-to nightly)
    # ------------------------------------------------------------------
    def _start_update_ytdlp(self) -> None:
        if self.is_downloading or self.is_updating or self.is_bootstrapping_ytdlp:
            return

        ytdlp_exe = find_ytdlp_exe()
        if ytdlp_exe is None:
            self.is_bootstrapping_ytdlp = True
            self._set_controls_busy(True, downloading=False)
            self._set_status("Завантаження yt-dlp.exe з GitHub...", COLORS["text"])
            self._log("─" * 56)
            self._log("yt-dlp.exe не знайдено — завантаження останньої версії з GitHub...")
            threading.Thread(
                target=self._bootstrap_ytdlp_worker,
                args=(self._start_update_ytdlp,),
                daemon=True,
            ).start()
            return

        self.is_updating = True
        self._set_controls_busy(True, downloading=False)
        self.update_btn.configure(text="Оновлення...")
        self._set_indeterminate(True)
        self._set_status("Оновлення yt-dlp.exe (nightly)...", COLORS["text"])
        self.stats_label.configure(text="update")
        self._log("─" * 56)
        self._log("Виконується: yt-dlp.exe -U --update-to nightly")

        threading.Thread(
            target=self._run_update_worker, args=(ytdlp_exe,), daemon=True
        ).start()

    def _run_update_worker(self, ytdlp_exe: Path) -> None:
        cmd = [str(ytdlp_exe), "-U", "--update-to", "nightly"]
        proc: subprocess.Popen | None = None
        try:
            proc = subprocess.Popen(
                cmd,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                encoding="utf-8",
                errors="replace",
                bufsize=1,
                env=make_utf8_env(),
                creationflags=CREATE_NO_WINDOW,
            )
            self._register_proc(proc)
            assert proc.stdout is not None
            for raw_line in proc.stdout:
                line = raw_line.strip()
                if line:
                    self._post_ui(self._log, line)
            code = proc.wait()
        except Exception as exc:
            self._post_ui(self._finish_update, False, f"Помилка оновлення: {exc}")
            return
        finally:
            if proc is not None:
                self._unregister_proc(proc)

        self._impersonate_chrome_supported = None
        if code == 0:
            self._post_ui(self._finish_update, True, "yt-dlp.exe успішно оновлено (nightly)!")
        else:
            self._post_ui(self._finish_update,
                False,
                f"Не вдалося оновити yt-dlp.exe (код {code}).",
            )

    def _finish_update(self, success: bool, message: str) -> None:
        self.is_updating = False
        self._set_indeterminate(False)
        self._set_controls_busy(False, downloading=False)
        self.update_btn.configure(text="↻ Оновити yt-dlp")

        if success:
            self.progress_bar.set(1.0)
            self.stats_label.configure(text="Оновлено")
            self._set_status(message, COLORS["success"])
            self._log(f"✓ {message}")
        else:
            self.progress_bar.set(0)
            self.stats_label.configure(text="Помилка")
            self._set_status(message, COLORS["danger"])
            self._log(f"✕ {message}")

    # ------------------------------------------------------------------
    # Системний трей, локальний IPC, вікно плагіна та чистий вихід
    # ------------------------------------------------------------------
    def _init_tray_and_ipc(self, start_in_tray: bool = False) -> None:
        self._ipc_server = LocalIPCServer(self)
        self._ipc_server.start()
        if sys.platform == "win32":
            self._ensure_tray_started()
            if start_in_tray:
                self._hidden_in_tray = True
                self._debug_log("TRAY", "Запуск одразу в системному треї (--minimized-tray)")

    def _ensure_tray_started(self) -> None:
        if sys.platform != "win32":
            return
        if self._tray_controller is None:
            self._tray_controller = Win32TrayController(
                ico_path=resource_path("icon.ico"),
                tooltip=f"{APP_NAME} v{APP_VERSION} — Завантажувач відео та аудіо",
                on_open=lambda: self._post_ui(self.restore_from_tray),
                on_paste_open=lambda: self._post_ui(self.restore_and_paste_from_tray),
                on_exit=lambda: self._post_ui(self.quit_completely),
            )
        self._tray_controller.start()

    def _startup_maintenance_worker(self, extra_ext_id: str) -> None:
        removed_n, freed_b = cleanup_orphan_temp_files()
        self._debug_log(
            "TEMP_CLEANUP",
            f"Перевірка сирітського кешу %TEMP%: видалено {removed_n} файлів ({freed_b // 1024} КБ)",
        )
        auto_sync_native_host_if_registered(
            extra_ext_id=extra_ext_id,
            debug_log_fn=self._debug_log,
        )

    def _open_plugin_setup_dialog(self) -> None:
        if self.plugin_window is not None and self.plugin_window.winfo_exists():
            self.plugin_window.focus_force()
            self.plugin_window.lift()
            return
        self.plugin_window = CTkPluginSetupDialog(self)

    def _open_about_dialog(self) -> None:
        if self.about_window is not None and self.about_window.winfo_exists():
            self.about_window.focus_force()
            self.about_window.lift()
            return

        dlg = ctk.CTkToplevel(self)
        dlg.title(APP_NAME)
        dlg.resizable(False, False)
        dlg.configure(fg_color=COLORS["bg"])
        dlg.transient(self)
        self.about_window = dlg

        ico_after_id: list[str | None] = [None]
        ico_file = resource_path("icon.ico")
        if sys.platform == "win32" and ico_file.is_file():
            try:
                def _apply_about_icon(p: str = str(ico_file)) -> None:
                    ico_after_id[0] = None
                    if dlg.winfo_exists():
                        try:
                            dlg.iconbitmap(p)
                        except Exception:
                            pass

                ico_after_id[0] = dlg.after(210, _apply_about_icon)
            except Exception:
                pass

        logo_holder: dict[str, Any] = {"img": None, "lbl": None}

        def _close_about() -> None:
            if ico_after_id[0] is not None:
                try:
                    dlg.after_cancel(ico_after_id[0])
                except Exception:
                    pass
                ico_after_id[0] = None
            lbl_w = logo_holder.get("lbl")
            if lbl_w is not None:
                try:
                    inner = getattr(lbl_w, "_label", None)
                    if inner is not None:
                        inner.configure(image="")
                    lbl_w.configure(image=None)
                except Exception:
                    pass
            logo_holder["img"] = None
            self._about_upd_btn = None
            self._about_upd_lbl = None
            try:
                dlg.grab_release()
            except Exception:
                pass
            if self.about_window is dlg:
                self.about_window = None
            if dlg.winfo_exists():
                dlg.destroy()

        dlg.protocol("WM_DELETE_WINDOW", _close_about)
        dlg.bind("<Escape>", lambda _e: _close_about())
        dlg.bind("<Return>", lambda _e: _close_about())

        card = ctk.CTkFrame(
            dlg,
            fg_color=COLORS["card"],
            border_color=COLORS["card_border"],
            border_width=1,
            corner_radius=14,
        )
        card.pack(fill="both", expand=True, padx=14, pady=14)

        top_row = ctk.CTkFrame(card, fg_color="transparent")
        top_row.pack(fill="x", padx=20, pady=(18, 12))

        Image, _ = _get_pil()
        if Image is not None:
            for nm in ("icon.png", "icon.ico"):
                lp = resource_path(nm)
                if lp.is_file():
                    try:
                        pil_logo = Image.open(lp).convert("RGBA")
                        ctk_logo = ctk.CTkImage(
                            light_image=pil_logo,
                            dark_image=pil_logo,
                            size=(48, 48),
                        )
                        logo_holder["img"] = ctk_logo
                        logo_lbl = ctk.CTkLabel(top_row, text="", image=ctk_logo)
                        logo_lbl.pack(side="left", padx=(0, 14))
                        logo_holder["lbl"] = logo_lbl
                        break
                    except Exception:
                        pass

        head_col = ctk.CTkFrame(top_row, fg_color="transparent")
        head_col.pack(side="left", fill="x", expand=True)

        name_line = ctk.CTkFrame(head_col, fg_color="transparent")
        name_line.pack(anchor="w")

        ctk.CTkLabel(
            name_line,
            text=APP_NAME,
            font=ctk.CTkFont(family="Segoe UI", size=20, weight="bold"),
            text_color=COLORS["text"],
        ).pack(side="left", padx=(0, 8))

        ctk.CTkLabel(
            name_line,
            text=f"ver. {APP_VERSION}",
            font=ctk.CTkFont(family="Consolas", size=12, weight="bold"),
            fg_color=COLORS["secondary"],
            text_color=COLORS["accent"],
            corner_radius=6,
            padx=8,
            pady=2,
        ).pack(side="left")

        ctk.CTkLabel(
            head_col,
            text="Про програму YoinkDL",
            font=ctk.CTkFont(family="Segoe UI", size=12),
            text_color=COLORS["text_muted"],
        ).pack(anchor="w", pady=(2, 0))

        desc_txt = (
            "Портативний завантажувач та медіаінструмент для Windows із підтримкою YouTube, "
            "TikTok, Suno, фото-галерей (gallery-dl), понад 1000 сайтів і локальних медіафайлів з ПК. "
            "Підтримує покадрову обрізку на таймлайні, GIF, стиснення ≤ 10 МБ, прев'ю (ffplay), "
            "GPU-прискорення, роботу в треї та автономний плагін для браузерів."
        )
        ctk.CTkLabel(
            card,
            text=desc_txt,
            font=ctk.CTkFont(family="Segoe UI", size=12),
            text_color=COLORS["text"],
            justify="left",
            anchor="w",
            wraplength=460,
        ).pack(fill="x", padx=20, pady=(0, 10))

        note_box = ctk.CTkFrame(
            card,
            fg_color=COLORS["input_bg"],
            border_color=COLORS["card_border"],
            border_width=1,
            corner_radius=10,
        )
        note_box.pack(fill="x", padx=20, pady=(0, 10))

        note_txt = (
            "Програма є некомерційною та створена для особистого використання.\n"
            "Працює повністю локально без телеметрії, реклами чи сторонніх серверів "
            "на базі відкритих інструментів: yt-dlp, gallery-dl, FFmpeg, Deno та CustomTkinter."
        )
        ctk.CTkLabel(
            note_box,
            text=note_txt,
            font=ctk.CTkFont(family="Segoe UI", size=11),
            text_color=COLORS["text_muted"],
            justify="left",
            anchor="w",
            wraplength=436,
        ).pack(fill="x", padx=12, pady=10)

        gh_row = ctk.CTkFrame(card, fg_color="transparent")
        gh_row.pack(fill="x", padx=20, pady=(0, 8))

        ctk.CTkLabel(
            gh_row,
            text="GitHub:",
            font=ctk.CTkFont(family="Segoe UI", size=11, weight="bold"),
            text_color=COLORS["text_muted"],
        ).pack(side="left", padx=(0, 6))

        gh_link_font_normal = ctk.CTkFont(family="Consolas", size=11, underline=False)
        gh_link_font_hover = ctk.CTkFont(family="Consolas", size=11, underline=True)
        gh_link_lbl = ctk.CTkLabel(
            gh_row,
            text=GITHUB_REPO_URL,
            font=gh_link_font_normal,
            text_color=COLORS["accent"],
            cursor="hand2",
        )
        gh_link_lbl.pack(side="left")
        gh_link_lbl.bind(
            "<Enter>",
            lambda _e: gh_link_lbl.configure(font=gh_link_font_hover, text_color=COLORS["text"]),
            add="+",
        )
        gh_link_lbl.bind(
            "<Leave>",
            lambda _e: gh_link_lbl.configure(font=gh_link_font_normal, text_color=COLORS["accent"]),
            add="+",
        )
        gh_link_lbl.bind(
            "<Button-1>",
            lambda _e: open_external_url(GITHUB_REPO_URL),
            add="+",
        )

        init_status = ""
        init_color = COLORS["text_muted"]
        if self._latest_update_info is not None and self._latest_update_info.is_newer:
            init_status = f"⬆ Доступна нова версія v{self._latest_update_info.version_str}!"
            init_color = COLORS["success"]

        upd_status_lbl = ctk.CTkLabel(
            card,
            text=init_status,
            font=ctk.CTkFont(family="Segoe UI", size=11),
            text_color=init_color,
            anchor="w",
            height=18,
        )
        upd_status_lbl.pack(fill="x", padx=20, pady=(0, 8))
        self._about_upd_lbl = upd_status_lbl

        btn_row = ctk.CTkFrame(card, fg_color="transparent")
        btn_row.pack(fill="x", padx=20, pady=(0, 16))

        check_upd_btn = ctk.CTkButton(
            btn_row,
            text="↻ Перевірити оновлення",
            font=ctk.CTkFont(family="Segoe UI", size=12, weight="bold"),
            fg_color=COLORS["secondary"],
            hover_color=COLORS["secondary_hover"],
            text_color=COLORS["text"],
            width=192,
            height=34,
            corner_radius=8,
            command=self._trigger_manual_update_check,
        )
        check_upd_btn.pack(side="left")
        self._about_upd_btn = check_upd_btn

        close_btn = ctk.CTkButton(
            btn_row,
            text="Закрити",
            font=ctk.CTkFont(family="Segoe UI", size=13, weight="bold"),
            fg_color=COLORS["accent"],
            hover_color=COLORS["accent_hover"],
            text_color=COLORS["text"],
            width=112,
            height=34,
            corner_radius=8,
            command=_close_about,
        )
        close_btn.pack(side="right")
        dlg._close_btn = close_btn  # type: ignore[attr-defined]
        dlg._close_about = _close_about  # type: ignore[attr-defined]
        dlg._check_upd_btn = check_upd_btn  # type: ignore[attr-defined]

        dlg.update_idletasks()
        dw = max(500, dlg.winfo_reqwidth())
        dh = max(340, dlg.winfo_reqheight())
        try:
            self.update_idletasks()
            px = max(20, self.winfo_rootx() + (self.winfo_width() - dw) // 2)
            py = max(20, self.winfo_rooty() + (self.winfo_height() - dh) // 2)
            dlg.geometry(f"{dw}x{dh}+{px}+{py}")
        except Exception:
            dlg.geometry(f"{dw}x{dh}")

        dlg.lift()
        dlg.focus_force()
        try:
            dlg.grab_set()
        except Exception:
            pass

    def _start_silent_update_check(self) -> None:
        if self._ui_closing:
            return
        threading.Thread(target=self._silent_update_check_worker, daemon=True).start()

    def _silent_update_check_worker(self) -> None:
        try:
            info = check_github_latest_release(current_version=APP_VERSION, timeout=8.0)
            if info is not None and info.is_newer:
                self._debug_log(
                    "UPDATE",
                    f"Тиха перевірка: доступний реліз {info.tag_name} ({info.asset_name or 'без ZIP'})",
                )
                self._post_ui(self._apply_detected_update, info)
        except Exception:
            pass

    def _apply_detected_update(self, info: ReleaseUpdateInfo) -> None:
        if self._ui_closing or not info.is_newer:
            return
        self._latest_update_info = info
        try:
            self.header_update_btn.configure(text=f"⬆ v{info.version_str}")
            if not self.header_update_btn.winfo_manager():
                self.header_update_btn.pack(side="left", padx=(6, 0))
        except Exception:
            pass

    def _open_update_dialog(self, info: ReleaseUpdateInfo | None = None) -> None:
        target_info = info or self._latest_update_info
        if target_info is None:
            return
        if self.update_window is not None and self.update_window.winfo_exists():
            self.update_window.focus_force()
            self.update_window.lift()
            return
        self.update_window = CTkUpdateDialog(self, target_info)

    def _trigger_manual_update_check(self) -> None:
        if self._manual_update_checking:
            return
        self._manual_update_checking = True
        if self._about_upd_btn is not None and self._about_upd_btn.winfo_exists():
            self._about_upd_btn.configure(state="disabled", text="Перевірка...")
        if self._about_upd_lbl is not None and self._about_upd_lbl.winfo_exists():
            self._about_upd_lbl.configure(
                text="Перевірка оновлень на GitHub...",
                text_color=COLORS["text_muted"],
            )
        threading.Thread(target=self._manual_update_check_worker, daemon=True).start()

    def _manual_update_check_worker(self) -> None:
        info, status_kind = fetch_github_latest_release(current_version=APP_VERSION, timeout=8.0)
        self._post_ui(self._on_manual_update_check_done, info, status_kind)

    def _on_manual_update_check_done(
        self,
        info: ReleaseUpdateInfo | None,
        status_kind: str,
    ) -> None:
        self._manual_update_checking = False
        if self._about_upd_btn is not None and self._about_upd_btn.winfo_exists():
            self._about_upd_btn.configure(state="normal", text="↻ Перевірити оновлення")

        lbl = self._about_upd_lbl if (self._about_upd_lbl is not None and self._about_upd_lbl.winfo_exists()) else None
        if info is not None and info.is_newer:
            self._apply_detected_update(info)
            if lbl is not None:
                lbl.configure(
                    text=f"⬆ Доступна нова версія v{info.version_str}!",
                    text_color=COLORS["success"],
                )
            if self.about_window is not None and self.about_window.winfo_exists():
                close_fn = getattr(self.about_window, "_close_about", None)
                if callable(close_fn):
                    close_fn()
            self._open_update_dialog(info)
            return

        if status_kind in ("ok", "no_releases"):
            if lbl is not None:
                lbl.configure(
                    text=f"✓ У вас актуальна версія (ver. {APP_VERSION})",
                    text_color=COLORS["success"],
                )
        elif status_kind == "rate_limit":
            if lbl is not None:
                lbl.configure(
                    text="Перевищено ліміт запитів GitHub API — спробуйте пізніше.",
                    text_color=COLORS["warning"],
                )
        else:
            if lbl is not None:
                lbl.configure(
                    text="Не вдалося з'єднатися з GitHub. Перевірте інтернет.",
                    text_color=COLORS["danger"],
                )

    def _launch_update_bat_and_exit(self, bat_path: Path) -> None:
        creation_flags = CREATE_NO_WINDOW | getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0x00000200)
        subprocess.Popen(
            ["cmd.exe", "/c", str(bat_path)],
            cwd=str(bat_path.parent),
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            close_fds=True,
            creationflags=creation_flags,
        )
        self._ui_closing = True
        if self._ui_pump_after_id is not None:
            try:
                self.after_cancel(self._ui_pump_after_id)
            except Exception:
                pass
            self._ui_pump_after_id = None
        self.cancel_requested = True
        try:
            self._save_config()
        except Exception:
            pass
        if self._ipc_server is not None:
            try:
                self._ipc_server.stop()
            except Exception:
                pass
            self._ipc_server = None
        if self._tray_controller is not None:
            try:
                self._tray_controller.stop()
            except Exception:
                pass
            self._tray_controller = None
        try:
            self._stop_ffplay_preview()
        except Exception:
            pass
        with self._proc_lock:
            procs = list(self.active_processes | self.preview_processes)
        for p in procs:
            kill_process_tree(p)
        try:
            self._cleanup_session_junk()
        except Exception:
            pass
        os._exit(0)

    def hide_to_tray(self) -> None:
        if sys.platform != "win32":
            self.iconify()
            return
        self._ensure_tray_started()
        try:
            cur_st = self.state()
            if cur_st == "zoomed":
                self._was_zoomed_before_tray = True
                self._window_maximized = True
            elif cur_st == "normal":
                self._was_zoomed_before_tray = False
                self._capture_normal_geometry()
        except Exception:
            pass
        self._hidden_in_tray = True
        self.withdraw()
        self._debug_log("TRAY", "Вікно сховано в системний трей")

    def restore_from_tray(self) -> None:
        was_hidden = self._hidden_in_tray
        self._hidden_in_tray = False
        try:
            self.deiconify()
            if self._was_zoomed_before_tray or self._window_maximized:
                self.state("zoomed")
            else:
                self.state("normal")
        except Exception:
            pass

        # Обхід Windows Foreground Lock для надійного виведення вікна поверх браузера
        try:
            self.attributes("-topmost", True)
            self.lift()
            self.focus_force()
            if sys.platform == "win32":
                user32 = ctypes.windll.user32
                kernel32 = ctypes.windll.kernel32
                hwnd = int(user32.GetParent(self.winfo_id()) or self.winfo_id())
                fg_hwnd = user32.GetForegroundWindow()
                fg_tid = user32.GetWindowThreadProcessId(fg_hwnd, None) if fg_hwnd else 0
                cur_tid = kernel32.GetCurrentThreadId()
                attached = False
                if fg_tid and fg_tid != cur_tid:
                    attached = bool(user32.AttachThreadInput(fg_tid, cur_tid, True))
                try:
                    SW_SHOW = 5
                    user32.ShowWindow(wintypes.HWND(hwnd), SW_SHOW)
                    user32.BringWindowToTop(wintypes.HWND(hwnd))
                    user32.SetForegroundWindow(wintypes.HWND(hwnd))
                finally:
                    if attached:
                        user32.AttachThreadInput(fg_tid, cur_tid, False)
            self.after(180, lambda: self.attributes("-topmost", False))
        except Exception:
            pass

        self._apply_window_icon()
        self.after(120, self._apply_window_icon)
        self.after(60, lambda: self._refresh_responsive_layout(force_timeline=True))
        if was_hidden:
            self._debug_log("TRAY", "Вікно розгорнуто з системного трею")

    def restore_and_paste_from_tray(self) -> None:
        self.restore_from_tray()
        self.after(40, self._paste_from_clipboard)

    def _apply_plugin_mode_code(self, mode_code: str) -> None:
        mc = (mode_code or "").strip().lower()
        if mc == "mp3":
            self.mode_switch.set(MODE_AUDIO)
            if self.audio_quality_var.get() == AUDIO_Q_M4A:
                self.audio_quality_var.set(AUDIO_Q_MP3_320)
            self._on_mode_changed(MODE_AUDIO)
        elif mc == "m4a":
            self.mode_switch.set(MODE_AUDIO)
            self.audio_quality_var.set(AUDIO_Q_M4A)
            self._on_mode_changed(MODE_AUDIO)
        elif mc == "video":
            self.mode_switch.set(MODE_VIDEO)
            self._on_mode_changed(MODE_VIDEO)

    def _ipc_open_url_on_main(self, url: str, mode_code: str = "") -> None:
        self.restore_from_tray()
        if mode_code:
            self._apply_plugin_mode_code(mode_code)
        clean_u = (url or "").strip()
        if not clean_u:
            return
        self.url_entry.delete(0, "end")
        self.url_entry.insert(0, clean_u)
        self._set_status("Посилання передано з браузера — перевірка...", COLORS["text"])
        self._start_inspect_url(force=True)

    def _ipc_add_to_queue_on_main(self, url: str, mode_code: str = "video") -> None:
        clean_u = (url or "").strip()
        if not clean_u:
            return
        mc = (mode_code or "video").strip().lower()
        if mc == "mp3":
            q_mode = MODE_AUDIO
            saved_aq = self.audio_quality_var.get()
            q_aq = saved_aq if saved_aq in (AUDIO_Q_MP3_320, AUDIO_Q_MP3_192) else AUDIO_Q_MP3_320
        elif mc == "m4a":
            q_mode = MODE_AUDIO
            q_aq = AUDIO_Q_M4A
        else:
            q_mode = MODE_VIDEO
            q_aq = self.audio_quality_var.get()

        self._queue_id_counter += 1
        item = QueueItem(
            item_id=self._queue_id_counter,
            url=clean_u,
            title="",
            mode=q_mode,
            quality=self.quality_var.get(),
            audio_quality=q_aq,
            mute_audio=False,
            output_dir=self.output_dir_var.get().strip() or get_default_downloads_dir(),
            allow_overwrite=bool(self.overwrite_var.get()),
            allow_playlist=False,
            clip_enabled=False,
            clip_start="",
            clip_end="",
            clip_output_mode=CLIP_OUT_MP4,
            cookies_browser=self.cookies_var.get(),
            cookies_file=self.cookies_file_var.get().strip(),
            sponsorblock=bool(self.sponsorblock_var.get()),
            gpu_accel=bool(self.gpu_accel_var.get()),
            fast_cut=bool(self.fast_cut_var.get()),
            filename_template=self.template_var.get(),
            speed_limit=self.speed_limit_var.get(),
            clean_filenames=bool(self.clean_names_var.get()),
            status=QUEUE_WAITING,
        )
        self.download_queue.append(item)
        self._render_queue_item_row(item)
        self._update_queue_tab_counter()
        self._log(f"📥 [Плагін] Додано в чергу ({len(self.download_queue)}): {clean_u}")
        self._set_status(
            f"Додано з плагіна в чергу ({len(self.download_queue)}).",
            COLORS["success"],
        )

    def _on_window_close_requested(self) -> None:
        """Обробляє натискання хрестика вікна (WM_DELETE_WINDOW): у трей або повний вихід."""
        if sys.platform == "win32" and bool(self.close_to_tray_var.get()):
            self.hide_to_tray()
            return
        self.quit_completely()

    def quit_completely(self) -> None:
        self._on_close()

    def _on_close(self) -> None:
        self._ui_closing = True
        if self._ui_pump_after_id is not None:
            try:
                self.after_cancel(self._ui_pump_after_id)
            except Exception:
                pass
            self._ui_pump_after_id = None
        self._inspect_req_id += 1
        self._filmstrip_gen_id += 1
        self._thumb_req_id += 1
        self.cancel_requested = True
        try:
            if not self._hidden_in_tray:
                cur_state = self.state()
                self._window_maximized = cur_state == "zoomed"
                if cur_state == "normal":
                    self._capture_normal_geometry()
        except Exception:
            pass
        self._save_config()
        if self._ipc_server is not None:
            self._ipc_server.stop()
            self._ipc_server = None
        if self._tray_controller is not None:
            self._tray_controller.stop()
            self._tray_controller = None
        self._stop_ffplay_preview()
        with self._proc_lock:
            procs = list(self.active_processes | self.preview_processes)
        for p in procs:
            kill_process_tree(p)
        self._cleanup_session_junk()
        self.destroy()


def parse_cli_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(add_help=False)
    parser.add_argument("--minimized-tray", action="store_true", default=False)
    parser.add_argument("--open-url", type=str, default="")
    parser.add_argument("--queue-url", type=str, default="")
    parser.add_argument("--mode", type=str, default="")
    parser.add_argument("--ignore-pid", type=int, default=0)
    args, _ = parser.parse_known_args(argv)
    return args


def main() -> None:
    prepend_app_dir_to_path()
    cli = parse_cli_args()

    # Single-Instance перевірка: якщо YoinkDL уже працює — передаємо команду і виходимо
    if cli.queue_url:
        if send_ipc_to_running_instance(
            "/add_to_queue",
            {"url": cli.queue_url, "mode": cli.mode or "video"},
            ignore_pid=cli.ignore_pid,
        ):
            if not cli.minimized_tray:
                send_ipc_to_running_instance("/focus", {}, ignore_pid=cli.ignore_pid)
            return
    elif cli.open_url:
        if send_ipc_to_running_instance(
            "/open_url",
            {"url": cli.open_url, "mode": cli.mode or ""},
            ignore_pid=cli.ignore_pid,
        ):
            return
    else:
        if send_ipc_to_running_instance("/focus", {}, ignore_pid=cli.ignore_pid):
            return

    if sys.platform == "win32":
        try:
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(
                APP_USER_MODEL_ID
            )
        except Exception:
            pass

    app = YoinkDLApp(
        start_in_tray=bool(cli.minimized_tray),
        initial_open_url=cli.open_url,
        initial_queue_url=cli.queue_url,
        initial_mode=cli.mode,
    )
    app.mainloop()


if __name__ == "__main__":
    main()
