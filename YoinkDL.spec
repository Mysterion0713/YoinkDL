# -*- mode: python ; coding: utf-8 -*-
from PyInstaller.utils.hooks import collect_all

datas_gui = [('icon.ico', '.'), ('icon.png', '.'), ('ui', 'ui')]
binaries_gui = []
hiddenimports_gui = [
    'yoinkdl_shared',
    'yoinkdl_win32',
    'yoinkdl_media',
    'yoinkdl_updater',
    'yoinkdl_core',
    'PIL.Image',
    'PIL.ImageDraw',
    'webview',
    'webview.platforms.winforms',
    'webview.platforms.edgechromium',
    'bottle',
    'clr',
    'pythonnet',
    'clr_loader',
]

for pkg_name in ('webview', 'pythonnet', 'clr_loader'):
    pkg_datas, pkg_bins, pkg_hidden = collect_all(pkg_name)
    datas_gui += pkg_datas
    binaries_gui += pkg_bins
    hiddenimports_gui += pkg_hidden

a_gui = Analysis(
    ['yoinkdl.py'],
    pathex=[],
    binaries=binaries_gui,
    datas=datas_gui,
    hiddenimports=hiddenimports_gui,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[
        'customtkinter',
        'tkinter',
        '_tkinter',
        'PIL.ImageTk',
        'PIL._tkinter_finder',
        'numpy',
        'matplotlib',
        'scipy',
        'PyQt5',
        'PyQt6',
        'PySide2',
        'PySide6',
        'wx',
        'gi',
        'cefpython3',
    ],
    noarchive=False,
    optimize=0,
)
pyz_gui = PYZ(a_gui.pure)

exe_gui = EXE(
    pyz_gui,
    a_gui.scripts,
    [],
    exclude_binaries=True,
    name='YoinkDL',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon=['icon.ico'],
)

a_host = Analysis(
    ['yoinkdl_host.py'],
    pathex=[],
    binaries=[],
    datas=[],
    hiddenimports=['yoinkdl_shared', 'yoinkdl_win32'],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[
        'tkinter',
        '_tkinter',
        'customtkinter',
        'webview',
        'pythonnet',
        'clr_loader',
        'bottle',
        'PIL',
        'numpy',
    ],
    noarchive=False,
    optimize=0,
)
pyz_host = PYZ(a_host.pure)

exe_host = EXE(
    pyz_host,
    a_host.scripts,
    [],
    exclude_binaries=True,
    name='yoinkdl_host',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=True,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon=['icon.ico'],
)

coll = COLLECT(
    exe_gui,
    a_gui.binaries,
    a_gui.datas,
    exe_host,
    a_host.binaries,
    a_host.datas,
    strip=False,
    upx=False,
    upx_exclude=[],
    name='YoinkDL',
)
