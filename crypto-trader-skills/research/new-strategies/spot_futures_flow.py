"""Compare spot demand and perpetual selling using strictly earlier Binance bars."""
import csv
import io
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal
from zipfile import ZipFile

import jump_roster_capture as cap
from flow_learning import CACHE, ROOT, hashfile, schedule
from jump_roster import replay, series
from round6_inputs import BASE, fetch
from seasonal_room import read, save

SPEC = "229608badb48cef5154ae4f23ee3b4d2f80087403ed63762988640692e554546"
MONTHS = (5, 9, 10)
ARCHIVES = (("spot", "BTCUSDT"), ("um", "BTCUSDT"), ("spot", "ETHUSDT"))
LOCAL = CACHE.parent / "spot-futures-flow"
TERMS = ROOT / "jump_roster_delta.json.gz"


def archive(market, pair, month):
    base = BASE if market == "um" else "https://data.binance.vision/data/spot"
    folder = CACHE if market == "um" else LOCAL / "spot"
    folder.mkdir(exist_ok=True, parents=True)
    name = f"{pair}-5m-2026-{month:02}.zip"
    receipt = fetch((folder, f"{base}/monthly/klines/{pair}/5m/{name}"))
    bars = {}
    if receipt["status"] != "verified":
        return receipt, bars
    factor = 1000 if market == "um" else 1000000
    with ZipFile(folder / name) as z:
        inner, = z.namelist()
        with z.open(inner) as data:
            for row in csv.reader(io.TextIOWrapper(data, encoding="utf8")):
                if row[0] == "open_time":
                    continue
                t, rem = divmod(int(row[0]), factor)
                assert t % 300 == rem == 0 and int(row[6]) == (t+300)*factor-1 and t not in bars
                o,c,q,b = (Decimal(row[i]) for i in (1,4,7,10))
                assert min(o,c)>0 and 0<=b<=q
                bars[t] = (o,c,q,b)
    return receipt, bars


def decide(spot, perp, eth):
    if any(x is None or x[2]<=0 for x in (spot,perp,eth)):
        return None
    o,c,q,b = spot
    _,_,pq,pb = perp
    _,_,eq,eb = eth
    if abs(c-o)*100000 < 178*o:
        return 0
    if c>o and 100*b>=55*q and 100*pb<=45*pq and 2*eb>eq:
        return 1
    if c<o and 100*b<=45*q and 100*pb>=55*pq and 2*eb<eq:
        return -1
    return 0


def signals(month):
    sources = [archive(m,s,month) for m,s in ARCHIVES]
    offers, used, unknown, rows = [], set(), set(), []
    for t in schedule(month):
        features = [bars.get(t-600) for _,bars in sources]
        side = decide(*features)
        day = t//86400
        if side is None:
            unknown.add(day)
        admit = bool(side and day not in used and day not in unknown)
        if admit:
            used.add(day)
            offers.append((t,side))
        rows.append([t,[[str(v) for v in x] if x else None for x in features],side,admit])
    path = ROOT / f"spot_futures_flow_signals_{month:02}.json.gz"
    save(path, dict(protocol=SPEC, sources=[r for r,_ in sources], rows=rows))
    return offers, hashfile(path)


def fetch_market(offers, path, score_hash, protocol=SPEC, cache=LOCAL):
    cap.CACHE = cache / "delta"
    cap.CACHE.mkdir(exist_ok=True, parents=True)
    wanted = defaultdict(set)
    for t,_ in offers:
        for s in cap.SYMS:
            for sym,res,stamps in ((s,"5m",range(t-7200,t,300)),(s,"1m",range(t-60,t+601,60)),
                                   ("MARK:"+s,"1m",range(t,t+600,60))):
                for u in stamps:
                    wanted[sym,res,u//86400].add(u)
    jobs = [(v,s,res,ts) for v in cap.j.VENDORS for (s,res,_),ts in sorted(wanted.items())]
    with ThreadPoolExecutor(6) as pool:
        pages = [dict(source=r,rows=rows) for r,rows in pool.map(cap.job,jobs)]
    save(path,dict(protocol=protocol,signals=score_hash,products=hashfile(TERMS),pages=pages))


def evaluate(month, offers, score_hash, *, prefix="spot_futures_flow", protocol=SPEC, cache=LOCAL):
    path = ROOT / f"{prefix}_market_{month:02}.json.gz"
    if not path.exists():
        fetch_market(offers,path,score_hash,protocol,cache)
    market = read(path)
    assert (market["protocol"], market["signals"], market["products"]) == (protocol,score_hash,hashfile(TERMS))
    result = dict(source=hashfile(path), offers=offers, venues={}, protocol=protocol, orders=0)
    for venue, terms in read(TERMS)["products"].items():
        products = {s:{**p, **{k:dict(symbol=p[k]) for k in ("underlying_asset","quoting_asset","settling_asset")}} for s,p in terms.items()}
        grouped = {"1m":{k:[] for s in cap.SYMS for k in (s,"MARK:"+s)}, "5m":{s:[] for s in cap.SYMS}}
        for page in market["pages"]:
            src = page["source"]
            if src["venue"] == venue:
                grouped[src["resolution"]][src["symbol"]].extend(page["rows"])
        result["venues"][venue] = replay(offers,{res:series(r) for res,r in grouped.items()},products)
        print(month,venue,result["venues"][venue]["standalone"]["five_candidate"],flush=True)
    save(ROOT / f"{prefix}_result_{month:02}.json.gz",result)


if __name__ == "__main__":
    assert cap.j.digest((ROOT/"spot_futures_flow_protocol.md").read_bytes().replace(b"\r\n",b"\n")) == SPEC
    for month in MONTHS:
        offers, checksum = signals(month)
        print(month,"first offers",len(offers),flush=True)
        evaluate(month,offers,checksum)
