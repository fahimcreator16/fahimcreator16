"""Builds the profile cards from real GitHub data."""
import datetime as dt, json, os, sys, time, urllib.parse, urllib.request
from collections import Counter
from html import escape

USER = os.environ.get("GH_USER", "fahimcreator16")
TOKEN = os.environ.get("GITHUB_TOKEN", "")
COLORS = ["#22d3ee", "#a855f7", "#f472b6", "#00f5a0", "#fbbf24", "#60a5fa"]


def call(url, accept="application/vnd.github+json", body=None):
    head = {"Accept": accept, "User-Agent": USER}
    if TOKEN:
        head["Authorization"] = "Bearer " + TOKEN
    data = json.dumps(body).encode() if body else None
    req = urllib.request.Request(url, data=data, headers=head)
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.load(r)


def pages(url, **kw):
    out = []
    for p in range(1, 11):
        part = call(f"{url}?per_page=100&page={p}", **kw)
        out += part
        if len(part) < 100:
            break
    return out


LAND = "https://raw.githubusercontent.com/nvkelso/natural-earth-vector/master/geojson/ne_110m_land.geojson"


def collaborators(repos):
    """People other than the owner who have commits in the owner's repositories."""
    people = {}
    for r in repos:
        try:
            for c in pages(f"https://api.github.com/repos/{USER}/{r['name']}/contributors"):
                who = c["login"]
                if c["type"] == "Bot" or who.lower() == USER.lower():
                    continue
                p = people.setdefault(who, {"commits": 0, "repos": []})
                p["commits"] += c["contributions"]
                p["repos"].append(r["name"])
        except Exception as e:
            print("contributors skipped:", r["name"], e)
    return people


def map_data(places):
    """Land outlines and coordinates for the self-reported locations."""
    land, points, found = [], [], {}
    try:
        req = urllib.request.Request(LAND, headers={"User-Agent": USER})
        with urllib.request.urlopen(req, timeout=30) as r:
            for f in json.load(r)["features"]:
                g = f["geometry"]
                polys = [g["coordinates"]] if g["type"] == "Polygon" else g["coordinates"]
                land += [poly[0] for poly in polys]
    except Exception as e:
        print("map outline skipped:", e)
    for place in places.values():
        if place == "Unknown":
            continue
        if place not in found:
            time.sleep(1.1)  # Nominatim allows at most one request per second
            try:
                q = urllib.parse.urlencode({"q": place, "format": "json", "limit": 1})
                req = urllib.request.Request("https://nominatim.openstreetmap.org/search?" + q,
                                             headers={"User-Agent": f"github-profile-map ({USER})"})
                with urllib.request.urlopen(req, timeout=30) as r:
                    hit = json.load(r)
                found[place] = (float(hit[0]["lon"]), float(hit[0]["lat"])) if hit else None
            except Exception as e:
                print("location skipped:", e)
                found[place] = None
        if found[place]:
            points.append(found[place])
    return land, points


def draw_map(land, points):
    xy = lambda lon, lat: (30 + (lon + 180) * 840 / 360, 60 + (90 - lat) * 420 / 180)
    b = t(30, 40, "Stargazers and collaborators around the world", 20, "#fff", bold=True)
    b += t(870, 40, f"{len(points)} mapped", 13, "#94a3b8", "end")
    for lon in range(-180, 181, 30):
        b += f'<path d="M{xy(lon, 90)[0]} 60V480" stroke="#16213a"/>'
    for lat in range(-90, 91, 30):
        b += f'<path d="M30 {xy(0, lat)[1]}H870" stroke="#16213a"/>'
    for ring in land:
        d = "L".join("%.1f %.1f" % xy(*pt[:2]) for pt in ring)
        b += f'<path d="M{d}Z" fill="#1e2a4a" stroke="#334a7a" stroke-width=".6"/>'
    for lon, lat in points:
        x, y = xy(lon, lat)
        b += (f'<circle cx="{x:.1f}" cy="{y:.1f}" r="4" fill="#22d3ee"/>'
              f'<circle cx="{x:.1f}" cy="{y:.1f}" r="4" fill="none" stroke="#22d3ee">'
              f'<animate attributeName="r" values="4;14" dur="2s" repeatCount="indefinite"/>'
              f'<animate attributeName="opacity" values="1;0" dur="2s" repeatCount="indefinite"/></circle>')
    if not points:
        b += t(450, 275, "Dots appear when someone stars or contributes", 15, "#94a3b8", "middle")
    save("map.svg", 500, b)


