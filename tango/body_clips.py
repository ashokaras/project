"""Body-clips mode: plays pre-made body clips, switching only at switch-over frames.

Start with ./run_body.sh  (= python -m tango.app --mode body). Loads NO brain, voice or GPU model.

Girls and dresses come from assets/body_models/models.json (ours). Clips come from the clip lists that file
points at (logs/body/samples/index.json belongs to the body-only chat: read only, re-read while running).
A clip is played only from its 'from' state and leaves the picture on its 'to' state.
Clips are kept in memory as JPEG frames (about 30 MB per 8 s clip), so playing costs nothing per frame.
"""
from __future__ import annotations

import collections
import glob
import json
import random
import re
import threading
import time
from pathlib import Path

import cv2
import numpy as np

ROOT = Path(__file__).resolve().parent.parent
MANIFEST = ROOT / "assets" / "body_models" / "models.json"
FORBIDDEN = (ROOT / "logs" / "body" / "start").resolve()      # whole pictures with faces: never served
GROUPS = {"base": "base", "filler": "fillers", "fillers": "fillers", "reaction": "reactions",
          "reactions": "reactions", "phone": "stints", "stint": "stints", "stints": "stints", "nails": "stints",
          "music": "music"}
# Stint timings when models.json "stints" has nothing for a pose (seconds).
STINT_DEFAULT = {"every_min_s": 1200, "every_max_s": 1800, "length_min_s": 60, "length_max_s": 180}


def safe_path(rel: str) -> Path | None:
    """Project-relative path -> absolute, or None if it leaves the project or enters the forbidden folder."""
    try:
        p = (ROOT / rel).resolve()
    except Exception:  # noqa: BLE001
        return None
    if ROOT.resolve() not in p.parents or p == FORBIDDEN or FORBIDDEN in p.parents:
        return None
    return p


# ---------------------------------------------------------------- manifest

class Manifest:
    def __init__(self, path: Path = MANIFEST):
        self.path = path
        self._lock = threading.Lock()
        self.data = json.loads(path.read_text())

    @property
    def settings(self) -> dict:
        return self.data.get("settings", {})

    def girl(self, gid: str) -> dict | None:
        return next((g for g in self.data["girls"] if g["id"] == gid), None)

    def outfits(self, g: dict) -> list[dict]:
        """[{no, outfit, picture(rel path)}]; the body girl's come from her approved list (read each time)."""
        out = []
        if g.get("outfits_from"):
            p = safe_path(g["outfits_from"])
            try:
                for o in json.loads(p.read_text()):
                    out.append({"no": int(o["no"]), "outfit": o.get("outfit", ""),
                                "picture": f"{g['pictures_dir']}/{o['file']}"})
            except Exception as e:  # noqa: BLE001
                print(f"[body] cannot read {g['outfits_from']}: {e}", flush=True)
        for o in g.get("outfits", []):
            out.append({"no": int(o["no"]), "outfit": o.get("outfit", ""), "picture": o["picture"]})
        return out

    def clip_lists(self, g: dict) -> dict[int, Path]:
        """outfit number -> clip list file, for every list that exists."""
        found: dict[int, Path] = {}
        for pat in g.get("clip_lists", []):
            for f in sorted(glob.glob(str(ROOT / pat))):
                if "_before" in Path(f).name:          # kept copies of older lists ('index_12_before_rename.json')
                    continue
                try:
                    no = int(json.loads(Path(f).read_text())["model"]["outfit_no"])
                except Exception:  # noqa: BLE001
                    continue
                found.setdefault(no, Path(f))
        return found

    def clip_counts(self, g: dict) -> dict[int, dict]:
        res = {}
        for no, f in self.clip_lists(g).items():
            try:
                clips = json.loads(f.read_text()).get("clips", [])
            except Exception:  # noqa: BLE001
                clips = []
            res[no] = {"clips": len(clips), "ready": any(GROUPS.get(c.get("group")) == "base" and c.get("from") == c.get("to") == "lap"
                                                   for c in clips)}
        return res

    def set_name(self, gid: str, name: str) -> bool:
        with self._lock:
            g = self.girl(gid)
            if g is None:
                return False
            g["name"] = name.strip()[:40]
            self.path.write_text(json.dumps(self.data, indent=1, ensure_ascii=False) + "\n")
            return True


# ---------------------------------------------------------------- clips

FAMILY_WORDS = [("heart", "heart"), ("hair", "hair"), ("mobile", "phone"), ("phone", "phone"), ("selfie", "phone"),
                ("wave", "wave"), ("clap", "clap"), ("thumb", "thumbs"), ("finger up", "finger"), ("namaste", "namaste"),
                ("kiss", "kiss"), ("sway", "sway"), ("resting", "sway"), ("rest", "sway"), ("stretch", "stretch"),
                ("strap", "strap"), ("necklace", "necklace"), ("bracelet", "bracelet"), ("leg", "legs")]


