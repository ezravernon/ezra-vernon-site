"""Training dashboard for the locked (secret) section. Called by tools/secret.py; the output is encrypted with the rest.

Inputs
  site/data/activities.json   the public activity log (built by tools/build.py, so run that first)
  tools/secret/health.json    private COROS health data, written by the weekly update and NEVER committed:
    {"pulled": "YYYY-MM-DD",
     "rhr":   {"YYYY-MM-DD": bpm, ...},                                   # resting heart rate, ~13 weeks
     "sleep": {"YYYY-MM-DD": [score, minutes_asleep_incl_naps], ...},     # wake-up days, ~13 weeks
     "hrv":   {"YYYY-MM-DD": [avg_ms, normal_low, normal_high, baseline], ...},   # ~2 weeks
     "load":  {"YYYY-MM-DD": [short_term, long_term, ratio, "COROS comment"], ...}, # ~31 days
     "fitness": {"vo2max": 55, "level": 90, "threshold": "4:27", "predictions": {"5 km": "21:20", ...}}}
  Missing parts are skipped; the activity-based sections always render.

Everything is static SVG/HTML (scripts don't run inside the decrypted page); hover text comes from SVG <title>.
"""
import datetime as dt, html, json, math, pathlib, statistics

ROOT = pathlib.Path(__file__).resolve().parent.parent
ACTS = ROOT / "site" / "data" / "activities.json"
HEALTH = ROOT / "tools" / "secret" / "health.json"

TEAL, WHITE, SOFT, LINE = "#5FC4BE", "#ffffff", "rgba(255,255,255,.55)", "rgba(255,255,255,.14)"
esc = lambda s: html.escape(str(s), quote=True)
D = lambda d: d if isinstance(d, dt.date) else dt.date.fromisoformat(d)


def nice(d, year=False):
    d = D(d) if isinstance(d, str) else d
    return f"{d:%b} {d.day}" + (f", {d.year}" if year else "")


def hm(sec):
    h, m = divmod(round(sec / 60), 60)
    return f"{h}h {m:02d}m" if h else f"{m} min"


def pace(sec, meters):
    p = sec / (meters / 1000)
    return f"{int(p // 60)}:{int(p % 60):02d} /km"


def monday(d):
    return d - dt.timedelta(days=d.weekday())


# ------------------------------------------------------------------ small SVG helpers
def svg_tip(x, lines, W, T):
    """Tooltip box (hidden until its hover group is hovered or focused; CSS in build.py: .d-hov / .d-on)."""
    w = max(len(l) for l in lines) * 6.6 + 20
    h = 18 * len(lines) + 10
    tx = x + 12 if x + 12 + w <= W else x - 12 - w
    rows = "".join(f'<text x="{tx + 10:.1f}" y="{T + 20 + 18 * i}"{" class=\"d-tip-h\"" if i == 0 else ""}>{esc(l)}</text>' for i, l in enumerate(lines))
    return f'<g class="d-on d-tip"><rect x="{tx:.1f}" y="{T + 2}" width="{w:.0f}" height="{h}" rx="6"/>{rows}</g>'


