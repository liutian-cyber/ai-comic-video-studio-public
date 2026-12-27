#!/usr/bin/env python3
"""Conservative video preflight: detect distributed image change beyond a global
translation/zoom. NOT a realism, lip-sync, acting, or commercial quality score.
Dependencies: ffmpeg, numpy, scipy. Manually specify the picture ROI to exclude
text overlays. Requires continuous action within a shot, not simply scene cuts.
"""
import argparse
import json
import subprocess
import time
import numpy as np
from scipy.ndimage import gaussian_filter, map_coordinates
from scipy.optimize import minimize

N = 192
FPS = 6
LAG = 3
MARGIN = 16
PIXEL_THRESHOLD = 18
MIN_ACTIVE_FRACTION = .035
MIN_ACTIVE_TILES = 6
MIN_PAIR_FRACTION = .30
Y, X = np.mgrid[0:N, 0:N].astype(np.float32)
C = (N - 1) / 2
INNER = (slice(MARGIN, -MARGIN), slice(MARGIN, -MARGIN))
ROI_GRID = (slice(MARGIN, -MARGIN, 4), slice(MARGIN, -MARGIN, 4))


def warp(frame, params, yy=Y, xx=X):
    s, dx, dy = params
    return map_coordinates(frame, [(yy-C)*s+C+dy, (xx-C)*s+C+dx],
                           order=1, mode="nearest", prefilter=False)


def grab(path, start, duration, roi):
    x, y, w, h = roi
    if min(x, y, w, h) < 0 or not w or not h or x+w > 1.00001 or y+h > 1.00001:
        raise ValueError("ROI must be normalized x,y,width,height")
    crop = f"crop=iw*{w}:ih*{h}:iw*{x}:ih*{y}"
    cmd = ["ffmpeg", "-nostdin", "-v","error", "-ss", str(start), "-i", path,
           "-t", str(duration), "-an", "-vf", f"{crop},fps={FPS},scale={N}:{N}:flags=area,format=gray",
           "-f","rawvideo","-pix_fmt","gray","-"]
    raw = subprocess.check_output(cmd, timeout=60)
    return np.frombuffer(raw,np.uint8).reshape(-1,N,N).astype(np.float32)


def measure(a, b):
    a = gaussian_filter(a, .8)
    b = gaussian_filter(b, .8)
    src = a[ROI_GRID]
    yy, xx = Y[ROI_GRID], X[ROI_GRID]
    def objective(p):
        d = warp(b,p,yy,xx)-src
        d -= np.median(d)
        return float(np.minimum(np.abs(d),30).mean())
    # Gross alignment only; intentionally limited to modest half-second camera motion.
    fit = minimize(objective, [1,0,0], method="Powell",
                   bounds=[(.92,1.08),(-10,10),(-10,10)],
                   options={"maxiter":12,"xtol":.01,"ftol":.002})
    # Do not use a fit worse than no transform.
    p = fit.x if fit.fun < objective([1,0,0]) else np.array([1,0,0])
    d=warp(b,p)[INNER]-a[INNER]; d-=np.median(d)
    moving=(np.abs(d)>PIXEL_THRESHOLD)
    frac=float(moving.mean())
    # 8 x 8 spatial tiles of 20 x 20 pixels
    tiles=int((moving.reshape(8,20,8,20).mean(axis=(1,3))>.12).sum())
    raw=b[INNER]-a[INNER]; raw-=np.median(raw)
    cut=bool((np.abs(raw)>PIXEL_THRESHOLD).mean()>.60 and frac>.48)
    dynamic=bool(not cut and frac>=MIN_ACTIVE_FRACTION and tiles>=MIN_ACTIVE_TILES)
    return {"residual_changed_fraction":round(frac,4),"active_tiles":tiles,
            "possible_cut":cut,"distributed_motion":dynamic,
            "alignment":[round(float(v),3) for v in p]}


def evaluate(frames):
    # Use 0.5-second gaps without overlap, ignoring a one-time cut.
    pairs=[measure(frames[i],frames[i+LAG]) for i in range(0,len(frames)-LAG,LAG)]
    noncut=[p for p in pairs if not p["possible_cut"]]
    pos=sum(p["distributed_motion"] for p in noncut)
    ratio=pos/max(1,len(noncut))
    state="MOTION_EVIDENCE" if len(noncut)>=3 and pos>=2 and ratio>=MIN_PAIR_FRACTION else "HOLD_INSUFFICIENT_DISTRIBUTED_MOTION"
    return {"sampled_frames":len(frames),"pairs":len(pairs),"noncut_pairs":len(noncut),
            "dynamic_pairs":pos,"dynamic_ratio":round(ratio,3),
            "median_changed_fraction":round(float(np.median([p["residual_changed_fraction"] for p in noncut])),4) if noncut else None,
            "max_changed_fraction":max((p["residual_changed_fraction"] for p in noncut),default=None),
            "max_active_tiles":max((p["active_tiles"] for p in noncut),default=0),
            "state":state,"pairs_detail":pairs,
            "limitation":"Motion-only triage; never a pass for visual realism, body motion, lip-sync, identity, or release."}


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("video")
    p.add_argument("--start",type=float,default=0)
    p.add_argument("--duration",type=float,default=5)
    p.add_argument("--roi",default=".07,.12,.86,.60",help="normalized x,y,w,h; manually exclude UI/text")
    p.add_argument("--synthetic-pan-zoom-control",action="store_true",
                   help="in-memory negative control derived solely from first frame; no media generated")
    a=p.parse_args()
    if a.start<0 or not 0<a.duration<=30: p.error("require start >=0 and duration in (0,30]")
    roi=tuple(map(float,a.roi.split(",")))
    t=time.monotonic();frames=grab(a.video,a.start,a.duration,roi)
    report=evaluate(frames)
    if a.synthetic_pan_zoom_control:
        control=np.stack([warp(frames[0],(1-.0025*i, .22*i, -.11*i)) for i in range(len(frames))])
        report["negative_control_pan_zoom"]=evaluate(control)
    report["seconds"]=round(time.monotonic()-t,3)
    report["start"]=a.start;report["duration_requested"]=a.duration;report["roi"]=roi
    print(json.dumps(report,ensure_ascii=False,indent=2))


if __name__=="__main__":
    main()