def family_of(action: str, cid: str) -> str:
    """'heart with both hands' / 'finger heart' -> heart; 'mobile scroll' -> phone; 'hair twirl' -> hair."""
    for text in (action.lower(), cid.lower().replace("_", " ")):
        for word, fam in FAMILY_WORDS:
            if word in text:
                return fam
    m = re.search(r"[a-z]+", action.lower()) or re.search(r"[a-z]+", cid.lower())
    return m.group(0) if m else cid


def clip_extra(cid: str, action: str) -> tuple[str, list[str]]:
    """'03_centre_heart_a' + 'heart with both hands' -> ('03', ['centre']): the clip's number (as the user knows it)
    and the words of the file name the action does not already say. Dropped: version letters, try / seed numbers
    (s1, s2), and history ('..._redo_of_42' -> nothing after 'redo')."""
    m = re.match(r"(\d+)[_\- ]*(.*)", cid)
    no, rest = (m.group(1), m.group(2)) if m else ("", cid)
    no = no.lstrip("0").zfill(2) if no else no          # '003' (14 Dec file names) -> '03', as the user knows it
    # also never shown: the dress the file is for ('78_dress_15_wave') and small joining words ('..._out_and_pause')
    said = set(re.findall(r"[a-z]+", action.lower())) | {"ltx", "loop", "v", "try", "dress", "no", "frames",
                                                          "stint", "source", "phone", "selfie", "armrest", "s",
                                                          "end", "part", "redo", "and", "the", "to", "a", "with",
                                                          "of", "on", "in", "at", "up", "for", "her", "by", "from"}
    words = []
    for w in re.split(r"[_\- ]+", rest.lower()):
        if w in ("redo", "rework", "of"):
            break
        if w and w not in said and not re.fullmatch(r"[a-z]|\d+|s\d+", w):
            words.append(w)
    if len(words) > 2:      # a whole other name ('59_clap_on_the_beat_fast' renamed 'quick happy claps'): old history
        words = []
    return no, words


def clip_label(cid: str, action: str, drop: set[str] = frozenset()) -> tuple[str, str]:
    no, extra = clip_extra(cid, action)
    extra = [w for w in extra if w not in drop]
    return no, action + (" · " + " ".join(extra) if extra else "")


def bare_name(cid: str, file: str) -> str:
    """'003_d18_pink_knit_centre_heart_a' in folder 'd18_pink_knit' -> '003_centre_heart_a': the dress part of the
    file name (14 Dec layout logs/body/samples/approved/<dress>/NNN_<dress>_<action>.mp4) says nothing about the clip."""
    folder = Path(file).parent.name
    m = re.match(r"(\d+)_(.*)", cid)
    if m and folder and m.group(2).startswith(folder + "_"):
        return m.group(1) + "_" + m.group(2)[len(folder) + 1:]
    return cid


class BodyClip:
    def __init__(self, cid, entry, jpegs, fps, size, stamp):
        self.id = cid
        self.bare = bare_name(cid, entry.get("file", ""))
        self.action = entry.get("action") or cid
        self.group = GROUPS.get(entry.get("group"), entry.get("group") or "other")
        self.frm, self.to = entry.get("from", "lap"), entry.get("to", "lap")
        self.note = entry.get("note", "")
        # ONCE A DAY (user, 13 Dec: "Only once in a day"): never in the normal mix; the app itself plays it at most once
        # a calendar day, inside a stint. Marked by "once_a_day": true in the clip list, or the words in its note.
        self.once_a_day = bool(entry.get("once_a_day")) or bool(re.search(r"once (a|in a) day", self.note.lower()))
        # family = the kind of action (heart, hair, phone ...): its versions share one drop-down on the stage.
        # The clip list may name it ("family"); otherwise it is read from the action words, then the file name.
        self.family = str(entry.get("family") or family_of(self.action, self.bare)).lower()
        self.no, self.label = clip_label(self.bare, self.action)
        self.jpegs, self.fps, self.size, self.stamp = jpegs, fps, size, stamp
        self.seconds = round(len(jpegs) / fps, 1)

    def info(self) -> dict:
        return {"id": self.id, "action": self.action, "group": self.group, "from": self.frm, "to": self.to,
                "seconds": self.seconds, "note": self.note, "family": self.family,
                "no": self.no, "label": self.label, "once_a_day": self.once_a_day}


