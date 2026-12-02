from __future__ import annotations

import ast
import re
import sys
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


if __name__ == "__main__":
    unittest.main()
