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

None of this touches the Track B tracking (that's the GPU step — keep it on
Kaggle). Stop the server with Ctrl+C.

    python scripts/serve_local.py            # port 8000, no browser
    python scripts/serve_local.py --open     # ...and open the landing page
    python scripts/serve_local.py --port 8080
"""
import argparse, functools, http.server, shutil, socketserver, subprocess, sys, webbrowser
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
SITE = REPO / "site"

PAGES = [
    ("Tagger", "tagger/index.html", "Tag passes/shots on a match video (pick the file in the page)."),
    ("Liga Nusantara Hub", "hub/index.html", "Standings, fixtures, scorers, status, scouting."),
    ("2D Replay", "site/replay_viewer.html", "Animated tracking: trails, space control, team shape, heatmap."),
    ("Pressing & Physical", "site/pressing_physical.html", "PPDA press index + physical cards."),
    ("Matchday review (Pekan 8)", "site/md8_review.html", "Sofascore-style MD8 comparison. Switchable matchups live in the Hub → Scouting tab."),
]

def stage_data():
    hub = REPO / "hub"
    for f in ("ppda.json", "fmcards.json", "scouting_teams.json"):
        src = REPO / "data" / f
        if src.exists():
            shutil.copy2(src, SITE / f)
            shutil.copy2(src, hub / f)   # the hub's Analysis/Scouting tabs fetch these too
            print(f"  staged data/{f} -> site/ and hub/")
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
        """Serve HTML/JSON as UTF-8 so dashes and dots don't garble."""
        extensions_map = {**http.server.SimpleHTTPRequestHandler.extensions_map,
                          ".html": "text/html; charset=utf-8",
                          ".json": "application/json; charset=utf-8"}
    Handler = functools.partial(Handler, directory=str(REPO))
    socketserver.TCPServer.allow_reuse_address = True
    with socketserver.TCPServer(("", a.port), Handler) as httpd:
        print(f"\nServing at {url}")
        print(f"  Hub:    http://localhost:{a.port}/hub/index.html")
        print(f"  Tagger: http://localhost:{a.port}/tagger/index.html")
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
