"""
YoinkDL v10.1 — Легкий автономний Native Messaging Host (com.yoinkdl.host) для Chrome / Opera / Opera GX / Edge.
ВАЖЛИВО: Використовує ВИКЛЮЧНО стандартну бібліотеку Python (без імпорту tkinter / customtkinter / webview / PIL),
щоб холодний старт займав < 0.1 с і працював без запуску GUI YoinkDL.exe.
"""

from __future__ import annotations

from collections import deque
from datetime import datetime
from pathlib import Path
from typing import Any
import ctypes
import hashlib
import html
import io
import json
import os
import re
import shutil
import struct
import subprocess
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.parse
import urllib.request

if sys.platform == "win32":
    from ctypes import wintypes
    import msvcrt

APP_NAME = "YoinkDL"
APP_VERSION = "10.1"
NATIVE_HOST_NAME = "com.yoinkdl.host"
MAX_HISTORY_ITEMS = 15

CREATE_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000)
DETACHED_PROCESS = getattr(subprocess, "DETACHED_PROCESS", 0x00000008)
CREATE_NEW_PROCESS_GROUP = getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0x00000200)

MODE_VIDEO = "🎬 Відео (MP4 · H.264)"
MODE_AUDIO = "🎵 Аудіо"
AUDIO_Q_MP3_320 = "MP3 · 320 kbps"
AUDIO_Q_MP3_192 = "MP3 · 192 kbps"
AUDIO_Q_M4A = "Оригінал (M4A)"

QUALITY_360 = "360p"
QUALITY_480 = "480p"
QUALITY_720 = "720p"
QUALITY_1080 = "1080p"
QUALITY_BEST = "Оригінал"
QUALITY_HEIGHT_MAP: dict[str, int | None] = {
    QUALITY_360: 360,
    QUALITY_480: 480,
    QUALITY_720: 720,
    QUALITY_1080: 1080,
    QUALITY_BEST: None,
    "Найкраща": None,
}

COOKIES_NONE = "Без cookies"


