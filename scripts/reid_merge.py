#!/usr/bin/env python3
"""Merge Track B fragments into stable player identities by appearance (re-ID).

Track B splits one player into many short track_ids. This reads the per-track
SigLIP appearance vectors (runs/<mid>/<mid>_track_embeddings.npz, saved by the
tracker) and the tracking CSV (team + time span per track), then merges tracks
that:
  * belong to the same team,
  * look alike (cosine similarity >= --sim), and
  * do NOT overlap in time beyond --conflict seconds (one player can't be two
    tracks at once).

Union-find, greedily joining the most-similar compatible pairs. Writes
runs/<mid>/report/<mid>_track_identity.csv (track_id, identity_id, team), which
build_player_ids and build_fmcards use to pool OCR votes and physical output per
player instead of per fragment.

  python scripts/reid_merge.py                 # all tracked matches
  python scripts/reid_merge.py <match_id> --sim 0.86 --selftest
"""
import argparse, csv, glob, sys, pathlib
from collections import defaultdict, Counter

ROOT = pathlib.Path(__file__).resolve().parent.parent
RUNS = ROOT / "runs"

def _find(parent, a):
    while parent[a] != a:
        parent[a] = parent[parent[a]]; a = parent[a]
    return a

def merge_tracks(emb, teams, tmin, tmax, sim=0.86, conflict=2.0):
    """emb: (n,d) float array; teams: list; tmin/tmax: lists of seconds.
    Returns a list of identity ids (0..k-1), one per track."""
    import numpy as np
    n = len(teams)
    if n == 0:
        return []
    E = np.asarray(emb, dtype="float32")
    E = E / (np.linalg.norm(E, axis=1, keepdims=True) + 1e-9)
    S = E @ E.T
    parent = list(range(n))
    members = {k: [k] for k in range(n)}
    pairs = []
    for i in range(n):
        for j in range(i + 1, n):
            if teams[i] == teams[j] and S[i, j] >= sim:
                pairs.append((float(S[i, j]), i, j))
    pairs.sort(reverse=True)
    for s, i, j in pairs:
        ri, rj = _find(parent, i), _find(parent, j)
        if ri == rj:
            continue
        clash = False
        for a in members[ri]:
            ta0, ta1 = tmin[a], tmax[a]
            for b in members[rj]:
                if min(ta1, tmax[b]) - max(ta0, tmin[b]) > conflict:
                    clash = True; break
            if clash:
                break
        if clash:
            continue
        parent[ri] = rj
        members[rj] += members[ri]; members[ri] = []
    roots, out = {}, []
    for k in range(n):
        out.append(roots.setdefault(_find(parent, k), len(roots)))
    return out

def track_footprints(csv_path):
    """track_id -> (team, tmin, tmax, nframes) from the tracking CSV."""
    team_votes = defaultdict(Counter); tmin = {}; tmax = {}; nf = Counter()
    with open(csv_path) as f:
        for r in csv.DictReader(f):
            if r.get("role") == "ball":
                continue
            tid = r["track_id"]
            try:
                t = float(r["video_seconds"])
            except (ValueError, KeyError):
                continue
            team_votes[tid][r.get("team", "unknown")] += 1
            tmin[tid] = min(tmin.get(tid, t), t); tmax[tid] = max(tmax.get(tid, t), t); nf[tid] += 1
    foot = {}
    for tid in team_votes:
        foot[tid] = (team_votes[tid].most_common(1)[0][0], tmin[tid], tmax[tid], nf[tid])
    return foot

def process(d, sim, conflict, min_frames):
    import numpy as np
    mid = d.name
    npz = glob.glob(str(d / "*_track_embeddings.npz"))
    trk = glob.glob(str(d / "*_tracking.csv"))
    if not npz or not trk:
        return None
    z = np.load(npz[0])
    ids = [str(int(t)) for t in z["track_ids"]]; emb = z["embeddings"]
    foot = track_footprints(trk[0])
    keep = [(i, tid) for i, tid in enumerate(ids) if foot.get(tid, (None, 0, 0, 0))[3] >= min_frames]
    if not keep:
        return None
    idx = [i for i, _ in keep]; kids = [tid for _, tid in keep]
    teams = [foot[tid][0] for tid in kids]
    tmin = [foot[tid][1] for tid in kids]; tmax = [foot[tid][2] for tid in kids]
    identity = merge_tracks(emb[idx], teams, tmin, tmax, sim, conflict)
    out = d / "report" / f"{mid}_track_identity.csv"
    out.parent.mkdir(exist_ok=True)
    with out.open("w", newline="", encoding="utf-8") as fo:
        w = csv.writer(fo); w.writerow(["track_id", "identity_id", "team"])
        for tid, iid, tm in zip(kids, identity, teams):
            w.writerow([tid, iid, tm])
    n_ident = len(set(identity))
    print(f"{mid:30s} {len(kids)} tracks -> {n_ident} identities "
          f"({len(kids)-n_ident} fragments merged)")
    return n_ident

def selftest():
    import numpy as np
    rng = np.random.default_rng(0)
    emb, teams, tmin, tmax, truth = [], [], [], [], []
    # 6 players (3 per team), each split into 3 time-disjoint fragments
    for pid in range(6):
        center = rng.normal(0, 1, 64)
        for frag in range(3):
            emb.append(center + rng.normal(0, 0.12, 64))
            teams.append("home" if pid < 3 else "away")
            t0 = frag * 30 + pid * 0.1
            tmin.append(t0); tmax.append(t0 + 20); truth.append(pid)
    # one adversarial pair: same-looking as player 0 but overlapping in time -> must NOT merge
    emb.append(np.asarray(emb[0]) + rng.normal(0, 0.05, 64)); teams.append("home")
    tmin.append(tmin[0]); tmax.append(tmax[0]); truth.append(99)
    ident = merge_tracks(np.array(emb), teams, tmin, tmax, sim=0.8, conflict=2.0)
    groups = defaultdict(set)
    for i, g in enumerate(ident):
        groups[g].add(truth[i])
    clean = sum(1 for g in groups.values() if len(g) == 1)
    overlap_ok = ident[-1] != ident[0]  # adversarial not merged into player 0
    print(f"selftest: {len(set(ident))} identities from {len(truth)} tracks; "
          f"{clean}/{len(groups)} groups pure; adversarial kept separate: {overlap_ok}")
    assert clean == len(groups), "re-ID merged different players"
    assert overlap_ok, "re-ID merged time-overlapping tracks"
    print("selftest PASSED")

def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("match_id", nargs="?")
    ap.add_argument("--sim", type=float, default=0.86)
    ap.add_argument("--conflict", type=float, default=2.0)
    ap.add_argument("--min-frames", type=int, default=5)
    ap.add_argument("--selftest", action="store_true")
    a = ap.parse_args()
    if a.selftest:
        selftest(); return 0
    ds = [RUNS / a.match_id] if a.match_id else sorted(d for d in RUNS.glob("*/") if d.is_dir())
    n = 0
    for d in ds:
        try:
            if process(d, a.sim, a.conflict, a.min_frames):
                n += 1
        except Exception as e:
            print(f"  ! {d.name}: {e}")
    print(f"\n{n} match(es) with appearance vectors. "
          f"(Matches tracked before this feature have none — re-run on Kaggle to get them.)")
    return 0

if __name__ == "__main__":
    sys.exit(main())
