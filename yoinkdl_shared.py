"""
YoinkDL Shared — pure Python stdlib module shared by YoinkDL desktop core and yoinkdl_host.exe.
Zero GUI imports (no tkinter, customtkinter, webview, PIL).
"""

from __future__ import annotations

import argparse
from collections import deque
import ctypes
import hashlib
import html
import json
import os
import re
import shutil
import stat
import struct
import subprocess
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import webbrowser
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any, Callable

if sys.platform == "win32":
    from ctypes import wintypes
    import winreg


APP_NAME = "YoinkDL"
APP_VERSION = "11.4.1"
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
FFMPEG_SHARED_DLL_PATTERNS: tuple[str, ...] = ("av*.dll", "sw*.dll", "postproc*.dll")
YTDLP_VIDEO_SORT_SPEC = "res,vcodec:h264,acodec:aac,ext:mp4:m4a"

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
MODE_AUDIO_MP3 = "🎵 Аудіо (MP3 · 320 kbps)"
MODE_AUDIO_M4A = "🎵 Аудіо (Оригінал M4A)"
ALL_MODES = [MODE_VIDEO, MODE_AUDIO]

AUDIO_Q_MP3_320 = "MP3 · 320 kbps"
AUDIO_Q_MP3_192 = "MP3 · 192 kbps"
AUDIO_Q_M4A = "Оригінал (M4A)"
AUDIO_QUALITY_OPTIONS = [AUDIO_Q_MP3_320, AUDIO_Q_MP3_192, AUDIO_Q_M4A]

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

CREATE_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000)
DETACHED_PROCESS = getattr(subprocess, "DETACHED_PROCESS", 0x00000008)
CREATE_NEW_PROCESS_GROUP = getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0x00000200)

SUNO_BROWSER_UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/131.0.0.0 Safari/537.36"
)

TEMP_FILE_REGEX = re.compile(
    r"(\.part(?:-Frag\d+)?$|\.ytdl$|\.temp\.(?:mp4|gif|mkv|webm|m4a|mp3)$|"
    r"(?:^|[._-])palette[._-]?\w*\.png$|\.f\d+\.(?:mp4|m4a|webm|mkv|mp3|opus)$|"
    r"\.(?:webp|image)$|^\.suno_(?:src|cover)|^yoinkdl_(?:prev|suno_prev)_)",
    re.IGNORECASE,
)

FINAL_MEDIA_EXTS: tuple[str, ...] = (
    ".mp4", ".mp3", ".m4a", ".gif", ".mkv", ".webm", ".mov", ".opus", ".ogg", ".wav", ".flac", ".aac",
)

# Хвіст імені після "<stem>", який мають лише проміжні файли yt-dlp / FFmpeg
_YTDLP_FORMAT_ID = r"\.f(?:\d[\w-]*|(?:hls|dash|http)[\w.-]*?)"
_OWNED_STEM_TAIL_REGEX = re.compile(
    rf"^(?:(?:{_YTDLP_FORMAT_ID})?(?:\.temp)?(?:\.\w{{2,5}})?(?:\.part(?:-Frag\d+)?(?:\.part)?|\.ytdl)"
    rf"|{_YTDLP_FORMAT_ID}\.(?:mp4|m4a|webm|mkv|mp3|opus)"
    r"|\.temp\.(?:mp4|gif|mkv|webm|m4a|mp3)"
    r"|[._-]palette[._-]?\w*\.png"
    r"|\.(?:webp|image))$",
    re.IGNORECASE,
)


def add_media_stem(stems: set[str], filepath: str) -> None:
    """Запам'ятовує базову назву файлу активного завантаження (без .fNNN / .temp)."""
    stem = Path(str(filepath or "")).stem
    stem = re.sub(rf"(?:{_YTDLP_FORMAT_ID}|\.temp)$", "", stem, flags=re.IGNORECASE)
    if stem:
        stems.add(stem)


def is_owned_temp_file(filename: str, stems: set[str] | tuple[str, ...] = (), pid: int | None = None) -> bool:
    """
    True лише для тимчасового файлу, який належить YoinkDL:
    - за PID: наші власні імена з PID процесу;
    - за "stem.": проміжний файл активного завантаження з відомою базовою назвою.
    Файли користувача без такої ознаки ніколи не вважаються тимчасовими.
    """
    name = str(filename or "")
    low = name.lower()
    if pid is not None:
        if re.search(rf"\.{pid}(?:_\d+)+\.temp\.\w+$", low):
            return True
        if re.match(rf"^(?:\.suno_(?:src|cover_raw|cover)|yoinkdl_(?:suno_)?prev)_{pid}_", low):
            return True
    for stem in stems:
        if stem and low.startswith(stem.lower()):
            if _OWNED_STEM_TAIL_REGEX.match(name[len(stem):]):
                return True
    return False


def cleanup_owned_temp_files(
    output_dir: str,
    pre_existing: set[str],
    start_time: float,
    stems: set[str] | tuple[str, ...] = (),
    pid: int | None = None,
) -> None:
    """Видаляє лише власні тимчасові файли. Наявні раніше — тільки .part/.ytdl, які ми дописували."""
    try:
        names = os.listdir(output_dir)
    except OSError:
        return
    for fname in names:
        if not is_owned_temp_file(fname, stems, pid):
            continue
        fp = Path(output_dir) / fname
        try:
            if not fp.is_file():
                continue
            if fname in pre_existing:
                resumed = re.search(r"\.(?:part(?:-Frag\d+)?|ytdl)$", fname, re.IGNORECASE)
                if not resumed or fp.stat().st_mtime < start_time - 2.0:
                    continue
            fp.unlink(missing_ok=True)
        except OSError:
            pass


