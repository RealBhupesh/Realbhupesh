"""Draw assets/hero-{dark,light}.svg: a git graph of everything in the README.

Each group in the README's project list is a branch and each project on it is a
commit, placed in the order the repositories were created. Merged upstream pull
requests form the last branch.

    pip install fonttools brotli
    python scripts/hero.py repos.json pulls.json geist-mono-latin-600-normal.woff2 geist-mono-latin-400-normal.woff2

repos.json is {"owner/name": "created_at", ...}. pulls.json is the GitHub issue
search response for the merged pull requests.
"""
import json
import re
import sys
from bisect import bisect
from datetime import date
from pathlib import Path

from fontTools.pens.svgPathPen import SVGPathPen
from fontTools.pens.transformPen import TransformPen
from fontTools.ttLib import TTFont

ROOT = Path(__file__).resolve().parents[1]
W = 1280
LEFT, RIGHT = 372, 1232  # x range of the graph
MAIN, ROW = 246, 46  # y of the main line, and branch spacing
THEMES = {
    "dark": dict(ink="#f0f3f6", dim="#9aa4af", bg="#0d1117", accent="#3fe08f"),
    "light": dict(ink="#14181d", dim="#5b6570", bg="#ffffff", accent="#0b8a4b"),
}
SHORT = {
    "Finance and private equity": "finance/private-equity",
    "AI agents and assistants": "ai-agents",
    "Developer tools and extensions": "dev-tools",
    "Sites and storefronts": "sites",
    "Experiments and coursework": "experiments",
}
NAMES = {"stokex-research-harness-for-your-agents": "stockex", "Evidence-Check-": "evidence-check", "harness": "relay",
         "praneeth-jarvis": "visionjar", "autoring": "priorityring", "Wake": "wakemate", "Bell-Agentic-Discord-Bot": "bell"}

FEATURED = {"Buyout-Radar", "legolas", "levi", "stokex-research-harness-for-your-agents", "Bell-Agentic-Discord-Bot", "harness",
            "beacon-uptime", "nestly-homes", "ai-fitness-coach", "praneeth-jarvis", "Mirro", "physicore-pcann"}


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


def groups(created):
    """(branch, [(created_at, repository name)]) for each group in the README."""
    listing = (ROOT / "README.md").read_text().split("<details>")[1].split("</details>")[0]
    for block in listing.split("### ")[1:]:
        title = block.split("\n")[0]
        repos = re.findall(r"^- \[[^\]]+\]\(https://github.com/([^)]+)\)", block, re.M)
        yield SHORT.get(title, title.lower().replace(" ", "-")), sorted((created[r], r.split("/")[1]) for r in repos)


