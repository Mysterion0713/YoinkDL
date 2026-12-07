from __future__ import annotations

import ctypes
import os
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

import yoinkdl
import yoinkdl_core as core
import yoinkdl_host as host
import yoinkdl_media as media
import yoinkdl_shared as shared


REPO_ROOT = Path(__file__).resolve().parent.parent


def _make_isolated_engine(tmp_dir: str, cfg_overrides: dict | None = None) -> core.YoinkEngine:
    cfg = shared.get_default_config()
    cfg["output_dir"] = tmp_dir
    if cfg_overrides:
        cfg.update(cfg_overrides)

    with mock.patch.object(core.YoinkEngine, "load_config", lambda self: self.config.update(cfg)), \
         mock.patch.object(core.YoinkEngine, "load_history", lambda self: None), \
         mock.patch.object(core.YoinkEngine, "_start_cache_maintenance_loop", lambda self: None), \
         mock.patch.object(core.YoinkEngine, "_debug_log", lambda self, *a, **kw: None):
        eng = core.YoinkEngine()
    eng._debug_log = lambda *a, **kw: None  # type: ignore[method-assign]
    return eng


class TestV114QaFixes(unittest.TestCase):
    # ------------------------------------------------------------------
    # Bug 1: Multi-photo gallery in Cache Mode
    # ------------------------------------------------------------------
    def test_bug1_gallery_cache_preserves_all_photos_and_moves_folder(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_p = Path(tmp)
            fake_cache = tmp_p / "YoinkDL_cache"
            fake_cache.mkdir()
            stage = tmp_p / "stage"
            stage.mkdir()
            downloads = tmp_p / "Downloads"
            downloads.mkdir()

            for idx in range(1, 4):
                (stage / f"photo_{idx}.jpg").write_bytes(b"JPGDATA" * 120)

            with mock.patch.object(shared, "get_media_cache_dir", return_value=fake_cache), \
                 mock.patch.object(core, "get_media_cache_dir", return_value=fake_cache):
                moved, created_sub = shared.organize_downloaded_gallery_files(
                    stage, fake_cache, "TikTok_999"
                )
                assert created_sub is not None
                self.assertEqual(len(moved), 3)

                # Make photos look old so TTL prune would delete unprotected entries
                old_ts = time.time() - 99999
                for fp in created_sub.iterdir():
                    os.utime(fp, (old_ts, old_ts))

                # Protected directory must protect itself and all 3 nested photos
                prune_protected = shared.prune_media_cache(
                    ttl_hours=1.0,
                    max_files=1,
                    max_bytes=10,
                    min_age_sec=0.0,
                    protected_paths={str(created_sub)},
                )
                self.assertEqual(prune_protected["removed"], 0)
                self.assertEqual(len(list(created_sub.iterdir())), 3)

                # Moving gallery directory to Downloads moves all 3 photos intact
                eng = _make_isolated_engine(str(downloads), {"save_to_cache": True})
                eng.last_downloaded_file = str(created_sub)
                with mock.patch.object(core, "update_history_filepath", return_value=[]):
                    res = eng.save_cached_file_to_folder(str(created_sub))
                self.assertTrue(res["ok"])
                dst_folder = Path(res["filepath"])
                self.assertTrue(dst_folder.is_dir())
                self.assertEqual(
                    sorted(p.name for p in dst_folder.iterdir()),
                    ["photo_1.jpg", "photo_2.jpg", "photo_3.jpg"],
                )
                self.assertFalse(created_sub.exists())

    def test_bug1_host_gallery_in_cache_does_not_hdrop_directory(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_p = Path(tmp)
            fake_cache = tmp_p / "YoinkDL_cache"
            gal_sub = fake_cache / "TikTok_Gal"
            gal_sub.mkdir(parents=True)
            (gal_sub / "a.jpg").write_bytes(b"AAA")
            (gal_sub / "b.jpg").write_bytes(b"BBB")

            mgr = host.StandaloneDownloadManager()
            events: list[dict] = []
            with mock.patch.object(host, "send_nm_message", side_effect=events.append), \
                 mock.patch.object(host, "debug_log"), \
                 mock.patch.object(host, "load_config_file", return_value={"cache_auto_copy": True, "output_dir": str(tmp_p)}), \
                 mock.patch.object(host, "get_media_cache_dir", return_value=fake_cache), \
                 mock.patch.object(host, "append_history_entry") as mock_hist, \
                 mock.patch.object(host, "call_running_gui_ipc"), \
                 mock.patch.object(host, "prune_media_cache", return_value={"removed": 0, "freed_bytes": 0}), \
                 mock.patch.object(mgr, "_run_ytdlp_download", return_value=(True, "OK", str(gal_sub), "Gal (2 фото)", False)), \
                 mock.patch.object(host, "copy_file_to_clipboard_cf_hdrop") as mock_clip:
                mgr._download_worker("job-gal", "https://www.tiktok.com/@u/photo/123", "video", to_cache=True)

            self.assertEqual(mock_clip.call_count, 0)
            self.assertEqual(mock_hist.call_count, 1)
            result_msgs = [e for e in events if e.get("type") == "result"]
            self.assertEqual(len(result_msgs), 1)
            self.assertTrue(result_msgs[0]["ok"])
            self.assertEqual(result_msgs[0]["filepath"], str(gal_sub))
            self.assertFalse(result_msgs[0]["copied_to_clipboard"])

    # ------------------------------------------------------------------
    # Bug 2: CLI Option Injection ("--" separator + URL scheme validation)
    # ------------------------------------------------------------------
    def test_bug2_cli_option_separator_and_url_validation(self) -> None:
        task = shared.QueueItem(
            item_id=1,
            url="--version",
            mode=shared.MODE_VIDEO,
            quality=shared.QUALITY_1080,
            audio_quality=shared.AUDIO_Q_MP3_320,
            output_dir=tempfile.gettempdir(),
        )
        yt_cmd = media.build_ytdlp_download_command(Path("yt-dlp.exe"), task, use_impersonate_chrome=False)
        self.assertEqual(yt_cmd[-2:], ["--", "--version"])

        gdl_cmd = shared.build_gallery_dl_command(Path("gallery-dl.exe"), "--version", Path(tempfile.gettempdir()))
        self.assertEqual(gdl_cmd[-2:], ["--", "--version"])

        with tempfile.TemporaryDirectory() as tmp:
            eng = _make_isolated_engine(tmp)
            self.assertFalse(eng.inspect_source("--version")["ok"])
            self.assertFalse(eng.add_to_queue({"url": "--version"})["ok"])
            self.assertFalse(eng.start_download({"url": "--version"})["ok"])

        ytdlp_bin = REPO_ROOT / "dist" / "YoinkDL" / "yt-dlp.exe"
        if ytdlp_bin.is_file():
            proc = subprocess.run(
                [str(ytdlp_bin), "--ignore-config", "--dump-single-json", "--no-playlist", "--", "--version"],
                capture_output=True,
                text=True,
                timeout=15,
            )
            self.assertNotEqual(proc.returncode, 0)

    # ------------------------------------------------------------------
    # Bug 3: cmd.exe /d /s /c ""..."" on '&' path + custom WebView2 storage dir
    # ------------------------------------------------------------------
    @unittest.skipUnless(sys.platform == "win32", "Windows-only cmd.exe test")
    def test_bug3_cmd_bat_launch_with_ampersand_and_custom_webview_dir(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tricky_dir = Path(tmp) / "Іван & Co (x86)!"
            tricky_dir.mkdir(parents=True)
            marker = tricky_dir / "ran.txt"
            bat = tricky_dir / "apply_update.bat"
            bat.write_text(f'@echo off\r\necho OK > "{marker}"\r\n', encoding="utf-8")

            res = subprocess.run(f'cmd.exe /d /s /c ""{bat}""', capture_output=True, text=True, timeout=15)
            self.assertEqual(res.returncode, 0)
            self.assertTrue(marker.is_file())

            # Verify launch_update_bat_and_exit passes the safe /d /s /c ""..."" string
            shell = object.__new__(yoinkdl.YoinkWebViewShell)
            shell._force_quit = False
            shell._window = None
            shell._perform_shutdown = lambda **kw: None  # type: ignore[assignment]
            shell._schedule_hard_exit = lambda delay_sec=0.25: None  # type: ignore[assignment]
            captured: list[tuple] = []
            with mock.patch.object(yoinkdl.subprocess, "Popen", side_effect=lambda *a, **kw: captured.append((a, kw))):
                shell.launch_update_bat_and_exit(bat)
            self.assertEqual(len(captured), 1)
            cmd_arg, kw_arg = captured[0]
            self.assertEqual(cmd_arg[0], f'cmd.exe /d /s /c ""{bat}""')
            expected_flags = subprocess.CREATE_NO_WINDOW | subprocess.CREATE_NEW_PROCESS_GROUP
            self.assertEqual(kw_arg.get("creationflags"), expected_flags)

            # Verify YoinkEngine stores custom WebView2 storage dir
            eng = _make_isolated_engine(tmp)
            custom_wv = tricky_dir / "WebView2_cache"
            eng.set_webview_storage_dir(custom_wv)
            self.assertEqual(eng._webview_storage_dir, custom_wv)

    # ------------------------------------------------------------------
    # Bug 4: 64-bit Win32 ctypes argtypes/restype & GlobalFree/DestroyIcon
    # ------------------------------------------------------------------
    @unittest.skipUnless(sys.platform == "win32", "Windows-only ctypes test")
    def test_bug4_win32_64bit_ctypes_no_overflow(self) -> None:
        from ctypes import wintypes

        high_hwnd = 0x1_0000_0100
        self.assertIsInstance(yoinkdl._is_hwnd_maximized(high_hwnd), bool)
        self.assertEqual(ctypes.windll.user32.IsZoomed.argtypes, [wintypes.HWND])
        self.assertTrue(shared.is_pid_running(os.getpid()))
        self.assertIsInstance(shared.is_pid_running(os.getppid()), bool)
        self.assertEqual(ctypes.windll.kernel32.OpenProcess.restype, wintypes.HANDLE)

    # ------------------------------------------------------------------
    # Bug 5: Explicit to_cache=False from extension when GUI save_to_cache=True
    # ------------------------------------------------------------------
    def test_bug5_ipc_and_cli_to_cache_false_overrides_gui_cache_mode(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_p = Path(tmp)
            user_dl = str(tmp_p / "UserDownloads")
            fake_cache = tmp_p / "FakeCache"
            fake_cache.mkdir()

            with mock.patch.object(core, "get_media_cache_dir", return_value=fake_cache), \
                 mock.patch.object(yoinkdl, "get_media_cache_dir", return_value=fake_cache):
                eng = _make_isolated_engine(user_dl, {"save_to_cache": True})
                shell = object.__new__(yoinkdl.YoinkWebViewShell)
                shell.engine = eng

                # to_cache=False must route to user_dl, not fake_cache
                shell._handle_ipc_add_to_queue("https://www.youtube.com/watch?v=dQw4w9WgXcQ", "video", to_cache=False)
                self.assertEqual(eng.download_queue[0].output_dir, user_dl)

                # to_cache=True must route to fake_cache
                shell._handle_ipc_add_to_queue("https://www.youtube.com/watch?v=9bZkp7q19f0", "video", to_cache=True)
                self.assertEqual(eng.download_queue[1].output_dir, str(fake_cache))

    # ------------------------------------------------------------------
    # Bug 6: yoinkdl_host respects cache_auto_copy=False & auto_copy_clipboard=True
    # ------------------------------------------------------------------
    def test_bug6_host_respects_cache_auto_copy_and_auto_copy_clipboard(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_p = Path(tmp)
            fake_cache = tmp_p / "YoinkDL_cache"
            fake_cache.mkdir()
            cached_mp4 = fake_cache / "clip.mp4"
            cached_mp4.write_bytes(b"0000")
            folder_mp4 = tmp_p / "normal.mp4"
            folder_mp4.write_bytes(b"1111")

            mgr = host.StandaloneDownloadManager()
            events: list[dict] = []

            # Case A: in_cache=True, cache_auto_copy=False -> must NOT copy
            with mock.patch.object(host, "send_nm_message", side_effect=events.append), \
                 mock.patch.object(host, "debug_log"), \
                 mock.patch.object(host, "load_config_file", return_value={"cache_auto_copy": False, "output_dir": str(tmp_p)}), \
                 mock.patch.object(host, "get_media_cache_dir", return_value=fake_cache), \
                 mock.patch.object(host, "append_history_entry"), \
                 mock.patch.object(host, "call_running_gui_ipc"), \
                 mock.patch.object(host, "prune_media_cache", return_value={"removed": 0, "freed_bytes": 0}), \
                 mock.patch.object(mgr, "_run_ytdlp_download", return_value=(True, "OK", str(cached_mp4), "Clip", False)), \
                 mock.patch.object(host, "copy_file_to_clipboard_cf_hdrop", return_value=True) as mock_clip_a:
                mgr._download_worker("job-a", "https://example.com/a", "video", to_cache=True)
            self.assertEqual(mock_clip_a.call_count, 0)

            # Case B: in_cache=False, auto_copy_clipboard=True -> MUST copy
            with mock.patch.object(host, "send_nm_message", side_effect=events.append), \
                 mock.patch.object(host, "debug_log"), \
                 mock.patch.object(host, "load_config_file", return_value={"auto_copy_clipboard": True, "output_dir": str(tmp_p)}), \
                 mock.patch.object(host, "append_history_entry"), \
                 mock.patch.object(host, "call_running_gui_ipc"), \
                 mock.patch.object(mgr, "_run_ytdlp_download", return_value=(True, "OK", str(folder_mp4), "Normal", False)), \
                 mock.patch.object(host, "copy_file_to_clipboard_cf_hdrop", return_value=True) as mock_clip_b:
                mgr._download_worker("job-b", "https://example.com/b", "video", to_cache=False)
            self.assertEqual(mock_clip_b.call_count, 1)

    # ------------------------------------------------------------------
    # Bug 7: Queue partial-failure aggregation & stuck QUEUE_RUNNING recovery
    # ------------------------------------------------------------------
    def test_bug7_queue_partial_failure_not_masked_and_stuck_running_cleared(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            eng = _make_isolated_engine(tmp)
            t1 = eng.make_task_from_payload({"url": "https://example.com/fail"})
            t2 = eng.make_task_from_payload({"url": "https://example.com/ok"})
            eng.download_queue = [t1, t2]

            finish_calls: list[tuple] = []

            def fake_exec(ytdlp_exe, task, is_queued, auto_copy_enabled=False):
                if "fail" in task.url:
                    return False, "HTTP 403 Forbidden", False, "", "HTTP 403"
                time.sleep(0.05)
                return True, "Завантаження завершено успішно!", False, "", ""

            orig_finish = eng._finish_download

            def spy_finish(success, message, already_exists=False, warning_detail="", error_badge=""):
                finish_calls.append((success, message, error_badge))
                orig_finish(success, message, already_exists, warning_detail, error_badge)

            with mock.patch.object(eng, "_execute_single_task", side_effect=fake_exec), \
                 mock.patch.object(eng, "_finish_download", side_effect=spy_finish):
                eng.is_downloading = True
                eng._download_orchestrator_worker(Path("yt-dlp.exe"), direct_task=None, max_workers=2)

            self.assertEqual(eng.download_queue[0].status, shared.QUEUE_ERROR)
            self.assertEqual(eng.download_queue[1].status, shared.QUEUE_DONE)
            self.assertEqual(len(finish_calls), 1)
            self.assertFalse(finish_calls[0][0])
            self.assertIn("успішно 1", finish_calls[0][1])
            self.assertIn("помилок 1", finish_calls[0][1])
            self.assertEqual(finish_calls[0][2], "HTTP 403")

            # Stuck QUEUE_RUNNING is removable when not downloading, and reset by _finish_download
            stuck = eng.make_task_from_payload({"url": "https://example.com/stuck"})
            stuck.status = f"{shared.QUEUE_RUNNING} 42%"
            eng.download_queue = [stuck]
            eng.is_downloading = True
            self.assertFalse(eng.remove_queue_item(stuck.item_id)["ok"])

            eng._finish_download(False, "Скасовано")
            self.assertEqual(stuck.status, shared.QUEUE_WAITING)
            self.assertFalse(eng.is_downloading)

            stuck.status = f"{shared.QUEUE_RUNNING} 55%"
            self.assertTrue(eng.remove_queue_item(stuck.item_id)["ok"])
            self.assertEqual(eng.download_queue, [])

    # ------------------------------------------------------------------
    # Bug 8: save_cover does not overwrite when overwrite=False or hijack last_downloaded_file
    # ------------------------------------------------------------------
    def test_bug8_save_cover_respects_overwrite_and_preserves_last_media(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_p = Path(tmp)
            existing_cover = tmp_p / "MyVideo_cover.jpg"
            existing_cover.write_bytes(b"OLD_COVER")
            existing_media = tmp_p / "MyVideo.mp4"
            existing_media.write_bytes(b"MP4DATA")

            eng = _make_isolated_engine(tmp, {"overwrite": False})
            eng.last_preview_info = {
                "title": "MyVideo",
                "webpage_url": "https://example.com/v",
                "thumbnail": "https://example.com/thumb.jpg",
            }
            eng.last_downloaded_file = str(existing_media)

            done_ev = threading.Event()
            orig_log = eng._log

            def _spy_log(msg: str) -> None:
                orig_log(msg)
                if "Обкладинку збережено" in msg:
                    done_ev.set()

            eng._log = _spy_log  # type: ignore[method-assign]
            with mock.patch.object(eng, "_fetch_thumbnail_image_bytes", return_value=(b"NEW_COVER", None)):
                res = eng.save_cover()
                self.assertTrue(res["ok"])
                self.assertTrue(done_ev.wait(timeout=3.0))

            self.assertEqual(existing_cover.read_bytes(), b"OLD_COVER")
            dedup_cover = tmp_p / "MyVideo_cover_1.jpg"
            self.assertTrue(dedup_cover.is_file())
            self.assertEqual(dedup_cover.read_bytes(), b"NEW_COVER")
            # Must NOT replace last_downloaded_file pointing to existing MP4
            self.assertEqual(eng.last_downloaded_file, str(existing_media))

    # ------------------------------------------------------------------
    # Bug 9: Frontend parseTimecode rejects >= 60 sec/min like backend
    # ------------------------------------------------------------------
    def test_bug9_frontend_parse_timecode_matches_backend(self) -> None:
        app_js = (REPO_ROOT / "ui" / "app.js").read_text(encoding="utf-8")
        self.assertIn("sec < 60", app_js)
        self.assertIn("m < 60", app_js)

        deno_exe = REPO_ROOT / "dist" / "YoinkDL" / "deno.exe"
        if deno_exe.is_file():
            start = app_js.index("function parseTimecode(raw)")
            end = app_js.index("function isAudioMode()", start)
            fn_src = app_js[start:end]
            probe = fn_src + """
console.log(JSON.stringify({
  bad_sec: parseTimecode("0:75"),
  bad_min: parseTimecode("1:60:00"),
  ok_mmss: parseTimecode("01:15"),
  ok_hhmmss: parseTimecode("01:02:03.5")
}));
"""
            r = subprocess.run([str(deno_exe), "eval", probe], capture_output=True, text=True, timeout=10)
            self.assertEqual(r.returncode, 0, r.stderr)
            import json

            parsed = json.loads(r.stdout.strip())
            self.assertIsNone(parsed["bad_sec"])
            self.assertIsNone(parsed["bad_min"])
            self.assertEqual(parsed["ok_mmss"], 75)
            self.assertAlmostEqual(parsed["ok_hhmmss"], 3723.5)
            self.assertIsNone(shared.parse_timecode_to_seconds("0:75"))
            self.assertIsNone(shared.parse_timecode_to_seconds("1:60:00"))
            self.assertEqual(shared.parse_timecode_to_seconds("01:15"), 75.0)


if __name__ == "__main__":
    unittest.main()
