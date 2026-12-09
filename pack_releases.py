"""
Dual release archive packager for YoinkDL (YoinkDL_Portable.zip + YoinkDL_Update.zip).
"""

from __future__ import annotations

from pathlib import Path
import shutil
import sys
import zipfile

WORKSPACE = Path(__file__).resolve().parent
DIST_DIR = WORKSPACE / "dist" / "YoinkDL"
PORTABLE_ZIP = WORKSPACE / "YoinkDL_Portable.zip"
UPDATE_ZIP = WORKSPACE / "YoinkDL_Update.zip"

# Private / machine-specific files excluded from all release archives
EXCLUDED_RUNTIME_FILES: frozenset[str] = frozenset(
    {
        "config.json",
        "history.json",
        "debug.log",
        "yoinkdl_host.log",
        "yoinkdl_native_host.json",
        "cookies.txt",
    }
)

# Heavy standalone binaries excluded from lightweight YoinkDL_Update.zip
HEAVY_EXTERNAL_BINS: frozenset[str] = frozenset(
    {
        "ffmpeg.exe",
        "ffprobe.exe",
        "ffplay.exe",
        "deno.exe",
        "yt-dlp.exe",
        "gallery-dl.exe",
    }
)

FFMPEG_SHARED_DLL_PREFIXES: tuple[str, ...] = (
    "avcodec-",
    "avdevice-",
    "avfilter-",
    "avformat-",
    "avutil-",
    "swresample-",
    "swscale-",
    "postproc-",
)


def _is_ffmpeg_shared_dll(filename: str) -> bool:
    low = filename.lower()
    return low.endswith(".dll") and low.startswith(FFMPEG_SHARED_DLL_PREFIXES)

UPDATE_ALLOWED_TOP_ITEMS: frozenset[str] = frozenset(
    {
        "YoinkDL.exe",
        "yoinkdl_host.exe",
        "_internal",
        "ui",
        "browser_extension",
        "ЯК_ВСТАНОВИТИ_ПЛАГІН.txt",
    }
)


def _should_skip_common(rel_path: Path) -> bool:
    if "__pycache__" in rel_path.parts or "_webview_cache" in rel_path.parts or "EBWebView" in rel_path.parts:
        return True
    if rel_path.name in EXCLUDED_RUNTIME_FILES or rel_path.name.endswith(".log"):
        return True
    return False


def build_portable_zip(dist_dir: Path = DIST_DIR, out_zip: Path = PORTABLE_ZIP) -> tuple[int, float]:
    tmp_zip = out_zip.with_suffix(".zip.tmp")
    if tmp_zip.exists():
        tmp_zip.unlink()

    count = 0
    with zipfile.ZipFile(tmp_zip, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=6) as zf:
        for item in sorted(dist_dir.rglob("*")):
            if not item.is_file():
                continue
            rel = item.relative_to(dist_dir)
            if _should_skip_common(rel):
                continue
            zf.write(item, f"YoinkDL/{rel.as_posix()}")
            count += 1

    with zipfile.ZipFile(tmp_zip, "r") as zf:
        bad = zf.testzip()
        if bad is not None:
            raise RuntimeError(f"Corrupt entry in {out_zip.name}: {bad}")
        names = set(zf.namelist())
        if "YoinkDL/YoinkDL.exe" not in names:
            raise RuntimeError(f"Missing YoinkDL.exe in {out_zip.name}")
        if "YoinkDL/yoinkdl_host.exe" not in names:
            raise RuntimeError(f"Missing yoinkdl_host.exe in {out_zip.name}")
        if "YoinkDL/_internal/ui/index.html" not in names and "YoinkDL/ui/index.html" not in names:
            raise RuntimeError(f"Missing WebView UI assets (ui/index.html) in {out_zip.name}")

    if out_zip.exists():
        out_zip.unlink()
    tmp_zip.rename(out_zip)
    size_mb = out_zip.stat().st_size / (1024 * 1024)
    return count, size_mb


def build_update_zip(dist_dir: Path = DIST_DIR, out_zip: Path = UPDATE_ZIP) -> tuple[int, float]:
    tmp_zip = out_zip.with_suffix(".zip.tmp")
    if tmp_zip.exists():
        tmp_zip.unlink()

    count = 0
    with zipfile.ZipFile(tmp_zip, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=6) as zf:
        for item in sorted(dist_dir.rglob("*")):
            if not item.is_file():
                continue
            rel = item.relative_to(dist_dir)
            if _should_skip_common(rel):
                continue
            if rel.name.lower() in {b.lower() for b in HEAVY_EXTERNAL_BINS} or _is_ffmpeg_shared_dll(rel.name):
                continue
            top_part = rel.parts[0]
            if top_part not in UPDATE_ALLOWED_TOP_ITEMS:
                continue
            zf.write(item, f"YoinkDL/{rel.as_posix()}")
            count += 1

    with zipfile.ZipFile(tmp_zip, "r") as zf:
        bad = zf.testzip()
        if bad is not None:
            raise RuntimeError(f"Corrupt entry in {out_zip.name}: {bad}")
        names = set(zf.namelist())
        if "YoinkDL/YoinkDL.exe" not in names:
            raise RuntimeError(f"Missing YoinkDL.exe in {out_zip.name}")
        if "YoinkDL/yoinkdl_host.exe" not in names:
            raise RuntimeError(f"Missing yoinkdl_host.exe in {out_zip.name}")
        if "YoinkDL/_internal/ui/index.html" not in names and "YoinkDL/ui/index.html" not in names:
            raise RuntimeError(f"Missing WebView UI assets (ui/index.html) in {out_zip.name}")

    if out_zip.exists():
        out_zip.unlink()
    tmp_zip.rename(out_zip)
    size_mb = out_zip.stat().st_size / (1024 * 1024)
    return count, size_mb


def sync_dist_static_assets(workspace: Path = WORKSPACE, dist_dir: Path = DIST_DIR) -> None:
    src_ext = workspace / "browser_extension"
    dst_ext = dist_dir / "browser_extension"
    if src_ext.is_dir():
        if dst_ext.exists():
            shutil.rmtree(dst_ext)
        shutil.copytree(src_ext, dst_ext)
    guide_name = "ЯК_ВСТАНОВИТИ_ПЛАГІН.txt"
    src_guide = workspace / guide_name
    if src_guide.is_file():
        shutil.copy2(src_guide, dist_dir / guide_name)


def main() -> int:
    sys.stdout.reconfigure(line_buffering=True)
    if not (DIST_DIR / "YoinkDL.exe").is_file():
        print(f"ERROR: {DIST_DIR / 'YoinkDL.exe'} not found. Build YoinkDL.spec first.", file=sys.stderr)
        return 1
    if not (DIST_DIR / "yoinkdl_host.exe").is_file():
        print(f"ERROR: {DIST_DIR / 'yoinkdl_host.exe'} not found. Build YoinkDL.spec first.", file=sys.stderr)
        return 1

    sync_dist_static_assets()

    print("Packing YoinkDL_Update.zip (lightweight update archive)...")
    upd_files, upd_mb = build_update_zip()
    print(f"  -> YoinkDL_Update.zip ready ({upd_files} files, {upd_mb:.1f} MB)")

    print("Packing YoinkDL_Portable.zip (full standalone archive)...")
    port_files, port_mb = build_portable_zip()
    print(f"  -> YoinkDL_Portable.zip ready ({port_files} files, {port_mb:.1f} MB)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
