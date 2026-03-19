# -*- mode: python ; coding: utf-8 -*-
import sys
sys.setrecursionlimit(sys.getrecursionlimit() * 10)

from PyInstaller.utils.hooks import collect_data_files, collect_submodules
import importlib.metadata, pathlib

def _get_metadata_datas():
    # Collect .dist-info directories needed by importlib.metadata at runtime
    pkgs = ['streamlit', 'altair', 'click', 'rich', 'openai',
            'pandas', 'requests', 'typing_extensions', 'packaging',
            'watchdog', 'tornado', 'protobuf', 'pydeck', 'pyarrow',
            'gitpython', 'anthropic']
    result = []
    for pkg in pkgs:
        try:
            dist = importlib.metadata.distribution(pkg)
            meta_path = pathlib.Path(str(dist._path))
            if meta_path.exists():
                result.append((str(meta_path), meta_path.name))
        except Exception:
            pass
    return result

block_cipher = None

excludes = [
    'torch', 'torchvision', 'torchaudio',
    'sentence_transformers',
    'sklearn', 'scikit_learn',
    'scipy',
    'tensorflow', 'keras',
    'matplotlib',
    'notebook', 'ipython', 'IPython',
    'cv2', 'PIL.ImageQt',
    'wx',
]

a = Analysis(
    [r'D:\1_Graduation_design\GitCMGhelper\_launcher.py'],
    pathex=[r'D:\1_Graduation_design\GitCMGhelper'],
    binaries=[],
    datas=[
        (r'D:\1_Graduation_design\GitCMGhelper\mycore', 'mycore'),
        (r'D:\1_Graduation_design\GitCMGhelper\interfaces', 'interfaces'),
    ] + collect_data_files('streamlit')
      + collect_data_files('altair')
      + _get_metadata_datas(),
    hiddenimports=(
        collect_submodules('streamlit')
        + collect_submodules('altair')
        + [
            'mycore', 'mycore.generator', 'mycore.parser', 'mycore.validator',
            'mycore.reviewer', 'mycore.changelog', 'mycore.stats', 'mycore.registry',
            'mycore.reverter', 'mycore.splitter', 'mycore.template_manager',
            'mycore.hook_manager', 'mycore.i18n', 'mycore.cluster',
            'mycore.pr_generator', 'mycore.branch_advisor', 'mycore.qa',
            'mycore.schemas',
            'openai', 'pandas', 'requests', 'anthropic',
            'json', 'pathlib', 'subprocess', 'dataclasses',
            'click', 'rich', 'typer',
        ]
    ),
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=excludes,
    win_no_prefer_redirects=False,
    win_private_assemblies=False,
    cipher=block_cipher,
    noarchive=False,
)

pyz = PYZ(a.pure, a.zipped_data, cipher=block_cipher)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name='GitWorkflowAssistant',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=True,
    disable_windowed_traceback=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
)

coll = COLLECT(
    exe,
    a.binaries,
    a.zipfiles,
    a.datas,
    strip=False,
    upx=False,
    upx_exclude=[],
    name='GitWorkflowAssistant',
)
