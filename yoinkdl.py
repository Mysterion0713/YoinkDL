"""
YoinkDL v11.4.1 — Edge WebView2 (PyWebView) Desktop Shell.
All business logic, yt-dlp/FFmpeg/gallery-dl pipelines, tray controller,
IPC server, and GitHub updater live in yoinkdl_core.py.
"""

from __future__ import annotations

import atexit
import ctypes
from ctypes import wintypes
import hashlib
import json
import os
import queue
import shutil
import subprocess
import sys
import threading
import time
from pathlib import Path
from typing import Any

# ---------------------------------------------------------------------------
# Windows .NET / PyWebView pre-import bootstrap:
# 1) Strip NTFS Mark of the Web (:Zone.Identifier) from bundled DLLs
# 2) Ensure clr_loader, pythonnet, and webview/lib load from a pure ASCII path
#    even when YoinkDL.exe or %USERPROFILE% lives under Cyrillic / non-ASCII dirs.
# ---------------------------------------------------------------------------
_ASCII_WEBVIEW_LIB_DIR: Path | None = None
_ASCII_RUNTIME_ROOT: Path | None = None
TARGET_MOTW_SUBDIRS: tuple[tuple[str, ...], ...] = (
    ("pythonnet", "runtime"),
    ("clr_loader", "ffi", "dlls"),
    ("webview", "lib"),
)


def _strip_zone_identifier(file_path: Path) -> None:
    """Silently remove Windows Mark of the Web (NTFS Zone.Identifier ADS) from a file."""
    if sys.platform != "win32":
        return
    try:
        os.remove(f"{file_path}:Zone.Identifier")
    except OSError:
        pass


def _strip_zone_identifier_dir(target_dir: Path) -> None:
    """Remove :Zone.Identifier from all .dll files inside a specific runtime subdirectory."""
    if sys.platform != "win32" or not target_dir.is_dir():
        return
    try:
        for fp in target_dir.rglob("*.dll"):
            if fp.is_file():
                _strip_zone_identifier(fp)
    except OSError:
        pass


def _strip_zone_identifier_tree(root_dir: Path) -> None:
    """Remove :Zone.Identifier strictly from .dll files inside the 3 .NET/WebView2 runtime subdirs."""
    if sys.platform != "win32" or not root_dir.is_dir():
        return
    for parts in TARGET_MOTW_SUBDIRS:
        sub = root_dir.joinpath(*parts)
        if sub.is_dir():
            _strip_zone_identifier_dir(sub)


def _get_short_ascii_path(path: Path) -> Path | None:
    """Resolve Windows 8.3 short path if enabled on the volume and purely ASCII."""
    if sys.platform != "win32":
        return path if str(path).isascii() else None
    if os.environ.get("YOINKDL_FORCE_ASCII_RT_COPY") == "1":
        return None
    try:
        raw = str(path)
        if raw.isascii():
            return path
        kernel32 = ctypes.windll.kernel32
        kernel32.GetShortPathNameW.argtypes = [ctypes.c_wchar_p, ctypes.c_wchar_p, ctypes.c_uint]
        kernel32.GetShortPathNameW.restype = ctypes.c_uint
        buf_len = kernel32.GetShortPathNameW(raw, None, 0)
        if buf_len <= 0:
            return None
        buf = ctypes.create_unicode_buffer(buf_len + 1)
        written = kernel32.GetShortPathNameW(raw, buf, buf_len + 1)
        if written > 0 and buf.value.isascii() and os.path.exists(buf.value):
            return Path(buf.value)
    except Exception:
        pass
    return None


def _pick_writable_ascii_runtime_root() -> Path | None:
    """Select a guaranteed writable pure-ASCII directory (works even with Cyrillic user profiles)."""
    candidates: list[Path] = []
    pub = os.environ.get("PUBLIC", r"C:\Users\Public")
    if pub and pub.isascii():
        candidates.append(Path(pub) / "YoinkDL_rt")
    prog_data = os.environ.get("ProgramData", r"C:\ProgramData")
    if prog_data and prog_data.isascii():
        candidates.append(Path(prog_data) / "YoinkDL" / "clr_rt")
    temp_env = os.environ.get("TEMP", "")
    if temp_env and temp_env.isascii():
        candidates.append(Path(temp_env) / "YoinkDL_rt")
    candidates.append(Path(r"C:\Temp\YoinkDL_rt"))

    for cand in candidates:
        if not str(cand).isascii():
            continue
        try:
            cand.mkdir(parents=True, exist_ok=True)
            probe = cand / f".write_test_{os.getpid()}"
            probe.write_bytes(b"ok")
            probe.unlink(missing_ok=True)
            return cand
        except OSError:
            continue
    return None


def _sync_dir_incremental(src_dir: Path, dst_dir: Path) -> None:
    """Copy files from src_dir to dst_dir only when missing or size/mtime differs, stripping MotW."""
    if not src_dir.is_dir():
        return
    for src_file in src_dir.rglob("*"):
        if not src_file.is_file():
            continue
        rel = src_file.relative_to(src_dir)
        dst_file = dst_dir / rel
        try:
            src_st = src_file.stat()
            need_copy = True
            if dst_file.is_file():
                dst_st = dst_file.stat()
                if dst_st.st_size == src_st.st_size and abs(dst_st.st_mtime - src_st.st_mtime) < 1.5:
                    need_copy = False
            if need_copy:
                dst_file.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(src_file, dst_file)
            if dst_file.suffix.lower() == ".dll":
                _strip_zone_identifier(dst_file)
        except OSError:
            pass
    _strip_zone_identifier_dir(dst_dir)


def _resolve_bundle_root() -> Path:
    meipass = getattr(sys, "_MEIPASS", None)
    if meipass:
        return Path(meipass)
    return Path(__file__).resolve().parent


