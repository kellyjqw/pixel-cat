#!/usr/bin/env python3
"""把感知输出（检测 + 关键点）映射成像素猫渲染器的连续参数。

输入：  input_perception.jsonl，每行一个推理 tick
输出：  params.jsonl，每行 {t, cats:[{track_id, primary, params, held, staleness_s}]}

    python3 map_perception.py samples/input_perception.jsonl > samples/params.jsonl

这是启发式映射，用于验证数据流；系数应该用你自家猫的真实视频重新标定。
关键规则：关键点置信度低于 CONF_MIN 时，对应参数保持上一次的值（held），
所以遮挡时剪影依然完整，只是不再更新那部分。
"""
import json, math, sys
from collections import defaultdict, deque

CONF_MIN = 0.3
HEAD_TO_BODY = 0.37  # 鼻尖到双耳中点 ≈ 0.37 个体长（侧视），用作尺度
DEFAULTS = dict(stand=1, sit=0, curl=0, stretch=1, arch=0, yaw=0, pitch=0,
                tailUp=.55, tailCurl=.2, wag=.1, speed=0, bow=0, face=1)

clamp = lambda v, lo, hi: max(lo, min(hi, v))


class Track:
    def __init__(self):
        self.p = dict(DEFAULTS)
        self.last_seen = None
        self.scale = None             # 体长（像素），EMA
        self.prev_center = None
        self.prev_t = None
        self.tip_angles = deque(maxlen=4)


tracks = defaultdict(Track)
primary = None


def kp(c, name):
    v = c["keypoints"].get(name)
    return v if v and v[2] >= CONF_MIN else None


def mid(a, b):
    if a and b: return [(a[0] + b[0]) / 2, (a[1] + b[1]) / 2, min(a[2], b[2])]
    return a or b


def angle_back(a, b, s):
    """a→b 的方向角，与渲染器同一约定：0 = 指向身后，+π/2 = 竖直向上。"""
    dx, dy = (b[0] - a[0]) * s, b[1] - a[1]
    return math.atan2(-dy, -dx)


