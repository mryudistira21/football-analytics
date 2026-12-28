"""Generate notebooks/match_kaggle.ipynb (unattended runner for Kaggle)."""
import json, sys
from pathlib import Path

cells = []
def md(t): cells.append({"cell_type": "markdown", "metadata": {}, "source": t.strip("\n").splitlines(True)})
def code(t): cells.append({"cell_type": "code", "metadata": {"trusted": True}, "execution_count": None, "outputs": [], "source": t.strip("\n").splitlines(True)})

md("""
# Track B on Kaggle — runs while your browser is closed

**One-time:** Kaggle account with a verified phone number (needed for *Internet* and GPU).

**Each time**
1. Kaggle → *Create → New Notebook* → *File → Import Notebook* → upload this file.
2. Right panel → *Session options*: **Accelerator = GPU T4 x2**, **Internet = On**.
3. Edit cell 1 (which matches, period times, direction).
4. Top right **Save Version → Save & Run All (Commit) → Save**. You can close the browser now.
5. Later: open the notebook → *Output* (of that version) → download `deliverables/*.zip` and the smoke stills.

Two matches run at the same time (one per T4). A run may last up to 12 hours; a 2-match batch should take roughly 1.5–2 h (estimate). The GPU hours count against your weekly Kaggle quota (shown in your Kaggle settings).

**Resume after a failed run:** *Add Input* → *Notebook Output* → pick the previous version of this notebook, then commit again; finished chunks are copied in and skipped.

## Downloads: you usually do NOT need cookies
The setup installs the current yt-dlp PO-token plugin and starts a local BgUtils
provider. It requests YouTube's `mweb` client with a generated PO token, which addresses
missing stream URLs from the current YouTube SABR/PO-token rollout. This does not bypass
IP-based bot checks; only if YouTube still says "Sign in to confirm you're not a bot"
should you add a private Netscape cookies.txt dataset:

* **Cookies (lightweight).** In a browser where you're logged in to YouTube, export your
  cookies as a **Netscape `cookies.txt`** (e.g. the "Get cookies.txt LOCALLY" extension).
  Upload that one file as a **private Kaggle Dataset**, *Add Input*, and commit. The notebook
  finds any `cookies.txt` under `/kaggle/input/` and passes it to the downloader automatically.
  Re-export if it stops working — cookies expire.
* **Upload the mp4 (reliable).** Upload each video as a Kaggle Dataset (file named
  `<youtube-id>.mp4`, e.g. `OaY0vfIG4wI.mp4`), *Add Input*, and commit. The notebook links any
  `*.mp4` it finds and skips the download entirely.
""")

code("""
# 1 · What to run — edit, then Save & Run All (Commit)
# Batch for the Pekan 5 game at Persibangga (30 Nov): their 4 matches first, then PERSIBA vs Persinga.
# 2 run at once (one per T4); about 5-6 h for all five. Order = priority.
MATCHES = [
    "gresik_persibangga_20261126",    # Pekan 4  Gresik 2-1 Persibangga
    "persiba_persinga_20261126",      # Pekan 4  PERSIBA 0-1 Persinga
    "persinga_persibangga_20261122",  # Pekan 3  Persinga 1-1 Persibangga
    "persibangga_persibo_20261118",   # Pekan 2  Persibangga 2-1 Persibo
    "psf_persibangga_20261114",       # Pekan 1  PSF 2-0 Persibangga
]
# Next batch (after this one): "persiba_gresik_20261113", "persipa_persiba_20261117"

# Everything above already has its period times and video in the config. The attack direction
# is read from the data. Only fill this if something must be overridden, e.g.
OVERRIDES = {
    # "persiba_persinga_20261126": {"swap_teams": True},   # only if the smoke stills show the HOME team in ORANGE
}
BRANCH = "main"
READ_NUMBERS = True    # read shirt numbers with OCR (a bit slower; pre-fills player numbers in review)
MAKE_FULL_VIDEO = False  # also render a full annotated match video (boxes + ball + possession + clock + mini-map).
                         # Big files (~1-2 GB/match) and slower; download them from the output and put on Drive.

# YouTube bot check: if downloads fail, upload a Netscape cookies.txt as a private Kaggle Dataset
# and Add Input. The notebook auto-detects a cookie file under /kaggle/input (see the markdown above).
# Leave None to auto-detect. You may also set either the FILE or its DATASET FOLDER here; both work.
COOKIES_FILE = None
""")