def main(repos, pulls, bold, regular):
    created, pulls = json.loads(Path(repos).read_text()), json.loads(Path(pulls).read_text())
    bold, regular = TTFont(bold), TTFont(regular)
    assert len(pulls["items"]) == pulls["total_count"], "more than one page of results"
    rows = list(groups(created))
    times = sorted(t for _, r in rows for t, _ in r)
    step = (RIGHT - LEFT) / (len(times) - 1)
    # Projects are evenly spaced; pull requests fall between their neighbours.
    place = lambda t: LEFT + (bisect(times, t) - 1) * step
    merged = sorted(i["pull_request"]["merged_at"] for i in pulls["items"])
    slots = {}
    for t in merged:
        slots.setdefault(place(t), []).append(t)
    rows.append(("open-source", [(t, "") for t in merged]))
    prx = [min(x, RIGHT - step) + step * k / len(ts) for x, ts in slots.items() for k in range(len(ts))]

    paths, dots, text, tags, counts = [], "", "", "", ""
    for n, (branch, commits) in enumerate(rows, 1):
        y = MAIN + n * ROW
        xs = prx if branch == "open-source" else [place(t) for t, _ in commits]
        x0 = xs[0] - 22
        paths.append(f"M{x0 - 16:.1f} {MAIN}C{x0:.1f} {MAIN} {x0 - 6:.1f} {MAIN + 14} {x0 - 2:.1f} {MAIN + 26}V{y - 16}Q{x0 - 2:.1f} {y} {x0 + 14:.1f} {y}H{RIGHT}")
        dots += "".join(f"M{x:.1f} {y}h0" for x in xs)
        text += outline(regular, branch, 4, y + 7, 21)
        counts += outline(regular, f"{len(commits):>2}", RIGHT + 16, y + 6, 19)
        # Name projects where a label fits, above the line or below it.
        used = {-11: [], 23: []}
        for x, (_, repo) in sorted(zip(xs, commits), key=lambda c: (c[1][1] not in FEATURED, -c[0])):
            label = NAMES.get(repo, repo).lower()
            width = len(label) * 8.4
            right, left = (x - 6, x - 6 + width), (x + 6 - width, x + 6)
            spots = [(-11, right)]
            if repo in FEATURED:
                spots += [(-11, left), (23, right), (23, left)]
            for dy, (a, b) in spots:
                if label and len(label) < 17 and b < RIGHT + 7 and all(b + 12 < c or a > d + 12 for c, d in used[dy]):
                    used[dy].append((a, b))
                    tags += outline(regular, label, a, y + dy, 14)
                    break
    base = MAIN + len(rows) * ROW
    ticks, last, seen = "", -99, set()
    for t in times:
        key = t[:4] if t < "2025-11" else t[:7]
        if key in seen:
            continue
        seen.add(key)
        label = t[:4] if len(key) == 4 else date.fromisoformat(t[:10]).strftime("%b").lower()
        if place(t) - last > 13 * len(label) + 6:
            last = place(t)
            ticks += outline(regular, label, last - 6, base + 46, 18)

    total = len(times)
    name = outline(bold, "bhupesh cholake", 2, 82, 84, -0.05)
    line = outline(regular, "$ git log --graph --all", 6, 146, 27)
    stat = f"{total} projects, {len(merged)} merged pull requests"
    defs = "".join(f'<path id="b{i}" d="{d}" pathLength="1000"/>' for i, d in enumerate(paths))
    uses = "".join(f'<use href="#b{i}"/>' for i in range(len(paths)))
    pulses = "".join(
        f'<use href="#b{i}" style="animation-duration:{9 + i * 37 % 5}s;animation-delay:-{i * 0.618 % 1 * 12:.1f}s"/>' for i in range(len(paths))
    )
    for theme, c in THEMES.items():
        svg = f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {base + 66}" role="img" aria-label="Bhupesh Cholake. {stat}.">
<style>
.pulse use{{stroke-dasharray:26 1000;stroke-dashoffset:26;animation:run linear infinite}}
@keyframes run{{to{{stroke-dashoffset:-1000}}}}
@media (prefers-reduced-motion:reduce){{.pulse{{display:none}}}}
</style>
<defs>{defs}</defs>
<path d="{line}" fill="{c['dim']}"/>
<path d="{name}{outline(regular, stat, 6, 186, 27)}{text}" fill="{c['ink']}"/>
<g fill="none" stroke-linecap="round">
<g stroke="{c['dim']}" stroke-width="1.8" stroke-opacity=".55">{uses}</g>
<path d="M{LEFT - 60} {MAIN}H{RIGHT}" stroke="{c['ink']}" stroke-width="2.5"/>
<g class="pulse" stroke="{c['accent']}" stroke-width="3">{pulses}</g>
<path d="{dots}" stroke="{c['bg']}" stroke-width="15"/>
<path d="{dots}" stroke="{c['accent']}" stroke-width="10"/>
</g>
<path d="{tags}" fill="{c['dim']}" stroke="{c['bg']}" stroke-width="6" stroke-linejoin="round" paint-order="stroke"/>
<path d="{outline(regular, 'main', 4, MAIN + 7, 21)}{counts}{ticks}" fill="{c['dim']}"/>
</svg>
"""
        (ROOT / "assets" / f"hero-{theme}.svg").write_text(svg)
    print(stat, [(b, len(r)) for b, r in rows])


if __name__ == "__main__":
    main(*sys.argv[1:5])