def resolve_final_file(
    output_dir: str,
    pre_existing: set[str],
    detected_filepath: str | None,
    start_time: float,
    allowed_stems: set[str] | tuple[str, ...] = (),
) -> str | None:
    """Знаходить готовий файл. Запасний пошук бере лише медіафайли з назвою поточного завантаження."""
    if detected_filepath and os.path.isfile(detected_filepath):
        return detected_filepath
    stems = set(allowed_stems)
    if detected_filepath:
        add_media_stem(stems, detected_filepath)
        base = Path(detected_filepath)
        own: set[str] = set()
        add_media_stem(own, detected_filepath)
        for stem in own:
            for ext in FINAL_MEDIA_EXTS:
                cand = base.with_name(stem + ext)
                if cand.is_file():
                    return str(cand)
    wanted = {s.lower() for s in stems}
    wanted |= {clean_title_string(s).lower() for s in stems if clean_title_string(s)}
    if not wanted:
        return None
    found: list[tuple[float, str]] = []
    try:
        for fn in os.listdir(output_dir):
            fp = Path(output_dir) / fn
            if fp.suffix.lower() not in FINAL_MEDIA_EXTS or fp.stem.lower() not in wanted:
                continue
            if TEMP_FILE_REGEX.search(fn) or not fp.is_file():
                continue
            mt = fp.stat().st_mtime
            if fn not in pre_existing or mt >= start_time - 2.0:
                found.append((mt, str(fp)))
    except OSError:
        return None
    return max(found)[1] if found else None


def resolve_external_mode(mode: str, saved_audio_quality: str = "") -> dict[str, str]:
    """Перетворює формат із розширення / CLI (video, audio, mp3, m4a) на поля завдання."""
    low = str(mode or "").strip().lower()
    if low == "m4a":
        return {"mode": MODE_AUDIO, "audio_quality": AUDIO_Q_M4A}
    if low == "mp3":
        quality = saved_audio_quality if saved_audio_quality in (AUDIO_Q_MP3_320, AUDIO_Q_MP3_192) else AUDIO_Q_MP3_320
        return {"mode": MODE_AUDIO, "audio_quality": quality}
    if low == "audio":
        return {"mode": MODE_AUDIO}
    return {"mode": MODE_VIDEO}


def fetch_expected_sha256(download_url: str, timeout: float = 15.0) -> str:
    """Читає SHA2-256SUMS поруч із файлом релізу. Порожній рядок — суми недоступні."""
    base, _, asset = str(download_url or "").rpartition("/")
    if not base or not asset:
        return ""
    try:
        req = urllib.request.Request(f"{base}/SHA2-256SUMS", headers={"User-Agent": f"{APP_NAME}/{APP_VERSION}"})
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            text = resp.read().decode("utf-8", errors="replace")
    except Exception:
        return ""
    for line in text.splitlines():
        parts = line.split()
        if len(parts) == 2 and parts[1].lstrip("*") == asset and re.fullmatch(r"[0-9a-fA-F]{64}", parts[0]):
            return parts[0].lower()
    return ""


def check_download_sha256(file_path: Path, download_url: str, log_cb: Callable[[str], None] | None = None) -> None:
    """Кидає RuntimeError, якщо SHA-256 не збігається. Якщо суми недоступні — пише про це в журнал."""
    expected = fetch_expected_sha256(download_url)
    if not expected:
        if log_cb is not None:
            log_cb(f"⚠ SHA2-256SUMS недоступний — {file_path.name} не перевірено за контрольною сумою.")
        return
    digest = hashlib.sha256()
    with file_path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            digest.update(chunk)
    if digest.hexdigest() != expected:
        raise RuntimeError("Контрольна сума SHA-256 завантаженого файлу не збігається.")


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


def get_webview_storage_dir() -> Path:
    """Повертає стандартну директорію профілю Edge WebView2 для YoinkDL."""
    local_appdata = os.environ.get("LOCALAPPDATA") or os.environ.get("TEMP") or str(get_app_dir())
    return Path(local_appdata) / "YoinkDL" / "WebView2"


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
        kernel32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
        kernel32.OpenProcess.restype = wintypes.HANDLE
        kernel32.GetExitCodeProcess.argtypes = [wintypes.HANDLE, ctypes.POINTER(wintypes.DWORD)]
        kernel32.GetExitCodeProcess.restype = wintypes.BOOL
        kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
        kernel32.CloseHandle.restype = wintypes.BOOL
        kernel32.GetLastError.argtypes = []
        kernel32.GetLastError.restype = wintypes.DWORD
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
        "save_to_cache": False,
        "cache_auto_copy": True,
        "cache_ttl_hours": 24,
        "cache_max_mb": 500,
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
        "save_to_cache",
        "cache_auto_copy",
        "log_collapsed",
        "window_maximized",
    ):
        if isinstance(raw.get(bkey), bool):
            cfg[bkey] = raw[bkey]

    saved_ttl = raw.get("cache_ttl_hours")
    if isinstance(saved_ttl, int) and not isinstance(saved_ttl, bool) and saved_ttl in CACHE_TTL_OPTIONS:
        cfg["cache_ttl_hours"] = saved_ttl

    saved_max_mb = raw.get("cache_max_mb")
    if isinstance(saved_max_mb, int) and not isinstance(saved_max_mb, bool) and 50 <= saved_max_mb <= 10000:
        cfg["cache_max_mb"] = saved_max_mb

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


