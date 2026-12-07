from __future__ import annotations

import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import yoinkdl_media as media
import yoinkdl_shared as shared


class TestSharedHelpers(unittest.TestCase):
    def test_version_parsing_and_comparison(self) -> None:
        self.assertEqual(shared.parse_version_tuple("v11.0"), (11, 0))
        self.assertEqual(shared.parse_version_tuple("10.1.2"), (10, 1, 2))
        self.assertTrue(shared.is_newer_version("v11.0", "10.1"))
        self.assertFalse(shared.is_newer_version("10.1", "11.0"))
        self.assertFalse(shared.is_newer_version("11.0", "11.0"))

    def test_timecode_and_url_timestamp(self) -> None:
        self.assertAlmostEqual(shared.parse_timecode_to_seconds("00:01:23.4") or 0.0, 83.4, places=2)
        self.assertAlmostEqual(shared.parse_timecode_to_seconds("02:05") or 0.0, 125.0, places=2)
        self.assertEqual(shared.format_clip_timecode(83.4), "00:01:23.4")
        self.assertEqual(shared.parse_url_timestamp("https://youtu.be/dQw4w9WgXcQ?t=1m23s"), 83.0)
        self.assertEqual(shared.parse_url_timestamp("https://www.youtube.com/watch?v=abc&t=42"), 42.0)

    def test_4k_res_first_ytdlp_sort_priority(self) -> None:
        self.assertEqual(shared.YTDLP_VIDEO_SORT_SPEC, "res,vcodec:h264,acodec:aac,ext:mp4:m4a")
        task_4k = shared.QueueItem(
            item_id=1,
            url="https://www.youtube.com/watch?v=LXb3EKWsInQ",
            title="4K Test",
            mode=shared.MODE_VIDEO,
            quality=shared.QUALITY_BEST,
            audio_quality=shared.AUDIO_Q_MP3_320,
            mute_audio=False,
            output_dir=r"C:\Downloads",
            allow_overwrite=False,
            allow_playlist=False,
            clip_enabled=False,
            clip_start="",
            clip_end="",
            clip_output_mode=shared.CLIP_OUT_MP4,
            cookies_browser=shared.COOKIES_NONE,
            cookies_file="",
            sponsorblock=False,
            gpu_accel=True,
            fast_cut=False,
            filename_template=shared.TEMPLATE_TITLE,
            speed_limit=shared.SPEED_UNLIMITED,
            clean_filenames=False,
        )
        cmd_4k = media.build_ytdlp_download_command(
            Path("yt-dlp.exe"), task_4k, use_impersonate_chrome=False
        )
        s_idx = cmd_4k.index("-S")
        self.assertEqual(cmd_4k[s_idx + 1], "res,vcodec:h264,acodec:aac,ext:mp4:m4a")
        f_idx = cmd_4k.index("-f")
        self.assertEqual(cmd_4k[f_idx + 1], "bv*+ba/b")

        task_1080 = shared.QueueItem(**{**task_4k.__dict__, "quality": shared.QUALITY_1080})
        cmd_1080 = media.build_ytdlp_download_command(
            Path("yt-dlp.exe"), task_1080, use_impersonate_chrome=False
        )
        self.assertIn("height<=1080", cmd_1080[cmd_1080.index("-f") + 1])
        self.assertEqual(cmd_1080[cmd_1080.index("-S") + 1], "res,vcodec:h264,acodec:aac,ext:mp4:m4a")

    def test_opera_gx_cookies_and_edge_ignore(self) -> None:
        self.assertEqual(shared.resolve_cookies_browser_arg("Chrome"), "chrome")
        self.assertEqual(shared.resolve_cookies_browser_arg("Firefox"), "firefox")
        self.assertEqual(shared.build_cookies_args("Edge", ""), [])
        self.assertEqual(shared.build_cookies_args(shared.COOKIES_NONE, ""), [])

        with tempfile.TemporaryDirectory() as td:
            gx_cookies = Path(td) / "Opera Software" / "Opera GX Stable" / "Default" / "Network" / "Cookies"
            gx_cookies.parent.mkdir(parents=True)
            gx_cookies.write_bytes(b"sqlite")
            with mock.patch.dict(os.environ, {"APPDATA": td}):
                arg = shared.resolve_cookies_browser_arg("Opera")
                self.assertTrue(arg.startswith("opera:"), arg)
                self.assertIn("Opera GX Stable", arg)

    def test_filename_sanitization(self) -> None:
        cleaned = shared.clean_title_string("Cool Video #fyp #viral 🔥 [Official]")
        self.assertNotIn("#fyp", cleaned)
        self.assertNotIn("#viral", cleaned)

        with tempfile.TemporaryDirectory() as td:
            dirty = Path(td) / "Amazing Clip #fyp #trending.mp4"
            dirty.write_bytes(b"mp4")
            renamed = Path(shared.sanitize_clean_filename(str(dirty)))
            self.assertTrue(renamed.is_file())
            self.assertNotIn("#fyp", renamed.name)
            self.assertEqual(renamed.suffix, ".mp4")

    def test_gallery_dl_detection_and_command(self) -> None:
        self.assertTrue(shared.is_direct_gallery_url("https://www.tiktok.com/@author/photo/7123456789012345678"))
        self.assertTrue(shared.is_direct_gallery_url("https://www.reddit.com/gallery/abcdef"))
        self.assertFalse(shared.is_direct_gallery_url("https://www.youtube.com/watch?v=dQw4w9WgXcQ"))
        self.assertTrue(
            shared.should_fallback_to_gallery_dl(
                "ERROR: No video formats found!",
                "https://www.reddit.com/r/pics/comments/abc123/photo/",
            )
        )
        self.assertFalse(
            shared.should_fallback_to_gallery_dl(
                "ERROR: No video formats found!",
                "https://www.youtube.com/watch?v=dQw4w9WgXcQ",
            )
        )

        cmd_limited = shared.build_gallery_dl_command(
            Path("gallery-dl.exe"),
            "https://www.reddit.com/gallery/abcdef",
            Path(r"C:\Temp\gdl"),
            allow_playlist=False,
        )
        self.assertIn("--range", cmd_limited)
        self.assertIn("1-50", cmd_limited)

        cmd_full = shared.build_gallery_dl_command(
            Path("gallery-dl.exe"),
            "https://www.reddit.com/gallery/abcdef",
            Path(r"C:\Temp\gdl"),
            allow_playlist=True,
        )
        self.assertNotIn("--range", cmd_full)

    def test_gallery_dl_dump_json_and_thumbnail_candidates(self) -> None:
        raw_json = """
        [
          [2, {"content": "Beautiful sunset\\nMore text", "author": {"nick": "Nature Pics", "name": "nature"}}],
          [3, "https://pbs.twimg.com/media/ABC123?format=jpg&name=orig", {"width": 1200, "height": 800, "extension": "jpg"}]
        ]
        """
        parsed = shared.parse_gallery_dl_dump_json(raw_json, "https://x.com/nature/status/123456")
        self.assertIsNotNone(parsed)
        assert parsed is not None
        self.assertEqual(parsed["title"], "Beautiful sunset")
        self.assertEqual(parsed["uploader"], "Nature Pics")
        self.assertEqual(parsed["thumbnail"], "https://pbs.twimg.com/media/ABC123?format=jpg&name=orig")
        self.assertEqual(parsed["_gallery_count"], 1)
        self.assertTrue(parsed["_is_gallery"])

        cands_small = shared.build_thumbnail_fetch_candidates(
            {
                "thumbnail": "https://cdn.example.com/small.jpg",
                "thumbnails": [
                    {"url": "https://cdn.example.com/small.jpg", "width": 320, "height": 180},
                    {"url": "https://cdn.example.com/large.jpg", "width": 1280, "height": 720},
                ],
            },
            webpage_url="https://x.com/nature/status/123456",
            prefer_largest=False,
        )
        self.assertEqual(cands_small[0][0], "https://cdn.example.com/small.jpg")
        self.assertEqual(cands_small[1][0], "https://cdn.example.com/large.jpg")
        self.assertEqual(cands_small[0][1].get("Referer"), "https://x.com/")
        self.assertIn("Mozilla/5.0", cands_small[0][1].get("User-Agent", ""))

        cands_big = shared.build_thumbnail_fetch_candidates(
            {
                "thumbnail": "https://cdn.example.com/small.jpg",
                "thumbnails": [
                    {"url": "https://cdn.example.com/small.jpg", "width": 320, "height": 180},
                    {"url": "https://cdn.example.com/large.jpg", "width": 1280, "height": 720},
                ],
            },
            webpage_url="https://x.com/nature/status/123456",
            prefer_largest=True,
        )
        self.assertEqual(cands_big[0][0], "https://cdn.example.com/large.jpg")

        err_parsed = shared.parse_gallery_dl_dump_json(
            '[[-1, {"error": "AbortExtraction", "message": "You\'ve been blocked by network security."}]]',
            "https://www.reddit.com/gallery/hrrh23",
        )
        self.assertIsNotNone(err_parsed)
        assert err_parsed is not None
        self.assertIn("blocked by network security", err_parsed.get("_gallery_error", ""))

        tiktok_json = """
        [
          [3, "https://cdn.example.com/1.jpeg", {"desc": "Photo slideshow caption", "author": {"nickname": "Zinc", "uniqueId": "smith_350"}, "imagePost": {"images": [{}, {}, {}, {}, {}]}, "extension": "jpeg"}],
          [3, "https://cdn.example.com/2.jpeg", {"extension": "jpeg"}],
          [3, "https://cdn.example.com/audio.mp3", {"extension": "mp3"}]
        ]
        """
        tk = shared.parse_gallery_dl_dump_json(tiktok_json, "https://www.tiktok.com/@smith_350/photo/7709991312518417695")
        self.assertIsNotNone(tk)
        assert tk is not None
        self.assertEqual(tk["title"], "Photo slideshow caption")
        self.assertEqual(tk["uploader"], "Zinc")
        self.assertEqual(tk["_gallery_count"], 5)
        self.assertFalse(tk["_gallery_truncated"])
        self.assertEqual(shared.format_gallery_count_label(tk), "5 фото")
        self.assertEqual(shared.format_gallery_count_label({"_is_gallery": True, "_gallery_count": 51, "_gallery_truncated": True}), "50+ фото")
        self.assertEqual(shared.format_gallery_count_label({"_is_gallery": True, "_gallery_count": 0}), "Зображення")


if __name__ == "__main__":
    unittest.main()