def line_chart(series, label, unit, band=None, height=200, ymin=None, ymax=None, fmt=lambda v: f"{v:.0f}", extra=None):
    """series: list of (name, colour, [(date, value)], dashed). band: [(date, lo, hi)] drawn behind.
    Hovering anywhere over a day shows a dot on each line and a box with the exact numbers; extra = {date: [more lines]}."""
    W, H, L, R, T, B = 720, height, 40, 12, 14, 26
    pts = [p for _, _, s, _ in series for p in s]
    if not pts:
        return ""
    xs = [D(d) for d, _ in pts] + ([D(d) for d, _, _ in band] if band else [])
    x0, x1 = min(xs), max(xs)
    vals = [v for _, v in pts] + ([v for _, lo, hi in band for v in (lo, hi)] if band else [])
    lo = ymin if ymin is not None else min(vals)
    hi = ymax if ymax is not None else max(vals)
    pad = (hi - lo) * 0.12 or 1
    lo, hi = (lo if ymin is not None else lo - pad), (hi if ymax is not None else hi + pad)
    span = max((x1 - x0).days, 1)
    X = lambda d: L + (W - L - R) * (D(d) - x0).days / span
    Y = lambda v: T + (H - T - B) * (1 - (v - lo) / (hi - lo))
    g = []
    for i in range(4):
        v = lo + (hi - lo) * i / 3
        g.append(f'<line x1="{L}" x2="{W - R}" y1="{Y(v):.1f}" y2="{Y(v):.1f}" stroke="{LINE}"/>'
                 f'<text x="{L - 6}" y="{Y(v) + 4:.1f}" text-anchor="end">{fmt(v)}</text>')
    # month ticks
    d = x0.replace(day=1)
    while d <= x1 and span > 45:
        if d >= x0:
            g.append(f'<text x="{X(d):.1f}" y="{H - 6}" text-anchor="middle">{d:%b}</text>')
        d = (d.replace(day=28) + dt.timedelta(days=4)).replace(day=1)
    if span <= 45:  # short charts: label the first and last day instead
        g.append(f'<text x="{L}" y="{H - 6}">{nice(x0)}</text><text x="{W - R}" y="{H - 6}" text-anchor="end">{nice(x1)}</text>')
    if band:
        top = " ".join(f"{X(d):.1f},{Y(h):.1f}" for d, _, h in band)
        bot = " ".join(f"{X(d):.1f},{Y(l):.1f}" for d, l, _ in reversed(band))
        g.append(f'<polygon points="{top} {bot}" fill="rgba(95,196,190,.14)"/>')
    for name, col, s, dashed in series:
        s = sorted(s)
        path = " ".join(f"{X(d):.1f},{Y(v):.1f}" for d, v in s)
        g.append(f'<polyline points="{path}" fill="none" stroke="{col}" stroke-width="{1.5 if dashed else 2}"'
                 f'{" stroke-dasharray=\"4 4\"" if dashed else ""} stroke-linejoin="round" stroke-linecap="round"/>')
    # hover columns, one per day that has data
    days = sorted({D(d) for _, _, s, _ in series for d, _ in s})
    lookup = [(name, col, {D(d): v for d, v in s}) for name, col, s, _ in series]
    u = f" {unit}" if unit else ""
    for i, d in enumerate(days):
        x = X(d)
        left = (X(days[i - 1]) + x) / 2 if i else L
        right = (X(days[i + 1]) + x) / 2 if i < len(days) - 1 else W - R
        lines = [nice(d, True)]
        dots = []
        for name, col, vals in lookup:
            if d in vals:
                lines.append(f"{name}: {fmt(vals[d])}{u}")
                dots.append(f'<circle cx="{x:.1f}" cy="{Y(vals[d]):.1f}" r="4.5" fill="{col}" stroke="#000" stroke-width="2"/>')
        lines += (extra or {}).get(d.isoformat(), [])
        g.append(f'<g class="d-hov" tabindex="0" aria-label="{esc(", ".join(lines))}">'
                 f'<rect class="d-hit" x="{left:.1f}" y="{T}" width="{max(right - left, 1):.1f}" height="{H - T - B}" fill="transparent"/>'
                 f'<g class="d-on"><line x1="{x:.1f}" x2="{x:.1f}" y1="{T}" y2="{H - B}" stroke="rgba(255,255,255,.35)"/>{"".join(dots)}</g>'
                 f'{svg_tip(x, lines, W, T)}</g>')
    return f'<div class="d-scroll"><svg class="d-chart" viewBox="0 0 {W} {H}" role="img" aria-label="{esc(label)}">{"".join(g)}</svg></div>'


