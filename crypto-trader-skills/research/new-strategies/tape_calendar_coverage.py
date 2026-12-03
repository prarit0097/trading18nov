"""Count common four-market candle coverage without opening any network connection."""
from argparse import ArgumentParser
from base64 import b64decode
from collections import defaultdict
from datetime import datetime, timezone
from hashlib import sha256
from pathlib import Path
import gzip
import json
import math

ROOT = Path(__file__).resolve().parent
SYMBOLS = ("BTCUSD", "ETHUSD", "SOLUSD", "XRPUSD")
BLOCKS = {
    "2025-09-01": 15, "2025-11-01": 15, "2026-07-11": 10, "2026-08-11": 10,
    "2026-09-14": 7, "2026-10-12": 7, "2026-11-11": 10, "2026-11-22": 10,
}
DATA = ROOT / "tape_calendar_coverage.json"


def epoch(day):
    return int(datetime.fromisoformat(day).replace(tzinfo=timezone.utc).timestamp())


def load(name, pins):
    raw = (ROOT / name).read_bytes()
    pins[name] = sha256(raw).hexdigest()
    return json.loads(gzip.decompress(raw))


def delta_rows(target, symbol, rows):
    if symbol.removeprefix("MARK:") not in SYMBOLS:
        return
    found = target[symbol]
    for t, o, h, low, c, volume in rows:
        assert type(t) == int and t % 60 == 0
        assert all(math.isfinite(x) for x in (o,h,low,c)) and 0 < low <= min(o,c) <= max(o,c) <= h
        if symbol.startswith("MARK:"):
            active = True
        else:
            assert math.isfinite(volume) and volume >= 0 and int(volume) == volume
            active = volume >= 3
        # A duplicate with conflicting size cannot certify three contracts.
        found[t] = found.get(t, True) and active


def collect():
    pins = {}
    by_venue = {v: defaultdict(dict) for v in ("demo","production")}
    spot = {name: {s:set() for s in SYMBOLS} for name in ("binance","coinbase")}
    def series(venue, data):
        for s, rows in data.items():
            delta_rows(by_venue[venue],s,rows)
    def pages(venue, data):
        for page in data:
            assert page["resolution"] == "1m"
            delta_rows(by_venue[venue],page["symbol"],page["rows"])
    # Timestamp masks retain the originally fetched empty demo days as empty.
    calendar = load("holdout_calendar_coverage.json.gz",pins)
    for row in calendar["records"]:
        assert row["status"] == "ok"
        name = row["s"] if row["kind"] == "trade" else "MARK:"+row["s"]
        field = "active3_mask" if row["kind"] == "trade" else "valid_mask"
        occupied = int.from_bytes(b64decode(row["valid_mask"]),"little")
        active = int.from_bytes(b64decode(row[field]),"little")
        target = by_venue[row["venue"]][name]
        for minute in range(1440):
            if occupied & (1 << minute):
                target[row["start"]+minute*60] = bool(active & (1 << minute))
    for month in ("july","august","november"):
        for chunk in (1,2):
            pages("demo",load(f"native_reactivation_{month}_demo_{chunk}.json.gz",pins))
        pages("production",load(f"native_reactivation_{month}_production.json.gz",pins))
    for prefix in ("seasonal_room_07","seasonal_room_08","seasonal_room"):
        series("demo",load(prefix+"_demo.json.gz",pins)["series"])
        pages("production",load(prefix+"_production.json.gz",pins))
    for item in load("calendar_impulse_inputs.json.gz",pins)["blocks"].values():
        for venue in by_venue:
            series(venue,item[venue]["series"])
    for item in load("shock_recovery_inputs.json.gz",pins)["periods"].values():
        series("demo",item["demo"])
        pages("production",item["production"])
    for item in load("jump_recovery_delta.json.gz",pins)["blocks"].values():
        for venue, subs in item["market"].items():
            series(venue,subs)
    for venue,x in load("jump_roster_delta.json.gz",pins)["series"].items():
        series(venue,x["1m"])
    spots = list(load("jump_recovery_inputs.json.gz",pins)["blocks"].values())
    for label in ("nov11_20","nov22_dec01"):
        spots.append(load("jump_roster_spot_"+label+".json.gz",pins))
    for item in spots:
        for coin,rows in item["series"].items():
            symbol=coin+"USD"
            if symbol not in SYMBOLS:continue
            for t, o, c, quote, base in rows:
                assert t % 300 == 0 and min(o,c)>0
                if min(quote,base)>0: spot["binance"][symbol].add(t)
    for item in load("dual_usd_spot.json.gz",pins)["blocks"].values():
        for symbol in SYMBOLS:
            for t,c,volume in item[symbol[:-3]+"-USD"]:
                assert t % 300 == 0 and c>0
                if volume>0:spot["coinbase"][symbol].add(t)
    receipts=load('tape_calendar_receipts.json.gz',pins)
    for venue,day,s,seen64,yes64 in receipts['masks']:
        seen=int.from_bytes(b64decode(seen64),'little')
        yes=int.from_bytes(b64decode(yes64),'little')
        target=by_venue[venue][s]
        while seen:
            lowest=seen&-seen
            t=day+60*(lowest.bit_length()-1)
            target[t]=target.get(t,True) and bool(yes&lowest)
            seen ^= lowest
    return pins,by_venue,spot