def _prepare_windows_dotnet_runtime() -> None:
    """
    Prepare Windows .NET Framework (clr_loader + pythonnet) before importing webview:
    - Strips :Zone.Identifier strictly from DLLs inside pythonnet/runtime, clr_loader/ffi/dlls, and webview/lib
    - Handles Cyrillic / non-ASCII paths via 8.3 short paths or a clean ASCII runtime mirror (YoinkDL_rt)
    """
    global _ASCII_WEBVIEW_LIB_DIR, _ASCII_RUNTIME_ROOT
    if sys.platform != "win32":
        return

    bundle_root = _resolve_bundle_root()
    _strip_zone_identifier_tree(bundle_root)

    # Locate source directories for clr_loader, pythonnet, and webview/lib
    try:
        import clr_loader
        import clr_loader.ffi as clr_ffi
        import clr_loader.netfx as clr_netfx
        import pythonnet
    except Exception:
        return

    clr_dlls_src = Path(clr_ffi.__file__).resolve().parent / "dlls"
    pynet_rt_src = Path(pythonnet.__file__).resolve().parent / "runtime"
    wv_lib_src = bundle_root / "webview" / "lib"
    if not wv_lib_src.is_dir():
        try:
            import importlib.util
            wv_spec = importlib.util.find_spec("webview")
            if wv_spec and wv_spec.origin:
                wv_lib_src = Path(wv_spec.origin).resolve().parent / "lib"
        except Exception:
            pass

    for d in (clr_dlls_src, pynet_rt_src, wv_lib_src):
        if d.is_dir():
            _strip_zone_identifier_dir(d)

    paths_need_ascii = any(
        d.is_dir() and not str(d).isascii()
        for d in (clr_dlls_src, pynet_rt_src, wv_lib_src)
    )
    if not paths_need_ascii and os.environ.get("YOINKDL_FORCE_ASCII_RT_COPY") != "1":
        return

    arch = "amd64" if sys.maxsize > 2**32 else "x86"
    clr_dlls_ascii = _get_short_ascii_path(clr_dlls_src) if clr_dlls_src.is_dir() else None
    pynet_rt_ascii = _get_short_ascii_path(pynet_rt_src) if pynet_rt_src.is_dir() else None
    wv_lib_ascii = _get_short_ascii_path(wv_lib_src) if wv_lib_src.is_dir() else None

    if clr_dlls_ascii is None or pynet_rt_ascii is None or (wv_lib_src.is_dir() and wv_lib_ascii is None):
        ascii_root = _pick_writable_ascii_runtime_root()
        if ascii_root is not None:
            _ASCII_RUNTIME_ROOT = ascii_root
            if clr_dlls_ascii is None and clr_dlls_src.is_dir():
                dst = ascii_root / "clr_loader" / "ffi" / "dlls"
                _sync_dir_incremental(clr_dlls_src, dst)
                clr_dlls_ascii = dst
            if pynet_rt_ascii is None and pynet_rt_src.is_dir():
                dst = ascii_root / "pythonnet" / "runtime"
                _sync_dir_incremental(pynet_rt_src, dst)
                pynet_rt_ascii = dst
            if wv_lib_ascii is None and wv_lib_src.is_dir():
                dst = ascii_root / "webview" / "lib"
                _sync_dir_incremental(wv_lib_src, dst)
                wv_lib_ascii = dst
            _strip_zone_identifier_tree(ascii_root)

    if wv_lib_ascii is not None and wv_lib_ascii.is_dir():
        _ASCII_WEBVIEW_LIB_DIR = wv_lib_ascii

    # Redirect clr_loader.ffi.load_netfx to the pure-ASCII ClrLoader.dll path
    if clr_dlls_ascii is not None:
        ascii_clr_dll = clr_dlls_ascii / arch / "ClrLoader.dll"
        if ascii_clr_dll.is_file():
            _strip_zone_identifier(ascii_clr_dll)

            def _load_netfx_ascii() -> Any:
                return clr_ffi.ffi.dlopen(str(ascii_clr_dll))

            clr_ffi.load_netfx = _load_netfx_ascii
            clr_netfx.load_netfx = _load_netfx_ascii

    # Pre-initialize pythonnet from the pure-ASCII Python.Runtime.dll before `import webview`
    if pynet_rt_ascii is not None and not getattr(pythonnet, "_LOADED", False):
        ascii_py_dll = pynet_rt_ascii / "Python.Runtime.dll"
        if ascii_py_dll.is_file():
            _strip_zone_identifier(ascii_py_dll)
            try:
                rt = clr_loader.get_netfx()
                pythonnet.set_runtime(rt)
                asm = rt.get_assembly(str(ascii_py_dll))
                init_fn = asm.get_function("Python.Runtime.Loader.Initialize")
                if init_fn(b"") == 0:
                    pythonnet._LOADER_ASSEMBLY = asm
                    pythonnet._LOADED = True
                    atexit.register(pythonnet.unload)
            except Exception:
                # Fallback: let pythonnet/webview attempt default loading
                pass


def _patch_webview_interop_paths() -> None:
    """Redirect pywebview's interop_dll_path to our clean ASCII webview/lib mirror when needed."""
    if sys.platform != "win32" or _ASCII_WEBVIEW_LIB_DIR is None:
        return
    try:
        import platform as _plat
        import webview.util as _wv_util

        orig_interop_dll_path = _wv_util.interop_dll_path
        ascii_lib = _ASCII_WEBVIEW_LIB_DIR

        def _ascii_interop_dll_path(dll_name: str) -> str:
            lookup = dll_name
            if lookup == "WebBrowserInterop.dll":
                lookup = (
                    "WebBrowserInterop.x64.dll"
                    if _plat.architecture()[0] == "64bit"
                    else "WebBrowserInterop.x86.dll"
                )
            direct = ascii_lib / lookup
            if direct.exists():
                return str(direct)
            runtime_native = ascii_lib / "runtimes" / lookup / "native"
            if runtime_native.exists():
                return str(runtime_native)
            return orig_interop_dll_path(dll_name)

        _wv_util.interop_dll_path = _ascii_interop_dll_path
    except Exception:
        pass


_prepare_windows_dotnet_runtime()

import webview

_patch_webview_interop_paths()

from yoinkdl_core import (
    APP_NAME,
    APP_USER_MODEL_ID,
    APP_VERSION,
    LOCAL_MEDIA_EXTS,
    MODE_VIDEO,
    LocalIPCServer,
    Win32TrayController,
    YoinkEngine,
    get_app_dir,
    get_clipboard_text,
    get_media_cache_dir,
    get_webview_storage_dir,
    normalize_local_media_path,
    open_external_url,
    parse_cli_args,
    prepend_app_dir_to_path,
    resolve_external_mode,
    resource_path,
    send_ipc_to_running_instance,
    set_clipboard_text,
)