def resolve_cookies_browser_arg(browser_name: str) -> str:
    """
    Повертає значення для прапорця `--cookies-from-browser`.
    Для Opera на Windows автоматично обирає найсвіжіший профіль між Opera GX Stable та Opera Stable.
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
TEMPLATE_TITLE = "Назва"
TEMPLATE_AUTHOR_TITLE = "Автор — Назва"
TEMPLATE_DATE_TITLE = "Дата — Назва"
TEMPLATE_MAP = {
    TEMPLATE_TITLE: "%(title).180B.%(ext)s",
    TEMPLATE_AUTHOR_TITLE: "%(uploader).70B - %(title).130B.%(ext)s",
    TEMPLATE_DATE_TITLE: "%(upload_date)s - %(title).150B.%(ext)s",
}

SPEED_UNLIMITED = "Без обмежень"
SPEED_MAP = {
    SPEED_UNLIMITED: None,
    "2 МБ/с": "2M",
    "5 МБ/с": "5M",
    "10 МБ/с": "10M",
}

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

_STDOUT_LOCK = threading.Lock()
_LOG_LOCK = threading.Lock()


def get_app_dir() -> Path:
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent


def prepend_app_dir_to_path() -> None:
    app_dir_str = str(get_app_dir())
    cur_path = os.environ.get("PATH", "")
    parts = [p for p in cur_path.split(os.pathsep) if p]
    if not parts or os.path.normcase(parts[0]) != os.path.normcase(app_dir_str):
        os.environ["PATH"] = app_dir_str + (os.pathsep + cur_path if cur_path else "")


def get_ipc_runtime_path(app_dir: Path | None = None) -> Path:
    base = (app_dir or get_app_dir()).resolve()
    h = hashlib.sha1(os.path.normcase(str(base)).encode("utf-8")).hexdigest()[:12]
    return Path(tempfile.gettempdir()) / f"yoinkdl_ipc_{h}.json"


def debug_log(stage: str, detail: str = "") -> None:
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S.%f")[:-3]
    line = f"[{now}] [HOST:{stage}] {detail}\n"
    try:
        log_path = get_app_dir() / "debug.log"
        with _LOG_LOCK:
            if log_path.is_file() and log_path.stat().st_size > 2 * 1024 * 1024:
                log_path.write_text("", encoding="utf-8")
            with log_path.open("a", encoding="utf-8", errors="replace") as fh:
                fh.write(line)
    except Exception:
        pass


def get_default_downloads_dir() -> str:
    home = Path.home()
    dl = home / "Downloads"
    return str(dl if dl.is_dir() else home)


def make_utf8_env() -> dict[str, str]:
    env = os.environ.copy()
    env["PYTHONIOENCODING"] = "utf-8"
    env["PYTHONUTF8"] = "1"
    return env


def find_ytdlp_exe() -> Path | None:
    local_exe = get_app_dir() / "yt-dlp.exe"
    if local_exe.is_file():
        return local_exe
    in_path = shutil.which("yt-dlp")
    return Path(in_path) if in_path else None


def find_gallery_dl_exe() -> Path | None:
    local_exe = get_app_dir() / "gallery-dl.exe"
    if local_exe.is_file():
        return local_exe
    in_path = shutil.which("gallery-dl")
    return Path(in_path) if in_path else None


def ensure_gallery_dl_exe_light(cancel_event: threading.Event | None = None) -> Path:
    found = find_gallery_dl_exe()
    if found is not None:
        return found
    target = get_app_dir() / "gallery-dl.exe"
    part = get_app_dir() / f"gallery-dl.{os.getpid()}.part"
    dl_url = "https://github.com/gdl-org/builds/releases/latest/download/gallery-dl_windows.exe"
    try:
        req = urllib.request.Request(dl_url, headers={"User-Agent": f"{APP_NAME}/{APP_VERSION}"})
        with urllib.request.urlopen(req, timeout=25) as resp:
            with part.open("wb") as out_f:
                while True:
                    if cancel_event is not None and cancel_event.is_set():
                        raise InterruptedError("Скасовано")
                    chunk = resp.read(65536)
                    if not chunk:
                        break
                    out_f.write(chunk)
        if not part.is_file() or part.stat().st_size < 512_000:
            raise RuntimeError("Неповний файл gallery-dl.exe")
        with part.open("rb") as fh:
            if fh.read(2) != b"MZ":
                raise RuntimeError("Некоректний PE-файл gallery-dl.exe")
        safe_atomic_replace(part, target)
        return target
    except Exception:
        part.unlink(missing_ok=True)
        raise


def is_direct_gallery_url(url: str) -> bool:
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
    s = str(url or "").strip().lower()
    if not s.startswith(("http://", "https://")):
        return False
    if any(dom in s for dom in ("youtube.com/", "youtu.be/", "music.youtube.com/", "suno.com/", "suno.ai/")):
        return False
    low_err = str(err_text or "").lower()
    if any(m in low_err for m in ("no video formats found", "there is no video", "there's no video")):
        return True
    if "unsupported url" in low_err and "tiktok.com/" not in s:
        return True
    return False


def find_ffmpeg() -> str | None:
    local_ff = get_app_dir() / "ffmpeg.exe"
    if local_ff.is_file():
        return str(local_ff)
    return shutil.which("ffmpeg")


def find_ffprobe() -> str | None:
    local_fp = get_app_dir() / "ffprobe.exe"
    if local_fp.is_file():
        return str(local_fp)
    return shutil.which("ffprobe")


def build_js_runtime_args() -> list[str]:
    local_deno = get_app_dir() / "deno.exe"
    if local_deno.is_file():
        return ["--js-runtimes", f"deno:{local_deno}"]
    in_path = shutil.which("deno")
    if in_path:
        return ["--js-runtimes", f"deno:{in_path}"]
    return []


def kill_process_tree(proc: subprocess.Popen | None) -> None:
    if proc is None:
        return
    pid = proc.pid
    if pid is None or proc.poll() is not None:
        return
    if sys.platform == "win32":
        try:
            subprocess.run(
                ["taskkill", "/F", "/T", "/PID", str(pid)],
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                creationflags=CREATE_NO_WINDOW,
                timeout=5,
            )
            return
        except Exception:
            pass
    try:
        proc.kill()
    except Exception:
        pass


def safe_atomic_replace(src_tmp: Path, dst_final: Path, retries: int = 6) -> None:
    last_exc: Exception | None = None
    for attempt in range(retries):
        try:
            if dst_final.exists():
                try:
                    os.chmod(dst_final, 0o666)
                except OSError:
                    pass
            os.replace(src_tmp, dst_final)
            return
        except OSError as exc:
            last_exc = exc
            time.sleep(0.12 * (attempt + 1))
    if last_exc is not None:
        raise last_exc


def clean_title_string(stem: str) -> str:
    s = re.sub(r"(?:^|\s)#[^\s#]+", " ", stem)
    s = re.sub(
        r"[\U00010000-\U0010ffff\u2600-\u27bf\ufe0f\u200d]+",
        "",
        s,
    )
    s = re.sub(r'[<>:"/\\|?*\x00-\x1f]+', " ", s)
    s = re.sub(r"\s{2,}", " ", s).strip(" ._-")
    return s[:150] if s else "video"


def sanitize_clean_filename(filepath: str, allow_overwrite: bool = False) -> str:
    p = Path(filepath)
    if not p.is_file():
        return filepath
    cleaned_stem = clean_title_string(p.stem)
    if not cleaned_stem or cleaned_stem == p.stem:
        return filepath
    target = p.with_name(cleaned_stem + p.suffix)
    if target == p:
        return filepath
    if target.exists() and not allow_overwrite:
        for i in range(2, 100):
            cand = p.with_name(f"{cleaned_stem} ({i}){p.suffix}")
            if not cand.exists():
                target = cand
                break
    try:
        safe_atomic_replace(p, target)
        return str(target)
    except Exception:
        return filepath


# ----------------------------------------------------------------------
# Копіювання файлу в буфер обміну Windows (CF_HDROP) та виведення Telegram (без GUI)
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
                for _ in range(6):
                    if user32.OpenClipboard(None):
                        opened = True
                        break
                    time.sleep(0.025)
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
            stdin=subprocess.DEVNULL,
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
            # Обов'язково ізольовані дескриптори (DEVNULL + close_fds=True), щоб не блокувати stdout Native Messaging!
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


def load_saved_config() -> dict[str, Any]:
    cfg_path = get_app_dir() / "config.json"
    if not cfg_path.is_file():
        return {}
    try:
        raw = json.loads(cfg_path.read_text(encoding="utf-8"))
        return raw if isinstance(raw, dict) else {}
    except Exception:
        return {}


def append_to_history_file(title: str, url: str, fmt_label: str, filepath: str) -> None:
    hist_path = get_app_dir() / "history.json"
    items: list[dict[str, Any]] = []
    if hist_path.is_file():
        try:
            raw = json.loads(hist_path.read_text(encoding="utf-8"))
            if isinstance(raw, list):
                items = [it for it in raw if isinstance(it, dict)]
        except Exception:
            items = []
    entry = {
        "title": title or url,
        "url": url,
        "format": fmt_label,
        "date": datetime.now().strftime("%Y-%m-%d %H:%M"),
        "filepath": filepath or "",
    }
    items = [
        it
        for it in items
        if not (it.get("url") == url and it.get("format") == fmt_label)
    ]
    items.insert(0, entry)
    items = items[:MAX_HISTORY_ITEMS]
    try:
        tmp_h = hist_path.with_name(f"history.{os.getpid()}.tmp")
        tmp_h.write_text(
            json.dumps(items, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        safe_atomic_replace(tmp_h, hist_path)
    except Exception:
        pass


# ----------------------------------------------------------------------
# Взаємодія з запущеним YoinkDL.exe через локальний IPC-міст (127.0.0.1)
# ----------------------------------------------------------------------
def call_running_gui_ipc(
    endpoint: str,
    payload: dict[str, Any] | None = None,
    timeout: float = 0.8,
) -> dict[str, Any] | None:
    ipc_file = get_ipc_runtime_path()
    if not ipc_file.is_file():
        return None
    try:
        meta = json.loads(ipc_file.read_text(encoding="utf-8"))
        port = int(meta.get("port") or 0)
        token = str(meta.get("token") or "")
        if port <= 0 or not token:
            return None
    except Exception:
        return None

    url = f"http://127.0.0.1:{port}{endpoint}"
    headers = {"X-Yoink-Token": token}
    data_bytes: bytes | None = None
    method = "GET"
    if payload is not None:
        method = "POST"
        data_bytes = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        headers["Content-Type"] = "application/json; charset=utf-8"

    req = urllib.request.Request(url, data=data_bytes, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            if resp.status == 200:
                body = resp.read().decode("utf-8", errors="replace")
                parsed = json.loads(body)
                return parsed if isinstance(parsed, dict) else {"ok": True}
    except Exception:
        return None
    return None


def spawn_gui_detached(extra_args: list[str]) -> bool:
    app_dir = get_app_dir()
    gui_exe = app_dir / "YoinkDL.exe"
    if gui_exe.is_file():
        cmd = [str(gui_exe)] + extra_args
    else:
        py_script = app_dir / "yoinkdl.py"
        if not py_script.is_file():
            return False
        py_bin = Path(sys.executable)
        pyw = py_bin.with_name("pythonw.exe")
        runner = str(pyw if pyw.is_file() else py_bin)
        cmd = [runner, str(py_script)] + extra_args

    try:
        flags = CREATE_NEW_PROCESS_GROUP | DETACHED_PROCESS
        subprocess.Popen(
            cmd,
            cwd=str(app_dir),
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            close_fds=True,
            creationflags=flags if sys.platform == "win32" else 0,
        )
        return True
    except Exception as exc:
        debug_log("SPAWN_ERR", f"Не вдалося запустити YoinkDL: {exc}")
        return False


# ----------------------------------------------------------------------
# Підтримка Suno без GUI (повна сумісність із v7.1–v7.3)
# ----------------------------------------------------------------------
def is_suno_url(url: str) -> bool:
    try:
        parsed = urllib.parse.urlparse((url or "").strip())
    except Exception:
        return False
    host = (parsed.netloc or "").lower().split(":")[0]
    if host not in ("suno.com", "www.suno.com", "suno.ai", "www.suno.ai", "app.suno.ai"):
        return False
    return bool(re.match(r"^/(?:song|s)/[A-Za-z0-9_-]+/?$", parsed.path or ""))


def _has_valid_media_magic(head: bytes) -> bool:
    if not head or len(head) < 12:
        return False
    if head[4:8] in (b"ftyp", b"moov", b"mdat", b"free", b"wide"):
        return True
    if head[:3] == b"ID3":
        return True
    if head[0] == 0xFF and (head[1] & 0xE0) == 0xE0:
        return True
    return head[:4] in (b"RIFF", b"OggS", b"fLaC", b"\x1a\x45\xdf\xa3")


def _probe_suno_stream(url: str) -> bool:
    if not url or not url.startswith("http"):
        return False
    low = url.lower()
    if "/api/forbidden" in low or "sil-100.mp3" in low:
        return False
    req = urllib.request.Request(
        url,
        headers={
            "User-Agent": SUNO_BROWSER_UA,
            "Referer": "https://suno.com/",
            "Range": "bytes=0-1023",
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=6.0) as resp:
            chunk = resp.read(512)
            return _has_valid_media_magic(chunk)
    except Exception:
        return False


def fetch_suno_metadata_light(url: str) -> dict[str, str]:
    req = urllib.request.Request(
        url,
        headers={
            "User-Agent": SUNO_BROWSER_UA,
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
            "Accept-Language": "uk-UA,uk;q=0.9,en-US;q=0.8,en;q=0.7",
        },
    )
    with urllib.request.urlopen(req, timeout=15.0) as resp:
        final_url = resp.geturl() or url
        raw_html = resp.read().decode("utf-8", errors="replace")

    uuid_m = re.search(
        r"([0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12})",
        final_url + " " + raw_html[:40000],
    )
    song_uuid = uuid_m.group(1).lower() if uuid_m else ""

    def _meta(prop: str) -> str:
        for tag in re.findall(r"<meta\b[^>]*>", raw_html, flags=re.IGNORECASE):
            if re.search(rf'(?:property|name)\s*=\s*["\']{re.escape(prop)}["\']', tag, re.IGNORECASE):
                cm = re.search(r'content\s*=\s*["\']([^"\']*)["\']', tag, re.IGNORECASE)
                if cm and cm.group(1).strip():
                    return html.unescape(cm.group(1).strip())
        return ""

    raw_title = _meta("og:title") or "Suno Track"
    title = re.sub(r"\s*\|\s*Suno\s*$", "", raw_title, flags=re.IGNORECASE).strip()
    by_m = re.match(r"^(.+?)\s+by\s+@?([A-Za-z0-9_.-]+)$", title)
    uploader = "Suno"
    if by_m:
        title = by_m.group(1).strip()
        uploader = by_m.group(2).strip()

    unescaped = raw_html.replace('\\"', '"').replace("\\/", "/")
    cand_audio: list[str] = []
    cand_video: list[str] = []

    og_aud = _meta("og:audio")
    if og_aud.startswith("http"):
        cand_audio.append(og_aud)
    og_vid = _meta("og:video") or _meta("og:video:secure_url")
    if og_vid.startswith("http"):
        cand_video.append(og_vid)

    for m_u in re.findall(
        r"https://(?:cdn[12]?|audiopipe)\.suno\.ai/[A-Za-z0-9_./-]+\.(?:mp3|m4a|mp4|wav)",
        unescaped,
    ):
        if m_u.endswith(".mp4"):
            if m_u not in cand_video:
                cand_video.append(m_u)
        elif m_u not in cand_audio:
            cand_audio.append(m_u)

    if song_uuid:
        for fb in (
            f"https://cdn1.suno.ai/{song_uuid}.mp3",
            f"https://cdn2.suno.ai/{song_uuid}.mp3",
            f"https://cdn1.suno.ai/{song_uuid}.m4a",
        ):
            if fb not in cand_audio:
                cand_audio.append(fb)
        fb_v = f"https://cdn1.suno.ai/{song_uuid}.mp4"
        if fb_v not in cand_video:
            cand_video.append(fb_v)

    chosen_audio = next((u for u in cand_audio if _probe_suno_stream(u)), "")
    chosen_video = next((u for u in cand_video if _probe_suno_stream(u)), "")
    if not chosen_audio and chosen_video:
        chosen_audio = chosen_video

    return {
        "title": title or "Suno Track",
        "uploader": uploader,
        "audio_url": chosen_audio,
        "video_url": chosen_video,
        "thumbnail": _meta("og:image"),
    }


def humanize_error_light(err_text: str) -> str:
    low = (err_text or "").lower()
    if "locked" in low or ("cookie" in low and "database" in low) or "dpapi" in low:
        return "Браузер блокує базу cookies. Закрийте браузер або оберіть файл cookies.txt у налаштуваннях YoinkDL."
    if "403" in low or "forbidden" in low:
        return "Доступ заборонено (403 Forbidden). Оновіть yt-dlp у YoinkDL або увімкніть Cookies."
    if "sign in" in low or "private" in low or "login" in low:
        return "Це відео потребує авторизації (Cookies у блоці «Додатково ▾» у YoinkDL)."
    for ln in reversed((err_text or "").splitlines()):
        if "ERROR:" in ln:
            return ln.split("ERROR:", 1)[1].strip()[:180]
    return (err_text or "Невідома помилка завантаження").strip()[:180]


# ----------------------------------------------------------------------
# Протокол Chrome Native Messaging (4 байти довжини <I + UTF-8 JSON)
# ----------------------------------------------------------------------
def read_nm_message() -> dict[str, Any] | None:
    raw_len = sys.stdin.buffer.read(4)
    if not raw_len or len(raw_len) < 4:
        return None
    msg_len = struct.unpack("<I", raw_len)[0]
    if msg_len <= 0 or msg_len > 10 * 1024 * 1024:
        return None
    payload = sys.stdin.buffer.read(msg_len)
    if not payload or len(payload) < msg_len:
        return None
    data = json.loads(payload.decode("utf-8", errors="replace"))
    return data if isinstance(data, dict) else None


def send_nm_message(obj: dict[str, Any]) -> None:
    encoded = json.dumps(obj, ensure_ascii=False).encode("utf-8")
    header = struct.pack("<I", len(encoded))
    with _STDOUT_LOCK:
        sys.stdout.buffer.write(header)
        sys.stdout.buffer.write(encoded)
        sys.stdout.buffer.flush()


class StandaloneDownloadManager:
    """Керує фоновим завантаженням всередині yoinkdl_host.exe з підтримкою миттєвого cancel."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self.cancel_event = threading.Event()
        self.active_procs: set[subprocess.Popen] = set()
        self.active_thread: threading.Thread | None = None
        self.active_output_dir: str = ""
        self.active_pre_files: set[str] = set()
        self.active_start_time: float = 0.0
        self._impersonate_supported: bool | None = None

    def register_proc(self, proc: subprocess.Popen) -> None:
        with self._lock:
            self.active_procs.add(proc)

    def unregister_proc(self, proc: subprocess.Popen) -> None:
        with self._lock:
            self.active_procs.discard(proc)

    def cancel_active(self) -> None:
        self.cancel_event.set()
        with self._lock:
            procs = list(self.active_procs)
            out_dir = self.active_output_dir
            pre_files = set(self.active_pre_files)
            st_time = self.active_start_time
        for p in procs:
            kill_process_tree(p)
        if out_dir and os.path.isdir(out_dir):
            time.sleep(0.2)
            self._cleanup_temp_in_dir(out_dir, pre_files, st_time)

    def _cleanup_temp_in_dir(
        self, output_dir: str, pre_files: set[str], start_time: float
    ) -> None:
        try:
            for fname in os.listdir(output_dir):
                if not TEMP_FILE_REGEX.search(fname):
                    continue
                fp = Path(output_dir) / fname
                if not fp.is_file():
                    continue
                try:
                    if fname not in pre_files or fp.stat().st_mtime >= start_time - 2.0:
                        fp.unlink(missing_ok=True)
                except OSError:
                    pass
        except OSError:
            pass

    def _check_impersonate(self, ytdlp_exe: Path) -> bool:
        if self._impersonate_supported is not None:
            return self._impersonate_supported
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
                timeout=8,
            )
            out = (res.stdout or "").lower()
            self._impersonate_supported = (
                res.returncode == 0
                and "chrome" in out
                and "not available" not in out.split("chrome")[0][-30:]
            )
        except Exception:
            self._impersonate_supported = False
        return bool(self._impersonate_supported)

    def start_download_async(
        self, req_id: str, url: str, fmt: str
    ) -> threading.Thread:
        if self.active_thread is not None and self.active_thread.is_alive():
            self.cancel_active()
            self.active_thread.join(timeout=2.0)

        self.cancel_event.clear()
        t = threading.Thread(
            target=self._download_worker,
            args=(req_id, url, fmt),
            daemon=False,
        )
        self.active_thread = t
        t.start()
        return t

    def _download_worker(self, req_id: str, url: str, fmt: str) -> None:
        debug_log("DL_START", f"id={req_id} fmt={fmt} url={url}")
        cfg = load_saved_config()
        output_dir = str(cfg.get("output_dir") or "").strip() or get_default_downloads_dir()
        try:
            os.makedirs(output_dir, exist_ok=True)
        except OSError as exc:
            send_nm_message(
                {
                    "type": "result",
                    "id": req_id,
                    "cmd": "download_now",
                    "ok": False,
                    "error": f"Не вдалося створити папку збереження: {exc}",
                }
            )
            return

        try:
            pre_files = set(os.listdir(output_dir))
        except OSError:
            pre_files = set()
        start_time = time.time()

        with self._lock:
            self.active_output_dir = output_dir
            self.active_pre_files = pre_files
            self.active_start_time = start_time

        send_nm_message(
            {
                "type": "progress",
                "id": req_id,
                "percent": 0.0,
                "speed": "",
                "eta": "",
                "status": "Підготовка завантаження...",
            }
        )

        try:
            if is_suno_url(url):
                ok, msg, final_file, title, already_ex = self._run_suno_download(
                    req_id, url, fmt, cfg, output_dir
                )
            else:
                ok, msg, final_file, title, already_ex = self._run_ytdlp_download(
                    req_id, url, fmt, cfg, output_dir, pre_files, start_time
                )
        except Exception as exc:
            debug_log("DL_EXC", f"{exc}")
            ok, msg, final_file, title, already_ex = False, str(exc), "", "", False

        if self.cancel_event.is_set():
            self._cleanup_temp_in_dir(output_dir, pre_files, start_time)
            debug_log("DL_CANCELLED", f"id={req_id}")
            send_nm_message(
                {
                    "type": "result",
                    "id": req_id,
                    "cmd": "download_now",
                    "ok": False,
                    "cancelled": True,
                    "error": "Завантаження скасовано.",
                }
            )
            return

        if ok and final_file and os.path.isfile(final_file):
            fmt_badge = (
                "MP3 320k"
                if fmt == "mp3"
                else ("M4A Ориг." if fmt == "m4a" else f"MP4 {cfg.get('quality', QUALITY_BEST)}")
            )
            if not already_ex:
                append_to_history_file(title or Path(final_file).stem, url, fmt_badge, final_file)
                call_running_gui_ipc("/reload_history", {}, timeout=0.3)

            debug_log("DL_OK", f"id={req_id} file={final_file}")
            send_nm_message(
                {
                    "type": "result",
                    "id": req_id,
                    "cmd": "download_now",
                    "ok": True,
                    "filepath": final_file,
                    "filename": Path(final_file).name,
                    "title": title or Path(final_file).stem,
                    "already_exists": already_ex,
                    "message": msg,
                }
            )
        else:
            debug_log("DL_ERR", f"id={req_id} err={msg}")
            send_nm_message(
                {
                    "type": "result",
                    "id": req_id,
                    "cmd": "download_now",
                    "ok": False,
                    "error": msg or "Не вдалося завантажити медіафайл.",
                }
            )

    def _run_suno_download(
        self,
        req_id: str,
        url: str,
        fmt: str,
        cfg: dict[str, Any],
        output_dir: str,
    ) -> tuple[bool, str, str, str, bool]:
        ffmpeg_exe = find_ffmpeg()
        if not ffmpeg_exe:
            return False, "Не знайдено ffmpeg.exe поруч із YoinkDL.", "", "", False

        meta = fetch_suno_metadata_light(url)
        if self.cancel_event.is_set():
            return False, "Скасовано.", "", "", False

        title = meta["title"]
        uploader = meta["uploader"]
        audio_only = fmt in ("mp3", "m4a") or not meta["video_url"]
        src_url = meta["audio_url"] if audio_only else meta["video_url"]
        if not src_url:
            return False, "Не знайдено робочий медіапотік Suno.", "", "", False

        safe_base = re.sub(r'[<>:"/\\|?*\x00-\x1f]+', "_", title).strip(" .")[:150] or "Suno_Track"
        out_ext = ".m4a" if (audio_only and fmt == "m4a") else (".mp3" if audio_only else ".mp4")
        out_path = Path(output_dir) / f"{safe_base}{out_ext}"
        allow_overwrite = bool(cfg.get("overwrite", False))

        if out_path.is_file() and not allow_overwrite:
            return True, "Файл уже існує в папці збереження.", str(out_path), title, True

        uid = f"{os.getpid()}_{int(time.time() * 1000)}"
        src_ext = ".m4a" if ".m4a" in src_url.lower() else (".mp4" if ".mp4" in src_url.lower() else ".mp3")
        local_src = Path(output_dir) / f".suno_src_{uid}{src_ext}"
        tmp_out = out_path.with_name(f"{out_path.stem}.{uid}.temp{out_ext}")

        try:
            req = urllib.request.Request(
                src_url,
                headers={"User-Agent": SUNO_BROWSER_UA, "Referer": "https://suno.com/"},
            )
            last_emit = 0.0
            with urllib.request.urlopen(req, timeout=30.0) as resp:
                tot = int(resp.headers.get("Content-Length") or 0)
                done = 0
                with local_src.open("wb") as fh:
                    while True:
                        if self.cancel_event.is_set():
                            return False, "Скасовано.", "", title, False
                        chunk = resp.read(65536)
                        if not chunk:
                            break
                        fh.write(chunk)
                        done += len(chunk)
                        now = time.time()
                        if tot > 0 and now - last_emit >= 0.15:
                            last_emit = now
                            send_nm_message(
                                {
                                    "type": "progress",
                                    "id": req_id,
                                    "percent": round(min(75.0, done * 75.0 / tot), 1),
                                    "speed": "HTTP",
                                    "eta": "",
                                    "status": f"Завантаження Suno: {title[:40]}...",
                                }
                            )

            send_nm_message(
                {
                    "type": "progress",
                    "id": req_id,
                    "percent": 85.0,
                    "speed": "",
                    "eta": "",
                    "status": "Конвертація та запис метаданих (FFmpeg)...",
                }
            )
            cmd = [ffmpeg_exe, "-y", "-hide_banner", "-loglevel", "error", "-i", str(local_src)]
            if audio_only:
                if fmt == "m4a":
                    if str(local_src).lower().endswith(".m4a"):
                        cmd.extend(["-c:a", "copy", "-movflags", "+faststart"])
                    else:
                        cmd.extend(["-c:a", "aac", "-b:a", "256k", "-movflags", "+faststart"])
                else:
                    aq = str(cfg.get("audio_quality") or AUDIO_Q_MP3_320)
                    br = "192k" if aq == AUDIO_Q_MP3_192 else "320k"
                    cmd.extend(["-c:a", "libmp3lame", "-b:a", br, "-id3v2_version", "3"])
            else:
                cmd.extend(["-c:v", "copy", "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart"])

            cmd.extend(["-metadata", f"title={title}", "-metadata", f"artist={uploader}", str(tmp_out)])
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
            self.register_proc(proc)
            try:
                out_s, _ = proc.communicate()
            finally:
                self.unregister_proc(proc)

            if self.cancel_event.is_set():
                return False, "Скасовано.", "", title, False
            if proc.returncode != 0 or not tmp_out.is_file():
                return False, f"Помилка FFmpeg (Suno): {(out_s or '')[:140]}", "", title, False

            safe_atomic_replace(tmp_out, out_path)
            final_str = str(out_path)
            if bool(cfg.get("clean_filenames", False)):
                final_str = sanitize_clean_filename(final_str, allow_overwrite=allow_overwrite)
            return True, "Завантажено успішно!", final_str, title, False
        finally:
            local_src.unlink(missing_ok=True)
            tmp_out.unlink(missing_ok=True)

    def _run_gallery_dl_download(
        self,
        req_id: str,
        url: str,
        cfg: dict[str, Any],
        output_dir: str,
    ) -> tuple[bool, str, str, str, bool]:
        allow_overwrite = bool(cfg.get("overwrite", False))
        clean_names = bool(cfg.get("clean_filenames", False))
        c_file = str(cfg.get("cookies_file") or "").strip()
        c_browser = str(cfg.get("cookies_browser") or COOKIES_NONE).strip()

        send_nm_message(
            {
                "type": "progress",
                "id": req_id,
                "percent": 10.0,
                "speed": "",
                "eta": "",
                "status": "Завантаження фото / галереї...",
            }
        )
        try:
            gdl_exe = ensure_gallery_dl_exe_light(self.cancel_event)
        except Exception as exc:
            return False, f"Не вдалося підготувати gallery-dl.exe: {exc}", "", "", False

        tmp_gal = Path(tempfile.mkdtemp(prefix=f"yoinkdl_hgal_{os.getpid()}_"))
        cmd = [str(gdl_exe), "--no-colors", "-D", str(tmp_gal), "--range", "1-50"]
        cmd.extend(build_cookies_args(c_browser, c_file))
        cmd.append(url)

        proc: subprocess.Popen | None = None
        tail: deque[str] = deque(maxlen=10)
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
            self.register_proc(proc)
            assert proc.stdout is not None
            cnt = 0
            for raw_ln in proc.stdout:
                if self.cancel_event.is_set():
                    kill_process_tree(proc)
                    break
                ln = raw_ln.strip()
                if not ln:
                    continue
                tail.append(ln)
                if str(tmp_gal) in ln or ln.startswith("#"):
                    cnt += 1
                    send_nm_message(
                        {
                            "type": "progress",
                            "id": req_id,
                            "percent": min(95.0, 15.0 + cnt * 8.0),
                            "speed": "",
                            "eta": "",
                            "status": f"Завантажено зображень: {cnt}...",
                        }
                    )

            if self.cancel_event.is_set():
                kill_process_tree(proc)
                return False, "Скасовано.", "", "", False

            proc.wait()
            found: list[tuple[float, str, Path]] = []
            for p in tmp_gal.rglob("*"):
                if p.is_file() and not p.name.lower().endswith((".part", ".temp", ".tmp")) and p.stat().st_size > 0:
                    found.append((p.stat().st_mtime, p.name, p))
            if not found:
                return False, "Не вдалося завантажити зображення.", "", "", False

            found.sort(key=lambda x: (x[0], x[1]))
            src_list = [x[2] for x in found]
            out_p = Path(output_dir)
            out_p.mkdir(parents=True, exist_ok=True)

            m_tt = re.search(r"tiktok\.com/@([^/?#\s]+)/(?:photo|video)/(\d+)", url, re.IGNORECASE)
            m_rd = re.search(r"reddit\.com/gallery/([A-Za-z0-9_]+)", url, re.IGNORECASE)
            if m_tt:
                gal_name = f"TikTok_{m_tt.group(1)}_{m_tt.group(2)}" if m_tt.group(1) != "_" else f"TikTok_photo_{m_tt.group(2)}"
            elif m_rd:
                gal_name = f"Reddit_gallery_{m_rd.group(1)}"
            else:
                gal_name = "Gallery_images"
            gal_name = clean_title_string(gal_name) if clean_names else re.sub(r'[<>:"/\\|?*]', "_", gal_name).strip(" .")
            gal_name = (gal_name[:100] if gal_name else "Gallery").strip(" .")

            def _dest_file(folder: Path, orig: Path) -> Path:
                ext = orig.suffix or ".jpg"
                st_name = clean_title_string(orig.stem) if clean_names else re.sub(r'[<>:"/\\|?*]', "_", orig.stem).strip(" .")
                st_name = (st_name[:125] if st_name else "image").strip(" .")
                cand = folder / f"{st_name}{ext}"
                if allow_overwrite or not cand.exists():
                    return cand
                idx = 1
                while True:
                    alt = folder / f"{st_name}_{idx}{ext}"
                    if not alt.exists():
                        return alt
                    idx += 1

            if len(src_list) == 1:
                dst = _dest_file(out_p, src_list[0])
                if dst.exists() and allow_overwrite:
                    dst.unlink(missing_ok=True)
                shutil.move(str(src_list[0]), str(dst))
                return True, f"Зображення збережено: {dst.name}", str(dst), dst.stem, False

            sub = out_p / gal_name
            if sub.exists() and not allow_overwrite and any(sub.iterdir()):
                idx_s = 1
                while True:
                    alt_s = out_p / f"{gal_name}_{idx_s}"
                    if not alt_s.exists():
                        sub = alt_s
                        break
                    idx_s += 1
            sub.mkdir(parents=True, exist_ok=True)
            moved: list[Path] = []
            for idx_i, sf in enumerate(src_list, start=1):
                dst_i = _dest_file(sub, sf)
                if dst_i in moved:
                    dst_i = sub / f"{dst_i.stem}_{idx_i:02d}{dst_i.suffix}"
                elif dst_i.exists() and allow_overwrite:
                    dst_i.unlink(missing_ok=True)
                shutil.move(str(sf), str(dst_i))
                moved.append(dst_i)
            return True, f"Галерею збережено ({len(moved)} фото)!", str(moved[0]), f"{sub.name} ({len(moved)} фото)", False
        except Exception as exc:
            if proc is not None and proc.poll() is None:
                kill_process_tree(proc)
            return False, f"Помилка gallery-dl: {exc}", "", "", False
        finally:
            if proc is not None:
                self.unregister_proc(proc)
            shutil.rmtree(tmp_gal, ignore_errors=True)

    def _run_ytdlp_download(
        self,
        req_id: str,
        url: str,
        fmt: str,
        cfg: dict[str, Any],
        output_dir: str,
        pre_files: set[str],
        start_time: float,
    ) -> tuple[bool, str, str, str, bool]:
        if is_direct_gallery_url(url):
            return self._run_gallery_dl_download(req_id, url, cfg, output_dir)

        ytdlp_exe = find_ytdlp_exe()
        if ytdlp_exe is None:
            return False, "Не знайдено yt-dlp.exe поруч із YoinkDL.", "", "", False

        ffmpeg_exe = find_ffmpeg()
        allow_overwrite = bool(cfg.get("overwrite", False))
        clean_names = bool(cfg.get("clean_filenames", False))
        sponsorblock = bool(cfg.get("sponsorblock", False))
        tmpl_key = str(cfg.get("filename_template") or TEMPLATE_TITLE)
        tmpl_str = TEMPLATE_MAP.get(tmpl_key, "%(title).180B.%(ext)s")
        output_template = os.path.join(output_dir, tmpl_str)

        audio_only = fmt in ("mp3", "m4a")
        cmd = [
            str(ytdlp_exe),
            "--encoding",
            "utf-8",
            "--progress",
            "--newline",
            "--no-colors",
            "--windows-filenames",
            "--no-simulate",
            "--no-playlist",
            "--print",
            "before_dl:YOINK_TARGET_FILE|%(filename)s",
            "--print",
            "after_move:YOINK_FINAL_FILE|%(filepath)s",
            "--embed-metadata",
            "--embed-thumbnail",
            "--convert-thumbnails",
            "jpg",
            "--concurrent-fragments",
            "4",
            "--retries",
            "5",
            "--fragment-retries",
            "5",
            "--progress-template",
            "download:YOINK_PROGRESS|%(progress._percent_str)s|%(progress._speed_str)s|%(progress._eta_str)s",
            "-o",
            output_template,
        ]
        cmd.extend(build_js_runtime_args())

        if allow_overwrite:
            cmd.extend(["--force-overwrites", "--no-continue"])
        else:
            cmd.extend(["--continue", "--no-overwrites", "--no-post-overwrites"])

        if "tiktok.com" in url.lower() and self._check_impersonate(ytdlp_exe):
            cmd.extend(["--impersonate", "chrome"])

        if ffmpeg_exe:
            cmd.extend(["--ffmpeg-location", str(Path(ffmpeg_exe).parent)])

        speed_val = SPEED_MAP.get(str(cfg.get("speed_limit") or SPEED_UNLIMITED))
        if speed_val:
            cmd.extend(["--limit-rate", speed_val])

        c_file = str(cfg.get("cookies_file") or "").strip()
        c_browser = str(cfg.get("cookies_browser") or COOKIES_NONE).strip()
        cmd.extend(build_cookies_args(c_browser, c_file))

        if sponsorblock:
            cmd.extend(["--sponsorblock-remove", "sponsor,selfpromo"])

        if audio_only:
            if fmt == "m4a":
                cmd.extend(["-f", "ba[ext=m4a]/ba", "-x", "--audio-format", "m4a"])
            else:
                saved_aq = str(cfg.get("audio_quality") or AUDIO_Q_MP3_320)
                q_br = "192K" if saved_aq == AUDIO_Q_MP3_192 else "320K"
                cmd.extend(["-x", "--audio-format", "mp3", "--audio-quality", q_br])
        else:
            quality_lbl = str(cfg.get("quality") or QUALITY_BEST)
            max_h = QUALITY_HEIGHT_MAP.get(quality_lbl)
            fmt_sel = (
                f"bv*[height<={max_h}]+ba/b[height<={max_h}]/bv*+ba/b"
                if max_h is not None
                else "bv*+ba/b"
            )
            cmd.extend(
                [
                    "-f",
                    fmt_sel,
                    "-S",
                    "res,vcodec:h264,acodec:aac,ext:mp4:m4a",
                    "--merge-output-format",
                    "mp4",
                    "--postprocessor-args",
                    "Merger+ffmpeg:-movflags +faststart",
                ]
            )

        cmd.append(url)

        recent_lines: deque[str] = deque(maxlen=15)
        detected_filepath: str | None = None
        detected_title = ""
        already_downloaded = False
        early_exists_abort = False
        last_emit = 0.0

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
            self.register_proc(proc)
            assert proc.stdout is not None
            for raw_line in proc.stdout:
                if self.cancel_event.is_set():
                    kill_process_tree(proc)
                    break
                line = raw_line.strip()
                if not line:
                    continue

                if line.startswith("YOINK_PROGRESS|"):
                    parts = line.split("|")
                    if len(parts) >= 4:
                        m_pct = re.search(r"(\d+(?:\.\d+)?)", parts[1])
                        pct = max(0.0, min(100.0, float(m_pct.group(1)))) if m_pct else 0.0
                        now = time.time()
                        if now - last_emit >= 0.12 or pct >= 99.9:
                            last_emit = now
                            spd = "" if parts[2].strip() in ("NA", "Unknown") or "Unknown" in parts[2] else parts[2].strip()
                            eta = "" if parts[3].strip() in ("NA", "Unknown") or "Unknown" in parts[3] else parts[3].strip()
                            send_nm_message(
                                {
                                    "type": "progress",
                                    "id": req_id,
                                    "percent": round(pct, 1),
                                    "speed": spd,
                                    "eta": eta,
                                    "status": "Завантаження файлу...",
                                    "title": detected_title,
                                }
                            )
                    continue

                if line.startswith("YOINK_TARGET_FILE|"):
                    tgt = line.split("|", 1)[1].strip()
                    if tgt:
                        detected_filepath = tgt
                        stem_t = re.sub(r"\.f\d+$", "", Path(tgt).stem)
                        if stem_t:
                            detected_title = stem_t
                        if not allow_overwrite:
                            p_t = Path(tgt)
                            exp_ext = ".m4a" if fmt == "m4a" else (".mp3" if fmt == "mp3" else ".mp4")
                            cands = [p_t.with_name(stem_t + exp_ext)]
                            if clean_names:
                                cands.append(p_t.with_name(clean_title_string(stem_t) + exp_ext))
                            for cp in cands:
                                if cp.name in pre_files and cp.is_file():
                                    already_downloaded = True
                                    early_exists_abort = True
                                    detected_filepath = str(cp)
                                    kill_process_tree(proc)
                                    break
                            if early_exists_abort:
                                break
                    continue

                if line.startswith("YOINK_FINAL_FILE|"):
                    fin = line.split("|", 1)[1].strip()
                    if fin:
                        detected_filepath = fin
                        detected_title = Path(fin).stem
                    continue

                recent_lines.append(line)
                if "has already been downloaded" in line or "File is already downloaded" in line:
                    already_downloaded = True
                elif "[Merger]" in line:
                    send_nm_message(
                        {
                            "type": "progress",
                            "id": req_id,
                            "percent": 99.0,
                            "speed": "",
                            "eta": "",
                            "status": "Об'єднання відео та аудіо в MP4...",
                        }
                    )
                elif "[ExtractAudio]" in line:
                    send_nm_message(
                        {
                            "type": "progress",
                            "id": req_id,
                            "percent": 99.0,
                            "speed": "",
                            "eta": "",
                            "status": "Конвертація аудіопотоку...",
                        }
                    )

            if self.cancel_event.is_set():
                kill_process_tree(proc)
                rc = -1
            elif early_exists_abort:
                rc = 0
            else:
                rc = proc.wait()
        finally:
            if proc is not None:
                self.unregister_proc(proc)

        if self.cancel_event.is_set():
            return False, "Скасовано.", "", detected_title, False

        if rc == 0:
            if early_exists_abort:
                self._cleanup_temp_in_dir(output_dir, pre_files, start_time)
            final_file = self._resolve_final_file(
                output_dir, pre_files, detected_filepath, start_time, already_downloaded
            )
            if (
                final_file
                and os.path.isfile(final_file)
                and not self.cancel_event.is_set()
                and not already_downloaded
                and ffmpeg_exe
                and final_file.lower().endswith(".mp4")
            ):
                self._ensure_mp4_faststart(final_file, ffmpeg_exe)
            if final_file and clean_names and not already_downloaded:
                final_file = sanitize_clean_filename(final_file, allow_overwrite=allow_overwrite)
            if final_file and os.path.isfile(final_file):
                msg = (
                    "Файл уже існує в папці збереження."
                    if (already_downloaded and not allow_overwrite)
                    else "Завантаження завершено успішно!"
                )
                return True, msg, final_file, detected_title or Path(final_file).stem, already_downloaded

        raw_err = "\n".join(recent_lines)
        if should_fallback_to_gallery_dl(raw_err, url):
            return self._run_gallery_dl_download(req_id, url, cfg, output_dir)
        err_txt = humanize_error_light(raw_err)
        return False, err_txt, "", detected_title, False

    def _ensure_mp4_faststart(self, mp4_file: str, ffmpeg_exe: str) -> None:
        """Гарантує перенесення атома moov на початок MP4 (-movflags +faststart) навіть для однопотокових TikTok MP4."""
        src = Path(mp4_file)
        if not src.is_file():
            return
        safe_stem = src.stem.rstrip(". ") or "video"
        tmp_out = src.with_name(
            f"{safe_stem}.{os.getpid()}_{threading.get_ident()}.temp.mp4"
        )
        cmd = [
            ffmpeg_exe,
            "-y",
            "-hide_banner",
            "-loglevel",
            "error",
            "-i",
            str(src),
            "-c:v",
            "copy",
            "-c:a",
            "copy",
            "-movflags",
            "+faststart",
            str(tmp_out),
        ]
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
            self.register_proc(proc)
            proc.communicate(timeout=45)
            if int(proc.returncode or 0) == 0 and tmp_out.is_file() and tmp_out.stat().st_size > 0:
                safe_atomic_replace(tmp_out, src)
        except Exception as exc:
            debug_log("FASTSTART_ERR", f"{src.name}: {exc}")
            if proc is not None and proc.poll() is None:
                kill_process_tree(proc)
        finally:
            if proc is not None:
                self.unregister_proc(proc)
            if tmp_out.exists():
                tmp_out.unlink(missing_ok=True)

    def _resolve_final_file(
        self,
        output_dir: str,
        pre_files: set[str],
        detected_filepath: str | None,
        start_time: float,
        already_downloaded: bool,
    ) -> str | None:
        if detected_filepath and os.path.isfile(detected_filepath):
            return detected_filepath
        if detected_filepath:
            base = Path(detected_filepath)
            stem_clean = re.sub(r"\.f\d+$", "", base.stem)
            for ext in (".mp4", ".mp3", ".m4a", ".mkv", ".webm"):
                cand = base.with_name(stem_clean + ext)
                if cand.is_file():
                    return str(cand)
        if already_downloaded:
            return detected_filepath
        try:
            cands: list[tuple[float, str]] = []
            for fname in os.listdir(output_dir):
                if TEMP_FILE_REGEX.search(fname):
                    continue
                fp = Path(output_dir) / fname
                if not fp.is_file():
                    continue
                mt = fp.stat().st_mtime
                if fname not in pre_files or mt >= start_time - 2.0:
                    cands.append((mt, str(fp)))
            if cands:
                cands.sort(reverse=True)
                return cands[0][1]
        except OSError:
            pass
        return None


