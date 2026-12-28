"""Double-click launcher. Use the active Python installation and its Qt libraries."""

import ctypes
import os
from pathlib import Path
import sys
import traceback

ROOT = Path(__file__).resolve().parent
os.chdir(ROOT)
sys.path.insert(0, str(ROOT))
qt = Path(sys.prefix) / "Library"
if (qt / "plugins/platforms/qwindows.dll").is_file():
    os.environ["PATH"] = str(qt / "bin") + os.pathsep + os.environ.get("PATH", "")
    os.environ.setdefault("QT_QPA_PLATFORM_PLUGIN_PATH", str(qt / "plugins/platforms"))

try:
    from coach_ui import main

    sys.exit(main())
except Exception:
    (ROOT / "logs").mkdir(exist_ok=True)
    log = ROOT / "logs/coach-start.log"
    log.write_text(traceback.format_exc(), encoding="utf8")
    ctypes.windll.user32.MessageBoxW(None, "启动失败，请查看 " + str(log), "FM27 助理教练", 16)
