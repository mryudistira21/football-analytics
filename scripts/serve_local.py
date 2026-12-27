#!/usr/bin/env python3
"""Run all the web features locally — tagger, hub, replay, pressing — no GPU.

What it does (all CPU, no analysis, no GPU):
  1. stages data next to the pages that fetch it (copies data/ppda.json and
     data/fmcards.json into site/, so the Pressing page works offline);
  2. (re)builds the per-match replay JSONs from any Track B bundles already in
     runs/ — skipped if there are none, or if they're already built;
  3. writes a small landing page linking every tool;
  4. serves the repo over http://localhost:PORT (browsers block fetch() over
     file://, so a server is required). Add --open to open the browser too
     ("Lihat Web.bat" does).

Edits made in the hub and tagger while served from here are saved in data/local/
(git-ignored, with backups), not in the browser. "Write to data/…" buttons in the
hub copy them into data/clubs.json / data/match_events.json when you choose to.

None of this touches the Track B tracking (that's the GPU step — keep it on
Kaggle). Stop the server with Ctrl+C.

    python scripts/serve_local.py            # port 8000, no browser
    python scripts/serve_local.py --open     # ...and open the landing page
    python scripts/serve_local.py --port 8080
"""
import argparse, datetime, functools, http.server, json, os, re, shutil, socketserver, subprocess, sys, webbrowser
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
SITE = REPO / "site"

# ---- where the hub/tagger keep your edits when run from here ----
# data/local/ is git-ignored: git push never uploads it and git pull never touches it.
# Each save keeps the previous file in data/local/backups/ (last 50 per file).
LOCAL = REPO / "data" / "local"
EDIT_FILES = {"clubs": "club_edits.json", "fixtures": "fixture_edits.json", "pipeline": "pipeline.json", "reviews": "matchday_reviews.json"}
# Files the hub may write into the repo, only when you press "Write to data/…".
REPO_FILES = {"clubs.json": REPO / "data" / "clubs.json",
              "match_events.json": REPO / "data" / "match_events.json"}
KEY_RE = re.compile(r"^[A-Za-z0-9_\-]{1,64}$")
MAX_BODY = 16 * 1024 * 1024


def _read_json(path, default):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return default


def _backup(path):
    if not path.exists():
        return
    bdir = LOCAL / "backups"
    bdir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.datetime.now().strftime("%Y%m%d-%H%M%S-%f")
    shutil.copy2(path, bdir / f"{path.stem}-{stamp}{path.suffix}")
    old = sorted(bdir.glob(f"{path.stem}-*{path.suffix}"))
    for f in old[:-50]:
        f.unlink(missing_ok=True)


def _write_json(path, obj):
    path.parent.mkdir(parents=True, exist_ok=True)
    _backup(path)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(obj, ensure_ascii=False, indent=1), encoding="utf-8")
    os.replace(tmp, path)

PAGES = [
    ("Tagger", "tagger/index.html", "Tag passes/shots on a match video (pick the file in the page)."),
    ("Liga Nusantara Hub", "hub/index.html", "Standings, fixtures, scorers, status, scouting."),
    ("2D Replay", "site/replay_viewer.html", "Animated tracking: trails, space control, team shape, heatmap."),
    ("Pressing & Physical", "site/pressing_physical.html", "PPDA press index + physical cards."),
    ("Matchday review", "site/matchday_review.html", "Pick any match — played (review: result, your stats vs Track B) or upcoming (preview: form, comparison, players to watch)."),
    ("Club Recommendations (A/B/C)", "site/club_recommendations.html", "All Liga Nusantara clubs: interactive dossier (A), Print/PDF brief (B), video clip playlists & FFmpeg cut scripts (C)."),
]

def stage_data():
    hub = REPO / "hub"
    for f in ("ppda.json", "fmcards.json", "scouting_teams.json", "club_recommendations.json", "match_analysis.json"):
        src = REPO / "data" / f
        if src.exists():
            shutil.copy2(src, SITE / f)
            shutil.copy2(src, hub / f)   # the hub's Analysis/Scouting tabs fetch these too
            print(f"  staged data/{f} -> site/ and hub/")
    if (hub / "data.json").exists():
        shutil.copy2(hub / "data.json", SITE / "data.json")   # matchday review reads fixtures/clubs
    # replay JSONs are generated from bundles; build if we have bundles but no output
    have_bundles = list((REPO / "runs").glob("*/*_tracking.csv"))
    have_replay = list((SITE / "replay").glob("*_*.json")) if (SITE / "replay").exists() else []
    if have_bundles and not have_replay:
        print("  building replay JSONs from runs/ bundles …")
        subprocess.run([sys.executable, "scripts/build_replay_data.py"], cwd=REPO)
    elif not have_bundles and not have_replay:
        print("  (no Track B bundles in runs/ — the 2D Replay will have no matches until you")
        print("   copy bundles from Kaggle into runs/ and re-run this.)")

