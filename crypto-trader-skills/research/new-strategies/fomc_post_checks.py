"""Independent release census, DST, archived spot, native portfolio and chronology audit."""
from collections import Counter,defaultdict
from datetime import date,datetime,timedelta,timezone
from decimal import Decimal as D
from fractions import Fraction as F
from hashlib import sha256
from html.parser import HTMLParser
from io import TextIOWrapper
from pathlib import Path
from urllib.parse import urlparse,parse_qs
from zipfile import ZipFile
from zoneinfo import ZoneInfo
import csv,gzip,json,re,sys

from btc_print_check_replay import match
from jump_roster_checks import COINS,EQ,budget,summary,verify_path

ROOT=Path(__file__).resolve().parent;CACHE=Path("F:/Trade-research-scratch/fomc-post")
NY=ZoneInfo("America/New_York")


def sha(b):return sha256(b).hexdigest()
def read(p):return json.loads(gzip.decompress(p.read_bytes()))


class Fed(HTMLParser):
    def __init__(self):
        super().__init__();self.section=None;self.values={};self.links=[]
    def handle_starttag(self,tag,attrs):
        a=dict(attrs);self.section=next((k for k in ("article__time","releaseTime","title") if k in a.get("class","").split()),None)
        if tag=="a":self.links.append(a.get("href",""))
    def handle_data(self,x):
        if self.section and x.strip():self.values[self.section]=x.strip()


def feddata(url,digest):
    body=gzip.decompress((CACHE/"fed"/(sha(url.encode())+".gz")).read_bytes());assert sha(body)==digest
    p=Fed();p.feed(body.decode());return p


def calendar_and_spot(raw):
    calendar=read(ROOT/"fomc_post_calendar.json.gz");scores=read(ROOT/"fomc_post_signals.json.gz")
    assert calendar["protocol"]==scores["protocol"]==sha((ROOT/"fomc_post_protocol.md").read_bytes().replace(b"\r\n",b"\n"))
    assert scores["calendar_sha256"]==sha((ROOT/"fomc_post_calendar.json.gz").read_bytes())
    evs=calendar["events"];assert Counter(e["date"][:4] for e in evs)=={"2024":8,"2025":8,"2026":7}
    if raw:cal=feddata(calendar["calendar_url"],calendar["calendar_sha256"])
    keyed={e["date"]:e for e in evs};assert len(keyed)==len(evs)
    for dt,e in keyed.items():
        official=date.fromisoformat(dt)
        assert int(re.search(r"(\d+)\*?$",e["meeting_label"])[1])==official.day
        if raw:
            assert urlparse(e["url"]).path in cal.links
            page=feddata(e["url"],e["statement_source_sha256"])
            assert page.values["article__time"]==e["date_label"] and page.values["releaseTime"]==e["release_label"] and page.values["title"]==e["title"]
        assert e["status"]=="verified" and not e["placebo_overlaps_release"]
        for key,day in (("post",official),("placebo",official-timedelta(days=7))):
            local=datetime.fromtimestamp(e[key],timezone.utc).astimezone(NY)
            assert local.date()==day and (local.hour,local.minute,local.second)==(14,0,0)
            if key=="post":assert e["release_label"] in ("For release at 2:00 p.m. "+local.tzname(),"For release at 2:00 p.m. ET")
    assert len(scores["rows"])==2*len(evs)
    for r in scores["rows"]:
        t=keyed[r["event"]][r["group"]];assert r["t"]==t+360
        gains=[]
        for sym,src in sorted(r["sources"].items()):
            assert sym in ("BTCUSDT","ETHUSDT") and src["status"]=="verified"
            if raw:
                n=src["url"].split("/")[-1];p=CACHE/"spot"/n
                assert sha(p.read_bytes())==src["sha256"]==(CACHE/"spot"/(n+".CHECKSUM")).read_text().split()[0]
                with ZipFile(p) as z:
                    n,=z.namelist()
                    with z.open(n) as f:
                        arr=[b for b in csv.reader(TextIOWrapper(f,encoding="utf8")) if b[0].isdigit() and int(b[0])==t*(10**6 if r["event"][:4]>"2024" else 1000)]
                        a,=arr;assert [a[1],a[4],a[7]]==src["bar"]
            a,b,q=map(F,src["bar"]);assert q>0;gains.append((b-a)/a)
        if min(gains)>0 and sum(gains)>F(356,100000):want=1
        elif max(gains)<0 and -sum(gains)>F(356,100000):want=-1
        else:want=None
        assert r["side"]==want
    return scores


