"""
YoinkDL Updater — GitHub Releases API check, SHA-256 asset verification,
safe hidden Windows .bat self-updater (with /MIR for _internal & browser_extension
and preservation of all 9 user/binary files + FFmpeg shared DLLs), and gallery-dl updater.
Zero GUI imports.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import os
import shutil
import subprocess
import urllib.error
import urllib.request
import zipfile
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable

from yoinkdl_shared import (
    APP_NAME,
    APP_VERSION,
    CREATE_NO_WINDOW,
    FFMPEG_SHARED_DLL_PATTERNS,
    GITHUB_LATEST_API_URL,
    GITHUB_RELEASES_URL,
    UPDATE_PRESERVE_FILES,
    check_download_sha256,
    is_newer_version,
    make_utf8_env,
    parse_version_tuple,
    resolve_gallery_dl_download_url,
    safe_atomic_replace,
)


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
    """Compare SHA-256 of file_path via hmac.compare_digest. Without a valid expected hash returns False."""
    expected = extract_sha256_digest(expected_sha256)
    if not expected:
        return False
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
    webview_storage_dir: Path | None = None,
) -> str:
    """Генерує від'єднаний Windows .bat скрипт безпечного самооновлення (UTF-8 без BOM)."""
    excl_list = " ".join(sorted(UPDATE_PRESERVE_FILES | set(FFMPEG_SHARED_DLL_PATTERNS) | {"debug.log", "cookies.txt"}))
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
    opts = "/IS /IT /IM /R:3 /W:1 /NFL /NDL /NJH /NJS /NP >nul"
    # 1) Резервна копія всього, що буде замінено. Без неї встановлення не починається.
    lines.extend(
        [
            'set "BACKUP_DIR=%STAGE_DIR%_backup"',
            'set "UPDATE_LOG=%APP_DIR%\\update_error.log"',
            'set "BACKUP_FAILED="',
            'if exist "%BACKUP_DIR%" rmdir /S /Q "%BACKUP_DIR%" >nul 2>&1',
            'mkdir "%BACKUP_DIR%" >nul 2>&1',
            "ver >nul",
            'for %%F in ("%PAYLOAD_ROOT%\\*") do (',
            "    ver >nul",
            '    if exist "%APP_DIR%\\%%~nxF" copy /Y "%APP_DIR%\\%%~nxF" "%BACKUP_DIR%\\" >nul',
            '    if errorlevel 1 set "BACKUP_FAILED=1"',
            ")",
            'for /D %%D in ("%PAYLOAD_ROOT%\\*") do (',
            "    ver >nul",
            f'    if exist "%APP_DIR%\\%%~nxD" robocopy "%APP_DIR%\\%%~nxD" "%BACKUP_DIR%\\%%~nxD" /E {opts}',
            '    if errorlevel 8 set "BACKUP_FAILED=1"',
            ")",
            "if defined BACKUP_FAILED goto :backup_failed",
        ]
    )
    # 2) Копіювання з перевіркою коду robocopy (8 і вище — помилка)
    lines.extend(
        [
            f'robocopy "%PAYLOAD_ROOT%" "%APP_DIR%" /E /IS /IT /IM /R:8 /W:1 /NFL /NDL /NJH /NJS /NP /XD "_internal" "browser_extension" /XF {excl_list} >nul',
            "if errorlevel 8 goto :rollback",
        ]
    )
    for sub_dir, label in (("_internal", "skip_internal"), ("browser_extension", "skip_extension")):
        lines.extend(
            [
                f'if not exist "%PAYLOAD_ROOT%\\{sub_dir}" goto :{label}',
                f'robocopy "%PAYLOAD_ROOT%\\{sub_dir}" "%APP_DIR%\\{sub_dir}" /MIR {opts}',
                "if errorlevel 8 goto :rollback",
                f":{label}",
            ]
        )
    lines.extend(
        [
            'if exist "%ZIP_FILE%" del /F /Q "%ZIP_FILE%" >nul 2>&1',
            'rmdir /S /Q "%BACKUP_DIR%" >nul 2>&1',
        ]
    )
    if webview_storage_dir is not None:
        wv_s = _escape_bat_percent(str(webview_storage_dir.resolve()))
        lines.extend(
            [
                f'set "WEBVIEW_DIR={wv_s}"',
                'if exist "%WEBVIEW_DIR%\\.ui_fingerprint" del /F /Q "%WEBVIEW_DIR%\\.ui_fingerprint" >nul 2>&1',
                'if exist "%WEBVIEW_DIR%\\EBWebView\\Default\\Cache" rmdir /S /Q "%WEBVIEW_DIR%\\EBWebView\\Default\\Cache" >nul 2>&1',
                'if exist "%WEBVIEW_DIR%\\EBWebView\\Default\\Code Cache" rmdir /S /Q "%WEBVIEW_DIR%\\EBWebView\\Default\\Code Cache" >nul 2>&1',
                'if exist "%WEBVIEW_DIR%\\EBWebView\\Default\\Service Worker" rmdir /S /Q "%WEBVIEW_DIR%\\EBWebView\\Default\\Service Worker" >nul 2>&1',
            ]
        )
    lines.extend(
        [
            "goto :finish",
            "",
            ":backup_failed",
            '>>"%UPDATE_LOG%" echo [%DATE% %TIME%] Не вдалося створити резервну копію. Оновлення не встановлено. Архів: "%ZIP_FILE%"',
            'rmdir /S /Q "%BACKUP_DIR%" >nul 2>&1',
            "goto :finish",
            "",
            ":rollback",
            '>>"%UPDATE_LOG%" echo [%DATE% %TIME%] Помилка robocopy під час оновлення, відновлення попередньої версії. Архів: "%ZIP_FILE%"',
            'set "RESTORE_FAILED="',
            f'robocopy "%BACKUP_DIR%" "%APP_DIR%" /E /XD "_internal" "browser_extension" {opts}',
            'if errorlevel 8 set "RESTORE_FAILED=1"',
        ]
    )
    for sub_dir, label in (("_internal", "restored_internal"), ("browser_extension", "restored_extension")):
        lines.extend(
            [
                f'if not exist "%BACKUP_DIR%\\{sub_dir}" goto :{label}',
                f'robocopy "%BACKUP_DIR%\\{sub_dir}" "%APP_DIR%\\{sub_dir}" /MIR {opts}',
                'if errorlevel 8 set "RESTORE_FAILED=1"',
                f":{label}",
            ]
        )
    lines.extend(
        [
            'if defined RESTORE_FAILED >>"%UPDATE_LOG%" echo [%DATE% %TIME%] Відновлення неповне. Резервна копія: "%BACKUP_DIR%"',
            'if not defined RESTORE_FAILED rmdir /S /Q "%BACKUP_DIR%" >nul 2>&1',
            "",
            ":finish",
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
            '(goto) 2>nul & del /F /Q "%~f0"',
            "",
        ]
    )
    return "\r\n".join(lines)


