"""
YoinkDL Media — yt-dlp command builder (4K res-first sorting), FFmpeg/GPU/<=10MB encoding,
local media file inspection & overwrite safeguards, storyboards, and preview stream helpers.
Zero GUI imports (Pillow is imported lazily only for thumbnail/storyboard image ops).
"""

from __future__ import annotations

import base64
import io
import json
import os
import re
import subprocess
import sys
import tempfile
import urllib.request
from pathlib import Path
from typing import Any, Callable

from yoinkdl_shared import (
    APP_NAME,
    APP_VERSION,
    AUDIO_Q_M4A,
    AUDIO_Q_MP3_192,
    AUDIO_Q_MP3_320,
    AUDIO_QUALITY_OPTIONS,
    CHROME_COOKIE_LOCK_HINT,
    CLIP_OUT_MP4,
    CREATE_NO_WINDOW,
    LOCAL_AUDIO_EXTS,
    LOCAL_MEDIA_EXTS,
    LOCAL_VIDEO_EXTS,
    MAX_CONTENT_WIDTH,
    MODE_AUDIO_M4A,
    MODE_AUDIO_MP3,
    MODE_VIDEO,
    QUALITY_BEST,
    QUALITY_HEIGHT_MAP,
    SPEED_MAP,
    TEMPLATE_MAP,
    YTDLP_VIDEO_SORT_SPEC,
    QueueItem,
    build_cookies_args,
    build_js_runtime_args,
    clean_title_string,
    format_archive_size,
    format_clip_filename_tag,
    format_duration,
    is_audio_mode,
    make_utf8_env,
    mask_sensitive_log_text,
    parse_timecode_to_seconds,
    sanitize_clean_filename,
)

# Lazy cache for Pillow (without PIL.ImageTk — 0 Tkinter dependencies!)
_PIL_IMAGE_CACHE: Any = None
_PIL_PROBED: bool = False

HW_ENCODER_ORDER: tuple[str, ...] = ("h264_nvenc", "h264_amf", "h264_qsv")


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


def compute_centered_side_padding(
    logical_width: int,
    max_content_width: int = MAX_CONTENT_WIDTH,
    min_pad: int = 24,
) -> int:
    """Обчислює симетричний горизонтальний відступ для центрування робочої колонки на широких екранах."""
    if logical_width <= max_content_width + min_pad * 2:
        return min_pad
    return max(min_pad, (logical_width - max_content_width) // 2)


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
    if (
        "sign in" in low
        or "age-restricted" in low
        or "confirm your age" in low
        or "login required" in low
        or "account authentication is required" in low
        or "authentication is required" in low
    ):
        return "Медіа вимагає входу в акаунт або підтвердження віку (оберіть Cookies у «Додатково ▾»)."
    if "blocked by network security" in low:
        return "Сайт заблокував запит без авторизації — оберіть Cookies браузера або файл cookies.txt у «Додатково ▾»."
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


def build_section_gpu_downloader_args(hw_encoder: str | None) -> list[str]:
    """Build yt-dlp --downloader-args for GPU-accelerated exact section cuts (--force-keyframes-at-cuts)."""
    enc = (hw_encoder or "").strip()
    if enc == "h264_nvenc":
        ff_args = "-c:v h264_nvenc -preset p4 -cq 20 -pix_fmt yuv420p"
    elif enc == "h264_amf":
        ff_args = "-c:v h264_amf -quality balanced -rc cqp -qp_i 20 -qp_p 20 -pix_fmt yuv420p"
    elif enc == "h264_qsv":
        ff_args = "-c:v h264_qsv -preset fast -global_quality 20 -pix_fmt nv12"
    else:
        return []
    return ["--downloader-args", f"ffmpeg_o:{ff_args}"]


def is_gpu_section_encode_error(output_text: str, hw_encoder: str | None = None) -> bool:
    """Detect FFmpeg/hardware-encoder failure during yt-dlp GPU section cutting so we can retry on CPU."""
    low = (output_text or "").lower()
    if not low:
        return False
    enc_low = (hw_encoder or "").strip().lower()
    markers = (
        "ffmpeg exited with code",
        "conversion failed",
        "error initializing output stream",
        "could not open encoder",
        "codec not currently supported",
        "no capable devices found",
        "nvenc",
        "h264_amf",
        "h264_qsv",
    )
    if enc_low and enc_low in low:
        return True
    return any(m in low for m in markers)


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


def build_ytdlp_download_command(
    ytdlp_exe: Path,
    task: QueueItem,
    *,
    use_impersonate_chrome: bool,
    ffmpeg_path: str | None = None,
    embed_thumbnail: bool = True,
    section_hw_encoder: str | None = None,
) -> list[str]:
    """Build yt-dlp download command with 4K-safe res-first sorting and optional clip/audio options."""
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
    if ffmpeg_path:
        cmd.extend(["--ffmpeg-location", str(Path(ffmpeg_path).parent)])
    rate_val = SPEED_MAP.get(task.speed_limit)
    if rate_val:
        cmd.extend(["--limit-rate", rate_val])
    if task.clip_enabled and task.clip_start and task.clip_end:
        cmd.extend(["--no-embed-chapters", "--download-sections", f"*{task.clip_start}-{task.clip_end}"])
        use_fast = task.fast_cut and task.clip_output_mode == CLIP_OUT_MP4 and not audio_only
        if not use_fast:
            cmd.append("--force-keyframes-at-cuts")
            if (
                not audio_only
                and task.clip_output_mode == CLIP_OUT_MP4
                and task.gpu_accel
                and section_hw_encoder in HW_ENCODER_ORDER
            ):
                cmd.extend(build_section_gpu_downloader_args(section_hw_encoder))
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
        cmd.extend(["-f", fmt, "-S", YTDLP_VIDEO_SORT_SPEC, "--merge-output-format", "mp4", "--postprocessor-args", pp_arg])

    cmd.extend(["--", task.url])
    return cmd

