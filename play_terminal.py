#!/usr/bin/env python3
"""在终端里播放渲染好的帧（output_frames_*.jsonl）。

    python3 play_terminal.py samples/output_frames_32.jsonl
    python3 play_terminal.py samples/output_frames_32.jsonl --speed 2 --loop

用 ▀ 半块字符 + 24 位真彩色，一个字符显示上下两个像素，所以 32×32 只占 32 列 × 16 行。
需要支持 truecolor 的终端（macOS 自带 Terminal、iTerm2、VS Code 终端都可以）。
"""
import argparse, json, sys, time


def rgb(h):
    h = h.lstrip("#")
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))


def render(fr, scale):
    W, H, pal = fr["width"], fr["height"], [rgb(c) for c in fr["palette"]]
    px = fr["pixels"]
    lines = []
    for y in range(0, H, 2):
        row = []
        for x in range(W):
            t = pal[px[y * W + x]]
            b = pal[px[(y + 1) * W + x]] if y + 1 < H else pal[0]
            row.append(f"\x1b[38;2;{t[0]};{t[1]};{t[2]}m\x1b[48;2;{b[0]};{b[1]};{b[2]}m" + "▀" * scale)
        lines.append("".join(row) + "\x1b[0m")
    return "\n".join(lines)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("frames", nargs="?", default="samples/output_frames_32.jsonl")
    ap.add_argument("--speed", type=float, default=1.0, help="播放倍速")
    ap.add_argument("--scale", type=int, default=2, help="每个像素横向占几个字符（2 看起来更接近正方形）")
    ap.add_argument("--loop", action="store_true")
    a = ap.parse_args()
    frames = [json.loads(l) for l in open(a.frames, encoding="utf-8") if l.strip()]
    sys.stdout.write("\x1b[?25l\x1b[2J")  # 隐藏光标、清屏
    try:
        while True:
            t0, start = frames[0]["t"], time.monotonic()
            for fr in frames:
                wait = (fr["t"] - t0) / a.speed - (time.monotonic() - start)
                if wait > 0: time.sleep(wait)
                info = f"t={fr['t']:5.1f}s  cat={fr.get('track_id')}  stale={fr.get('staleness_s', 0)}s  {fr['width']}×{fr['height']}"
                sys.stdout.write("\x1b[H" + render(fr, a.scale) + "\n\x1b[2K" + info + "\n")
                sys.stdout.flush()
            if not a.loop: break
    except KeyboardInterrupt:
        pass
    finally:
        sys.stdout.write("\x1b[0m\x1b[?25h\n")


if __name__ == "__main__":
    main()
