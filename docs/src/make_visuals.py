#!/usr/bin/env python3
"""Build the README visuals from docs/src/swiped.json (percentages only).

    python3 -I docs/src/make_visuals.py            # hero.png, hero.gif, swiped-deletions.svg in docs/images
Needs Google Chrome (headless screenshots) and ffmpeg for the GIF. Not part of the skills.
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(os.path.dirname(HERE), "images")
CHROME = "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"
W, H = 1200, 640
ACCENT, INK, MUTED, BG = "#0a66d8", "#1d1d1f", "#6e6e73", "#f5f5f7"
FONT = "-apple-system, BlinkMacSystemFont, 'SF Pro Text', 'Helvetica Neue', Helvetica, Arial, sans-serif"


def area_chart(data, width=520, height=200):
    roll = data["rolling_7_day_share"]
    n = len(roll["dates"])
    xs = [i * width / (n - 1) for i in range(n)]
    ref = [height - v / 100 * height for v in roll["app_referrer"]]
    sea = [height - (a + s) / 100 * height for a, s in zip(roll["app_referrer"], roll["search"])]
    top_ref = " ".join(f"{x:.1f},{y:.1f}" for x, y in zip(xs, ref))
    top_sea = " ".join(f"{x:.1f},{y:.1f}" for x, y in zip(xs, sea))
    back_ref = " ".join(f"{x:.1f},{y:.1f}" for x, y in reversed(list(zip(xs, ref))))
    grid = "".join(f'<line x1="0" x2="{width}" y1="{height - p / 100 * height:.1f}" y2="{height - p / 100 * height:.1f}" '
                   f'stroke="#e5e5ea" stroke-width="1"/><text x="{width + 8}" y="{height - p / 100 * height + 4:.1f}" '
                   f'font-size="12" fill="{MUTED}">{p} %</text>' for p in (0, 50, 100))
    return f"""<svg width="{width + 48}" height="{height + 34}" viewBox="0 -8 {width + 48} {height + 34}" font-family="{FONT}">
  <defs><clipPath id="reveal"><rect id="revealRect" x="0" y="0" width="{width}" height="{height}"/></clipPath></defs>
  {grid}
  <g clip-path="url(#reveal)">
    <polygon points="0,{height} {top_ref} {width},{height}" fill="{ACCENT}"/>
    <polygon points="{top_ref} {back_ref}" fill="{ACCENT}"/>
    <polygon points="{top_sea} {back_ref}" fill="{ACCENT}" fill-opacity="0.38"/>
    <polygon points="0,0 {width},0 {" ".join(f"{x:.1f},{y:.1f}" for x, y in reversed(list(zip(xs, sea))))}" fill="#d2d2d7"/>
  </g>
  <text x="0" y="{height + 20}" font-size="12" fill="{MUTED}">Nov {roll['dates'][0][3:]}</text>
  <text x="{width}" y="{height + 20}" font-size="12" fill="{MUTED}" text-anchor="end">Dec {roll['dates'][-1][3:]}</text>
</svg>"""


def hero_html(data):
    share = data["share_of_first_downloads"]
    dele = data["deleted_within_7_days"]
    ref, search = share["App referrer (links in other apps)"], share["App Store search"]
    chart = area_chart(data)
    page = f"""<!doctype html><html><head><meta charset="utf-8"><style>
html,body{{margin:0;background:{BG};font-family:{FONT};color:{INK};-webkit-font-smoothing:antialiased}}
.wrap{{width:{W}px;height:{H}px;box-sizing:border-box;padding:44px 56px;position:relative}}
.top{{font-size:15px;color:{MUTED};letter-spacing:.02em;margin-bottom:22px}}
.top b{{color:{INK};font-weight:600}}
.ask{{position:absolute;right:56px;top:84px;background:{ACCENT};color:#fff;font-size:20px;font-weight:500;
     padding:13px 20px;border-radius:22px 22px 6px 22px}}