def prepend_app_dir_to_path() -> None:
    """Додає папку програми на початок PATH, щоб yt-dlp і FFmpeg бачили локальні deno.exe / ffmpeg.exe."""
    app_dir_str = str(get_app_dir())
    cur_path = os.environ.get("PATH", "")
    parts = [p for p in cur_path.split(os.pathsep) if p]
    if not parts or os.path.normcase(parts[0]) != os.path.normcase(app_dir_str):
        os.environ["PATH"] = app_dir_str + (os.pathsep + cur_path if cur_path else "")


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


def find_ffplay() -> str | None:
    local_ffplay = get_app_dir() / "ffplay.exe"
    if local_ffplay.is_file():
        return str(local_ffplay)
    in_path = shutil.which("ffplay")
    if in_path:
        return in_path
    return _find_winget_tool("ffplay.exe")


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


def is_audio_mode(mode: str) -> bool:
    return mode in (MODE_AUDIO, MODE_AUDIO_MP3, MODE_AUDIO_M4A)


def is_tiktok_url(url: str) -> bool:
    return "tiktok.com" in url.lower()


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

        if total > 0 and downloaded != total:
            raise RuntimeError("Завантаження gallery-dl.exe обірвалося.")
        check_download_sha256(part_path, dl_url, progress_cb)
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
    cmd.extend(["--", url])
    return cmd


_IMAGE_URL_EXTS: tuple[str, ...] = (".jpg", ".jpeg", ".png", ".webp", ".gif", ".bmp")


def _looks_like_image_entry(media_url: str, item_meta: dict[str, Any]) -> bool:
    ext = str(item_meta.get("extension") or "").strip().lower().lstrip(".")
    if ext in ("jpg", "jpeg", "png", "webp", "gif", "bmp"):
        return True
    if ext in ("mp4", "webm", "mkv", "mov", "m4v", "m4a", "mp3"):
        return False
    low_u = media_url.lower().split("?", 1)[0]
    if low_u.endswith(_IMAGE_URL_EXTS):
        return True
    return "pbs.twimg.com/media/" in media_url.lower() or "format=jpg" in media_url.lower() or "format=png" in media_url.lower()


def parse_gallery_dl_dump_json(raw_json: str, url: str) -> dict[str, Any] | None:
    """Розбирає JSON-вивід `gallery-dl --dump-json` у сумісний з прев'ю словник метаданих."""
    raw = (raw_json or "").strip()
    if not raw:
        return None
    try:
        entries = json.loads(raw)
    except Exception:
        return None
    if not isinstance(entries, list) or not entries:
        return None

    post_meta: dict[str, Any] = {}
    thumbs: list[dict[str, Any]] = []
    media_count = 0
    image_count = 0
    abort_msg = ""

    for item in entries:
        if not isinstance(item, list) or len(item) < 2:
            continue
        tag = item[0]
        if tag == -1 and isinstance(item[1], dict):
            msg = str(item[1].get("message") or item[1].get("error") or "").strip()
            if msg and not abort_msg:
                abort_msg = msg
        elif tag == 2 and isinstance(item[1], dict) and not post_meta:
            post_meta = item[1]
        elif tag == 3 and isinstance(item[1], str):
            media_url = item[1].strip()
            item_meta = item[2] if len(item) >= 3 and isinstance(item[2], dict) else {}
            if not post_meta and item_meta:
                post_meta = item_meta
            media_count += 1
            if media_url.startswith(("http://", "https://")) and _looks_like_image_entry(media_url, item_meta):
                image_count += 1
                thumbs.append(
                    {
                        "url": media_url,
                        "width": int(item_meta.get("width") or 0),
                        "height": int(item_meta.get("height") or 0),
                    }
                )

    if not post_meta and not thumbs and media_count == 0:
        if abort_msg:
            return {"_gallery_error": abort_msg}
        return None

    raw_title = str(post_meta.get("title") or "").strip()
    img_post = post_meta.get("imagePost") if isinstance(post_meta.get("imagePost"), dict) else {}
    if not raw_title and img_post:
        raw_title = str(img_post.get("title") or "").strip()
    if not raw_title:
        content = str(
            post_meta.get("content")
            or post_meta.get("description")
            or post_meta.get("desc")
            or ""
        ).strip()
        if content:
            first_line = next((ln.strip() for ln in content.splitlines() if ln.strip()), "")
            raw_title = first_line[:110]
    title = raw_title or derive_gallery_folder_name(url)

    author_obj = post_meta.get("author") if isinstance(post_meta.get("author"), dict) else {}
    user_obj = post_meta.get("user") if isinstance(post_meta.get("user"), dict) else {}
    uploader = str(
        author_obj.get("nickname")
        or author_obj.get("nick")
        or author_obj.get("name")
        or author_obj.get("uniqueId")
        or user_obj.get("nickname")
        or user_obj.get("nick")
        or user_obj.get("name")
        or user_obj.get("uniqueId")
        or post_meta.get("uploader")
        or post_meta.get("username")
        or "Фото-галерея / Зображення (gallery-dl)"
    ).strip()

    declared_count = 0
    raw_post_count = post_meta.get("count")
    if isinstance(raw_post_count, int) and raw_post_count > 0:
        declared_count = raw_post_count
    if isinstance(img_post.get("images"), list):
        declared_count = max(declared_count, len(img_post["images"]))

    effective_count = max(image_count, declared_count) if (image_count > 0 or declared_count > 0) else media_count
    gallery_truncated = bool(media_count >= 51 and declared_count <= 50)

    return {
        "id": str(post_meta.get("tweet_id") or post_meta.get("id") or derive_gallery_folder_name(url)),
        "title": title,
        "uploader": uploader,
        "duration": 0.0,
        "webpage_url": url,
        "thumbnail": thumbs[0]["url"] if thumbs else None,
        "thumbnails": thumbs,
        "_is_gallery": True,
        "_gallery_count": effective_count,
        "_gallery_truncated": gallery_truncated,
    }