def update(tr, c, t):
    held = []
    p = tr.p
    pose = max(c["pose_probs"], key=c["pose_probs"].get) if c["pose_probs"] else None
    if pose != getattr(tr, "pose", None):
        tr.tip_angles.clear(); tr.pose = pose        # 姿态切换时尾巴抖动窗口重来
    nose, tail_root = kp(c, "nose"), kp(c, "tail_root")
    sh = mid(kp(c, "left_shoulder"), kp(c, "right_shoulder"))
    hip = mid(kp(c, "left_hip"), kp(c, "right_hip"))
    ear = mid(kp(c, "left_ear"), kp(c, "right_ear"))
    le, re = kp(c, "left_eye"), kp(c, "right_eye")
    neck, spine = kp(c, "neck"), kp(c, "spine_mid")
    tmid, ttip = kp(c, "tail_mid"), kp(c, "tail_tip")
    paws = [kp(c, n) for n in ("left_front_paw", "right_front_paw", "left_back_paw", "right_back_paw")]
    x0, y0, x1, y1 = c["bbox"]
    ground = max([q[1] for q in paws if q] + [y1])

    # 尺度：优先用头部大小（遮挡下更稳），EMA 平滑
    if nose and ear:
        L = math.dist(nose[:2], ear[:2]) / HEAD_TO_BODY
        tr.scale = L if tr.scale is None else .8 * tr.scale + .2 * L
    L = tr.scale or max(x1 - x0, 1) * .6

    # 朝向
    a, b = (tail_root or hip), (nose or sh)
    if a and b and abs(b[0] - a[0]) > .15 * L: p["face"] = 1 if b[0] > a[0] else -1
    s = p["face"]

    def setp(k, v, ok):
        if ok: p[k] = round(v, 3)
        else: held.append(k)

    setp("stretch", clamp(math.dist(sh[:2], hip[:2]) / L if sh and hip else 0, .7, 1.3), bool(sh and hip and c["pose_probs"].get("curl", 0) < .5))
    setp("stand", clamp(((ground - sh[1]) / L - .4) / .35 if sh else 0, 0, 1), bool(sh))
    setp("sit", clamp(((hip[1] - sh[1]) / L) / .6 if sh and hip else 0, 0, 1), bool(sh and hip))
    setp("bow", clamp(((sh[1] - hip[1]) / L) / .4 if sh and hip else 0, 0, 1), bool(sh and hip))
    setp("curl", clamp(c["pose_probs"].get("curl", 0), 0, 1), True)
    if sh and hip and spine:
        lx = hip[0] + (sh[0] - hip[0]) * .5; ly = hip[1] + (sh[1] - hip[1]) * .5
        setp("arch", clamp((ly - spine[1]) / L / .12, -1, 1), True)
    else: held.append("arch")
    head = nose and ear
    setp("yaw", clamp(abs(le[0] - re[0]) / (.6 * HEAD_TO_BODY * L) if le and re else 0, 0, 1), bool(head))
    setp("pitch", clamp(((nose[1] - neck[1]) / L + .1) / .3 if nose and neck else 0, -1, 1), bool(nose and neck))
    if tail_root and tmid:
        a1 = angle_back(tail_root, tmid, s)
        setp("tailUp", clamp((a1 + .6) / 2.1, 0, 1), True)
        if ttip:
            a2 = angle_back(tmid, ttip, s)
            d = (a2 - a1 + math.pi) % (2 * math.pi) - math.pi
            setp("tailCurl", clamp(d / 1.5, -1, 1), True)
            tr.tip_angles.append(a2)
            if len(tr.tip_angles) >= 3:   # 用相对第一帧的环绕差，避免 ±π 处跳变
                ds = [(x - tr.tip_angles[0] + math.pi) % (2 * math.pi) - math.pi for x in tr.tip_angles]
                m = sum(ds) / len(ds)
                sd = math.sqrt(sum((x - m) ** 2 for x in ds) / len(ds))
                setp("wag", clamp(sd / .3, 0, 1), True)
        else: held += ["tailCurl", "wag"]
    else: held += ["tailUp", "tailCurl", "wag"]

    trunk = mid(sh, hip) or neck
    cx, cy = (trunk[0], trunk[1]) if trunk else ((x0 + x1) / 2, (y0 + y1) / 2)
    if tr.last_seen is not None and t - tr.last_seen > 1.0:
        tr.prev_center = None; tr.tip_angles.clear()   # 消失过：速度和抖动历史作废
    if tr.prev_center and t > tr.prev_t:
        v = math.dist((cx, cy), tr.prev_center) / L / (t - tr.prev_t)
        setp("speed", clamp(v / 1.0, 0, 1), True)
    tr.prev_center, tr.prev_t, tr.last_seen = (cx, cy), t, t
    return held


def main(path):
    for line in open(path, encoding="utf-8"):
        if not line.strip(): continue
        fr = json.loads(line)
        t = fr["t"]
        out, seen = [], set()
        for c in fr["detections"]:
            tr = tracks[c["track_id"]]
            held = update(tr, c, t)
            seen.add(c["track_id"])
            out.append(dict(track_id=c["track_id"], params=dict(tr.p), held=held, staleness_s=0.0,
                            area=(c["bbox"][2] - c["bbox"][0]) * (c["bbox"][3] - c["bbox"][1])))
        for tid, tr in tracks.items():   # 本帧没看到的猫：参数全部保持，staleness 增长
            if tid not in seen and tr.last_seen is not None:
                out.append(dict(track_id=tid, params=dict(tr.p), held=list(DEFAULTS), staleness_s=round(t - tr.last_seen, 2), area=0))
        if out:  # 主角带滞回：原主角消失不到 2 秒就继续当主角，否则换成看得见、面积最大的
            global primary
            cur = next((o for o in out if o["track_id"] == primary), None)
            best = cur if cur and cur["staleness_s"] < 2.0 else \
                max(out, key=lambda o: (o["staleness_s"] == 0, o["area"], -o["staleness_s"]))
            primary = best["track_id"]
            for o in out: o["primary"] = o is best; o.pop("area")
        print(json.dumps(dict(t=t, cats=out), ensure_ascii=False))


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "samples/input_perception.jsonl")
