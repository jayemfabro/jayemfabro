import json, os, urllib.request
from collections import Counter
from datetime import date, datetime, timedelta, timezone
from html import escape

USER = os.getenv("GITHUB_USERNAME", "jayemfabro")
TOKEN = os.environ["GITHUB_TOKEN"]
HEADERS = {"Authorization": f"Bearer {TOKEN}", "Accept": "application/vnd.github+json",
           "X-GitHub-Api-Version": "2022-11-28", "User-Agent": "profile-stats-dashboard"}

def call(url, payload=None):
    data = json.dumps(payload).encode() if payload is not None else None
    req = urllib.request.Request(url, data=data, headers=HEADERS,
                                 method="POST" if data is not None else "GET")
    with urllib.request.urlopen(req, timeout=30) as response:
        return json.loads(response.read().decode())

def rest(path):
    return call("https://api.github.com" + path)

def txt(x, y, value, size=13, color="#dce7f7", weight=500, anchor="start"):
    return (f'<text x="{x}" y="{y}" fill="{color}" font-size="{size}" '
            f'font-weight="{weight}" text-anchor="{anchor}" '
            f'font-family="monospace">{escape(str(value))}</text>')

def card(x, y, w, h, title):
    return (f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="18" '
            f'fill="#101722" stroke="#263247"/>' + txt(x+22, y+30, title, 14, "#d9e3f2", 700))

def streaks(days):
    active = sorted(d for d, n in days.items() if n)
    longest = run = 0
    prev = None
    for d in active:
        run = run + 1 if prev and d == prev + timedelta(days=1) else 1
        longest, prev = max(longest, run), d
    cursor = date.today() if days.get(date.today(), 0) else date.today()-timedelta(days=1)
    current = 0
    while days.get(cursor, 0):
        current += 1
        cursor -= timedelta(days=1)
    return current, longest

def donut(cx, cy, values, colors, center):
    radius, circumference = 54, 2*3.141592653589793*54
    total = sum(values) or 1
    out = [f'<circle cx="{cx}" cy="{cy}" r="{radius}" fill="none" stroke="#202b3a" stroke-width="22"/>']
    offset = 0
    for value, color in zip(values, colors):
        length = circumference*value/total
        out.append(f'<circle cx="{cx}" cy="{cy}" r="{radius}" fill="none" stroke="{color}" stroke-width="22" stroke-dasharray="{length:.2f} {circumference-length:.2f}" stroke-dashoffset="{-offset:.2f}" transform="rotate(-90 {cx} {cy})"/>')
        offset += length
    out += [txt(cx, cy+5, center, 21, "#e5eefc", 800, "middle"), txt(cx, cy+24, "languages", 10, "#8290a5", 500, "middle")]
    return "".join(out)

