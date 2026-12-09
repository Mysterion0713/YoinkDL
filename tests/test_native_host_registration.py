from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import pack_releases
import yoinkdl_win32 as w32


REPO_ROOT = Path(__file__).resolve().parent.parent


class _FakeRegKey:
    def __enter__(self) -> "_FakeRegKey":
        return self

    def __exit__(self, *args) -> None:
        return None


class TestNativeHostRegistration(unittest.TestCase):
    def test_frozen_missing_host_exe_raises_and_never_creates_dev_cmd(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            app_dir = Path(tmp) / "Програми" / "YoinkDL"
            app_dir.mkdir(parents=True)
            fake_exe = app_dir / "YoinkDL.exe"
            fake_exe.write_bytes(b"MZ")

            with mock.patch.object(w32, "get_app_dir", return_value=app_dir), \
                 mock.patch.object(sys, "frozen", True, create=True), \
                 mock.patch.object(sys, "executable", str(fake_exe)):
                with self.assertRaises(FileNotFoundError):
                    w32.resolve_native_host_executable()
                self.assertFalse((app_dir / "yoinkdl_host_dev.cmd").exists())

                ok, msg, _mpath = w32.register_native_host_hkcu()
                self.assertFalse(ok)
                self.assertIn("yoinkdl_host.exe", msg)
                self.assertFalse((app_dir / "yoinkdl_host_dev.cmd").exists())
                self.assertFalse((app_dir / "yoinkdl_native_host.json").exists())

    @unittest.skipUnless(sys.platform == "win32", "Windows-only registry test")
    def test_frozen_status_rejects_broken_dev_cmd_and_auto_sync_heals_after_update(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            app_dir = Path(tmp) / "Програми" / "YoinkDL"
            app_dir.mkdir(parents=True)
            fake_exe = app_dir / "YoinkDL.exe"
            fake_exe.write_bytes(b"MZ")
            stale_cmd = app_dir / "yoinkdl_host_dev.cmd"
            stale_cmd.write_text('@echo off\r\n"YoinkDL.exe" "yoinkdl_host.py" %*\r\n', encoding="utf-8")
            manifest = app_dir / "yoinkdl_native_host.json"
            manifest.write_text(
                json.dumps({"name": "com.yoinkdl.host", "path": str(stale_cmd), "type": "stdio"}),
                encoding="utf-8",
            )

            reg_store: dict[str, str] = {k: str(manifest) for k in w32.NATIVE_HOST_REGISTRY_KEYS}

            def _fake_open_key(_root, subkey):
                if subkey not in reg_store:
                    raise FileNotFoundError(subkey)
                k = _FakeRegKey()
                k.subkey = subkey  # type: ignore[attr-defined]
                return k

            def _fake_create_key(_root, subkey):
                k = _FakeRegKey()
                k.subkey = subkey  # type: ignore[attr-defined]
                return k

            def _fake_query_val(key_obj, _name):
                return (reg_store[key_obj.subkey], 1)

            def _fake_set_val(key_obj, _name, _res, _typ, val):
                reg_store[key_obj.subkey] = str(val)

            logs: list[tuple[str, str]] = []
            with mock.patch.object(w32, "get_app_dir", return_value=app_dir), \
                 mock.patch.object(sys, "frozen", True, create=True), \
                 mock.patch.object(sys, "executable", str(fake_exe)), \
                 mock.patch.object(w32.winreg, "OpenKey", side_effect=_fake_open_key), \
                 mock.patch.object(w32.winreg, "CreateKey", side_effect=_fake_create_key), \
                 mock.patch.object(w32.winreg, "QueryValueEx", side_effect=_fake_query_val), \
                 mock.patch.object(w32.winreg, "SetValueEx", side_effect=_fake_set_val):
                # 1) While yoinkdl_host.exe is missing, status MUST report False and auto-sync MUST NOT overwrite
                ok_st, msg_st = w32.get_native_host_registration_status()
                self.assertFalse(ok_st)
                self.assertIn("yoinkdl_host.exe", msg_st)

                synced_missing = w32.auto_sync_native_host_if_registered(
                    debug_log_fn=lambda stage, detail: logs.append((stage, detail))
                )
                self.assertFalse(synced_missing)
                self.assertTrue(any("yoinkdl_host.exe" in d for _, d in logs))

                # 2) After auto-update restores yoinkdl_host.exe, auto-sync heals manifest & removes stale .cmd
                host_exe = app_dir / "yoinkdl_host.exe"
                host_exe.write_bytes(b"MZ")

                synced_healed = w32.auto_sync_native_host_if_registered(
                    debug_log_fn=lambda stage, detail: logs.append((stage, detail))
                )
                self.assertTrue(synced_healed)
                updated = json.loads(manifest.read_text(encoding="utf-8"))
                self.assertEqual(Path(updated["path"]).resolve(), host_exe.resolve())
                self.assertFalse(stale_cmd.exists())

                ok_healed, msg_healed = w32.get_native_host_registration_status()
                self.assertTrue(ok_healed)
                self.assertIn("yoinkdl_host.exe", msg_healed)

    def test_dev_mode_creates_utf8_silent_cmd_on_cyrillic_path_and_requires_host_py(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            app_dir = Path(tmp) / "Тест_Програми" / "YoinkDL"
            app_dir.mkdir(parents=True)

            with mock.patch.object(w32, "get_app_dir", return_value=app_dir), \
                 mock.patch.object(sys, "frozen", False, create=True):
                # Missing yoinkdl_host.py must raise
                with self.assertRaises(FileNotFoundError):
                    w32.resolve_native_host_executable()

                # Present yoinkdl_host.py generates silent UTF-8 cmd wrapper
                host_py = app_dir / "yoinkdl_host.py"
                host_py.write_text("# stub\n", encoding="utf-8")
                cmd_path = w32.resolve_native_host_executable()
                self.assertEqual(cmd_path.name, "yoinkdl_host_dev.cmd")
                content = cmd_path.read_text(encoding="utf-8")
                self.assertIn("@echo off", content)
                self.assertIn("chcp 65001 >nul 2>&1", content)
                self.assertIn(str(host_py.resolve()), content)

    def test_spec_disables_upx_and_packager_requires_host_exe(self) -> None:
        spec_text = (REPO_ROOT / "YoinkDL.spec").read_text(encoding="utf-8")
        self.assertNotIn("upx=True", spec_text)
        self.assertIn("upx=False", spec_text)

        with tempfile.TemporaryDirectory() as tmp:
            tmp_p = Path(tmp)
            fake_dist = tmp_p / "dist_no_host"
            (fake_dist / "_internal" / "ui").mkdir(parents=True)
            (fake_dist / "YoinkDL.exe").write_bytes(b"MZ")
            (fake_dist / "_internal" / "ui" / "index.html").write_text("<html></html>", encoding="utf-8")

            with self.assertRaises(RuntimeError) as ctx_upd:
                pack_releases.build_update_zip(fake_dist, tmp_p / "upd.zip")
            self.assertIn("yoinkdl_host.exe", str(ctx_upd.exception))

            with self.assertRaises(RuntimeError) as ctx_port:
                pack_releases.build_portable_zip(fake_dist, tmp_p / "port.zip")
            self.assertIn("yoinkdl_host.exe", str(ctx_port.exception))


if __name__ == "__main__":
    unittest.main()
