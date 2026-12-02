"""
YoinkDL v10.0 — Edge WebView2 (PyWebView) Desktop Shell.
All business logic, yt-dlp/FFmpeg/gallery-dl pipelines, tray controller,
IPC server, and GitHub updater live in yoinkdl_core.py.
"""

from __future__ import annotations

import ctypes
import json
import os
import queue
import subprocess
import sys
import threading
import time
from pathlib import Path
from typing import Any

import webview

from yoinkdl_core import (
    APP_NAME,
    APP_USER_MODEL_ID,
    APP_VERSION,
    LOCAL_MEDIA_EXTS,
    MODE_AUDIO,
    MODE_VIDEO,
    LocalIPCServer,
    Win32TrayController,
    YoinkEngine,
    get_app_dir,
    get_clipboard_text,
    normalize_local_media_path,
    open_external_url,
    parse_cli_args,
    prepend_app_dir_to_path,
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


def _apply_win32_window_icon(hwnd: int, ico_path: Path) -> tuple[int, int]:
    """Apply crisp small + big icons to native Win32 HWND via WM_SETICON."""
    if sys.platform != "win32" or not hwnd or not ico_path.is_file():
        return (0, 0)
    try:
        user32 = ctypes.windll.user32
        user32.LoadImageW.restype = ctypes.c_void_p
        user32.LoadImageW.argtypes = [
            ctypes.c_void_p,
            ctypes.c_wchar_p,
            ctypes.c_uint,
            ctypes.c_int,
            ctypes.c_int,
            ctypes.c_uint,
        ]
        user32.SendMessageW.restype = ctypes.c_longlong
        user32.SendMessageW.argtypes = [
            ctypes.c_void_p,
            ctypes.c_uint,
            ctypes.c_size_t,
            ctypes.c_void_p,
        ]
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
        return (int(h_small or 0), int(h_big or 0))
    except Exception:
        return (0, 0)


def _force_foreground_hwnd(hwnd: int) -> None:
    """Reliably restore and bring a Windows HWND to foreground even from tray."""
    if sys.platform != "win32" or not hwnd:
        return
    try:
        user32 = ctypes.windll.user32
        kernel32 = ctypes.windll.kernel32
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
        return bool(ctypes.windll.user32.IsZoomed(hwnd))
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
        return self._engine.start_install_update(on_ready_bat=self._shell.launch_update_bat_and_exit)

    def cancel_update(self) -> dict[str, Any]:
        self._engine.cancel_install_update()
        return {"ok": True}

    def get_history(self) -> list[dict[str, Any]]:
        return list(self._engine.history_items)

    def clear_history(self) -> list[dict[str, Any]]:
        return self._engine.clear_history()

    def toggle_gpu(self, enabled: bool) -> dict[str, Any]:
        self._engine.toggle_gpu(bool(enabled))
        return {"ok": True}


class YoinkWebViewShell:
    """Manages PyWebView window lifecycle, event pump, tray icon, IPC, and D&D."""

    def __init__(
        self,
        *,
        start_in_tray: bool = False,
        initial_open_url: str = "",
        initial_queue_url: str = "",
        initial_mode: str = "",
    ) -> None:
        self.start_in_tray = start_in_tray
        self.initial_open_url = initial_open_url.strip()
        self.initial_queue_url = initial_queue_url.strip()
        self.initial_mode = initial_mode.strip().lower()

        self._event_queue: queue.Queue[tuple[str, dict[str, Any]] | None] = queue.Queue()
        self._ui_ready = threading.Event()
        self._shutdown_done = False
        self._force_quit = False
        self._icon_handles: tuple[int, int] = (0, 0)
        self._window: Any = None
        self._tray: Win32TrayController | None = None
        self._ipc: LocalIPCServer | None = None
        self._geom_save_lock = threading.Lock()
        self._geom_timer: threading.Timer | None = None
        self._last_drop_ts = 0.0
        self._last_drop_val = ""
        self._drop_bound = False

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
            self._handle_ipc_add_to_queue(self.initial_queue_url, self.initial_mode or "video")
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
            self._icon_handles = _apply_win32_window_icon(hwnd, ico_path)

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
            },
            on_focus=self.restore_from_tray,
            on_open_url=self._handle_ipc_open_url,
            on_add_to_queue=self._handle_ipc_add_to_queue,
            on_reload_history=lambda: self.engine._emit_history(),
            debug_log_fn=self.engine._debug_log,
        )
        self._ipc.start()

    def _handle_ipc_open_url(self, url: str, mode: str) -> None:
        self.restore_from_tray()
        self._enqueue_event("ipc_open_url", {"url": url, "mode": mode})

    def _handle_ipc_add_to_queue(self, url: str, mode: str) -> int:
        target_mode = MODE_AUDIO if str(mode).lower() == "audio" else MODE_VIDEO
        res = self.engine.add_to_queue({"url": url, "mode": target_mode})
        return int(res.get("count") or len(self.engine.download_queue))

    def hide_to_tray(self) -> None:
        win = self._window
        if win is None:
            return
        self._persist_window_geometry()
        try:
            win.hide()
        except Exception:
            hwnd = _get_window_hwnd(win)
            if hwnd and sys.platform == "win32":
                ctypes.windll.user32.ShowWindow(hwnd, SW_HIDE)

    def restore_from_tray(self) -> None:
        win = self._window
        if win is None:
            return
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

    def _perform_shutdown(self) -> None:
        if self._shutdown_done:
            return
        self._persist_window_geometry()
        self._shutdown_done = True
        self._ui_ready.set()
        self._event_queue.put(None)

        if self._ipc is not None:
            try:
                self._ipc.stop()
            except Exception:
                pass
            self._ipc = None

        if self._tray is not None:
            try:
                self._tray.stop()
            except Exception:
                pass
            self._tray = None

        try:
            self.engine.shutdown_all()
        except Exception:
            pass

    def quit_app(self) -> None:
        self._force_quit = True
        self._perform_shutdown()
        win = self._window
        if win is not None:
            try:
                win.destroy()
            except Exception:
                pass

    def restart_app(self) -> None:
        self._force_quit = True
        self._perform_shutdown()
        try:
            if getattr(sys, "frozen", False):
                cmd = [sys.executable, "--ignore-pid", str(os.getpid())]
            else:
                cmd = [sys.executable, str(Path(__file__).resolve()), "--ignore-pid", str(os.getpid())]
            subprocess.Popen(cmd, cwd=str(get_app_dir()))
        except Exception:
            pass
        win = self._window
        if win is not None:
            try:
                win.destroy()
            except Exception:
                pass

    def launch_update_bat_and_exit(self, bat_path: Path) -> None:
        self._force_quit = True
        self._perform_shutdown()
        try:
            flags = 0x08000000 | 0x00000008  # CREATE_NO_WINDOW | DETACHED_PROCESS
            subprocess.Popen(
                ["cmd.exe", "/c", str(bat_path)],
                creationflags=flags if sys.platform == "win32" else 0,
                close_fds=True,
            )
        except Exception:
            pass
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
        local_appdata = os.environ.get("LOCALAPPDATA") or os.environ.get("TEMP") or str(get_app_dir())
        storage_dir = Path(local_appdata) / "YoinkDL" / "WebView2"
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
            start_kwargs["storage_path"] = str(storage_dir)
        except OSError:
            pass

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
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(APP_USER_MODEL_ID)
        except Exception:
            pass

    shell = YoinkWebViewShell(
        start_in_tray=bool(cli.minimized_tray),
        initial_open_url=cli.open_url,
        initial_queue_url=cli.queue_url,
        initial_mode=cli.mode,
    )
    shell.run()


if __name__ == "__main__":
    main()