def handle_command(msg: dict[str, Any], manager: StandaloneDownloadManager) -> None:
    cmd = str(msg.get("cmd") or "").strip()
    req_id = str(msg.get("id") or "0")

    if cmd == "ping":
        ipc_resp = call_running_gui_ipc("/ping", None, timeout=0.4)
        send_nm_message(
            {
                "type": "result",
                "id": req_id,
                "cmd": "ping",
                "ok": True,
                "version": APP_VERSION,
                "app_running": ipc_resp is not None,
                "app_dir": str(get_app_dir()),
            }
        )
        return

    if cmd == "download_now":
        url = str(msg.get("url") or "").strip()
        fmt = str(msg.get("format") or "video").strip().lower()
        if fmt not in ("video", "mp3", "m4a"):
            fmt = "video"
        if not url.startswith(("http://", "https://")):
            send_nm_message(
                {
                    "type": "result",
                    "id": req_id,
                    "cmd": "download_now",
                    "ok": False,
                    "error": "Вкажіть коректне посилання (http:// або https://).",
                }
            )
            return
        manager.start_download_async(req_id, url, fmt)
        return

    if cmd == "cancel":
        manager.cancel_active()
        send_nm_message(
            {
                "type": "result",
                "id": req_id,
                "cmd": "cancel",
                "ok": True,
                "cancelled": True,
                "message": "Завантаження зупинено, тимчасові файли видалено.",
            }
        )
        return

    if cmd == "reveal_file":
        filepath = str(msg.get("filepath") or "").strip()
        norm_p = os.path.normpath(filepath) if filepath else ""
        if not norm_p or not os.path.exists(norm_p):
            send_nm_message(
                {
                    "type": "result",
                    "id": req_id,
                    "cmd": "reveal_file",
                    "ok": False,
                    "error": "Файл не знайдено на диску.",
                }
            )
            return
        if sys.platform == "win32":
            subprocess.Popen(
                f'explorer /select,"{norm_p}"',
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                close_fds=True,
            )
        send_nm_message(
            {
                "type": "result",
                "id": req_id,
                "cmd": "reveal_file",
                "ok": True,
            }
        )
        return

    if cmd == "copy_file":
        filepath = str(msg.get("filepath") or "").strip()
        norm_p = os.path.normpath(filepath) if filepath else ""
        if not norm_p or not os.path.isfile(norm_p):
            send_nm_message(
                {
                    "type": "result",
                    "id": req_id,
                    "cmd": "copy_file",
                    "ok": False,
                    "error": "Файл не знайдено на диску.",
                }
            )
            return
        ok_cp = copy_file_to_clipboard_cf_hdrop(norm_p)
        send_nm_message(
            {
                "type": "result",
                "id": req_id,
                "cmd": "copy_file",
                "ok": ok_cp,
                "message": (
                    f"Файл «{Path(norm_p).name}» скопійовано в буфер (Ctrl+V)!"
                    if ok_cp
                    else ""
                ),
                "error": "" if ok_cp else "Не вдалося скопіювати файл у буфер обміну.",
            }
        )
        return

    if cmd == "send_to_telegram":
        filepath = str(msg.get("filepath") or "").strip()
        norm_p = os.path.normpath(filepath) if filepath else ""
        if not norm_p or not os.path.isfile(norm_p):
            send_nm_message(
                {
                    "type": "result",
                    "id": req_id,
                    "cmd": "send_to_telegram",
                    "ok": False,
                    "error": "Файл не знайдено на диску.",
                }
            )
            return
        ok_cp = copy_file_to_clipboard_cf_hdrop(norm_p)
        if not ok_cp:
            send_nm_message(
                {
                    "type": "result",
                    "id": req_id,
                    "cmd": "send_to_telegram",
                    "ok": False,
                    "error": "Не вдалося скопіювати файл у буфер обміну.",
                }
            )
            return
        focused = focus_telegram_window()
        tg_msg = (
            "Файл скопійовано! Вікно Telegram відкрито — натисніть Ctrl+V."
            if focused
            else "Файл скопійовано. Відкрийте Telegram і натисніть Ctrl+V"
        )
        send_nm_message(
            {
                "type": "result",
                "id": req_id,
                "cmd": "send_to_telegram",
                "ok": True,
                "telegram_focused": focused,
                "message": tg_msg,
            }
        )
        return

    if cmd == "add_to_queue":
        url = str(msg.get("url") or "").strip()
        fmt = str(msg.get("format") or "video").strip().lower()
        if not url.startswith(("http://", "https://")):
            send_nm_message(
                {
                    "type": "result",
                    "id": req_id,
                    "cmd": "add_to_queue",
                    "ok": False,
                    "error": "Вкажіть коректне http/https посилання.",
                }
            )
            return
        ipc_res = call_running_gui_ipc(
            "/add_to_queue", {"url": url, "mode": fmt}, timeout=1.0
        )
        if ipc_res and ipc_res.get("ok"):
            send_nm_message(
                {
                    "type": "result",
                    "id": req_id,
                    "cmd": "add_to_queue",
                    "ok": True,
                    "queue_count": ipc_res.get("queue_count", 1),
                    "message": "Додано в чергу YoinkDL!",
                }
            )
            return

        launched = spawn_gui_detached(["--minimized-tray", "--queue-url", url, "--mode", fmt])
        send_nm_message(
            {
                "type": "result",
                "id": req_id,
                "cmd": "add_to_queue",
                "ok": launched,
                "launched_tray": launched,
                "message": (
                    "YoinkDL запущено у треї та додано посилання в чергу!"
                    if launched
                    else "Не вдалося запустити YoinkDL.exe."
                ),
                "error": "" if launched else "Не вдалося запустити YoinkDL.exe.",
            }
        )
        return

    if cmd == "open_in_app":
        url = str(msg.get("url") or "").strip()
        fmt = str(msg.get("format") or "video").strip().lower()
        if not url.startswith(("http://", "https://")):
            send_nm_message(
                {
                    "type": "result",
                    "id": req_id,
                    "cmd": "open_in_app",
                    "ok": False,
                    "error": "Вкажіть коректне http/https посилання.",
                }
            )
            return
        ipc_res = call_running_gui_ipc(
            "/open_url", {"url": url, "mode": fmt}, timeout=1.0
        )
        if ipc_res and ipc_res.get("ok"):
            send_nm_message(
                {
                    "type": "result",
                    "id": req_id,
                    "cmd": "open_in_app",
                    "ok": True,
                    "message": "Відкрито у вікні YoinkDL!",
                }
            )
            return

        launched = spawn_gui_detached(["--open-url", url, "--mode", fmt])
        send_nm_message(
            {
                "type": "result",
                "id": req_id,
                "cmd": "open_in_app",
                "ok": launched,
                "launched_app": launched,
                "message": (
                    "Запускаю YoinkDL та перевіряю посилання..."
                    if launched
                    else "Не вдалося запустити YoinkDL.exe."
                ),
                "error": "" if launched else "Не вдалося запустити YoinkDL.exe.",
            }
        )
        return

    send_nm_message(
        {
            "type": "result",
            "id": req_id,
            "cmd": cmd,
            "ok": False,
            "error": f"Невідома команда: {cmd}",
        }
    )


def main() -> None:
    if sys.platform == "win32":
        try:
            msvcrt.setmode(sys.stdin.fileno(), os.O_BINARY)
            msvcrt.setmode(sys.stdout.fileno(), os.O_BINARY)
        except Exception:
            pass

    prepend_app_dir_to_path()
    manager = StandaloneDownloadManager()

    try:
        while True:
            msg = read_nm_message()
            if msg is None:
                break
            handle_command(msg, manager)
    except Exception as exc:
        debug_log("MAIN_ERR", f"Помилка циклу Native Host: {exc}")
    finally:
        # Якщо браузер закрився або розірвав Native Messaging трубу посеред завантаження —
        # примусово завершуємо дочірнє дерево процесів (yt-dlp / ffmpeg) і прибираємо .part файли.
        if manager.active_thread is not None and manager.active_thread.is_alive():
            manager.cancel_active()
            manager.active_thread.join(timeout=3.0)


if __name__ == "__main__":
    main()
