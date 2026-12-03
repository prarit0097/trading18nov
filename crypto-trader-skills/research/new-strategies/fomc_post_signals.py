"""Scheduled statement and prior-week control census, with closed BTC and ETH spot responses."""
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime,timedelta,timezone
from decimal import Decimal as D
from hashlib import sha256
from html import unescape
from pathlib import Path
from urllib.request import urlopen,Request
from urllib.error import HTTPError,URLError
from zoneinfo import ZoneInfo
from zipfile import ZipFile
import csv,gzip,io,re,time,sys

from round6_inputs import fetch
from seasonal_room import read,save

ROOT=Path(__file__).resolve().parent;CACHE=Path("F:/Trade-research-scratch/fomc-post")
SPEC="0eca3be0bb0a8d1099cbe5e0a39ee99e21b98d60dce198880f24756d8b07a353"
HOST="https://www.federalreserve.gov";CAL=HOST+"/monetarypolicy/fomccalendars.htm"
NY=ZoneInfo("America/New_York");DATES=ROOT/"fomc_post_calendar.json.gz";SIGNALS=ROOT/"fomc_post_signals.json.gz"


def text(tag):return " ".join(unescape(re.sub("<[^>]+>"," ",tag)).split())
def digest(p):return sha256(p.read_bytes()).hexdigest()


def get(url):
    f=CACHE/"fed"/(sha256(url.encode()).hexdigest()+".gz");f.parent.mkdir(parents=True,exist_ok=True)
    if not f.exists():
        req=Request(url,headers={"User-Agent":"Mozilla/5.0","Accept":"text/html,application/xhtml+xml,*/*"})
        for trial in range(3):
            try:
                with urlopen(req,timeout=18) as response:b=response.read()
                break
            except (HTTPError,URLError,TimeoutError):
                if trial==2:raise
                time.sleep(trial+1)
        f.write_bytes(gzip.compress(b,mtime=0))
    raw=gzip.decompress(f.read_bytes());return raw.decode("utf8"),sha256(raw).hexdigest()


def release(ref):
    date,url,meeting=ref
    html,sha=get(url)
    when=text(re.search(r'<p[^>]+class="article__time"[^>]*>(.+?)</p>',html,re.I|re.S)[1])
    title=text(re.search(r'<h3 class="title">(.+?)</h3>',html,re.I|re.S)[1])
    timing=text(re.search(r'<p class="releaseTime">([^<]+)',html,re.I|re.S)[1])
    target=datetime.strptime(date,"%Y%m%d").replace(hour=14,tzinfo=NY)
    assert datetime.strptime(when,"%B %d, %Y").date()==target.date() and "FOMC statement" in title
    matched=re.fullmatch(r"For release at 2:00 p\.m\. (EST|EDT|ET)",timing,re.I)
    valid=bool(matched and matched[1].upper() in (target.tzname(),"ET"))
    prev=target-timedelta(days=7)
    return dict(date=target.date().isoformat(),meeting_label=meeting,url=url,statement_source_sha256=sha,
                title=title,date_label=when,release_label=timing,status="verified" if valid else "time_unverified",
                post=int(target.timestamp()) if valid else None,placebo=int(prev.timestamp()) if valid else None)


def calendar():
    html,sha=get(CAL);links=[]
    pattern=r'<strong>Statement:</strong>\s*<br\s*/?>\s*<a[^>]+>PDF</a>\s*\|\s*<a href="(/newsevents/pressreleases/monetary(20(?:24|25|26)\d{4})a\.htm)">HTML</a>'
    for k in re.finditer(pattern,html,re.I):
        url,dt=k.groups()
        if dt>"20261130":continue
        nearby=html[max(0,k.start()-1300):k.start()]
        ms=list(re.finditer(r'<div[^>]+class="[^"]*fomc-meeting__month[^"]*"[^>]*>(.*?)</div>\s*<div[^>]+class="fomc-meeting__date[^"]*"[^>]*>(.*?)</div>',nearby,re.S))
        assert ms,"Missing regular calendar date"
        mon,days=ms[-1].groups();meeting=text(mon)+" "+text(days)
        if "notation" in meeting.lower() or "unscheduled" in meeting.lower():continue
        links.append((dt,HOST+url,meeting))
    assert len(links)==len({d for d,_,_ in links})
    assert Counter(k[:4] for k,_,_ in links)=={"2024":8,"2025":8,"2026":7}
    with ThreadPoolExecutor(4) as pool:events=list(pool.map(release,sorted(links)))
    dates={e["post"] for e in events if e["post"]}
    for e in events:e["placebo_overlaps_release"]=bool(e["placebo"] in dates)
    save(DATES,dict(protocol=SPEC,calendar_url=CAL,calendar_sha256=sha,events=events))


def bar(task):
    t,s=task;day=datetime.fromtimestamp(t,timezone.utc).date().isoformat();name=f"{s}-5m-{day}.zip"
    folder=CACHE/"spot";folder.mkdir(parents=True,exist_ok=True)
    url=f"https://data.binance.vision/data/spot/daily/klines/{s}/5m/{name}"
    r=fetch((folder,url));row=None
    if r["status"]=="verified":
        with ZipFile(folder/name) as z:
            file,=z.namelist()
            with z.open(file) as f:
                scale=10**6 if day>="2025-01-01" else 1000
                for b in csv.reader(io.TextIOWrapper(f,encoding="utf8")):
                    if not b[0].isdigit() or int(b[0])!=t*scale:continue
                    assert row is None and int(b[6])==(t+300)*scale-1
                    row=[b[i] for i in (1,4,7)];assert min(map(D,row[:2]))>0 and D(row[2])>=0
    return (t,s),dict(r,bar=row)


def signals():
    d=read(DATES);events=sorted({e[q] for e in d["events"] if e["status"]=="verified" for q in ("post","placebo")})
    with ThreadPoolExecutor(6) as w:bars=dict(w.map(bar,[(t,s) for t in events for s in ("BTCUSDT","ETHUSDT")]))
    samples=[]
    for event in d["events"]:
        for group in ("post","placebo"):
            t=event[group];row=dict(event=event["date"],group=group,t=None if t is None else t+360,side=None)
            if t is None:row["status"]="unverified_release"
            elif group=="placebo" and event["placebo_overlaps_release"]:row["status"]="placebo_overlaps_release"
            else:
                row["sources"]=s={coin:bars[t,coin] for coin in ("BTCUSDT","ETHUSDT")}
                if any(v["bar"] is None or D(v["bar"][2])<=0 for v in s.values()):row["status"]="missing_or_inactive_spot"
                else:
                    returns=[D(q["bar"][1])/D(q["bar"][0])-1 for q in s.values()];row["returns"]=list(map(str,returns))
                    if returns[0]*returns[1]<=0:row["status"]="disagree_or_flat"
                    elif sum(map(abs,returns))<=D(".00356"):row["status"]="below_gate"
                    else:row.update(status="signal",side=1 if returns[0]>0 else -1)
            samples.append(row)
    save(SIGNALS,dict(protocol=SPEC,calendar_sha256=digest(DATES),rows=samples,orders=0))


if __name__=="__main__":
    assert sha256((ROOT/"fomc_post_protocol.md").read_bytes().replace(b"\r\n",b"\n")).hexdigest()==SPEC
    if "--capture" in sys.argv:calendar();signals()
    d=read(SIGNALS)
    print(Counter((e["event"][:4],e["group"],e["status"]) for e in d["rows"]))
