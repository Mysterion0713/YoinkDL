from __future__ import annotations

import ast
import json
import os
import sys
import tempfile
import time
import types
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import yoinkdl_core as core
import yoinkdl_host as host
import yoinkdl_shared as shared
import yoinkdl_win32 as win32


class TestMediaCacheMode(unittest.TestCase):
    def test_prune_respects_protected_fresh_locked_and_enforces_ttl_lru(self) -> None:
        with tempfile.TemporaryDirectory(prefix="yoinkdl_cache_test_") as td:
            cache_dir = Path(td) / "YoinkDL_cache"
            cache_dir.mkdir(parents=True, exist_ok=True)
            now = time.time()

            def _make(name: str, size: int, age_sec: float) -> Path:
                p = cache_dir / name
                p.write_bytes(b"x" * size)
                ts = now - age_sec
                os.utime(p, (ts, ts))
                return p

            f_protected = _make("protected_old.mp4", 400, age_sec=48 * 3600)
            f_fresh = _make("fresh.mp4", 400, age_sec=30)
            f_expired = _make("expired.mp4", 300, age_sec=30 * 3600)
            f_locked = _make("locked_old.mp4", 300, age_sec=10 * 3600)
            f_lru_oldest = _make("lru_oldest.mp4", 500, age_sec=5 * 3600)
            f_lru_mid = _make("lru_mid.mp4", 500, age_sec=2 * 3600)
            f_lru_newer = _make("lru_newer.mp4", 500, age_sec=600)

            orig_unlink = Path.unlink

            def _guarded_unlink(path_obj: Path, *args: object, **kwargs: object) -> None:
                if path_obj.name == "locked_old.mp4":
                    raise PermissionError("File is locked by another process")
                orig_unlink(path_obj, *args, **kwargs)

            with (
                mock.patch.object(shared, "get_media_cache_dir", return_value=cache_dir),
                mock.patch.object(Path, "unlink", autospec=True, side_effect=_guarded_unlink),
            ):
                res = shared.prune_media_cache(
                    ttl_hours=24.0,
                    max_bytes=2000,
                    max_files=4,
                    min_age_sec=300.0,
                    protected_paths={str(f_protected)},
                )

            # Protected, fresh, and locked files MUST survive
            self.assertTrue(f_protected.is_file(), "Protected clipboard/last file was deleted")
            self.assertTrue(f_fresh.is_file(), "Fresh file younger than min_age_sec was deleted")
            self.assertTrue(f_locked.is_file(), "Locked file should be skipped gracefully")

            # Expired TTL file MUST be deleted
            self.assertFalse(f_expired.is_file(), "Expired TTL file should be deleted")

            # LRU eviction MUST remove oldest deletable files first (lru_oldest, then lru_mid)
            self.assertFalse(f_lru_oldest.is_file(), "Oldest LRU file should be evicted")
            self.assertFalse(f_lru_mid.is_file(), "Second oldest LRU file should be evicted to fit max_files/max_bytes")
            self.assertTrue(f_lru_newer.is_file(), "Newer LRU file within cap should survive")
            self.assertEqual(res["removed"], 3)
            self.assertEqual(res["remaining_count"], 4)

    def test_move_cached_file_to_dir_no_overwrite(self) -> None:
        with tempfile.TemporaryDirectory(prefix="yoinkdl_move_test_") as td:
            cache_dir = Path(td) / "YoinkDL_cache"
            out_dir = Path(td) / "Downloads"
            cache_dir.mkdir()
            out_dir.mkdir()

            existing = out_dir / "clip.mp4"
            existing.write_bytes(b"ORIGINAL_USER_FILE")

            cached = cache_dir / "clip.mp4"
            cached.write_bytes(b"NEW_CACHED_FILE")

            with mock.patch.object(shared, "get_media_cache_dir", return_value=cache_dir):
                moved_str = shared.move_cached_file_to_dir(str(cached), str(out_dir), allow_overwrite=False)

            moved = Path(moved_str)
            self.assertNotEqual(moved.resolve(), existing.resolve())
            self.assertEqual(moved.name, "clip_1.mp4")
            self.assertEqual(existing.read_bytes(), b"ORIGINAL_USER_FILE")
            self.assertEqual(moved.read_bytes(), b"NEW_CACHED_FILE")
            self.assertFalse(cached.exists())

    def test_save_cached_file_to_folder_updates_last_file_and_history(self) -> None:
        with tempfile.TemporaryDirectory(prefix="yoinkdl_engine_cache_") as td:
            app_dir = Path(td) / "app"
            cache_dir = Path(td) / "YoinkDL_cache"
            out_dir = Path(td) / "Downloads"
            app_dir.mkdir()
            cache_dir.mkdir()
            out_dir.mkdir()

            cached_file = cache_dir / "demo_clip.mp4"
            cached_file.write_bytes(b"VIDEO_BYTES_123456")

            cfg_path = app_dir / "config.json"
            hist_path = app_dir / "history.json"
            hist_path.write_text(
                json.dumps(
                    [
                        {
                            "time": "05.12 17:40",
                            "title": "Demo Clip",
                            "url": "https://example.com/demo",
                            "format": "MP4 Оригінал",
                            "filepath": str(cached_file),
                        }
                    ],
                    ensure_ascii=False,
                ),
                encoding="utf-8",
            )

            with (
                mock.patch.object(shared, "get_config_path", return_value=cfg_path),
                mock.patch.object(core, "get_config_path", return_value=cfg_path),
                mock.patch.object(shared, "get_history_path", return_value=hist_path),
                mock.patch.object(core, "get_history_path", return_value=hist_path),
                mock.patch.object(shared, "get_media_cache_dir", return_value=cache_dir),
                mock.patch.object(core, "get_media_cache_dir", return_value=cache_dir),
                mock.patch.object(core.YoinkEngine, "_start_cache_maintenance_loop", return_value=None),
            ):
                events: list[tuple[str, dict]] = []
                engine = core.YoinkEngine(emit_cb=lambda ev, pl: events.append((ev, pl)))
                try:
                    engine.config["output_dir"] = str(out_dir)
                    engine.config["save_to_cache"] = True
                    engine.last_downloaded_file = str(cached_file)

                    # Task payload in cache mode targets cache_dir
                    task = engine.make_task_from_payload({"url": "https://example.com/demo"})
                    self.assertEqual(Path(task.output_dir).resolve(), cache_dir.resolve())

                    # Initial state reports cached file & cache stats
                    init = engine.get_initial_state()
                    self.assertTrue(init["last_downloaded_in_cache"])
                    self.assertEqual(init["cache_stats"]["count"], 1)
                    self.assertTrue(init["history"][0]["in_cache"])
                    self.assertTrue(init["history"][0]["file_exists"])

                    # Move from cache to output folder
                    res = engine.save_cached_file_to_folder()
                    self.assertTrue(res["ok"])
                    expected_dst = out_dir / "demo_clip.mp4"
                    self.assertEqual(Path(res["filepath"]).resolve(), expected_dst.resolve())
                    self.assertEqual(Path(engine.last_downloaded_file or "").resolve(), expected_dst.resolve())
                    self.assertFalse(res["last_downloaded_in_cache"])
                    self.assertTrue(expected_dst.is_file())
                    self.assertFalse(cached_file.exists())

                    # history.json persisted with new path
                    saved_hist = json.loads(hist_path.read_text(encoding="utf-8"))
                    self.assertEqual(Path(saved_hist[0]["filepath"]).resolve(), expected_dst.resolve())
                    self.assertFalse(engine.get_history()[0]["in_cache"])
                finally:
                    engine._cache_stop_event.set()

    def test_clipboard_hdrop_paths_returns_set_safely(self) -> None:
        paths = win32.get_clipboard_hdrop_paths()
        self.assertIsInstance(paths, set)

    def test_zero_gui_imports_in_headless_modules(self) -> None:
        headless = (
            "yoinkdl_shared.py",
            "yoinkdl_win32.py",
            "yoinkdl_media.py",
            "yoinkdl_updater.py",
            "yoinkdl_core.py",
            "yoinkdl_host.py",
        )
        forbidden = {"tkinter", "_tkinter", "customtkinter", "webview"}
        for rel in headless:
            tree = ast.parse((ROOT / rel).read_text(encoding="utf-8"), rel)
            found: set[str] = set()
            for node in ast.walk(tree):
                if isinstance(node, ast.Import):
                    for a in node.names:
                        found.add(a.name.split(".")[0])
                elif isinstance(node, ast.ImportFrom) and node.module:
                    found.add(node.module.split(".")[0])
            self.assertEqual(found & forbidden, set(), f"GUI import found in {rel}: {found & forbidden}")