def main():
    profile = rest(f"/users/{USER}")
    repos, page = [], 1
    while True:
        batch = rest(f"/users/{USER}/repos?per_page=100&page={page}&type=owner")
        repos.extend(r for r in batch if not r.get("fork") and not r.get("private"))
        if len(batch) < 100: break
        page += 1

    now = datetime.now(timezone.utc)
    query = """query($login:String!, $from:DateTime!, $to:DateTime!) {
      user(login:$login) { contributionsCollection(from:$from,to:$to) {
        contributionCalendar { totalContributions weeks { contributionDays { date contributionCount } } }
      } } }"""
    result = call("https://api.github.com/graphql", {"query": query, "variables": {
        "login": USER, "from": (now-timedelta(days=365)).isoformat(), "to": now.isoformat()}})
    if result.get("errors"): raise RuntimeError(json.dumps(result["errors"]))
    cal = result["data"]["user"]["contributionsCollection"]["contributionCalendar"]
    days = {date.fromisoformat(d["date"]): d["contributionCount"]
            for w in cal["weeks"] for d in w["contributionDays"]}
    current, longest = streaks(days)
    weekdays = [0]*7
    for d, n in days.items(): weekdays[d.weekday()] += n

    by_repo, by_code = Counter(), Counter()
    for repo in repos:
        if repo.get("language"): by_repo[repo["language"]] += 1
        try: by_code.update(rest(f"/repos/{USER}/{repo['name']}/languages"))
        except Exception: pass

    palette = ["#3988df", "#f0523b", "#f0dc58", "#9560e8", "#cf5b9a"]
    def language_panel(x, y, title, counter):
        entries = counter.most_common(5) or [("No language data", 1)]
        out = [card(x, y, 485, 220, title), donut(x+112, y+126, [v for _,v in entries], palette, len(entries))]
        for i, (name, value) in enumerate(entries):
            yy = y+82+i*27
            out += [f'<circle cx="{x+225}" cy="{yy-4}" r="5" fill="{palette[i]}"/>',
                    txt(x+241, yy, name[:18], 12, "#cbd7e8"),
                    txt(x+455, yy, f"{value/sum(v for _,v in entries)*100:.1f}%", 12, palette[i], 700, "end")]
        return "".join(out)

    svg = [
      '<svg xmlns="http://www.w3.org/2000/svg" width="1100" height="680" viewBox="0 0 1100 680">',
      '<defs><linearGradient id="edge"><stop stop-color="#58a6ff"/><stop offset="1" stop-color="#d66ad6"/></linearGradient><linearGradient id="bar" x1="0" y1="1" x2="0" y2="0"><stop stop-color="#397bd7"/><stop offset="1" stop-color="#d86bb5"/></linearGradient><filter id="glow"><feGaussianBlur stdDeviation="2" result="b"/><feMerge><feMergeNode in="b"/><feMergeNode in="SourceGraphic"/></feMerge></filter></defs>',
      '<rect width="1100" height="680" rx="22" fill="#0b1018"/><rect x="2" y="2" width="1096" height="676" rx="22" fill="none" stroke="url(#edge)" stroke-width="2">'
    ]
    svg[-1] += '</rect>'
    for i in range(48):
        x, y = (i*197+37)%1080+10, (i*113+19)%650+12
        svg.append(f'<circle cx="{x}" cy="{y}" r="{1.2 if i%4 else 2}" fill="#dbe8ff" opacity="{.25+(i%5)*.12}" filter="url(#glow)"><animate attributeName="opacity" values="0.18;0.85;0.18" dur="{2.5+(i%6)*0.7}s" begin="{(i%9)*0.35}s" repeatCount="indefinite"/></circle>')
    svg += [txt(28,42,"GITHUB STATS",22,"#a9a0ff",800), txt(1070,40,"LIVE FROM GITHUB · UPDATED DAILY",10,"#8390a5",500,"end"),
            card(24,62,515,205,"CONTRIBUTIONS & STREAK"),
            txt(130,150,f"{cal['totalContributions']:,}",36,"#61a5ff",800,"middle"),
            txt(130,177,"Contributions",13,"#d6deeb",600,"middle"),
            txt(130,198,"last 12 months",10,"#8290a5",500,"middle"),
            '<circle cx="282" cy="157" r="48" fill="none" stroke="#263348" stroke-width="10"/>',
            f'<circle cx="282" cy="157" r="48" fill="none" stroke="#d77ac6" stroke-width="10" stroke-dasharray="{min(current,365)/365*301.59:.2f} 301.59" transform="rotate(-90 282 157)"/>',
            txt(282,164,current,26,"#ffb56b",800,"middle"), txt(282,224,"CURRENT STREAK",11,"#ffb56b",700,"middle"),
            txt(430,150,longest,36,"#b38cff",800,"middle"), txt(430,177,"Longest Streak",13,"#d6deeb",600,"middle"),
            txt(430,198,"days",10,"#8290a5",500,"middle"),
            card(555,62,521,205,"CONTRIBUTIONS BY WEEKDAY")]
    maximum = max(weekdays) or 1
    for i,(name,value) in enumerate(zip(["Mon","Tue","Wed","Thu","Fri","Sat","Sun"],weekdays)):
        x, height = 585+i*68, max(4,value/maximum*93)
        svg += [f'<rect x="{x}" y="{222-height}" width="34" height="{height}" rx="7" fill="url(#bar)"/>',
                txt(x+17,211-height,value,11,"#dce6f5",700,"middle"), txt(x+17,247,name,10,"#8492a7",500,"middle")]
    svg += [language_panel(24,285,"TOP LANGUAGES BY REPOSITORY",by_repo),
            language_panel(555,285,"TOP LANGUAGES BY CODE SIZE",by_code)]
    metrics = [("PUBLIC REPOS",len(repos),"#62a8ff"),
               ("TOTAL STARS",sum(r.get("stargazers_count",0) for r in repos),"#f1d36a"),
               ("FOLLOWERS",profile.get("followers",0),"#83df8e")]
    for i,(name,value,color) in enumerate(metrics):
        x = 24+i*354
        svg += [f'<rect x="{x}" y="525" width="338" height="65" rx="15" fill="#101722" stroke="#263247"/>',
                f'<circle cx="{x+22}" cy="557" r="7" fill="{color}"/>',
                txt(x+42,562,name,13,"#cbd7e8",600), txt(x+310,562,f"{value:,}",20,color,800,"end")]
    svg += [txt(30,635,f"@{USER}",12,"#a9b7ca",700),
            txt(1070,635,f"Generated {now.strftime('%Y-%m-%d %H:%M UTC')}",10,"#738198",500,"end"),
            '</svg>']
    os.makedirs("stats",exist_ok=True)
    with open("stats/github-dashboard.svg","w",encoding="utf-8") as f: f.write("".join(svg))

if __name__ == "__main__": main()
