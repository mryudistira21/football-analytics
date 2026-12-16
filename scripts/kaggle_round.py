#!/usr/bin/env python3
"""Kaggle run lists for a whole round, split across accounts.

Each Kaggle session has 2x T4 and runs one match per GPU at a time, so a round's
matches are split into N lists (one per account). Paste each list into the
MATCHES cell of the Track B Kaggle notebook (notebooks/match_kaggle.ipynb).

  python scripts/kaggle_round.py 8                 # round 8, 2 accounts (default)
  python scripts/kaggle_round.py 8 --accounts 2    # same
  python scripts/kaggle_round.py 8,9 --group B     # rounds 8-9, Group B only
  python scripts/kaggle_round.py 8 --json          # machine-readable split

A match is "ready" when it has a match_id, a video link and 1st/2nd-half times.
"""
import argparse, json, re, pathlib, sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
CFG = ROOT / "matches" / "persiba_2026-27.json"

def rnum(r):
    m = re.search(r"\d+", r or ""); return m.group() if m else r

def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("rounds", help='round(s): "8", "8,9" or "all"')
    ap.add_argument("--accounts", type=int, default=2)
    ap.add_argument("--group", help="A, B or C")
    ap.add_argument("--json", action="store_true", help="output the split as JSON")
    a = ap.parse_args()

    matches = json.loads(CFG.read_text(encoding="utf-8")).get("matches", [])
    want = None if a.rounds.lower() == "all" else {rnum(x) for x in a.rounds.split(",")}

    ready, not_ready = [], []
    for m in matches:
        if want is not None and rnum(m.get("round", "")) not in want:
            continue
        if a.group and m.get("group") != a.group:
            continue
        mid = m.get("match_id")
        ok = bool(mid) and str(m.get("video_url", "")).startswith("http") and bool(m.get("periods", {}).get("1"))
        (ready if ok else not_ready).append((m, mid))

    if not ready:
        print("No ready matches for that selection.")
        if not_ready:
            print("Not ready (missing id/video/times):")
            for m, _ in not_ready:
                print(f"  - {m.get('round')} {m['home']} vs {m['away']}")
        return 1

    n = max(1, a.accounts)
    buckets = [[] for _ in range(n)]
    for i, (m, mid) in enumerate(ready):          # round-robin keeps the load even
        buckets[i % n].append(mid)

    if a.json:
        print(json.dumps({"rounds": a.rounds, "accounts": n,
                          "split": {f"account_{i+1}": b for i, b in enumerate(buckets)}}, indent=1))
        return 0

    print(f"Round {a.rounds}: {len(ready)} ready match(es) across {n} account(s).\n"
          f"Paste each MATCHES into the Kaggle notebook's first cell, run the notebook, "
          f"then download each <match_id>_trackb_bundle.zip into runs/.\n")
    for i, b in enumerate(buckets):
        print(f"# --- Kaggle account {i+1} ({len(b)} matches) ---")
        print("MATCHES = [" + ", ".join(f'"{x}"' for x in b) + "]\n")
    if not_ready:
        print("Skipped (missing id/video/times — add them to the config first):")
        for m, _ in not_ready:
            print(f"  - {m.get('round')} {m['home']} vs {m['away']}")
    return 0

if __name__ == "__main__":
    sys.exit(main())
