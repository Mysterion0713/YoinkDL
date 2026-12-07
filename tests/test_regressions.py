from __future__ import annotations

import hashlib
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import yoinkdl_core as core
import yoinkdl_host as host
import yoinkdl_shared as shared
import yoinkdl_updater as updater

USER_FILES = [
    "photo.webp", "movie.mkv.part", "color_palette.png", "brand-palette-v2.png",
    "report.temp.mp4", "scan.image", "My Video.webp.bak", "My Video.final.mp4",
]


def _touch(directory: Path, *names: str) -> None:
    for name in names:
        (directory / name).write_bytes(b"data")


def _engine(tmp: Path) -> core.YoinkEngine:
    engine = core.YoinkEngine(emit_cb=lambda *_a: None)
    engine.config["output_dir"] = str(tmp)
    return engine


class TempDirCase(unittest.TestCase):
    def setUp(self) -> None:
        self._td = tempfile.TemporaryDirectory()
        self.addCleanup(self._td.cleanup)
        self.tmp = Path(self._td.name)


class TestOwnedTempCleanup(TempDirCase):
    OWN = [
        "My Video.mp4.part", "My Video.f137.mp4", "My Video.f251-drc.webm.part",
        "My Video.f137.mp4.part-Frag3", "My Video.f137.mp4.ytdl", "My Video.temp.mp4",
        "My Video.webp", "My Video.palette.png",
    ]

    def test_ownership_by_stem_and_pid(self) -> None:
        for name in self.OWN:
            self.assertTrue(shared.is_owned_temp_file(name, {"My Video"}), name)
        for name in USER_FILES + ["My Video.mp4", "My Video 2.mp4.part", "Other.mp4.part"]:
            self.assertFalse(shared.is_owned_temp_file(name, {"My Video"}, pid=111), name)
        self.assertTrue(shared.is_owned_temp_file("a.111_22.temp.mp4", pid=111))
        self.assertTrue(shared.is_owned_temp_file(".suno_src_111_22_33.mp3", pid=111))
        self.assertFalse(shared.is_owned_temp_file("a.999_22.temp.mp4", pid=111))
        self.assertFalse(shared.is_owned_temp_file(".suno_src_999_22.mp3", pid=111))

    def test_engine_and_host_keep_user_and_parallel_files(self) -> None:
        for label in ("engine", "host"):
            with self.subTest(label):
                d = self.tmp / label
                d.mkdir()
                _touch(d, *self.OWN, *USER_FILES, "Other.f137.mp4.part")
                if label == "engine":
                    _engine(d)._cleanup_temp_files(str(d), set(), time.time() - 5, {"My Video"})
                else:
                    host.StandaloneDownloadManager()._cleanup_temp_in_dir(str(d), set(), time.time() - 5, {"My Video"})
                self.assertEqual(sorted(os.listdir(d)), sorted(USER_FILES + ["Other.f137.mp4.part"]))

    def test_pre_existing_thumbnail_is_kept(self) -> None:
        _touch(self.tmp, "My Video.webp")
        shared.cleanup_owned_temp_files(str(self.tmp), {"My Video.webp"}, time.time() - 5, {"My Video"})
        self.assertTrue((self.tmp / "My Video.webp").exists())

    def test_session_cleanup_keeps_gallery_webp(self) -> None:
        engine = _engine(self.tmp)
        engine._session_output_dirs.add(str(self.tmp))
        _touch(self.tmp, "picture.webp", "browser.mkv.part", f"x.{os.getpid()}_1.temp.mp4")
        engine._cleanup_session_junk()
        self.assertEqual(sorted(os.listdir(self.tmp)), ["browser.mkv.part", "picture.webp"])


