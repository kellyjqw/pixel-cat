# pixel-cat：程序化像素猫原型

用连续参数驱动的像素猫：感知（检测 + 关键点）→ 参数映射 → 弹簧平滑 → 32×32（或 16/64）帧缓冲 → LED 点阵 / 屏幕。

```
摄像头 ─► 检测/跟踪/关键点 ─► input_perception.jsonl
                                  │  map_perception.py
                                  ▼
                            params.jsonl  ─► index.html（渲染器）─► output_frames_32.jsonl ─► LED 驱动
```

## 文件

| 文件 | 作用 |
|---|---|
| `index.html` | 渲染器（JS）+ 调参界面。浏览器直接打开即可，无依赖。 |
| `renderer.py` | 渲染器（Python / numpy），与 JS 版逻辑一致，可直接用于树莓派等硬件。 |
| `render.py` | `params.jsonl` → 输出帧，不需要浏览器。 |
| `live.py` | 终端实时模拟：随机感知输入（或回放 `params.jsonl`）→ 渲染 → 终端显示。 |
| `play_terminal.py` | 在终端播放已有的输出帧。 |
| `map_perception.py` | 感知输出 → 渲染参数的启发式映射（遮挡保持、尾巴抖动、主角滞回）。 |
| `gen_sample_input.py` | 生成合成的感知输入样例。 |
| `samples/input_perception.jsonl` | **输入样例**：48 个 tick（2 fps，24 秒），含遮挡、出画、双猫。 |
| `samples/params.jsonl` | **中间数据**：每个 tick 每只猫的渲染参数。 |
| `samples/output_frames_32.jsonl` | **输出样例**：按 10 fps 连续输出的 32×32 帧（调色板索引），由 `render.py` 生成。 |
| `samples/output_frame_32_example.json` | 单帧，按行排版，方便看格式。 |
| `samples/preview_contact_sheet.png` | 输出帧预览（每 2 秒一张）。 |

## 在终端里跑

依赖：Python 3 + numpy（`pip install numpy`）。终端需要支持 24 位真彩色，macOS Terminal、iTerm2、VS Code 终端都可以。

```bash
# 实时模拟感知 → 渲染 → 终端显示（Ctrl+C 退出）
python3 live.py
python3 live.py --perception-fps 0.5 --res 16 --palette 奶牛猫

# 完整流水线：生成输入 → 映射参数 → 渲染帧 → 播放
python3 gen_sample_input.py > samples/input_perception.jsonl
python3 map_perception.py samples/input_perception.jsonl > samples/params.jsonl
python3 render.py samples/params.jsonl > samples/output_frames_32.jsonl
python3 play_terminal.py samples/output_frames_32.jsonl

# 或者跳过存帧，直接实时回放参数
python3 live.py --params samples/params.jsonl
```

`render.py` / `live.py` 的选项：`--res 16|32|64`，`--palette 橘猫|狸花猫|奶牛猫|蓝灰|纯剪影`；`render.py` 还有 `--fps`（默认 10）。

在 `index.html` 里点"回放 params.jsonl"选择文件，即可按时间戳回放。

## 输入格式：`input_perception.jsonl`

每行一个推理 tick：

```json
{"t": 3.5, "camera": "living_room", "image_size": [1280, 720],
 "detections": [
   {"track_id": 1, "class_name": "cat", "score": 0.93,
    "bbox": [x0, y0, x1, y1],
    "pose_probs": {"stand": 0.85},
    "keypoints": {"nose": [x, y, conf], "left_eye": [...], ...}}
 ]}
```

- 坐标是图像像素，y 向下。`detections` 为空表示画面里没有猫。
- `pose_probs` 来自姿态分类头；目前只用到 `curl`（蜷成团），因为这种姿态从关键点很难判断。
- 18 个关键点是自定义 schema：参考 AP-10K 四足关键点，补了 `tail_mid`、`tail_tip`、`spine_mid`：
  `nose, left_eye, right_eye, left_ear, right_ear, neck, left_shoulder, right_shoulder, spine_mid, left_hip, right_hip, left_front_paw, right_front_paw, left_back_paw, right_back_paw, tail_root, tail_mid, tail_tip`
- `conf < 0.3` 视为缺失。样例中 t=7–8.5 秒被沙发挡住后半身，这段时间尾巴和臀部的置信度很低。