code("""
# 2 · Setup (about 3–5 min)
import os, sys, json, glob, shutil, subprocess, time, re
from urllib.request import urlopen
from pathlib import Path

os.chdir("/kaggle/working")   # re-runnable: cell 3 chdir's into REPO and cell 4 deletes it,
                              # which would strand the kernel's cwd on a re-run without a restart

REPO, ROOT = Path("/kaggle/working/football-analytics"), Path("/kaggle/working/fa")
WORK, VIDEOS = Path("/tmp/work"), Path("/tmp/videos")   # not saved: keeps the output small
for d in (ROOT, WORK, VIDEOS):
    d.mkdir(parents=True, exist_ok=True)

if REPO.exists():
    shutil.rmtree(REPO)
subprocess.run(["git", "clone", "-q", "--depth", "1", "-b", BRANCH,
                "https://github.com/mryudistira21/football-analytics.git", str(REPO)], check=True)
subprocess.run([sys.executable, "-m", "pip", "install", "-q", "-r", str(REPO / "requirements.txt"),
                "git+https://github.com/roboflow/sports.git", "psutil",
                *(["easyocr"] if READ_NUMBERS else [])], check=True)

# Install a JavaScript runtime supported by the current BgUtils provider (Node >=22 or Deno >=2).
def _major_version(command):
    try:
        result = subprocess.run(command, capture_output=True, text=True, check=True)
        match = re.search(r"(\d+)", result.stdout + result.stderr)
        return int(match.group(1)) if match else 0
    except (OSError, subprocess.CalledProcessError):
        return 0

NODE_OK = shutil.which("node") is not None and _major_version(["node", "--version"]) >= 22
DENO_OK = shutil.which("deno") is not None and _major_version(["deno", "--version"]) >= 2

if not NODE_OK and not DENO_OK:
    print("Installing Deno 2 for the YouTube PO-token provider ...")
    subprocess.run("curl -fsSL https://deno.land/install.sh | sh", shell=True, check=True)
    os.environ["PATH"] = str(Path.home() / ".deno" / "bin") + os.pathsep + os.environ["PATH"]
    DENO_OK = _major_version(["deno", "--version"]) >= 2

if not NODE_OK and not DENO_OK:
    raise RuntimeError("BgUtils needs Node.js >=22 or Deno >=2.0; no supported runtime is available.")

# Set up BgUtils PO-token provider (version must match the Python plugin in requirements.txt).
POT_REPO = Path("/kaggle/working/bgutil-ytdlp-pot-provider")
if POT_REPO.exists():
    shutil.rmtree(POT_REPO)
subprocess.run(["git", "clone", "-q", "--depth", "1", "--branch", "2.0.2",
                "https://github.com/Brainicism/bgutil-ytdlp-pot-provider.git", str(POT_REPO)], check=True)

POT_SERVER = POT_REPO / "server"
if NODE_OK:
    subprocess.run(["npm", "ci", "--silent"], cwd=POT_SERVER, check=True)
    subprocess.run(["npx", "tsc"], cwd=POT_SERVER, check=True)
    POT_CMD = ["node", str(POT_SERVER / "build" / "main.js"),
               "--host", "127.0.0.1", "--port", "4416"]
    POT_CWD = POT_SERVER
else:
    subprocess.run(["deno", "install", "--allow-scripts=npm:canvas", "--frozen"],
                   cwd=POT_SERVER, check=True)
    POT_CMD = ["deno", "run", "--allow-env", "--allow-net", "--allow-ffi=.",
               "--allow-read=.", "../src/main.ts"]
    POT_CWD = POT_SERVER / "node_modules"

POT_LOG_FILE = open("/kaggle/working/bgutil-pot-provider.log", "w")
POT_PROCESS = subprocess.Popen(POT_CMD, cwd=POT_CWD, stdout=POT_LOG_FILE,
                               stderr=subprocess.STDOUT, start_new_session=True)

# Wait for the documented health endpoint and verify the running provider version.
POT_READY = False
POT_HEALTH = None
for _ in range(30):
    if POT_PROCESS.poll() is not None:
        break
    try:
        with urlopen("http://127.0.0.1:4416/ping", timeout=2) as response:
            POT_HEALTH = json.loads(response.read().decode("utf-8"))
        if POT_HEALTH.get("version") == "2.0.2":
            POT_READY = True
            break
    except Exception:
        time.sleep(1)

if not POT_READY:
    POT_LOG_FILE.flush()
    details = Path("/kaggle/working/bgutil-pot-provider.log").read_text(errors="replace")[-4000:]
    raise RuntimeError(
        f"BgUtils PO-token provider did not become healthy (reported: {POT_HEALTH}).\\n" + details
    )

# Official yt-dlp guidance recommends mweb with a PO-token provider for GVS requests.
# mweb is tried FIRST; if YouTube puts it in the SABR-only experiment (formats
# "missing a URL") or it has nothing >=480p, the downloader falls back on its own:
# default -> web_safari (HLS) -> tv -> android_vr -> all.
os.environ["YT_PLAYER_CLIENTS"] = "mweb"
print("BgUtils PO-token provider ready at http://127.0.0.1:4416")
print("YouTube player client:", os.environ["YT_PLAYER_CLIENTS"],
      "first, then automatic fallback (default, web_safari, tv, android_vr, all)")

# Config = repo config + your overrides (kept in the output for reference)
cfg = json.loads((REPO / "matches" / "persiba_2026-27.json").read_text())
# Matches outside the league schedule (friendlies, cups …) live in other_matches.json
_other = REPO / "matches" / "other_matches.json"
if _other.exists():
    _known = {m["match_id"] for m in cfg["matches"]}
    cfg["matches"] += [m for m in json.loads(_other.read_text()).get("matches", [])
                       if m.get("match_id") and m["match_id"] not in _known]
by_id = {m["match_id"]: m for m in cfg["matches"]}
for mid, ov in OVERRIDES.items():
    if mid not in by_id:
        raise SystemExit(f"Unknown match_id in OVERRIDES: {mid}")
    ov = dict(ov)
    if "periods" in ov:   # placeholders ("0:00", "0:00") keep whatever the config has
        merged = dict(by_id[mid].get("periods") or {})
        merged.update({k: v for k, v in ov["periods"].items() if v and list(v) != ["0:00", "0:00"]})
        ov["periods"] = merged
    by_id[mid].update({k: v for k, v in ov.items() if v is not None})
CFG = ROOT / "config.json"
CFG.write_text(json.dumps(cfg, indent=2))

# Resume: copy runs from an attached previous output; link uploaded videos
for prev in glob.glob("/kaggle/input/*/fa/runs/*") + glob.glob("/kaggle/input/*/*/fa/runs/*"):
    dst = ROOT / "runs" / Path(prev).name
    if not dst.exists():
        shutil.copytree(prev, dst)
        print("resumed from", prev)
for v in glob.glob("/kaggle/input/**/*.mp4", recursive=True):
    link = VIDEOS / Path(v).name
    if not link.exists():
        link.symlink_to(v)
        print("video from dataset:", v)

# YouTube cookies: accept a file OR a dataset folder in COOKIES_FILE, else auto-detect in the inputs.
def _pick_cookie(paths):
    files = [p for p in paths if Path(p).is_file()]
    return (next((p for p in files if "cookie" in Path(p).name.lower()), None)
            or next((p for p in files if p.lower().endswith(".txt")), None))

COOKIES = None
if COOKIES_FILE and Path(COOKIES_FILE).is_file():
    COOKIES = COOKIES_FILE
elif COOKIES_FILE and Path(COOKIES_FILE).is_dir():
    COOKIES = _pick_cookie(sorted(glob.glob(str(Path(COOKIES_FILE) / "**" / "*"), recursive=True)))
if not COOKIES:
    COOKIES = _pick_cookie(sorted(glob.glob("/kaggle/input/**/*", recursive=True)))

if COOKIES:
    print("using cookies:", COOKIES)
    head = ""
    try:
        head = Path(COOKIES).read_text(errors="ignore")[:200000]
    except Exception:
        pass
    if "youtube.com" not in head:
        print("  WARNING: no youtube.com entries in that file — the bot check may still block it. "
              "Re-export cookies while logged in to youtube.com.")
else:
    print("no cookie file found — downloading without cookies (upload one if YouTube blocks the download)")

print(subprocess.run(["nvidia-smi", "--query-gpu=index,name,memory.total", "--format=csv,noheader"],
                     capture_output=True, text=True).stdout)
GPUS = ",".join(str(i) for i in range(max(1, len(subprocess.run(["nvidia-smi", "-L"], capture_output=True, text=True).stdout.strip().splitlines()))))
print("GPUs used:", GPUS)

""")

