"""Draw assets/terminal.svg: the profile header, as a market terminal.

Rows are real projects. Activity bars are commits per week on the default
branch, read from each repository's git history. The tape is every merged
upstream pull request, and the allocation bar counts the README's project list.

    pip install fonttools brotli
    python scripts/terminal.py pulls.json geist-mono-latin-600-normal.woff2 geist-mono-latin-400-normal.woff2

pulls.json is the GitHub issue search response for the merged pull requests.
"""
import json
import re
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path

from fontTools.ttLib import TTFont

from graph import ROOT, outline

W, PAD, WEEKS = 1280, 36, 20
AMBER, TEXT, DIM, UP, BG, RULE = "#ffae1a", "#f3ead9", "#a39880", "#43d17a", "#0c0a07", "#3a3224"
ROWS = [  # ticker, name, area, repository
    ("BUYR", "Buyout Radar", "private equity", "RealBhupesh/Buyout-Radar"),
    ("LEVI", "Levi", "private equity", "krishkava29/levi"),
    ("LGLS", "Legolas", "private equity", "RealBhupesh/legolas"),
    ("STKX", "STOCKEX", "equities", "RealBhupesh/stokex-research-harness-for-your-agents"),
    ("BELL", "Bell", "ai agents", "RealBhupesh/Bell-Agentic-Discord-Bot"),
    ("BCON", "Beacon", "dev tools", "RealBhupesh/beacon-uptime"),
    ("VJAR", "VISIONJAR", "mobile", "RealBhupesh/praneeth-jarvis"),
    ("NEST", "Nestly Homes", "web apps", "RealBhupesh/nestly-homes"),
]
AREAS = [("finance", ["Finance"]), ("ai agents", ["AI agents"]), ("dev tools", ["Developer"]), ("mobile", ["Mobile"]),
         ("web + sites", ["Web apps", "Sites"]), ("other", ["Experiments", "Simulation"])]


def commits(repo):
    with tempfile.TemporaryDirectory() as tmp:
        subprocess.run(["git", "clone", "-q", "--bare", "--filter=tree:0", f"https://github.com/{repo}", tmp], check=True)
        out = subprocess.run(["git", "-C", tmp, "log", "--format=%ct"], check=True, capture_output=True, text=True).stdout
    return [int(t) for t in out.split()]