def bar_chart(bars, label, unit, height=200, fmt=lambda v: f"{v:g}", ref=None, ref_label=""):
    """bars: [(tick, value, tooltip, highlight)]"""
    W, H, L, R, T, B = 720, height, 40, 12, 14, 26
    top = max([v for _, v, _, _ in bars] + [ref or 0, 1])
    mag = 10 ** math.floor(math.log10(top / 4))
    step = next(m * mag for m in (1, 2, 2.5, 5, 10) if m * mag >= top / 4)
    n = math.ceil(top / step)
    hi = step * n
    bw = (W - L - R) / len(bars)
    Y = lambda v: T + (H - T - B) * (1 - v / hi)
    g = []
    for i in range(n + 1):
        v = step * i
        g.append(f'<line x1="{L}" x2="{W - R}" y1="{Y(v):.1f}" y2="{Y(v):.1f}" stroke="{LINE}"/>'
                 f'<text x="{L - 6}" y="{Y(v) + 4:.1f}" text-anchor="end">{fmt(v)}</text>')
    hov = []
    for i, (tick, v, tip, hl) in enumerate(bars):
        x = L + i * bw + bw * .18
        g.append(f'<rect class="d-bar{" is-now" if hl else ""}" data-i="{i}" x="{x:.1f}" y="{Y(v):.1f}" width="{bw * .64:.1f}" height="{Y(0) - Y(v):.1f}" rx="3"/>'
                 f'<text x="{L + i * bw + bw / 2:.1f}" y="{H - 6}" text-anchor="middle">{esc(tick)}</text>')
        lines = tip if isinstance(tip, list) else [tip]
        # hovering a column draws a bright copy of its bar on top, plus the exact numbers
        hov.append(f'<g class="d-hov" tabindex="0" aria-label="{esc(", ".join(lines))}">'
                   f'<rect class="d-hit" x="{L + i * bw:.1f}" y="{T}" width="{bw:.1f}" height="{H - T - B}" fill="transparent"/>'
                   f'<rect class="d-on d-bar-hl" x="{x - 2:.1f}" y="{Y(v) - 2:.1f}" width="{bw * .64 + 4:.1f}" height="{Y(0) - Y(v) + 2:.1f}" rx="4"/>'
                   f'{svg_tip(x + bw * .64, lines, W, T)}</g>')
    if ref:
        g.append(f'<line x1="{L}" x2="{W - R}" y1="{Y(ref):.1f}" y2="{Y(ref):.1f}" stroke="{TEAL}" stroke-width="1.5" stroke-dasharray="5 4"/>')
    g += hov
    return f'<div class="d-scroll"><svg class="d-chart" viewBox="0 0 {W} {H}" role="img" aria-label="{esc(label)}">{"".join(g)}</svg></div>'


def tile(k, v, sub=""):
    return f'<div class="d-tile"><dt>{esc(k)}</dt><dd>{v}</dd>{f"<p>{sub}</p>" if sub else ""}</div>'


def block(title, intro, inner, note=""):
    return (f'<section class="d-block"><h2>{esc(title)}</h2>{f"<p>{intro}</p>" if intro else ""}{inner}'
            f'{f"<p class=\"d-note\">{note}</p>" if note else ""}</section>')


def legend(items):
    return '<ul class="d-legend">' + "".join(
        f'<li><i style="background:{c}{";height:2px" if dashed else ""}"></i>{esc(n)}</li>' for n, c, dashed in items) + "</ul>"


