"""Selection and identification audit of the two same-clock, two-market catalogue universes."""
from collections import Counter
from datetime import date
from fractions import Fraction
from hashlib import sha256
import json
import math
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parent
ARCHIVES={"fmz-round3-liquid-30m.json":"30c3617514b6e40c434a5fadaec540667525f45a35c05171ca4311e738cf14b0",
          "delta-pine-liquid-replay.json":"5c10fee6337d8ad2d9f0320df57bc56e089e613f315f14c6267fc7721ba9d0f5"}
MARKETS=("BTCUSDT","ETHUSDT")
POOLED="BTCUSDT + ETHUSDT"
PERIODS=("Reference","Later")
FAVORITES=(1829,3506,3874,4885)
REPORT=ROOT/"catalogue_uncertainty_results.json"
WORKBOOK=ROOT/"catalogue_uncertainty_workbook.json"


def pool_summary(row):
    n,w,u=row["trades"],row["net_wins"],row["unsettled"]
    assert 0<=w<=n and u>=0
    return dict(closed=n,wins=w,unsettled=u,net=row["net"],win_fraction=f"{w}/{n}" if n else None,
                eventual_win_fraction_lower=f"{w}/{n+u}" if n+u else None,
                eventual_win_fraction_upper=f"{w+u}/{n+u}" if n+u else None)


def compare(group):
    first=set();later=set();qualified=Counter();within={}
    for i,cells in group.items():
        raw=[cells[w,s] for w in PERIODS for s in MARKETS]
        active=min(r["trades"] for r in raw)
        qualified["four_rows"]+=1
        qualified["all_traded"]+=active>0
        qualified["all_at_least_30"]+=active>=30
        qualified["all_traded_zero_unsettled"]+=active>0 and all(r["unsettled"]==0 for r in raw)
        for w,dest in zip(PERIODS,(first,later)):
            if all(cells[w,s]["net"]>0 for s in MARKETS):dest.add(i)
        if i not in FAVORITES:continue
        detail={}
        for w in PERIODS:
            pooled=pool_summary(cells[w,POOLED])
            arms={s:pool_summary(cells[w,s]) for s in MARKETS}
            detail[w]=dict(pooled=pooled,markets=arms)
        within[str(i)]=detail
    passing=first&later
    clean=[i for i in passing if all(group[i][w,s]["unsettled"]==0 for w in PERIODS for s in MARKETS)]
    n=len(group);lo=max(0,len(first)+len(later)-n);hi=min(len(first),len(later))
    return dict(comparability=qualified,reference_pass=sorted(first),later_pass=sorted(later),both_pass=sorted(passing),
                all_positive_and_no_open=sorted(clean),retention=f"{len(passing)}/{len(first)}" if first else None,
                marginals_only_overlap_bounds=[lo,hi],
                mean_overlap_under_relabeling=str(Fraction(len(first)*len(later),n)),selected_examples=within)


def run():
    all_rows={};windows=None;archive_ids={};source_keys=set();archive_urls=None
    for name,h in ARCHIVES.items():
        binary=(ROOT.parent/name).read_bytes()
        assert sha256(binary.replace(b"\r\n",b"\n")).hexdigest()==h
        src=json.loads(binary);clocks=src.get("windows") or src["windows_by_minutes"]["30"]
        intervals={w.split()[-1]:(r["start_ist"],r["end_ist_exclusive"],r["first_bar_open_ms"],r["last_bar_close_ms"],r["bars"])
                   for w,r in clocks.items()}
        windows=intervals if windows is None else windows;assert windows==intervals
        urls={r["url"]:r["sha256"] for r in src["bar_archives"]}
        archive_urls=urls if archive_urls is None else archive_urls
        assert archive_urls==urls
        groups={}
        for r in src["results"]:
            if r.get("interval")!="30m":continue
            i=r["id"];key=(r["period"].split()[-1],r["market"])
            assert key not in groups.setdefault(i,{})
            groups[i][key]=r
        for i,g in groups.items():
            assert i not in all_rows and set(g)=={(w,s) for w in PERIODS for s in (*MARKETS,POOLED)}
            kset={v["source_sha256"] for v in g.values()};assert len(kset)==1
            source_keys.update(kset)
            for w in PERIODS:
                p=g[w,POOLED]
                for k in ("trades","net_wins","unsettled","gross","fees","execution","net"):
                    total=sum(g[w,s][k] for s in MARKETS)
                    assert math.isclose(p[k],total,rel_tol=1e-10,abs_tol=1e-8),(i,w,k,total,p[k])
        all_rows.update(groups);archive_ids[name]=compare(groups)
    assert all(windows[w][3]-windows[w][2]==(date.fromisoformat(windows[w][1])-date.fromisoformat(windows[w][0])).days*86400000 for w in PERIODS)
    assert windows["Reference"][1]==windows["Later"][0] and windows["Reference"][3]==windows["Later"][2]
    n=len(all_rows)
    return dict(files=ARCHIVES,windows=windows,unique_source_sha256=len(source_keys),common_market_archives=archive_urls,
                analytical_rows=4*n,aggregate_rows=2*n,calendar_days=(date.fromisoformat(windows["Later"][1])-date.fromisoformat(windows["Reference"][0])).days,
                by_source=archive_ids,combined=compare(all_rows))


def workbook(publish):
    from catalogue_pair_check import WORKBOOK as xlsx,screen
    data=screen(xlsx)
    if publish:WORKBOOK.write_text(json.dumps(data,indent=2)+"\n",encoding="utf8")
    else:assert data==json.loads(WORKBOOK.read_bytes())
    print(data["counts"],[(r["configuration"]["Catalogue ID"],r["configuration"]["Market"]) for r in data["retained"]])


if __name__=="__main__":
    if "--workbook" in sys.argv:workbook("--publish" in sys.argv)
    summary=run()
    if "--publish" in sys.argv:REPORT.write_text(json.dumps(summary,indent=2,allow_nan=False)+"\n",encoding="utf8")
    else:assert json.loads(json.dumps(summary))==json.loads(REPORT.read_bytes())
    combined=summary["combined"]
    print(summary["analytical_rows"],"direct rows;",summary["aggregate_rows"],"derived rows;",summary["calendar_days"],"calendar dates")
    print(combined["comparability"],combined["both_pass"],combined["all_positive_and_no_open"])