class TestHostAndIpcCacheMode(unittest.TestCase):
    def test_host_download_now_to_cache_copies_and_prunes_with_protection(self) -> None:
        with tempfile.TemporaryDirectory(prefix="yoinkdl_host_cache_") as td:
            cache_dir = Path(td) / "YoinkDL_cache"
            out_dir = Path(td) / "Downloads"
            cache_dir.mkdir()
            out_dir.mkdir()
            clip_extra = str(cache_dir / "already_in_clipboard.mp4")

            sent_msgs: list[dict] = []
            seen_output_dirs: list[str] = []

            def _fake_ytdlp(req_id, url, fmt, cfg, output_dir, pre_files, start_time):
                seen_output_dirs.append(output_dir)
                fp = Path(output_dir) / "cached_video.mp4"
                fp.write_bytes(b"FAKE_MP4")
                return True, "Завантаження завершено успішно!", str(fp), "Cached Video", False

            manager = host.StandaloneDownloadManager()
            with (
                mock.patch.object(host, "send_nm_message", side_effect=sent_msgs.append),
                mock.patch.object(host, "load_config_file", return_value={"output_dir": str(out_dir)}),
                mock.patch.object(host, "get_media_cache_dir", return_value=cache_dir),
                mock.patch.object(host, "append_history_entry") as mock_hist,
                mock.patch.object(host, "call_running_gui_ipc", return_value={"ok": True}),
                mock.patch.object(host, "copy_file_to_clipboard_cf_hdrop", return_value=True) as mock_copy,
                mock.patch.object(host, "get_clipboard_hdrop_paths", return_value={clip_extra}),
                mock.patch.object(host, "prune_media_cache", return_value={"removed": 0}) as mock_prune,
                mock.patch.object(manager, "_run_ytdlp_download", side_effect=_fake_ytdlp),
            ):
                host.handle_command(
                    {
                        "id": "42",
                        "cmd": "download_now",
                        "url": "https://example.com/watch?v=1",
                        "format": "video",
                        "to_cache": True,
                    },
                    manager,
                )
                assert manager.active_thread is not None
                manager.active_thread.join(timeout=5.0)

            expected_file = str(cache_dir / "cached_video.mp4")
            self.assertEqual(seen_output_dirs, [str(cache_dir)])
            mock_copy.assert_called_once_with(expected_file)
            mock_hist.assert_called_once()
            mock_prune.assert_called_once()
            protected = mock_prune.call_args.kwargs["protected_paths"]
            self.assertIn(expected_file, protected)
            self.assertIn(clip_extra, protected)

            results = [m for m in sent_msgs if m.get("type") == "result"]
            self.assertEqual(len(results), 1)
            res = results[0]
            self.assertTrue(res["ok"])
            self.assertTrue(res["in_cache"])
            self.assertTrue(res["copied_to_clipboard"])
            self.assertEqual(res["filepath"], expected_file)

    def test_host_save_cached_file_moves_without_overwrite_and_updates_history(self) -> None:
        with tempfile.TemporaryDirectory(prefix="yoinkdl_host_save_") as td:
            cache_dir = Path(td) / "YoinkDL_cache"
            out_dir = Path(td) / "Downloads"
            hist_path = Path(td) / "history.json"
            cache_dir.mkdir()
            out_dir.mkdir()

            existing = out_dir / "sample.mp4"
            existing.write_bytes(b"EXISTING_USER_DATA")

            cached = cache_dir / "sample.mp4"
            cached.write_bytes(b"CACHED_MEDIA_DATA")

            hist_path.write_text(
                json.dumps(
                    [
                        {
                            "time": "05.12 18:10",
                            "title": "Sample",
                            "url": "https://example.com/sample",
                            "format": "MP4",
                            "filepath": str(cached),
                        }
                    ],
                    ensure_ascii=False,
                ),
                encoding="utf-8",
            )

            sent_msgs: list[dict] = []
            manager = host.StandaloneDownloadManager()
            with (
                mock.patch.object(host, "send_nm_message", side_effect=sent_msgs.append),
                mock.patch.object(host, "load_config_file", return_value={"output_dir": str(out_dir)}),
                mock.patch.object(shared, "get_media_cache_dir", return_value=cache_dir),
                mock.patch.object(shared, "get_history_path", return_value=hist_path),
                mock.patch.object(host, "call_running_gui_ipc", return_value={"ok": True}) as mock_ipc,
            ):
                host.handle_command(
                    {
                        "id": "77",
                        "cmd": "save_cached_file",
                        "filepath": str(cached),
                    },
                    manager,
                )

            self.assertEqual(len(sent_msgs), 1)
            res = sent_msgs[0]
            self.assertTrue(res["ok"])
            self.assertEqual(res["cmd"], "save_cached_file")
            expected_dst = out_dir / "sample_1.mp4"
            self.assertEqual(Path(res["filepath"]).resolve(), expected_dst.resolve())
            self.assertTrue(expected_dst.is_file())
            self.assertEqual(expected_dst.read_bytes(), b"CACHED_MEDIA_DATA")
            self.assertEqual(existing.read_bytes(), b"EXISTING_USER_DATA")
            self.assertFalse(cached.exists())

            updated_hist = json.loads(hist_path.read_text(encoding="utf-8"))
            self.assertEqual(Path(updated_hist[0]["filepath"]).resolve(), expected_dst.resolve())
            mock_ipc.assert_called_once_with("/reload_history", {}, timeout=0.3)

    def test_host_and_ipc_forward_to_cache_in_add_to_queue(self) -> None:
        with tempfile.TemporaryDirectory(prefix="yoinkdl_ipc_cache_") as td:
            ipc_file = Path(td) / "ipc.json"
            cache_dir = Path(td) / "YoinkDL_cache"
            out_dir = Path(td) / "Downloads"
            cache_dir.mkdir()
            out_dir.mkdir()

            received: list[tuple[str, str, bool]] = []

            def _on_add(url: str, mode: str, to_cache: bool = False) -> int:
                received.append((url, mode, to_cache))
                return len(received)

            with (
                mock.patch.object(win32, "get_ipc_runtime_path", return_value=ipc_file),
                mock.patch.object(host, "get_ipc_runtime_path", return_value=ipc_file),
            ):
                srv = win32.LocalIPCServer(
                    get_status=lambda: {"ok": True},
                    on_focus=lambda: None,
                    on_open_url=lambda _u, _m: None,
                    on_add_to_queue=_on_add,
                    on_reload_history=lambda: None,
                )
                srv.start()
                try:
                    sent_msgs: list[dict] = []
                    manager = host.StandaloneDownloadManager()
                    with mock.patch.object(host, "send_nm_message", side_effect=sent_msgs.append):
                        host.handle_command(
                            {
                                "id": "91",
                                "cmd": "add_to_queue",
                                "url": "https://example.com/q1",
                                "format": "mp3",
                                "to_cache": True,
                            },
                            manager,
                        )
                        host.handle_command(
                            {
                                "id": "92",
                                "cmd": "add_to_queue",
                                "url": "https://example.com/q2",
                                "format": "video",
                            },
                            manager,
                        )
                finally:
                    srv.stop()

            self.assertEqual(
                received,
                [
                    ("https://example.com/q1", "mp3", True),
                    ("https://example.com/q2", "video", False),
                ],
            )
            self.assertTrue(sent_msgs[0]["ok"])
            self.assertEqual(sent_msgs[0]["queue_count"], 1)
            self.assertEqual(sent_msgs[1]["queue_count"], 2)

            # Verify YoinkWebViewShell._handle_ipc_add_to_queue forwards to_cache -> cache_dir
            import yoinkdl

            with (
                mock.patch.object(shared, "get_media_cache_dir", return_value=cache_dir),
                mock.patch.object(core, "get_media_cache_dir", return_value=cache_dir),
                mock.patch.object(yoinkdl, "get_media_cache_dir", return_value=cache_dir),
                mock.patch.object(core.YoinkEngine, "_start_cache_maintenance_loop", return_value=None),
            ):
                engine = core.YoinkEngine(emit_cb=lambda *_a: None)
                try:
                    engine.config["output_dir"] = str(out_dir)
                    engine.config["save_to_cache"] = False
                    dummy_shell = types.SimpleNamespace(engine=engine)
                    cnt = yoinkdl.YoinkWebViewShell._handle_ipc_add_to_queue(
                        dummy_shell, "https://example.com/cached_q", "video", to_cache=True
                    )
                    self.assertEqual(cnt, 1)
                    self.assertEqual(
                        Path(engine.download_queue[0].output_dir).resolve(),
                        cache_dir.resolve(),
                    )
                    cnt2 = yoinkdl.YoinkWebViewShell._handle_ipc_add_to_queue(
                        dummy_shell, "https://example.com/normal_q", "video", to_cache=False
                    )
                    self.assertEqual(cnt2, 2)
                    self.assertEqual(
                        Path(engine.download_queue[1].output_dir).resolve(),
                        out_dir.resolve(),
                    )
                finally:
                    engine._cache_stop_event.set()


if __name__ == "__main__":
    unittest.main()
