# -*- mode: python ; coding: utf-8 -*-
import os

# PyInstaller 注入 SPEC：spec 所在目录为项目根
_spec_dir = os.path.dirname(os.path.abspath(SPEC))


def _collect_dir_as_datas(rel_folder):
    """将 rel_folder 下所有文件加入 datas，保持相对目录结构。"""
    base = os.path.join(_spec_dir, rel_folder)
    out = []
    if not os.path.isdir(base):
        return out
    for walk_root, _, files in os.walk(base):
        for fn in files:
            src = os.path.join(walk_root, fn)
            rel = os.path.relpath(src, _spec_dir)
            dest_dir = os.path.dirname(rel).replace('\\', '/')
            out.append((src, dest_dir))
    return out


_strategy_datas = _collect_dir_as_datas('strategy_encapsulations')

a = Analysis(
    ['main_window.py'],
    pathex=[],
    binaries=[],
    datas=_strategy_datas
    + [
        ('jammers_config.json', '.'),
        ('targeting_strategies.json', '.'),
        ('jamming_strategies.json', '.'),
        ('input.json', '.'),
        ('radar_ctl/radar_code1', 'radar_ctl/radar_code1'),
        ('radar_ctl/radar_code2', 'radar_ctl/radar_code2'),
    ],
    hiddenimports=['paho.mqtt.client', 'paho.mqtt'],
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
    [],
    exclude_binaries=True,
    name='out_jammer_control',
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
)
coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=True,
    upx_exclude=[],
    name='out_jammer_control',
)
