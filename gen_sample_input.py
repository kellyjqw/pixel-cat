#!/usr/bin/env python3
"""生成合成的感知输入样例（模拟检测器 + 关键点模型的输出）。

    python3 gen_sample_input.py > samples/input_perception.jsonl

场景（2 fps，共 24 秒）：咪咪坐着张望 → 起身走路 → 被沙发挡住后半身 →
走出画面 → 回来趴下 → 第二只猫豆豆进画面 → 咪咪蜷起来睡觉。
坐标是 1280×720 的图像像素，y 向下。关键点格式 [x, y, confidence]。
"""
import json, random

random.seed(7)
NAMES = ["nose", "left_eye", "right_eye", "left_ear", "right_ear", "neck",
         "left_shoulder", "right_shoulder", "spine_mid", "left_hip", "right_hip",
         "left_front_paw", "right_front_paw", "left_back_paw", "right_back_paw",
         "tail_root", "tail_mid", "tail_tip"]

# 侧视骨架，单位 = 体长（肩到髋），x 朝前，y 向下，地面 y=0
SK = {
 "sit": dict(nose=(.45,-1.35), le=(.36,-1.42), re=(.30,-1.42), ear=(.22,-1.62), neck=(.22,-1.2), sh=(.15,-1.0), spine=(0,-.7),
             hip=(-.15,-.3), fp=(.28,0), bp=(.1,0), tr=(-.35,-.12), tm=(-.3,-.02), tt=(.1,-.02)),
 "walk": dict(nose=(1.0,-1.05), le=(.88,-1.12), re=(.86,-1.12), ear=(.74,-1.31), neck=(.65,-.95), sh=(.5,-.75), spine=(0,-.84),
             hip=(-.5,-.75), fp=(.55,0), bp=(-.45,0), tr=(-.62,-.85), tm=(-.78,-1.25), tt=(-.68,-1.6)),
 "loaf": dict(nose=(.85,-.65), le=(.74,-.72), re=(.72,-.72), ear=(.6,-.92), neck=(.55,-.6), sh=(.4,-.4), spine=(0,-.48),
             hip=(-.4,-.4), fp=(.6,0), bp=(-.3,0), tr=(-.5,-.3), tm=(-.75,-.08), tt=(-.45,0)),
 "curl": dict(nose=(.4,-.22), le=(.32,-.3), re=(.3,-.3), ear=(.25,-.5), neck=(.25,-.3), sh=(.2,-.35), spine=(0,-.5),
             hip=(-.25,-.35), fp=(.3,0), bp=(-.2,0), tr=(-.38,-.2), tm=(-.25,0), tt=(.2,0)),
 "greet": dict(nose=(.7,-1.1), le=(.64,-1.18), re=(.48,-1.18), ear=(.56,-1.38), neck=(.6,-.95), sh=(.5,-.75), spine=(0,-.84),
             hip=(-.5,-.75), fp=(.5,0), bp=(-.5,0), tr=(-.62,-.85), tm=(-.66,-1.3), tt=(-.5,-1.62)),
}
PROBS = {"sit": {"sit": .9}, "walk": {"stand": .85}, "loaf": {"loaf": .9}, "curl": {"curl": .93}, "greet": {"stand": .8}}


def cat(track_id, pose, gx, gy, L, face, t, hide=(), wag=0.0, jit=3.0):
    s = SK[pose]
    def P(pt, conf=.9, dx=0):
        return [round(gx + face * (pt[0] + dx) * L + random.gauss(0, jit), 1),
                round(gy + pt[1] * L + random.gauss(0, jit), 1), round(min(.99, conf + random.gauss(0, .04)), 2)]
    tt = (s["tt"][0] + wag * random.choice([-.12, .12]), s["tt"][1])
    k = dict(nose=P(s["nose"]), left_eye=P(s["le"], .85), right_eye=P(s["re"], .8 if pose == "greet" else .45),
             left_ear=P(s["ear"]), right_ear=P(s["ear"], .8, -.08), neck=P(s["neck"], .8),
             left_shoulder=P(s["sh"]), right_shoulder=P(s["sh"], .6, .06), spine_mid=P(s["spine"], .75),
             left_hip=P(s["hip"]), right_hip=P(s["hip"], .6, .06),
             left_front_paw=P(s["fp"]), right_front_paw=P(s["fp"], .7, -.15),
             left_back_paw=P(s["bp"]), right_back_paw=P(s["bp"], .7, -.15),
             tail_root=P(s["tr"]), tail_mid=P(s["tm"], .8), tail_tip=P(tt, .7))
    if pose == "curl":
        for n in ("left_eye", "right_eye", "left_front_paw", "right_front_paw", "left_back_paw", "right_back_paw"):
            k[n][2] = .15
    for n in hide: k[n][2] = round(random.uniform(.02, .2), 2)
    xs = [v[0] for v in k.values() if v[2] >= .3]; ys = [v[1] for v in k.values() if v[2] >= .3]
    bbox = [round(min(xs) - 10, 1), round(min(ys) - 10, 1), round(max(xs) + 10, 1), round(max(ys) + 6, 1)]
    return dict(track_id=track_id, class_name="cat", score=round(.85 + random.random() * .12, 2), bbox=bbox,
                pose_probs=PROBS[pose], keypoints=k)


BACK = ["spine_mid", "left_hip", "right_hip", "left_back_paw", "right_back_paw", "tail_root", "tail_mid", "tail_tip"]
frames = []
t = 0.0
def add(dets):
    global t; frames.append(dict(t=round(t, 2), camera="living_room", image_size=[1280, 720], detections=dets)); t += .5

for i in range(6): add([cat(1, "sit", 520, 600, 170, 1, t)])                       # 坐着张望
for i in range(8): add([cat(1, "walk", 520 + i * 70, 610, 170, 1, t, wag=.2)])        # 走
for i in range(4): add([cat(1, "walk", 1080 + i * 35, 610, 170, 1, t, hide=BACK)])   # 被沙发挡住后半身
for i in range(4): add([])                                                         # 出画
for i in range(6): add([cat(1, "greet", 700, 620, 180, -1, t, wag=.6)])             # 回来，朝左打招呼
for i in range(6): add([cat(1, "loaf", 640, 630, 175, -1, t)])                      # 趴下
for i in range(6): add([cat(1, "loaf", 640, 630, 175, -1, t), cat(2, "walk", 150 + i * 60, 560, 120, 1, t, wag=.3)])  # 豆豆进来
for i in range(8): add([cat(1, "curl", 640, 640, 175, -1, t)] + ([cat(2, "sit", 520, 560, 120, 1, t)] if i < 4 else []))  # 睡觉

for f in frames: print(json.dumps(f, ensure_ascii=False))
