#!/usr/bin/env python3
"""params.jsonl → 输出帧（Python 渲染器，不需要浏览器）。

    python3 render.py samples/params.jsonl > samples/output_frames_32.jsonl
    python3 render.py samples/params.jsonl --fps 10 --res 16 --palette 奶牛猫 > out16.jsonl

参数在各自的时间戳生效，渲染器按 --fps 连续输出帧，中间由弹簧插值。
"""
import argparse, json, sys
from renderer import PixelCat, PAL


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("params", nargs="?", default="samples/params.jsonl")
    ap.add_argument("--fps", type=float, default=10)
    ap.add_argument("--res", type=int, default=32, choices=[16, 32, 64])
    ap.add_argument("--palette", default="橘猫", choices=list(PAL))
    ap.add_argument("--seed", type=int, default=0)
    a = ap.parse_args()
    rows = [json.loads(l) for l in open(a.params, encoding="utf-8") if l.strip()]
    cat = PixelCat(a.res, a.palette, seed=a.seed)
    dt, t, i, cur = 1 / a.fps, rows[0]["t"], 0, None
    end = rows[-1]["t"] + 1.0
    while t <= end + 1e-9:
        while i < len(rows) and rows[i]["t"] <= t + 1e-9:
            cats = rows[i].get("cats", [])
            cur = next((c for c in cats if c.get("primary")), cats[0] if cats else cur)
            if cur: cat.set_targets(cur["params"])
            i += 1
        fr = cat.step(dt)
        print(json.dumps(dict(t=round(t, 3), track_id=cur and cur["track_id"],
                              staleness_s=cur and cur.get("staleness_s", 0), **fr)))
        t += dt


if __name__ == "__main__":
    main()
