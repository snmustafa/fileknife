"""Windows File Explorer > right-click / Send To > "Convert with FileKnife" runs this file (no console window)."""
import os
import sys

BASE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, BASE)
os.chdir(BASE)
if sys.stdout is None or sys.stderr is None:
    os.makedirs(os.path.join(BASE, "data"), exist_ok=True)
    sys.stdout = sys.stderr = open(os.path.join(BASE, "data", "panel.log"), "a", encoding="utf-8", buffering=1)

from app.shell import log, main, message_box  # noqa: E402

try:
    sys.exit(main(sys.argv[1:]))
except SystemExit:
    raise
except Exception as e:  # noqa: BLE001
    import traceback
    log(traceback.format_exc())
    message_box(f"Beklenmeyen hata: {e}\n\nAyrıntılar: data\\panel.log", icon=0x10)
