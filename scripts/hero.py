"""Draw assets/hero-{dark,light}.svg: streamlines around a NACA 4418 airfoil.

Inviscid flow from a constant-strength vortex panel method (streamfunction
form, Kutta condition at the trailing edge). Each moving dot crosses its
streamline in a time proportional to the computed transit time.

    pip install numpy fonttools brotli
    python scripts/hero.py path/to/geist-sans-latin-600-normal.woff2
"""
import sys
from pathlib import Path

import numpy as np
from fontTools.pens.svgPathPen import SVGPathPen
from fontTools.pens.transformPen import TransformPen
from fontTools.ttLib import TTFont

W, H = 1280, 400
ALPHA = np.radians(7)
CHORD, X0, Y0 = 470, 640, 212  # airfoil chord and quarter-ish origin, in px
THEMES = {
    "dark": dict(ink="#f0f3f6", line="#9aa4af", accent="#ff6a3d"),
    "light": dict(ink="#14181d", line="#5b6570", accent="#d9430f"),
}


def naca(m=0.04, p=0.4, t=0.18, n=90):
    x = 0.5 * (1 - np.cos(np.linspace(0, np.pi, n)))
    yt = 5 * t * (0.2969 * np.sqrt(x) - 0.126 * x - 0.3516 * x**2 + 0.2843 * x**3 - 0.1036 * x**4)
    yc = np.where(x < p, m / p**2 * (2 * p * x - x**2), m / (1 - p) ** 2 * (1 - 2 * p + 2 * p * x - x**2))
    dy = np.where(x < p, 2 * m / p**2 * (p - x), 2 * m / (1 - p) ** 2 * (p - x))
    th = np.arctan(dy)
    up = np.c_[x - yt * np.sin(th), yc + yt * np.cos(th)]
    lo = np.c_[x + yt * np.sin(th), yc - yt * np.cos(th)]
    return np.r_[lo[::-1], up[1:]]  # trailing edge, lower side, nose, upper side


def log_integral(px, py, a, b):
    """Integral of ln(r) along each panel a->b, seen from the points (px, py)."""
    d = b - a
    s = np.hypot(d[:, 0], d[:, 1])
    tx, ty = (d / s[:, None]).T
    rx, ry = px[..., None] - a[:, 0], py[..., None] - a[:, 1]
    u, v = rx * tx + ry * ty, -rx * ty + ry * tx
    w = u - s
    ln = lambda q: 0.5 * np.log(q**2 + v**2 + 1e-18)
    return u * ln(u) - w * ln(w) - s + v * (np.arctan2(v, w) - np.arctan2(v, u))


def solve(pts):
    # Rotate the section nose-up instead of tilting the stream, so inflow is level.
    c, s = np.cos(-ALPHA), np.sin(-ALPHA)
    pts = (pts - [0.25, 0]) @ np.array([[c, s], [-s, c]])
    a, b = pts[:-1], pts[1:]
    mid, n = (a + b) / 2, len(a)
    M = np.zeros((n + 1, n + 1))
    M[:n, :n] = log_integral(mid[:, 0], mid[:, 1], a, b) / (2 * np.pi)
    M[:n, n] = -1
    M[n, 0] = M[n, n - 1] = 1  # Kutta condition
    sol = np.linalg.solve(M, np.r_[-mid[:, 1], 0])
    psi = lambda x, y: y + log_integral(x, y, a, b) @ sol[:n] / (2 * np.pi)
    return pts, psi, sol[n]


def smooth(p):
    """Catmull-Rom spline through the points, as cubic Beziers."""
    out = [f"M{p[0][0]:.1f} {p[0][1]:.1f}"]
    q = np.r_[p[:1], p, p[-1:]]
    for i in range(1, len(q) - 2):
        c1, c2 = q[i] + (q[i + 1] - q[i - 1]) / 6, q[i + 1] - (q[i + 2] - q[i]) / 6
        out.append("C" + " ".join(f"{v:.1f}" for v in (*c1, *c2, *q[i + 1])))
    return "".join(out)


