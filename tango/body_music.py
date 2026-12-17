"""Apple Music controls for the body-clips stage: drives the Music app on this Mac through AppleScript.

Sound comes from the Music app itself. Nothing here talks to a cloud service; macOS asks the user once to let
the app that started us control Music (System Settings > Privacy & Security > Automation).
"""
from __future__ import annotations

import subprocess
import sys
import threading
import time

MAC = sys.platform == "darwin"         # Apple Music exists only on the Mac; elsewhere (Windows copy) the box says so
NOT_MAC = "Apple Music control works only on the Mac. Play music from any player on this computer."

_lock = threading.Lock()
_cache = {"t": 0.0, "v": {"running": False}}
SEP = "\x1f"

STATUS = '''
tell application "Music"
  set theState to (player state as text)
  set theSong to ""
  set theArtist to ""
  set theList to ""
  set d to (ASCII character 31)
  try
    set theSong to name of current track
    set theArtist to artist of current track
  end try
  try
    set theList to name of current playlist
  end try
  return theState & d & theSong & d & theArtist & d & theList & d & (sound volume as text) & d & (shuffle enabled as text)
end tell
'''
PLAYLISTS = '''
tell application "Music"
  set out to {}
  repeat with p in (get every playlist)
    try
      if (special kind of p is none) and ((count of tracks of p) > 0) then set end of out to (name of p)
    end try
  end repeat
  set AppleScript's text item delimiters to (ASCII character 31)
  return out as text
end tell
'''
ACTIONS = {
    "open": 'tell application "Music" to launch',
    "playpause": 'tell application "Music" to playpause',
    "next": 'tell application "Music" to next track',
    "previous": 'tell application "Music" to previous track',
    "pause": 'tell application "Music" to pause',
}
WITH_ARG = {
    "playlist": 'on run argv\ntell application "Music" to play playlist (item 1 of argv)\nend run',
    "volume": 'on run argv\ntell application "Music" to set sound volume to ((item 1 of argv) as integer)\nend run',
    "shuffle": 'on run argv\ntell application "Music" to set shuffle enabled to ((item 1 of argv) is "true")\nend run',
}


def running() -> bool:
    return subprocess.run(["pgrep", "-x", "Music"], capture_output=True).returncode == 0


def _osa(script: str, *args: str, timeout: float = 6.0) -> tuple[bool, str]:
    try:
        r = subprocess.run(["osascript", "-", *args], input=script, capture_output=True, text=True, timeout=timeout)
    except subprocess.TimeoutExpired:
        return False, "Music did not answer. If macOS is asking to allow control of Music, click Allow."
    if r.returncode != 0:
        err = r.stderr.strip()
        if "-1743" in err or "Not authori" in err:
            return False, ("macOS has not allowed this app to control Music. Allow it in System Settings > "
                           "Privacy & Security > Automation, then try again.")
        if "-1700" in err or "-1728" in err:
            return False, "Music could not find that playlist."
        return False, err.split("execution error:")[-1].strip()[:200] or "Music refused"
    return True, r.stdout.rstrip("\n")


def status(max_age: float = 1.5) -> dict:
    """Never opens the Music app by itself."""
    if not MAC:
        return {"running": False, "error": NOT_MAC, "unsupported": True}
    if time.time() - _cache["t"] < max_age or not _lock.acquire(blocking=False):
        return _cache["v"]
    try:
        if not running():
            v = {"running": False}
        else:
            ok, out = _osa(STATUS, timeout=4.0)
            p = out.split(SEP) if ok else []
            if ok and len(p) == 6:
                v = {"running": True, "state": p[0], "song": p[1], "artist": p[2], "playlist": p[3],
                     "volume": int(float(p[4] or 0)), "shuffle": p[5] == "true"}
            else:
                v = {"running": True, "error": out if not ok else "unexpected answer from Music"}
        _cache.update(t=time.time(), v=v)
        return v
    finally:
        _lock.release()


def playlists() -> dict:
    if not MAC:
        return {"ok": False, "why": NOT_MAC}
    with _lock:
        ok, out = _osa(PLAYLISTS, timeout=25.0)
    if not ok:
        return {"ok": False, "why": out}
    seen, names = set(), []
    for n in out.split(SEP):
        if n and n not in seen:
            seen.add(n)
            names.append(n)
    return {"ok": True, "playlists": names}


def do(action: str, value: str | None = None) -> dict:
    if not MAC:
        return {"ok": False, "why": NOT_MAC}
    if action == "open":                       # plain launch in the background; needs no permission
        r = subprocess.run(["open", "-g", "-a", "Music"], capture_output=True, text=True, timeout=20)
        _cache["t"] = 0.0
        return {"ok": r.returncode == 0, "why": None if r.returncode == 0 else "The Music app could not be opened."}
    if action in ACTIONS:
        script, args = ACTIONS[action], ()
    elif action in WITH_ARG and value is not None:
        script, args = WITH_ARG[action], (str(value),)
    else:
        return {"ok": False, "why": "unknown action"}
    with _lock:
        ok, out = _osa(script, *args, timeout=20.0)
        _cache["t"] = 0.0
    return {"ok": ok, "why": None if ok else out}
