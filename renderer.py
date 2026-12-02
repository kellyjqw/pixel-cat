#!/usr/bin/env python3
"""程序化像素猫渲染器（Python / numpy 版，与 index.html 中的 JS 版逻辑一致）。

    from renderer import PixelCat
    cat = PixelCat(res=32, palette="橘猫")
    cat.set_targets({"stand": 1, "sit": 1, "yaw": .8, "face": -1})
    frame = cat.step(1 / 15)      # 推进 dt 秒，返回帧 dict（width/height/palette/pixels）

坐标系：世界坐标固定为 32×32 单位，地面 y=29，y 向下；分辨率只改变采样密度。
"""
import math, random
import numpy as np

DEF = {  # 名称: (最小, 最大, 默认, 弹簧角频率)
    "stand": (0, 1, 1, 5), "sit": (0, 1, 0, 4), "curl": (0, 1, 0, 2.6), "stretch": (.7, 1.3, 1, 5),
    "arch": (-1, 1, 0, 5), "yaw": (0, 1, 0, 8), "pitch": (-1, 1, 0, 8), "tailUp": (0, 1, .55, 6),
    "tailCurl": (-1, 1, .2, 5), "wag": (0, 1, .1, 5), "speed": (0, 1, 0, 3), "bow": (0, 1, 0, 4),
}
PAL = {
    "橘猫": dict(base="#f08a2c", dark="#b04c18", light="#ffdcaa", eye="#7dff6a", nose="#ff8fa0", pat="tabby"),
    "狸花猫": dict(base="#a08a68", dark="#3e3326", light="#e3d6bb", eye="#c6e046", nose="#d0766a", pat="tabby", sf=4.6),
    "奶牛猫": dict(base="#5b6078", dark="#41455a", light="#f6f2ea", eye="#ffd23a", nose="#ff9db0", pat="tux"),
    "蓝灰": dict(base="#97a4b8", dark="#6c788c", light="#e7edf4", eye="#ffae35", nose="#ff9db0", pat="plain"),
    "纯剪影": dict(base="#ffe7c2", dark="#ffe7c2", light="#ffe7c2", eye="#0f0e13", nose="#ffe7c2", pat="sil"),
}
BG, SH = "#0f0e13", "#2e2a36"
NT, SEG_LEN, G, CX = 5, 2.3, 29.0, 16.0
MAX_SUB_DT = 1 / 60


def lerp(a, b, t): return a + (b - a) * t
def L2(p, q, t): return (lerp(p[0], q[0], t), lerp(p[1], q[1], t))


def mix_hex(a, b, t):
    A = [int(a[i:i + 2], 16) for i in (1, 3, 5)]; B = [int(b[i:i + 2], 16) for i in (1, 3, 5)]
    return "#" + "".join(f"{round(x + (y - x) * t):02x}" for x, y in zip(A, B))


def dseg(X, Y, a, b):
    bx, by = b[0] - a[0], b[1] - a[1]
    px, py = X - a[0], Y - a[1]
    h = np.clip((px * bx + py * by) / ((bx * bx + by * by) or 1), 0, 1)
    return np.hypot(px - bx * h, py - by * h), h


def dell(X, Y, c, rx, ry):
    return (np.hypot((X - c[0]) / rx, (Y - c[1]) / ry) - 1) * min(rx, ry)


def in_tri(X, Y, p):
    def s(a, b): return (b[0] - a[0]) * (Y - a[1]) - (b[1] - a[1]) * (X - a[0])
    d1, d2, d3 = s(p[0], p[1]), s(p[1], p[2]), s(p[2], p[0])
    neg = (d1 < 0) | (d2 < 0) | (d3 < 0); pos = (d1 > 0) | (d2 > 0) | (d3 > 0)
    return ~(neg & pos)


class Spring:
    __slots__ = ("v", "t", "d")
    def __init__(self, v): self.v = self.t = v; self.d = 0.0