def audit(raw):
    scores=calendar_and_spot(raw);pack=read(ROOT/"fomc_post_market.json.gz");out=read(ROOT/"fomc_post_results.json.gz")
    assert out["orders"]==0 and out["signals_sha256"]==pack["signals_sha256"]==sha((ROOT/"fomc_post_signals.json.gz").read_bytes())
    assert out["market_sha256"]==sha((ROOT/"fomc_post_market.json.gz").read_bytes())
    meta=read(ROOT/"jump_roster_delta.json.gz")["products"]
    offers=[r for r in scores["rows"] if r["side"]]
    for venue in meta:
        tape={"5m":defaultdict(dict),"1m":defaultdict(dict)};seen=defaultdict(set)
        for page in pack["pages"]:
            src=page["receipt"];k=src["resolution"];s=src["symbol"]
            if src["venue"]!=venue:continue
            url=urlparse(src["url"]);args=parse_qs(url.query)
            assert url.hostname==("cdn-ind.testnet.deltaex.org" if venue=="demo" else "api.india.delta.exchange") and url.path=="/v2/history/candles" and args["resolution"]==[k] and args["symbol"]==[s]
            lo,hi=int(args["start"][0]),int(args["end"][0])
            expect={u for r in offers for t in [r["t"]] for u in (range(t-7260,t-60,300) if k=="5m" else range(t,t+600,60) if s.startswith("MARK:") else range(t-60,t+601,60)) if lo<=u<=hi}
            assert len(expect)==src["requested_count"] and not seen[k,s]&expect;seen[k,s]|=expect
            data={r[0]:r for r in page["rows"]};assert len(data)==src["returned_count"] and data.keys()<=expect
            if raw:
                body=gzip.decompress((CACHE/"delta"/(sha(src["url"].encode())+".gz")).read_bytes());assert sha(body)==src["sha256"]
                doc=json.loads(body);assert doc["success"] and src["raw_count"]==len(doc["result"])
                assert data=={r["time"]:[r[k] for k in ("time","open","high","low","close")]+[r.get("volume")] for r in doc["result"] if r["time"] in expect}
            tape[k][s].update(data)
        for year,groups in out["years"].items():
            for label,result in groups.items():
                report=result[venue];registered=[r for r in offers if r["event"].startswith(year) and r["group"]==label]
                assert [(r["t"],r["side"]) for r in registered]==[(e["t"],e["side"]) for e in report["events"]]
                positions={}
                for e in report["events"]:
                    t=e["t"];active={}
                    for s in COINS:
                        rows=[tape["5m"][s].get(t-j*300-60) for j in range(1,25)]
                        tt=tape["1m"][s].get(t-60);prev=None if tt is None else tt[5];cov=e["coverage"][s]
                        assert cov["five_rows"]==sum(r is not None for r in rows) and cov["prior_volume"]==prev
                        total=None if None in rows else sum(D(str(r[4]))*D(r[5])*D(meta[venue][s]["contract_value"]) for r in rows)
                        assert (None if cov["turnover_usd"] is None else D(cov["turnover_usd"]))==total
                        if all((total,prev,meta[venue][s]["state"]=="live",meta[venue][s]["trading_status"]=="operational")):active[s]=(total,D(str(tt[4])))
                    for mode in ("standalone","accounts"):
                        for arm,row in e[mode].items():
                            scope,policy=arm.split("_");side={"candidate":e["side"],"reverse":-e["side"],"long":1}[policy]
                            state=positions.setdefault(arm,[EQ,EQ,D(0),defaultdict(D),False])
                            if mode=="accounts" and state[4]:assert row["status"]=="suspended";continue
                            cash,loss=(state[0],state[3][(t+19800)//86400]) if mode=="accounts" else (EQ,D(0))
                            ranking,rejections,chosen,lev,parts,st=budget(active,meta[venue],cash,loss,COINS if scope=="five" else COINS[:4])
                            assert st==row["planner"] and ranking==row["ranked"] and rejections==set(row["rejected"])
                            if chosen:verify_path(t,side,chosen,lev,parts,meta[venue],tape["1m"],cash,loss,row)
                            else:assert st==row["status"]
                            if mode=="accounts":
                                if row["status"]=="unknown_exit":state[4]=True
                                if row["status"]=="settled":
                                    state[0]+=D(str(row["net"]));state[1]=max(state[:2]);state[2]=max(state[2],state[1]-state[0])
                                    for leg in row["legs"].values():state[3][(leg["exit_evidence_clock"]+19800)//86400]+=max(D(0),-D(str(leg["net"])))
                for arm in report["standalone"]:
                    for mode in ("standalone","accounts"):summary([e[mode][arm] for e in report["events"]],report[mode][arm])
                    state=positions.get(arm,[EQ,EQ,D(0),{},False])
                    match(None if state[4] else float(state[0]-EQ),report["accounts"][arm]["terminal_net"])
                    match(None if state[4] else float(state[2]),report["accounts"][arm]["terminal_drawdown"])
                    common=[e["standalone"] for e in report["events"] if e["standalone"][arm]["status"]==e["standalone"]["five_candidate"]["status"]=="settled"]
                    check=report["paired"][arm];assert len(common)==check["n"]
                    for name,key in (("candidate","five_candidate"),("control",arm)):summary([x[key] for x in common],check[name])
                print(year,label,venue,len(registered),"signals, matched decisions and protected paths verified")


if __name__=="__main__":audit("--raw" in sys.argv)