# ------------------------------------------------------------------ sections
def recovery(h, today):
    out, tiles = [], []
    rhr = sorted((d, v) for d, v in (h.get("rhr") or {}).items())
    sleep = sorted((d, v) for d, v in (h.get("sleep") or {}).items())
    hrv = sorted((d, v) for d, v in (h.get("hrv") or {}).items())
    load = sorted((d, v) for d, v in (h.get("load") or {}).items())
    if load:
        d, (st, lt, ratio, comment) = load[-1]
        tiles.append(tile("Training load", f"{ratio:.2f}", f"{esc(comment)} · short {st} / long {lt}"))
    if rhr:
        avg = statistics.mean(v for _, v in rhr[-30:])
        d, v = rhr[-1]
        tiles.append(tile("Resting HR", f"{v}<small> bpm</small>", f"30-day average {avg:.0f} bpm"))
    if hrv:
        d, (a, lo, hi, base) = hrv[-1]
        state = "in your normal range" if lo <= a <= hi else ("below normal" if a < lo else "above normal")
        tiles.append(tile("Sleep HRV", f"{a}<small> ms</small>", f"{nice(d)} · {state} ({lo}–{hi})"))
    if sleep:
        d, (score, mins) = sleep[-1]
        tiles.append(tile("Sleep", f"{hm(mins * 60)}", f"{nice(d)} · score {score}"))
    if h.get("fitness", {}).get("vo2max"):
        tiles.append(tile("VO₂max", str(h["fitness"]["vo2max"]), f"Running level {h['fitness'].get('level', '–')}"))
    if tiles:
        out.append(f'<dl class="d-tiles">{"".join(tiles)}</dl>')

    if rhr:
        roll = []
        for i, (d, _) in enumerate(rhr):
            win = [v for dd, v in rhr if 0 <= (D(d) - D(dd)).days < 7]
            roll.append((d, statistics.mean(win)))
        out.append(block("Resting heart rate", f"Last {len(rhr)} readings. A rising trend can mean fatigue, illness or stress; a slow drift down usually means fitness.",
                         legend([("Daily", "rgba(255,255,255,.55)", False), ("7-day average", TEAL, False)]) +
                         line_chart([("Daily", SOFT, rhr, True), ("7-day average", TEAL, roll, False)], "Resting heart rate by day", "bpm")))
    if hrv:
        out.append(block("Sleep HRV", "Overnight heart-rate variability against COROS's normal range for you (shaded). Nights below the band are worth an easier day.",
                         legend([("Nightly average", TEAL, False), ("Baseline", WHITE, True)]) +
                         line_chart([("Nightly", TEAL, [(d, v[0]) for d, v in hrv], False), ("Baseline", WHITE, [(d, v[3]) for d, v in hrv], True)],
                                    "Sleep HRV by night with normal range", "ms", band=[(d, v[1], v[2]) for d, v in hrv],
                                    extra={d: [f"Normal range: {v[1]}–{v[2]} ms"] for d, v in hrv})))
    if sleep:
        recent = [v for d, v in sleep if (today - D(d)).days < 28]
        avg_h = statistics.mean(m for _, m in recent) / 60 if recent else 0
        avg_s = statistics.mean(s for s, _ in recent) if recent else 0
        weeks = {}
        for d, (s, m) in sleep:
            weeks.setdefault(monday(D(d)), []).append(m)
        sc = {}
        for d, (s_, m) in sleep:
            sc.setdefault(monday(D(d)), []).append(s_)
        bars = [(f"{w:%b} {w.day}", statistics.mean(v) / 60,
                 [f"Week of {nice(w, True)}", f"Asleep: {hm(statistics.mean(v) * 60)} a night", f"Sleep score: {statistics.mean(sc[w]):.0f}", f"{len(v)} nights recorded"],
                 w == monday(today))
                for w, v in sorted(weeks.items())]
        out.append(block("Sleep", f"Average hours asleep per night, by week. Last 4 weeks: <b>{avg_h:.1f} h</b> a night, average score <b>{avg_s:.0f}</b>.",
                         legend([("This week", TEAL, False), ("8 hours", TEAL, True)]) + bar_chart(bars[-13:], "Average hours of sleep per night by week", "h", ref=8, ref_label="8 h")))
    if load:
        out.append(block("Training load", "Short-term (acute) against long-term (chronic) load from COROS. A ratio around 0.8–1.5 is building; well under 0.8 is backing off; far above 1.5 is a jump.",
                         legend([("Short-term", TEAL, False), ("Long-term", WHITE, True)]) +
                         line_chart([("Short-term", TEAL, [(d, v[0]) for d, v in load], False), ("Long-term", WHITE, [(d, v[1]) for d, v in load], True)],
                                    "Short-term and long-term training load by day", "", ymin=0,
                                    extra={d: [f"Ratio: {v[2]:.2f}", v[3]] for d, v in load}) +
                         '<ol class="d-ratio">' + "".join(
                             f'<li title="{nice(d)}: ratio {v[2]:.2f}, {esc(v[3])}" style="--r:{min(v[2], 1.6) / 1.6:.2f}"><span class="vh">{nice(d)}: {v[2]:.2f}, {esc(v[3])}</span></li>'
                             for d, v in load) + "</ol>",
                         note="Each square is one day's load ratio; brighter means a bigger ratio."))
    return "".join(out)


def fitness(h):
    f = h.get("fitness") or {}
    if not f:
        return ""
    rows = "".join(f"<tr><th scope=\"row\">{esc(k)}</th><td>{esc(v)}</td></tr>" for k, v in (f.get("predictions") or {}).items())
    tiles = "".join(t for t in [tile("VO₂max", esc(f.get("vo2max", "–"))), tile("Running level", esc(f.get("level", "–"))),
                                tile("Threshold pace", f"{esc(f.get('threshold', '–'))}<small> /km</small>")])
    return block("Fitness", "COROS's current estimates from your runs.", f'<dl class="d-tiles d-tiles--3">{tiles}</dl>' +
                 (f'<table class="d-table"><caption>Race predictions</caption><tbody>{rows}</tbody></table>' if rows else ""))