.card{{position:absolute;left:56px;right:56px;top:152px;bottom:40px;background:#fff;border-radius:28px;
      padding:30px 34px;box-sizing:border-box;display:flex;gap:34px;box-shadow:0 1px 2px rgba(0,0,0,.04)}}
.text{{flex:1;font-size:18px;line-height:1.48}}
.text p{{margin:0 0 14px}}
.big{{font-size:56px;font-weight:700;color:{ACCENT};letter-spacing:-1.5px;line-height:1;margin:0 0 10px}}
.muted{{color:{MUTED};font-size:16px}}
.chart{{width:570px}}
.legend{{display:flex;gap:18px;font-size:14px;color:{INK};margin:4px 0 12px;flex-wrap:wrap}}
.legend i{{display:inline-block;width:12px;height:12px;border-radius:3px;margin-right:6px;vertical-align:-1px}}
.cap{{font-size:13px;color:{MUTED};margin-top:8px;line-height:1.45}}
.fade{{opacity:0}}
</style></head><body><div class="wrap">
<div class="top"><b>Swiped</b> · real App Store Connect data · percentages only · <b>app-store-skills</b></div>
<div class="ask fade" id="a0">Where do my users come from?</div>
<div class="card fade" id="a1">
  <div class="text">
    <div class="big fade" id="a2">{ref} %</div>
    <p class="fade" id="a3">of your new users came from a link inside another app. Apple names it: <b>ChatGPT</b>
    (<code>com.openai.chat</code>). App Store search brings <b>{search} %</b>.</p>
    <p class="fade" id="a4">Search users deleted the app within 7 days more often: <b>{dele['App Store search']} %</b>
    vs <b>{dele['App referrer (ChatGPT links)']} %</b> for ChatGPT links.</p>
    <p class="fade muted" id="a5">p = {dele['fisher_p_app_referrer_vs_others']}, not significant after correcting for 4 tests.
    Don't conclude yet. Next-day return: {data['return_day_n']['1']} %, day 7: {data['return_day_n']['7']} %.</p>
  </div>
  <div class="chart fade" id="a6">
    <div style="font-size:15px;font-weight:600;margin-bottom:2px">Share of first-time downloads, 7-day rolling</div>
    <div class="legend"><span><i style="background:{ACCENT}"></i>Links in other apps (ChatGPT)</span>
      <span><i style="background:{ACCENT};opacity:.38"></i>App Store search</span>
      <span><i style="background:#d2d2d7"></i>Other</span></div>
    {chart}
    <div class="cap">Analytics Reports, UTC days. Named referrer from Apple's Detailed report.</div>
  </div>
