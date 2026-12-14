"""Generates data-driven dark and light hero SVGs from real GitHub activity."""

from __future__ import annotations

from collections import defaultdict
from datetime import datetime, timezone
import html
import json
import os
from pathlib import Path
import re
import urllib.request

USERNAME = os.environ.get("GITHUB_USER", "VIVEKXDD")
ASSETS_DIR = Path("assets")
WEEKS_TO_SHOW = 18

LANG_COLORS = {
    "Python": "#3572A5",
    "TypeScript": "#3178C6",
    "JavaScript": "#F1E05A",
    "Java": "#B07219",
    "HTML": "#E34C26",
    "CSS": "#563D7C",
    "C++": "#F34B7D",
    "Jupyter Notebook": "#DA5B0B",
    "Shell": "#89E051",
}

THEMES = {
    "dark": {
        "tick": "#30363d",
        "hairline": "#21262d",
        "dot_bg": "#1f242c",
        "title": "#f0f6fc",
        "subtitle": "#8b949e",
        "accent": "#f97316",
        "live": "#10b981",
        "muted": "#6e7681",
        "label": "#9ca3af",
        "levels": ["#161b22", "#0e4429", "#006d32", "#26a641", "#39d353"],
        "cell_stroke": "#21262d",
    },
    "light": {
        "tick": "#d0d7de",
        "hairline": "#e5e7eb",
        "dot_bg": "#e2e8f0",
        "title": "#0f172a",
        "subtitle": "#475569",
        "accent": "#ea580c",
        "live": "#059669",
        "muted": "#64748b",
        "label": "#475569",
        "levels": ["#ebedf0", "#9be9a8", "#40c463", "#30a14e", "#216e39"],
        "cell_stroke": "#d8dee4",
    },
}


def http_get(url: str, headers: dict[str, str] | None = None) -> str:
    req = urllib.request.Request(
        url,
        headers={"User-Agent": "VIVEKXDD-Hero-Generator", **(headers or {})},
    )
    with urllib.request.urlopen(req, timeout=15) as resp:
        return resp.read().decode("utf-8")


def fetch_via_graphql(token: str) -> tuple[list[tuple[str, int]], list[tuple[str, int]]]:
    query = """
    query($login: String!) {
      user(login: $login) {
        contributionsCollection {
          contributionCalendar {
            weeks {
              contributionDays {
                date
                contributionLevel
              }
            }
          }
        }
        repositories(first: 100, ownerAffiliations: OWNER, isFork: false) {
          nodes {
            languages(first: 5, orderBy: {field: SIZE, direction: DESC}) {
              edges {
                size
                node { name }
              }
            }
          }
        }
      }
    }
    """
    level_map = {
        "NONE": 0,
        "FIRST_QUARTILE": 1,
        "SECOND_QUARTILE": 2,
        "THIRD_QUARTILE": 3,
        "FOURTH_QUARTILE": 4,
    }
    payload = json.dumps({"query": query, "variables": {"login": USERNAME}}).encode("utf-8")
    req = urllib.request.Request(
        "https://api.github.com/graphql",
        data=payload,
        headers={
            "Authorization": f"bearer {token}",
            "Content-Type": "application/json",
            "User-Agent": "VIVEKXDD-Hero-Generator",
        },
    )
    with urllib.request.urlopen(req, timeout=15) as resp:
        data = json.loads(resp.read().decode("utf-8"))["data"]["user"]

    days: list[tuple[str, int]] = []
    for week in data["contributionsCollection"]["contributionCalendar"]["weeks"]:
        for day in week["contributionDays"]:
            days.append((day["date"], level_map.get(day["contributionLevel"], 0)))

    lang_bytes: dict[str, int] = defaultdict(int)
    for repo in data["repositories"]["nodes"]:
        for edge in repo["languages"]["edges"]:
            lang_bytes[edge["node"]["name"]] += edge["size"]

    langs = sorted(lang_bytes.items(), key=lambda x: x[1], reverse=True)
    return days, langs


def fetch_public_fallback() -> tuple[list[tuple[str, int]], list[tuple[str, int]]]:
    contrib_html = http_get(f"https://github.com/users/{USERNAME}/contributions")
    matches = re.findall(r'data-date="([^"]+)"[^>]*data-level="(\d)"', contrib_html)
    days = sorted(((d, int(lvl)) for d, lvl in matches), key=lambda x: x[0])

    repos_json = json.loads(
        http_get(f"https://api.github.com/users/{USERNAME}/repos?per_page=100&type=owner")
    )
    lang_bytes: dict[str, int] = defaultdict(int)
    for repo in repos_json:
        if repo.get("fork") or not repo.get("languages_url"):
            continue
        try:
            repo_langs = json.loads(http_get(repo["languages_url"]))
            for name, byte_count in repo_langs.items():
                lang_bytes[name] += byte_count
        except Exception:
            if repo.get("language"):
                lang_bytes[repo["language"]] += 1

    langs = sorted(lang_bytes.items(), key=lambda x: x[1], reverse=True)
    return days, langs


