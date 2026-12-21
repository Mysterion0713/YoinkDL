"""
YoinkDL v11.4.1 — Легкий автономний Native Messaging Host (com.yoinkdl.host) для Chrome / Opera / Opera GX / Edge.
ВАЖЛИВО: Використовує ВИКЛЮЧНО стандартну бібліотеку Python та yoinkdl_shared.py
(0 імпортів tkinter / customtkinter / webview / PIL), щоб холодний старт займав < 0.1 с.
"""

from __future__ import annotations

from collections import deque
from datetime import datetime
from pathlib import Path
from typing import Any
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
    import msvcrt

from yoinkdl_shared import (
    APP_NAME,
    APP_VERSION,
    AUDIO_Q_M4A,
    AUDIO_Q_MP3_192,
    AUDIO_Q_MP3_320,
    CACHE_DEFAULT_MAX_FILES,
    CACHE_DEFAULT_MAX_MB,
    CACHE_DEFAULT_MIN_AGE_SEC,
    CACHE_DEFAULT_TTL_HOURS,
    COOKIES_NONE,
    CREATE_NEW_PROCESS_GROUP,
    CREATE_NO_WINDOW,
    DETACHED_PROCESS,
    MAX_HISTORY_ITEMS,
    MODE_AUDIO,
    MODE_VIDEO,
    NATIVE_HOST_NAME,
    QUALITY_1080,
    QUALITY_360,
    QUALITY_480,
    QUALITY_720,
    QUALITY_BEST,
    QUALITY_HEIGHT_MAP,
    SPEED_MAP,
    SPEED_UNLIMITED,
    SUNO_BROWSER_UA,
    add_media_stem,
    cleanup_owned_temp_files,
    resolve_final_file,
    TEMPLATE_AUTHOR_TITLE,
    TEMPLATE_DATE_TITLE,
    TEMPLATE_MAP,
    TEMPLATE_TITLE,
    YTDLP_VIDEO_SORT_SPEC,
    append_history_entry,
    build_cookies_args,
    build_js_runtime_args,
    clean_title_string,
    copy_file_to_clipboard_cf_hdrop,
    ensure_gallery_dl_exe,
    ensure_mp4_faststart_file,
    fetch_suno_track_info,
    find_ffmpeg,
    find_ffprobe,
    find_gallery_dl_exe,
    find_ytdlp_exe,
    focus_telegram_window,
    get_app_dir,
    get_default_downloads_dir,
    get_ipc_runtime_path,
    get_media_cache_dir,
    is_direct_gallery_url,
    is_suno_url,
    kill_process_tree,
    load_config_file,
    make_utf8_env,
    move_cached_file_to_dir,
    prepend_app_dir_to_path,
    prune_media_cache,
    resolve_cookies_browser_arg,
    safe_atomic_replace,
    sanitize_clean_filename,
    should_fallback_to_gallery_dl,
    update_history_filepath,
)
from yoinkdl_win32 import get_clipboard_hdrop_paths