# Win32 window icon & foreground constants
WM_SETICON = 0x0080
ICON_SMALL = 0
ICON_BIG = 1
IMAGE_ICON = 1
LR_LOADFROMFILE = 0x0010
SM_CXICON = 11
SM_CYICON = 12
SM_CXSMICON = 49
SM_CYSMICON = 50
SW_RESTORE = 9
SW_SHOW = 5
SW_MAXIMIZE = 3
SW_HIDE = 0


def _get_window_hwnd(window: Any) -> int:
    """Resolve the native Win32 HWND from a PyWebView WinForms window."""
    try:
        native = getattr(window, "native", None)
        if native is None:
            return 0
        handle = getattr(native, "Handle", None)
        if handle is None:
            return 0
        if hasattr(handle, "ToInt64"):
            return int(handle.ToInt64())
        return int(handle)
    except Exception:
        return 0


def _destroy_win32_icons(handles: tuple[int, int]) -> None:
    """Safely release previously loaded Win32 HICON handles."""
    if sys.platform != "win32":
        return
    try:
        user32 = ctypes.windll.user32
        user32.DestroyIcon.argtypes = [wintypes.HICON]
        user32.DestroyIcon.restype = wintypes.BOOL
        seen: set[int] = set()
        for h in handles:
            if h and h not in seen:
                seen.add(h)
                user32.DestroyIcon(h)
    except Exception:
        pass


def _apply_win32_window_icon(
    hwnd: int, ico_path: Path, prev_handles: tuple[int, int] = (0, 0)
) -> tuple[int, int]:
    """Apply crisp small + big icons to native Win32 HWND via WM_SETICON."""
    if sys.platform != "win32" or not hwnd or not ico_path.is_file():
        return prev_handles
    try:
        user32 = ctypes.windll.user32
        user32.LoadImageW.restype = wintypes.HANDLE
        user32.LoadImageW.argtypes = [
            wintypes.HINSTANCE,
            wintypes.LPCWSTR,
            wintypes.UINT,
            ctypes.c_int,
            ctypes.c_int,
            wintypes.UINT,
        ]
        user32.SendMessageW.restype = ctypes.c_ssize_t
        user32.SendMessageW.argtypes = [
            wintypes.HWND,
            wintypes.UINT,
            wintypes.WPARAM,
            wintypes.LPARAM,
        ]
        user32.GetSystemMetrics.argtypes = [ctypes.c_int]
        user32.GetSystemMetrics.restype = ctypes.c_int
        cx_big = user32.GetSystemMetrics(SM_CXICON) or 32
        cy_big = user32.GetSystemMetrics(SM_CYICON) or 32
        cx_small = user32.GetSystemMetrics(SM_CXSMICON) or 16
        cy_small = user32.GetSystemMetrics(SM_CYSMICON) or 16

        h_big = user32.LoadImageW(None, str(ico_path), IMAGE_ICON, cx_big, cy_big, LR_LOADFROMFILE)
        h_small = user32.LoadImageW(None, str(ico_path), IMAGE_ICON, cx_small, cy_small, LR_LOADFROMFILE)
        if h_big:
            user32.SendMessageW(hwnd, WM_SETICON, ICON_BIG, h_big)
        if h_small:
            user32.SendMessageW(hwnd, WM_SETICON, ICON_SMALL, h_small)
        new_handles = (int(h_small or 0), int(h_big or 0))
        old_to_free = tuple(h for h in prev_handles if h and h not in new_handles)
        if old_to_free:
            _destroy_win32_icons((old_to_free[0], old_to_free[1] if len(old_to_free) > 1 else 0))
        return new_handles
    except Exception:
        return prev_handles


def _force_foreground_hwnd(hwnd: int) -> None:
    """Reliably restore and bring a Windows HWND to foreground even from tray."""
    if sys.platform != "win32" or not hwnd:
        return
    try:
        user32 = ctypes.windll.user32
        kernel32 = ctypes.windll.kernel32
        user32.IsIconic.argtypes = [wintypes.HWND]
        user32.IsIconic.restype = wintypes.BOOL
        user32.ShowWindow.argtypes = [wintypes.HWND, ctypes.c_int]
        user32.ShowWindow.restype = wintypes.BOOL
        user32.GetForegroundWindow.argtypes = []
        user32.GetForegroundWindow.restype = wintypes.HWND
        kernel32.GetCurrentThreadId.argtypes = []
        kernel32.GetCurrentThreadId.restype = wintypes.DWORD
        user32.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
        user32.GetWindowThreadProcessId.restype = wintypes.DWORD
        user32.AttachThreadInput.argtypes = [wintypes.DWORD, wintypes.DWORD, wintypes.BOOL]
        user32.AttachThreadInput.restype = wintypes.BOOL
        user32.BringWindowToTop.argtypes = [wintypes.HWND]
        user32.BringWindowToTop.restype = wintypes.BOOL
        user32.SetForegroundWindow.argtypes = [wintypes.HWND]
        user32.SetForegroundWindow.restype = wintypes.BOOL

        if user32.IsIconic(hwnd):
            user32.ShowWindow(hwnd, SW_RESTORE)
        else:
            user32.ShowWindow(hwnd, SW_SHOW)

        fg_hwnd = user32.GetForegroundWindow()
        cur_tid = kernel32.GetCurrentThreadId()
        fg_tid = user32.GetWindowThreadProcessId(fg_hwnd, None) if fg_hwnd else 0
        attached = False
        if fg_tid and fg_tid != cur_tid:
            attached = bool(user32.AttachThreadInput(fg_tid, cur_tid, True))
        try:
            user32.BringWindowToTop(hwnd)
            user32.SetForegroundWindow(hwnd)
        finally:
            if attached:
                user32.AttachThreadInput(fg_tid, cur_tid, False)
    except Exception:
        pass


def _is_hwnd_maximized(hwnd: int) -> bool:
    if sys.platform != "win32" or not hwnd:
        return False
    try:
        user32 = ctypes.windll.user32
        user32.IsZoomed.argtypes = [wintypes.HWND]
        user32.IsZoomed.restype = wintypes.BOOL
        return bool(user32.IsZoomed(hwnd))
    except Exception:
        return False


