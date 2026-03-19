"""
build_exe.py — PyInstaller 打包脚本
用法：py -3.10 build_exe.py
生成文件在 dist/GitWorkflowAssistant/ 目录下
"""
import subprocess, sys, os
from pathlib import Path

ROOT = Path(__file__).parent.resolve()

# ── 依赖检查 ──────────────────────────────────────────────────────────────────
try:
    import PyInstaller
except ImportError:
    print("[build] Installing PyInstaller...")
    subprocess.check_call([sys.executable, "-m", "pip", "install", "pyinstaller",
                           "-i", "https://pypi.tuna.tsinghua.edu.cn/simple/"])

# ── 入口脚本 ──────────────────────────────────────────────────────────────────
LAUNCHER = ROOT / "_launcher.py"
LAUNCHER.write_text(
    r"""
import sys, os
from pathlib import Path

# ── 定位根目录 ────────────────────────────────────────────────────────────────
# PyInstaller 6.x onedir 模式将数据文件放入 _internal/ 子目录
# sys.executable = dist/GitWorkflowAssistant/GitWorkflowAssistant.exe
# sys._MEIPASS   = dist/GitWorkflowAssistant/_internal  (frozen 时存在)
if getattr(sys, 'frozen', False):
    # _MEIPASS 是 PyInstaller 注入的，指向 _internal/
    internal = Path(sys._MEIPASS).resolve()
else:
    internal = Path(__file__).parent.resolve()

sys.path.insert(0, str(internal))
os.environ.setdefault("PYTHONIOENCODING", "utf-8")
os.environ.setdefault("STREAMLIT_SERVER_HEADLESS", "true")
os.environ.setdefault("STREAMLIT_BROWSER_GATHER_USAGE_STATS", "false")

app_path = internal / "interfaces" / "app.py"

# ── 确认 app.py 存在 ──────────────────────────────────────────────────────────
if not app_path.exists():
    print(f"[ERROR] app.py not found.")
    print(f"  Tried: {app_path}")
    print(f"  _internal contents: {list(internal.iterdir())[:20]}")
    input("Press Enter to exit...")
    sys.exit(1)

# ── 启动 Streamlit ────────────────────────────────────────────────────────────
try:
    import streamlit.web.cli as stcli
    # Write a minimal streamlit config to disable developmentMode
    import tempfile
    st_config_dir = internal / ".streamlit"
    st_config_dir.mkdir(exist_ok=True)
    (st_config_dir / "config.toml").write_text(
        "[global]\ndevelopmentMode = false\n"
        "[server]\nheadless = true\nport = 8501\n"
        "[browser]\ngatherUsageStats = false\n",
        encoding="utf-8",
    )
    os.environ["STREAMLIT_CONFIG_DIR"] = str(st_config_dir)

    sys.argv = [
        "streamlit", "run", str(app_path),
        "--global.developmentMode=false",
    ]
    print(f"[INFO] Starting: {app_path}")
    print(f"[INFO] _internal: {internal}")

    # Auto-open browser after 3 seconds in a background thread
    import threading, webbrowser, time
    def _open_browser():
        time.sleep(3)
        webbrowser.open("http://localhost:8501")
    threading.Thread(target=_open_browser, daemon=True).start()

    stcli.main()
except Exception as e:
    print(f"[ERROR] Failed to start Streamlit: {e}")
    import traceback
    traceback.print_exc()
    input("Press Enter to exit...")
    sys.exit(1)
""",
    encoding="utf-8",
)
print("[build] Launcher written.")

# ── .spec 文件 ────────────────────────────────────────────────────────────────
SPEC = ROOT / "GitWorkflowAssistant.spec"
SEP  = ";" if sys.platform == "win32" else ":"

mycore_src = str(ROOT / "mycore")
iface_src  = str(ROOT / "interfaces")

spec_content = f"""\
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
    [r'{LAUNCHER}'],
    pathex=[r'{ROOT}'],
    binaries=[],
    datas=[
        (r'{mycore_src}', 'mycore'),
        (r'{iface_src}', 'interfaces'),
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
    hooksconfig={{}},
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
"""

SPEC.write_text(spec_content, encoding="utf-8")
print("[build] .spec file written.")

# ── 构建 ──────────────────────────────────────────────────────────────────────
cmd = [sys.executable, "-m", "PyInstaller", "--noconfirm", str(SPEC)]
print("[build] Running PyInstaller...")
result = subprocess.run(cmd, cwd=ROOT)

LAUNCHER.unlink(missing_ok=True)

if result.returncode == 0:
    print("\n" + "="*60)
    print("  Build successful!")
    print(f"  Output: {ROOT / 'dist' / 'GitWorkflowAssistant'}")
    print()
    print("  Run from cmd:")
    print(r"  cd dist\GitWorkflowAssistant")
    print(r"  GitWorkflowAssistant.exe")
    print()
    print("  If it crashes, the window will PAUSE and show the error.")
    print("="*60)
else:
    print("\n[build] Build FAILED.")
    sys.exit(1)
