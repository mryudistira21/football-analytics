#!/usr/bin/env python3
"""Tracking CSV -> compact replay JSON. Downsamples to TARGET_FPS; each kept frame
[t_ms, period, [team,tid,x10,y10,...], [bx10,by10]|0, cam]. team 0=home 1=away 2=other."""
import csv, json, sys, os
from collections import defaultdict
TARGET_FPS=2.5
def convert(csv_path, out_path):
    frames=defaultdict(lambda: {"t":None,"p":[],"b":0,"per":1,"cam":""})
    with open(csv_path) as f:
        for row in csv.DictReader(f):
            fr=int(row["frame"]); fo=frames[fr]
            fo["t"]=float(row["video_seconds"]); fo["per"]=int(row["period"]); fo["cam"]=row["camera_state"]
            if not row["x"] or row["x"]=="": continue
            x=round(float(row["x"])*10); y=round(float(row["y"])*10)
            if row["role"]=="ball": fo["b"]=[x,y]
            else:
                t={"home":0,"away":1}.get(row["team"],2)
                fo["p"] += [t,int(row["track_id"]),x,y]
    keys=sorted(frames)
    if not keys: return 0
    # downsample by time
    out=[]; last=-9
    per_bounds={}
    for k in keys:
        fo=frames[k]
        if fo["t"] is None: continue
        if fo["t"]-last < 1.0/TARGET_FPS: continue
        last=fo["t"]
        out.append([int(fo["t"]*1000), fo["per"], fo["p"], fo["b"], fo["cam"][:1]])
    data={"fps":TARGET_FPS,"pitch":[105,68],"frames":out}
    json.dump(data, open(out_path,"w"), separators=(",",":"))
    return len(out)
if __name__=="__main__":
    mid=sys.argv[1]; csvp=f"runs/{mid}/{mid}_tracking.csv"; outp=f"site/replay/{mid}.json"
    os.makedirs("site/replay",exist_ok=True)
    n=convert(csvp,outp); sz=os.path.getsize(outp)/1024
    print(f"{mid}: {n} frames, {sz:.0f} KB")
