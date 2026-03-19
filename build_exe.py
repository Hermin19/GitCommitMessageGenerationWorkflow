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

# ── 入口脚本（PyInstaller 需要一个 .py 入口） ─────────────────────────────────
LAUNCHER = ROOT / "_launcher.py"
LAUNCHER.write_text(
    """\
import sys, os
from pathlib import Path

# Make sure mycore is importable
root = Path(__file__).parent.resolve()
sys.path.insert(0, str(root))

os.environ.setdefault("PYTHONIOENCODING", "utf-8")

import streamlit.web.cli as stcli
app_path = str(root / "interfaces" / "app.py")
sys.argv = ["streamlit", "run", app_path, "--server.headless", "true"]
stcli.main()
""",
    encoding="utf-8",
)
print("[build] Launcher written.")

# ── PyInstaller 命令 ──────────────────────────────────────────────────────────
cmd = [
    sys.executable, "-m", "PyInstaller",
    "--noconfirm",
    "--onedir",                      # 目录模式，比 onefile 启动更快
    "--windowed",                    # 不弹黑色 cmd 窗口（Windows）
    "--name", "GitWorkflowAssistant",
    "--icon", "NONE",
    # 需要打包的数据目录
    "--add-data", f"{ROOT / 'mycore'}{os.pathsep}mycore",
    "--add-data", f"{ROOT / 'interfaces'}{os.pathsep}interfaces",
    # Streamlit 静态资源（必须包含，否则 WebUI 空白）
    "--collect-data", "streamlit",
    "--collect-data", "altair",
    # 隐式依赖
    "--hidden-import", "mycore",
    "--hidden-import", "mycore.generator",
    "--hidden-import", "mycore.parser",
    "--hidden-import", "mycore.validator",
    "--hidden-import", "mycore.reviewer",
    "--hidden-import", "mycore.changelog",
    "--hidden-import", "mycore.stats",
    "--hidden-import", "mycore.registry",
    "--hidden-import", "mycore.reverter",
    "--hidden-import", "mycore.splitter",
    "--hidden-import", "mycore.template_manager",
    "--hidden-import", "mycore.hook_manager",
    "--hidden-import", "mycore.i18n",
    "--hidden-import", "mycore.cluster",
    "--hidden-import", "mycore.pr_generator",
    "--hidden-import", "mycore.branch_advisor",
    "--hidden-import", "openai",
    "--hidden-import", "altair",
    "--hidden-import", "pandas",
    str(LAUNCHER),
]

print("[build] Running PyInstaller...")
result = subprocess.run(cmd, cwd=ROOT)

# Cleanup temp launcher
LAUNCHER.unlink(missing_ok=True)

if result.returncode == 0:
    print("\n" + "="*60)
    print("  Build successful!")
    print(f"  Output: {ROOT / 'dist' / 'GitWorkflowAssistant'}")
    print("  Run:    dist/GitWorkflowAssistant/GitWorkflowAssistant.exe")
    print("="*60)
else:
    print("\n[build] Build FAILED. Check output above.")
    sys.exit(1)
