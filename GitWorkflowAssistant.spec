# -*- mode: python ; coding: utf-8 -*-
from PyInstaller.utils.hooks import collect_data_files

datas = [('D:\\1_Graduation_design\\GitCMGhelper\\mycore', 'mycore'), ('D:\\1_Graduation_design\\GitCMGhelper\\interfaces', 'interfaces')]
datas += collect_data_files('streamlit')
datas += collect_data_files('altair')


a = Analysis(
    ['D:\\1_Graduation_design\\GitCMGhelper\\_launcher.py'],
    pathex=[],
    binaries=[],
    datas=datas,
    hiddenimports=['mycore', 'mycore.generator', 'mycore.parser', 'mycore.validator', 'mycore.reviewer', 'mycore.changelog', 'mycore.stats', 'mycore.registry', 'mycore.reverter', 'mycore.splitter', 'mycore.template_manager', 'mycore.hook_manager', 'mycore.i18n', 'mycore.cluster', 'mycore.pr_generator', 'mycore.branch_advisor', 'openai', 'altair', 'pandas'],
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
    name='GitWorkflowAssistant',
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
    icon='NONE',
)
coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=True,
    upx_exclude=[],
    name='GitWorkflowAssistant',
)