_STDOUT_LOCK = threading.Lock()
_LOG_LOCK = threading.Lock()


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
        self.active_stems: set[str] = set()
        self._impersonate_supported: bool | None = None

    def register_proc(self, proc: subprocess.Popen) -> None:
        with self._lock:
            self.active_procs.add(proc)
        if self.cancel_event.is_set():
            kill_process_tree(proc)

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
            stems = set(self.active_stems)
        for p in procs:
            kill_process_tree(p)
        if out_dir and os.path.isdir(out_dir):
            time.sleep(0.2)
            self._cleanup_temp_in_dir(out_dir, pre_files, st_time, stems)

    def _cleanup_temp_in_dir(
        self, output_dir: str, pre_files: set[str], start_time: float, stems: set[str] | tuple[str, ...] = ()
    ) -> None:
        cleanup_owned_temp_files(output_dir, pre_files, start_time, stems, pid=os.getpid())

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
        self, req_id: str, url: str, fmt: str, to_cache: bool = False
    ) -> threading.Thread:
        if self.active_thread is not None and self.active_thread.is_alive():
            self.cancel_active()
            # Прапорець скасування можна зняти лише після повного виходу попереднього воркера
            self.active_thread.join()

        self.cancel_event.clear()
        t = threading.Thread(
            target=self._download_worker,
            args=(req_id, url, fmt, bool(to_cache)),
            daemon=False,
        )
        self.active_thread = t
        t.start()
        return t

    def _download_worker(
        self, req_id: str, url: str, fmt: str, to_cache: bool = False
    ) -> None:
        debug_log("DL_START", f"id={req_id} fmt={fmt} to_cache={to_cache} url={url}")
        cfg = load_config_file()
        if to_cache:
            output_dir = str(get_media_cache_dir(create=True))
        else:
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
            self.active_stems = set()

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
            self._cleanup_temp_in_dir(output_dir, pre_files, start_time, self.active_stems)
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

        if ok and final_file and os.path.exists(final_file):
            is_regular_file = os.path.isfile(final_file)
            fmt_badge = (
                "MP3 320k"
                if fmt == "mp3"
                else ("M4A Ориг." if fmt == "m4a" else f"MP4 {cfg.get('quality', QUALITY_BEST)}")
            )
            if not already_ex:
                append_history_entry(title or Path(final_file).stem, url, fmt_badge, final_file)
                call_running_gui_ipc("/reload_history", {}, timeout=0.3)

            in_cache = bool(to_cache)
            copied_to_clipboard = False
            result_msg = msg
            if in_cache:
                if is_regular_file and bool(cfg.get("cache_auto_copy", True)):
                    copied_to_clipboard = bool(copy_file_to_clipboard_cf_hdrop(final_file))
                try:
                    ttl_raw = cfg.get("cache_ttl_hours", CACHE_DEFAULT_TTL_HOURS)
                    ttl_h = (
                        int(ttl_raw)
                        if isinstance(ttl_raw, (int, float)) and not isinstance(ttl_raw, bool)
                        else CACHE_DEFAULT_TTL_HOURS
                    )
                    max_mb_raw = cfg.get("cache_max_mb", CACHE_DEFAULT_MAX_MB)
                    max_mb = (
                        int(max_mb_raw)
                        if isinstance(max_mb_raw, (int, float)) and not isinstance(max_mb_raw, bool)
                        else CACHE_DEFAULT_MAX_MB
                    )
                    protected = get_clipboard_hdrop_paths() | {final_file}
                    prune_media_cache(
                        ttl_hours=float(max(0, ttl_h)),
                        max_bytes=max(50, max_mb) * 1024 * 1024,
                        max_files=CACHE_DEFAULT_MAX_FILES,
                        min_age_sec=CACHE_DEFAULT_MIN_AGE_SEC,
                        protected_paths=protected,
                    )
                except Exception as exc:
                    debug_log("CACHE_PRUNE_ERR", f"{exc}")
                if not is_regular_file:
                    result_msg = "Галерея у кеші · натисніть «Зберегти в папку»"
                elif copied_to_clipboard:
                    result_msg = "У кеші · скопійовано в буфер (Ctrl+V)"
                else:
                    result_msg = "У кеші · натисніть «Копіювати» (Ctrl+V)"
            elif is_regular_file and not already_ex and bool(cfg.get("auto_copy_clipboard", False)):
                copied_to_clipboard = bool(copy_file_to_clipboard_cf_hdrop(final_file))

            debug_log("DL_OK", f"id={req_id} in_cache={in_cache} copied={copied_to_clipboard} file={final_file}")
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
                    "in_cache": in_cache,
                    "copied_to_clipboard": copied_to_clipboard,
                    "message": result_msg,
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

        meta = fetch_suno_track_info(url)
        if self.cancel_event.is_set():
            return False, "Скасовано.", "", "", False

        title = str(meta.get("title") or "Suno Track")
        uploader = str(meta.get("uploader") or "Suno")
        video_url = str(meta.get("_suno_video_url") or "")
        audio_url = str(meta.get("_suno_audio_url") or "")
        audio_only = fmt in ("mp3", "m4a") or not video_url
        src_url = audio_url if audio_only else video_url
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
            gdl_exe = ensure_gallery_dl_exe(cancel_check=self.cancel_event.is_set)
        except Exception as exc:
            return False, f"Не вдалося підготувати gallery-dl.exe: {exc}", "", "", False

        tmp_gal = Path(tempfile.mkdtemp(prefix=f"yoinkdl_hgal_{os.getpid()}_"))
        cmd = [str(gdl_exe), "--no-colors", "-D", str(tmp_gal), "--range", "1-50"]
        cmd.extend(build_cookies_args(c_browser, c_file))
        cmd.extend(["--", url])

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
            return True, f"Галерею збережено ({len(moved)} фото)!", str(sub), f"{sub.name} ({len(moved)} фото)", False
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
                    YTDLP_VIDEO_SORT_SPEC,
                    "--merge-output-format",
                    "mp4",
                    "--postprocessor-args",
                    "Merger+ffmpeg:-movflags +faststart",
                ]
            )

        cmd.extend(["--", url])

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
                        with self._lock:
                            add_media_stem(self.active_stems, tgt)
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
                        with self._lock:
                            add_media_stem(self.active_stems, fin)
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
            self._cleanup_temp_in_dir(output_dir, pre_files, start_time, self.active_stems)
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
        """Гарантує перенесення атома moov на початок MP4 (-movflags +faststart)."""
        ensure_mp4_faststart_file(
            mp4_file,
            ffmpeg_exe,
            register_proc=self.register_proc,
            unregister_proc=self.unregister_proc,
        )

    def _resolve_final_file(
        self,
        output_dir: str,
        pre_files: set[str],
        detected_filepath: str | None,
        start_time: float,
        already_downloaded: bool,
    ) -> str | None:
        if already_downloaded and detected_filepath:
            return detected_filepath
        return resolve_final_file(output_dir, pre_files, detected_filepath, start_time, self.active_stems)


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
        to_cache = bool(msg.get("to_cache", False))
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
        manager.start_download_async(req_id, url, fmt, to_cache=to_cache)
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
                ["explorer", "/select,", norm_p],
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

    if cmd == "save_cached_file":
        filepath = str(msg.get("filepath") or "").strip()
        norm_p = os.path.normpath(filepath) if filepath else ""
        if not norm_p or not os.path.exists(norm_p):
            send_nm_message(
                {
                    "type": "result",
                    "id": req_id,
                    "cmd": "save_cached_file",
                    "ok": False,
                    "error": "Файл у кеші не знайдено на диску.",
                }
            )
            return
        cfg = load_config_file()
        output_dir = str(cfg.get("output_dir") or "").strip() or get_default_downloads_dir()
        try:
            new_path = move_cached_file_to_dir(norm_p, output_dir, allow_overwrite=False)
        except Exception as exc:
            send_nm_message(
                {
                    "type": "result",
                    "id": req_id,
                    "cmd": "save_cached_file",
                    "ok": False,
                    "error": f"Не вдалося зберегти файл у папку: {exc}",
                }
            )
            return
        update_history_filepath(norm_p, new_path)
        call_running_gui_ipc("/reload_history", {}, timeout=0.3)
        send_nm_message(
            {
                "type": "result",
                "id": req_id,
                "cmd": "save_cached_file",
                "ok": True,
                "filepath": new_path,
                "filename": Path(new_path).name,
                "message": "Збережено в папку",
            }
        )
        return

    if cmd == "add_to_queue":
        url = str(msg.get("url") or "").strip()
        fmt = str(msg.get("format") or "video").strip().lower()
        to_cache = bool(msg.get("to_cache", False))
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
            "/add_to_queue", {"url": url, "mode": fmt, "to_cache": to_cache}, timeout=1.0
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

        launch_args = ["--minimized-tray", "--queue-url", url, "--mode", fmt]
        if to_cache:
            launch_args.append("--to-cache")
        launched = spawn_gui_detached(launch_args)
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