def main(pulls, bold, regular):
    pulls = json.loads(Path(pulls).read_text())["items"]
    bold, regular = TTFont(bold), TTFont(regular)
    advance = regular["hmtx"][regular.getBestCmap()[ord("0")]][0] / regular["head"].unitsPerEm
    width = lambda t, size: len(t) * advance * size
    now = datetime.now(timezone.utc)
    out = []
    put = lambda t, x, y, size, fill, font=regular, track=0.0: out.append(f'<path d="{outline(font, t, x, y, size, track)}" fill="{fill}"/>')
    right = lambda t, x, y, size, fill, font=regular: put(t, x - width(t, size), y, size, fill, font)

    put("BHUPESH CHOLAKE", PAD, 92, 70, AMBER, bold, -0.03)
    listing = (ROOT / "README.md").read_text().split("<details>")[1].split("</details>")[0]
    counts = {b.split("\n")[0]: len(re.findall(r"^- \[", b, re.M)) for b in listing.split("### ")[1:]}
    projects = len({i["repository_url"] for i in pulls})
    right(now.strftime("%d %b %Y").upper(), W - PAD, 64, 24, DIM)
    right(f"{sum(counts.values())} projects", W - PAD, 96, 24, TEXT)

    # Column heads and rows.
    X = dict(name=150, area=420, bars=700, n=1090, last=W - PAD)
    y = 168
    put("project", PAD, y, 21, DIM), put("area", X["area"], y, 21, DIM), put(f"commits/week, {WEEKS} wks", X["bars"], y, 21, DIM)
    right("commits", X["n"] + 14, y, 21, DIM), right("last", X["last"], y, 21, DIM)
    out.append(f'<path d="M{PAD} {y + 16}H{W - PAD}" stroke="{AMBER}" stroke-width="2"/>')
    with ThreadPoolExecutor(4) as pool:
        logs = list(pool.map(commits, [r[3] for r in ROWS]))
    top, step = y + 16, 50
    glow = "".join(f'<rect class="row" x="{PAD - 14}" y="{top + i * step + 3}" width="{W - 2 * PAD + 28}" height="{step - 6}" style="animation-delay:{i * 1.5}s"/>' for i in range(len(ROWS)))
    out.append(f'<g fill="{AMBER}">{glow}</g>')
    for i, ((ticker, name, area, _), log) in enumerate(zip(ROWS, logs)):
        y = top + i * step + 34
        put(ticker, PAD, y, 26, AMBER, bold), put(name, X["name"], y, 26, TEXT), put(area, X["area"], y, 26, DIM)
        weeks = [0] * WEEKS
        for t in log:
            age = int((now.timestamp() - t) // (7 * 86400))
            if age < WEEKS:
                weeks[WEEKS - 1 - age] += 1
        # Each row has its own scale, so a quiet project still shows its rhythm.
        peak, bars = max(weeks) or 1, ""
        for k, v in enumerate(weeks):
            h = 3 + 25 * v / peak if v else 2
            bars += f'<rect x="{X["bars"] + k * 14}" y="{y + 1 - h:.1f}" width="10" height="{h:.1f}" fill="{UP if v else RULE}"/>'
        out.append(bars)
        right(f"{len(log)}", X["n"] + 14, y, 26, TEXT)
        right(datetime.fromtimestamp(max(log), timezone.utc).strftime("%d %b").lower(), X["last"], y, 26, TEXT)
        print(ticker, len(log), weeks)

    # Allocation of the project list by area.
    y = top + len(ROWS) * step + 26
    out.append(f'<path d="M{PAD} {y - 10}H{W - PAD}" stroke="{RULE}" stroke-width="2"/>')
    parts = [(label, sum(n for g, n in counts.items() if g.startswith(tuple(keys)))) for label, keys in AREAS]
    total = sum(n for _, n in parts)
    assert total == sum(counts.values())
    gap = (W - 2 * PAD - sum(20 + width(f"{t} {n}", 20) for t, n in parts)) / (len(parts) - 1)
    lx = PAD
    x, span = PAD, W - 2 * PAD - 4 * (len(parts) - 1)
    for k, (label, n) in enumerate(parts):
        w = span * n / total
        shade = 1 - k * 0.145
        out.append(f'<rect x="{x:.1f}" y="{y + 8}" width="{w:.1f}" height="16" fill="{AMBER}" fill-opacity="{shade:.2f}"/>')
        out.append(f'<rect x="{lx:.1f}" y="{y + 44}" width="12" height="12" fill="{AMBER}" fill-opacity="{shade:.2f}"/>')
        put(f"{label} {n}", lx + 20, y + 57, 20, TEXT)
        lx += 20 + width(f"{label} {n}", 20) + gap
        x += w + 4

    # Tape: merged pull requests, newest first, looping.
    y += 84
    H, size = y + 56, 23
    out.append(f'<rect y="{y}" width="{W}" height="56" fill="{AMBER}" fill-opacity=".1"/>')
    head = f"{len(pulls)} PRs merged"
    x, tape = 0.0, ""
    for p in sorted(pulls, key=lambda p: p["pull_request"]["merged_at"], reverse=True):
        repo, num = p["repository_url"].split("/")[-1], f"#{p['number']}"
        tape += f'<path d="{outline(regular, repo, x, y + 36, size)}" fill="{TEXT}"/>'
        x += width(repo + " ", size)
        tape += f'<path d="{outline(regular, num, x, y + 36, size)}" fill="{UP}"/>'
        x += width(num, size) + 40
    hw = PAD + width(head, size) + 22
    out.append(f'<svg x="{hw:.0f}" y="0" width="{W - hw:.0f}" height="{H}"><g class="tape"><g id="t">{tape}</g><use href="#t" x="{x:.1f}"/></g></svg>')
    put(head, PAD, y + 36, size, AMBER, bold)

    label = f"Bhupesh Cholake. {total} projects, {len(pulls)} pull requests merged into {projects} upstream projects."
    svg = f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" role="img" aria-label="{label}">
<style>
.tape{{animation:tape {x / 55:.0f}s linear infinite}}
.row{{opacity:0;animation:row {len(ROWS) * 1.5}s linear infinite}}
@keyframes tape{{to{{transform:translateX(-{x:.1f}px)}}}}
@keyframes row{{0%{{opacity:0}}2%,10%{{opacity:.16}}14%,to{{opacity:0}}}}
@media (prefers-reduced-motion:reduce){{.tape,.row{{animation:none}}}}
</style>
<clipPath id="c"><rect width="{W}" height="{H}" rx="14"/></clipPath>
<g clip-path="url(#c)"><rect width="{W}" height="{H}" fill="{BG}"/>
{chr(10).join(out)}
</g>
</svg>
"""
    (ROOT / "assets" / "terminal.svg").write_text(svg)
    print(label, parts)


if __name__ == "__main__":
    main(*sys.argv[1:4])
