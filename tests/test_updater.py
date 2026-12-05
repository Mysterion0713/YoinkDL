from __future__ import annotations

import hashlib
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import yoinkdl_shared as shared
import yoinkdl_updater as updater


class TestUpdaterLogic(unittest.TestCase):
    def test_sha256_extract_and_verify(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            f = Path(td) / "YoinkDL_Update.zip"
            payload = b"PK\x03\x04yoinkdl-v11-test-payload"
            f.write_bytes(payload)
            good = hashlib.sha256(payload).hexdigest()
            bad = ("0" if good[0] != "0" else "1") + good[1:]

            self.assertEqual(updater.extract_sha256_digest(f"sha256:{good.upper()}"), good)
            self.assertEqual(updater.extract_sha256_digest("invalid"), "")
            self.assertTrue(updater.verify_file_sha256(f, f"sha256:{good}"))
            self.assertFalse(updater.verify_file_sha256(f, f"sha256:{bad}"))
            self.assertFalse(updater.verify_file_sha256(f, ""))

            parsed = updater.parse_github_release_payload(
                {
                    "tag_name": "v11.1",
                    "name": "YoinkDL v11.1",
                    "body": "Release notes",
                    "html_url": "https://github.com/Mysterion0713/YoinkDL/releases/tag/v11.1",
                    "assets": [
                        {
                            "name": "YoinkDL_Update.zip",
                            "browser_download_url": "https://github.com/Mysterion0713/YoinkDL/releases/download/v11.1/YoinkDL_Update.zip",
                            "size": len(payload),
                            "digest": f"sha256:{good}",
                        }
                    ],
                },
                current_version="11.0",
            )
            self.assertIsNotNone(parsed)
            assert parsed is not None
            self.assertEqual(parsed.asset_sha256, good)
            self.assertTrue(parsed.is_newer)

    def test_bat_script_special_chars_and_ffmpeg_dll_protection(self) -> None:
        protected_files = list(sorted(shared.UPDATE_PRESERVE_FILES)) + [
            "avcodec-62.dll",
            "avformat-62.dll",
            "avutil-60.dll",
            "swresample-6.dll",
            "swscale-9.dll",
        ]
        with tempfile.TemporaryDirectory() as td:
            special_root = Path(td) / "Yoink_100%_!Test!"
            app_dir = special_root / "app"
            stage_dir = special_root / "stage"
            payload_root = stage_dir / "YoinkDL"
            zip_path = special_root / "upd_100%.zip"
            bat_path = special_root / "apply_update.bat"

            (app_dir / "_internal/customtkinter").mkdir(parents=True)
            (app_dir / "_internal/old_tkinter_junk.txt").write_text("junk", encoding="utf-8")
            (app_dir / "browser_extension").mkdir(parents=True)
            (app_dir / "browser_extension/obsolete.js").write_text("// old", encoding="utf-8")
            (app_dir / "YoinkDL.exe").write_bytes(b"OLD_EXE")

            orig_bytes: dict[str, bytes] = {}
            for idx, fname in enumerate(protected_files):
                data = f"PROTECTED-{idx}-{fname}".encode("utf-8")
                (app_dir / fname).write_bytes(data)
                orig_bytes[fname] = data

            (payload_root / "_internal/ui").mkdir(parents=True)
            (payload_root / "_internal/ui/index.html").write_text("<h1>11.0</h1>", encoding="utf-8")
            (payload_root / "browser_extension").mkdir(parents=True)
            (payload_root / "browser_extension/manifest.json").write_text('{"version":"11.0.0"}', encoding="utf-8")
            (payload_root / "YoinkDL.exe").write_bytes(b"NEW_EXE_11_0")
            zip_path.write_bytes(b"PK\x05\x06" + b"\x00" * 18)

            script = updater.build_apply_update_bat_script(
                old_pid=0,
                stage_dir=stage_dir,
                payload_root=payload_root,
                target_app_dir=app_dir,
                zip_path=zip_path,
                relaunch=False,
                kill_host=False,
            )
            self.assertIn("DisableDelayedExpansion", script)
            self.assertIn("100%%", script)
            for pat in ("av*.dll", "sw*.dll", "postproc*.dll"):
                self.assertIn(pat, script)

            if sys.platform == "win32":
                bat_path.write_bytes(script.encode("utf-8"))
                subprocess.run(["cmd.exe", "/c", str(bat_path)], check=False, timeout=20, capture_output=True)

                self.assertFalse((app_dir / "_internal/old_tkinter_junk.txt").exists())
                self.assertFalse((app_dir / "browser_extension/obsolete.js").exists())
                self.assertEqual((app_dir / "YoinkDL.exe").read_bytes(), b"NEW_EXE_11_0")
                self.assertTrue((app_dir / "_internal/ui/index.html").is_file())
                for fname, expected in orig_bytes.items():
                    self.assertEqual((app_dir / fname).read_bytes(), expected, f"Altered: {fname}")

    def test_updater_clears_webview_cache_and_preserves_preferences(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            app_dir = root / "app"
            stage_dir = root / "stage"
            payload_root = stage_dir / "YoinkDL"
            wv_dir = root / "WebView2"
            bat_path = root / "apply_update.bat"

            app_dir.mkdir(parents=True)
            (app_dir / "YoinkDL.exe").write_bytes(b"OLD")
            (payload_root / "_internal/ui").mkdir(parents=True)
            (payload_root / "_internal/ui/index.html").write_text("<h1>11.2</h1>", encoding="utf-8")
            (payload_root / "YoinkDL.exe").write_bytes(b"NEW")

            default_prof = wv_dir / "EBWebView" / "Default"
            (default_prof / "Cache" / "Cache_Data").mkdir(parents=True)
            (default_prof / "Cache" / "Cache_Data" / "f_000001").write_bytes(b"stale_html")
            (default_prof / "Code Cache").mkdir(parents=True)
            (default_prof / "Code Cache" / "old.js").write_bytes(b"stale_js")
            (default_prof / "Service Worker").mkdir(parents=True)
            (default_prof / "Preferences").write_text('{"keep":true}', encoding="utf-8")
            (wv_dir / ".ui_fingerprint").write_text("old_fp", encoding="utf-8")

            script = updater.build_apply_update_bat_script(
                old_pid=0,
                stage_dir=stage_dir,
                payload_root=payload_root,
                target_app_dir=app_dir,
                relaunch=False,
                kill_host=False,
                webview_storage_dir=wv_dir,
            )
            self.assertIn("WEBVIEW_DIR=", script)

            if sys.platform == "win32":
                bat_path.write_bytes(script.encode("utf-8"))
                subprocess.run(["cmd.exe", "/c", str(bat_path)], check=False, timeout=20, capture_output=True)
                self.assertFalse((default_prof / "Cache").exists())
                self.assertFalse((default_prof / "Code Cache").exists())
                self.assertFalse((default_prof / "Service Worker").exists())
                self.assertFalse((wv_dir / ".ui_fingerprint").exists())
                self.assertTrue((default_prof / "Preferences").is_file())

    def test_startup_webview_cache_invalidation_and_bottle_nocache(self) -> None:
        import bottle
        import yoinkdl

        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            ui_dir = root / "ui"
            ui_dir.mkdir()
            (ui_dir / "index.html").write_text("<h1>v1</h1>", encoding="utf-8")
            (ui_dir / "app.js").write_text("console.log(1);", encoding="utf-8")

            wv_dir = root / "WebView2"
            default_prof = wv_dir / "EBWebView" / "Default"
            (default_prof / "Cache" / "Cache_Data").mkdir(parents=True)
            (default_prof / "Cache" / "Cache_Data" / "f_000009").write_bytes(b"old")
            (default_prof / "Code Cache").mkdir(parents=True)
            (default_prof / "Preferences").write_text("{}", encoding="utf-8")

            # First run: stale cache cleared and fingerprint saved
            self.assertTrue(yoinkdl.ensure_fresh_webview_cache(wv_dir, ui_dir, "11.2"))
            self.assertFalse((default_prof / "Cache").exists())
            self.assertFalse((default_prof / "Code Cache").exists())
            self.assertTrue((default_prof / "Preferences").is_file())

            # Second run without changes: no-op
            (default_prof / "Cache").mkdir(parents=True)
            self.assertFalse(yoinkdl.ensure_fresh_webview_cache(wv_dir, ui_dir, "11.2"))
            self.assertTrue((default_prof / "Cache").exists())

            # UI file changed (e.g. after update): cache cleared again
            (ui_dir / "index.html").write_text("<h1>v2</h1>", encoding="utf-8")
            self.assertTrue(yoinkdl.ensure_fresh_webview_cache(wv_dir, ui_dir, "11.2"))
            self.assertFalse((default_prof / "Cache").exists())

            # Bottle static_file sends Cache-Control: no-store
            yoinkdl._install_bottle_no_cache()
            resp = bottle.static_file("index.html", root=str(ui_dir))
            try:
                self.assertIn("no-store", str(resp.headers.get("Cache-Control", "")))
                self.assertEqual(resp.headers.get("Pragma"), "no-cache")
            finally:
                if hasattr(resp, "body") and hasattr(resp.body, "close"):
                    resp.body.close()


if __name__ == "__main__":
    unittest.main()