</div>
</div>
<script>
const t = parseFloat(new URLSearchParams(location.search).get('t') || '99');
const steps = {{a0:[0.3,0.8], a1:[1.0,1.4], a2:[1.4,1.9], a3:[1.7,2.3], a4:[2.6,3.2], a5:[3.3,3.8], a6:[1.6,2.0]}};
for (const [id,[s,e]] of Object.entries(steps)) {{
  const v = Math.max(0, Math.min(1, (t - s) / (e - s)));
  document.getElementById(id).style.opacity = v;
}}
const r = document.getElementById('revealRect');
const k = Math.max(0, Math.min(1, (t - 2.0) / 1.6));
r.setAttribute('width', (520 * (1 - Math.pow(1 - k, 3))).toFixed(1));
</script></body></html>"""
    return page.replace(" %</b>", "&nbsp;%</b>").replace(" %</div>", "&nbsp;%</div>").replace(" %, day", "&nbsp;%, day").replace(" %.</p>", "&nbsp;%.</p>")


def shoot(html_path, png_path, t, scale=1):
    profile = tempfile.mkdtemp(prefix="vis-chrome-")
    try:
        subprocess.run([CHROME, "--headless=new", "--disable-gpu", "--hide-scrollbars", "--no-first-run",
                        f"--user-data-dir={profile}", f"--force-device-scale-factor={scale}",
                        f"--window-size={W},{H}", f"--screenshot={png_path}",
                        f"file://{html_path}?t={t}"], capture_output=True, timeout=90, check=True)
    finally:
        shutil.rmtree(profile, ignore_errors=True)


def deletions_svg(data):
    d = data["deleted_within_7_days"]
    rows = [("App Store search", d["App Store search"], 1.0), ("Links in other apps (ChatGPT)", d["App referrer (ChatGPT links)"], 0.45),
            ("All sources", d["All sources"], 0.18)]
    w, h, x0, bar = 720, 272, 270, 380
    out = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}" font-family="{FONT}">',
           f'<rect width="{w}" height="{h}" rx="20" fill="{BG}"/>',
           f'<text x="28" y="44" font-size="19" font-weight="600" fill="{INK}">Deleted within 7 days, by where users came from</text>']
    for i, (label, value, op) in enumerate(rows):
        y = 78 + i * 46
        out.append(f'<text x="28" y="{y + 19}" font-size="16" fill="{INK}">{label}</text>')
        out.append(f'<rect x="{x0}" y="{y}" width="{bar}" height="26" rx="6" fill="#e5e5ea"/>')
        out.append(f'<rect x="{x0}" y="{y}" width="{bar * value / 30:.1f}" height="26" rx="6" fill="{ACCENT}" fill-opacity="{op}"/>')
        out.append(f'<text x="{x0 + bar * value / 30 + 10:.1f}" y="{y + 19}" font-size="16" font-weight="700" fill="{INK}">{value} %</text>')
    out.append(f'<text x="28" y="{h - 40}" font-size="14" fill="{MUTED}">Fisher exact test p = {d["fisher_p_app_referrer_vs_others"]}, '
               f'Bonferroni threshold {d["bonferroni_threshold"]}: not significant yet.</text>')
    out.append(f'<text x="28" y="{h - 18}" font-size="14" fill="{MUTED}">Swiped, devices that share analytics, Nov 14 to Dec 5 2026 downloads. '
               'Scale 0 to 30 %.</text>')
    out.append("</svg>")
    return "\n".join(out)


def main():
    with open(os.path.join(HERE, "swiped.json"), encoding="utf-8") as f:
        data = json.load(f)
    os.makedirs(OUT, exist_ok=True)
    html_path = os.path.join(HERE, "hero.html")
    with open(html_path, "w", encoding="utf-8") as f:
        f.write(hero_html(data))
    with open(os.path.join(OUT, "swiped-deletions.svg"), "w", encoding="utf-8") as f:
        f.write(deletions_svg(data))
    shoot(html_path, os.path.join(OUT, "hero.png"), 99, scale=2)
    if "--no-gif" in sys.argv or not shutil.which("ffmpeg"):
        return 0
    frames = tempfile.mkdtemp(prefix="vis-frames-")
    fps, total = 12, 4.2
    for i in range(int(total * fps) + 1):
        shoot(html_path, os.path.join(frames, f"f{i:03d}.png"), round(i / fps, 3))
    last = int(total * fps)
    for j in range(1, fps * 5):          # hold the final frame about 5 seconds
        shutil.copy(os.path.join(frames, f"f{last:03d}.png"), os.path.join(frames, f"f{last + j:03d}.png"))
    palette = os.path.join(frames, "palette.png")
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-framerate", str(fps), "-i", os.path.join(frames, "f%03d.png"),
                    "-vf", "scale=900:-1:flags=lanczos,palettegen=max_colors=96", palette], check=True)
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-framerate", str(fps), "-i", os.path.join(frames, "f%03d.png"),
                    "-i", palette, "-lavfi", "scale=900:-1:flags=lanczos [x]; [x][1:v] paletteuse=dither=none",
                    "-loop", "0", os.path.join(OUT, "hero.gif")], check=True)
    shutil.rmtree(frames, ignore_errors=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