def landing(port):
    cards = "\n".join(
        f'<a class="card" href="/{path}"><h3>{name}</h3><p>{desc}</p>'
        f'<code>localhost:{port}/{path}</code></a>' for name, path, desc in PAGES)
    html = f"""<!doctype html><html><head><meta charset=utf8>
<title>Football Analytics — local</title><meta name=viewport content="width=device-width,initial-scale=1">
<style>body{{margin:0;background:#0d1117;color:#e6edf3;font-family:system-ui,sans-serif}}
.w{{max-width:760px;margin:0 auto;padding:28px}}h1{{font-size:16px;letter-spacing:.08em;text-transform:uppercase;color:#8b949e}}
.card{{display:block;background:#161b22;border:1px solid #232b36;border-radius:12px;padding:16px;margin:10px 0;text-decoration:none;color:inherit}}
.card:hover{{border-color:#e5383b}}h3{{margin:0 0 4px}}p{{margin:0 0 6px;color:#8b949e;font-size:14px}}
code{{font-size:12px;color:#6b7684}}.note{{color:#8b949e;font-size:13px;margin-top:18px;line-height:1.6}}</style></head>
<body><div class=w><h1>Football Analytics — running locally</h1>
{cards}
<p class=note>All of this runs on your CPU — no GPU, no tracking. The Track B analysis
(the GPU step) stays on Kaggle; bring its bundles into <code>runs/</code> to fill the
2D Replay. The Hub's "My analysis" tab uses an online database and will be empty offline;
everything else works. Stop the server with Ctrl+C in the terminal.</p></div></body></html>"""
    (REPO / "_local.html").write_text(html, encoding="utf-8")

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=8000)
    ap.add_argument("--open", action="store_true", help="open the landing page in your browser")
    ap.add_argument("--no-open", action="store_true", help=argparse.SUPPRESS)  # old flag; now the default
    a = ap.parse_args()
    print("Preparing local site …")
    stage_data()
    landing(a.port)
    url = f"http://localhost:{a.port}/_local.html"
    class Handler(http.server.SimpleHTTPRequestHandler):
        """Serve HTML/JSON as UTF-8, plus a tiny API so edits land in data/local/."""
        extensions_map = {**http.server.SimpleHTTPRequestHandler.extensions_map,
                          ".html": "text/html; charset=utf-8",
                          ".json": "application/json; charset=utf-8"}

        def end_headers(self):
            path = self.path.split("?")[0]
            if path.endswith((".html", ".json", ".js", ".css")):
                self.send_header("Cache-Control", "no-store")
            super().end_headers()

        def _send(self, code, obj):
            body = json.dumps(obj, ensure_ascii=False).encode("utf-8")
            self.send_response(code)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):
            if self.path.split("?")[0] == "/api/edits":
                out = {"ok": True, "dir": "data/local"}
                for kind, name in EDIT_FILES.items():
                    out[kind] = _read_json(LOCAL / name, {})
                return self._send(200, out)
            return super().do_GET()

        def do_POST(self):
            # Only this computer, only our own pages (a JSON body from another site
            # needs a CORS preflight, which this server never grants).
            host = self.client_address[0]
            if not (host in ("127.0.0.1", "::1") or host.startswith("::ffff:127.")):
                return self._send(403, {"ok": False, "error": "edits can only be saved from this computer"})
            origin = self.headers.get("Origin")
            if origin and origin.split("://", 1)[-1] != self.headers.get("Host", ""):
                return self._send(403, {"ok": False, "error": "wrong origin"})
            if not self.headers.get("Content-Type", "").startswith("application/json"):
                return self._send(415, {"ok": False, "error": "send JSON"})
            n = int(self.headers.get("Content-Length") or 0)
            if n <= 0 or n > MAX_BODY:
                return self._send(413, {"ok": False, "error": "body too large or empty"})
            try:
                body = json.loads(self.rfile.read(n).decode("utf-8"))
            except ValueError:
                return self._send(400, {"ok": False, "error": "bad JSON"})
            parts = self.path.split("?")[0].strip("/").split("/")
            if len(parts) == 3 and parts[:2] == ["api", "edits"] and parts[2] in EDIT_FILES:
                key = str(body.get("key", ""))
                if not KEY_RE.match(key):
                    return self._send(400, {"ok": False, "error": "bad key"})
                path = LOCAL / EDIT_FILES[parts[2]]
                data = _read_json(path, {})
                if body.get("delete"):
                    data.pop(key, None)
                elif isinstance(body.get("value"), dict):
                    data[key] = body["value"]
                else:
                    return self._send(400, {"ok": False, "error": "value must be an object"})
                _write_json(path, data)
                return self._send(200, {"ok": True, "file": f"data/local/{EDIT_FILES[parts[2]]}"})
            if len(parts) == 3 and parts[:2] == ["api", "repo"] and parts[2] in REPO_FILES:
                obj = body.get("data")
                if not isinstance(obj, dict):
                    return self._send(400, {"ok": False, "error": "data must be an object"})
                path = REPO_FILES[parts[2]]
                _write_json(path, obj)
                return self._send(200, {"ok": True, "file": f"data/{parts[2]}"})
            return self._send(404, {"ok": False, "error": "unknown endpoint"})
    Handler = functools.partial(Handler, directory=str(REPO))
    socketserver.TCPServer.allow_reuse_address = True
    with socketserver.TCPServer(("", a.port), Handler) as httpd:
        print(f"\nServing at {url}")
        print(f"  Hub:    http://localhost:{a.port}/hub/index.html")
        print(f"  Tagger: http://localhost:{a.port}/tagger/index.html")
        print(f"Your hub/tagger edits are saved in {LOCAL.relative_to(REPO)}{os.sep} (not uploaded to GitHub).")
        print("(Ctrl+C to stop)")
        if a.open and not a.no_open:
            try: webbrowser.open(url)
            except Exception: pass
        try:
            httpd.serve_forever()
        except KeyboardInterrupt:
            print("\nStopped.")

if __name__ == "__main__":
    main()
