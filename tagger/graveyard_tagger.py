"""
Wraeclast Graveyard - Clip Tagger
---------------------------------
Runs a small local web app (http://localhost:8765) that:
  * lists the raw clips SteelSeries Moments saved,
  * lets you mark where an attack starts and ends and tag it,
  * cuts that piece into a small .webm + poster image in ../clips/,
  * writes the entry into ../data/graves.json.

Only uses the Python standard library, plus ffmpeg for the video work.
Works fully offline. Start it with "Start Tagger.bat" in the project folder.
"""
import json
import mimetypes
import os
import re
import shutil
import subprocess
import sys
import threading
import webbrowser
from datetime import date
from http import HTTPStatus
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import unquote, urlparse

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent                      # the site / repo folder
DATA = ROOT / "data" / "graves.json"
LEXICON = ROOT / "data" / "lexicon.json"
CLIPS = ROOT / "clips"
CONFIG = HERE / "config.json"
STATE = HERE / "state.json"             # which raw clips are done / skipped
PORT = 8765
VIDEO_EXT = {".mp4", ".mkv", ".mov", ".webm"}
lock = threading.Lock()

DEFAULT_CONFIG = {
    "moments_folder": r"%USERPROFILE%\Videos\SteelSeries Moments",
    "clip_width": 1280,      # output width in pixels (height follows the aspect ratio)
    "quality_crf": 36,       # VP9 quality: lower = better looking + bigger file
    "audio_track": 0,        # which audio track to keep (Moments records more than one)
    "keep_audio": True,
}


# ---------- helpers ----------
def load_json(path, default):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return default


