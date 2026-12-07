from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import yoinkdl_media as media
import yoinkdl_shared as shared


class TestMediaLogic(unittest.TestCase):
    def test_normalize_local_media_path(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            sample = Path(td) / "movie.mp4"
            sample.write_bytes(b"\x00" * 32)
            self.assertEqual(media.normalize_local_media_path(f'"{sample}"'), str(sample))
            self.assertIsNone(media.normalize_local_media_path("https://www.youtube.com/watch?v=dQw4w9WgXcQ"))
            txt = Path(td) / "notes.txt"
            txt.write_text("hi", encoding="utf-8")
            self.assertIsNone(media.normalize_local_media_path(str(txt)))

    def test_local_file_safeguards(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            src = Path(td) / "original_video.mp4"
            src.write_bytes(b"original-content")

            # Safeguard 1: user local file is NEVER considered a temp preview file to unlink
            self.assertFalse(media.is_safe_temp_preview_file(src))
            tmp_prev = Path(tempfile.gettempdir()) / "yoinkdl_prev_12345.mp4"
            self.assertTrue(media.is_safe_temp_preview_file(tmp_prev))

            # Safeguard 2: output path NEVER equals source path (even with overwrite=True in same folder)
            out = media.build_safe_local_output_path(
                src,
                Path(td),
                ".mp4",
                "_clip",
                allow_overwrite=True,
                clean_names=False,
            )
            self.assertNotEqual(out.resolve(), src.resolve())

            out_same_stem = media.build_safe_local_output_path(
                src,
                Path(td),
                ".mp4",
                "",
                allow_overwrite=True,
                clean_names=False,
            )
            self.assertNotEqual(out_same_stem.resolve(), src.resolve())

    def test_adaptive_under_10mb_math(self) -> None:
        p_short = media.plan_under_10mb_encode(45.0, mute_audio=False)
        self.assertEqual(p_short["audio_kbps"], 96)
        self.assertEqual(p_short["audio_channels"], 2)
        self.assertIsNone(p_short["scale_max_h"])
        self.assertFalse(p_short["low_quality_warning"])

        p_med = media.plan_under_10mb_encode(180.0, mute_audio=False)
        self.assertEqual(p_med["audio_kbps"], 64)
        self.assertEqual(p_med["audio_channels"], 2)
        self.assertEqual(p_med["scale_max_h"], 480)

        p_long = media.plan_under_10mb_encode(600.0, mute_audio=False)
        self.assertEqual(p_long["audio_kbps"], 48)
        self.assertEqual(p_long["audio_channels"], 1)
        self.assertEqual(p_long["scale_max_h"], 360)

        p_huge = media.plan_under_10mb_encode(1800.0, mute_audio=False)
        self.assertTrue(p_huge["low_quality_warning"])
        self.assertEqual(p_huge["video_kbps"], 64)
        self.assertEqual(p_huge["scale_max_h"], 360)

        p_mute = media.plan_under_10mb_encode(90.0, mute_audio=True)
        self.assertEqual(p_mute["audio_kbps"], 0)
        self.assertEqual(p_mute["audio_channels"], 0)

        self.assertEqual(media.step_down_height(None), 720)
        self.assertEqual(media.step_down_height(720), 480)
        self.assertEqual(media.step_down_height(480), 360)
        self.assertEqual(media.step_down_height(360), 360)
        self.assertIn("min(480,ih)", media.build_under_10mb_vf(480))

        nv = media.build_video_encoder_args("h264_nvenc", video_kbps=500)
        self.assertIn("-rc", nv)
        self.assertIn("vbr", nv)
        self.assertIn("575k", nv)
        self.assertIn("1000k", nv)

    def test_error_badge_and_preprocessing_detection(self) -> None:
        self.assertTrue(media.is_preprocessing_conversion_error("ERROR: Preprocessing: Conversion failed!"))
        badge = media.summarize_ytdlp_error_badge("ERROR: Preprocessing: Conversion failed!")
        self.assertTrue(isinstance(badge, str) and len(badge) > 0)
        cookie_badge = media.summarize_ytdlp_error_badge(
            "ERROR: Could not copy Chrome cookie database", chrome_cookie_locked=True
        )
        self.assertIn("Cookies", cookie_badge)

        reddit_msg = media.humanize_ytdlp_error(
            "ERROR: [Reddit] 6rrwyj: Account authentication is required. Use --cookies-from-browser",
            url="https://www.reddit.com/r/videos/comments/6rrwyj/test/",
        )
        self.assertIn("Cookies", reddit_msg)
        self.assertNotIn("Account authentication is required", reddit_msg)

        net_sec_msg = media.humanize_ytdlp_error(
            "[reddit][error] You've been blocked by network security",
            url="https://www.reddit.com/gallery/hrrh23",
        )
        self.assertIn("Cookies", net_sec_msg)

    def test_gpu_exact_section_clip_args_and_fallback_detection(self) -> None:
        self.assertEqual(
            media.build_section_gpu_downloader_args("h264_nvenc"),
            ["--downloader-args", "ffmpeg_o:-c:v h264_nvenc -preset p4 -cq 20 -pix_fmt yuv420p"],
        )
        self.assertIn("h264_amf", " ".join(media.build_section_gpu_downloader_args("h264_amf")))
        self.assertIn("h264_qsv", " ".join(media.build_section_gpu_downloader_args("h264_qsv")))
        self.assertEqual(media.build_section_gpu_downloader_args("libx264"), [])
        self.assertEqual(media.build_section_gpu_downloader_args(None), [])

        def _make_task(**overrides: object) -> shared.QueueItem:
            base = dict(
                item_id="t1",
                url="https://www.youtube.com/watch?v=LXb3EKWsInQ",
                title="Test",
                mode=shared.MODE_VIDEO,
                quality=shared.QUALITY_BEST,
                output_dir=".",
                allow_overwrite=True,
                allow_playlist=False,
                clean_filenames=False,
                cookies_browser="Без cookies",
                cookies_file="",
                filename_template=shared.TEMPLATE_TITLE,
                speed_limit="Без обмежень",
                sponsorblock=False,
                clip_enabled=True,
                clip_start="00:00:05.0",
                clip_end="00:00:08.0",
                clip_output_mode=shared.CLIP_OUT_MP4,
                mute_audio=False,
                gpu_accel=True,
                fast_cut=False,
            )
            base.update(overrides)
            return shared.QueueItem(**base)  # type: ignore[arg-type]

        # 1) Exact clip + GPU ON + NVENC -> passes --force-keyframes-at-cuts + --downloader-args
        cmd_gpu = media.build_ytdlp_download_command(
            Path("yt-dlp.exe"),
            _make_task(gpu_accel=True, fast_cut=False),
            use_impersonate_chrome=False,
            section_hw_encoder="h264_nvenc",
        )
        self.assertIn("--force-keyframes-at-cuts", cmd_gpu)
        self.assertIn("--downloader-args", cmd_gpu)
        self.assertIn("ffmpeg_o:-c:v h264_nvenc -preset p4 -cq 20 -pix_fmt yuv420p", cmd_gpu)

        # 2) Exact clip + GPU OFF -> NO --downloader-args
        cmd_cpu = media.build_ytdlp_download_command(
            Path("yt-dlp.exe"),
            _make_task(gpu_accel=False, fast_cut=False),
            use_impersonate_chrome=False,
            section_hw_encoder="h264_nvenc",
        )
        self.assertIn("--force-keyframes-at-cuts", cmd_cpu)
        self.assertNotIn("--downloader-args", cmd_cpu)

        # 3) Fast cut (keyframe) -> NO --force-keyframes-at-cuts and NO --downloader-args
        cmd_fast = media.build_ytdlp_download_command(
            Path("yt-dlp.exe"),
            _make_task(gpu_accel=True, fast_cut=True),
            use_impersonate_chrome=False,
            section_hw_encoder="h264_nvenc",
        )
        self.assertNotIn("--force-keyframes-at-cuts", cmd_fast)
        self.assertNotIn("--downloader-args", cmd_fast)

        # 4) <= 10 MB, GIF, and audio-only clips -> NO GPU section downloader args
        for extra in (
            {"clip_output_mode": shared.CLIP_OUT_10MB},
            {"clip_output_mode": shared.CLIP_OUT_GIF},
            {"mode": shared.MODE_AUDIO},
        ):
            cmd_other = media.build_ytdlp_download_command(
                Path("yt-dlp.exe"),
                _make_task(**extra),
                use_impersonate_chrome=False,
                section_hw_encoder="h264_nvenc",
            )
            self.assertNotIn("--downloader-args", cmd_other)

        # 5) GPU failure detection triggers CPU retry on FFmpeg/encoder errors only
        self.assertTrue(media.is_gpu_section_encode_error("ERROR: ffmpeg exited with code 1", "h264_nvenc"))
        self.assertTrue(media.is_gpu_section_encode_error("Could not open encoder before EOF", "h264_nvenc"))
        self.assertFalse(media.is_gpu_section_encode_error("ERROR: Video unavailable", "h264_nvenc"))


if __name__ == "__main__":
    unittest.main()