def count():
    pins,by_venue,spots = collect()
    groups={}
    for name,days in BLOCKS.items():
        start=epoch(name)
        groups[name] = []
        def pack(series,t,step,offset=0):
            return sum(1<<j for j in range(1440//step) if series.get(t+60*(j*step+offset),False))
        for date in range(start,start+days*86400,86400):
            grid = sum(1<<m for m in range(1440) if m%60 in (5,20,35))
            sets={}; counts={"scheduled":grid.bit_count()}; strict={}
            for market,tape in by_venue.items():
                active=(1<<1440)-1
                marks=active
                for symbol in SYMBOLS:
                    active &= pack(tape[symbol],date,1)
                    marks &= pack(tape["MARK:"+symbol],date,1)
                pairs=grid & active & (active>>10)
                path=grid
                for j in range(11):
                    path &= (active&marks)>>j
                # Use preceding minute, needed for pre-entry sizing.
                path &= active<<1
                sets[market] = {"mark_pairs":grid & marks & (marks>>10),"trade_pairs":pairs,"active_path_with_plan":path}
                for m,bits in sets[market].items():counts[market+"_"+m]=bits.bit_count()
                strict[market] = path
            matched=sets["demo"]["trade_pairs"] & sets["production"]["trade_pairs"]
            joined = strict["demo"] & strict["production"]
            counts["paired_traded_endpoints"]=matched.bit_count()
            counts["paired_protected_candle_path"]=joined.bit_count()
            for venue,series in spots.items():
                times=set.intersection(*[series[s] for s in SYMBOLS])
                # Standalone five-minute bar from t-10 to t-5, fully embargoed.
                prior=sum(1<<m for m in range(1440) if grid>>m&1 and date+m*60-600 in times)
                ends=sum(1<<m for m in range(1440) if grid>>m&1 and all(date+m*60+d in times for d in (0,600)))
                counts[venue+"_spot_preceding"]=prior.bit_count()
                counts[venue+"_spot_endpoint_pairs"]=ends.bit_count()
                counts[venue+"_prior_plus_paired_delta_endpoints"]=(prior&matched).bit_count()
                counts[venue+"_prior_plus_paired_delta_paths"]=(prior&joined).bit_count()
            # A separately coded brute-force observation check on every registered clock.
            paired=[]
            for minute in range(1440):
                if minute%60 not in (5,20,35):continue
                t=date+minute*60
                for venue,tape in by_venue.items():
                    exact=all(tape[s].get(x,False) for s in SYMBOLS for x in (t,t+600))
                    full=all(tape[s].get(t-60,False) for s in SYMBOLS) and all(tape[x].get(u,False) for s in SYMBOLS for x in (s,"MARK:"+s) for u in range(t,t+601,60))
                    assert bool(sets[venue]["trade_pairs"]>>minute&1)==exact
                    assert bool(sets[venue]["active_path_with_plan"]>>minute&1)==full
                if joined>>minute&1:paired.append(minute)
            day=datetime.fromtimestamp(date,timezone.utc).date().isoformat()
            groups[name].append(dict(day=day,counts=counts,paired_path_utc_minutes=paired))
    summary={k:{metric:sum(v['counts'][metric] for v in block) for metric in block[0]['counts']} for k,block in groups.items()}
    return dict(source_sha256=pins,grid_minutes_utc=[5,20,35],summary=summary,days=groups)


if __name__=="__main__":
    p=ArgumentParser();p.add_argument("--write",action="store_true");args=p.parse_args()
    result=count()
    if args.write:DATA.write_text(json.dumps(result,separators=(",",":"),sort_keys=True)+"\n",encoding="utf8")
    assert json.loads(DATA.read_bytes())==result
    for k,v in result["summary"].items():print(k,*[v[n] for n in ("scheduled","demo_trade_pairs","production_trade_pairs","paired_traded_endpoints","paired_protected_candle_path","binance_prior_plus_paired_delta_paths","coinbase_prior_plus_paired_delta_paths")])