## 中间格式：`params.jsonl`

```json
{"t": 9.0, "cats": [
  {"track_id": 1, "primary": true, "staleness_s": 0.5,
   "params": {"stand": 1, "sit": 0, "curl": 0, "stretch": 0.91, "arch": 0.1, "yaw": 0.1, "pitch": 0.05,
              "tailUp": 0.86, "tailCurl": 0.31, "wag": 0.36, "speed": 0.38, "bow": 0.04, "face": 1},
   "held": ["tailUp", "tailCurl", "wag"]}]}
```

| 参数 | 范围 | 含义 |
|---|---|---|
| `stand` | 0–1 | 腿伸直程度（0 = 趴下） |
| `sit` | 0–1 | 坐姿（后半身着地、前半身立起） |
| `curl` | 0–1 | 蜷成团 |
| `stretch` | 0.7–1.3 | 身体长度 |
| `arch` | −1–1 | 背的弧度（正 = 拱起） |
| `bow` | 0–1 | 前低后高（伸懒腰） |
| `yaw` | 0–1 | 头转向镜头（0 = 侧脸，1 = 正脸） |
| `pitch` | −1–1 | 低头为正 |
| `tailUp` | 0–1 | 尾根角度（0 = 下垂向后，1 = 竖直） |
| `tailCurl` | −1–1 | 尾巴弯曲（正 = 尾尖朝前卷） |
| `wag` | 0–1 | 尾尖抖动强度（最近 3–4 个 tick 的角度标准差） |
| `speed` | 0–1 | 移动速度（1 ≈ 每秒 1 个体长） |
| `face` | ±1 | 朝右 / 朝左 |

- `held`：本 tick 没有足够关键点、保持上一次值的参数。
- `staleness_s`：距离上次看到这只猫的秒数。渲染器目前**没有**用它；计划用来让剪影渐暗。
- `primary`：主角带滞回，原主角消失不到 2 秒就继续当主角。双猫布局**尚未实现**，渲染器只画 primary。

## 输出格式：帧缓冲

```json
{"t": 15.0, "track_id": 1, "staleness_s": 0.0, "width": 32, "height": 32,
 "palette": ["#0f0e13", "#2e2a36", "#f08a2c", "#b04c18", "#ffdcaa", "#965822", "#7dff6a", "#ff8fa0"],
 "pixels": [0, 0, 2, ...]}
```

`pixels` 长度为 width×height，按行优先排列。调色板索引含义：

| 索引 | 含义 |
|---|---|
| 0 | 背景（LED 关） |
| 1 | 地面阴影 |
| 2 | 主色 |
| 3 | 深色（条纹、闭眼） |
| 4 | 浅色（肚子、口鼻、爪） |
| 5 | 远侧肢体（主色压暗） |
| 6 | 眼睛 |
| 7 | 鼻子 |

接硬件时只需要做一层"索引 → RGB → gamma"，然后推到 WLED（DDP/E1.31）、HUB75（`rpi-rgb-led-matrix`）或 Pixoo 的 API。

## Python API

```python
from renderer import PixelCat
cat = PixelCat(res=32, palette="橘猫", seed=0)
cat.set_targets({"stand": 1, "sit": 1, "yaw": .8, "face": -1})
frame = cat.step(1 / 15)   # 推进 dt 秒，返回帧 dict，格式同上
cat.params()               # 当前（弹簧后的）参数
```

## JS API（浏览器控制台或 playwright 可用）

```js
pixelcat.setSim(false)
pixelcat.setTargets({stand: 1, sit: 1, yaw: .8, face: -1})
pixelcat.setResolution(16)      // 16 / 32 / 64
pixelcat.setPalette('奶牛猫')   // 橘猫 / 狸花猫 / 奶牛猫 / 蓝灰 / 纯剪影
pixelcat.getParams()            // 当前（弹簧后的）参数
pixelcat.getFrame()             // 当前帧，格式同上
```

## 已知局限

- 样例输入是合成数据。`map_perception.py` 里的系数（例如 `HEAD_TO_BODY`、各阈值）需要用真实视频重新标定。
- 尺度用头部大小估计；如果正脸占比变化大，`stretch` 会偏。
- `wag` 在姿态切换后的头几个 tick 不可靠（窗口会被清空重来）。
- 蜷成团的尾巴环绕还不够明显。
