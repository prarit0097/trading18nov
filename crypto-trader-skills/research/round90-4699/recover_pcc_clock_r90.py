"""Compare frozen TradingView author plot data with independent USI:PCC bars."""
from bisect import bisect_right
from collections import Counter, defaultdict
from datetime import UTC, datetime, time
from decimal import Decimal as D
from hashlib import sha256
from html.parser import HTMLParser
import json
from pathlib import Path
from statistics import median
from zoneinfo import ZoneInfo

ROOT=Path(__file__).parent
NY=ZoneInfo("America/New_York")
MINUTE=60
WINDOW_START=int(datetime(2023,9,26,tzinfo=UTC).timestamp())
WINDOW_END=int(datetime(2023,10,30,tzinfo=UTC).timestamp())

class PublicJSON(HTMLParser):
    def __init__(self):
        super().__init__()
        self.capture=False
        self.tags=[]
    def handle_starttag(self,tag,attrs):
        self.capture=tag=="script" and dict(attrs).get("type")=="application/prs.init-data+json"
    def handle_endtag(self,tag):
        if tag=="script":
            self.capture=False
    def handle_data(self,text):
        if self.capture and '"ssrIdeaData":' in text:
            self.tags.append(text)

def digest(p):
    return sha256(p.read_bytes()).hexdigest()

def write(file,data):
    (ROOT/file).write_text(json.dumps(data,ensure_ascii=False,default=str,indent=2)+"\n",encoding="utf8",newline="\n")

def parse(file):
    p=PublicJSON()
    p.feed(file.read_text(encoding="utf8"))
    tagged,=p.tags
    y,=[z["ssrIdeaData"] for z in json.loads(tagged).values() if "ssrIdeaData" in z]
    return y,json.loads(y["content"],parse_float=D)

def sources(c,key):
    return [x for p in c.get("panes",[]) for x in p.get("sources",[]) if x["type"]==key]

def meta(main):
    return {x:main["symbolInfo"].get(x) for x in ("pro_name","timezone","session","pricescale","minmov")}

def stats(p):
    return {"n":len(p),"close":sum(abs(x)<D("1e-10") for x in p),
            "mean_abs":sum(map(abs,p),D(0))/len(p),"median_abs":median(map(abs,p)),"max_abs":max(map(abs,p))}

