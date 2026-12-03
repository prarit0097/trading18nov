"""Replay original multi-level grid executions using archived, hashed public candles."""
from collections import Counter, defaultdict
from decimal import Decimal
from hashlib import sha256
from itertools import groupby
from pathlib import Path
import gzip
import json
import subprocess
import sys

from holdout_calendar import CACHE, COINS, STARTS, utc_date
from openlot_replay import HERE, DEFAULT, catalogue, prepare_code, public_text
from openlot_802_transfer import evaluate
sys.path.insert(0, str(DEFAULT / "site"))

SCRATCH = Path("F:/Trade-research-scratch/grid-release")
ANCHORS = ("BTCUSD", "ETHUSD")
MODES = ("candidate", "reversed", "all_long")
VENUES = ("demo", "production")


def load(path):
    return json.loads(gzip.decompress(path.read_bytes()) if path.suffix == ".gz" else path.read_bytes())


def seal(path, obj):
    raw = json.dumps(obj, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()
    blob = gzip.compress(raw, mtime=0)
    if path.exists():
        assert load(path) == obj
    else:
        path.write_bytes(blob)


def public_minutes(day, kind, coin, venue, receipts):
    key = f"{venue}_{kind}_{coin}_{day}"
    path = CACHE / (key + ".gz")
    raw = gzip.decompress(path.read_bytes())
    digest = sha256(raw).hexdigest()
    assert digest == path.with_suffix(".sha256").read_text().strip()
    data = json.loads(raw)
    assert data["success"]
    by_time = {r["time"]: r for r in data["result"]}
    assert len(by_time) == len(data["result"])
    assert all(day <= t < day + 86400 and t % 60 == 0 for t in by_time)
    receipts[key] = [digest, len(by_time)]
    return by_time


def group_sources(minutes, a, b):
    bars = []
    for t in range(a, b, 1800):
        frame = [minutes.get(i) for i in range(t, t + 1800, 60)]
        if not all(frame):
            continue
        active = [row for row in frame if row["volume"] > 0] or frame
        bars.append(dict(openTime=t*1000, closeTime=(t+1800)*1000, open=active[0]["open"],
                         high=max(r["high"] for r in active), low=min(r["low"] for r in active),
                         close=active[-1]["close"], volume=sum(r["volume"] for r in active)))
    keys = lambda item: item[1]["openTime"] - item[0]*1800000
    return [[v for _, v in items] for _, items in groupby(enumerate(bars), key=keys)]


def prepare_observer():
    SCRATCH.mkdir(exist_ok=True)
    template = (HERE.parent / "delta_pinets_worker.mjs").read_text(encoding="utf8")
    replacements = {
        "const sample = [];": "const sample = []; const lotEvents=[];",
        "for (const row of state.opentrades) {": """for (const row of [...state.closedtrades,...state.opentrades]) {
          if (!(row.size>0) || !Number.isFinite(row.entry_price) || !(row.entry_price>0)) throw Error("Invalid broker source long");
          lotEvents.push([row.entry_time/1000,"buy",row.entry_price]);
        }
        for (const row of state.opentrades) {""",
        "const gross = row.size *": 'lotEvents.push([row.exit_time/1000,"sell",row.exit_price]); const gross = row.size *',
        "return { sample, unresolved };": "return { sample, unresolved, lotEvents };",
    }
    for old, new in replacements.items():
        assert template.count(old) == 1
        template = template.replace(old, new)
    a = template.index("        results.push(summarize(item, period")
    b = template.index("      }", a)
    template = template[:a] + """        results.push({period,BTCUSD:btc.lotEvents,ETHUSD:eth.lotEvents});
""" + template[b:]
    worker = SCRATCH / "observer.mjs"
    worker.write_text(template, encoding="utf8")
    engine = DEFAULT / "node_modules/pinets/dist/pinets.min.es.js"
    assert sha256(engine.read_bytes()).hexdigest() == load(HERE / "openlot_census_entries.json.gz")["engine"]
    pinned = next(x for x in load(DEFAULT.parent / "openlot-census/Delta30-jobs.json") if x["id"] == 4785)
    ref, kind = catalogue()[4785, "BTCUSD", "Reference"]
    assert pinned["code"] == prepare_code(public_text(DEFAULT, ref), ref, kind)
    jobs = SCRATCH / "one-source.json"
    jobs.write_text(json.dumps([pinned]), encoding="utf8")
    return worker, engine, jobs


def replay(windows, deps):
    worker, engine, jobs = deps
    path = SCRATCH / "candles.json"
    path.write_text(json.dumps(windows, separators=(",", ":")), encoding="utf8")
    args = ["node","--permission","--allow-worker","--allow-fs-read="+str(SCRATCH),
            "--allow-fs-read="+str(DEFAULT/"node_modules"),str(worker),str(jobs),str(path),str(engine),"1"]
    run = subprocess.run(args, stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=True)
    ledger = json.loads(run.stdout)
    assert "results" in ledger, ledger.get("reason")
    return {r["period"]: {s: r[s] for s in ANCHORS} for r in ledger["results"]}


def classify(ledger, clock):
    by_coin = {}
    signs = set()
    for s in ANCHORS:
        values = {side: sorted({p for t, tag, p in ledger[s] if t == clock and tag == side}) for side in ("buy", "sell")}
        flags = set()
        for side, prices in values.items():
            if len(prices) >= 2 and Decimal(str(prices[-1])) >= Decimal("1.00267")*Decimal(str(prices[0])):
                flags.add(1 if side == "buy" else -1)
        signs.update(flags)
        by_coin[s] = values
    status = "no_cluster" if not signs else "conflicting_clusters" if len(signs) > 1 else "signal"
    sign = next(iter(signs)) if status == "signal" else 0
    return status,sign,by_coin


def diagnostic(events, maps, venue, meta):
    rows = []
    for e in events:
        t = e["t"]
        for s, sign in e["sides"].items():
            both = [maps[venue,"1m",s].get(k) for k in (t,t+600)]
            if not all(r and r["volume"] >= 3 and r["open"] > 0 for r in both):
                rows.append(dict(t=t,s=s,status="missing")); continue
            entry, exit_ = [r["open"] for r in both]
            units = 3*float(meta[venue][s]["contract_value"])
            gross = sign*units*(exit_-entry)
            cost = .00089*units*(entry+exit_)
            rows.append(dict(t=t,s=s,status="priced",entry=entry,exit=exit_,sign=sign,gross=gross,
                             cost=cost,net=gross-cost,reverse=-gross-cost,stress=gross-1.5*cost))
    return rows


def run():
    deps = prepare_observer()
    receipts = {}
    windows = {}
    for name in STARTS:
        a = utc_date(name)
        windows[name] = {}
        for s in ANCHORS:
            mi = {}
            for d in range(a, a+15*86400, 86400):
                mi.update(public_minutes(d,"trade",s,"production",receipts))
            windows[name][s] = group_sources(mi,a,a+15*86400)
    ledgers = replay(windows,deps)
    metadata = load(HERE / "openlot_802_market.json.gz")["products"]
    out = {}
    for name in STARTS:
        a = utc_date(name); b = a+15*86400
        bars = {s: {r["openTime"]//1000 for group in windows[name][s] for r in group} for s in ANCHORS}
        counts = Counter(); events = []; candidates = []
        for start in range(a+7*86400,b,1800):
            t = start+1860
            if t+600 >= b:
                continue
            if any(start not in bars[s] for s in ANCHORS):
                counts["missing_source_bar"] += 1; continue
            status,sign,values = classify(ledgers[name],start)
            if status != "signal":
                counts[status] += 1; continue
            candidates.append((start,sign,values))
        for start,sign,values in candidates:
            partial = {s:[[r for r in g if r["openTime"] <= start*1000] for g in windows[name][s]
                          if g[0]["openTime"] <= start*1000] for s in ANCHORS}
            prefix = replay({name:partial},deps)
            if classify(prefix[name],start) != ("signal",sign,values):
                counts["failed_prefix"] += 1; continue
            events.append(dict(t=start+1860,sides={s:sign for s in COINS},levels=values))
            counts["signal"] += 1
        maps = defaultdict(dict); pricing = {}
        days = sorted({e["t"]//86400*86400 for e in events})
        for v in VENUES:
            for s in COINS:
                for kind,sym in (("trade",s),("mark","MARK:"+s)):
                    target = maps[v,"1m",sym]
                    for day in days:target.update(public_minutes(day,kind,s,v,receipts))
                    relevant = {u for e in events for u in range(e["t"]-60,e["t"]+601,60)}
                    pricing[v+"_"+sym] = {str(t):[target[t][k] for k in ("open","high","low","close","volume")] for t in sorted(relevant) if t in target}
        models = {v:{mode:evaluate(events,metadata[v],maps,v,mode) for mode in MODES} for v in VENUES}
        out[name] = dict(counts=dict(counts),events=events,models=models,prices=pricing,
                         endpoints={v:diagnostic(events,maps,v,metadata) for v in VENUES},
                         segments={s:[len(g) for g in windows[name][s]] for s in ANCHORS})
        print(name,counts,flush=True)
    seal(HERE / "grid_release_results.json.gz", dict(protocol=sha256((HERE/"grid_release_protocol.md").read_bytes().replace(b"\r\n",b"\n")).hexdigest(),
         ledgers=ledgers,receipts=receipts,results=out,orders=0,raw_source_sha256=sha256((DEFAULT/"4785.md").read_bytes()).hexdigest()))


if __name__ == "__main__":
    run()