def records(acts, today):
    if not acts:
        return ""
    new = lambda d: (today - D(d)).days < 7
    runs = [a for a in acts if a["group"] == "running" and a.get("meters")]
    recs = []
    if runs:
        a = max(runs, key=lambda a: a["meters"])
        recs.append(("Longest run", f"{a['meters'] / 1000:.1f} km", f"{hm(a['seconds'])} · {nice(a['date'], True)}", a["date"]))
        for km in (10, 21):
            c = [a for a in runs if a["meters"] >= km * 1000 and a["seconds"] / (a["meters"] / 1000) < 15 * 60]
            if c:
                a = min(c, key=lambda a: a["seconds"] / a["meters"])
                recs.append((f"Fastest {km}+ km run", pace(a["seconds"], a["meters"]), f"{a['meters'] / 1000:.1f} km average · {nice(a['date'], True)}", a["date"]))
    a = max(acts, key=lambda a: a["seconds"])
    recs.append(("Longest day out", hm(a["seconds"]), f"{a['sport']} · {nice(a['date'], True)}", a["date"]))
    weeks = {}
    for a in acts:
        w = weeks.setdefault(monday(D(a["date"])), {"s": 0, "km": 0})
        w["s"] += a["seconds"]
        if a["group"] == "running":
            w["km"] += a.get("meters", 0) / 1000
    w, v = max(weeks.items(), key=lambda kv: kv[1]["s"])
    recs.append(("Biggest week", hm(v["s"]), f"Week of {nice(w, True)}", (w + dt.timedelta(days=6)).isoformat()))
    w, v = max(weeks.items(), key=lambda kv: kv[1]["km"])
    recs.append(("Biggest running week", f"{v['km']:.1f} km", f"Week of {nice(w, True)}", (w + dt.timedelta(days=6)).isoformat()))
    days = sorted({D(a["date"]) for a in acts})
    best, run, end = 1, 1, days[0]
    for p, q in zip(days, days[1:]):
        run = run + 1 if (q - p).days == 1 else 1
        if run > best:
            best, end = run, q
    recs.append(("Longest streak", f"{best} days", f"Ended {nice(end, True)}", end.isoformat()))
    cards = "".join(f'<li{" class=\"is-new\"" if new(d) else ""}><p class="d-k">{esc(k)}{"<span>New</span>" if new(d) else ""}</p>'
                    f'<p class="d-v">{esc(v)}</p><p>{esc(s)}</p></li>' for k, v, s, d in recs)
    return block("Personal records", "From every activity since the watch log starts. Records set in the last 7 days are marked New.",
                 f'<ul class="d-records">{cards}</ul>', note="Paces are whole-activity averages, not best splits.")


