"""Body-clips app pages: / = model cards, /stage = her with the action buttons, /output = clean 9:16. Localhost only."""
from __future__ import annotations

from pathlib import Path

import cv2
from fastapi import Body, FastAPI
from fastapi.responses import HTMLResponse, JSONResponse, Response, StreamingResponse

from ..body_clips import safe_path
from . import autostop

HERE = Path(__file__).parent
NOCACHE = {"Cache-Control": "no-store"}


def build_app(engine, manifest) -> FastAPI:
    app = FastAPI(title="Project Tango — body clips", docs_url=None, redoc_url=None)
    thumbs: dict[tuple, bytes] = {}
    autostop.add(app)

    def page(name):
        html = (HERE / name).read_text()
        if autostop.enabled():
            html += autostop.TAG
        return HTMLResponse(html, headers=NOCACHE)

    @app.get("/")
    def picker():
        return page("body_picker.html")

    @app.get("/stage")
    def stage():
        return page("body_stage.html")

    @app.get("/output")
    def output():
        return page("body_output.html")

    @app.get("/body_player.js")
    def player_js():
        return Response((HERE / "body_player.js").read_text(), media_type="text/javascript", headers=NOCACHE)

    @app.get("/frame")
    def frame(after: int = -1):
        """One picture: waits for the first frame newer than `after`. Plain request/answer, so every browser
        handles it the same way (Safari showed nothing with the endless multipart stream)."""
        seq, jpg = engine.wait_frame(after, 1.0)
        return Response(jpg, media_type="image/jpeg", headers={"X-Seq": str(seq), "Cache-Control": "no-store"})

    @app.get("/stream.mjpg")
    def stream():
        def gen():
            last = None
            while True:
                jpg = engine.wait_jpeg(1.0)
                if jpg is None or jpg is last:
                    continue
                last = jpg
                yield (b"--f\r\nContent-Type: image/jpeg\r\nContent-Length: " + str(len(jpg)).encode()
                       + b"\r\n\r\n" + jpg + b"\r\n")
        return StreamingResponse(gen(), media_type="multipart/x-mixed-replace; boundary=f", headers=NOCACHE)

    @app.get("/api/models")
    def models():
        out = []
        for g in manifest.data["girls"]:
            counts = manifest.clip_counts(g)
            outfits = [{**{k: o[k] for k in ("no", "outfit")},
                        "clips": counts.get(o["no"], {}).get("clips", 0),
                        "ready": counts.get(o["no"], {}).get("ready", False)} for o in manifest.outfits(g)]
            # user, 14 Dec: faceless girl shows only dresses that have videos (new ones appear as clips are delivered)
            if g.get("only_ready_outfits"):
                outfits = [o for o in outfits if o["ready"]]
            # a dress whose picture is not on this computer is left out (the Windows copy has only Chanel's pictures)
            pics = {o["no"]: safe_path(o["picture"]) for o in manifest.outfits(g)}
            outfits = [o for o in outfits if pics.get(o["no"]) is not None and pics[o["no"]].exists()]
            out.append({"id": g["id"], "name": g.get("name", ""), "unnamed_label": g.get("unnamed_label", "Not named yet"),
                        "about": g.get("about", ""), "best_outfit": g.get("best_outfit"), "outfits": outfits})
        return JSONResponse({"girls": out}, headers=NOCACHE)

    @app.get("/pic/{gid}/{no}")
    def pic(gid: str, no: int, w: int = 540):
        g = manifest.girl(gid)
        o = next((o for o in manifest.outfits(g) if o["no"] == no), None) if g else None
        p = safe_path(o["picture"]) if o else None        # refuses logs/body/start/ and anything outside the project
        if p is None or not p.exists():
            return Response(status_code=404)
        w = min(1080, max(120, w))
        key = (str(p), p.stat().st_mtime, w)
        if key not in thumbs:
            img = cv2.imread(str(p))
            h = round(img.shape[0] * w / img.shape[1])
            img = cv2.resize(img, (w, h), interpolation=cv2.INTER_AREA)
            thumbs[key] = cv2.imencode(".jpg", img, [cv2.IMWRITE_JPEG_QUALITY, 88])[1].tobytes()
        return Response(thumbs[key], media_type="image/jpeg", headers={"Cache-Control": "max-age=300"})

    @app.post("/api/name")
    def name(girl: str = Body(..., embed=True), name: str = Body(..., embed=True)):
        return {"ok": manifest.set_name(girl, name)}

    @app.post("/api/select")
    def select(girl: str = Body(..., embed=True), outfit: int = Body(..., embed=True)):
        return engine.select(girl, outfit)

    @app.post("/api/press")
    def press(clip: str = Body(..., embed=True)):
        return engine.press(clip)

    @app.post("/api/auto")
    def auto(on: bool = Body(..., embed=True)):
        engine.set_auto(on)
        return {"ok": True}

    @app.post("/api/filler_every")
    def filler_every(seconds: float = Body(..., embed=True)):
        engine.set_filler_every(seconds)
        return {"ok": True}

    @app.post("/api/clear")
    def clear():
        engine.clear_queue()
        return {"ok": True}

    @app.get("/api/music")
    def music_status():
        from .. import body_music
        return JSONResponse(body_music.status(), headers=NOCACHE)

    @app.get("/api/music/playlists")
    def music_playlists():
        from .. import body_music
        return JSONResponse(body_music.playlists(), headers=NOCACHE)

    @app.post("/api/music")
    def music_do(action: str = Body(..., embed=True), value: str = Body(None, embed=True)):
        from .. import body_music
        return body_music.do(action, value)

    reports: dict[str, dict] = {}

    @app.post("/api/report")
    def report(data: dict = Body(...)):
        """Each open page says every few seconds what it really shows (browser, pictures drawn, where she sits).
        Kept in memory only; lets the same check run in Safari, Chrome and the built-in browser."""
        import time as _t
        data["at"] = _t.strftime("%H:%M:%S")
        reports[str(data.get("id"))[:40]] = data
        while len(reports) > 12:
            reports.pop(next(iter(reports)))
        return {"ok": True}

    @app.get("/api/reports")
    def get_reports():
        return JSONResponse(list(reports.values()), headers=NOCACHE)

    @app.get("/api/status")
    def status():
        return JSONResponse(engine.status(), headers=NOCACHE)

    return app