def draw_team(people):
    b = t(30, 40, "Collaborators", 20, "#fff", bold=True) + t(870, 40, f"{len(people)} people", 13, "#94a3b8", "end")
    top = sorted(people.items(), key=lambda kv: -kv[1]["commits"])[:8]
    for i, (who, p) in enumerate(top):
        y = 80 + i * 30
        b += t(30, y, who[:28], 14, "#22d3ee", bold=True) + t(330, y, ", ".join(p["repos"])[:50], 14)
        b += t(870, y, f"{p['commits']} commits", 13, "#94a3b8", "end")
    if not top:
        b += t(30, 85, "No collaborators yet. Contributors to your repositories will appear here.", 14, "#94a3b8")
    save("collaborators.svg", max(120, 70 + 30 * len(top)), b)


def gql(query, **v):
    res = call("https://api.github.com/graphql", body={"query": query, "variables": v})
    if res.get("errors"):
        raise RuntimeError(res["errors"][0].get("message"))
    return res["data"]


def history():
    """Every contribution day since the account was created, plus activity totals."""
    base = gql("""query($u:String!){user(login:$u){following{totalCount} pullRequests{totalCount} issues{totalCount}
        repositoriesContributedTo{totalCount} contributionsCollection{contributionYears totalCommitContributions}}}""", u=USER)["user"]
    days = {}
    for year in base["contributionsCollection"]["contributionYears"]:
        cal = gql("""query($u:String!,$a:DateTime!,$b:DateTime!){user(login:$u){contributionsCollection(from:$a,to:$b){
            contributionCalendar{weeks{contributionDays{date contributionCount}}}}}}""",
                  u=USER, a=f"{year}-01-01T00:00:00Z", b=f"{year}-12-31T23:59:59Z")
        for w in cal["user"]["contributionsCollection"]["contributionCalendar"]["weeks"]:
            for d in w["contributionDays"]:
                days[d["date"]] = d["contributionCount"]
    today = dt.date.today().isoformat()
    return {"days": sorted((d, c) for d, c in days.items() if d <= today),
            "commits": base["contributionsCollection"]["totalCommitContributions"],
            "prs": base["pullRequests"]["totalCount"], "issues": base["issues"]["totalCount"],
            "contributed": base["repositoriesContributedTo"]["totalCount"],
            "following": base["following"]["totalCount"]}


def collect():
    api = "https://api.github.com"
    user = call(f"{api}/users/{USER}")
    repos = [r for r in pages(f"{api}/users/{USER}/repos") if not r["fork"]]
    stars, langs = [], Counter()
    for r in repos:
        try:
            langs.update(call(f"{api}/repos/{USER}/{r['name']}/languages"))
        except Exception as e:
            print("languages skipped:", r["name"], e)
        if not r["stargazers_count"]:
            continue
        try:
            for x in pages(f"{api}/repos/{USER}/{r['name']}/stargazers", accept="application/vnd.github.star+json"):
                stars.append({"who": x["user"]["login"], "repo": r["name"], "at": x["starred_at"][:10]})
        except Exception as e:
            print("stargazers skipped:", r["name"], e)
    stars.sort(key=lambda x: x["at"])
    team = collaborators(repos)
    places = {}
    for who in list(dict.fromkeys([x["who"] for x in reversed(stars)] + list(team)))[:60]:
        try:
            places[who] = call(f"{api}/users/{who}").get("location") or "Unknown"
        except Exception:
            places[who] = "Unknown"
    try:
        hist = history()
    except Exception as e:
        print("contributions skipped:", e)
        hist = None
    return {"user": user, "repos": repos, "stars": stars, "langs": langs, "team": team,
            "places": places, "hist": hist, "world": map_data(places)}


def t(x, y, s, size=14, fill="#e2e8f0", anchor="start", bold=False):
    return (f'<text x="{x}" y="{y}" font-size="{size}" fill="{fill}" text-anchor="{anchor}" '
            f'font-weight="{700 if bold else 400}">{escape(str(s))}</text>')


