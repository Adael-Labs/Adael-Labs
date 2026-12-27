"""ADAEL Development Monitor — Python 3, standard library only."""
from __future__ import annotations

import argparse
from collections import Counter
from datetime import date, datetime, timedelta, timezone
from html import escape
import json
import os
from pathlib import Path
import random
import sys
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen
from xml.etree import ElementTree

API = "https://api.github.com/graphql"
PROFILE_QUERY = """
query($login: String!, $from: DateTime!, $to: DateTime!) {
  user(login: $login) {
    login
    contributionsCollection(from: $from, to: $to) {
      totalPullRequestContributions
      totalIssueContributions
      contributionCalendar {
        totalContributions
        weeks { contributionDays { date contributionCount weekday } }
      }
    }
  }
}"""
REPOS_QUERY = """
query($login: String!, $after: String) {
  user(login: $login) {
    repositories(first: 50, after: $after, ownerAffiliations: [OWNER],
                 privacy: PUBLIC, isFork: false) {
      totalCount
      pageInfo { hasNextPage endCursor }
      nodes {
        id
        languages(first: 100) {
          edges { size node { name } }
          pageInfo { hasNextPage endCursor }
        }
      }
    }
  }
}"""
LANG_QUERY = """
query($id: ID!, $after: String!) {
  node(id: $id) {
    ... on Repository {
      languages(first: 100, after: $after) {
        edges { size node { name } }
        pageInfo { hasNextPage endCursor }
      }
    }
  }
}"""

def graphql(token, query, variables):
    req = Request(API, data=json.dumps({"query": query, "variables": variables}).encode(),
                  headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json",
                           "Accept": "application/json", "User-Agent": "ADAEL-Development-Monitor"},
                  method="POST")
    try:
        with urlopen(req, timeout=45) as response:
            payload = json.load(response)
    except HTTPError as exc:
        raise RuntimeError(f"GitHub API HTTP {exc.code}. Revisa el token, permisos o límites.") from None
    except (URLError, TimeoutError) as exc:
        raise RuntimeError(f"No se pudo conectar a GitHub: {type(exc).__name__}") from None
    if payload.get("errors"):
        # Do not print raw API responses or secrets to Actions logs.
        raise RuntimeError("GraphQL devolvió errores; comprueba el usuario, esquema y permisos.")
    if not payload.get("data"):
        raise RuntimeError("GraphQL no devolvió datos.")
    return payload["data"]

def next_cursor(page, seen):
    if not page["hasNextPage"]:
        return None
    cursor = page["endCursor"]
    if not cursor or cursor in seen:
        raise RuntimeError("Paginación inválida; se conserva el SVG anterior.")
    seen.add(cursor)
    return cursor

def collect(login, request, now):
    start = now.date() - timedelta(days=364)
    start_iso = start.isoformat() + "T00:00:00Z"
    end_iso = now.isoformat().replace("+00:00", "Z")
    user = request(PROFILE_QUERY, {"login": login, "from": start_iso, "to": end_iso})["user"]
    if not user:
        raise RuntimeError("Usuario GitHub no encontrado.")
    collection = user["contributionsCollection"]
    calendar = collection["contributionCalendar"]
    totals = Counter()
    repo_cursor = None
    repo_seen = set()
    repo_count = 0
    while True:
        connection = request(REPOS_QUERY, {"login": login, "after": repo_cursor})["user"]["repositories"]
        for repo in connection["nodes"]:
            repo_count += 1
            lang = repo["languages"]
            if not lang:
                continue
            lang_seen = set()
            while True:
                for edge in lang["edges"] or []:
                    totals[edge["node"]["name"]] += edge["size"]
                cursor = next_cursor(lang["pageInfo"], lang_seen)
                if cursor is None:
                    break
                lang = request(LANG_QUERY, {"id": repo["id"], "after": cursor})["node"]["languages"]
        repo_cursor = next_cursor(connection["pageInfo"], repo_seen)
        if repo_cursor is None:
            break
    # Use the calendar directly, rather than reconstructing counts from commits.
    weeks = calendar["weeks"]
    return {"login": user["login"], "start": start.isoformat(), "end": now.date().isoformat(),
            "contributions": calendar["totalContributions"], "repositories": repo_count,
            "pull_requests": collection["totalPullRequestContributions"],
            "issues": collection["totalIssueContributions"], "weeks": weeks,
            "languages": dict(totals), "demo": False}

def demo_data():
    rng = random.Random(28)
    end = date(2026, 12, 26)
    start = end - timedelta(days=364)
    weeks = []
    days = []
    for offset in range(365):
        day = start + timedelta(days=offset)
        weekday = (day.weekday() + 1) % 7
        if weekday == 0 and days:
            weeks.append({"contributionDays": days})
            days = []
        count = rng.choice([0, 0, 0, 0, 1, 2, 3, 5, 8, 14])
        days.append({"date": day.isoformat(), "weekday": weekday, "contributionCount": count})
    if days:
        weeks.append({"contributionDays": days})
    return {"login": "Adael-Labs", "start": start.isoformat(), "end": end.isoformat(),
            "contributions": sum(d["contributionCount"] for w in weeks for d in w["contributionDays"]),
            "repositories": 10, "pull_requests": 18, "issues": 9, "weeks": weeks,
            "languages": {"TypeScript": 42000, "Kotlin": 28000, "JavaScript": 14000,
                          "Python": 9000, "CSS": 7000}, "demo": True}

