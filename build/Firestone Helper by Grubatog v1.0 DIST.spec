# -*- mode: python ; coding: utf-8 -*-
from PyInstaller.utils.hooks import collect_all

datas = [('C:\\Users\\banjo\\Desktop\\firestone\\templates', 'templates'), ('C:\\Users\\banjo\\Desktop\\firestone\\icon.ico', '.'), ('C:\\Users\\banjo\\Desktop\\firestone\\icon_512.png', '.'), ('C:\\Users\\banjo\\Desktop\\firestone\\build\\dist_bundle\\settings.json', '.'), ('C:\\Users\\banjo\\Desktop\\firestone\\build\\dist_bundle\\dist_edition.txt', '.')]
binaries = []
hiddenimports = ['winrt.windows.graphics.imaging', 'winrt.windows.media.ocr', 'winrt.windows.storage.streams', 'winrt.windows.foundation', 'winrt.windows.globalization']
tmp_ret = collect_all('winrt')
datas += tmp_ret[0]; binaries += tmp_ret[1]; hiddenimports += tmp_ret[2]


a = Analysis(
    ['C:\\Users\\banjo\\Desktop\\firestone\\app\\main.py'],
    pathex=[],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    noarchive=False,
    optimize=0,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name='Firestone Helper by Grubatog v1.06 DIST',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    upx_exclude=[],
    runtime_tmpdir=None,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon=['C:\\Users\\banjo\\Desktop\\firestone\\icon.ico'],
)
