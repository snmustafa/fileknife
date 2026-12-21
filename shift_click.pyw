"""FileKnife Shift + click listener (starts without a console when you sign in to Windows).

Opens the conversion panel when you click a file in File Explorer while holding Shift. Details: app/shift_click.py
"""
import os
import sys

BASE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, BASE)
os.chdir(BASE)
if sys.stdout is None or sys.stderr is None:
    os.makedirs(os.path.join(BASE, "data"), exist_ok=True)
    sys.stdout = sys.stderr = open(os.path.join(BASE, "data", "shift_click.log"), "a", encoding="utf-8", buffering=1)

from app.shift_click import log, main  # noqa: E402

try:
    sys.exit(main(sys.argv[1:]))
except SystemExit:
    raise
except Exception:  # noqa: BLE001
    import traceback
    log(traceback.format_exc())
