"""python -m app  ->  starts the server at http://localhost:8000 and opens the browser."""
import os
import socket
import sys
import threading
import time
import webbrowser

if sys.stdout is None or sys.stderr is None:   # when running with pythonw (no console), write output to a file
    _log_dir = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data")
    os.makedirs(_log_dir, exist_ok=True)
    sys.stdout = sys.stderr = open(os.path.join(_log_dir, "server.log"), "a", encoding="utf-8", buffering=1)

HOST = "127.0.0.1"
PORT = int(os.environ.get("ARAC_PORT", "8000"))
URL = f"http://localhost:{PORT}"


def port_busy() -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.settimeout(0.5)
        return s.connect_ex((HOST, PORT)) == 0


def open_browser_later():
    for _ in range(60):
        time.sleep(0.5)
        if port_busy():
            webbrowser.open(URL)
            return


def main():
    if port_busy():
        print(f"Panel zaten calisiyor gibi gorunuyor: {URL}")
        webbrowser.open(URL)
        return 0
    if os.environ.get("ARAC_NO_BROWSER") != "1":
        threading.Thread(target=open_browser_later, daemon=True).start()
    import uvicorn
    print(f"\n  FileKnife calisiyor:  {URL}\n  Kapatmak icin bu pencereyi kapatin veya Ctrl+C\n")
    uvicorn.run("app.main:app", host=HOST, port=PORT, log_level="warning", timeout_keep_alive=30)
    return 0


if __name__ == "__main__":
    sys.exit(main())