def fetch_github_data() -> tuple[list[tuple[str, int]], list[tuple[str, int]]]:
    token = os.environ.get("GITHUB_TOKEN", "").strip()
    if token:
        try:
            return fetch_via_graphql(token)
        except Exception:
            pass
    return fetch_public_fallback()


def render_svg(mode: str, days: list[tuple[str, int]], langs: list[tuple[str, int]]) -> str:
    t = THEMES[mode]
    recent_days = days[-(WEEKS_TO_SHOW * 7) :]
    active_year = sum(1 for _, lvl in days if lvl > 0)

    while len(recent_days) < WEEKS_TO_SHOW * 7:
        recent_days.insert(0, ("", 0))

    # Build 18x7 contribution matrix on right side (x=580..828.4, y=46..136)
    matrix_cells: list[str] = []
    start_x, start_y, size, gap = 580.0, 46.0, 10.0, 4.0
    step = size + gap
    for idx, (date_str, lvl) in enumerate(recent_days):
        col = idx // 7
        row = idx % 7
        x = start_x + col * step
        y = start_y + row * step
        fill = t["levels"][min(max(lvl, 0), 4)]
        stroke_attr = f' stroke="{t["cell_stroke"]}" stroke-width="0.6"' if lvl == 0 else ""
        cls = ' class="pulse-cell"' if lvl == 4 else ""
        title_el = f"<title>{html.escape(date_str)}: level {lvl}</title>" if date_str else ""
        matrix_cells.append(
            f'<rect x="{x:.1f}" y="{y:.1f}" width="{size}" height="{size}" rx="2.2" fill="{fill}"{stroke_attr}{cls}>{title_el}</rect>'
        )

    # Minimalist weekday micro-labels beside the matrix
    day_labels = "".join(
        f'<text x="571" y="{start_y + r * step + 7.5:.1f}" text-anchor="end" class="day-lbl">{lbl}</text>'
        for r, lbl in ((1, "M"), (3, "W"), (5, "F"))
    )

    # Build language spectrum bar (x=28..832, total width 804)
    total_lang = sum(val for _, val in langs) or 1
    visible_langs = [(name, val) for name, val in langs if (val / total_lang) * 100 >= 1.0][:5]
    other_val = total_lang - sum(val for _, val in visible_langs)
    segments = list(visible_langs)
    if other_val > 0 and (other_val / total_lang) * 100 >= 0.5:
        segments.append(("Other", other_val))

    bar_x, bar_y, bar_w, bar_h = 28.0, 162.0, 804.0, 3.0
    bar_rects: list[str] = []
    cursor_x = bar_x
    for i, (name, val) in enumerate(segments):
        remaining = max(0.0, (bar_x + bar_w) - cursor_x)
        seg_w = remaining if i == len(segments) - 1 else min(remaining, max(3.0, (val / total_lang) * bar_w))
        if seg_w <= 0:
            continue
        color = LANG_COLORS.get(name, "#8b949e")
        bar_rects.append(
            f'<rect x="{cursor_x:.1f}" y="{bar_y}" width="{seg_w:.1f}" height="{bar_h}" rx="1.5" fill="{color}" />'
        )
        cursor_x += seg_w

    # Clean inline language legend
    legend_items: list[str] = []
    lx = 28.0
    for name, val in visible_langs[:4]:
        pct = (val / total_lang) * 100
        color = LANG_COLORS.get(name, "#8b949e")
        label = f"{name} {pct:.0f}%"
        legend_items.append(
            f'<circle cx="{lx + 3:.1f}" cy="178.5" r="3" fill="{color}" />'
            f'<text x="{lx + 11:.1f}" y="182" class="legend">{html.escape(label)}</text>'
        )
        lx += 11 + len(label) * 6.8 + 22

    year_label = datetime.now(timezone.utc).strftime("%Y")

    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="860" height="200" viewBox="0 0 860 200" role="img" aria-label="Vivek Dhotre — Technology, Finance, and Risk Analytics">
  <defs>
    <pattern id="subtleDots-{mode}" width="18" height="18" patternUnits="userSpaceOnUse">
      <circle cx="2" cy="2" r="0.9" fill="{t['dot_bg']}" />
    </pattern>
  </defs>

  <style>
    .eyebrow {{ font: 600 10.5px 'JetBrains Mono', 'Fira Code', Consolas, monospace; fill: {t['muted']}; letter-spacing: 1.2px; }}
    .title {{ font: 800 34px 'Segoe UI', -apple-system, BlinkMacSystemFont, Arial, sans-serif; fill: {t['title']}; letter-spacing: 0.6px; }}
    .subtitle {{ font: 500 13.5px 'Segoe UI', -apple-system, BlinkMacSystemFont, Arial, sans-serif; fill: {t['subtitle']}; }}
    .index-num {{ font: 700 11px 'JetBrains Mono', Consolas, monospace; fill: {t['accent']}; }}
    .index-txt {{ font: 600 11px 'JetBrains Mono', Consolas, monospace; fill: {t['label']}; letter-spacing: 0.5px; }}
    .matrix-hdr {{ font: 600 10px 'JetBrains Mono', Consolas, monospace; fill: {t['muted']}; letter-spacing: 0.9px; }}
    .day-lbl {{ font: 600 8.5px 'JetBrains Mono', Consolas, monospace; fill: {t['muted']}; }}
    .legend {{ font: 500 10.5px 'JetBrains Mono', Consolas, monospace; fill: {t['label']}; }}
    .pulse-dot {{ animation: pulseSlow 2.6s ease-in-out infinite; }}
    .pulse-cell {{ animation: cellGlow 3.2s ease-in-out infinite; }}
    @keyframes pulseSlow {{
      0%, 100% {{ opacity: 1; }}
      50% {{ opacity: 0.35; }}
    }}
    @keyframes cellGlow {{
      0%, 100% {{ opacity: 1; }}
      50% {{ opacity: 0.68; }}
    }}
  </style>

  <!-- Subtle Dot-Grid Field behind Left Header -->
  <rect x="24" y="18" width="490" height="132" fill="url(#subtleDots-{mode})" opacity="0.65" />

  <!-- Minimalist 4-Corner Registration Ticks -->
  <path d="M 8 22 L 8 8 L 22 8" fill="none" stroke="{t['tick']}" stroke-width="1.2" />
  <path d="M 838 8 L 852 8 L 852 22" fill="none" stroke="{t['tick']}" stroke-width="1.2" />
  <path d="M 8 178 L 8 192 L 22 192" fill="none" stroke="{t['tick']}" stroke-width="1.2" />
  <path d="M 838 192 L 852 192 L 852 178" fill="none" stroke="{t['tick']}" stroke-width="1.2" />

  <!-- Top-Left Micro Eyebrow -->
  <circle cx="32" cy="28" r="3" fill="{t['live']}" class="pulse-dot" />
  <text x="42" y="31.5" class="eyebrow">{html.escape(USERNAME)}  //  {year_label}  ·  TECH × FINANCE × RISK</text>

  <!-- Geometric VX Monogram -->
  <g transform="translate(28, 54)">
    <path d="M 2 2 L 15 32 L 28 2" fill="none" stroke="{t['title']}" stroke-width="2.6" stroke-linecap="round" stroke-linejoin="round" />
    <path d="M 18 14 L 34 32 M 34 14 L 18 32" fill="none" stroke="{t['accent']}" stroke-width="2.4" stroke-linecap="round" />
  </g>

  <!-- Name & Positioning -->
  <text x="76" y="83" class="title">VIVEK DHOTRE</text>
  <text x="28" y="114" class="subtitle">Building Data-Driven Solutions  ·  Technology, Finance &amp; Risk Analytics</text>

  <!-- Minimalist Project Index -->
  <text x="28" y="140">
    <tspan class="index-num">01</tspan><tspan class="index-txt"> OPS-TWIN</tspan>
    <tspan class="eyebrow">   /   </tspan>
    <tspan class="index-num">02</tspan><tspan class="index-txt"> GUARDIAN</tspan>
    <tspan class="eyebrow">   /   </tspan>
    <tspan class="index-num">03</tspan><tspan class="index-txt"> NEXUS</tspan>
  </text>

  <!-- Subtle Hairline Divider with Center Node -->
  <line x1="538" y1="24" x2="538" y2="146" stroke="{t['hairline']}" stroke-width="1" />
  <circle cx="538" cy="85" r="2.2" fill="{t['accent']}" />

  <!-- Right Side: Real Contribution Matrix (18 Weeks) -->
  <text x="580" y="31.5" class="matrix-hdr">CADENCE · {WEEKS_TO_SHOW}W</text>
  <text x="828" y="31.5" text-anchor="end" class="matrix-hdr">{active_year} ACTIVE DAYS</text>
  {day_labels}
  {"".join(matrix_cells)}

  <!-- Bottom Real Language Spectrum Hairline -->
  {"".join(bar_rects)}
  {"".join(legend_items)}
  <text x="832" y="182" text-anchor="end" class="matrix-hdr">GOOGLE PM CERTIFIED</text>
</svg>
"""


def main() -> None:
    ASSETS_DIR.mkdir(parents=True, exist_ok=True)
    days, langs = fetch_github_data()
    for mode in ("dark", "light"):
        svg = render_svg(mode, days, langs)
        (ASSETS_DIR / f"hero-{mode}.svg").write_text(svg, encoding="utf-8")


if __name__ == "__main__":
    main()
