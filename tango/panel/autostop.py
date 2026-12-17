"""Stop the stage server once no Stage window is open. On only when STAGE_AUTOSTOP=1 (set by Stage.app);
./run_body.sh from a Terminal behaves as before.

Every page holds one open /alive connection. The browser drops it when the window closes, even for hidden or
minimised windows (no page timers are involved). After GRACE seconds with none open (a reload reconnects well
inside that) the server stops itself the same way Ctrl-C would."""
from __future__ import annotations

import asyncio
import os
import signal
import threading
import time

from fastapi import FastAPI
from fastapi.responses import StreamingResponse

GRACE = 12          # s with no window before stopping
FIRST = 120         # s to wait for the first window
TAG = "<script>new EventSource('/alive');</script>"


def enabled() -> bool:
    return os.environ.get("STAGE_AUTOSTOP") == "1"


def add(app: FastAPI) -> None:
    if not enabled():
        return
    state = {"open": 0, "since": time.monotonic(), "seen": False}

    @app.get("/alive")
    async def alive():
        async def beat():
            state["open"] += 1
            state["seen"] = True
            try:
                while True:
                    yield ": here\n\n"
                    await asyncio.sleep(2)
            finally:                              # the window closed
                state["open"] -= 1
                state["since"] = time.monotonic()
        return StreamingResponse(beat(), media_type="text/event-stream", headers={"Cache-Control": "no-store"})

    def watch():
        while True:
            time.sleep(2)
            idle = time.monotonic() - state["since"]
            if state["open"] <= 0 and idle > (GRACE if state["seen"] else FIRST):
                print("[body] Stage window closed: stopping the server", flush=True)
                os.kill(os.getpid(), signal.SIGINT)
                return

    threading.Thread(target=watch, name="stage-autostop", daemon=True).start()
