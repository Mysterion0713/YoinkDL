from __future__ import annotations

import ast
import os
import re
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

BACKEND_MODULES = (
    "yoinkdl_shared.py",
    "yoinkdl_win32.py",
    "yoinkdl_media.py",
    "yoinkdl_updater.py",
    "yoinkdl_core.py",
    "yoinkdl_host.py",
)


def _extract_imports(tree: ast.AST) -> set[str]:
    mods: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                mods.add(alias.name.split(".")[0])
        elif isinstance(node, ast.ImportFrom) and node.module:
            mods.add(node.module.split(".")[0])
    return mods


class TestArchitectureCleanliness(unittest.TestCase):
    def test_utf8_no_bom_all_source_files(self) -> None:
        files = list(BACKEND_MODULES) + [
            "yoinkdl.py",
            "pack_releases.py",
            "ui/index.html",
            "ui/style.css",
            "ui/app.js",
            "browser_extension/manifest.json",
            "browser_extension/popup.html",
        ]
        for rel in files:
            raw = (ROOT / rel).read_bytes()
            self.assertFalse(raw.startswith(b"\xef\xbb\xbf"), f"UTF-8 BOM found in {rel}")
            raw.decode("utf-8")

    def test_zero_gui_imports_in_backend_and_zero_tkinter_project_wide(self) -> None:
        for rel in BACKEND_MODULES:
            tree = ast.parse((ROOT / rel).read_text(encoding="utf-8"), rel)
            imps = _extract_imports(tree)
            for forbidden in ("tkinter", "_tkinter", "customtkinter", "webview"):
                self.assertNotIn(forbidden, imps, f"Forbidden import {forbidden!r} in {rel}")
            if rel in ("yoinkdl_shared.py", "yoinkdl_host.py"):
                self.assertNotIn("PIL", imps, f"Forbidden PIL import in {rel}")

        shell_tree = ast.parse((ROOT / "yoinkdl.py").read_text(encoding="utf-8"), "yoinkdl.py")
        shell_imps = _extract_imports(shell_tree)
        for forbidden in ("tkinter", "_tkinter", "customtkinter"):
            self.assertNotIn(forbidden, shell_imps, f"Forbidden legacy Tk import {forbidden!r} in yoinkdl.py")

    def test_zero_duplicate_functions_across_modules(self) -> None:
        seen: dict[str, str] = {}
        for rel in BACKEND_MODULES:
            tree = ast.parse((ROOT / rel).read_text(encoding="utf-8"), rel)
            for node in tree.body:
                if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                    self.assertNotIn(
                        node.name,
                        seen,
                        f"Duplicate top-level definition {node.name!r} in {rel} and {seen.get(node.name)}",
                    )
                    seen[node.name] = rel
                    if isinstance(node, ast.ClassDef):
                        m_seen: set[str] = set()
                        for m in node.body:
                            if isinstance(m, (ast.FunctionDef, ast.AsyncFunctionDef)):
                                self.assertNotIn(m.name, m_seen, f"Duplicate method {node.name}.{m.name} in {rel}")
                                m_seen.add(m.name)

    def test_frontend_dom_ids_and_bridge_api_contract(self) -> None:
        import yoinkdl

        html_text = (ROOT / "ui/index.html").read_text(encoding="utf-8")
        js_text = (ROOT / "ui/app.js").read_text(encoding="utf-8")

        html_ids = set(re.findall(r'\bid="([^"]+)"', html_text))
        js_ids = set(re.findall(r'\$\("([^"]+)"\)', js_text))
        missing_ids = js_ids - html_ids
        self.assertEqual(missing_ids, set(), f"Missing DOM IDs referenced by app.js: {sorted(missing_ids)}")

        api_methods = {
            name for name in dir(yoinkdl.YoinkBridgeApi)
            if not name.startswith("_") and callable(getattr(yoinkdl.YoinkBridgeApi, name))
        }
        js_calls = set(re.findall(r'callApi\(\s*"([^"]+)"', js_text))
        missing_api = js_calls - api_methods
        self.assertEqual(missing_api, set(), f"Missing YoinkBridgeApi methods: {sorted(missing_api)}")

    @unittest.skipUnless(sys.platform == "win32", "Windows NTFS Zone.Identifier ADS test")
    def test_zone_identifier_stripping_scoped_to_three_runtime_subdirs(self) -> None:
        import yoinkdl

        self.assertEqual(
            set(yoinkdl.TARGET_MOTW_SUBDIRS),
            {
                ("pythonnet", "runtime"),
                ("clr_loader", "ffi", "dlls"),
                ("webview", "lib"),
            },
        )

        motw_payload = "[ZoneTransfer]\r\nZoneId=3\r\n"

        def _attach_motw(fp: Path) -> None:
            with open(f"{fp}:Zone.Identifier", "w", encoding="utf-8") as fh:
                fh.write(motw_payload)

        def _has_motw(fp: Path) -> bool:
            return os.path.exists(f"{fp}:Zone.Identifier")

        with tempfile.TemporaryDirectory(prefix="yoinkdl_motw_") as tmp:
            fake_internal = Path(tmp) / "Програми" / "YoinkDL" / "_internal"
            target_dlls = [
                fake_internal / "pythonnet" / "runtime" / "Python.Runtime.dll",
                fake_internal / "clr_loader" / "ffi" / "dlls" / "amd64" / "ClrLoader.dll",
                fake_internal / "webview" / "lib" / "Microsoft.Web.WebView2.WinForms.dll",
                fake_internal / "webview" / "lib" / "Microsoft.Web.WebView2.Core.dll",
                fake_internal / "webview" / "lib" / "runtimes" / "win-x64" / "native" / "WebView2Loader.dll",
            ]
            untouched_dlls = [
                fake_internal / "python312.dll",
                fake_internal / "other_pkg" / "avcodec-62.dll",
            ]

            for fp in target_dlls + untouched_dlls:
                fp.parent.mkdir(parents=True, exist_ok=True)
                fp.write_bytes(b"MZ_TEST_DLL")
                _attach_motw(fp)
                self.assertTrue(_has_motw(fp), f"Failed to attach Zone.Identifier to {fp}")

            # 1) Strip strictly inside the 3 runtime subdirs of _internal
            yoinkdl._strip_zone_identifier_tree(fake_internal)
            for fp in target_dlls:
                self.assertFalse(_has_motw(fp), f"Zone.Identifier was NOT stripped from {fp}")
            for fp in untouched_dlls:
                self.assertTrue(_has_motw(fp), f"Unrelated DLL outside 3 subdirs was touched: {fp}")

            # 2) Verify YoinkDL_rt incremental sync also strips Zone.Identifier (including pre-existing target DLLs)
            fake_rt = Path(tmp) / "YoinkDL_rt"
            dst_wv = fake_rt / "webview" / "lib"
            yoinkdl._sync_dir_incremental(fake_internal / "webview" / "lib", dst_wv)
            synced_winforms = dst_wv / "Microsoft.Web.WebView2.WinForms.dll"
            self.assertTrue(synced_winforms.is_file())
            self.assertFalse(_has_motw(synced_winforms))

            # Re-attach MOTW on already-synced file (same size & mtime) and verify incremental sync strips it
            _attach_motw(synced_winforms)
            self.assertTrue(_has_motw(synced_winforms))
            yoinkdl._sync_dir_incremental(fake_internal / "webview" / "lib", dst_wv)
            self.assertFalse(_has_motw(synced_winforms), "Incremental sync left Zone.Identifier on YoinkDL_rt DLL")


if __name__ == "__main__":
    unittest.main()
