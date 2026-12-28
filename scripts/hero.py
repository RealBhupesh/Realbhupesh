"""Draw assets/hero-{dark,light}.svg: a git graph of merged upstream pull requests.

Every branch is one real pull request. It leaves main when the PR was opened
and rejoins when it was merged, with events spaced evenly in time order.

    pip install fonttools brotli
    gh api -X GET search/issues -f per_page=100 \\
      -f q='type:pr is:merged is:public author:realbhupesh -user:realbhupesh -repo:krishkava29/levi' \\
      | python scripts/hero.py geist-mono-latin-600-normal.woff2 geist-mono-latin-400-normal.woff2
"""
import json
import sys
from datetime import date
from pathlib import Path

from fontTools.pens.svgPathPen import SVGPathPen
from fontTools.pens.transformPen import TransformPen
from fontTools.ttLib import TTFont

W = 1280
LEFT, RIGHT = 64, 1262  # x range of the graph
TOP, LANE = 250, 25  # y of the highest lane, and lane spacing
THEMES = {
    "dark": dict(ink="#f0f3f6", dim="#9aa4af", bg="#0d1117", accent="#3fe08f"),
    "light": dict(ink="#14181d", dim="#5b6570", bg="#ffffff", accent="#0b8a4b"),
}


def outline(font, text, x, y, size, tracking=0.0):
    glyphs, cmap, scale = font.getGlyphSet(), font.getBestCmap(), size / font["head"].unitsPerEm
    d = []
    for ch in text:
        g = glyphs[cmap[ord(ch)]]
        pen = SVGPathPen(glyphs, ntos=lambda v: f"{v:.1f}")
        g.draw(TransformPen(pen, (scale, 0, 0, -scale, x, y)))
        d.append(pen.getCommands())
        x += g.width * scale + tracking * size
    return "".join(d)


def branches(items):
    prs = [
        dict(repo=i["repository_url"].split("/")[-1], start=i["created_at"], end=i["pull_request"]["merged_at"])
        for i in items
    ]
    events = sorted([(p["start"], n, "a") for n, p in enumerate(prs)] + [(p["end"], n, "b") for n, p in enumerate(prs)])
    step = (RIGHT - LEFT) / (len(events) - 1)
    for k, (_, n, side) in enumerate(events):
        prs[n][side] = LEFT + k * step
    # Short branches hug main; longer ones take the first free lane further out.
    lanes = []
    for p in sorted(prs, key=lambda p: p["b"] - p["a"]):
        for lane, taken in enumerate(lanes):
            if all(p["b"] < a or p["a"] > b for a, b in taken):
                break
        else:
            lane, taken = len(lanes), []
            lanes.append(taken)
        taken.append((p["a"], p["b"]))
        p["lane"] = lane + 1
    months, seen = [], set()
    for k, (when, _, _) in enumerate(events):
        if when[:7] not in seen:
            seen.add(when[:7])
            months.append((LEFT + k * step, date.fromisoformat(when[:10]).strftime("%b").lower()))
    return prs, len(lanes), months


def main(bold, regular):
    bold, regular = TTFont(bold), TTFont(regular)
    data = json.load(sys.stdin)
    assert len(data["items"]) == data["total_count"], "more than one page of results"
    prs, depth, months = branches(data["items"])
    base = TOP + depth * LANE
    height = base + 62

    paths, labels = [], []
    for p in sorted(prs, key=lambda p: p["b"]):
        a, b, y = p["a"], p["b"], base - p["lane"] * LANE
        r = min(16, (b - a) / 2)
        paths.append((f"M{a:.1f} {base}C{a + r * .6:.1f} {base} {a + r * .4:.1f} {y} {a + r:.1f} {y}H{b - r:.1f}C{b - r * .4:.1f} {y} {b - r * .6:.1f} {base} {b:.1f} {base}", b - a))
        if b - a - 2 * r > len(p["repo"]) * 9 + 16:
            labels.append(outline(regular, p["repo"], a + r + 6, y - 7, 15))
    defs = "".join(f'<path id="b{i}" d="{d}" pathLength="1000"/>' for i, (d, _) in enumerate(paths))
    uses = "".join(f'<use href="#b{i}"/>' for i in range(len(paths)))
    pulses = "".join(
        f'<use href="#b{i}" style="animation-duration:{4 + n / 90:.1f}s;animation-delay:-{i * 0.618 % 1 * 12:.1f}s"/>'
        for i, (_, n) in enumerate(paths)
    )
    opened = "".join(f"M{p['a']:.1f} {base}h0" for p in prs)
    merged = "".join(f"M{p['b']:.1f} {base}h0" for p in prs)
    ticks, last = "", -99
    for x, m in months:
        if x - last > 44:  # skip a month that would collide with the one before
            ticks += outline(regular, m, x - 4, base + 38, 19)
            last = x

    name = outline(bold, "bhupesh cholake", 2, 82, 84, -0.05)
    line = outline(regular, "$ git log --graph --merges upstream", 6, 146, 27)
    count = f"{len(prs)} pull requests merged into {len({i['repository_url'] for i in data['items']})} projects"
    stat = outline(regular, count, 6, 186, 27)
    trunk = outline(regular, "main", 4, base + 6, 19)
    for theme, c in THEMES.items():
        svg = f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {height}" role="img" aria-label="Bhupesh Cholake. {count}.">
<style>
.pulse use{{stroke-dasharray:0 1000;animation:run linear infinite}}
@keyframes run{{from{{stroke-dashoffset:0}}to{{stroke-dashoffset:-1000}}}}
@media (prefers-reduced-motion:reduce){{.pulse{{display:none}}}}
</style>
<defs>{defs}</defs>
<path d="{line}" fill="{c['dim']}"/>
<path d="{name}{stat}" fill="{c['ink']}"/>
<g fill="none" stroke-linecap="round">
<g stroke="{c['dim']}" stroke-width="1.8" stroke-opacity=".6">{uses}</g>
<path d="M{LEFT} {base}H{RIGHT}" stroke="{c['ink']}" stroke-width="2.5"/>
<path d="{opened}" stroke="{c['dim']}" stroke-width="7"/>
<path d="{merged}" stroke="{c['bg']}" stroke-width="15"/>
<path d="{merged}" stroke="{c['accent']}" stroke-width="10"/>
<g class="pulse" stroke="{c['accent']}" stroke-width="6">{pulses}</g>
</g>
<path d="{''.join(labels)}" fill="{c['dim']}" stroke="{c['bg']}" stroke-width="7" stroke-linejoin="round" paint-order="stroke"/>
<path d="{ticks}{trunk}" fill="{c['dim']}"/>
</svg>
"""
        Path(__file__).resolve().parents[1].joinpath("assets", f"hero-{theme}.svg").write_text(svg)
    print(count, "| lanes", depth, "| height", height)


if __name__ == "__main__":
    main(*sys.argv[1:3])
