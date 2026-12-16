#!/usr/bin/env python3
"""Crop window for converting a frame to another aspect ratio without scaling.

Gives the exact width, the whole even width an encoder accepts, and the left and right edges,
centered or around a subject position, clamped to the frame.

Usage: python3 tools/crop.py --src 1920x1080 --aspect 9:16 [--subject-x 1500] [--fit height|width]
"""
import argparse


def even(x: float) -> int:
    lo = int(x // 2 * 2)
    return lo if x - lo <= (lo + 2) - x else lo + 2


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--src", required=True, help="source WxH, for example 1920x1080")
    ap.add_argument("--aspect", required=True, help="target W:H, for example 9:16")
    ap.add_argument("--subject-x", type=float, help="subject center x in source pixels (default: frame center)")
    ap.add_argument("--subject-y", type=float, help="subject center y, used with --fit width")
    ap.add_argument("--fit", choices=("height", "width"), default="height", help="keep full height or full width")
    a = ap.parse_args()
    W, H = (int(v) for v in a.src.lower().split("x"))
    aw, ah = (int(v) for v in a.aspect.split(":"))
    if a.fit == "height":
        exact = H * aw / ah
        w, h = even(exact), H
        if w > W:
            raise SystemExit(f"target is wider than the source: {exact} > {W}")
        cx = a.subject_x if a.subject_x is not None else W / 2
        x0 = int(round(cx - w / 2))
        x0 = max(0, min(W - w, x0))
        x0 -= x0 % 2  # even offset keeps chroma siting aligned for 4:2:0
        y0 = 0
        print(f"exact crop width: {H} x {aw}/{ah} = {exact:g} px")
    else:
        exact = W * ah / aw
        w, h = W, even(exact)
        if h > H:
            raise SystemExit(f"target is taller than the source: {exact} > {H}")
        cy = a.subject_y if a.subject_y is not None else H / 2
        y0 = int(round(cy - h / 2))
        y0 = max(0, min(H - h, y0))
        y0 -= y0 % 2
        x0 = 0
        print(f"exact crop height: {W} x {ah}/{aw} = {exact:g} px")
    print(f"usable crop (whole, even): {w}x{h}, true ratio {w / h:.5f} vs target {aw / ah:.5f}")
    print(f"window: x {x0} to {x0 + w} (end exclusive), y {y0} to {y0 + h}")
    if a.subject_x is not None and a.fit == "height":
        clamped = x0 != int(round(a.subject_x - w / 2)) - (int(round(a.subject_x - w / 2)) % 2)
        print(f"subject at x {a.subject_x:g}: {'window clamped to frame edge' if clamped else 'centered in the window'}")
    print(f"ffmpeg: -vf crop={w}:{h}:{x0}:{y0}")


if __name__ == "__main__":
    main()