def _sanitize_window_geometry(cfg: dict[str, Any]) -> tuple[int, int, int | None, int | None, bool]:
    """Validate saved window dimensions and coordinates against current virtual screen."""
    try:
        w = max(760, min(2600, int(cfg.get("window_width") or 980)))
    except Exception:
        w = 980
    try:
        h = max(620, min(1800, int(cfg.get("window_height") or 780)))
    except Exception:
        h = 780
    maximized = bool(cfg.get("window_maximized", False))

    x_val = cfg.get("window_x")
    y_val = cfg.get("window_y")
    x: int | None = None
    y: int | None = None
    if isinstance(x_val, int) and isinstance(y_val, int):
        if sys.platform == "win32":
            try:
                user32 = ctypes.windll.user32
                vx = int(user32.GetSystemMetrics(76))  # SM_XVIRTUALSCREEN
                vy = int(user32.GetSystemMetrics(77))  # SM_YVIRTUALSCREEN
                vw = int(user32.GetSystemMetrics(78)) or 1920  # SM_CXVIRTUALSCREEN
                vh = int(user32.GetSystemMetrics(79)) or 1080  # SM_CYVIRTUALSCREEN
                if (vx - 60) <= x_val <= (vx + vw - 160) and (vy - 20) <= y_val <= (vy + vh - 120):
                    x, y = x_val, y_val
            except Exception:
                x, y = None, None
        else:
            x, y = x_val, y_val
    return (w, h, x, y, maximized)


class YoinkBridgeApi:
    """Public JS-exposed API object for PyWebView. Internal refs start with '_'."""

    def __init__(self, shell: YoinkWebViewShell) -> None:
        self._shell = shell
        self._engine = shell.engine

    def get_initial_state(self) -> dict[str, Any]:
        return self._engine.get_initial_state()

    def ui_ready(self) -> dict[str, Any]:
        self._shell.mark_ui_ready()
        return {"ok": True}

    def inspect_source(self, raw_input: str, force: bool = False) -> dict[str, Any]:
        self._engine.inspect_source(str(raw_input or ""), force=bool(force))
        return {"ok": True}

    def pick_local_file(self) -> dict[str, Any]:
        exts = ";".join(f"*{ext}" for ext in sorted(LOCAL_MEDIA_EXTS))
        file_types = (
            f"Медіафайли ({exts})",
            "Усі файли (*.*)",
        )
        path = self._shell.open_file_dialog(webview.FileDialog.OPEN, file_types=file_types)
        return {"path": path or ""}

    def pick_output_dir(self) -> dict[str, Any]:
        initial = str(self._engine.config.get("output_dir") or "")
        path = self._shell.open_file_dialog(webview.FileDialog.FOLDER, directory=initial)
        return {"path": path or ""}

    def pick_cookies_file(self) -> dict[str, Any]:
        file_types = ("Файли Cookies (*.txt)", "Усі файли (*.*)")
        path = self._shell.open_file_dialog(webview.FileDialog.OPEN, file_types=file_types)
        return {"path": path or ""}

    def paste_clipboard(self) -> dict[str, Any]:
        text = get_clipboard_text().strip()
        return {"text": text}

    def copy_text(self, text: str) -> dict[str, Any]:
        ok = set_clipboard_text(str(text or ""))
        if ok:
            self._engine._set_status("Скопійовано в буфер обміну.", "success")
        return {"ok": ok}

    def open_external_url(self, url: str) -> dict[str, Any]:
        open_external_url(str(url or ""))
        return {"ok": True}

    def estimate_size(
        self,
        mode: str,
        quality: str,
        mute_audio: bool,
        audio_quality: str,
        clip_enabled: bool = False,
        clip_start: str = "",
        clip_end: str = "",
        clip_output_mode: str = "MP4",
    ) -> dict[str, Any]:
        return self._engine.estimate_size_for_ui(
            mode=str(mode or MODE_VIDEO),
            quality=str(quality or ""),
            mute_audio=bool(mute_audio),
            audio_quality=str(audio_quality or ""),
            clip_enabled=bool(clip_enabled),
            clip_start=str(clip_start or ""),
            clip_end=str(clip_end or ""),
            clip_output_mode=str(clip_output_mode or "MP4"),
        )

    def start_download(self, payload: dict[str, Any] | None = None, run_queue_only: bool = False) -> dict[str, Any]:
        return self._engine.start_download(payload=payload, run_queue_only=bool(run_queue_only))

    def cancel_download(self) -> dict[str, Any]:
        return self._engine.cancel_download()

    def add_to_queue(self, payload: dict[str, Any]) -> dict[str, Any]:
        return self._engine.add_to_queue(payload)

    def start_queue(self) -> dict[str, Any]:
        return self._engine.start_download(payload={}, run_queue_only=True)

    def remove_queue_item(self, item_id: int) -> dict[str, Any]:
        return self._engine.remove_queue_item(int(item_id))

    def clear_queue(self) -> dict[str, Any]:
        return self._engine.clear_queue()

    def toggle_preview(
        self,
        url: str,
        start_tc: str,
        end_tc: str,
        audio_only: bool = False,
        mute_requested: bool = False,
    ) -> dict[str, Any]:
        self._engine.toggle_preview(
            url=str(url or ""),
            start_tc=str(start_tc or ""),
            end_tc=str(end_tc or ""),
            audio_only=bool(audio_only),
            mute_requested=bool(mute_requested),
        )
        return {"ok": True}

    def extract_active_frame(self, seek_sec: float, which: str = "playhead") -> dict[str, Any]:
        self._engine.extract_active_frame(float(seek_sec or 0.0), str(which or "playhead"))
        return {"ok": True}

    def save_cover(self) -> dict[str, Any]:
        return self._engine.save_cover()

    def copy_last_file(self, filepath: str = "") -> dict[str, Any]:
        return self._engine.copy_last_file(str(filepath or "") or None)

    def send_to_telegram(self, filepath: str = "") -> dict[str, Any]:
        return self._engine.send_to_telegram(str(filepath or "") or None)

    def reveal_last_file(self, filepath: str = "") -> dict[str, Any]:
        return self._engine.reveal_last_file(str(filepath or "") or None)

    def open_output_dir(self, path: str = "") -> dict[str, Any]:
        return self._engine.open_output_dir(str(path or "") or None)

    def recheck_ffmpeg(self) -> dict[str, Any]:
        return self._engine.check_ffmpeg_tools()

    def update_ytdlp(self) -> dict[str, Any]:
        return self._engine.update_ytdlp()

    def save_config(self, updates: dict[str, Any] | None = None) -> dict[str, Any]:
        return self._engine.save_config(updates)

    def reset_settings(self) -> dict[str, Any]:
        return self._engine.reset_config_to_defaults()

    def full_reset(self, clear_url: bool = True) -> dict[str, Any]:
        self._engine.full_reset(clear_url=bool(clear_url))
        return {"ok": True}

    def restart_app(self) -> dict[str, Any]:
        self._shell.restart_app()
        return {"ok": True}

    def hide_to_tray(self) -> dict[str, Any]:
        self._shell.hide_to_tray()
        return {"ok": True}

    def get_native_host_status(self) -> dict[str, Any]:
        return self._engine.get_native_host_status()

    def register_native_host(self, extra_ext_id: str = "") -> dict[str, Any]:
        return self._engine.register_native_host(str(extra_ext_id or ""))

    def open_extension_dir(self) -> dict[str, Any]:
        return self._engine.open_extension_dir()

    def check_updates(self) -> dict[str, Any]:
        return self._engine.check_updates_manual()

    def install_update(self) -> dict[str, Any]:
        return self._engine.start_install_update(
            on_ready_bat=self._shell.launch_update_bat_and_exit,
            webview_storage_dir=self._shell._webview_storage_dir,
        )

    def cancel_update(self) -> dict[str, Any]:
        self._engine.cancel_install_update()
        return {"ok": True}

    def get_history(self) -> list[dict[str, Any]]:
        return self._engine.get_history()

    def clear_history(self) -> list[dict[str, Any]]:
        return self._engine.clear_history()

    def get_cache_stats(self) -> dict[str, int]:
        return self._engine.get_cache_stats()

    def clear_cache(self) -> dict[str, Any]:
        return self._engine.clear_cache()

    def save_cached_file_to_folder(self, filepath: str = "") -> dict[str, Any]:
        return self._engine.save_cached_file_to_folder(str(filepath or "") or None)

    def toggle_gpu(self, enabled: bool) -> dict[str, Any]:
        self._engine.toggle_gpu(bool(enabled))
        return {"ok": True}


