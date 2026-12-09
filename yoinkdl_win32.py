"""
YoinkDL Win32 — system tray controller, local 127.0.0.1 IPC bridge,
HKCU Native Messaging Host registration, and startup orphan temp cleanup.
Zero GUI imports.
"""

from __future__ import annotations

import ctypes
import http.server
import json
import os
import re
import secrets
import shutil
import sys
import tempfile
import threading
import time
import urllib.request
from pathlib import Path
from typing import Any, Callable

if sys.platform == "win32":
    from ctypes import wintypes
    import winreg

from yoinkdl_shared import (
    APP_NAME,
    APP_VERSION,
    FIXED_EXTENSION_ID,
    NATIVE_HOST_NAME,
    NATIVE_HOST_REGISTRY_KEYS,
    get_app_dir,
    get_ipc_runtime_path,
    is_pid_running,
    resource_path,
    safe_atomic_replace,
)


def get_clipboard_hdrop_paths() -> set[str]:
    """
    Safely read Windows clipboard CF_HDROP file paths and return a set of normalized
    absolute paths (os.path.normcase(os.path.abspath(...))). Returns empty set on error
    or non-Windows platforms so cache pruning never deletes files awaiting Ctrl+V.
    """
    if sys.platform != "win32":
        return set()
    CF_HDROP = 15
    paths: set[str] = set()
    try:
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

        shell32.DragQueryFileW.argtypes = [
            wintypes.HANDLE,
            wintypes.UINT,
            wintypes.LPWSTR,
            wintypes.UINT,
        ]
        shell32.DragQueryFileW.restype = wintypes.UINT

        opened = False
        for _ in range(3):
            if user32.OpenClipboard(None):
                opened = True
                break
            time.sleep(0.015)
        if not opened:
            return set()
        try:
            if not user32.IsClipboardFormatAvailable(CF_HDROP):
                return set()
            hdrop = user32.GetClipboardData(CF_HDROP)
            if not hdrop:
                return set()
            count = int(shell32.DragQueryFileW(hdrop, 0xFFFFFFFF, None, 0))
            for idx in range(count):
                needed = int(shell32.DragQueryFileW(hdrop, idx, None, 0))
                if needed <= 0:
                    continue
                buf = ctypes.create_unicode_buffer(needed + 1)
                written = int(shell32.DragQueryFileW(hdrop, idx, buf, needed + 1))
                if written > 0 and buf.value:
                    paths.add(os.path.normcase(os.path.abspath(buf.value)))
        finally:
            try:
                user32.CloseClipboard()
            except Exception:
                pass
    except Exception:
        return set()
    return paths


def cleanup_orphan_temp_files(
    debug_log_fn: Callable[[str, str], None] | None = None,
) -> tuple[int, int]:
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
    """Повертає абсолютний шлях до yoinkdl_host.exe (або створює .cmd-обгортку лише при запуску з сирців)."""
    app_dir = get_app_dir()
    direct_exe = app_dir / "yoinkdl_host.exe"
    if direct_exe.is_file():
        return direct_exe.resolve()

    if getattr(sys, "frozen", False):
        raise FileNotFoundError(
            "Не знайдено yoinkdl_host.exe (можливо, видалений антивірусом / Windows Defender). "
            "Відновіть файл із карантину або перевстановіть YoinkDL."
        )

    dist_exe = app_dir / "dist" / "YoinkDL" / "yoinkdl_host.exe"
    if dist_exe.is_file():
        return dist_exe.resolve()

    host_py = app_dir / "yoinkdl_host.py"
    if not host_py.is_file():
        raise FileNotFoundError(
            f"Не знайдено ні yoinkdl_host.exe, ні вихідний скрипт {host_py.name}."
        )
    dev_cmd = app_dir / "yoinkdl_host_dev.cmd"
    py_exe = Path(sys.executable).resolve()
    cmd_body = f'@echo off\r\nchcp 65001 >nul 2>&1\r\n"{py_exe}" "{host_py.resolve()}" %*\r\n'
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
        if host_bin.suffix.lower() == ".exe":
            stale_dev_cmd = get_app_dir() / "yoinkdl_host_dev.cmd"
            try:
                stale_dev_cmd.unlink(missing_ok=True)
            except OSError:
                pass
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
        if getattr(sys, "frozen", False):
            local_host_exe = get_app_dir() / "yoinkdl_host.exe"
            if bin_p.suffix.lower() != ".exe" or not local_host_exe.is_file():
                return (
                    False,
                    "Відсутній yoinkdl_host.exe — перевірте карантин антивірусу або оновіть YoinkDL",
                )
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

    try:
        expected_bin = resolve_native_host_executable()
    except FileNotFoundError as exc:
        if debug_log_fn is not None:
            debug_log_fn("NATIVE_HOST", f"Автосинхронізацію пропущено: {exc}")
        return False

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

    if expected_bin.suffix.lower() == ".exe":
        stale_dev_cmd = get_app_dir() / "yoinkdl_host_dev.cmd"
        try:
            stale_dev_cmd.unlink(missing_ok=True)
        except OSError:
            pass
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
        on_add_to_queue: Callable[..., int],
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
                            "busy": bool(st.get("busy", st.get("is_downloading", False))),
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
                    to_cache = bool(data.get("to_cache", False))
                    try:
                        q_cnt = parent_ipc._on_add_to_queue(url, mode_str, to_cache)
                    except TypeError:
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