def main():
    path=ROOT/"tradingview-author.html"
    a,c=parse(path)
    assert a["uuid"]=="EmtrWuhL" and a["interval"]=="30"
    assert a["symbol"]["pro_symbol"]=="NASDAQ:NDX" and a["created_at"].startswith("2022-06-19")
    assert a["script"]["version_maj"]==1 and a["script"]["access"]==1
    response=json.loads((ROOT/"tradingview-source-response.json").read_bytes())
    assert response["version"]=="1.0" and response["scriptAccess"]=="open_no_auth"
    script=ROOT/"tradingview-author.pine"
    author_src=response["source"].replace(chr(13)+chr(10),chr(10))
    assert script.read_text(encoding="utf8")==author_src
    md=ROOT/"source-4699.md"
    fmz=md.read_text(encoding="utf8").split("``` pinescript\n",1)[1].split("```",1)[0]
    fmz=fmz[fmz.index("// This source code"):]
    assert fmz.strip()==author_src.strip()
    strategy,=sources(c,"StudyStrategy")
    ndx,=sources(c,"MainSeries")
    report=strategy["data"]["reportData"]
    assert len(report["filledOrders"])==486 and len(report["trades"])==243 and report["performance"]["all"]["totalOpenTrades"]==0
    plot=[y["value"] for y in strategy["data"]["data"]]
    assert len(plot)==2897 and [x[0] for x in plot]==sorted(set(x[0] for x in plot))
    from_idea, pc1=parse(ROOT/"pcc-idea-Y3Z6UgAj.html")
    pcc,=sources(pc1,"MainSeries")
    assert from_idea["symbol"]["pro_symbol"]=="USI:PCC"
    assert from_idea["created_at"].startswith("2023-10-05T13:06:01")
    assert meta(pcc)["session"]=="0930-1600" and meta(pcc)["timezone"]=="America/New_York"
    bars=[x["value"] for x in pcc["bars"]["data"]]
    assert bars[-1]==[1696426200,D(".940555"),D("1.714531"),D(".940555"),D("1.639093")]
    assert all(datetime.fromtimestamp(x[0],NY).time()==time(9,30) for x in bars[-700:])

    close_overrides={}
    local_sessions=defaultdict(list)
    for row in plot:
        hh=datetime.fromtimestamp(row[0],NY)
        local_sessions[hh.date()].append(hh)
    for d,session in local_sessions.items():
        end=max(session)
        if end.time()<time(15,30) and len(session)>4:
            close_overrides[d]=int(end.timestamp())+30*MINUTE

    histories={}
    windows={}
    for phase in (-420,-390,-60,-30,0,30,60,120,240,360,480,600,1440):
        for short in (False,True):
            released=[]
            raw=[]
            for t,o,h,l,z in bars:
                t_ny=datetime.fromtimestamp(t,NY)
                close=t+390*MINUTE
                if short and t_ny.date() in close_overrides:
                    close=close_overrides[t_ny.date()]
                released.append(close+phase*MINUTE)
                raw.append(z)
            got=[]
            errs=[]
            selected=[]
            for i,row in enumerate(plot):
                idx=bisect_right(released,row[0]+30*MINUTE)-1
                assert idx>=0
                got.append(raw[idx])
                if i>=19:
                    obs=sum(got[-20:],D(0))/20
                    error=obs-row[1]
                    errs.append(error)
                    if abs(error)>=D("1e-10") and len(selected)<15:
                        selected.append({"utc":row[0],"expected":obs,"actual":row[1],"error":error})
            label=f"{phase}:{short}"
            q=stats(errs)
            histories[label]={**q,"first_far_mismatches":selected}
            windows[label]=got

    choose=min(histories,key=lambda key:histories[key]["mean_abs"])
    print("best merge",choose,histories[choose],flush=True)
    mapped=windows[choose]
    transitions=[]
    for k in range(1,len(mapped)):
        if mapped[k]!=mapped[k-1]:
            transitions.append([plot[k][0],mapped[k-1],mapped[k],plot[k][1]-plot[k-1][1]])
    notes={}
    archives={}
    for p in sorted(ROOT.glob("pcc-idea-*.html")):
        try:
            pub,cc=parse(p)
            main,=sources(cc,"MainSeries")
        except (ValueError,KeyError):
            continue
        candle=[x["value"] for x in main["bars"]["data"]]
        if pub["symbol"]["pro_symbol"]!="USI:PCC" or not candle:
            continue
        held=[x for x in candle if WINDOW_START<=x[0]<WINDOW_END]
        notes[pub["uuid"]]={"pdf_link":f"https://www.tradingview.com/chart/PCC/{pub['uuid']}/",
                            "created_at":pub["created_at"],"interval":pub["interval"],"length":len(candle),
                            "span":[candle[0][0],candle[-1][0]],"public_html_sha256":digest(p),"scope_observations":held,
                            "session_metadata":meta(main)}
        archives[pub["uuid"]]=candle
    write("r90-4699-publisher-clock.json",{
        "author_page_sha256":digest(path),"author_source_sha256":digest(script),"same_pine_body_in_fmz":True,
        "author_market":a["symbol"]["pro_symbol"],"author_chart_interval":a["interval"],"author_date":a["created_at"],
        "author_closed_equity_index_trades_context_only":len(report["trades"]),
        "author_fills_context_only":len(report["filledOrders"]),"author_price_bars":len(ndx["bars"]["data"]),
        "author_plot_bars":len(plot),"pcc_public_snapshots":notes,"historical_merge_cases":histories,
        "best_merge_case":choose,"best_case_transitions":transitions,
        "early_cutoff_candidates":{str(d):t for d,t in close_overrides.items()},
        "author_strategy_report_date_range":report["settings"]["dateRange"],
    })
    print("PCC public snapshots",[(k,n["created_at"],n["length"],len(n["scope_observations"])) for k,n in notes.items()],flush=True)

if __name__=="__main__":
    main()
