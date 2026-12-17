"""Opens Chanel's stage the way Stage.app does on the Mac, for Windows (also works on the Mac).

1. If the stage server is not running, start it hidden (log: logs/stage_app.log), with STAGE_AUTOSTOP=1 so it
   stops by itself when the stage window is closed.
2. Wait until it answers, then open it in its own Chrome app window (Edge if there is no Chrome).
"""
from __future__ import annotations

import os
import shutil
import socket
import subprocess
import sys
import time
import webbrowser
from pathlib import Path

ROOT = Path(__file__).resolve().parent
PORT = 7870
URL = f"http://127.0.0.1:{PORT}/"


def answering() -> bool:
    try:
        socket.create_connection(("127.0.0.1", PORT), timeout=0.5).close()
        return True
    except OSError:
        return False


def start_server() -> None:
    (ROOT / "logs").mkdir(exist_ok=True)
    log = open(ROOT / "logs" / "stage_app.log", "a", encoding="utf-8")
    log.write(f"\n=== {time.strftime('%Y-%m-%d %H:%M:%S')} stage start ===\n")
    log.flush()
    py = Path(sys.executable)
    if py.name.lower() == "pythonw.exe" and (py.parent / "python.exe").exists():
        py = py.parent / "python.exe"            # the server prints to its log, so use the console python, hidden
    env = dict(os.environ, STAGE_AUTOSTOP="1", PYTHONUNBUFFERED="1")
    flags = 0x08000000 if os.name == "nt" else 0  # CREATE_NO_WINDOW: no black console window
    subprocess.Popen([str(py), str(ROOT / "stage.py")], cwd=ROOT, env=env, stdout=log, stderr=subprocess.STDOUT,
                     stdin=subprocess.DEVNULL, creationflags=flags)


def browser() -> list[str] | None:
    if os.name != "nt":
        mac = "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"
        return [mac] if Path(mac).exists() else None
    places = []
    for base in (os.environ.get("ProgramFiles"), os.environ.get("ProgramFiles(x86)"), os.environ.get("LOCALAPPDATA")):
        if base:
            places += [Path(base) / "Google/Chrome/Application/chrome.exe", Path(base) / "Microsoft/Edge/Application/msedge.exe"]
    for p in places:
        if p.exists():
            return [str(p)]
    for name in ("chrome", "msedge"):
        if shutil.which(name):
            return [shutil.which(name)]
    return None


def main() -> None:
    if not answering():
        start_server()
        for _ in range(120):                      # up to a minute: the first start reads every clip
            if answering():
                break
            time.sleep(0.5)
    exe = browser()
    if exe:
        subprocess.Popen(exe + [f"--app={URL}", "--window-size=1470,900"])
    else:
        webbrowser.open(URL)


if __name__ == "__main__":
    main()