class ClipStore:
    """The clips of one girl in one dress. refresh() re-reads the list and (re)loads changed files."""

    def __init__(self, list_path: Path, quality: int = 90):
        self.list_path, self.quality = list_path, quality
        self.clips: dict[str, BodyClip] = {}
        self.order: list[str] = []
        self.size = None            # (w, h) of the first clip; later clips are fitted to it
        self.fps = 24.0
        self.rest = "lap"
        self.problems: list[str] = []
        self.loading = True
        self._list_stamp = None
        self._lock = threading.Lock()

    def _read(self, path: Path):
        cap = cv2.VideoCapture(str(path))
        fps = cap.get(cv2.CAP_PROP_FPS) or 24.0
        jpegs = []
        enc = [cv2.IMWRITE_JPEG_QUALITY, self.quality]
        while True:
            ok, f = cap.read()
            if not ok:
                break
            if self.size is None:
                self.size = (f.shape[1], f.shape[0])
            elif (f.shape[1], f.shape[0]) != self.size:
                f = cv2.resize(f, self.size, interpolation=cv2.INTER_AREA)
            jpegs.append(cv2.imencode(".jpg", f, enc)[1].tobytes())
        cap.release()
        return jpegs, fps

    def refresh(self, on_first_base=None) -> bool:
        """Returns True if anything changed."""
        try:
            lst = json.loads(self.list_path.read_text())
        except Exception as e:  # noqa: BLE001  (list being rewritten: keep what we have, try again later)
            self.problems = [f"clip list unreadable: {e}"]
            return False
        entries = lst.get("clips", [])
        entries.sort(key=lambda e: GROUPS.get(e.get("group")) != "base")      # base first: she can start sooner
        changed, problems, seen = False, [], []
        for e in entries:
            p = safe_path(e.get("file", ""))
            cid = Path(e.get("file", "x")).stem
            if p is None or not p.exists():
                problems.append(f"{cid}: file missing or not allowed")
                continue
            st = p.stat()
            stamp = (st.st_mtime, st.st_size, json.dumps(e, sort_keys=True))
            seen.append(cid)
            old = self.clips.get(cid)
            if old is not None and old.stamp == stamp:
                continue
            if time.time() - st.st_mtime < 3:          # may still be being written
                continue
            if old is not None and old.stamp[:2] == stamp[:2]:
                jpegs, fps = old.jpegs, old.fps         # only the list entry changed
            else:
                jpegs, fps = self._read(p)
            if len(jpegs) < 12:
                problems.append(f"{cid}: could not be read")
                continue
            with self._lock:
                self.clips[cid] = BodyClip(cid, e, jpegs, fps, self.size, stamp)
                # resting pose = where her sway clips start and end (a stint's own base clips, lap > armrest, do not count)
                c0 = self.clips[cid]
                if c0.group == "base" and c0.frm == c0.to and \
                        sum(c.group == "base" and c.frm == c.to for c in self.clips.values()) == 1:
                    self.fps, self.rest = fps, c0.frm
                elif c0.group == "base" and c0.frm == c0.to == "lap":
                    self.rest = "lap"
            changed = True
            if on_first_base and self.clips[cid].group == "base" and self.clips[cid].frm == self.clips[cid].to:
                on_first_base()
                on_first_base = None
        with self._lock:
            for cid in [c for c in self.clips if c not in seen]:      # superseded clips leave the list
                del self.clips[cid]
                changed = True
            self.order = [c for c in seen if c in self.clips]
            # file-name words that EVERY version of a family shares ('burgundy iphone') tell nothing apart: drop them
            fams: dict[str, list[BodyClip]] = {}
            for c in self.clips.values():
                fams.setdefault(c.family, []).append(c)
            # and a clip's file-name words show only when they tell versions apart: its action reads the same as
            # another version's ('clap on the beat' · slow / medium), or the word tags several versions (centre / side
            # hearts on dress 18). A lone left-over of a reworded file name ('· breathing', '· saree', 15 Dec) is noise.
            for group in fams.values():
                extras = {c.id: set(clip_extra(c.bare, c.action)[1]) for c in group}
                common = set.intersection(*extras.values()) if len(group) > 1 else set()
                for c in group:
                    mine = extras[c.id] - common
                    same_action = any(o is not c and o.action == c.action for o in group)
                    shared = any(o is not c and mine & extras[o.id] for o in group)
                    c.label = clip_label(c.bare, c.action, common)[1] if mine and (same_action or shared) else c.action
        self.problems = problems
        self.loading = False
        return changed

    def usable_poses(self, clips: list[BodyClip]) -> set[str]:
        """Poses she can safely go to: the resting pose, plus every pose with a way in, at least one middle clip and a
        way back (body-only chat, 14 Dec: dress 12's phone stint has no put-down yet, its selfie stint no middles;
        such a stint must not start, nor be offered, until its clips exist). Grows by itself as clips arrive."""
        ok, changed = {self.rest}, True
        while changed:
            changed = False
            for p in {c.to for c in clips} - ok:
                if any(c.frm in ok and c.to == p for c in clips) and any(c.frm == p and c.to in ok for c in clips) \
                        and any(c.frm == c.to == p for c in clips):
                    ok.add(p)
                    changed = True
        return ok

    def all(self) -> list[BodyClip]:
        """Every loaded clip she can play now (a clip of an unfinished stint waits until the stint is complete)."""
        with self._lock:
            clips = [self.clips[c] for c in self.order if c in self.clips]
        ok = self.usable_poses(clips)
        return [c for c in clips if c.frm in ok and c.to in ok]

    def get(self, cid) -> BodyClip | None:
        c = self.clips.get(cid)
        return c if c is not None and any(x is c for x in self.all()) else None