def save(name, h, body):
    open(name, "w", encoding="utf-8").write(
        f'<svg xmlns="http://www.w3.org/2000/svg" width="900" height="{h}" viewBox="0 0 900 {h}" '
        f'font-family="Segoe UI,Ubuntu,Helvetica,Arial,sans-serif">'
        f'<rect x="1" y="1" width="898" height="{h-2}" rx="18" fill="#0a0f1c" stroke="#a855f7" stroke-width="2"/>'
        f'{body}</svg>')


def streaks(days):
    """Current and longest run of active days as (length, first, last)."""
    run = best = (0, None, None)
    for i, (d, c) in enumerate(days):
        if c:
            run = (run[0] + 1, run[1] or d, d)
            best = max(best, run, key=lambda r: r[0])
        elif i != len(days) - 1:  # an empty today does not break the streak yet
            run = (0, None, None)
    return run, best


def ring(cx, cy, r, share, color, width=9):
    c = 2 * 3.14159 * r
    return (f'<circle cx="{cx}" cy="{cy}" r="{r}" fill="none" stroke="#1e293b" stroke-width="{width}"/>'
            f'<circle cx="{cx}" cy="{cy}" r="{r}" fill="none" stroke="{color}" stroke-width="{width}" stroke-linecap="round" '
            f'stroke-dasharray="{c*share:.1f} {c:.1f}" transform="rotate(-90 {cx} {cy})"/>')


GRAD = '<defs><linearGradient id="a" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#a855f7" stop-opacity=".9"/><stop offset="1" stop-color="#22d3ee" stop-opacity=".05"/></linearGradient></defs>'


def draw_summary(user, hist, show):
    days = hist["days"] if hist else []
    months = {}
    for d, c in days:
        months[d[:7]] = months.get(d[:7], 0) + c
    today = dt.date.today()
    keys = []
    for back in range(11, -1, -1):
        y, m = divmod(today.year * 12 + today.month - 1 - back, 12)
        keys.append(f"{y}-{m+1:02d}")
    vals = [months.get(k, 0) for k in keys]
    b = GRAD + t(30, 45, user.get("name") or USER, 24, "#22d3ee", bold=True)
    rows = [f"{show(sum(c for _, c in days) if hist else None)} contributions in total",
            f"{show(user.get('public_repos'))} public repositories",
            f"Joined {(user.get('created_at') or '—')[:10]}",
            f"Updated {today}"]
    for i, row in enumerate(rows):
        b += f'<circle cx="36" cy="{81+i*34}" r="4" fill="{COLORS[i]}"/>' + t(50, 86 + i * 34, row, 15)
    top = max(max(vals), 1)
    pts = [(350 + i * 45, 190 - 130 * v / top) for i, v in enumerate(vals)]
    path = "M%.1f %.1f" % pts[0]
    for (x0, y0), (x1, y1) in zip(pts, pts[1:]):
        path += f"C{x0+22:.1f} {y0:.1f} {x1-22:.1f} {y1:.1f} {x1:.1f} {y1:.1f}"
    b += t(845, 40, "Contributions in the last 12 months", 12, "#94a3b8", "end")
    b += f'<path d="{path}L845 190H350Z" fill="url(#a)"/><path d="{path}" fill="none" stroke="#c084fc" stroke-width="2.5"/>'
    for i in range(0, 12, 2):
        b += t(350 + i * 45, 212, keys[i], 11, "#94a3b8", "middle")
    for v, y in ((top, 64), (0, 194)):
        b += t(870, y, v, 11, "#94a3b8", "end")
    save("summary.svg", 230, b)


