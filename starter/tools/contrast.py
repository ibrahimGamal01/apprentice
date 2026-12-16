#!/usr/bin/env python3
"""WCAG 2.2 contrast ratio between two hex colors, with the nearest passing foreground.

Usage: python3 tools/contrast.py 6b6b6b 121212
"""
import sys


def channel(c: float) -> float:
    c /= 255
    return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4


def luminance(hex_color: str) -> float:
    h = hex_color.lstrip("#")
    r, g, b = (int(h[i:i + 2], 16) for i in (0, 2, 4))
    return 0.2126 * channel(r) + 0.7152 * channel(g) + 0.0722 * channel(b)


def ratio(fg: str, bg: str) -> float:
    a, b = sorted((luminance(fg), luminance(bg)), reverse=True)
    return (a + 0.05) / (b + 0.05)


def nearest_passing(fg: str, bg: str, target: float) -> str:
    """Move the foreground toward white (dark background) or black (light background) one step at a time."""
    h = fg.lstrip("#")
    rgb = [int(h[i:i + 2], 16) for i in (0, 2, 4)]
    toward = 255 if luminance(bg) < 0.18 else 0
    for step in range(256):
        cand = [round(c + (toward - c) * step / 255) for c in rgb]
        hx = "".join(f"{c:02x}" for c in cand)
        if ratio(hx, bg) >= target:
            return "#" + hx
    return "none"


def main() -> None:
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    fg, bg = sys.argv[1], sys.argv[2]
    r = ratio(fg, bg)
    # WCAG says never round up to reach a threshold, so compare the unrounded value.
    print(f"foreground #{fg.lstrip('#')}  background #{bg.lstrip('#')}")
    print(f"relative luminance: fg {luminance(fg):.4f}, bg {luminance(bg):.4f}")
    print(f"contrast ratio: {r:.3f}:1")
    for name, t in (("AA body text (4.5:1)", 4.5), ("AA large text 18pt or 14pt bold (3:1)", 3.0),
                    ("AA non-text UI and graphics (3:1)", 3.0), ("AAA body text (7:1)", 7.0)):
        verdict = "pass" if r >= t else f"fail, nearest passing foreground {nearest_passing(fg, bg, t)}"
        print(f"  {name}: {verdict}")


if __name__ == "__main__":
    main()