# ---------------------------------------------------------------- engine

def _dec(jpg: bytes) -> np.ndarray:
    return cv2.imdecode(np.frombuffer(jpg, np.uint8), cv2.IMREAD_COLOR)


class BodyEngine:
    """Picks the next clip at every switch-over point and hands out one JPEG per frame.

    Time inside the engine is counted in frames (self.frames / fps), so tests can run it faster than real time.
    """

    def __init__(self, manifest: Manifest):
        self.manifest = manifest
        s = manifest.settings
        self.blend_n = int(s.get("blend_frames", 6))
        self.quality = int(s.get("jpeg_quality", 90))
        self.auto = bool(s.get("auto", True))
        self.filler_every = float(s.get("filler_every_s", 30))
        # STINT (user's word, 3 Dec; logs/body/STINT.md): entry clip (lap > pose), then the pose's middle clips
        # (pose > pose) in a mixed order for a long stretch, then the exit clip (pose > lap). Rare on its own.
        # One stint per pose that clips lead to; timings per pose in models.json "stints", else STINT_DEFAULT.
        self.stint_cfg = {k: dict(v) for k, v in (s.get("stints") or {}).items() if isinstance(v, dict)}
        self.rng = random.Random()
        self._lock = threading.RLock()
        self.stores: dict[tuple, ClipStore] = {}
        self.store: ClipStore | None = None
        self.girl_id = self.outfit_no = None
        self.cur: BodyClip | None = None
        self.idx = 0
        self.state = "lap"
        self.queue: list[str] = []
        self.feed = collections.deque(maxlen=40)
        self.frames = 0
        self.switches = 0
        self._resid = None          # (difference picture, frames left) while a switch is being smoothed
        self._bag: list[str] = []
        self._last = {}
        self._next_filler = 0.0
        self._next_stint: dict[str, float] = {}     # pose -> when its next stint may start
        self._stint = None                          # pose of the running stint (None = none)
        self._stint_until = 0.0
        self._decks: dict[str, list[str]] = {}
        # A stint inside a stint (the selfie stint: phone > selfie > phone), one level deep
        self._sub = None
        self._sub_until = 0.0
        # once-a-day things: when (engine time) each is planned inside the running stint, and the day each last played
        self.daily_chance = float(s.get("daily_chance", 0.4))   # chance a stint gets a once-a-day item planned
        self._daily_plan: dict[str, float] = {}
        self._daily: dict[str, dict[str, str]] = {}
        self.daily_path: Path | None = None    # set by the app so the day survives restarts; tests keep it in memory
        # output
        self.fps = 24.0
        self._jpeg = self._blank()
        self._cond = threading.Condition()
        self._times = collections.deque(maxlen=240)
        self.stalls = collections.deque(maxlen=200)
        self._stop = False
        self.seq = 0                # number of the newest frame handed out

    # ----- selection / loading
    def _blank(self) -> bytes:
        img = np.full((1280, 704, 3), (24, 20, 22), np.uint8)
        return cv2.imencode(".jpg", img)[1].tobytes()

    def select(self, girl_id: str, outfit_no: int) -> dict:
        g = self.manifest.girl(girl_id)
        if g is None:
            return {"ok": False, "why": "no such girl"}
        lists = self.manifest.clip_lists(g)
        if outfit_no not in lists:
            return {"ok": False, "why": "this dress has no clips yet"}
        key = (girl_id, outfit_no)
        with self._lock:
            # Opening the stage ALWAYS starts her fresh in her resting pose, even for the dress already loaded: the app
            # plays on while nobody watches, so without this the stage could open in the middle of a mobile stint.
            store = self.stores.get(key)
            fresh = store is None
            if fresh:
                store = self.stores[key] = ClipStore(lists[outfit_no], self.quality)
            self.girl_id, self.outfit_no, self.store = girl_id, outfit_no, store
            self.cur, self.idx, self.queue, self._resid, self._bag = None, 0, [], None, []
            self._stint, self._stint_until, self._next_stint = None, 0.0, {}
            self._sub, self._sub_until, self._daily_plan = None, 0.0, {}
            self.state = store.rest                 # a new dress starts in her resting pose
            self.feed.clear()
            self._schedule(first=True)
        if fresh:
            threading.Thread(target=store.refresh, name="body-load", daemon=True).start()
        return {"ok": True}

    def _watch(self):
        """Re-read the active clip list every few seconds: clips are added and replaced while we run."""
        while not self._stop:
            time.sleep(4)
            st = self.store
            if st is not None and not st.loading:
                try:
                    if st.refresh():
                        self._note("list", "Clip list changed: buttons updated")
                except Exception as e:  # noqa: BLE001
                    print(f"[body] refresh failed: {e}", flush=True)

    # ----- picking
    def now(self) -> float:
        return self.frames / self.fps

    def stint(self, pose: str) -> dict:
        c = {**STINT_DEFAULT, **self.stint_cfg.get(pose, {})}
        c.setdefault("name", pose.capitalize() + " stint")
        return c

    def _schedule(self, first=False, filler=True, phone=True):
        """filler: next filler time. phone (= stints): every stint's next start time, counted from now."""
        t = self.now()
        if filler:
            self._next_filler = t + self.filler_every * self.rng.uniform(0.6, 1.4)
        if phone:
            self._next_stint = {}           # filled per pose on first use (_stint_due)

    def _stint_due(self, pose: str) -> float:
        if pose not in self._next_stint:
            c = self.stint(pose)
            self._next_stint[pose] = self.now() + self.rng.uniform(c["every_min_s"], c["every_max_s"])
        return self._next_stint[pose]

    def _note(self, why: str, text: str, cid: str | None = None):
        last = self.feed[-1] if self.feed else None
        if last and last["text"] == text and last["why"] == why:
            last["n"] += 1
            last["t"] = time.strftime("%H:%M:%S")
            return
        self.feed.append({"t": time.strftime("%H:%M:%S"), "why": why, "text": text, "id": cid, "n": 1})

    def _varied(self, pool: list[BodyClip], key: str) -> BodyClip:
        """Random pick that does not repeat the last one of its kind when there is a choice."""
        if len(pool) > 1:
            pool = [c for c in pool if c.id != self._last.get(key)] or pool
        c = self.rng.choice(pool)
        self._last[key] = c.id
        return c

    def _deck(self, pool: list[BodyClip], key: str) -> BodyClip:
        """Shuffled-deck pick: every version plays once in a mixed order before any comes again, never twice in a row."""
        ids = {c.id for c in pool}
        deck = [i for i in self._decks.get(key, []) if i in ids]
        if not deck:
            deck = list(ids)
            self.rng.shuffle(deck)
        prev = (self.cur.id if self.cur else None, self._last.get(key))   # a button-played clip counts too
        if len(deck) > 1 and deck[0] in prev:
            deck.append(deck.pop(0))
        cid = deck.pop(0)
        self._decks[key] = deck
        self._last[key] = cid
        return next(c for c in pool if c.id == cid)

    def _start_stint(self, pose: str, why: str):
        c = self.stint(pose)
        t = self.now()
        self._stint, self._stint_until = pose, t + self.rng.uniform(c["length_min_s"], c["length_max_s"])
        self._sub, self._daily_plan = None, {}
        self._decks.pop("mid/" + pose, None)
        self._note("stint", f"{c['name']} begins ({why})")
        # once-a-day items that start from this pose: each not played today gets, by chance, one moment in this stint
        length = self._stint_until - t
        for key in self._daily_items(pose):
            if self._daily_done(key) or self.rng.random() >= self.daily_chance:
                continue
            need = (self.stint(key[6:])["length_max_s"] + 20) if key.startswith("stint:") else 15
            if length > need + 75:
                self._daily_plan[key] = t + self.rng.uniform(45, length - need - 30)

    def _start_sub(self, pose: str, why: str):
        c = self.stint(pose)
        self._sub, self._sub_until = pose, self.now() + self.rng.uniform(c["length_min_s"], c["length_max_s"])
        self._decks.pop("mid/" + pose, None)
        self._mark_daily("stint:" + pose)
        self._note("stint", f"{c['name']} begins ({why})")

    def _end_sub(self):
        self._note("stint", f"{self.stint(self._sub)['name']} over")
        self._sub, self._sub_until = None, 0.0

    def _home(self, pose: str) -> str:
        """Where a pose's exit leads: the lap for a stint, the outer pose for a stint inside one (selfie -> phone)."""
        rest = self.store.rest
        outs = {c.to for c in self.store.all() if c.frm == pose and c.to != pose}
        return rest if (rest in outs or not outs) else sorted(outs)[0]

    def _route(self, st: str, goal: str) -> list[BodyClip]:
        """The clips that take the first step of the shortest way from pose st to pose goal (lap > phone > selfie)."""
        edges: dict[str, list[BodyClip]] = {}
        for c in self.store.all():
            if c.frm != c.to:
                edges.setdefault(c.frm, []).append(c)
        prev = {st: None}
        todo = collections.deque([st])
        while todo and goal not in prev:
            p = todo.popleft()
            for c in edges.get(p, []):
                if c.to not in prev:
                    prev[c.to] = p
                    todo.append(c.to)
        if goal not in prev or goal == st:
            return []
        node = goal
        while prev[node] != st:
            node = prev[node]
        return [c for c in edges[st] if c.to == node]

    # ----- once a day
    def _today(self) -> str:
        return time.strftime("%Y-%m-%d")

    def load_daily(self, path: Path):
        self.daily_path = Path(path)
        try:
            self._daily = json.loads(self.daily_path.read_text())
        except Exception:  # noqa: BLE001  (no file yet)
            self._daily = {}

    def _daily_done(self, key: str) -> bool:
        return self._daily.get(str(self.outfit_no), {}).get(key) == self._today()

    def _mark_daily(self, key: str):
        self._daily.setdefault(str(self.outfit_no), {})[key] = self._today()
        if self.daily_path is not None:
            try:
                self.daily_path.parent.mkdir(parents=True, exist_ok=True)
                self.daily_path.write_text(json.dumps(self._daily, indent=1))
            except Exception:  # noqa: BLE001
                pass

    def _daily_items(self, pose: str) -> dict[str, list[BodyClip]]:
        """Once-a-day things that start from a pose: a pose > pose clip (No. 93: key = its id) or the entry of a stint
        inside the stint (selfie: key 'stint:selfie')."""
        items: dict[str, list[BodyClip]] = {}
        for c in self.store.all():
            if c.frm == pose and c.once_a_day and c.frm != self.store.rest:
                items.setdefault(c.id if c.to == pose else "stint:" + c.to, []).append(c)
        return items

    def _end_stint(self):
        """Back on the lap: this stint's next one in its own gap; any other stint at least 3 min away."""
        pose, t = self._stint, self.now()
        c = self.stint(pose)
        self._next_stint[pose] = t + self.rng.uniform(c["every_min_s"], c["every_max_s"])
        for k, v in list(self._next_stint.items()):
            if k != pose and v < t + 180:
                self._next_stint[k] = t + self.rng.uniform(180, 300)
        self._note("stint", f"{c['name']} over")
        self._stint, self._stint_until = None, 0.0
        self._sub, self._daily_plan = None, {}
        self._schedule(filler=True, phone=False)

    def _pick(self, st: str) -> tuple[BodyClip | None, str]:
        clips = self.store.all()
        frm = [c for c in clips if c.frm == st]
        rest = self.store.rest
        if st == rest:
            if self._stint:
                self._end_stint()                                 # the exit clip just played
        elif self._home(st) != rest:                              # a stint inside a stint (selfie, from the phone)
            if self._stint != self._home(st):
                self._start_stint(self._home(st), "on the way")
            if self._sub != st:
                self._start_sub(st, "on the way")
        else:
            if self._sub:
                self._end_sub()                                   # the inner stint's exit just played
            if self._stint != st:
                self._start_stint(st, "on the way")               # reached a pose some other way: still a stint
        # 1. what the user asked for. During a stint, an action from another pose ends it: the running clip finishes,
        #    she plays the exit (puts the phone down ...), then the asked action, then the normal mix.
        while self.queue:
            want = self.store.get(self.queue[0])
            if want is None:
                self.queue.pop(0)
                continue
            if want.frm == st:
                self.queue.pop(0)
                if want.frm == rest and want.to != rest:
                    self._start_stint(want.to, "you")             # asked entry clip: a full stint follows
                if want.once_a_day and want.to == want.frm and self._home(want.frm) == rest:
                    self._mark_daily(want.id)                     # pressed (No. 93) counts as today's
                return want, "button"
            # another pose: the shortest way there, one step per switch (exit first, then the entry; lap > phone >
            # selfie for a selfie clip asked from the lap)
            hop = self._route(st, want.frm)
            if hop:
                to = hop[0].to
                if st == rest:
                    self._start_stint(to, "you")                  # middle clip asked from the lap: entry first
                    return self._varied(hop, "entry/" + to), "bridge"
                return self._varied(hop, ("exit/" + st) if to == self._home(st) else ("entry/" + to)), "bridge"
            self.queue.pop(0)
            self._note("skip", f"Cannot reach '{want.action}' from here: skipped")
        # 2. in a stint: its middle clips in a mixed order until its time is up, then the exit; never freeze
        if st != rest:
            inner = st == self._sub
            home = self._home(st)
            # once-a-day clips never join the mix (inside the once-a-day selfie stint its own clips are the mix)
            stay = [c for c in frm if c.to == st and (inner or not c.once_a_day)]
            leave = [c for c in frm if c.to == home]
            until = self._sub_until if inner else self._stint_until
            t = self.now()
            if not inner and t < until:                           # a once-a-day item planned for this moment
                for key, when in sorted(self._daily_plan.items(), key=lambda kv: kv[1]):
                    if t < when:
                        break
                    del self._daily_plan[key]
                    if self._daily_done(key):
                        continue
                    pool = [c for c in frm if c.once_a_day and
                            (c.to == key[6:] if key.startswith("stint:") else c.id == key)]
                    if pool:
                        pick = self._varied(pool, "daily/" + key)
                        if pick.to == st:
                            self._mark_daily(key)
                        return pick, "daily"
            if stay and (t < until or not leave):
                return self._deck(stay, "mid/" + st), "auto"
            if leave:
                return self._varied(leave, "exit/" + st), "auto"
        # 3. auto mix: a due stint first (earliest due), then a filler
        if self.auto and st == rest:
            t = self.now()
            entries = {}
            for c in frm:
                if c.to != rest:
                    entries.setdefault(c.to, []).append(c)
            due = sorted((self._stint_due(pose), pose) for pose in entries)
            if due and due[0][0] <= t:
                pose = due[0][1]
                self._start_stint(pose, "auto")
                return self._varied(entries[pose], "entry/" + pose), "auto"
            if t >= self._next_filler:
                fill = [c for c in frm if c.group == "fillers" and c.to == st]
                self._schedule(phone=False)
                if fill:
                    return self._varied(fill, "filler"), "auto"
        base = [c for c in frm if c.group == "base" and c.to == st]
        if base:
            return self._varied(base, "base"), "base"
        # last resort (a pose with no sway clip): never a reaction or a music move; those are only ever pressed
        # (user, 4 Dec: reactions are for gifts, never in the mix the app plays by itself)
        spare = [c for c in frm if c.group not in ("reactions", "music")]
        if spare:
            return self._varied(spare, "any"), "auto"
        return self.cur, "base"

    # ----- frames
    def next_jpeg(self) -> bytes:
        """Advance one frame."""
        with self._lock:
            st = self.store
            if st is None:
                return self._blank_jpeg()
            if self.cur is None:                              # waiting for the first base clip
                # only her resting sway: a stint's base clips (armrest entry / middles / exit) never open the stage
                base = [c for c in st.all() if c.group == "base" and c.frm == c.to == st.rest]
                if not base:
                    return self._blank_jpeg()
                self.fps = st.fps
                self.cur, self.idx, self.state = self._varied(base, "base"), 0, st.rest
                self._schedule(first=True)
                self._note("base", self.cur.action, self.cur.id)
            c = self.cur
            if self.idx >= len(c.jpegs):                      # switch-over point
                prev_last = c.jpegs[-1]
                self.state = c.to
                nxt, why = self._pick(self.state)
                nxt = nxt or c
                self.cur, c = nxt, nxt
                # the last frame of one clip and the first of the next are the same pose: skip the double
                self.idx = 1 if len(c.jpegs) > 1 else 0
                self.switches += 1
                if self.blend_n > 0:
                    d = _dec(prev_last).astype(np.int16) - _dec(c.jpegs[0]).astype(np.int16)
                    self._resid = (d, self.blend_n)
                self._note(why, c.action, c.id)
            jpg = c.jpegs[self.idx]
            if self._resid is not None:
                d, left = self._resid
                a = left / (self.blend_n + 1)                 # fades the small mismatch out over blend_n frames
                img = np.clip(_dec(jpg).astype(np.float32) + d * a, 0, 255).astype(np.uint8)
                jpg = cv2.imencode(".jpg", img, [cv2.IMWRITE_JPEG_QUALITY, self.quality])[1].tobytes()
                self._resid = (d, left - 1) if left > 1 else None
            self.idx += 1
            self.frames += 1
            return jpg

    def _blank_jpeg(self) -> bytes:
        self.frames += 1
        return self._blank()

    # ----- controls
    def press(self, cid: str) -> dict:
        with self._lock:
            if self.store is None or self.store.get(cid) is None:
                return {"ok": False, "why": "no such clip"}
            if cid in self.queue:
                self.queue.remove(cid)
                return {"ok": True, "queued": False}
            if len(self.queue) >= 6:
                return {"ok": False, "why": "six are already waiting"}
            self.queue.append(cid)
            return {"ok": True, "queued": True}

    def set_auto(self, on: bool):
        with self._lock:
            self.auto = bool(on)
            self._schedule()

    def set_filler_every(self, s: float):
        with self._lock:
            self.filler_every = float(min(300, max(8, s)))
            self._schedule(phone=False)

    def clear_queue(self):
        with self._lock:
            self.queue = []

    def status(self) -> dict:
        with self._lock:
            st, c = self.store, self.cur
            g = self.manifest.girl(self.girl_id) if self.girl_id else None
            outfit = ""
            if g:
                outfit = next((o["outfit"] for o in self.manifest.outfits(g) if o["no"] == self.outfit_no), "")
            clips = [x.info() for x in st.all()] if st else []
            byid = {x["id"]: x for x in clips}
            return {
                "girl": self.girl_id, "name": (g or {}).get("name", ""),
                "unnamed_label": (g or {}).get("unnamed_label", "Not named yet"),
                "outfit_no": self.outfit_no, "outfit": outfit,
                "loading": bool(st and st.loading), "problems": st.problems if st else [],
                "state": self.state, "rest": st.rest if st else "lap",
                "now": ({**c.info(), "pos": self.idx, "len": len(c.jpegs)} if c else None),
                "queue": [byid[q] for q in self.queue if q in byid],
                "auto": self.auto, "filler_every": self.filler_every,
                "stint": ({"pose": self._stint, "name": self.stint(self._stint)["name"],
                           "left_s": round(max(0.0, self._stint_until - self.now())),
                           "inner": ({"pose": self._sub, "name": self.stint(self._sub)["name"],
                                      "left_s": round(max(0.0, self._sub_until - self.now()))} if self._sub else None)}
                          if self._stint else None),
                "stint_next_s": {k: round(max(0.0, v - self.now())) for k, v in self._next_stint.items()},
                "clips": clips, "feed": list(self.feed)[::-1],
                "fps": round(self.measured_fps(), 1), "clip_fps": self.fps, "switches": self.switches,
                "worst_gap_ms": round(max([s[1] for s in self.stalls], default=0) * 1000),
                "size": list(st.size) if st and st.size else [704, 1280],
            }

    # ----- output loop
    def start(self):
        threading.Thread(target=self._loop, name="body-render", daemon=True).start()
        threading.Thread(target=self._watch, name="body-watch", daemon=True).start()

    def stop(self):
        self._stop = True

    def _loop(self):
        nxt = time.perf_counter()
        while not self._stop:
            try:
                jpg = self.next_jpeg()
            except Exception as e:  # noqa: BLE001  (never let the picture die)
                print(f"[body] frame failed: {e}", flush=True)
                jpg = self._jpeg
            with self._cond:
                self._jpeg = jpg
                self.seq += 1
                self._cond.notify_all()
            tn = time.perf_counter()
            if self._times and tn - self._times[-1] > 0.1:
                self.stalls.append((time.time(), round(tn - self._times[-1], 3)))
            self._times.append(tn)
            nxt += 1.0 / self.fps
            sl = nxt - time.perf_counter()
            if sl > 0:
                time.sleep(sl)
            else:
                nxt = time.perf_counter()

    def wait_frame(self, after: int, timeout=1.0):
        """(number, jpeg) of the first frame newer than `after`; the current one if none comes in time."""
        with self._cond:
            if after > self.seq:            # the app was restarted since the page last asked
                after = -1
            end = time.monotonic() + timeout
            while self.seq <= after:
                left = end - time.monotonic()
                if left <= 0:
                    break
                self._cond.wait(left)
            return self.seq, self._jpeg

    def wait_jpeg(self, timeout=1.0):
        with self._cond:
            self._cond.wait(timeout)
            return self._jpeg

    def measured_fps(self) -> float:
        if len(self._times) < 2:
            return 0.0
        return (len(self._times) - 1) / (self._times[-1] - self._times[0])