class PixelCat:
    def __init__(self, res=32, palette="橘猫", seed=None):
        self.res, self.palette = res, palette
        self.rng = random.Random(seed)
        self.S = {k: Spring(d[2]) for k, d in DEF.items()}
        self.S["face"] = Spring(1.0)
        self.W = {k: d[3] for k, d in DEF.items()} | {"face": 7}
        self.ear = Spring(0.0); self.ear.t = 0
        self.tail = [Spring(0.0) for _ in range(NT)]
        self.t = 0.0; self.phase = 0.0; self.breath = 0.0
        self.blink_at, self.blink_end, self.tw_at = 2.0, 0.0, 4.0
        self.prev_hx = None; self.prev_hv = 0.0
        self.frame = None

    # ---------- 参数 ----------
    def set_targets(self, p):
        for k, v in p.items():
            if k in DEF:
                lo, hi = DEF[k][:2]; self.S[k].t = min(hi, max(lo, float(v)))
            elif k == "face":
                self.S["face"].t = -1.0 if v < 0 else 1.0

    def params(self):
        return {k: round(s.v, 3) for k, s in self.S.items()}

    # ---------- 时间推进 ----------
    def step(self, dt):
        n = max(1, math.ceil(dt / MAX_SUB_DT))
        for _ in range(n): self._sub(dt / n)
        self.frame = self._raster()
        return self.to_dict()

    def _sub(self, dt):
        self.t += dt; t = self.t; r = self.rng
        for k, s in self.S.items():
            w = self.W[k]; s.d += (w * w * (s.t - s.v) - 2 * w * s.d) * dt; s.v += s.d * dt
        e, ew = self.ear, 22
        e.d += (ew * ew * (0 - e.v) - .6 * ew * e.d) * dt; e.v += e.d * dt
        if t > self.tw_at: e.d += r.uniform(-14, 14); self.tw_at = t + r.uniform(3, 9)
        if t > self.blink_at: self.blink_end = t + .16; self.blink_at = t + r.uniform(2.5, 6)
        sp = self.S["speed"].v
        self.phase += dt * sp * 9; self.breath += dt * (2.1 + sp * 3)
        # 尾巴：每节一个弹簧，越靠尾尖越软；身体加速度和转身给一个冲量
        hx = 16 - 11 * self.S["stretch"].v / 2
        hv = 0 if self.prev_hx is None else (hx - self.prev_hx) / dt
        self.prev_hx = hx
        kick = max(-3, min(3, self.S["face"].d * .25 + (hv - self.prev_hv) * .002)); self.prev_hv = hv
        g = lambda k: self.S[k].v
        up, tc, wg = g("tailUp"), g("tailCurl"), g("wag")
        m = max(g("sit") * .85, g("curl"))
        for i, s in enumerate(self.tail):
            s.d += kick * (i + 1) * .5
            normal = lerp(-.6, 1.5, up) if i == 0 else tc * .42 + wg * .6 * math.sin(t * 8 + i * 1.1) * (i / NT) + .06 * math.sin(t * 1.3 + i * .7)
            tucked = -1.0 if i == 0 else -.42 + wg * .15 * math.sin(t * 6 + i)
            tg = lerp(normal, tucked, m); w = 14 - i * 2
            s.d += (w * w * (tg - s.v) - 2 * w * s.d) * dt; s.v += s.d * dt

    # ---------- 几何 ----------
    def _geo(self):
        g = lambda k: self.S[k].v
        k = 32 / self.res
        st, si, cu, sp, yaw, pit, bw = g("stand"), g("sit"), g("curl"), g("speed"), g("yaw"), g("pitch"), g("bow")
        br = 3.6 * (1 + .045 * math.sin(self.breath)) * (1 + .22 * cu)
        L = 11 * g("stretch") * (1 - .45 * cu) * (1 - .25 * si)
        bob = sp * .45 * abs(math.sin(self.phase))
        lf = 5.2 * st * (1 - cu) * (1 - .75 * bw); lr = 5.2 * st * (1 - si) * (1 - cu)
        hip = (CX - L / 2, G - lr - br - bob); sh = (CX + L / 2, G - lf - br * .95 - bob)
        hip = L2(hip, (CX - 2.5, G - br), si); sh = L2(sh, (CX + 2.2, G - br - 8.5), si)
        hip = L2(hip, (CX - 3.2, G - br), cu); sh = L2(sh, (CX + 3.2, G - br - .2), cu)
        ax, ay = sh[0] - hip[0], sh[1] - hip[1]; al = math.hypot(ax, ay) or 1; nx, ny = -ay / al, ax / al
        arch = g("arch") * 2.2 + cu * 1.6
        mid = ((hip[0] + sh[0]) / 2 - nx * arch, (hip[1] + sh[1]) / 2 - ny * arch)
        body = [((1 - u) ** 2 * hip[0] + 2 * u * (1 - u) * mid[0] + u * u * sh[0],
                 (1 - u) ** 2 * hip[1] + 2 * u * (1 - u) * mid[1] + u * u * sh[1]) for u in (i / 6 for i in range(7))]
        hc = (sh[0] + (3.3 - 1.3 * yaw) * (1 - .55 * si), sh[1] - 3.4 - 1.4 * si + pit * 2.6 + bw * 1.5)
        hc = L2(hc, (sh[0] + 3.0, G - br * 1.25 - 1.4), cu)
        hrx, hry = 3.3 + .25 * yaw, 2.9
        mz = (hc[0] + lerp(2.7, 0, yaw), hc[1] + lerp(.9, 1.15, yaw))
        eh, ew, tw = max(3, 2.3 * k), max(1.5, 1.15 * k), self.ear.v
        def ear(b, side): return [(b[0] - ew, b[1]), (b[0] + ew, b[1]), (b[0] + lerp(.35, side * .6, yaw) + tw * side, b[1] - eh)]
        earN = ear((hc[0] + lerp(-.3, 1.9, yaw), hc[1] - hry + .8), 1)
        earF = ear((hc[0] + lerp(-2.1, -1.9, yaw), hc[1] - hry + 1), -1)
        strd, lift, lw = 2.3 * sp, 1.4 * sp, max(1, .6 * k)
        def foot(a, o): return (a[0] + strd * math.sin(self.phase + o), G - max(0, math.cos(self.phase + o)) * lift)
        aF, aR = (sh[0] - .6, sh[1] + 1.2), (hip[0] + .6, hip[1] + 1.2)
        near, far = [], []
        if lf > .6:
            near.append((aF, foot(aF, 0))); f2 = (aF[0] + .9, aF[1]); far.append((f2, foot(f2, math.pi)))
        elif cu < .5:
            near.append(((sh[0] + .3, G - .9), (sh[0] + 2.7, G - .9)))
        if lr > .6:
            near.append((aR, foot(aR, math.pi))); r2 = (aR[0] + .9, aR[1]); far.append((r2, foot(r2, 0)))
        if si > .3 and cu < .5: near.append(((hip[0] + .6, G - .85), (hip[0] + 3.6, G - .85)))
        thigh = dict(c=(hip[0] + .9, hip[1] + .2), rx=br * 1.02 * si, ry=br * .95 * si) if si > .3 and cu < .5 else None
        m = max(si * .85, cu)
        tb = (hip[0] - br * .8, hip[1] - br * .25 * (1 - m)); a, p, tp = 0.0, tb, [tb]
        for s in self.tail:
            a += s.v; p = (p[0] - math.cos(a) * SEG_LEN, min(G - .7, p[1] - math.sin(a) * SEG_LEN)); tp.append(p)
        return dict(k=k, br=br, hip=hip, sh=sh, body=body, hc=hc, hrx=hrx, hry=hry, mz=mz, earN=earN, earF=earF,
                    near=near, far=far, thigh=thigh, tp=tp, yaw=yaw, pit=pit, cu=cu, lw=lw, axis=(ax / al, ay / al), m=m)

    # ---------- 光栅化 ----------
    def _raster(self):
        q, R, P = self._geo(), self.res, PAL[self.palette]
        pat, k = P["pat"], q["k"]
        f0 = self.S["face"].v; f = math.copysign(max(.18, abs(f0)), f0 or 1)
        ii, jj = np.meshgrid(np.arange(R), np.arange(R))
        X = CX + ((ii + .5) * k - CX) / f; Y = (jj + .5) * k
        fb = np.zeros((R, R), np.uint8)
        tw = max(.8, .6 * k)

        def paint(mask, col):
            fb[mask] = col if np.isscalar(col) else col[mask]

        def tail_paint():
            for s in reversed(range(NT)):          # 低编号的节覆盖高编号的（与 JS 一致）
                d, _ = dseg(X, Y, q["tp"][s], q["tp"][s + 1])
                paint(d <= max(tw, .95 - s * .05), 3 if pat == "tabby" and s % 2 else 2)

        def seg_mask(segs):
            m = np.zeros((R, R), bool)
            for a, b in segs: m |= dseg(X, Y, a, b)[0] <= q["lw"]
            return m

        # 从后往前画
        paint(seg_mask(q["far"]), 5)
        if q["m"] <= .5: tail_paint()
        paint(in_tri(X, Y, q["earF"]), 5 if q["yaw"] < .5 else 2)
        # 身体：到 6 段折线的最近距离，记下沿身体的 u 和垂直方向的 v
        best = np.full((R, R), 1e9); bi = np.zeros((R, R), int); bh = np.zeros((R, R))
        for s in range(6):
            d, h = dseg(X, Y, q["body"][s], q["body"][s + 1]); w = d < best
            best[w], bi[w], bh[w] = d[w], s, h[w]
        u = (bi + bh) / 6; rr = q["br"] * (1.05 - .1 * u)
        B = np.array(q["body"])
        cxp = B[bi, 0] + (B[bi + 1, 0] - B[bi, 0]) * bh; cyp = B[bi, 1] + (B[bi + 1, 1] - B[bi, 1]) * bh
        v = -(X - cxp) * q["axis"][1] + (Y - cyp) * q["axis"][0]
        if pat == "sil": bc = np.full((R, R), 2)
        elif pat == "tabby": bc = np.where(v > rr * .45, 4, np.where((((u * P.get("sf", 3.2) + .15) % 1) < .33) & (v < rr * .3), 3, 2))
        elif pat == "tux": bc = np.where(((u > .7) & (v > -rr * .2)) | (v > rr * .6), 4, 2)
        else: bc = np.where(v > rr * .5, 4, 2)
        paint(best <= rr, bc.astype(np.uint8))
        paint(dseg(X, Y, q["sh"], q["hc"])[0] <= 2.3, np.where((pat == "tux") & (Y > q["sh"][1]), 4, 2).astype(np.uint8))
        if q["thigh"]:
            t_ = q["thigh"]
            paint(dell(X, Y, t_["c"], t_["rx"], t_["ry"]) <= 0,
                  np.where((pat == "tabby") & ((((X * .5) % 1) + 1) % 1 < .3), 3, 2).astype(np.uint8))
        paint(seg_mask(q["near"]), np.where((pat == "tux") & (Y > G - 1.7), 4, 2).astype(np.uint8))
        if q["m"] > .5: tail_paint()
        hc = q["hc"]
        paint(dell(X, Y, hc, q["hrx"], q["hry"]) <= 0,
              np.where((pat == "tabby") & (Y < hc[1] - 1.2) & (np.abs(X - hc[0]) < .7), 3, 2).astype(np.uint8))
        paint(dell(X, Y, q["mz"], 1.55, 1.25) <= 0, 2 if pat == "sil" else 4)
        paint(in_tri(X, Y, q["earN"]), 2)
        # 地面阴影
        jg = min(R - 1, int(G // k)); lo, hi = q["hip"][0] - q["br"] - 1, max(q["sh"][0], hc[0]) + 1
        row = fb[jg]; row[(X[jg] > lo) & (X[jg] < hi) & (row == 0)] = 1
        # 眼睛、鼻子
        def put(w, c):
            i = math.floor((CX + (w[0] - CX) * f) / k); j = math.floor(w[1] / k)
            if 0 <= i < R and 0 <= j < R and fb[j, i] > 1: fb[j, i] = c
        shut = self.t < self.blink_end or q["cu"] > .55
        ey, eye_c = hc[1] - .35 + q["pit"] * .25, (2 if pat == "sil" else 3) if shut else 6
        if not (shut and R < 32):
            put((hc[0] + lerp(1.5, 1.3, q["yaw"]), ey), eye_c)
            if q["yaw"] > .5: put((hc[0] - 1.3, ey), eye_c)
        if R >= 32 and q["yaw"] > .5 and pat != "sil": put((hc[0], hc[1] + 1.2), 7)
        return fb

    def palette_hex(self):
        P = PAL[self.palette]
        return [BG, SH, P["base"], P["dark"], P["light"], mix_hex(P["base"], BG, .4), P["eye"], P["nose"]]

    def to_dict(self):
        return dict(width=self.res, height=self.res, palette=self.palette_hex(), pixels=self.frame.ravel().tolist())
