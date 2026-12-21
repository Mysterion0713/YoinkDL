"""
YoinkDL Core — compact headless engine orchestrator (0 GUI imports).
Composes yoinkdl_shared, yoinkdl_win32, yoinkdl_media, and yoinkdl_updater,
and exposes YoinkEngine + compatible symbols for yoinkdl.py.
"""

from __future__ import annotations

from collections import deque
import concurrent.futures
import hashlib
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import traceback
import urllib.request
from dataclasses import asdict
from datetime import datetime
from pathlib import Path
from typing import Any, Callable

from yoinkdl_shared import (  # noqa: F401
    ALL_MODES,
    APP_NAME,
    APP_USER_MODEL_ID,
    APP_VERSION,
    AUDIO_Q_M4A,
    AUDIO_Q_MP3_192,
    AUDIO_Q_MP3_320,
    AUDIO_QUALITY_OPTIONS,
    CHROME_COOKIE_LOCK_HINT,
    CLIP_OUT_10MB,
    CLIP_OUT_GIF,
    CLIP_OUT_MP4,
    CLIP_OUT_OPTIONS,
    COLORS,
    COOKIES_NONE,
    COOKIES_OPTIONS,
    CREATE_NO_WINDOW,
    FFMPEG_SHARED_DLL_PATTERNS,
    FIXED_EXTENSION_ID,
    GALLERY_DL_API_URLS,
    GALLERY_DL_FALLBACK_URL,
    GITHUB_LATEST_API_URL,
    GITHUB_RELEASES_URL,
    GITHUB_REPO,
    GITHUB_REPO_URL,
    LOCAL_AUDIO_EXTS,
    LOCAL_MEDIA_EXTS,
    LOCAL_VIDEO_EXTS,
    MAX_CONTENT_WIDTH,
    MAX_HISTORY_ITEMS,
    MIN_CLIP_DURATION_SEC,
    MODE_AUDIO,
    MODE_AUDIO_M4A,
    MODE_AUDIO_MP3,
    MODE_VIDEO,
    NATIVE_HOST_NAME,
    NATIVE_HOST_REGISTRY_KEYS,
    PARALLEL_OPTIONS,
    QUALITY_1080,
    QUALITY_360,
    QUALITY_480,
    QUALITY_720,
    QUALITY_BEST,
    QUALITY_HEIGHT_MAP,
    QUALITY_OPTIONS,
    QUALITY_STEPS,
    QUEUE_DONE,
    QUEUE_ERROR,
    QUEUE_RUNNING,
    QUEUE_WAITING,
    SPEED_10M,
    SPEED_2M,
    SPEED_5M,
    SPEED_MAP,
    SPEED_OPTIONS,
    SPEED_UNLIMITED,
    SUNO_BROWSER_UA,
    TEMP_FILE_REGEX,
    add_media_stem,
    check_download_sha256,
    CACHE_DEFAULT_MAX_FILES,
    CACHE_DEFAULT_MAX_MB,
    CACHE_DEFAULT_MIN_AGE_SEC,
    CACHE_DEFAULT_TTL_HOURS,
    CACHE_TTL_OPTIONS,
    cleanup_owned_temp_files,
    clear_media_cache,
    get_media_cache_dir,
    get_media_cache_stats,
    is_in_media_cache,
    move_cached_file_to_dir,
    prune_media_cache,
    resolve_final_file,
    resolve_external_mode,
    update_history_filepath,
    TEMPLATE_AUTHOR_TITLE,
    TEMPLATE_DATE_TITLE,
    TEMPLATE_MAP,
    TEMPLATE_OPTIONS,
    TEMPLATE_TITLE,
    UPDATE_PRESERVE_FILES,
    WINGET_FFMPEG_CMD,
    YTDLP_RELEASE_URL,
    YTDLP_VIDEO_SORT_SPEC,
    QueueItem,
    append_history_entry,
    build_cookies_args,
    build_gallery_dl_command,
    build_js_runtime_args,
    build_thumbnail_fetch_candidates,
    clean_title_string,
    compute_default_clip_range,
    copy_file_to_clipboard_cf_hdrop,
    derive_gallery_folder_name,
    download_suno_url_to_file,
    ensure_gallery_dl_exe,
    ensure_mp4_faststart_file,
    extract_suno_uuid,
    fetch_suno_track_info,
    find_deno_exe,
    find_ffmpeg,
    find_ffplay,
    find_ffprobe,
    find_gallery_dl_exe,
    find_ytdlp_exe,
    focus_telegram_window,
    format_archive_size,
    format_clip_filename_tag,
    format_clip_short_duration,
    format_clip_timecode,
    format_duration,
    format_gallery_count_label,
    format_log_tail,
    format_task_badge,
    get_app_dir,
    get_clipboard_text,
    get_config_path,
    get_debug_log_path,
    get_default_config,
    get_default_downloads_dir,
    get_gallery_dl_exe_path,
    get_history_path,
    get_ipc_runtime_path,
    get_webview_storage_dir,
    get_ytdlp_exe_path,
    inspect_gallery_dl_metadata,
    is_audio_mode,
    is_direct_gallery_url,
    is_newer_version,
    is_pid_running,
    is_suno_url,
    is_tiktok_url,
    kill_process_tree,
    load_config_file,
    load_history_file,
    make_utf8_env,
    mask_sensitive_log_text,
    normalize_loaded_config,
    open_external_url,
    organize_downloaded_gallery_files,
    parse_cli_args,
    parse_timecode_to_seconds,
    parse_url_timestamp,
    parse_version_tuple,
    prepend_app_dir_to_path,
    probe_media_duration_ffprobe,
    resolve_cookies_browser_arg,
    resolve_gallery_dl_download_url,
    resource_path,
    safe_atomic_replace,
    sanitize_clean_filename,
    save_config_file,
    save_history_file,
    set_clipboard_text,
    should_fallback_to_gallery_dl,
    validate_clip_range,
)
from yoinkdl_win32 import (  # noqa: F401
    LocalIPCServer,
    Win32TrayController,
    auto_sync_native_host_if_registered,
    build_native_host_manifest_dict,
    cleanup_orphan_temp_files,
    get_browser_extension_dir,
    get_clipboard_hdrop_paths,
    get_native_host_manifest_path,
    get_native_host_registration_status,
    register_native_host_hkcu,
    resolve_native_host_executable,
    send_ipc_to_running_instance,
)
from yoinkdl_media import (  # noqa: F401
    HW_ENCODER_ORDER,
    _get_pil,
    build_safe_local_output_path,
    build_section_gpu_downloader_args,
    build_under_10mb_vf,
    build_video_encoder_args,
    build_ytdlp_download_command,
    check_impersonate_chrome_support,
    compute_centered_side_padding,
    detect_ffmpeg_hw_encoder,
    estimate_full_media_bytes,
    estimate_media_size_str,
    extract_preview_streams_and_headers,
    fetch_storyboard_frames,
    format_ffmpeg_headers_arg,
    humanize_ytdlp_error,
    inspect_local_media_file,
    is_chrome_cookie_lock_error,
    is_gpu_section_encode_error,
    is_log_error_message,
    is_preprocessing_conversion_error,
    is_safe_temp_preview_file,
    normalize_local_media_path,
    parse_ytdlp_cookies_header,
    pil_image_to_data_uri,
    plan_under_10mb_encode,
    step_down_height,
    summarize_ytdlp_error_badge,
)
from yoinkdl_updater import (  # noqa: F401
    ReleaseUpdateInfo,
    build_apply_update_bat_script,
    check_github_latest_release,
    extract_and_prepare_update_stage,
    extract_sha256_digest,
    fetch_github_latest_release,
    fetch_latest_gallery_dl_release,
    get_gallery_dl_version,
    parse_github_release_payload,
    update_gallery_dl_binary,
    verify_file_sha256,
)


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
        self._history_lock = threading.RLock()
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
        self._webview_storage_dir: Path | None = None
        self._cache_stop_event = threading.Event()
        self._start_cache_maintenance_loop()

    def set_webview_storage_dir(self, storage_dir: Path | str | None) -> None:
        if storage_dir is None:
            self._webview_storage_dir = None
            return
        try:
            self._webview_storage_dir = Path(storage_dir)
        except Exception:
            self._webview_storage_dir = None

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
        self._emit("history_updated", {"items": self.get_history()})

    def _emit_cache_stats(self) -> dict[str, int]:
        stats = self.get_cache_stats()
        self._emit("cache_stats", stats)
        return stats

    def _start_cache_maintenance_loop(self) -> None:
        """4-level auto-cleanup triggers #1 (2s after startup) and #3 (every 30 min)."""
        def _loop() -> None:
            if self._cache_stop_event.wait(2.0):
                return
            self._prune_cache_safe()
            while not self._cache_stop_event.wait(1800.0):
                self._prune_cache_safe()

        threading.Thread(target=_loop, name="YoinkCacheMaintenance", daemon=True).start()

    def _get_cache_protected_paths(self, extra: str | None = None) -> set[str]:
        protected = get_clipboard_hdrop_paths()
        if self.last_downloaded_file:
            protected.add(self.last_downloaded_file)
        if extra:
            protected.add(extra)
        return protected

    def _prune_cache_safe(self, extra_protected: str | None = None) -> dict[str, int]:
        try:
            ttl_raw = self.config.get("cache_ttl_hours", CACHE_DEFAULT_TTL_HOURS)
            ttl_h = int(ttl_raw) if isinstance(ttl_raw, (int, float)) and not isinstance(ttl_raw, bool) else CACHE_DEFAULT_TTL_HOURS
            max_mb_raw = self.config.get("cache_max_mb", CACHE_DEFAULT_MAX_MB)
            max_mb = int(max_mb_raw) if isinstance(max_mb_raw, (int, float)) and not isinstance(max_mb_raw, bool) else CACHE_DEFAULT_MAX_MB
            res = prune_media_cache(
                ttl_hours=float(max(0, ttl_h)),
                max_bytes=max(50, max_mb) * 1024 * 1024,
                max_files=CACHE_DEFAULT_MAX_FILES,
                min_age_sec=CACHE_DEFAULT_MIN_AGE_SEC,
                protected_paths=self._get_cache_protected_paths(extra_protected),
            )
            if int(res.get("removed", 0)) > 0:
                self._debug_log(
                    "CACHE_PRUNE",
                    f"Видалено з кешу: {res['removed']} файл(ів), звільнено {format_archive_size(res['freed_bytes'])}",
                )
                self._emit_history()
            self._emit_cache_stats()
            return res
        except Exception as exc:
            self._debug_log("CACHE_ERR", f"Помилка очищення кешу: {exc}")
            return {"removed": 0, "freed_bytes": 0, "remaining_count": 0, "remaining_bytes": 0}

    def _handle_post_download_cache(
        self,
        final_file: str | None,
        auto_copy_enabled: bool,
        *,
        already_dl: bool = False,
        allow_auto_copy: bool = True,
    ) -> None:
        """Handle clipboard auto-copy and trigger #2 cache prune after download completes."""
        in_cache = is_in_media_cache(final_file)
        if allow_auto_copy and final_file and os.path.isfile(final_file) and not already_dl:
            if in_cache and bool(self.config.get("cache_auto_copy", True)):
                if copy_file_to_clipboard_cf_hdrop(final_file):
                    self._log("📋 Файл у кеші скопійовано в буфер — тисніть Ctrl+V у Telegram")
            elif auto_copy_enabled:
                if copy_file_to_clipboard_cf_hdrop(final_file):
                    self._log(f"📋 Автокопіювання: «{Path(final_file).name}» у буфері обміну")
        if in_cache:
            self._prune_cache_safe(extra_protected=final_file)

    def get_cache_stats(self) -> dict[str, int]:
        return get_media_cache_stats()

    def clear_cache(self) -> dict[str, Any]:
        res = clear_media_cache(protected_paths=None)
        if self.last_downloaded_file and is_in_media_cache(self.last_downloaded_file) and not os.path.exists(self.last_downloaded_file):
            self._disable_post_download()
        stats = self._emit_cache_stats()
        self._emit_history()
        removed = int(res.get("removed", 0))
        freed = int(res.get("freed_bytes", 0))
        if removed > 0:
            self._set_status(f"Кеш очищено ({removed} файл(ів), {format_archive_size(freed)}).", "success")
            self._log(f"🧹 Кеш очищено вручну: {removed} файл(ів), звільнено {format_archive_size(freed)}")
        else:
            self._set_status("Кеш уже порожній.", "muted")
        return {"ok": True, **res, "cache_stats": stats}

    def save_cached_file_to_folder(self, filepath: str | None = None) -> dict[str, Any]:
        target = str(filepath or self.last_downloaded_file or "").strip()
        if not target or not os.path.exists(target):
            self._set_status("Файл у кеші вже відсутній.", "warning")
            return {"ok": False, "error": "Файл у кеші не знайдено."}
        dst_dir = str(self.config.get("output_dir") or get_default_downloads_dir()).strip()
        allow_ow = bool(self.config.get("overwrite", False))
        try:
            new_path = move_cached_file_to_dir(target, dst_dir, allow_overwrite=allow_ow)
        except Exception as exc:
            self._set_status(f"Не вдалося зберегти файл у папку: {exc}", "danger")
            return {"ok": False, "error": str(exc)}

        if self.last_downloaded_file:
            try:
                if os.path.normcase(os.path.abspath(self.last_downloaded_file)) == os.path.normcase(os.path.abspath(target)):
                    self._enable_post_download(new_path)
            except Exception:
                pass

        with self._history_lock:
            self.history_items = update_history_filepath(target, new_path)
        self._emit_history()
        stats = self._emit_cache_stats()
        self._set_status(f"Збережено в папку: {Path(new_path).name}", "success")
        self._log(f"💾 Перенесено з кешу в папку: {new_path}")
        return {
            "ok": True,
            "filepath": new_path,
            "filename": Path(new_path).name,
            "cache_stats": stats,
            "last_downloaded_in_cache": is_in_media_cache(self.last_downloaded_file),
        }

    def _enable_post_download(self, filepath: str) -> None:
        self.last_downloaded_file = filepath
        self._emit(
            "post_download",
            {
                "enabled": True,
                "filepath": filepath,
                "filename": Path(filepath).name,
                "in_cache": is_in_media_cache(filepath),
            },
        )

    def _disable_post_download(self) -> None:
        self.last_downloaded_file = None
        self._emit("post_download", {"enabled": False, "filepath": "", "filename": "", "in_cache": False})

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
        with self._history_lock:
            hist_path = get_history_path()
            if not hist_path.is_file():
                self.history_items = []
                return []
            try:
                raw = json.loads(hist_path.read_text(encoding="utf-8"))
                if isinstance(raw, list):
                    self.history_items = [x for x in raw if isinstance(x, dict)][:MAX_HISTORY_ITEMS]
            except Exception as exc:
                # Тимчасова помилка читання не повинна стирати вже завантажену історію
                self._debug_log("HISTORY_ERR", f"Помилка читання history.json: {exc}")
            return list(self.history_items)

    def save_history(self) -> None:
        with self._history_lock:
            hist_path = get_history_path()
            tmp_h = hist_path.with_name(f"{hist_path.stem}.{os.getpid()}_{threading.get_ident()}.tmp")
            try:
                tmp_h.write_text(
                    json.dumps(self.history_items[:MAX_HISTORY_ITEMS], ensure_ascii=False, indent=2),
                    encoding="utf-8",
                )
                safe_atomic_replace(tmp_h, hist_path)
            except Exception as exc:
                self._debug_log("HISTORY_ERR", f"Не вдалося зберегти history.json: {exc}")
            finally:
                tmp_h.unlink(missing_ok=True)

    def add_to_history(self, title: str, url: str, fmt_badge: str, filepath: str | None) -> None:
        entry = {
            "time": datetime.now().strftime("%d.%m %H:%M"),
            "title": (title or url)[:110],
            "url": url,
            "format": fmt_badge,
            "filepath": filepath or "",
        }
        with self._history_lock:
            self.load_history()  # записи, додані yoinkdl_host.exe
            self.history_items = [e for e in self.history_items if e.get("url") != url]
            self.history_items.insert(0, entry)
            self.history_items = self.history_items[:MAX_HISTORY_ITEMS]
            self.save_history()
        self._emit_history()

    def get_history(self) -> list[dict[str, Any]]:
        with self._history_lock:
            raw_items = list(self.history_items)
        enriched: list[dict[str, Any]] = []
        for it in raw_items:
            row = dict(it)
            fp = str(row.get("filepath") or "").strip()
            row["in_cache"] = is_in_media_cache(fp)
            row["file_exists"] = bool(fp and os.path.exists(fp))
            enriched.append(row)
        return enriched

    def clear_history(self) -> list[dict[str, Any]]:
        with self._history_lock:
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
            "history": self.get_history(),
            "queue": [it.to_ui_dict() for it in self.download_queue],
            "ffmpeg": self._get_ffmpeg_status_dict(),
            "native_host": self.get_native_host_status(),
            "last_downloaded_file": self.last_downloaded_file or "",
            "last_downloaded_in_cache": is_in_media_cache(self.last_downloaded_file),
            "cache_stats": self.get_cache_stats(),
            "cache_dir": str(get_media_cache_dir(create=False)),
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
                "cache_ttl_options": list(CACHE_TTL_OPTIONS),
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
            removed, freed_bytes = cleanup_orphan_temp_files(debug_log_fn=self._debug_log)
            if removed > 0:
                self._debug_log(
                    "CLEANUP",
                    f"Автоприбирання %TEMP% на старті: видалено {removed} файл(ів) ({format_archive_size(freed_bytes)})",
                )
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
            if total > 0 and downloaded != total:
                raise RuntimeError(f"завантаження обірвалося ({downloaded} з {total} байт)")
            check_download_sha256(tmp_path, YTDLP_RELEASE_URL, self._log)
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
        # Процес, запущений уже після натискання «Скасувати», одразу зупиняється
        if self.is_downloading and self.cancel_event.is_set():
            kill_process_tree(proc, non_blocking=True)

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

    def _cleanup_temp_files(
        self, output_dir: str, pre_existing_files: set[str], start_time: float, stems: set[str] | tuple[str, ...] = ()
    ) -> None:
        """Тимчасові файли одного завдання: за його назвами та власним потоком, без файлів інших воркерів."""
        cleanup_owned_temp_files(output_dir, pre_existing_files, start_time, stems)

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
            if d and os.path.isdir(d):
                # Лише файли з PID цього процесу; чужі .webp / .part не чіпаються
                cleanup_owned_temp_files(d, set(), self._session_start_time, pid=os.getpid())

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
                    "--",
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
        if local_media is None and not raw.lower().startswith(("http://", "https://")):
            self._set_status("Вкажіть коректне http/https посилання або локальний медіафайл.", "warning")
            return {"ok": False, "error": "Некоректне посилання (очікується http://, https:// або локальний файл)."}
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

    def _build_gallery_preview_info(
        self,
        url: str,
        *,
        cookies_browser: str = COOKIES_NONE,
        cookies_file: str = "",
    ) -> tuple[dict[str, Any] | None, str]:
        """Отримує прев'ю-метадані фото-поста/галереї через gallery-dl (або повертає базову картку)."""
        gdl_exe = find_gallery_dl_exe()
        if gdl_exe is not None:
            parsed, err_txt = inspect_gallery_dl_metadata(
                gdl_exe,
                url,
                cookies_browser=cookies_browser,
                cookies_file=cookies_file,
                timeout_sec=12.0,
            )
            if parsed is not None:
                return parsed, ""
            low_err = (err_txt or "").lower()
            if (
                is_chrome_cookie_lock_error(err_txt)
                or "blocked by network security" in low_err
                or "authentication" in low_err
                or "login required" in low_err
                or "http error 401" in low_err
                or "http error 403" in low_err
            ):
                return None, humanize_ytdlp_error(err_txt, url=url)

        gal_title = derive_gallery_folder_name(url)
        return (
            {
                "id": gal_title,
                "title": gal_title,
                "uploader": "Фото-галерея / Зображення (gallery-dl)",
                "duration": 0.0,
                "webpage_url": url,
                "_is_gallery": True,
            },
            "",
        )

    def _fetch_thumbnail_image_bytes(
        self,
        info: dict[str, Any],
        webpage_url: str = "",
        *,
        prefer_largest: bool = False,
        max_size: tuple[int, int] | None = None,
        timeout: float = 8.0,
        cancel_check: Callable[[], bool] | None = None,
    ) -> tuple[bytes | None, Any | None]:
        """Завантажує першу доступну обкладинку зі списку кандидатів (із браузерними заголовками та fallback)."""
        candidates = build_thumbnail_fetch_candidates(
            info, webpage_url=webpage_url, prefer_largest=prefer_largest
        )
        if not candidates:
            return None, None
        Image, _ = _get_pil()
        for cand_url, cand_headers in candidates:
            if cancel_check is not None and cancel_check():
                return None, None
            try:
                req = urllib.request.Request(cand_url, headers=cand_headers)
                with urllib.request.urlopen(req, timeout=timeout) as resp:
                    raw_bytes = resp.read()
                if not raw_bytes:
                    continue
                if cancel_check is not None and cancel_check():
                    return None, None
                if Image is not None:
                    im = Image.open(io.BytesIO(raw_bytes)).convert("RGB")
                    if max_size is not None:
                        im.thumbnail(max_size, Image.Resampling.LANCZOS)
                    return raw_bytes, im
                return raw_bytes, None
            except Exception:
                continue
        return None, None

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
                info_gal, gal_err = self._build_gallery_preview_info(
                    url, cookies_browser=cookies_browser, cookies_file=cookies_file
                )
                if req_id != self._inspect_req_id:
                    return
                if info_gal is None:
                    self._finish_inspect_error(req_id, gal_err or "Не вдалося отримати дані галереї.")
                    return
                _, pil_gal = self._fetch_thumbnail_image_bytes(
                    info_gal,
                    url,
                    prefer_largest=False,
                    max_size=(224, 128),
                    timeout=7.0,
                    cancel_check=lambda: req_id != self._inspect_req_id,
                )
                if req_id == self._inspect_req_id:
                    self._finish_inspect_success(req_id, url, info_gal, pil_gal, None, None, {}, False)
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
                cmd.extend(["--", url])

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
                        info_fb, gal_err = self._build_gallery_preview_info(
                            url, cookies_browser=cookies_browser, cookies_file=cookies_file
                        )
                        if req_id != self._inspect_req_id:
                            return
                        if info_fb is None:
                            self._finish_inspect_error(req_id, gal_err or humanize_ytdlp_error(err_text, url=url))
                            return
                        _, pil_fb = self._fetch_thumbnail_image_bytes(
                            info_fb,
                            url,
                            prefer_largest=False,
                            max_size=(224, 128),
                            timeout=7.0,
                            cancel_check=lambda: req_id != self._inspect_req_id,
                        )
                        if req_id == self._inspect_req_id:
                            self._finish_inspect_success(req_id, url, info_fb, pil_fb, None, None, {}, False)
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
            _, pil_thumb = self._fetch_thumbnail_image_bytes(
                info,
                url,
                prefer_largest=False,
                max_size=(224, 128),
                timeout=7.0,
                cancel_check=lambda: req_id != self._inspect_req_id,
            )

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
        is_live = False
        if is_gallery:
            dur_str = "Фото-пост / Галерея"
            size_str = format_gallery_count_label(info)
        else:
            is_live = bool(info.get("is_live")) or str(info.get("live_status") or "").lower() == "is_live"
            if duration_sec > 0:
                dur_str = format_duration(duration_sec)
            elif is_live:
                dur_str = "Прямий ефір / ∞"
            else:
                dur_str = "Тривалість невідома"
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
                "is_live": is_live,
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
            return {"size_str": format_gallery_count_label(info), "clip_size_str": ""}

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

        webpage_url = str(info.get("webpage_url") or self._last_inspected_url or "")
        candidates = build_thumbnail_fetch_candidates(info, webpage_url=webpage_url, prefer_largest=True)
        if not candidates:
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
        base_stem = safe_stem[:110] if safe_stem else "video"
        allow_overwrite = bool(self.config.get("overwrite", False))
        target_path = Path(output_dir) / f"{base_stem}_cover.jpg"
        if not allow_overwrite and target_path.exists():
            idx = 1
            while True:
                cand = Path(output_dir) / f"{base_stem}_cover_{idx}.jpg"
                if not cand.exists():
                    target_path = cand
                    break
                idx += 1

        def _worker() -> None:
            try:
                raw_bytes, pil_im = self._fetch_thumbnail_image_bytes(
                    info,
                    webpage_url,
                    prefer_largest=True,
                    max_size=None,
                    timeout=12.0,
                )
                if pil_im is not None:
                    pil_im.save(str(target_path), format="JPEG", quality=95)
                elif raw_bytes:
                    target_path.write_bytes(raw_bytes)
                else:
                    raise RuntimeError("Сервер відхилив запит на завантаження обкладинки.")
                has_existing_media = bool(self.last_downloaded_file and os.path.exists(self.last_downloaded_file))
                if not self.is_downloading and not has_existing_media:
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
            ] + build_js_runtime_args() + imp_args + cookies_args + ["--", url]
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
        ] + build_js_runtime_args() + imp_args + cookies_args + ["--", url]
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

        is_inspected_gallery = (
            isinstance(self.last_preview_info, dict)
            and self._last_inspected_url == clean_url
            and bool(self.last_preview_info.get("_is_gallery"))
        )
        if is_inspected_gallery or is_direct_gallery_url(clean_url):
            self._set_status("Попередній перегляд фрагмента недоступний для фото-постів.", "warning")
            return {"ok": False, "error": "gallery preview unsupported"}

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

        save_to_cache = bool(payload.get("save_to_cache", self.config.get("save_to_cache", False)))
        if save_to_cache:
            out_dir = str(get_media_cache_dir(create=True))
        else:
            out_dir = str(payload.get("output_dir") or self.config.get("output_dir") or get_default_downloads_dir()).strip()
        is_gallery_target = is_direct_gallery_url(url) or (
            isinstance(self.last_preview_info, dict)
            and self._last_inspected_url == url
            and bool(self.last_preview_info.get("_is_gallery"))
        )
        clip_enabled = False if is_gallery_target else bool(payload.get("clip_enabled", False))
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
            clip_enabled=clip_enabled,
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

    def _validate_task_clip_range(self, task: QueueItem) -> tuple[bool, str]:
        if not task.clip_enabled:
            return (True, "")
        known_dur: float | None = None
        if self._last_inspected_url and self._last_inspected_url == task.url and self.preview_duration > 0:
            known_dur = float(self.preview_duration)
        return validate_clip_range(task.clip_start, task.clip_end, duration_sec=known_dur)

    def add_to_queue(self, payload: dict[str, Any]) -> dict[str, Any]:
        raw_url = str(payload.get("url") or "").strip()
        if not raw_url:
            self._set_status("Вставте посилання або файл, щоб додати в чергу.", "warning")
            return {"ok": False}
        if normalize_local_media_path(raw_url) is None and not raw_url.lower().startswith(("http://", "https://")):
            err_msg = "Вкажіть коректне http/https посилання або локальний медіафайл."
            self._set_status(err_msg, "warning")
            return {"ok": False, "error": err_msg}
        item = self.make_task_from_payload(payload)
        if item.clip_enabled:
            ok_clip, clip_err = self._validate_task_clip_range(item)
            if not ok_clip:
                self._set_status(clip_err, "warning")
                return {"ok": False, "error": clip_err}
        self.download_queue.append(item)
        self._emit_queue()
        self._set_status(f"Додано в чергу ({len(self.download_queue)}).", "text")
        return {"ok": True, "count": len(self.download_queue), "item": item.to_ui_dict()}

    def remove_queue_item(self, item_id: int) -> dict[str, Any]:
        for idx, it in enumerate(self.download_queue):
            if it.item_id == int(item_id):
                if self.is_downloading and it.status.startswith(QUEUE_RUNNING):
                    self._set_status("Неможливо видалити активний елемент черги.", "warning")
                    return {"ok": False}
                self.download_queue.pop(idx)
                break
        self._emit_queue()
        return {"ok": True}

    def clear_queue(self) -> dict[str, Any]:
        self.download_queue = [
            it for it in self.download_queue if (self.is_downloading and it.status.startswith(QUEUE_RUNNING))
        ]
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
        if not run_queue_only and raw_url and local_direct is None and not raw_url.lower().startswith(("http://", "https://")):
            err_msg = "Вкажіть коректне http/https посилання або локальний медіафайл."
            self._set_status(err_msg, "warning")
            return {"ok": False, "error": err_msg}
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
                ok_clip, clip_err = self._validate_task_clip_range(direct_task)
                if not ok_clip:
                    self._set_status(clip_err, "warning")
                    return {"ok": False, "error": clip_err}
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

        # is_downloading скидає лише _finish_download, коли воркер справді завершився
        return {"ok": True}

    def _build_ytdlp_command(
        self,
        ytdlp_exe: Path,
        task: QueueItem,
        use_impersonate_chrome: bool,
        embed_thumbnail: bool = True,
        section_hw_encoder: str | None = None,
    ) -> list[str]:
        return build_ytdlp_download_command(
            ytdlp_exe,
            task,
            use_impersonate_chrome=use_impersonate_chrome,
            ffmpeg_path=self.ffmpeg_path,
            embed_thumbnail=embed_thumbnail,
            section_hw_encoder=section_hw_encoder,
        )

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
        def _unpack_exec_res(raw: tuple[Any, ...]) -> tuple[bool, str, bool, str, str]:
            if len(raw) >= 5:
                return bool(raw[0]), str(raw[1]), bool(raw[2]), str(raw[3] or ""), str(raw[4] or "")
            return bool(raw[0]), str(raw[1]), bool(raw[2]), "", ""

        last_success = False
        last_msg = "Завантаження завершено успішно!"
        last_already_exists = False
        last_warning = ""
        last_err_badge = ""
        last_err_msg = ""
        succeeded_count = 0
        failed_count = 0
        already_exists_count = 0
        max_workers = max(1, min(3, int(max_workers)))

        try:
            if direct_task is not None and not (self.cancel_requested or self.cancel_event.is_set()):
                ok_d, msg_d, ex_d, warn_d, badge_d = _unpack_exec_res(
                    self._execute_single_task(
                        ytdlp_exe, direct_task, is_queued=False, auto_copy_enabled=auto_copy_enabled
                    )
                )
                last_success, last_msg, last_already_exists = ok_d, msg_d, ex_d
                if warn_d:
                    last_warning = warn_d
                if ok_d:
                    succeeded_count += 1
                    if ex_d:
                        already_exists_count += 1
                else:
                    failed_count += 1
                    last_err_msg = msg_d
                    if badge_d:
                        last_err_badge = badge_d

            while not (self.cancel_requested or self.cancel_event.is_set()):
                waiting = [it for it in self.download_queue if it.status == QUEUE_WAITING]
                if not waiting:
                    break

                def _run_q(q_item: QueueItem) -> tuple[bool, str, bool, str, str, bool]:
                    if self.cancel_requested or self.cancel_event.is_set() or q_item not in self.download_queue:
                        return False, "Скасовано.", False, "", "", True
                    q_item.status = QUEUE_RUNNING
                    self._emit_queue()
                    ok_i, msg_i, ex_i, warn_i, badge_i = _unpack_exec_res(
                        self._execute_single_task(ytdlp_exe, q_item, True, auto_copy_enabled)
                    )
                    return ok_i, msg_i, ex_i, warn_i, badge_i, False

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
                            ok, msg, already_ex, warn_i, badge_i, skipped = fut.result()
                        except Exception as exc:
                            ok, msg, already_ex, warn_i, badge_i, skipped = (
                                False, str(exc), False, "", type(exc).__name__, False
                            )
                        if skipped:
                            continue
                        if self.cancel_requested or self.cancel_event.is_set():
                            item.status = QUEUE_WAITING
                            self._emit_queue()
                            break
                        item.status = QUEUE_DONE if ok else QUEUE_ERROR
                        self._emit_queue()
                        last_success, last_msg, last_already_exists = ok, msg, already_ex
                        if warn_i:
                            last_warning = warn_i
                        if ok:
                            succeeded_count += 1
                            if already_ex:
                                already_exists_count += 1
                        else:
                            failed_count += 1
                            last_err_msg = msg
                            if badge_i:
                                last_err_badge = badge_i
                finally:
                    executor.shutdown(wait=True, cancel_futures=True)

            if not (self.cancel_requested or self.cancel_event.is_set()):
                if failed_count > 0 and succeeded_count > 0:
                    last_success = False
                    last_already_exists = False
                    suffix = f" Остання помилка: {last_err_msg}" if last_err_msg else ""
                    last_msg = f"Черга завершена частково: успішно {succeeded_count}, помилок {failed_count}.{suffix}"
                    if not last_err_badge:
                        last_err_badge = f"Помилок: {failed_count}"
                elif failed_count > 0:
                    last_success = False
                    last_already_exists = False
                    last_msg = last_err_msg or last_msg
                elif succeeded_count > 1:
                    last_success = True
                    last_already_exists = already_exists_count == succeeded_count
                    if not last_already_exists:
                        last_msg = f"Чергу завершено успішно ({succeeded_count} завдань)!"
        except Exception as exc:
            self._debug_log("DOWNLOAD_EXC", f"Неочікуваний збій воркера: {traceback.format_exc()}")
            last_success = False
            last_msg = f"Внутрішня помилка завантаження: {exc}"
            last_already_exists = False
            last_warning = ""
            last_err_badge = type(exc).__name__
        finally:
            self._finish_download(
                last_success,
                last_msg,
                last_already_exists,
                last_warning,
                last_err_badge,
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
        # Reset any lingering QUEUE_RUNNING items after all workers have exited
        reset_any = False
        for it in self.download_queue:
            if it.status.startswith(QUEUE_RUNNING):
                it.status = QUEUE_WAITING
                reset_any = True
        if reset_any:
            self._emit_queue()
        # Спочатку прибирання, потім дозвіл на новий запуск
        self._cleanup_session_junk(preserve_active_preview=True)
        self.is_downloading = False
        self._emit_busy()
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
                self._handle_post_download_cache(final_str, auto_copy_enabled)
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
            self._handle_post_download_cache(final_file, auto_copy_enabled)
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
                raw_err = "\n".join(err_tail)
                if is_chrome_cookie_lock_error(raw_err):
                    return False, CHROME_COOKIE_LOCK_HINT, False
                low_err = raw_err.lower()
                if (
                    "blocked by network security" in low_err
                    or "authentication" in low_err
                    or "login required" in low_err
                ):
                    return False, humanize_ytdlp_error(raw_err, url=task.url), False
                return False, f"Не вдалося завантажити зображення ({format_log_tail(err_tail, 2) or f'код {rc}'}).", False

            if len(moved) == 1:
                primary = str(moved[0])
                self._enable_post_download(primary)
                self._handle_post_download_cache(primary, auto_copy_enabled)
                self.add_to_history(moved[0].stem, task.url, "🖼 Зображення", primary)
                self._log(f"✓ Збережено зображення: {moved[0].name}")
                return True, f"Зображення збережено: {moved[0].name}", False

            assert created_sub is not None
            gallery_dir = str(created_sub)
            self._enable_post_download(gallery_dir)
            self._handle_post_download_cache(gallery_dir, auto_copy_enabled, allow_auto_copy=False)
            self.add_to_history(f"{created_sub.name} ({len(moved)} фото)", task.url, f"🖼 Галерея ({len(moved)})", gallery_dir)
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
    ) -> tuple[bool, str, bool, str, str]:
        if self.cancel_requested or self.cancel_event.is_set():
            return False, "Скасовано.", False, "", ""

        local_src = normalize_local_media_path(task.url)
        if local_src is not None:
            ok_l, msg_l, ex_l = self._execute_local_media_task(local_src, task, is_queued, auto_copy_enabled)
            return ok_l, msg_l, ex_l, "", ""
        if is_suno_url(task.url):
            ok_s, msg_s, ex_s = self._execute_suno_task(task, is_queued, auto_copy_enabled)
            return ok_s, msg_s, ex_s, "", ""
        if is_direct_gallery_url(task.url):
            ok_g, msg_g, ex_g = self._execute_gallery_task(task, is_queued, auto_copy_enabled)
            return ok_g, msg_g, ex_g, "", ""

        os.makedirs(task.output_dir, exist_ok=True)
        self._session_output_dirs.add(task.output_dir)
        task_warning = ""
        task_err_badge = ""

        try:
            pre_existing = set(os.listdir(task.output_dir))
        except OSError:
            pre_existing = set()
        start_time = time.time()
        audio_only = is_audio_mode(task.mode)
        task_stems: set[str] = set()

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

        is_exact_video_clip = (
            bool(task.clip_enabled)
            and bool(task.clip_start)
            and bool(task.clip_end)
            and not audio_only
            and not task.fast_cut
            and task.clip_output_mode == CLIP_OUT_MP4
        )
        section_hw_enc: str | None = None
        if is_exact_video_clip and task.gpu_accel:
            detected_enc = self._get_active_video_encoder(True)
            if detected_enc in HW_ENCODER_ORDER:
                section_hw_enc = detected_enc
                self._log(f"[FFmpeg] Точна обрізка: {section_hw_enc}")
            else:
                self._log("[FFmpeg] Точна обрізка: libx264 (CPU)")
        elif is_exact_video_clip:
            self._log("[FFmpeg] Точна обрізка: libx264 (CPU)")

        def _run_attempt(embed_thumb: bool = True, hw_enc: str | None = None) -> dict[str, Any]:
            cmd = self._build_ytdlp_command(
                ytdlp_exe,
                task,
                use_impersonate,
                embed_thumbnail=embed_thumb,
                section_hw_encoder=hw_enc,
            )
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
                            add_media_stem(task_stems, tgt)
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
                            add_media_stem(task_stems, fin)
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
                        add_media_stem(task_stems, dest)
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

        att = _run_attempt(embed_thumb=True, hw_enc=section_hw_enc)
        if att["launch_error"]:
            return False, str(att["launch_error"]), False, task_warning, task_err_badge
        if self.cancel_requested or self.cancel_event.is_set():
            time.sleep(0.25)
            self._cleanup_temp_files(task.output_dir, pre_existing, start_time, task_stems)
            return False, "Скасовано. Тимчасові файли видалено.", False, task_warning, task_err_badge

        rc = int(att["return_code"])
        already_dl = bool(att["already_downloaded"])
        cookie_locked = bool(att["chrome_cookie_locked"])
        det_file = att["detected_filepath"]
        det_title = str(att["detected_title"] or task.title)
        recent_out: deque[str] = att["recent_output"]
        err_combined = "\n".join(recent_out)

        # Fallback to CPU (libx264) if GPU hardware encoder fails during exact section cutting
        if (
            rc != 0
            and section_hw_enc is not None
            and not cookie_locked
            and not is_preprocessing_conversion_error(err_combined)
            and is_gpu_section_encode_error(err_combined, section_hw_enc)
        ):
            self._log(
                f"⚠ [FFmpeg] Помилка апаратного кодера {section_hw_enc} при точній обрізці — повтор на CPU (libx264)..."
            )
            self._cleanup_temp_files(task.output_dir, pre_existing, start_time, task_stems)
            section_hw_enc = None
            att_cpu = _run_attempt(embed_thumb=True, hw_enc=None)
            if att_cpu["launch_error"]:
                return False, str(att_cpu["launch_error"]), False, task_warning, task_err_badge
            if self.cancel_requested or self.cancel_event.is_set():
                time.sleep(0.25)
                self._cleanup_temp_files(task.output_dir, pre_existing, start_time, task_stems)
                return False, "Скасовано. Тимчасові файли видалено.", False, task_warning, task_err_badge
            rc = int(att_cpu["return_code"])
            already_dl = bool(att_cpu["already_downloaded"])
            cookie_locked = bool(att_cpu["chrome_cookie_locked"])
            det_file = att_cpu["detected_filepath"]
            det_title = str(att_cpu["detected_title"] or task.title)
            recent_out = att_cpu["recent_output"]
            err_combined = "\n".join(recent_out)

        # Обробка Preprocessing: Conversion failed! (v9.1)
        if rc != 0 and is_preprocessing_conversion_error(err_combined):
            assembled = self._resolve_fresh_assembled_file(task.output_dir, pre_existing, det_file, start_time, task_stems)
            if assembled:
                self._log(f"⚠ Помилка обкладинки, але файл успішно зібрано: {Path(assembled).name}")
                task_warning = f"Preprocessing (код {rc})"
                det_file = assembled
                rc = 0
            else:
                self._log("↻ Preprocessing: Conversion failed! Повтор без обкладинки...")
                self._cleanup_temp_files(task.output_dir, pre_existing, start_time, task_stems)
                att2 = _run_attempt(embed_thumb=False, hw_enc=section_hw_enc)
                if att2["launch_error"]:
                    return False, str(att2["launch_error"]), False, task_warning, task_err_badge
                if self.cancel_requested or self.cancel_event.is_set():
                    self._cleanup_temp_files(task.output_dir, pre_existing, start_time, task_stems)
                    return False, "Скасовано.", False, task_warning, task_err_badge
                rc = int(att2["return_code"])
                already_dl = bool(att2["already_downloaded"])
                cookie_locked = bool(att2["chrome_cookie_locked"])
                det_file = att2["detected_filepath"]
                det_title = str(att2["detected_title"] or task.title)
                recent_out = att2["recent_output"]
                err_combined = "\n".join(recent_out)
                if rc == 0:
                    task_warning = "обкладинку пропущено"
                elif is_preprocessing_conversion_error(err_combined):
                    assembled2 = self._resolve_fresh_assembled_file(task.output_dir, pre_existing, det_file, start_time, task_stems)
                    if assembled2:
                        task_warning = f"Preprocessing (код {rc})"
                        det_file = assembled2
                        rc = 0

        if rc == 0:
            self._cleanup_temp_files(task.output_dir, pre_existing, start_time, task_stems)
            final_file = (
                det_file if (already_dl and det_file and os.path.isfile(det_file))
                else self._resolve_final_file(task.output_dir, pre_existing, det_file, start_time, task_stems)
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
                self._handle_post_download_cache(final_file, auto_copy_enabled, already_dl=already_dl)
            if not already_dl:
                self.add_to_history(det_title or task.url, task.url, format_task_badge(task), final_file)
            if already_dl and not task.allow_overwrite:
                return True, "Файл уже існує в папці (увімкніть «Перезаписувати існуючі», щоб завантажити знову)", True, task_warning, ""
            return True, "Завантаження завершено успішно!", False, task_warning, ""

        self._cleanup_temp_files(task.output_dir, pre_existing, start_time, task_stems)
        err_combined = "\n".join(recent_out)
        task_err_badge = summarize_ytdlp_error_badge(err_combined, return_code=rc, chrome_cookie_locked=cookie_locked)
        if cookie_locked:
            return False, CHROME_COOKIE_LOCK_HINT, False, task_warning, task_err_badge
        if should_fallback_to_gallery_dl(err_combined, task.url):
            self._log("🖼 yt-dlp не знайшов відеопотоку — перехід на gallery-dl.exe...")
            ok_g, msg_g, ex_g = self._execute_gallery_task(task, is_queued, auto_copy_enabled)
            return ok_g, msg_g, ex_g, "", ""
        return (
            False,
            humanize_ytdlp_error(err_combined, url=task.url) if recent_out else f"yt-dlp завершився з кодом {rc}",
            False,
            task_warning,
            task_err_badge,
        )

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
        ensure_mp4_faststart_file(
            mp4_file,
            ffmpeg_exe,
            mute_audio=mute_audio,
            is_clip=is_clip,
            register_proc=self._register_proc,
            unregister_proc=self._unregister_proc,
        )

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
        self, output_dir: str, pre_existing: set[str], detected_filepath: str | None, start_time: float,
        allowed_stems: set[str] | tuple[str, ...] = (),
    ) -> str | None:
        return resolve_final_file(output_dir, pre_existing, detected_filepath, start_time, allowed_stems)

    def _resolve_fresh_assembled_file(
        self, output_dir: str, pre_existing: set[str], detected_filepath: str | None, start_time: float,
        allowed_stems: set[str] | tuple[str, ...] = (),
    ) -> str | None:
        cand = self._resolve_final_file(output_dir, pre_existing, detected_filepath, start_time, allowed_stems)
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
            subprocess.Popen(["explorer", "/select,", norm])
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
        if target and os.path.isdir(target):
            self._set_status("Для галереї відкрийте папку («Показати файл»).", "warning")
            return {"ok": False}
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
        if target and os.path.isdir(target):
            self._set_status("Для галереї відкрийте папку («Показати файл»).", "warning")
            return {"ok": False}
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

        local_gallery_exe = get_gallery_dl_exe_path()
        has_local_gallery = local_gallery_exe.is_file()

        self.is_updating = True
        self._emit_busy()
        self._emit_progress(0.0, indeterminate=True, stats="update", force=True)
        self._set_status("Оновлення yt-dlp.exe (nightly)...", "text")
        self._log("─" * 56)
        self._log("Виконується: yt-dlp.exe -U --update-to nightly")

        def _worker() -> None:
            proc: subprocess.Popen | None = None
            yt_code = -1
            yt_lines: list[str] = []
            gal_status = "skipped"
            gal_detail = ""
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
                        yt_lines.append(s)
                        self._log(s)
                yt_code = int(proc.wait() or 0)
            except Exception as exc:
                self._log(f"✕ Помилка оновлення yt-dlp.exe: {exc}")
            finally:
                if proc is not None:
                    self._unregister_proc(proc)
                    proc = None

            if has_local_gallery and not self._closing:
                self._log("─" * 36)
                self._set_status("Перевірка та оновлення gallery-dl.exe...", "text")
                gal_status, gal_detail = update_gallery_dl_binary(
                    local_gallery_exe,
                    log_cb=self._log,
                    register_proc=self._register_proc,
                    unregister_proc=self._unregister_proc,
                )

            self._impersonate_chrome_supported = None
            self.is_updating = False
            self._emit_busy()

            yt_low = "\n".join(yt_lines).lower()
            yt_up_to_date = yt_code == 0 and ("up to date" in yt_low or "up-to-date" in yt_low)
            yt_msg = (
                "yt-dlp.exe: вже актуальна версія"
                if yt_up_to_date
                else ("yt-dlp.exe: оновлено (nightly)" if yt_code == 0 else f"yt-dlp.exe: помилка (код {yt_code})")
            )
            if gal_status == "updated":
                gal_msg = f"gallery-dl.exe: оновлено ({gal_detail})"
            elif gal_status == "up_to_date":
                gal_msg = f"gallery-dl.exe: вже актуальна версія ({gal_detail})"
            elif gal_status == "error":
                gal_msg = f"gallery-dl.exe: помилка ({gal_detail})"
            else:
                gal_msg = ""

            summary = f"{yt_msg} · {gal_msg}" if gal_msg else yt_msg
            all_ok = (yt_code == 0) and (gal_status != "error")
            if all_ok:
                self._emit_progress(100.0, indeterminate=False, stats="Оновлено", force=True)
                self._set_status(summary, "success")
                self._log(f"✓ {summary}")
            elif yt_code == 0 or gal_status in ("updated", "up_to_date"):
                self._emit_progress(100.0, indeterminate=False, stats="Частково", force=True)
                self._set_status(summary, "warning")
                self._log(f"⚠ {summary}")
            else:
                self._emit_progress(0.0, indeterminate=False, stats="Помилка", force=True)
                self._set_status(summary, "danger")
                self._log(f"✕ {summary}")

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

    def start_install_update(
        self,
        on_ready_bat: Callable[[Path], None],
        *,
        webview_storage_dir: Path | None = None,
    ) -> dict[str, Any]:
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
                if not info.asset_sha256:
                    raise ValueError(
                        "GitHub не надав SHA-256 для архіву оновлення. Завантажте реліз вручну зі сторінки Releases."
                    )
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

                self._emit("update_progress", {"fraction": 0.93, "text": "Перевірка SHA-256 цілісності архіву...", "done": False, "error": "", "cancelled": False})
                if not verify_file_sha256(zip_path, info.asset_sha256):
                    zip_path.unlink(missing_ok=True)
                    raise ValueError("Помилка цілісності SHA-256: контрольна сума архіву оновлення не збігається з GitHub.")

                self._emit("update_progress", {"fraction": 0.95, "text": "Перевірка цілісності ZIP та розпакування...", "done": False, "error": "", "cancelled": False})
                app_dir = get_app_dir()
                payload_root = extract_and_prepare_update_stage(zip_path, stage_dir, app_dir)
                effective_wv_dir = webview_storage_dir or self._webview_storage_dir or get_webview_storage_dir()
                bat_script = build_apply_update_bat_script(
                    old_pid=os.getpid(),
                    stage_dir=stage_dir,
                    payload_root=payload_root,
                    target_app_dir=app_dir,
                    zip_path=zip_path,
                    relaunch=True,
                    kill_host=True,
                    webview_storage_dir=effective_wv_dir,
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
        self._cache_stop_event.set()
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
        # Trigger #4: shutdown cache cleanup (respecting current CF_HDROP clipboard)
        try:
            ttl_raw = self.config.get("cache_ttl_hours", CACHE_DEFAULT_TTL_HOURS)
            ttl_h = int(ttl_raw) if isinstance(ttl_raw, (int, float)) and not isinstance(ttl_raw, bool) else CACHE_DEFAULT_TTL_HOURS
            if ttl_h == 0:
                clear_media_cache(protected_paths=get_clipboard_hdrop_paths())
            else:
                max_mb_raw = self.config.get("cache_max_mb", CACHE_DEFAULT_MAX_MB)
                max_mb = int(max_mb_raw) if isinstance(max_mb_raw, (int, float)) and not isinstance(max_mb_raw, bool) else CACHE_DEFAULT_MAX_MB
                prune_media_cache(
                    ttl_hours=float(ttl_h),
                    max_bytes=max(50, max_mb) * 1024 * 1024,
                    max_files=CACHE_DEFAULT_MAX_FILES,
                    min_age_sec=CACHE_DEFAULT_MIN_AGE_SEC,
                    protected_paths=get_clipboard_hdrop_paths(),
                )
        except Exception:
            pass