def efficiency(acts):
    pts = []
    for a in acts:
        if a["group"] != "running" or a.get("meters", 0) < 3000 or not a.get("hr"):
            continue
        p = a["seconds"] / (a["meters"] / 1000)
        if 4.5 * 60 <= p <= 7.5 * 60 and 115 <= a["hr"] <= 160:   # steady, easy-ish runs only
            pts.append((a["date"], (a["meters"] / (a["seconds"] / 60)) / a["hr"], a))
    if len(pts) < 4:
        return ""
    pts.sort(key=lambda p: p[0])
    x0 = D(pts[0][0])
    xs = [(D(d) - x0).days for d, _, _ in pts]
    ys = [v for _, v, _ in pts]
    mx, my = statistics.mean(xs), statistics.mean(ys)
    slope = sum((x - mx) * (y - my) for x, y in zip(xs, ys)) / (sum((x - mx) ** 2 for x in xs) or 1)
    first, last = my + slope * (xs[0] - mx), my + slope * (xs[-1] - mx)
    change = (last - first) / first * 100
    W, H, L, R, T, B = 720, 220, 40, 12, 14, 26
    lo, hi = min(ys) * .95, max(ys) * 1.05
    span = max(xs[-1], 1)
    X = lambda x: L + (W - L - R) * x / span
    Y = lambda v: T + (H - T - B) * (1 - (v - lo) / (hi - lo))
    g = []
    for i in range(4):
        v = lo + (hi - lo) * i / 3
        g.append(f'<line x1="{L}" x2="{W - R}" y1="{Y(v):.1f}" y2="{Y(v):.1f}" stroke="{LINE}"/><text x="{L - 6}" y="{Y(v) + 4:.1f}" text-anchor="end">{v:.2f}</text>')
    d = x0.replace(day=1)
    while (d - x0).days <= span:
        if d >= x0:
            g.append(f'<text x="{X((d - x0).days):.1f}" y="{H - 6}" text-anchor="middle">{d:%b}</text>')
        d = (d.replace(day=28) + dt.timedelta(days=4)).replace(day=1)
    g.append(f'<line x1="{X(xs[0]):.1f}" y1="{Y(first):.1f}" x2="{X(xs[-1]):.1f}" y2="{Y(last):.1f}" stroke="{TEAL}" stroke-width="2" stroke-dasharray="6 4"/>')
    for x, (dd, v, a) in zip(xs, pts):
        g.append(f'<circle cx="{X(x):.1f}" cy="{Y(v):.1f}" r="4.5" fill="#fff" fill-opacity=".85"><title>{nice(dd)}: {a["meters"] / 1000:.1f} km at {pace(a["seconds"], a["meters"])}, {a["hr"]} bpm → {v:.2f} m per beat</title></circle>')
    svg = f'<div class="d-scroll"><svg class="d-chart" viewBox="0 0 {W} {H}" role="img" aria-label="Metres per heartbeat on easy runs over time, trend {change:+.0f} percent">{"".join(g)}</svg></div>'
    verdict = "more distance for the same heartbeat: fitter" if change > 1 else ("about the same" if change > -1 else "a bit less per heartbeat: check fatigue, heat or terrain")
    return block("Aerobic efficiency", f"Metres covered per heartbeat on steady runs (4:30–7:30 /km, 115–160 bpm average; {len(pts)} runs). The trend line is <b>{change:+.0f}%</b> since {nice(x0)}, {verdict}.",
                 svg, note="Hills, heat and trail running pull this down, so read the trend rather than single dots.")


def calendar(acts, today):
    if not acts:
        return ""
    mins = {}
    for a in acts:
        mins[a["date"]] = mins.get(a["date"], 0) + a["seconds"] / 60
    start = monday(min(D(d) for d in mins))
    end = today
    weeks = (monday(end) - start).days // 7 + 1
    C, G, L, T = 18, 4, 34, 20
    W, H = L + weeks * (C + G), T + 7 * (C + G)
    lvl = lambda m: 0 if not m else 1 if m < 30 else 2 if m < 60 else 3 if m < 120 else 4
    fills = ["rgba(255,255,255,.07)", "rgba(95,196,190,.3)", "rgba(95,196,190,.55)", "rgba(95,196,190,.8)", "#5FC4BE"]
    g = [f'<text x="0" y="{T + (C + G) * i + C - 2}">{n}</text>' for i, n in ((0, "Mon"), (2, "Wed"), (4, "Fri"), (6, "Sun"))]
    lastm = None
    for w in range(weeks):
        wk = start + dt.timedelta(weeks=w)
        first = wk + dt.timedelta(days=6)   # label a month in the week that holds its 1st (or later)
        if first.month != lastm and (first.day <= 7 or lastm is None):
            if lastm is not None or w < weeks - 1:
                g.append(f'<text x="{L + w * (C + G)}" y="12">{first:%b}</text>')
            lastm = first.month
        for i in range(7):
            d = wk + dt.timedelta(days=i)
            if d > end:
                break
            m = mins.get(d.isoformat(), 0)
            g.append(f'<rect x="{L + w * (C + G)}" y="{T + i * (C + G)}" width="{C}" height="{C}" rx="2" fill="{fills[lvl(m)]}">'
                     f'<title>{nice(d, True)}: {hm(m * 60) if m else "rest day"}</title></rect>')
    svg = f'<div class="d-scroll"><svg class="d-cal" viewBox="0 0 {W} {H}" width="{W}" height="{H}" role="img" aria-label="Training calendar, one square per day">{"".join(g)}</svg></div>'
    days = sorted(D(d) for d in mins)
    cur, d = 0, today if D(max(mins)) == today else today - dt.timedelta(days=1)
    while d.isoformat() in mins:
        cur, d = cur + 1, d - dt.timedelta(days=1)
    last30 = sum(1 for d in days if (today - d).days < 30)
    total = (today - days[0]).days + 1
    stats = (f'<dl class="d-tiles d-tiles--3">{tile("Current streak", f"{cur}<small> days</small>")}'
             f'{tile("Active days, last 30", f"{last30}<small> / 30</small>")}'
             f'{tile("Active days, all time", f"{len(days)}<small> / {total}</small>", f"{len(days) / total * 100:.0f}% of days since {nice(days[0])}")}</dl>')
    key = '<p class="d-key">Less ' + "".join(f'<i style="background:{f}"></i>' for f in fills) + ' More <span>(none · under 30 min · 30–60 · 1–2 h · 2 h+)</span></p>'
    return block("Training calendar", "Every day since the watch log starts. Hover a square for that day's total.", stats + svg + key)