class TestResolveFinalFile(TempDirCase):
    def test_fallback_never_returns_foreign_files(self) -> None:
        _touch(self.tmp, "invoice.pdf", "backup.zip", "someone_else.mp4", "Clip.pdf")
        for stems in (set(), {"Clip"}):
            self.assertIsNone(shared.resolve_final_file(str(self.tmp), set(), None, 0.0, stems))
        _touch(self.tmp, "Clip.mp4")
        self.assertEqual(
            shared.resolve_final_file(str(self.tmp), set(), None, 0.0, {"Clip"}), str(self.tmp / "Clip.mp4")
        )

    def test_format_suffix_is_resolved(self) -> None:
        _touch(self.tmp, "Song.mp3")
        found = shared.resolve_final_file(str(self.tmp), set(), str(self.tmp / "Song.f251.webm"), 0.0)
        self.assertEqual(found, str(self.tmp / "Song.mp3"))


class TestExtensionModes(TempDirCase):
    def test_mapping(self) -> None:
        self.assertEqual(shared.resolve_external_mode("mp3", shared.AUDIO_Q_M4A),
                         {"mode": shared.MODE_AUDIO, "audio_quality": shared.AUDIO_Q_MP3_320})
        self.assertEqual(shared.resolve_external_mode("mp3", shared.AUDIO_Q_MP3_192)["audio_quality"], shared.AUDIO_Q_MP3_192)
        self.assertEqual(shared.resolve_external_mode("m4a")["audio_quality"], shared.AUDIO_Q_M4A)
        self.assertEqual(shared.resolve_external_mode("audio"), {"mode": shared.MODE_AUDIO})
        self.assertEqual(shared.resolve_external_mode("video"), {"mode": shared.MODE_VIDEO})

    def test_shell_and_ui_use_all_formats(self) -> None:
        shell = (ROOT / "yoinkdl.py").read_text(encoding="utf-8")
        self.assertIn("resolve_external_mode(mode", shell)
        self.assertIn("self.engine.load_history()", shell)
        for key in ('"busy"', '"is_downloading"', '"hidden_in_tray"'):
            self.assertIn(key, shell)
        script = (ROOT / "ui" / "app.js").read_text(encoding="utf-8")
        self.assertIn('payload.mode === "mp3" || payload.mode === "m4a"', script)


class TestHistorySync(TempDirCase):
    def test_host_entries_survive_and_no_tmp_left(self) -> None:
        path = self.tmp / "history.json"
        with mock.patch.object(core, "get_history_path", return_value=path), \
                mock.patch.object(shared, "get_history_path", return_value=path):
            engine = _engine(self.tmp)
            engine.load_history()
            shared.append_history_entry("from host", "https://h", "MP4", "")
            engine.add_to_history("from app", "https://a", "MP4", "")
            urls = [e["url"] for e in json.loads(path.read_text(encoding="utf-8"))]
            self.assertEqual(urls, ["https://a", "https://h"])
            engine.clear_history()
            self.assertEqual(json.loads(path.read_text(encoding="utf-8")), [])
        self.assertEqual(os.listdir(self.tmp), ["history.json"])


class TestCancelRace(TempDirCase):
    def test_engine_stays_busy_until_worker_finishes(self) -> None:
        engine = _engine(self.tmp)
        engine.is_downloading = True
        engine.cancel_download()
        self.assertTrue(engine.is_downloading)
        engine._finish_download(False, "")
        self.assertFalse(engine.is_downloading)

    def test_host_waits_for_old_worker_before_clearing_flag(self) -> None:
        manager = host.StandaloneDownloadManager()
        seen: list[bool] = []

        def _old() -> None:
            manager.cancel_event.wait(5)
            time.sleep(2.4)  # довше за колишній таймаут join(2.0)
            seen.append(manager.cancel_event.is_set())

        manager.active_thread = threading.Thread(target=_old)
        manager.active_thread.start()
        with mock.patch.object(manager, "_download_worker"):
            manager.start_download_async("2", "https://example.com", "video").join(5)
        self.assertEqual(seen, [True])


class _FakeResponse(io.BytesIO):
    def __init__(self, body: bytes, length: int | None = None) -> None:
        super().__init__(body)
        self.headers = {"Content-Length": str(len(body) if length is None else length)}