def streamlines(pts, psi, wall):
    xs = np.linspace(380, W + 20, 91)
    ys = np.linspace(-500, H + 500, 3600)
    X, Y = np.meshgrid((xs - X0) / CHORD, (Y0 - ys) / CHORD, indexing="ij")
    P = np.stack([psi(X[i], Y[i]) for i in range(len(xs))])
    lines = []
    for k in range(-20, 22):
        level = wall + (k - 0.5) * 0.034
        y = []
        for i in range(len(xs)):
            col, inside = P[i], np.zeros(len(ys), bool)
            lo, hi = section_span(pts, X[i, 0])
            if lo is not None:
                inside = (Y[i] > lo) & (Y[i] < hi)
            keep = ~inside
            if lo is not None:  # stay on this streamline's own side of the body
                keep &= (Y[i] > lo) if level > wall else (Y[i] < hi)
            c, yy = col[keep][::-1], ys[keep][::-1]
            y.append(np.interp(level, c, yy) if c[0] <= level <= c[-1] else np.nan)
        y = np.array(y)
        ok = ~np.isnan(y)
        p = np.c_[xs, y][ok]
        if len(p) < len(xs) or p[:, 1].max() < 0 or p[:, 1].min() > H:
            continue  # never enters the frame
        # Transit time: dt = ds / |V|, with |V| = |grad psi|.
        m = (p[1:] + p[:-1]) / 2
        mx, my, e = (m[:, 0] - X0) / CHORD, (Y0 - m[:, 1]) / CHORD, 1e-4
        v = np.hypot(psi(mx, my + e) - psi(mx, my - e), psi(mx + e, my) - psi(mx - e, my)) / (2 * e)
        time = np.sum(np.hypot(*np.diff(p, axis=0).T) / CHORD / np.clip(v, 0.15, None))
        lines.append((k, smooth(p), time))
    return lines


def section_span(pts, x):
    a, b = pts[:-1], pts[1:]
    hit = (a[:, 0] - x) * (b[:, 0] - x) <= 0
    if not hit.any():
        return None, None
    a, b = a[hit], b[hit]
    y = a[:, 1] + (x - a[:, 0]) / (b[:, 0] - a[:, 0] + 1e-12) * (b[:, 1] - a[:, 1])
    return y.min(), y.max()


def outline(font, text, x, y, size, tracking=0.0):
    f = TTFont(font)
    glyphs, cmap, scale = f.getGlyphSet(), f.getBestCmap(), size / f["head"].unitsPerEm
    d = []
    for ch in text:
        g = glyphs[cmap[ord(ch)]]
        pen = SVGPathPen(glyphs, ntos=lambda v: f"{v:.1f}")
        g.draw(TransformPen(pen, (scale, 0, 0, -scale, x, y)))
        d.append(pen.getCommands())
        x += g.width * scale + tracking * size
    return "".join(d)


def main(font):
    pts, psi, wall = solve(naca())
    lines = streamlines(pts, psi, wall)
    body = np.c_[X0 + pts[:, 0] * CHORD, Y0 - pts[:, 1] * CHORD]
    foil = "M" + "L".join(f"{x:.1f} {y:.1f}" for x, y in body) + "Z"
    name = outline(font, "Bhupesh", 4, 196, 104, -0.045) + outline(font, "Cholake", 4, 296, 104, -0.045)
    defs = "".join(f'<path id="l{i}" d="{d}" pathLength="1000"/>' for i, (_, d, _) in enumerate(lines))
    for theme, c in THEMES.items():
        flow = "".join(f'<use href="#l{i}"/>' for i in range(len(lines)))
        # Golden-ratio phases keep the dots from lining up.
        dots = "".join(
            f'<use href="#l{i}" style="animation-duration:{t * 4:.2f}s;animation-delay:-{i * 0.618 % 1 * t * 4:.2f}s"/>'
            for i, (_, _, t) in enumerate(lines)
        )
        svg = f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" role="img" aria-label="Bhupesh Cholake">
<style>
.dot use{{stroke-dasharray:0 1000;animation:flow linear infinite}}
@keyframes flow{{from{{stroke-dashoffset:0}}to{{stroke-dashoffset:-1000}}}}
@media (prefers-reduced-motion:reduce){{.dot{{display:none}}}}
</style>
<defs>
<linearGradient id="g"><stop offset=".36" stop-color="#fff" stop-opacity="0"/><stop offset=".52" stop-color="#fff"/><stop offset=".88" stop-color="#fff"/><stop offset="1" stop-color="#fff" stop-opacity="0"/></linearGradient>
<mask id="m" maskUnits="userSpaceOnUse" x="0" y="0" width="{W}" height="{H}"><rect width="{W}" height="{H}" fill="url(#g)"/></mask>
{defs}
</defs>
<g mask="url(#m)" fill="none" stroke-linecap="round">
<g stroke="{c['line']}" stroke-width="1.3" stroke-opacity=".7">{flow}</g>
<g class="dot" stroke="{c['accent']}" stroke-width="6">{dots}</g>
</g>
<path d="{foil}" fill="{c['ink']}"/>
<path d="{name}" fill="{c['ink']}"/>
</svg>
"""
        Path(__file__).resolve().parents[1].joinpath("assets", f"hero-{theme}.svg").write_text(svg)


if __name__ == "__main__":
    main(sys.argv[1])
