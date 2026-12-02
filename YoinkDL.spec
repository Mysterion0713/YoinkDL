# -*- mode: python ; coding: utf-8 -*-
from PyInstaller.utils.hooks import collect_all

datas_gui = [('icon.ico', '.'), ('icon.png', '.')]
binaries_gui = []
hiddenimports_gui = ['PIL.Image', 'PIL.ImageTk', 'PIL.ImageDraw', 'PIL._tkinter_finder']
tmp_ret = collect_all('customtkinter')
datas_gui += tmp_ret[0]
binaries_gui += tmp_ret[1]
hiddenimports_gui += tmp_ret[2]

a_gui = Analysis(
    ['yoinkdl.py'],
    pathex=[],
    binaries=binaries_gui,
    datas=datas_gui,
    hiddenimports=hiddenimports_gui,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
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
    upx=True,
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
    hiddenimports=[],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=['tkinter', '_tkinter', 'customtkinter', 'PIL', 'numpy'],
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
    upx=True,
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
    upx=True,
    upx_exclude=[],
    name='YoinkDL',
)