# ---------------------------------------------------------------- app

def queue_running() -> bool:
    import subprocess
    try:
        r = subprocess.run(["pgrep", "-f", "run_queue.sh|studio.body_clip|studio.wan_clip"], capture_output=True)
    except OSError:                                    # no pgrep (Windows copy): no clip queue there
        return False
    return r.returncode == 0


def run(port: int | None = None):
    import socket

    import uvicorn

    from .panel.body_server import build_app
    manifest = Manifest()
    engine = BodyEngine(manifest)
    engine.load_daily(ROOT / "logs/bodyapp/daily_done.json")    # once-a-day clips: the day survives restarts
    engine.start()
    host = "127.0.0.1"
    start = int(port or manifest.settings.get("port", 7870))
    import time as _t
    tries = [start] * 10 + list(range(start + 1, start + 20))     # a restart may find the old port busy for a moment
    for p in tries:
        with socket.socket() as s:
            s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            try:
                s.bind((host, p))
                break
            except OSError:
                _t.sleep(0.5)
    print(f"\n[body] brain and voice are NOT loaded in this mode (clip queue running: {queue_running()})\n"
          f"[body] models:        http://{host}:{p}/\n[body] clean 9:16:    http://{host}:{p}/output\n", flush=True)
    try:
        uvicorn.run(build_app(engine, manifest), host=host, port=p, log_level="warning")
    finally:
        engine.stop()