_WEBVIEW_CACHE_SUBDIRS: tuple[str, ...] = ("Cache", "Code Cache", "Service Worker")


def compute_ui_fingerprint(ui_dir: Path, app_version: str = APP_VERSION) -> str:
    """Compute a deterministic SHA-256 fingerprint of APP_VERSION and all files under ui_dir."""
    h = hashlib.sha256()
    h.update(f"ver:{app_version}\n".encode("utf-8"))
    if ui_dir.is_dir():
        files = sorted(p for p in ui_dir.rglob("*") if p.is_file())
        for fp in files:
            rel = fp.relative_to(ui_dir).as_posix()
            h.update(rel.encode("utf-8"))
            h.update(b"\x00")
            try:
                h.update(fp.read_bytes())
            except OSError:
                pass
            h.update(b"\x00")
    return h.hexdigest()


def clear_webview_http_cache(storage_dir: Path) -> bool:
    """Remove WebView2 HTTP/JS cache folders inside storage_dir while preserving settings."""
    eb_root = storage_dir / "EBWebView"
    if not eb_root.is_dir():
        return False
    profiles: list[Path] = []
    default_prof = eb_root / "Default"
    if default_prof.is_dir():
        profiles.append(default_prof)
    try:
        for child in eb_root.iterdir():
            if child.is_dir() and child.name.startswith("Profile "):
                profiles.append(child)
    except OSError:
        pass

    cleared_any = False
    for prof in profiles:
        for sub_name in _WEBVIEW_CACHE_SUBDIRS:
            target = prof / sub_name
            if target.exists():
                cleared_any = True
                shutil.rmtree(target, ignore_errors=True)
    return cleared_any


def ensure_fresh_webview_cache(
    storage_dir: Path, ui_dir: Path, app_version: str = APP_VERSION
) -> bool:
    """
    Invalidate WebView2 HTTP/Code cache whenever APP_VERSION or ui/ assets change
    (e.g. after built-in GitHub updates or local rebuilds).
    """
    marker = storage_dir / ".ui_fingerprint"
    current_fp = compute_ui_fingerprint(ui_dir, app_version)
    saved_fp = ""
    try:
        if marker.is_file():
            saved_fp = marker.read_text(encoding="utf-8").strip()
    except OSError:
        saved_fp = ""

    if saved_fp == current_fp:
        return False

    clear_webview_http_cache(storage_dir)
    try:
        storage_dir.mkdir(parents=True, exist_ok=True)
        marker.write_text(current_fp, encoding="utf-8")
    except OSError:
        pass
    return True


def _install_bottle_no_cache() -> None:
    """Ensure PyWebView's Bottle static responses actually emit Cache-Control: no-store headers."""
    try:
        import bottle
    except Exception:
        return
    orig_static = getattr(bottle, "static_file", None)
    if orig_static is None or getattr(orig_static, "_yoink_nocache", False):
        return

    def _no_cache_static_file(*args: Any, **kwargs: Any) -> Any:
        hdrs = dict(kwargs.get("headers") or {})
        hdrs.setdefault("Cache-Control", "no-cache, no-store, must-revalidate")
        hdrs.setdefault("Pragma", "no-cache")
        hdrs.setdefault("Expires", "0")
        kwargs["headers"] = hdrs
        return orig_static(*args, **kwargs)

    _no_cache_static_file._yoink_nocache = True  # type: ignore[attr-defined]
    bottle.static_file = _no_cache_static_file