code("""
# 3 · Run (smoke test + full match per match, one per GPU). Progress prints every 30 s.
os.chdir(REPO)
cmd = [sys.executable, "scripts/run_queue.py", "--config", str(CFG), "--matches", ",".join(MATCHES),
       "--root", str(ROOT), "--work", str(WORK), "--video-dir", str(VIDEOS), "--gpus", GPUS, "--download", "--no-db", *(["--read-numbers"] if READ_NUMBERS else [])]
if COOKIES:
    cmd += ["--cookies", COOKIES]
if MAKE_FULL_VIDEO:
    cmd += ["--full-video"]
proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
for line in proc.stdout:
    print(line, end="")
proc.wait()
print("exit code", proc.returncode)
""")

code("""
# 4 · Collect the deliverables (bundles + smoke stills + logs) in one folder
OUT = Path("/kaggle/working/deliverables"); OUT.mkdir(exist_ok=True)
for mid in MATCHES:
    run = ROOT / "runs" / mid
    for f in (list(run.glob("*_trackb_bundle.zip")) + list((run / "smoke").glob("smoke_preview.mp4"))
              + list((run / "smoke").glob("still_*.jpg")) + list((run / "smoke").glob("smoke_summary.json"))):
        dst = OUT / (f.name if f.suffix == ".zip" else f"{mid}_{f.name}")
        shutil.copy(f, dst)
    for vid in run.glob("*_tracked.mp4"):   # full annotated video: move (big, avoid duplicating on disk)
        dst = OUT / vid.name
        if not dst.exists():
            shutil.move(str(vid), str(dst))
    log = ROOT / "queue" / f"{mid}.log"
    if log.exists():
        shutil.copy(log, OUT / f"{mid}.log")
shutil.copy(CFG, OUT / "config_used.json")
shutil.rmtree(REPO, ignore_errors=True)   # code is on GitHub; keep the output small
for p in sorted(OUT.iterdir()):
    print(f"{p.name:60s} {p.stat().st_size/2**20:8.1f} MB")
st = ROOT / "queue" / "status.json"
if st.exists():
    print(json.dumps(json.loads(st.read_text()), indent=1))
else:
    print("Nothing ran — see the [skip] lines in step 3 (fill the period times, or mark a half-match 'partial': true).")
""")

nb = {"nbformat": 4, "nbformat_minor": 5,
      "metadata": {"kernelspec": {"display_name": "Python 3", "language": "python", "name": "python3"},
                   "language_info": {"name": "python"},
                   "kaggle": {"accelerator": "nvidiaTeslaT4", "isInternetEnabled": True, "isGpuEnabled": True}},
      "cells": cells}
Path(sys.argv[1]).write_text(json.dumps(nb, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
print("wrote", sys.argv[1])