def draw_streak(hist, show):
    days = hist["days"] if hist else []
    cur, best = streaks(days)
    span = lambda r: f"{r[1]} to {r[2]}" if r[1] else "Commit today to start"
    b = '<path d="M300 35V185M600 35V185" stroke="#334155"/>'
    b += t(150, 95, show(sum(c for _, c in days) if hist else None), 40, "#22d3ee", "middle", True)
    b += t(150, 130, "Total Contributions", 16, "#22d3ee", "middle")
    b += t(150, 160, f"{days[0][0]} to today" if days else "—", 12, "#94a3b8", "middle")
    b += ring(450, 80, 46, min(cur[0] / max(best[0], 1), 1), "#f472b6", 7)
    b += t(450, 93, show(cur[0] if hist else None), 36, "#00f5a0", "middle", True)
    b += t(450, 160, "Current Streak", 16, "#00f5a0", "middle", True) + t(450, 184, span(cur), 12, "#94a3b8", "middle")
    b += t(750, 95, show(best[0] if hist else None), 40, "#a855f7", "middle", True)
    b += t(750, 130, "Longest Streak", 16, "#a855f7", "middle") + t(750, 160, span(best), 12, "#94a3b8", "middle")
    save("streak.svg", 215, b)


def draw_stats(user, repos, hist, show):
    h = hist or {}
    total = sum(c for _, c in h.get("days", []))
    rows = [("Total stars earned", sum(r["stargazers_count"] for r in repos) if user else None),
            ("Commits (last year)", h.get("commits")), ("Pull requests", h.get("prs")), ("Issues", h.get("issues")),
            ("Contributed to (last year)", h.get("contributed")), ("Followers", user.get("followers")),
            ("Following", h.get("following"))]
    b = t(30, 42, "GitHub Stats", 22, "#22d3ee", bold=True)
    for i, (label, v) in enumerate(rows):
        y = 82 + i * 30
        b += f'<circle cx="36" cy="{y-5}" r="5" fill="{COLORS[i % 6]}"/>' + t(52, y, label, 15) + t(440, y, show(v), 16, "#fff", "end", True)
    level = int(total ** .5) + 1 if hist else 0
    part = (total - (level - 1) ** 2) / (2 * level - 1) if hist else 0
    b += ring(690, 155, 85, part, "#00f5a0", 12)
    b += t(690, 150, "LEVEL", 14, "#94a3b8", "middle") + t(690, 192, show(level if hist else None), 40, "#fff", "middle", True)
    b += t(690, 276, "Level grows with your contributions", 12, "#94a3b8", "middle")
    save("stats.svg", 300, b)