class YoinkWebViewShell:
    """Manages PyWebView window lifecycle, event pump, tray icon, IPC, and D&D."""

    def __init__(
        self,
        *,
        start_in_tray: bool = False,
        initial_open_url: str = "",
        initial_queue_url: str = "",
        initial_mode: str = "",
        initial_to_cache: bool = False,
    ) -> None:
        self.start_in_tray = start_in_tray
        self.initial_open_url = initial_open_url.strip()
        self.initial_queue_url = initial_queue_url.strip()
        self.initial_mode = initial_mode.strip().lower()
        self.initial_to_cache = bool(initial_to_cache)

        self._event_queue: queue.Queue[tuple[str, dict[str, Any]] | None] = queue.Queue()
        self._ui_ready = threading.Event()
        self._shutdown_done = False
        self._force_quit = False
        self._hidden_in_tray = bool(start_in_tray)
        self._icon_handles: tuple[int, int] = (0, 0)
        self._window: Any = None
        self._tray: Win32TrayController | None = None
        self._ipc: LocalIPCServer | None = None
        self._geom_save_lock = threading.Lock()
        self._geom_timer: threading.Timer | None = None
        self._last_drop_ts = 0.0
        self._last_drop_val = ""
        self._drop_bound = False
        self._webview_storage_dir: Path | None = None

        self.engine = YoinkEngine(emit_cb=self._enqueue_event)
        self.api = YoinkBridgeApi(self)

        self._pump_thread = threading.Thread(target=self._event_pump_loop, name="YoinkEventPump", daemon=True)
        self._pump_thread.start()

    # ------------------------------------------------------------------
    # Thread-safe Python -> JS event delivery (FIFO, deadlock-free)
    # ------------------------------------------------------------------
    def _enqueue_event(self, event_type: str, payload: dict[str, Any]) -> None:
        if self._shutdown_done:
            return
        self._event_queue.put((event_type, payload))

    def _event_pump_loop(self) -> None:
        self._ui_ready.wait()
        while True:
            item = self._event_queue.get()
            if item is None:
                break
            ev_type, payload = item
            win = self._window
            if win is None or self._shutdown_done:
                continue
            try:
                js = f"window.__yoinkEvent && window.__yoinkEvent({json.dumps(ev_type)}, {json.dumps(payload, ensure_ascii=False)});"
                win.evaluate_js(js)
            except Exception:
                pass

    def mark_ui_ready(self) -> None:
        if self._ui_ready.is_set():
            return
        self._ui_ready.set()
        self._apply_icon_now()
        self._bind_dom_drop()
        self.engine.run_startup_tasks()

        if self.initial_queue_url:
            self._handle_ipc_add_to_queue(
                self.initial_queue_url,
                self.initial_mode or "video",
                to_cache=self.initial_to_cache,
            )
        elif self.initial_open_url:
            self._handle_ipc_open_url(self.initial_open_url, self.initial_mode)

        if os.environ.get("YOINKDL_SMOKE_TEST") == "1":
            threading.Thread(target=self._run_smoke_test_probe, daemon=True).start()

    def _run_smoke_test_probe(self) -> None:
        time.sleep(1.2)
        result: dict[str, Any] = {"ok": False, "version_text": "", "title": "", "hwnd": 0}
        try:
            win = self._window
            if win is not None:
                result["hwnd"] = _get_window_hwnd(win)
                ver = win.evaluate_js("document.getElementById('versionBadge') ? document.getElementById('versionBadge').textContent : ''")
                title = win.evaluate_js("document.title")
                has_api = win.evaluate_js("Boolean(window.pywebview && window.pywebview.api && typeof window.pywebview.api.get_initial_state === 'function')")
                result["version_text"] = str(ver or "")
                result["title"] = str(title or "")
                result["has_api"] = bool(has_api)
                result["ok"] = bool(has_api and APP_VERSION in result["version_text"])
        except Exception as exc:
            result["error"] = str(exc)

        out_file = os.environ.get("YOINKDL_SMOKE_OUT", "").strip()
        if out_file:
            try:
                Path(out_file).write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
            except Exception:
                pass
        self.quit_app()

    # ------------------------------------------------------------------
    # Native File Dialogs, Window Icon, Geometry, Drag & Drop
    # ------------------------------------------------------------------
    def open_file_dialog(
        self,
        dialog_type: Any,
        *,
        directory: str = "",
        file_types: tuple[str, ...] = (),
    ) -> str:
        win = self._window
        if win is None:
            return ""
        try:
            kwargs: dict[str, Any] = {}
            if directory and os.path.isdir(directory):
                kwargs["directory"] = directory
            if file_types and dialog_type == webview.FileDialog.OPEN:
                kwargs["file_types"] = file_types
            res = win.create_file_dialog(dialog_type, **kwargs)
            if isinstance(res, (list, tuple)) and res:
                return str(res[0])
            if isinstance(res, str):
                return res
        except Exception as exc:
            self.engine._debug_log("DIALOG_ERR", f"Помилка діалогу вибору файлу: {exc}")
        return ""

    def _apply_icon_now(self) -> None:
        win = self._window
        if win is None or sys.platform != "win32":
            return
        ico_path = resource_path("icon.ico")
        if not ico_path.is_file():
            return
        hwnd = _get_window_hwnd(win)
        if hwnd:
            self._icon_handles = _apply_win32_window_icon(hwnd, ico_path, self._icon_handles)

    def _bind_dom_drop(self) -> None:
        if self._drop_bound or self._window is None:
            return
        try:
            self._window.dom.window.events.drop += self._on_dom_drop
            self._drop_bound = True
        except Exception as exc:
            self.engine._debug_log("DND_BIND", f"DOM drop bind fallback: {exc}")

    def _on_dom_drop(self, event: Any) -> None:
        if not isinstance(event, dict):
            return
        dt = event.get("dataTransfer") or {}
        files = dt.get("files") or []
        candidate = ""
        if isinstance(files, list) and files:
            for f in files:
                if isinstance(f, dict):
                    full = str(f.get("pywebviewFullPath") or "").strip()
                    if full and os.path.isfile(full):
                        candidate = full
                        break

        if not candidate:
            for key in ("text/uri-list", "text/plain"):
                val = str(dt.get(key) or "").strip()
                if val:
                    for line in val.splitlines():
                        ln = line.strip()
                        if ln and not ln.startswith("#"):
                            candidate = ln
                            break
                if candidate:
                    break

        if not candidate:
            return

        now = time.monotonic()
        if candidate == self._last_drop_val and (now - self._last_drop_ts) < 0.8:
            return
        self._last_drop_val = candidate
        self._last_drop_ts = now

        norm_local = normalize_local_media_path(candidate)
        final_src = norm_local if norm_local is not None else candidate
        self._enqueue_event("drop_source", {"url": final_src})

    def _schedule_geometry_save(self, *_args: Any) -> None:
        with self._geom_save_lock:
            if self._geom_timer is not None:
                self._geom_timer.cancel()
            self._geom_timer = threading.Timer(0.45, self._persist_window_geometry)
            self._geom_timer.daemon = True
            self._geom_timer.start()

    def _persist_window_geometry(self) -> None:
        win = self._window
        if win is None or self._shutdown_done:
            return
        try:
            hwnd = _get_window_hwnd(win)
            maximized = _is_hwnd_maximized(hwnd)
            updates: dict[str, Any] = {"window_maximized": maximized}
            if not maximized:
                w = int(getattr(win, "width", 0) or 0)
                h = int(getattr(win, "height", 0) or 0)
                x = getattr(win, "x", None)
                y = getattr(win, "y", None)
                if w >= 760 and h >= 620:
                    updates["window_width"] = w
                    updates["window_height"] = h
                if isinstance(x, int) and isinstance(y, int) and x > -30000 and y > -30000:
                    updates["window_x"] = x
                    updates["window_y"] = y
            self.engine.save_config(updates)
        except Exception:
            pass

    # ------------------------------------------------------------------
    # Tray & Single-Instance IPC
    # ------------------------------------------------------------------
    def _start_tray_and_ipc(self) -> None:
        ico_path = resource_path("icon.ico")
        if sys.platform == "win32":
            self._tray = Win32TrayController(
                ico_path=ico_path,
                tooltip=f"{APP_NAME} v{APP_VERSION}",
                on_open=self.restore_from_tray,
                on_paste_open=self.tray_paste_and_open,
                on_exit=self.quit_app,
            )
            self._tray.start()

        self._ipc = LocalIPCServer(
            get_status=lambda: {
                "ok": True,
                "app": APP_NAME,
                "version": APP_VERSION,
                "pid": os.getpid(),
                "queue_size": len(self.engine.download_queue),
                "busy": bool(self.engine.is_downloading),
                "is_downloading": bool(self.engine.is_downloading),
                "hidden_in_tray": self._hidden_in_tray,
            },
            on_focus=self.restore_from_tray,
            on_open_url=self._handle_ipc_open_url,
            on_add_to_queue=self._handle_ipc_add_to_queue,
            on_reload_history=self._handle_ipc_reload_history,
            debug_log_fn=self.engine._debug_log,
        )
        self._ipc.start()

    def _handle_ipc_reload_history(self) -> None:
        self.engine.load_history()
        self.engine._emit_history()

    def _handle_ipc_open_url(self, url: str, mode: str) -> None:
        self.restore_from_tray()
        self._enqueue_event("ipc_open_url", {"url": url, "mode": mode})

    def _handle_ipc_add_to_queue(self, url: str, mode: str, to_cache: bool = False) -> int:
        fields = resolve_external_mode(mode, str(self.engine.config.get("audio_quality") or ""))
        payload: dict[str, Any] = {"url": url, **fields, "save_to_cache": bool(to_cache)}
        if to_cache:
            payload["output_dir"] = str(get_media_cache_dir(create=True))
        res = self.engine.add_to_queue(payload)
        return int(res.get("count") or len(self.engine.download_queue))

    def hide_to_tray(self) -> None:
        win = self._window
        if win is None:
            return
        self._persist_window_geometry()
        self._hidden_in_tray = True
        try:
            win.hide()
        except Exception:
            hwnd = _get_window_hwnd(win)
            if hwnd and sys.platform == "win32":
                user32 = ctypes.windll.user32
                user32.ShowWindow.argtypes = [wintypes.HWND, ctypes.c_int]
                user32.ShowWindow.restype = wintypes.BOOL
                user32.ShowWindow(hwnd, SW_HIDE)

    def restore_from_tray(self) -> None:
        win = self._window
        if win is None:
            return
        self._hidden_in_tray = False
        try:
            win.show()
        except Exception:
            pass
        try:
            win.restore()
        except Exception:
            pass
        hwnd = _get_window_hwnd(win)
        if hwnd:
            _force_foreground_hwnd(hwnd)

    def tray_paste_and_open(self) -> None:
        self.restore_from_tray()
        clip = get_clipboard_text().strip()
        if clip:
            self._enqueue_event("tray_paste_url", {"url": clip})

    # ------------------------------------------------------------------
    # Window Closing, Restart, Updater Launch & Shutdown
    # ------------------------------------------------------------------
    def _on_window_closing(self) -> bool:
        if not self._force_quit and bool(self.engine.config.get("close_to_tray", False)):
            self.hide_to_tray()
            return False
        self._perform_shutdown()
        return True

    def _on_window_closed(self) -> None:
        self._perform_shutdown()

    def _perform_shutdown(self, *, non_blocking: bool = False) -> None:
        if self._shutdown_done:
            return
        self._persist_window_geometry()
        self._shutdown_done = True
        self._ui_ready.set()
        self._event_queue.put(None)

        ipc = self._ipc
        self._ipc = None
        tray = self._tray
        self._tray = None

        # Always remove tray icon synchronously (< 1 ms) so no ghost icon survives os._exit(0)
        if tray is not None:
            try:
                tray.remove_icon_sync()
            except Exception:
                pass

        def _cleanup_services() -> None:
            if ipc is not None:
                try:
                    ipc.stop()
                except Exception:
                    pass
            if tray is not None:
                try:
                    tray.stop()
                except Exception:
                    pass
            try:
                self.engine.shutdown_all()
            except Exception:
                pass

        if non_blocking:
            t = threading.Thread(target=_cleanup_services, name="YoinkFastShutdown", daemon=True)
            t.start()
            t.join(timeout=0.4)
        else:
            _cleanup_services()

    def _schedule_hard_exit(self, delay_sec: float = 0.25) -> None:
        """Remove tray icon synchronously and guarantee process exit even if CLR/WebView2 threads linger."""
        def _die() -> None:
            tray = self._tray
            if tray is not None:
                try:
                    tray.remove_icon_sync()
                except Exception:
                    pass
            os._exit(0)

        timer = threading.Timer(max(0.05, delay_sec), _die)
        timer.daemon = True
        timer.start()

    def quit_app(self) -> None:
        self._force_quit = True
        self._perform_shutdown(non_blocking=True)
        self._schedule_hard_exit(1.2)
        win = self._window
        if win is not None:
            try:
                win.destroy()
            except Exception:
                pass

    def restart_app(self) -> None:
        self._force_quit = True
        self._perform_shutdown(non_blocking=True)
        try:
            if getattr(sys, "frozen", False):
                cmd = [sys.executable, "--ignore-pid", str(os.getpid())]
            else:
                cmd = [sys.executable, str(Path(__file__).resolve()), "--ignore-pid", str(os.getpid())]
            subprocess.Popen(cmd, cwd=str(get_app_dir()))
        except Exception:
            pass
        self._schedule_hard_exit(0.35)
        win = self._window
        if win is not None:
            try:
                win.destroy()
            except Exception:
                pass

    def launch_update_bat_and_exit(self, bat_path: Path) -> None:
        self._force_quit = True
        self._perform_shutdown(non_blocking=True)
        try:
            popen_kwargs: dict[str, Any] = {
                "stdin": subprocess.DEVNULL,
                "stdout": subprocess.DEVNULL,
                "stderr": subprocess.DEVNULL,
                "close_fds": True,
            }
            if sys.platform == "win32":
                # Never combine CREATE_NO_WINDOW with DETACHED_PROCESS (Windows ignores CREATE_NO_WINDOW).
                create_no_window = getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000)
                create_new_group = getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0x00000200)
                popen_kwargs["creationflags"] = create_no_window | create_new_group
                si = subprocess.STARTUPINFO()
                si.dwFlags |= subprocess.STARTF_USESHOWWINDOW
                si.wShowWindow = SW_HIDE
                popen_kwargs["startupinfo"] = si
                subprocess.Popen(f'cmd.exe /d /s /c ""{bat_path}""', **popen_kwargs)
            else:
                subprocess.Popen(["cmd.exe", "/c", str(bat_path)], **popen_kwargs)
        except Exception:
            pass
        self._schedule_hard_exit(0.25)
        win = self._window
        if win is not None:
            try:
                win.destroy()
            except Exception:
                pass

    # ------------------------------------------------------------------
    # Run PyWebView Loop
    # ------------------------------------------------------------------
    def run(self) -> None:
        ui_index = resource_path("ui/index.html")
        if not ui_index.is_file():
            raise FileNotFoundError(f"UI entrypoint not found: {ui_index}")

        w, h, x, y, maximized = _sanitize_window_geometry(self.engine.config)

        create_kwargs: dict[str, Any] = {
            "title": f"{APP_NAME} v{APP_VERSION}",
            "url": str(ui_index),
            "js_api": self.api,
            "width": w,
            "height": h,
            "min_size": (760, 620),
            "resizable": True,
            "hidden": bool(self.start_in_tray),
            "maximized": bool(maximized and not self.start_in_tray),
            "background_color": "#0F1117",
            "text_select": True,
            "zoomable": False,
            "confirm_close": False,
        }
        if x is not None and y is not None:
            create_kwargs["x"] = x
            create_kwargs["y"] = y

        self._window = webview.create_window(**create_kwargs)
        self._window.events.closing += self._on_window_closing
        self._window.events.closed += self._on_window_closed
        self._window.events.shown += self._apply_icon_now
        self._window.events.loaded += self._bind_dom_drop
        self._window.events.resized += self._schedule_geometry_save
        self._window.events.moved += self._schedule_geometry_save

        self._start_tray_and_ipc()

        ico_path = resource_path("icon.ico")
        storage_dir = get_webview_storage_dir()
        if sys.platform == "win32" and not str(storage_dir).isascii():
            try:
                storage_dir.mkdir(parents=True, exist_ok=True)
            except OSError:
                pass
            short_st = _get_short_ascii_path(storage_dir)
            if short_st is not None:
                storage_dir = short_st
            else:
                ascii_base = _ASCII_RUNTIME_ROOT or _pick_writable_ascii_runtime_root()
                if ascii_base is not None:
                    storage_dir = ascii_base / "WebView2_cache"
        self._webview_storage_dir = storage_dir
        self.engine.set_webview_storage_dir(storage_dir)
        start_kwargs: dict[str, Any] = {
            "func": self._on_webview_started,
            "gui": "edgechromium",
            "http_server": True,
            "private_mode": False,
            "debug": os.environ.get("YOINKDL_DEVTOOLS") == "1",
        }
        if ico_path.is_file():
            start_kwargs["icon"] = str(ico_path)
        try:
            storage_dir.mkdir(parents=True, exist_ok=True)
            if ensure_fresh_webview_cache(storage_dir, ui_index.parent, APP_VERSION):
                self.engine._debug_log(
                    "WEBVIEW_CACHE",
                    f"Очищено застарілий HTTP-кеш WebView2 для v{APP_VERSION} ({storage_dir})",
                )
            start_kwargs["storage_path"] = str(storage_dir)
        except OSError:
            pass

        _install_bottle_no_cache()

        try:
            webview.start(**start_kwargs)
        finally:
            self._perform_shutdown()

    def _on_webview_started(self) -> None:
        self._apply_icon_now()
        self._bind_dom_drop()


def main() -> None:
    prepend_app_dir_to_path()
    cli = parse_cli_args()

    # Single-Instance check: forward CLI action to already-running YoinkDL instance
    if os.environ.get("YOINKDL_SMOKE_TEST") != "1":
        if cli.queue_url:
            if send_ipc_to_running_instance(
                "/add_to_queue",
                {"url": cli.queue_url, "mode": cli.mode or "video", "to_cache": bool(cli.to_cache)},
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
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(APP_USER_MODEL_ID)
        except Exception:
            pass

    shell = YoinkWebViewShell(
        start_in_tray=bool(cli.minimized_tray),
        initial_open_url=cli.open_url,
        initial_queue_url=cli.queue_url,
        initial_mode=cli.mode,
        initial_to_cache=bool(cli.to_cache),
    )
    shell.run()


if __name__ == "__main__":
    main()