def save_json(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    os.replace(tmp, path)


def config():
    cfg = dict(DEFAULT_CONFIG)
    cfg.update(load_json(CONFIG, {}))
    if not CONFIG.exists():
        save_json(CONFIG, cfg)
    return cfg


def moments_dir():
    return Path(os.path.expandvars(config()["moments_folder"])).expanduser()


def slug(text):
    s = re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")
    return s or "untitled"


def find_ffmpeg():
    exe = shutil.which("ffmpeg")
    if exe:
        return exe
    # Common Windows install spots (winget / manual) in case PATH wasn't refreshed yet.
    candidates = [
        Path(os.environ.get("LOCALAPPDATA", "")) / "Microsoft" / "WinGet" / "Links" / "ffmpeg.exe",
        Path("C:/ffmpeg/bin/ffmpeg.exe"),
        Path(os.environ.get("ProgramFiles", "C:/Program Files")) / "ffmpeg" / "bin" / "ffmpeg.exe",
    ]
    pkgs = Path(os.environ.get("LOCALAPPDATA", "")) / "Microsoft" / "WinGet" / "Packages"
    if pkgs.exists():
        candidates += list(pkgs.glob("Gyan.FFmpeg*/**/bin/ffmpeg.exe"))
    for c in candidates:
        if c.is_file():
            return str(c)
    return None


FFMPEG = find_ffmpeg()


def raw_clips():
    folder = moments_dir()
    state = load_json(STATE, {})
    out = []
    if folder.is_dir():
        for p in sorted(folder.iterdir(), key=lambda p: p.stat().st_mtime, reverse=True):
            if p.is_file() and p.suffix.lower() in VIDEO_EXT:
                st = p.stat()
                info = state.get(p.name, {})
                out.append({
                    "name": p.name,
                    "mb": round(st.st_size / 1_048_576),
                    "mtime": st.st_mtime,
                    "status": info.get("status", "new"),
                    "tagged": info.get("tagged", 0),
                })
    return out


def cut_clip(raw_name, start, end, out_id):
    """Trim [start, end] seconds from the raw clip into clips/<out_id>.webm and a poster .jpg."""
    if not FFMPEG:
        raise RuntimeError("ffmpeg was not found. See the setup steps in the tagger README.")
    cfg = config()
    src = moments_dir() / raw_name
    if not src.is_file():
        raise RuntimeError(f"Raw clip not found: {src}")
    start, end = float(start), float(end)
    if end - start < 0.3:
        raise RuntimeError("The clip is too short. Mark a start and an end at least a moment apart.")
    if end - start > 30:
        raise RuntimeError("That's over 30 seconds. Trim it to just the tell and the hit.")
    CLIPS.mkdir(parents=True, exist_ok=True)
    webm = CLIPS / f"{out_id}.webm"
    jpg = CLIPS / f"{out_id}.jpg"
    width = int(cfg["clip_width"])
    cmd = [FFMPEG, "-v", "error", "-y", "-ss", f"{start:.3f}", "-i", str(src), "-t", f"{end - start:.3f}",
           "-map", "0:v:0"]
    if cfg.get("keep_audio", True):
        cmd += ["-map", f"0:a:{int(cfg['audio_track'])}?", "-c:a", "libopus", "-b:a", "64k"]
    else:
        cmd += ["-an"]
    cmd += ["-vf", f"scale={width}:-2", "-c:v", "libvpx-vp9", "-crf", str(int(cfg["quality_crf"])), "-b:v", "0",
            "-deadline", "good", "-cpu-used", "4", "-row-mt", "1", str(webm)]
    run(cmd)
    # Poster: the moment of the hit tends to read best, so take it ~70% of the way in.
    poster_t = start + (end - start) * 0.7
    run([FFMPEG, "-v", "error", "-y", "-ss", f"{poster_t:.3f}", "-i", str(src), "-frames:v", "1",
         "-vf", "scale=640:-2", "-q:v", "4", str(jpg)])
    return f"clips/{webm.name}", f"clips/{jpg.name}", round(webm.stat().st_size / 1_048_576, 1)


def run(cmd):
    flags = subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0
    r = subprocess.run(cmd, capture_output=True, text=True, creationflags=flags)
    if r.returncode != 0:
        raise RuntimeError("ffmpeg failed: " + (r.stderr.strip()[-600:] or "unknown error"))


def save_entry(p):
    """p is the JSON the tagger page sends. Returns the stored attack."""
    with lock:
        data = load_json(DATA, {"bosses": [], "attacks": []})
        # Boss: existing id, or a new one.
        boss_name = (p.get("boss_name") or "").strip()
        if not boss_name:
            raise RuntimeError("Which boss is this? Pick one or type a new name.")
        boss = next((b for b in data["bosses"] if b["name"].lower() == boss_name.lower()), None)
        if not boss:
            boss = {"id": slug(boss_name), "name": boss_name, "where": p.get("boss_where", "").strip(),
                    "arena": p.get("boss_arena", "").strip()}
            data["bosses"].append(boss)
        else:
            for k in ("where", "arena"):  # fill in blanks if the page supplied them
                v = (p.get("boss_" + k) or "").strip()
                if v and not boss.get(k):
                    boss[k] = v
        name = (p.get("name") or "").strip()
        if not name:
            raise RuntimeError("Give the attack a name. The official one from the Death Recap is best.")
        base = f"{boss['id']}-{slug(name)}"
        out_id, n = base, 2
        existing = {a["id"] for a in data["attacks"]}
        while out_id in existing:
            out_id, n = f"{base}-{n}", n + 1

    clip, poster, mb = cut_clip(p["raw"], p["start"], p["end"], out_id)   # slow part, outside the lock

    attack = {
        "id": out_id,
        "boss": boss["id"],
        "name": name,
        "aka": [s.strip() for s in (p.get("aka") or "").split(",") if s.strip()],
        "tell": (p.get("tell") or "").strip(),
        "cues": p.get("cues") or [],
        "shape": p.get("shape") or "",
        "where": p.get("where") or "",
        "warning": (p.get("warning") or "").strip(),
        "answer": p.get("answer") or [],
        "damage": p.get("damage") or "Unknown",
        "danger": p.get("danger") or "grave-risk",
        "epitaph": (p.get("epitaph") or "").strip(),
        "clip": clip,
        "poster": poster,
        "status": p.get("status") or "unconfirmed",
        "added": date.today().isoformat(),
        "source": {"raw": p["raw"], "start": round(float(p["start"]), 2), "end": round(float(p["end"]), 2)},
    }
    with lock:
        data = load_json(DATA, {"bosses": [], "attacks": []})
        if not any(b["id"] == boss["id"] for b in data["bosses"]):
            data["bosses"].append(boss)
        else:
            data["bosses"] = [boss if b["id"] == boss["id"] else b for b in data["bosses"]]
        data["attacks"].append(attack)
        save_json(DATA, data)
        state = load_json(STATE, {})
        s = state.setdefault(p["raw"], {"status": "new", "tagged": 0})
        s["tagged"] = s.get("tagged", 0) + 1
        s["status"] = "in-progress" if s["status"] == "new" else s["status"]
        save_json(STATE, state)
    attack["_mb"] = mb
    return attack


def set_status(raw, status):
    with lock:
        state = load_json(STATE, {})
        s = state.setdefault(raw, {"status": "new", "tagged": 0})
        s["status"] = status
        save_json(STATE, state)


# ---------- web server ----------
class Handler(SimpleHTTPRequestHandler):
    def log_message(self, fmt, *args):
        pass  # keep the console quiet

    def send_json(self, obj, code=200):
        body = json.dumps(obj).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def send_file(self, path: Path):
        """Serve a file with HTTP Range support so the video player can seek."""
        if not path.is_file():
            self.send_error(HTTPStatus.NOT_FOUND)
            return
        size = path.stat().st_size
        ctype = mimetypes.guess_type(str(path))[0] or "application/octet-stream"
        rng = self.headers.get("Range")
        start, end = 0, size - 1
        if rng and rng.startswith("bytes="):
            a, _, b = rng[6:].split(",")[0].partition("-")
            if a:
                start = int(a)
                end = int(b) if b else size - 1
            else:
                start = max(0, size - int(b))
            end = min(end, size - 1)
            self.send_response(HTTPStatus.PARTIAL_CONTENT)
            self.send_header("Content-Range", f"bytes {start}-{end}/{size}")
        else:
            self.send_response(HTTPStatus.OK)
        length = end - start + 1
        self.send_header("Content-Type", ctype)
        self.send_header("Accept-Ranges", "bytes")
        self.send_header("Content-Length", str(length))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        try:
            with open(path, "rb") as f:
                f.seek(start)
                left = length
                while left > 0:
                    chunk = f.read(min(1 << 20, left))
                    if not chunk:
                        break
                    self.wfile.write(chunk)
                    left -= len(chunk)
        except (ConnectionResetError, BrokenPipeError, ConnectionAbortedError):
            pass  # the browser stopped reading (normal when seeking)

    def do_GET(self):
        path = unquote(urlparse(self.path).path)
        if path in ("/", "/tagger"):
            return self.send_file(HERE / "tagger.html")
        if path == "/api/state":
            return self.send_json({
                "clips": raw_clips(),
                "folder": str(moments_dir()),
                "folder_ok": moments_dir().is_dir(),
                "ffmpeg": bool(FFMPEG),
                "data": load_json(DATA, {"bosses": [], "attacks": []}),
                "lexicon": load_json(LEXICON, {}),
            })
        if path.startswith("/raw/"):
            name = Path(path[5:]).name  # no folder tricks
            return self.send_file(moments_dir() / name)
        if path == "/site" :
            self.send_response(HTTPStatus.MOVED_PERMANENTLY)
            self.send_header("Location", "/site/")
            self.end_headers()
            return
        if path.startswith("/site/"):
            rel = path[len("/site/"):] or "index.html"
            target = (ROOT / rel).resolve()
            if ROOT not in target.parents and target != ROOT:
                return self.send_error(HTTPStatus.FORBIDDEN)
            if target.is_dir():
                target = target / "index.html"
            return self.send_file(target)
        if path.startswith("/tagger-assets/"):
            return self.send_file(HERE / Path(path).name)
        self.send_error(HTTPStatus.NOT_FOUND)

    def do_POST(self):
        path = urlparse(self.path).path
        try:
            n = int(self.headers.get("Content-Length", 0))
            payload = json.loads(self.rfile.read(n) or b"{}")
            if path == "/api/save":
                return self.send_json({"ok": True, "attack": save_entry(payload)})
            if path == "/api/status":
                set_status(payload["raw"], payload["status"])
                return self.send_json({"ok": True})
            self.send_error(HTTPStatus.NOT_FOUND)
        except Exception as e:  # report problems to the page in plain words
            self.send_json({"ok": False, "error": str(e)}, 400)


def main():
    print("=" * 60)
    print("  WRAECLAST GRAVEYARD - Clip Tagger")
    print("=" * 60)
    cfg = config()
    print(f"  Raw clips folder : {moments_dir()}" + ("" if moments_dir().is_dir() else "   <-- NOT FOUND"))
    print(f"  Site folder      : {ROOT}")
    if FFMPEG:
        print(f"  ffmpeg           : {FFMPEG}")
    else:
        print("  ffmpeg           : NOT FOUND")
        print("    Install it once by running this in Command Prompt, then restart the tagger:")
        print("      winget install Gyan.FFmpeg")
    print(f"\n  Open http://localhost:{PORT} (should open by itself)")
    print("  Close this window to stop the tagger.\n")
    server = ThreadingHTTPServer(("127.0.0.1", PORT), Handler)
    if "--no-browser" not in sys.argv:
        threading.Timer(0.8, lambda: webbrowser.open(f"http://localhost:{PORT}")).start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