class TestDownloadVerification(TempDirCase):
    def _download(self, body: bytes, sums: str | None, length: int | None = None) -> tuple[bool, Path]:
        target = self.tmp / "yt-dlp.exe"

        def _open(req, timeout=0):
            if req.full_url.endswith("SHA2-256SUMS"):
                if sums is None:
                    raise OSError("no sums")
                return _FakeResponse(sums.encode())
            return _FakeResponse(body, length)

        with mock.patch.object(core, "get_ytdlp_exe_path", return_value=target), \
                mock.patch("urllib.request.urlopen", _open):
            ok, _msg = _engine(self.tmp)._download_ytdlp_binary()
        return ok, target

    def test_checksum_and_truncation(self) -> None:
        body = b"MZ-binary"
        good = f"{hashlib.sha256(body).hexdigest()}  yt-dlp.exe\n"
        bad = f"{'0' * 64}  yt-dlp.exe\n"
        self.assertFalse(self._download(body, bad)[0])
        self.assertFalse(self._download(body, good, length=1000)[0])
        self.assertFalse((self.tmp / "yt-dlp.exe").exists())
        self.assertTrue(self._download(body, None)[0])
        self.assertTrue(self._download(body, good)[0])

    def test_missing_update_hash_is_not_accepted(self) -> None:
        _touch(self.tmp, "u.zip")
        self.assertFalse(updater.verify_file_sha256(self.tmp / "u.zip", ""))


class TestUpdaterScript(TempDirCase):
    def _script(self, relaunch: bool = False) -> tuple[str, Path, Path]:
        app, stage = self.tmp / "app", self.tmp / "stage"
        payload = stage / "YoinkDL"
        (app / "_internal").mkdir(parents=True)
        (payload / "_internal").mkdir(parents=True)
        (app / "YoinkDL.exe").write_bytes(b"OLD")
        (app / "_internal" / "lib.bin").write_bytes(b"OLD")
        (payload / "YoinkDL.exe").write_bytes(b"NEW")
        (payload / "_internal" / "lib.bin").write_bytes(b"NEW")
        zip_path = self.tmp / "update.zip"
        zip_path.write_bytes(b"zip")
        script = updater.build_apply_update_bat_script(
            old_pid=0, stage_dir=stage, payload_root=payload, target_app_dir=app,
            zip_path=zip_path, relaunch=relaunch, kill_host=False,
        )
        return script, app, zip_path

    def test_script_checks_errors_and_rolls_back(self) -> None:
        script = self._script()[0]
        lines = script.split("\r\n")
        for i, line in enumerate(lines):
            if line.startswith('robocopy "%PAYLOAD_ROOT%'):
                self.assertEqual(lines[i + 1], "if errorlevel 8 goto :rollback")
        for marker in (":rollback", ":backup_failed", "update_error.log", "BACKUP_DIR"):
            self.assertIn(marker, script)
        # архів видаляється тільки на успішному шляху
        self.assertEqual(script.count('del /F /Q "%ZIP_FILE%"'), 1)
        self.assertLess(script.index('del /F /Q "%ZIP_FILE%"'), script.index("\r\n:rollback"))

    @unittest.skipUnless(sys.platform == "win32", "потрібен cmd.exe і robocopy")
    def test_failed_copy_restores_old_version(self) -> None:
        script, app, zip_path = self._script()
        # Імітуємо збій robocopy вже після того, як нові файли частково скопійовано
        copy_ext = "if not exist \"%PAYLOAD_ROOT%\\browser_extension\""
        self.assertIn(copy_ext, script)
        script = script.replace(copy_ext, "cmd /c exit 8\r\nif errorlevel 8 goto :rollback\r\n" + copy_ext)
        bat = self.tmp / "apply.bat"
        bat.write_bytes(script.encode("utf-8"))
        subprocess.run(["cmd.exe", "/c", str(bat)], check=False, timeout=90, capture_output=True)
        self.assertEqual((app / "YoinkDL.exe").read_bytes(), b"OLD")
        self.assertEqual((app / "_internal" / "lib.bin").read_bytes(), b"OLD")
        self.assertTrue(zip_path.exists())
        self.assertTrue((app / "update_error.log").is_file())