BG = "#0D0B14"
SURFACE = "#171121"
EDGE = "#38264B"
MUTED = "#B4ABCA"
WHITE = "#F0ECFF"
VIOLET = "#B78CFF"
CYAN = "#51D9DA"
HEAT = ["#21182D", "#45296B", "#7043A7", "#A16AE7", "#DCC1FF"]
LANG_COLORS = ["#B78CFF", "#E88BD4", "#51D9DA", "#E3CB76", "#8CA5F8", "#AFA4BF"]
MONTHS = ["ENE","FEB","MAR","ABR","MAY","JUN","JUL","AGO","SEP","OCT","NOV","DIC"]

def render(data):
    w, h = 960, 605
    s = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}" role="img" aria-labelledby="title desc">',
         '<title id="title">ADAEL Development Monitor</title>',
         f'<desc id="desc">{escape("Datos simulados. " if data["demo"] else "")}Contribuciones: {data["contributions"]}, repositorios públicos propios sin forks: {data["repositories"]}, PR: {data["pull_requests"]}, issues: {data["issues"]}.</desc>',
         '<defs><linearGradient id="accent"><stop stop-color="#B78CFF"/><stop offset="1" stop-color="#51D9DA"/></linearGradient></defs>']
    def rect(x,y,width,height,fill,stroke="none",r=0):
        s.append(f'<rect x="{x}" y="{y}" width="{width}" height="{height}" rx="{r}" fill="{fill}" stroke="{stroke}"/>')
    def line(x1,y1,x2,y2,color=EDGE):
        s.append(f'<path d="M{x1} {y1}H{x2}" stroke="{color}" fill="none"/>' if y1==y2 else f'<path d="M{x1} {y1}L{x2} {y2}" stroke="{color}" fill="none"/>')
    def txt(x,y,value,size=13,color=WHITE,weight=400,anchor="start",mono=False):
        font = "ui-monospace,Consolas,monospace" if mono else "Arial,Helvetica,sans-serif"
        s.append(f'<text x="{x}" y="{y}" fill="{color}" font-size="{size}" font-weight="{weight}" text-anchor="{anchor}" font-family="{font}">{escape(str(value))}</text>')
    rect(1,1,958,603,BG,EDGE,12)
    rect(24,23,38,4,"url(#accent)",r=2)
    txt(24,52,"ADAEL / DEVELOPMENT MONITOR",24,WHITE,700)
    txt(24,73,"GITHUB  /  @"+data["login"],12,VIOLET,400,mono=True)
    if data["demo"]:
        rect(720,24,216,30,"#402846",r=5)
        txt(828,43,"DEMO · DATOS SIMULADOS",12,"#FFCCEB",700,"middle",True)
    else:
        rect(752,24,184,30,SURFACE,EDGE,5)
        txt(844,43,"GITHUB GRAPHQL",12,CYAN,700,"middle",True)
    txt(936,73,data["start"]+" — "+data["end"],12,MUTED,400,"end",True)

    cards = [("CONTRIBUCIONES",data["contributions"],"últimos 365 días"),
             ("REPOSITORIOS",data["repositories"],"públicos · sin forks"),
             ("PULL REQUESTS",data["pull_requests"],"últimos 365 días"),
             ("ISSUES",data["issues"],"últimos 365 días")]
    for i,(label,value,sub) in enumerate(cards):
        x = 24+i*231
        rect(x,90,219,91,SURFACE,EDGE,7)
        rect(x+12,102,3,15,VIOLET,r=1)
        txt(x+23,114,label,12,MUTED,700)
        txt(x+13,148,f"{value:,}".replace(",","."),29,WHITE,700)
        txt(x+13,168,sub,12,MUTED)

    txt(24,211,"Calendario de contribuciones",17,WHITE,700)
    txt(936,211,"365 días",12,MUTED,400,"end")
    weeks = data["weeks"]
    step = min(16.5, 860/max(len(weeks),1))
    first_x = 64
    max_count = max((d["contributionCount"] for wk in weeks for d in wk["contributionDays"]),default=0)
    def heat(value):
        if value == 0: return HEAT[0]
        if max_count == 0: return HEAT[0]
        return HEAT[min(4, 1 + int(4*(value-1)/max_count))]
    for row,label in [(1,"LUN"),(3,"MIÉ"),(5,"VIE")]:
        txt(24,252+row*13,label,9,MUTED,400,mono=True)
    last_label_x = -100
    for i,wk in enumerate(weeks):
        x = first_x+i*step
        for d in wk["contributionDays"]:
            dt = date.fromisoformat(d["date"])
            if dt.day == 1 or (i == 0 and dt.day <= 7 and last_label_x == -100):
                if x-last_label_x>=29 and x<918:
                    txt(round(x,2),234,MONTHS[dt.month-1],10,MUTED,400,mono=True)
                    last_label_x=x
            y = 242+d["weekday"]*13
            count = d["contributionCount"]
            s.append(f'<rect x="{x:.2f}" y="{y}" width="{min(step-3,13):.2f}" height="10" rx="2" fill="{heat(count)}"><title>{dt.isoformat()}: {count} contribuciones</title></rect>')
    txt(64,350,"Menos",11,MUTED)
    for i,c in enumerate(HEAT):
        rect(105+i*14,340,10,10,c,r=2)
    txt(181,350,"Más",11,MUTED)
    txt(936,350,"Actividad según el calendario de GitHub",11,MUTED,400,"end")
    line(24,366,936,366)

    txt(24,390,"Actividad semanal",17,WHITE,700)
    txt(24,410,"Últimas 12 semanas · actual parcial",11,MUTED)
    txt(500,390,"Distribución de lenguajes",17,WHITE,700)
    txt(500,410,"Bytes de código · repos públicos propios sin forks",11,MUTED)
    line(478,382,478,555)
    recent = weeks[-12:]
    weekly = [sum(d["contributionCount"] for d in wk["contributionDays"]) for wk in recent]
    peak = max(weekly,default=0)
    scale = max(2, ((peak+1)//2)*2)
    for i in range(3):
        y=430+i*40
        line(24,y,454,y,"#291E40")
        txt(454,y-4,round(scale*(1-i/2)),10,MUTED,400,"end",True)
    for i,value in enumerate(weekly):
        x=27+i*33
        height = value/scale*80
        if value>0:
            s.append(f'<rect x="{x}" y="{510-height:.2f}" width="18" height="{height:.2f}" rx="2" fill="{CYAN if i==len(weekly)-1 else VIOLET}"><title>Semana desde {escape(recent[i]["contributionDays"][0]["date"])}: {value}</title></rect>')
        else:
            rect(x,508,18,2,EDGE,r=1)
    if recent:
        txt(24,530,recent[0]["contributionDays"][0]["date"][5:],11,MUTED,400,mono=True)
        txt(454,530,recent[-1]["contributionDays"][0]["date"][5:],11,MUTED,400,"end",True)
    txt(24,550,f"{sum(weekly):,}".replace(",","."),16,WHITE,700)
    txt(90,550,"contribuciones en este período",11,MUTED)

    langs = sorted(((n,v) for n,v in data["languages"].items() if v>0),key=lambda x:(-x[1],x[0]))
    total = sum(v for _,v in langs)
    top=langs[:5]
    if len(langs)>5: top.append(("Otros",sum(v for _,v in langs[5:])))
    if not total:
        txt(500,455,"Sin datos de lenguajes disponibles",13,MUTED)
    else:
        x=500
        for i,(name,value) in enumerate(top):
            width=436*value/total
            rect(round(x,3),424,round(width,3),8,LANG_COLORS[i])
            x+=width
        for i,(name,value) in enumerate(top):
            y=450+i*18
            rect(500,y-8,8,8,LANG_COLORS[i],r=2)
            label = name if len(name)<=38 else name[:35]+"…"
            txt(515,y,label,12,WHITE)
            txt(936,y,f"{100*value/total:.1f}%",12,MUTED,400,"end",True)
    line(24,568,936,568)
    txt(24,588,"VISTA DE PRUEBA · NO SON ESTADÍSTICAS REALES" if data["demo"] else "FUENTE: GITHUB GRAPHQL API",11,MUTED,400,mono=True)
    txt(936,588,"ADAEL LABS / V1.0",11,VIOLET,400,"end",True)
    s.append("</svg>")
    return "\n".join(s)+"\n"

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--user", default="Adael-Labs")
    parser.add_argument("--output", type=Path)
    parser.add_argument("--demo", action="store_true", help="Genera solo datos ficticios identificados.")
    args=parser.parse_args()
    output = args.output or Path("preview/adael-monitor-demo.svg" if args.demo else "assets/adael-monitor.svg")
    if args.demo and output.name == "adael-monitor.svg":
        parser.error("La demo no puede sobrescribir el SVG de producción.")
    try:
        if args.demo:
            data=demo_data()
            data["login"]=args.user
        else:
            token=os.getenv("ADAEL_STATS_TOKEN")
            if not token:
                raise RuntimeError("Falta la variable ADAEL_STATS_TOKEN.")
            data=collect(args.user,lambda q,v: graphql(token,q,v),datetime.now(timezone.utc))
        svg=render(data)
        ElementTree.fromstring(svg)
        output.parent.mkdir(parents=True,exist_ok=True)
        tmp=output.with_suffix(".tmp")
        tmp.write_text(svg,encoding="utf-8")
        tmp.replace(output)
        print(f"SVG {'DEMO' if args.demo else 'REAL'} generado: {output}")
    except (RuntimeError, KeyError, ValueError, TypeError, OSError) as exc:
        print(f"Error: {exc}",file=sys.stderr)
        return 1
    return 0

if __name__=="__main__":
    sys.exit(main())