def get_gallery_dl_version(gallery_exe: Path) -> str:
    """Return installed gallery-dl.exe version string (or empty string on failure)."""
    try:
        res = subprocess.run(
            [str(gallery_exe), "--version"],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=8,
            env=make_utf8_env(),
            creationflags=CREATE_NO_WINDOW,
        )
        if res.returncode == 0:
            lines = (res.stdout or "").strip().splitlines()
            return lines[0].strip() if lines else ""
    except Exception:
        pass
    return ""


def fetch_latest_gallery_dl_release(timeout: float = 10.0) -> tuple[str, str]:
    """Query mikf/gallery-dl latest GitHub Release; return (tag_version, download_url)."""
    req = urllib.request.Request(
        "https://api.github.com/repos/mikf/gallery-dl/releases/latest",
        headers={
            "User-Agent": f"{APP_NAME}/{APP_VERSION}",
            "Accept": "application/vnd.github+json",
        },
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        data = json.loads(resp.read().decode("utf-8", errors="replace"))
    tag = str(data.get("tag_name") or "").strip().lstrip("vV")
    dl_url = ""
    for asset in data.get("assets") or []:
        if not isinstance(asset, dict):
            continue
        name = str(asset.get("name") or "").lower()
        url = str(asset.get("browser_download_url") or "")
        if name == "gallery-dl.exe" and url:
            dl_url = url
            break
    if not dl_url:
        for asset in data.get("assets") or []:
            if not isinstance(asset, dict):
                continue
            name = str(asset.get("name") or "").lower()
            url = str(asset.get("browser_download_url") or "")
            if name.endswith(".exe") and "gallery-dl" in name and url:
                dl_url = url
                break
    return tag, dl_url


def update_gallery_dl_binary(
    gallery_exe: Path,
    *,
    log_cb: Callable[[str], None] | None = None,
    register_proc: Callable[[subprocess.Popen], None] | None = None,
    unregister_proc: Callable[[subprocess.Popen], None] | None = None,
) -> tuple[str, str]:
    """
    Update local gallery-dl.exe via native `-U`, with atomic GitHub Releases fallback.
    Returns (status, detail) where status in {'updated', 'up_to_date', 'error'}.
    """
    def _emit_log(msg: str) -> None:
        if log_cb is not None and msg:
            log_cb(msg)

    before_ver = get_gallery_dl_version(gallery_exe)
    _emit_log("Виконується: gallery-dl.exe -U")

    proc: subprocess.Popen | None = None
    out_lines: list[str] = []
    native_code = -1
    try:
        proc = subprocess.Popen(
            [str(gallery_exe), "-U"],
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            encoding="utf-8",
            errors="replace",
            bufsize=1,
            env=make_utf8_env(),
            creationflags=CREATE_NO_WINDOW,
        )
        if register_proc is not None:
            register_proc(proc)
        assert proc.stdout is not None
        for ln in proc.stdout:
            s = ln.strip()
            if s:
                out_lines.append(s)
                _emit_log(s)
        native_code = int(proc.wait() or 0)
    except Exception as exc:
        _emit_log(f"⚠ gallery-dl.exe -U не виконався ({exc}), перевірка через GitHub API...")
    finally:
        if proc is not None and unregister_proc is not None:
            unregister_proc(proc)

    joined_low = "\n".join(out_lines).lower()
    if native_code == 0:
        after_ver = get_gallery_dl_version(gallery_exe) or before_ver
        if "up to date" in joined_low or "up-to-date" in joined_low or (before_ver and after_ver == before_ver and "updated" not in joined_low):
            return ("up_to_date", after_ver or "актуальна версія")
        return ("updated", after_ver or "оновлено")

    _emit_log("Перевірка останнього релізу mikf/gallery-dl на GitHub...")
    part_path = gallery_exe.with_name(f"gallery-dl.update.{os.getpid()}.part")
    try:
        latest_ver, dl_url = fetch_latest_gallery_dl_release(timeout=10.0)
        if latest_ver and before_ver:
            cur_base = before_ver.split("-")[0].strip()
            if parse_version_tuple(latest_ver) <= parse_version_tuple(cur_base):
                return ("up_to_date", before_ver)
        if not dl_url:
            dl_url = resolve_gallery_dl_download_url(timeout=10.0)

        req = urllib.request.Request(dl_url, headers={"User-Agent": f"{APP_NAME}/{APP_VERSION}"})
        with urllib.request.urlopen(req, timeout=25) as resp:
            with part_path.open("wb") as out_f:
                while True:
                    chunk = resp.read(65536)
                    if not chunk:
                        break
                    out_f.write(chunk)

        if not part_path.is_file() or part_path.stat().st_size < 512_000:
            raise RuntimeError("Завантажений gallery-dl.exe пошкоджений або неповний.")
        with part_path.open("rb") as chk_f:
            if chk_f.read(2) != b"MZ":
                raise RuntimeError("Некоректний PE-заголовок gallery-dl.exe.")

        check_download_sha256(part_path, dl_url, _emit_log)
        safe_atomic_replace(part_path, gallery_exe)
        after_ver = get_gallery_dl_version(gallery_exe) or latest_ver
        return ("updated", after_ver or "оновлено")
    except Exception as exc:
        part_path.unlink(missing_ok=True)
        return ("error", str(exc))