class TestSmallFixes(TempDirCase):
    def test_sanitize_does_not_overwrite(self) -> None:
        source = self.tmp / "Name #shorts.mp4"
        source.write_bytes(b"new")
        cleaned = shared.clean_title_string(source.stem)
        self.assertNotEqual(cleaned, source.stem)
        _touch(self.tmp, f"{cleaned}.mp4", f"{cleaned}_1.mp4")
        result = shared.sanitize_clean_filename(str(source), allow_overwrite=False)
        self.assertEqual(Path(result).name, f"{cleaned}_2.mp4")
        self.assertEqual((self.tmp / f"{cleaned}.mp4").read_bytes(), b"data")

    def test_deque_imported_and_launcher_requires_312(self) -> None:
        self.assertTrue(hasattr(shared, "deque"))
        launcher = (ROOT / "YoinkDL.bat").read_text(encoding="utf-8")
        self.assertIn("(3, 12)", launcher)
        self.assertNotIn("3.10", launcher)

    @unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "потрібен FFmpeg")
    def test_faststart_keeps_cover(self) -> None:
        ffmpeg = shutil.which("ffmpeg")
        video, cover, out = self.tmp / "v.mp4", self.tmp / "c.jpg", self.tmp / "o.mp4"

        def _run(*args: str) -> None:
            subprocess.run([ffmpeg, "-y", "-loglevel", "error", *args], check=True, timeout=60)

        _run("-f", "lavfi", "-i", "testsrc=size=64x64:duration=1:rate=5", "-f", "lavfi", "-i", "sine=duration=1",
             "-shortest", str(video))
        _run("-f", "lavfi", "-i", "color=red:size=32x32", "-frames:v", "1", str(cover))
        _run("-i", str(video), "-i", str(cover), "-map", "0", "-map", "1", "-c", "copy",
             "-disposition:v:1", "attached_pic", str(out))
        # creationflags існує лише на Windows
        flags = shared.CREATE_NO_WINDOW if sys.platform == "win32" else 0
        for mute, expected in ((False, ["audio", "video", "video"]), (True, ["video", "video"])):
            with mock.patch.object(shared, "CREATE_NO_WINDOW", flags):
                self.assertTrue(shared.ensure_mp4_faststart_file(str(out), ffmpeg, mute_audio=mute))
            probe = subprocess.run(
                [shutil.which("ffprobe"), "-v", "error", "-show_entries", "stream=codec_type", "-of", "csv=p=0", str(out)],
                capture_output=True, text=True, check=True,
            )
            self.assertEqual(sorted(probe.stdout.split()), expected)

    def test_gallery_preview_estimate_and_clip_guards(self) -> None:
        engine = _engine(self.tmp)
        gal_url = "https://www.tiktok.com/@smith_350/photo/7709991312518417695"
        engine._last_inspected_url = gal_url
        engine.last_preview_info = {
            "_is_gallery": True,
            "_gallery_count": 14,
            "_gallery_truncated": False,
        }
        est = engine.estimate_size_for_ui("video", "best", False, "mp3_320", clip_enabled=True, clip_start="00:00:00", clip_end="00:00:10")
        self.assertEqual(est, {"size_str": "14 фото", "clip_size_str": ""})

        engine.last_preview_info["_gallery_truncated"] = True
        est_trunc = engine.estimate_size_for_ui("video", "best", False, "mp3_320")
        self.assertEqual(est_trunc["size_str"], "50+ фото")

        with mock.patch.object(core, "find_ffplay", return_value="ffplay.exe"):
            res = engine.toggle_preview(gal_url, "00:00:00", "00:00:10", False, False)
        self.assertFalse(res.get("ok"))
        self.assertEqual(res.get("error"), "gallery preview unsupported")

        task = engine.make_task_from_payload({"url": gal_url, "clip_enabled": True, "clip_start": "00:00:00", "clip_end": "00:00:10"})
        self.assertFalse(task.clip_enabled)

    def test_clip_default_range_reels_long_and_unknown_duration(self) -> None:
        # Short video (7s reel / short): full 0..7s, never fake 10s
        self.assertEqual(shared.compute_default_clip_range(7.0), (0.0, 7.0))
        self.assertEqual(shared.compute_default_clip_range(60.0), (0.0, 60.0))

        # Long video (> 60s): default 0..10s (or start_hint..start_hint+10)
        self.assertEqual(shared.compute_default_clip_range(185.0), (0.0, 10.0))
        self.assertEqual(shared.compute_default_clip_range(185.0, 30.0), (30.0, 40.0))

        # Unknown duration (0 or None): end is None (no fake 10s)
        self.assertEqual(shared.compute_default_clip_range(0.0), (0.0, None))
        self.assertEqual(shared.compute_default_clip_range(None), (0.0, None))

        # Manual range with unknown duration has no artificial 10s cap
        ok_unk, err_unk = shared.validate_clip_range("00:00:05", "00:02:30", duration_sec=0.0)
        self.assertTrue(ok_unk, err_unk)

        # Frontend uses computeDefaultClipRange + timelineUnknownHint and does not hardcode fake 10s
        app_js = (ROOT / "ui" / "app.js").read_text(encoding="utf-8")
        self.assertIn("computeDefaultClipRange", app_js)
        self.assertIn("timelineUnknownHint", app_js)
        self.assertNotIn("timeline.setDuration(0, 0, 10)", app_js)

    def test_add_to_queue_validates_clip_range_and_startup_cleanup_signature(self) -> None:
        import yoinkdl_win32 as win32

        engine = _engine(self.tmp)
        reel_url = "https://www.instagram.com/reel/ABC123/"
        engine._last_inspected_url = reel_url
        engine.preview_duration = 7.0

        # Invalid: end <= start
        r_bad_order = engine.add_to_queue(
            {"url": reel_url, "clip_enabled": True, "clip_start": "00:00:05", "clip_end": "00:00:02"}
        )
        self.assertFalse(r_bad_order.get("ok"))
        self.assertEqual(len(engine.download_queue), 0)

        # Invalid: end exceeds real 7s reel duration (fake 10s rejected!)
        r_over = engine.add_to_queue(
            {"url": reel_url, "clip_enabled": True, "clip_start": "00:00:00", "clip_end": "00:00:10"}
        )
        self.assertFalse(r_over.get("ok"))
        self.assertEqual(len(engine.download_queue), 0)

        # Valid: within 7s reel duration
        r_ok = engine.add_to_queue(
            {"url": reel_url, "clip_enabled": True, "clip_start": "00:00:00", "clip_end": "00:00:07"}
        )
        self.assertTrue(r_ok.get("ok"))
        self.assertEqual(len(engine.download_queue), 1)

        # Unknown duration (preview_duration == 0): manual range > 10s accepted cleanly without clamping
        unk_url = "https://example.com/unknown-len"
        engine._last_inspected_url = unk_url
        engine.preview_duration = 0.0
        r_unk = engine.add_to_queue(
            {"url": unk_url, "clip_enabled": True, "clip_start": "00:00:05", "clip_end": "00:01:45"}
        )
        self.assertTrue(r_unk.get("ok"))
        self.assertEqual(engine.download_queue[-1].clip_end, "00:01:45")

        # Startup orphan temp cleanup accepts debug_log_fn and returns (count, bytes) without TypeError
        res_cleanup = win32.cleanup_orphan_temp_files(debug_log_fn=lambda tag, msg: None)
        self.assertIsInstance(res_cleanup, tuple)
        self.assertEqual(len(res_cleanup), 2)


if __name__ == "__main__":
    unittest.main()