def format_gallery_count_label(info: dict[str, Any] | None) -> str:
    """Повертає текстовий підпис кількості зображень у галереї для прев'ю UI."""
    if not isinstance(info, dict):
        return "Зображення"
    if info.get("_gallery_truncated"):
        return "50+ фото"
    gal_cnt = int(info.get("_gallery_count") or 0)
    return f"{gal_cnt} фото" if gal_cnt > 0 else "Зображення"


def inspect_gallery_dl_metadata(
    gdl_exe: Path,
    url: str,
    cookies_browser: str = COOKIES_NONE,
    cookies_file: str = "",
    timeout_sec: float = 12.0,
) -> tuple[dict[str, Any] | None, str]:
    """Отримує метадані й перші зображення фото-поста/галереї через `gallery-dl.exe --dump-json`."""
    cmd = [
        str(gdl_exe),
        "--no-colors",
        "--range",
        "1-51",
        "--dump-json",
    ]
    cmd.extend(build_cookies_args(cookies_browser, cookies_file))
    cmd.extend(["--", url])
    try:
        res = subprocess.run(
            cmd,
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout_sec,
            env=make_utf8_env(),
            creationflags=CREATE_NO_WINDOW,
        )
    except subprocess.TimeoutExpired:
        return None, "Таймаут отримання метаданих gallery-dl."
    except Exception as exc:
        return None, str(exc)

    err_txt = (res.stderr or "").strip()
    if res.returncode != 0 or not (res.stdout or "").strip():
        return None, err_txt or f"gallery-dl завершився з кодом {res.returncode}"
    parsed = parse_gallery_dl_dump_json(res.stdout, url)
    if parsed is None:
        return None, err_txt or "Не вдалося розібрати JSON gallery-dl."
    if parsed.get("_gallery_error"):
        return None, str(parsed["_gallery_error"])
    return parsed, err_txt


def build_thumbnail_fetch_candidates(
    info: dict[str, Any],
    webpage_url: str = "",
    *,
    prefer_largest: bool = False,
) -> list[tuple[str, dict[str, str]]]:
    """Формує впорядкований список (url, headers) для завантаження прев'ю або обкладинки з fallback."""
    base_headers: dict[str, str] = {"User-Agent": SUNO_BROWSER_UA}
    page_ref = str(webpage_url or info.get("webpage_url") or "").strip()
    if page_ref.startswith(("http://", "https://")):
        parsed_ref = urllib.parse.urlparse(page_ref)
        if parsed_ref.netloc:
            base_headers["Referer"] = f"{parsed_ref.scheme}://{parsed_ref.netloc}/"

    info_hdrs = info.get("http_headers") if isinstance(info.get("http_headers"), dict) else {}

    def _merge_hdrs(extra: Any) -> dict[str, str]:
        merged = dict(base_headers)
        for src in (info_hdrs, extra if isinstance(extra, dict) else {}):
            for k, v in src.items():
                if isinstance(k, str) and isinstance(v, str) and v.strip():
                    merged[k] = v
        return merged

    ranked_list: list[tuple[int, str, dict[str, str]]] = []
    thumbs_list = info.get("thumbnails")
    if isinstance(thumbs_list, list):
        for idx, t in enumerate(thumbs_list):
            if not isinstance(t, dict):
                continue
            u = t.get("url")
            if not isinstance(u, str) or not u.startswith(("http://", "https://")):
                continue
            score = int(t.get("width") or 0) * int(t.get("height") or 0) + int(t.get("preference") or 0) * 1000
            ranked_list.append((score, u, _merge_hdrs(t.get("http_headers"))))
    ranked_list.sort(key=lambda item: item[0], reverse=True)

    ordered: list[tuple[str, dict[str, str]]] = []
    seen_urls: set[str] = set()

    def _add_cand(u: Any, hdrs: dict[str, str]) -> None:
        if isinstance(u, str) and u.startswith(("http://", "https://")) and u not in seen_urls:
            seen_urls.add(u)
            ordered.append((u, hdrs))

    primary_thumb = info.get("thumbnail")
    if not prefer_largest:
        _add_cand(primary_thumb, _merge_hdrs(None))
    for _score, u, hdrs in ranked_list:
        _add_cand(u, hdrs)
    if prefer_largest:
        _add_cand(primary_thumb, _merge_hdrs(None))
    return ordered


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
    if not allow_overwrite:
        idx = 1
        # samefile: на Windows ім'я, що відрізняється лише регістром, — це той самий файл
        while target.exists() and not target.samefile(p):
            target = p.with_name(f"{cleaned}_{idx}{p.suffix}")
            idx += 1
    try:
        safe_atomic_replace(p, target)
        return str(target)
    except OSError:
        return filepath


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


