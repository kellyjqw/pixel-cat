#!/usr/bin/env python3
"""实时模拟：随机行为的感知输入 → 渲染器 → 终端显示。Ctrl+C 退出。

    python3 live.py                     # 2 fps 感知，15 fps 渲染
    python3 live.py --perception-fps 0.5 --res 16 --palette 奶牛猫
    python3 live.py --params samples/params.jsonl   # 改为实时回放真实/样例参数

感知只在每个 tick 给出目标值（带噪声），两次 tick 之间全靠弹簧和 idle 动画。
"""
import argparse, json, random, sys, time
from renderer import PixelCat, PAL
from play_terminal import render

r = random.uniform
BEH = {
    "坐着张望": lambda: dict(stand=1, sit=1, curl=0, stretch=1, arch=0, speed=0, bow=0, tailUp=.05, tailCurl=-.2, wag=r(.05, .3), look=1),
    "散步": lambda: dict(stand=1, sit=0, curl=0, stretch=1.08, arch=0, bow=0, speed=r(.35, .9), tailUp=r(.65, 1), tailCurl=r(0, .7), wag=.15, yaw=0, pitch=r(-.1, .2), flip=1),
    "揣手趴": lambda: dict(stand=0, sit=0, curl=0, stretch=.85, arch=.15, bow=0, speed=0, tailUp=0, tailCurl=-.6, wag=.05, look=1),
    "睡觉": lambda: dict(stand=0, sit=0, curl=1, stretch=1, arch=0, bow=0, speed=0, tailUp=0, tailCurl=0, wag=.02, yaw=.1, pitch=.5),
    "打招呼": lambda: dict(stand=1, sit=0, curl=0, stretch=1, arch=.1, bow=0, speed=0, tailUp=1, tailCurl=.75, wag=.45, yaw=.9, pitch=-.35),
    "伸懒腰": lambda: dict(stand=1, bow=1, sit=0, curl=0, stretch=1.25, arch=-.5, speed=0, tailUp=.8, tailCurl=.2, wag=.1, yaw=0, pitch=-.5),
    "盯梢": lambda: dict(stand=.55, sit=0, curl=0, stretch=.92, arch=-.1, bow=0, speed=0, tailUp=.15, tailCurl=-.1, wag=1, yaw=0, pitch=.25),
}
BW = {"坐着张望": 3, "散步": 2, "揣手趴": 2, "睡觉": 1.5, "打招呼": 1, "伸懒腰": .7, "盯梢": 1}


class SimPerception:
    def __init__(self): self.beh, self.cur, self.end, self.face = None, None, 0, 1

    def tick(self, t):
        if t > self.end or not self.cur:
            self.beh = random.choices(list(BW), weights=list(BW.values()))[0]
            self.cur, self.end = BEH[self.beh](), t + r(4, 10)
            if self.cur.get("flip") and random.random() < .5: self.face = -self.face
            if self.cur.get("look"): self.cur["yaw"], self.cur["pitch"] = r(0, .9), r(-.5, .3)
        out = {k: v + r(-.07, .07) for k, v in self.cur.items() if k not in ("look", "flip")}
        if self.cur.get("look") and random.random() < .35:
            self.cur["yaw"], self.cur["pitch"] = r(0, 1), r(-.6, .35)
        out["face"] = self.face
        return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--perception-fps", type=float, default=2)
    ap.add_argument("--render-fps", type=float, default=15)
    ap.add_argument("--res", type=int, default=32, choices=[16, 32, 64])
    ap.add_argument("--palette", default="橘猫", choices=list(PAL))
    ap.add_argument("--scale", type=int, default=2)
    ap.add_argument("--params", help="改为按时间戳回放 params.jsonl")
    a = ap.parse_args()
    cat, sim = PixelCat(a.res, a.palette), SimPerception()
    rows = [json.loads(l) for l in open(a.params, encoding="utf-8") if l.strip()] if a.params else None
    i, label = 0, ""
    sys.stdout.write("\x1b[?25l\x1b[2J")
    start = last = time.monotonic(); next_tick = 0.0
    try:
        while True:
            now = time.monotonic(); t = now - start
            if rows is None and t >= next_tick:
                cat.set_targets(sim.tick(t)); next_tick = t + 1 / a.perception_fps
                label = f"感知 {a.perception_fps:g} fps · {sim.beh}"
            elif rows is not None:
                t_data = rows[0]["t"] + t
                while i < len(rows) and rows[i]["t"] <= t_data:
                    cats = rows[i]["cats"]; c = next((c for c in cats if c.get("primary")), cats[0] if cats else None)
                    if c: cat.set_targets(c["params"]); label = f"回放 {i + 1}/{len(rows)} · 猫 {c['track_id']} · stale {c['staleness_s']}s"
                    i += 1
                if i >= len(rows) and t_data > rows[-1]["t"] + 2: break
            fr = cat.step(now - last); last = now
            sys.stdout.write("\x1b[H" + render(fr, a.scale) + "\n\x1b[2K" + label + "\n")
            sys.stdout.flush()
            time.sleep(max(0, 1 / a.render_fps - (time.monotonic() - now)))
    except KeyboardInterrupt:
        pass
    finally:
        sys.stdout.write("\x1b[0m\x1b[?25h\n")


if __name__ == "__main__":
    main()