def weekly(acts, today):
    if not acts:
        return ""
    this = monday(today)
    weeks = [this - dt.timedelta(weeks=i) for i in range(11, -1, -1)]
    tot = {w: {"s": 0, "km": 0, "n": 0} for w in weeks}
    for a in acts:
        w = monday(D(a["date"]))
        if w in tot:
            tot[w]["s"] += a["seconds"]
            tot[w]["n"] += 1
            if a["group"] == "running":
                tot[w]["km"] += a.get("meters", 0) / 1000
    prev4 = weeks[-5:-1]
    avg_h = statistics.mean(tot[w]["s"] for w in prev4) / 3600
    avg_km = statistics.mean(tot[w]["km"] for w in prev4)
    cur = tot[this]
    days_in = (today - this).days + 1
    wk = lambda w: f"Week of {nice(w, True)}" + (" (so far)" if w == this else "")
    bars = [(f"{w:%b} {w.day}", tot[w]["s"] / 3600, [wk(w), f"Training: {hm(tot[w]['s'])}", f"Running: {tot[w]['km']:.1f} km", f"{tot[w]['n']} activities"], w == this) for w in weeks]
    km_bars = [(f"{w:%b} {w.day}", tot[w]["km"], [wk(w), f"Running: {tot[w]['km']:.1f} km", f"Training: {hm(tot[w]['s'])}"], w == this) for w in weeks]
    tiles = (f'<dl class="d-tiles d-tiles--3">{tile("This week so far", hm(cur["s"]), f"{days_in} of 7 days · {cur['n']} activities")}'
             f'{tile("4-week average", f"{avg_h:.1f}<small> h</small>", f"{avg_km:.1f} km running a week")}'
             f'{tile("Running this week", f"{cur['km']:.1f}<small> km</small>", f"{(cur['km'] / avg_km * 100 if avg_km else 0):.0f}% of your average")}</dl>')
    return block("Weekly volume", "The last 12 weeks, Monday to Sunday. This week is highlighted; the dashed line is your average over the 4 weeks before it.",
                 tiles + f"<h3>Hours · dashed line = 4-week average ({avg_h:.1f} h)</h3>" + bar_chart(bars, "Hours of training per week, last 12 weeks", "h", ref=avg_h, ref_label=f"4-wk avg {avg_h:.1f} h") +
                 f"<h3>Running km · dashed line = 4-week average ({avg_km:.0f} km)</h3>" + bar_chart(km_bars, "Running kilometres per week, last 12 weeks", "km", fmt=lambda v: f"{v:.0f}", ref=avg_km, ref_label=f"4-wk avg {avg_km:.0f} km"))


def render():
    """Returns the inner HTML of the Training tab, or "" when there is no data at all."""
    acts = json.loads(ACTS.read_text(encoding="utf-8")).get("activities", []) if ACTS.exists() else []
    h = json.loads(HEALTH.read_text(encoding="utf-8")) if HEALTH.exists() else {}
    today = D(h["pulled"]) if h.get("pulled") else dt.date.today()
    if not acts and not h:
        return ""
    head = (f'<p class="eyebrow">Training</p><h1>Dashboard.</h1>'
            f'<p class="lede">Recovery and fitness from the watch, plus everything the activity log can tell. Data to {nice(today, True)}.</p>')
    parts = [recovery(h, today), weekly(acts, today), calendar(acts, today), records(acts, today), efficiency(acts), fitness(h)]
    if not h:
        parts.insert(0, '<p class="v-empty">Recovery data wasn’t included in this week’s update, so only the activity sections are shown.</p>')
    return head + "".join(p for p in parts if p)