SHORT_CLIP_DEFAULT_THRESHOLD_SEC = 60.0
LONG_CLIP_DEFAULT_END_SEC = 10.0
CLIP_RANGE_MIN_GAP_SEC = 0.2


def compute_default_clip_range(
    duration_sec: float | None,
    start_hint_sec: float | None = None,
    *,
    short_threshold_sec: float = SHORT_CLIP_DEFAULT_THRESHOLD_SEC,
    long_default_len_sec: float = LONG_CLIP_DEFAULT_END_SEC,
) -> tuple[float, float | None]:
    """
    Compute default clip (start_sec, end_sec) range:
    - Unknown duration (<= 0 or None): (start, None) — never invent a fake 10s end.
    - Short video (0 < duration <= 60s, Reels/Shorts/TikTok): full range [start, duration], never exceeding duration.
    - Long video (> 60s): [start, min(duration, start + 10s)].
    """
    dur = float(duration_sec) if isinstance(duration_sec, (int, float)) and duration_sec > 0 else 0.0
    raw_hint = float(start_hint_sec) if isinstance(start_hint_sec, (int, float)) and start_hint_sec > 0 else 0.0
    if dur <= 0.0:
        return (max(0.0, raw_hint), None)

    max_start = max(0.0, dur - CLIP_RANGE_MIN_GAP_SEC)
    start = raw_hint if (0.0 < raw_hint < max_start) else 0.0
    if dur <= short_threshold_sec:
        end = dur
    else:
        end = min(dur, start + long_default_len_sec)
    end = min(dur, max(end, min(dur, start + CLIP_RANGE_MIN_GAP_SEC)))
    return (start, end)


def validate_clip_range(
    clip_start: str,
    clip_end: str,
    duration_sec: float | None = None,
    *,
    min_duration_sec: float = CLIP_RANGE_MIN_GAP_SEC,
) -> tuple[bool, str]:
    """
    Validate clip start/end timecodes.
    - Requires valid timecodes with clip_start < clip_end (by at least min_duration_sec).
    - When duration_sec > 0, rejects ranges exceeding the real media duration (with 0.25s rounding grace).
    - When duration_sec is None or <= 0, allows any valid manual range without an artificial 10s cap.
    """
    s_v = parse_timecode_to_seconds(clip_start)
    e_v = parse_timecode_to_seconds(clip_end)
    if s_v is None or e_v is None:
        return (
            False,
            "Некоректний формат таймкодів обрізки (вкажіть «Початок» і «Кінець», напр. 00:00:00 — 00:00:10).",
        )
    if s_v < 0 or e_v <= s_v or (e_v - s_v) < min_duration_sec:
        return (
            False,
            "Некоректний діапазон обрізки («Кінець» має бути більшим за «Початок»).",
        )
    if isinstance(duration_sec, (int, float)) and duration_sec > 0:
        dur = float(duration_sec)
        if s_v >= dur:
            return (
                False,
                f"Початок обрізки перевищує тривалість відео ({format_duration(dur)}).",
            )
        if e_v > dur + 0.25:
            return (
                False,
                f"Кінець обрізки перевищує тривалість відео ({format_duration(dur)}).",
            )
    return (True, "")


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
    kernel32.GlobalFree.argtypes = [wintypes.HGLOBAL]
    kernel32.GlobalFree.restype = wintypes.HGLOBAL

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
                    kernel32.GlobalFree(hmem)
                    return False
                try:
                    ctypes.memmove(ptr, raw, len(raw))
                finally:
                    kernel32.GlobalUnlock(hmem)
                if not user32.SetClipboardData(CF_UNICODETEXT, hmem):
                    kernel32.GlobalFree(hmem)
                    return False
                return True
            finally:
                user32.CloseClipboard()
        time.sleep(0.03)
    return False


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
                    res = None
                    try:
                        user32.EmptyClipboard()
                        res = user32.SetClipboardData(CF_HDROP, h_global)
                    finally:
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
            kernel32.Process32FirstW.argtypes = [wintypes.HANDLE, ctypes.POINTER(PROCESSENTRY32W)]
            kernel32.Process32FirstW.restype = wintypes.BOOL
            kernel32.Process32NextW.argtypes = [wintypes.HANDLE, ctypes.POINTER(PROCESSENTRY32W)]
            kernel32.Process32NextW.restype = wintypes.BOOL
            kernel32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
            kernel32.OpenProcess.restype = wintypes.HANDLE
            kernel32.QueryFullProcessImageNameW.argtypes = [
                wintypes.HANDLE,
                wintypes.DWORD,
                wintypes.LPWSTR,
                ctypes.POINTER(wintypes.DWORD),
            ]
            kernel32.QueryFullProcessImageNameW.restype = wintypes.BOOL
            kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
            kernel32.CloseHandle.restype = wintypes.BOOL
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