def draw_languages(langs):
    top = langs.most_common(8)
    total = sum(n for _, n in top) or 1
    b = t(30, 42, "Most Used Languages", 22, "#22d3ee", bold=True)
    x = 30
    for i, (name, n) in enumerate(top):
        w = 840 * n / total
        b += f'<rect x="{x:.1f}" y="62" width="{w:.1f}" height="18" fill="{COLORS[i % 6]}"/>'
        x += w
        cx, cy = 36 + (i % 4) * 215, 112 + (i // 4) * 32
        b += f'<circle cx="{cx}" cy="{cy-5}" r="6" fill="{COLORS[i % 6]}"/>' + t(cx + 14, cy, f"{name} {100*n/total:.1f}%", 14)
    if not top:
        b += t(30, 115, "No code yet", 14, "#94a3b8")
    save("languages.svg", 175, b)


def draw_stars(stars, show, known):
    b = GRAD + t(30, 42, "Star History", 22, "#fbbf24", bold=True)
    b += t(870, 42, f"Total: {show(len(stars) if known else None)}", 15, "#fbbf24", "end", True)
    n = len(stars)
    top = max(n, 4)
    for i in range(5):
        y = 270 - i * 50
        b += f'<path d="M70 {y}H860" stroke="#1e293b"/>' + t(60, y + 4, round(top * i / 4), 12, "#94a3b8", "end")
    if stars:
        first = dt.date.fromisoformat(stars[0]["at"])
        span = max((dt.date.today() - first).days, 1)
        pts = ["70,270"] + [f'{70+790*(dt.date.fromisoformat(s["at"])-first).days/span:.1f},{270-200*(i+1)/top:.1f}'
                            for i, s in enumerate(stars)] + [f"860,{270-200*n/top:.1f}"]
        line = " ".join(pts)
        b += f'<polygon points="{line} 860,270" fill="url(#a)"/><polyline points="{line}" fill="none" stroke="#f87171" stroke-width="3" stroke-linejoin="round"/>'
        b += t(70, 294, first, 12, "#94a3b8") + t(860, 294, dt.date.today(), 12, "#94a3b8", "end")
    else:
        b += t(465, 165, "The line starts with your first star", 15, "#94a3b8", "middle")
    save("stars.svg", 312, b)


def draw_achievements(user, repos, stars, hist, team):
    """Milestones unlocked only by real numbers."""
    days = hist["days"] if hist else []
    total, best = sum(c for _, c in days), streaks(days)[1][0]
    goals = [("First Commit", total, 1), ("100 Contributions", total, 100), ("7 Day Streak", best, 7),
             ("First Star", len(stars), 1), ("10 Stars", len(stars), 10), ("10 Followers", user.get("followers", 0), 10),
             ("5 Repositories", len(repos), 5), ("Team Player", len(team), 1)]
    b = t(30, 42, "Achievements", 22, "#a855f7", bold=True)
    b += t(870, 42, f"{sum(v >= g for _, v, g in goals)} / {len(goals)} unlocked", 14, "#94a3b8", "end")
    for i, (name, v, g) in enumerate(goals):
        cx, cy, done = 135 + (i % 4) * 210, 105 + (i // 4) * 120, v >= g
        color = COLORS[i % 6] if done else "#475569"
        b += ring(cx, cy, 34, min(v / g, 1), color, 6) + t(cx, cy + 9, "★" if done else f"{v}/{g}", 24 if done else 14, color, "middle", True)
        b += t(cx, cy + 58, name, 13, "#e2e8f0" if done else "#64748b", "middle")
    save("achievements.svg", 300, b)


def draw_pet(hist):
    """A pixel cat whose level follows the contribution count."""
    total = sum(c for _, c in hist["days"]) if hist else 0
    art = ["X.......X", "XX.....XX", "XXXXXXXXX", "XX.XXX.XX", "XXXXXXXXX", "XXXPXPXXX", ".XXXXXXX.", "..XXXXX..", ".XXXXXXX.", ".XX...XX."]
    cat = "".join(f'<rect x="{405+x*10}" y="{75+y*10}" width="10" height="10" fill="{"#f472b6" if ch == "P" else "#f8fafc"}"/>'
                  for y, row in enumerate(art) for x, ch in enumerate(row) if ch != ".")
    b = t(30, 42, "My Companion", 22, "#f472b6", bold=True) + t(870, 42, f"{total} contributions  •  Lv {int(total ** .5) + 1}", 14, "#94a3b8", "end")
    b += (f'<g>{cat}<animateTransform attributeName="transform" type="translate" values="-250 0;250 0;-250 0" dur="14s" repeatCount="indefinite"/></g>'
          '<path d="M60 176H840" stroke="#22d3ee" stroke-width="3" stroke-dasharray="10 10"/>')
    save("pet.svg", 200, b)


def draw(data):
    d = data or {"user": {}, "repos": [], "stars": [], "langs": Counter(), "team": {}, "places": {}, "hist": None, "world": ([], [])}
    user, repos, stars, places, hist = d["user"], d["repos"], d["stars"], d["places"], d["hist"]
    show = lambda v: "—" if v is None else v
    draw_summary(user, hist, show)
    draw_streak(hist, show)
    draw_stats(user, repos, hist, show)
    draw_languages(d["langs"])
    draw_stars(stars, show, bool(data))
    draw_achievements(user, repos, stars, hist, d["team"])
    draw_pet(hist)
    draw_team(d["team"])
    draw_map(*d["world"])

    b = t(30, 40, "Recent stargazers", 20, "#fff", bold=True) + t(590, 40, "Top locations", 20, "#fff", bold=True)
    for i, s in enumerate(reversed(stars[-8:])):
        y = 80 + i * 30
        b += t(30, y, "★ " + s["who"][:22], 14, "#fbbf24") + t(230, y, s["repo"][:24], 14) + t(430, y, s["at"], 13, "#94a3b8")
    where = Counter(places.get(w, "Unknown") for w in {s["who"] for s in stars})
    for i, (place, n) in enumerate(where.most_common(8)):
        y = 80 + i * 30
        b += t(590, y, place[:28], 14) + t(870, y, n, 14, "#22d3ee", "end", True)
    if not stars:
        b += t(30, 90, "No stargazers yet", 14, "#94a3b8") + t(590, 90, "No data yet", 14, "#94a3b8")
    save("stargazers.svg", 320, b)


if __name__ == "__main__":
    draw(None if "--empty" in sys.argv else collect())