def parse_cli_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(add_help=False)
    parser.add_argument("--minimized-tray", action="store_true", default=False)
    parser.add_argument("--open-url", type=str, default="")
    parser.add_argument("--queue-url", type=str, default="")
    parser.add_argument("--mode", type=str, default="")
    parser.add_argument("--to-cache", action="store_true", default=False)
    parser.add_argument("--ignore-pid", type=int, default=0)
    args, _ = parser.parse_known_args(argv)
    return args


def load_config_file() -> dict[str, Any]:
    """Read and normalize portable config.json next to YoinkDL.exe."""
    cfg_path = get_config_path()
    if cfg_path.is_file():
        try:
            raw = json.loads(cfg_path.read_text(encoding="utf-8"))
            if isinstance(raw, dict):
                return normalize_loaded_config(raw)
        except Exception:
            pass
    return get_default_config()


def save_config_file(config_data: dict[str, Any]) -> None:
    """Atomically persist config.json next to YoinkDL.exe."""
    cfg_path = get_config_path()
    tmp_cfg = cfg_path.with_suffix(".tmp")
    tmp_cfg.write_text(
        json.dumps(config_data, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    safe_atomic_replace(tmp_cfg, cfg_path)


def load_history_file() -> list[dict[str, Any]]:
    """Load recent download history from history.json."""
    hist_path = get_history_path()
    if not hist_path.is_file():
        return []
    try:
        raw = json.loads(hist_path.read_text(encoding="utf-8"))
        if isinstance(raw, list):
            return [x for x in raw if isinstance(x, dict)][:MAX_HISTORY_ITEMS]
    except Exception:
        pass
    return []


_history_lock = threading.RLock()


def save_history_file(items: list[dict[str, Any]]) -> None:
    """Atomically persist history.json."""
    hist_path = get_history_path()
    tmp_h = hist_path.with_name(f"{hist_path.stem}.{os.getpid()}_{threading.get_ident()}.tmp")
    try:
        tmp_h.write_text(
            json.dumps(items[:MAX_HISTORY_ITEMS], ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        safe_atomic_replace(tmp_h, hist_path)
    finally:
        tmp_h.unlink(missing_ok=True)


def append_history_entry(title: str, url: str, fmt_badge: str, filepath: str | None) -> list[dict[str, Any]]:
    """Insert or deduplicate an entry at the top of history.json and save atomically."""
    entry = {
        "time": datetime.now().strftime("%d.%m %H:%M"),
        "title": (title or url)[:110],
        "url": url,
        "format": fmt_badge,
        "filepath": filepath or "",
    }
    with _history_lock:
        items = [e for e in load_history_file() if e.get("url") != url]
        items.insert(0, entry)
        items = items[:MAX_HISTORY_ITEMS]
        try:
            save_history_file(items)
        except Exception:
            pass
    return items


def update_history_filepath(old_filepath: str, new_filepath: str) -> list[dict[str, Any]]:
    """Update matching filepath entries in history.json atomically (e.g. after moving from cache)."""
    old_norm = os.path.normcase(os.path.abspath(str(old_filepath))) if old_filepath else ""
    with _history_lock:
        items = load_history_file()
        changed = False
        if old_norm:
            for item in items:
                fp = str(item.get("filepath") or "").strip()
                if fp and os.path.normcase(os.path.abspath(fp)) == old_norm:
                    item["filepath"] = str(new_filepath)
                    changed = True
        if changed:
            try:
                save_history_file(items)
            except Exception:
                pass
    return items


# ---------------------------------------------------------------------------
# Media cache manager (%TEMP%\YoinkDL_cache)
# ---------------------------------------------------------------------------
MEDIA_CACHE_DIR_NAME = "YoinkDL_cache"
CACHE_TTL_OPTIONS: tuple[int, ...] = (1, 6, 24, 0)
CACHE_DEFAULT_TTL_HOURS = 24
CACHE_DEFAULT_MAX_MB = 500
CACHE_DEFAULT_MAX_FILES = 12
CACHE_DEFAULT_MIN_AGE_SEC = 300.0


def get_media_cache_dir(create: bool = True) -> Path:
    """Return %TEMP%\\YoinkDL_cache (creating it on demand)."""
    cache_dir = Path(tempfile.gettempdir()) / MEDIA_CACHE_DIR_NAME
    if create:
        try:
            cache_dir.mkdir(parents=True, exist_ok=True)
        except OSError:
            pass
    return cache_dir


def _norm_abs_path(p: str | Path) -> str:
    try:
        return os.path.normcase(os.path.abspath(str(p)))
    except Exception:
        return os.path.normcase(str(p))


def _normalize_protected_paths(protected_paths: set[str] | None) -> set[str]:
    normed: set[str] = set()
    if not protected_paths:
        return normed
    for raw in protected_paths:
        if not raw:
            continue
        s = str(raw).strip()
        if not s:
            continue
        normed.add(_norm_abs_path(s))
        p_obj = Path(s)
        try:
            normed.add(os.path.normcase(str(p_obj.resolve(strict=False))))
        except Exception:
            pass
        # If a protected entry is a directory (e.g. a cached multi-photo gallery folder),
        # explicitly protect the directory itself and all nested files inside it.
        try:
            if p_obj.is_dir():
                for child in p_obj.rglob("*"):
                    try:
                        normed.add(_norm_abs_path(child))
                        normed.add(os.path.normcase(str(child.resolve(strict=False))))
                    except Exception:
                        continue
        except OSError:
            pass
    return normed


def _is_path_protected(fp: Path, protected_norm: set[str]) -> bool:
    if not protected_norm:
        return False
    p_abs = _norm_abs_path(fp)
    if p_abs in protected_norm:
        return True
    try:
        p_res = os.path.normcase(str(fp.resolve(strict=False)))
        if p_res in protected_norm:
            return True
    except Exception:
        p_res = p_abs
    for prot in protected_norm:
        try:
            if os.path.commonpath([p_abs, prot]) == prot or os.path.commonpath([p_res, prot]) == prot:
                return True
        except ValueError:
            continue
    return False


def is_in_media_cache(filepath: str | Path | None) -> bool:
    """Safely check whether filepath lies inside %TEMP%\\YoinkDL_cache (works even if already deleted)."""
    if not filepath:
        return False
    raw = str(filepath).strip()
    if not raw:
        return False
    try:
        cache_dir = get_media_cache_dir(create=False)
        cache_norm = os.path.normcase(str(cache_dir.resolve(strict=False)))
        target_norm = os.path.normcase(str(Path(raw).resolve(strict=False)))
        if target_norm == cache_norm:
            return False
        return os.path.commonpath([cache_norm, target_norm]) == cache_norm
    except (ValueError, OSError):
        return False


def get_media_cache_stats() -> dict[str, int]:
    """Return {'count': N, 'bytes': B} for all files currently in YoinkDL_cache."""
    cache_dir = get_media_cache_dir(create=False)
    if not cache_dir.is_dir():
        return {"count": 0, "bytes": 0}
    count = 0
    total_bytes = 0
    try:
        for fp in cache_dir.rglob("*"):
            try:
                if fp.is_file():
                    total_bytes += int(fp.stat().st_size)
                    count += 1
            except OSError:
                continue
    except OSError:
        pass
    return {"count": count, "bytes": total_bytes}


def _cleanup_empty_cache_subdirs(cache_dir: Path, protected_norm: set[str] | None = None) -> None:
    try:
        dirs = [p for p in cache_dir.rglob("*") if p.is_dir()]
        dirs.sort(key=lambda p: len(p.parts), reverse=True)
        for d in dirs:
            if protected_norm and _is_path_protected(d, protected_norm):
                continue
            try:
                d.rmdir()
            except OSError:
                pass
    except OSError:
        pass


def prune_media_cache(
    *,
    ttl_hours: float = 24.0,
    max_bytes: int = 500 * 1024 * 1024,
    max_files: int = 12,
    min_age_sec: float = 300.0,
    protected_paths: set[str] | None = None,
) -> dict[str, int]:
    """
    Safely prune YoinkDL_cache:
    - Never deletes files in protected_paths (e.g. CF_HDROP clipboard + last_downloaded_file)
    - Never deletes files younger than min_age_sec
    - Deletes expired files (age > ttl_hours * 3600) when ttl_hours > 0
    - Enforces max_files and max_bytes by deleting oldest files (LRU by mtime)
    - Silently skips locked files (PermissionError / OSError)
    """
    cache_dir = get_media_cache_dir(create=False)
    if not cache_dir.is_dir():
        return {"removed": 0, "freed_bytes": 0, "remaining_count": 0, "remaining_bytes": 0}

    protected_norm = _normalize_protected_paths(protected_paths)
    now = time.time()
    ttl_sec = max(0.0, float(ttl_hours)) * 3600.0
    min_age = max(0.0, float(min_age_sec))

    entries: list[tuple[Path, float, int, bool]] = []
    try:
        for fp in cache_dir.rglob("*"):
            try:
                if not fp.is_file():
                    continue
                st = fp.stat()
                mtime = float(st.st_mtime)
                size = int(st.st_size)
                is_prot = _is_path_protected(fp, protected_norm) or ((now - mtime) < min_age)
                entries.append((fp, mtime, size, is_prot))
            except OSError:
                continue
    except OSError:
        pass

    removed = 0
    freed_bytes = 0
    kept: list[tuple[Path, float, int, bool]] = []

    # Pass 1: TTL expiry
    for fp, mtime, size, is_prot in entries:
        if not is_prot and ttl_sec > 0 and (now - mtime) > ttl_sec:
            try:
                fp.unlink()
                removed += 1
                freed_bytes += size
                continue
            except OSError:
                pass
        kept.append((fp, mtime, size, is_prot))

    # Pass 2: LRU eviction when over max_files or max_bytes
    total_count = len(kept)
    total_bytes = sum(item[2] for item in kept)
    deletable = [item for item in kept if not item[3]]
    deletable.sort(key=lambda item: item[1])  # oldest mtime first

    for fp, _mtime, size, _is_prot in deletable:
        if total_count <= max_files and total_bytes <= max_bytes:
            break
        try:
            fp.unlink()
            removed += 1
            freed_bytes += size
            total_count -= 1
            total_bytes -= size
        except OSError:
            continue

    _cleanup_empty_cache_subdirs(cache_dir, protected_norm)
    return {
        "removed": removed,
        "freed_bytes": freed_bytes,
        "remaining_count": max(0, total_count),
        "remaining_bytes": max(0, total_bytes),
    }


def clear_media_cache(protected_paths: set[str] | None = None) -> dict[str, int]:
    """Manually clear all unlocked files in YoinkDL_cache (respecting protected_paths if given)."""
    cache_dir = get_media_cache_dir(create=False)
    if not cache_dir.is_dir():
        return {"removed": 0, "freed_bytes": 0, "remaining_count": 0, "remaining_bytes": 0}

    protected_norm = _normalize_protected_paths(protected_paths)
    removed = 0
    freed_bytes = 0
    remaining_count = 0
    remaining_bytes = 0

    try:
        for fp in list(cache_dir.rglob("*")):
            try:
                if not fp.is_file():
                    continue
                size = int(fp.stat().st_size)
                if _is_path_protected(fp, protected_norm):
                    remaining_count += 1
                    remaining_bytes += size
                    continue
                fp.unlink()
                removed += 1
                freed_bytes += size
            except OSError:
                try:
                    if fp.is_file():
                        remaining_count += 1
                        remaining_bytes += int(fp.stat().st_size)
                except OSError:
                    pass
    except OSError:
        pass

    _cleanup_empty_cache_subdirs(cache_dir)
    return {
        "removed": removed,
        "freed_bytes": freed_bytes,
        "remaining_count": remaining_count,
        "remaining_bytes": remaining_bytes,
    }


def move_cached_file_to_dir(src_path: str, dst_dir: str, allow_overwrite: bool = False) -> str:
    """
    Move a file (or gallery folder) from cache to dst_dir without overwriting existing files
    unless allow_overwrite=True. Handles cross-drive moves via shutil.move.
    """
    src = Path(src_path)
    if not src.exists():
        raise FileNotFoundError(f"Cached file not found: {src_path}")

    dst_root = Path(dst_dir)
    dst_root.mkdir(parents=True, exist_ok=True)
    target = dst_root / src.name

    try:
        if src.resolve(strict=False) == target.resolve(strict=False):
            return str(target)
    except OSError:
        pass

    if not allow_overwrite and target.exists():
        idx = 1
        while True:
            if src.is_dir():
                cand = dst_root / f"{src.name}_{idx}"
            else:
                cand = dst_root / f"{src.stem}_{idx}{src.suffix}"
            if not cand.exists():
                target = cand
                break
            idx += 1
    elif allow_overwrite and target.exists():
        try:
            if target.is_dir() and not target.is_symlink():
                shutil.rmtree(target)
            else:
                target.unlink()
        except OSError:
            pass

    shutil.move(str(src), str(target))
    cache_dir = get_media_cache_dir(create=False)
    if cache_dir.is_dir():
        _cleanup_empty_cache_subdirs(cache_dir)
    return str(target)


def ensure_mp4_faststart_file(
    mp4_file: str,
    ffmpeg_exe: str,
    *,
    mute_audio: bool = False,
    is_clip: bool = False,
    register_proc: Callable[[subprocess.Popen], None] | None = None,
    unregister_proc: Callable[[subprocess.Popen], None] | None = None,
) -> bool:
    """Remux MP4 with `-movflags +faststart` atomically so Telegram/browsers stream immediately."""
    src = Path(mp4_file)
    if not src.is_file() or not ffmpeg_exe:
        return False
    stem = src.stem.rstrip(". ") or "video"
    tmp_out = src.with_name(f"{stem}.{os.getpid()}_{threading.get_ident()}.temp.mp4")
    cmd = [ffmpeg_exe, "-y", "-hide_banner", "-loglevel", "error", "-i", str(src)]
    if is_clip:
        cmd.extend(["-map", "0:v?"])
        cmd.extend(["-an"] if mute_audio else ["-map", "0:a?"])
        cmd.extend(["-map", "0:s?"])
        cmd.extend(["-map_metadata", "0", "-map_chapters", "-1", "-c", "copy", "-avoid_negative_ts", "make_zero"])
    else:
        cmd.extend(["-map", "0:v?"])
        cmd.extend(["-an"] if mute_audio else ["-map", "0:a?"])
        cmd.extend(["-map", "0:s?", "-c", "copy"])
    cmd.extend(["-movflags", "+faststart", str(tmp_out)])

    proc: subprocess.Popen | None = None
    try:
        proc = subprocess.Popen(
            cmd,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            env=make_utf8_env(),
            creationflags=CREATE_NO_WINDOW,
        )
        if register_proc is not None:
            register_proc(proc)
        proc.wait(timeout=90)
        if int(proc.returncode or 0) == 0 and tmp_out.is_file() and tmp_out.stat().st_size > 0:
            safe_atomic_replace(tmp_out, src)
            return True
    except Exception:
        pass
    finally:
        if proc is not None and unregister_proc is not None:
            unregister_proc(proc)
        tmp_out.unlink(missing_ok=True)
    return False

