"""Replay benchmarked FMZ #436501 on Binance perpetual archives."""
import csv
from datetime import datetime, UTC, timedelta
from decimal import Decimal as D
import hashlib
import json
import os
from pathlib import Path
import re
import sys
from zipfile import ZipFile

ROOT = Path(__file__).parent
COHORT = Path(os.environ.get("FMZ2828_HOURLY_ARCHIVES", "E:/coding/code/.pine-research/round11-pine-refs/public"))
RUNTIME = Path(os.environ.get("FMZ2828_PINE_RUNTIME", "E:/coding/code/.pine-research/round12/magnifier-next/sandbox/priced-runtime"))
sys.dont_write_bytecode = True
sys.path.insert(0, str(RUNTIME))
import pine_compat

HOUR = 3600000
DAY = 24 * HOUR
START = int(datetime(2022, 12, 24, tzinfo=UTC).timestamp() * 1000)
STOP = int(datetime(2023, 12, 6, 5, 20, tzinfo=UTC).timestamp() * 1000)
PINNED_MD = "9d705dcf6d9af84ed7afbc25e18c5d833aa5b0535f2bec43b54fdb01735581b8"
RUNTIME_HASH = "6c4ad673c8a78e3d31d40ae66908d86423c209fc92d52930c0c6f55853fafcda"
FIELDS = ("time", "open", "high", "low", "close", "volume")
PRE = 45

def sha(b):
    return hashlib.sha256(b).hexdigest()

def checksum(path):
    return sha(path.read_bytes())

def dt(t):
    return datetime.fromtimestamp(t/1000, UTC).isoformat()

def source():
    md = ROOT / "fmz-2828-publisher.md"
    assert checksum(md) == PINNED_MD
    original = re.search(r"(?ms)^\x60{3} pinescript\n(.+?)^\x60{3}", md.read_text("utf8"))[1].strip()
    assert original == (ROOT / "fmz-page.pine").read_text("utf8").strip()
    code = re.sub(r"(?ms)^/\*backtest\n.*?^\*/\n\n", "", original)
    assert code.count("strategy.initial_capital = 50000") == 1
    assert code.count("initial_capital=1000,") == 1
    c = code.replace("strategy.initial_capital = 50000\n", "").replace("initial_capital=1000,", "initial_capital=50000,")
    c, n = re.subn(r"(?m)^plotchar\((?:rsi|roc_ma),.*\n?", "", c)
    assert n == 2
    c += '\nplot(cashOrder,"Diag Cash")\nplot(capital_ref,"Diag Ref")\nplot(rsi,"Diag RSI")\nplot(roc_ma,"Diag ROC")\nplot(atr,"Diag ATR")\nplot(stopLoss,"Diag SL")\nplot(trailingStopActivation,"Diag Trail Trigger")\nplot(trailingStopOffset,"Diag Trail Offset")\n'
    return c

def data(market):
    chunks = []
    manifest = []
    periods = ("2022-11", "2022-12", *(f"2023-{i:02}" for i in range(1, 13)))
    for month in periods:
        q = COHORT / f"{market}-1h-{month}.zip"
        witness = q.with_suffix(".zip.CHECKSUM").read_text().split()
        assert witness[0] == checksum(q) and witness[-1].endswith(q.name)
        with ZipFile(q) as ar:
            name, = ar.namelist()
            raw = csv.reader(ar.read(name).decode().splitlines())
            for r in raw:
                if r[0].isdigit():
                    chunks.append([int(r[0]), *(D(x) for x in r[1:6])])
        manifest.append({"filename": q.name, "sha256": witness[0], "url": f"https://data.binance.vision/data/futures/um/monthly/klines/{market}/1h/{q.name}"})
    return chunks, manifest

def fielded(items):
    return dict(zip(FIELDS, [items[0], *map(float, items[1:])], strict=True))

def market_inputs(chunks, warmup):
    first = START - warmup * DAY
    closed_daily_stop = STOP // DAY * DAY
    buckets = [x for x in chunks if first <= x[0] < closed_daily_stop]
    assert len(buckets) % 24 == 0
    assert [x[0] for x in buckets] == list(range(first, closed_daily_stop, HOUR))
    chart = []
    groups = []
    for start in range(0, len(buckets), 24):
        pack = buckets[start:start+24]
        chart.append(fielded([pack[0][0], pack[0][1], max(r[2] for r in pack), min(r[3] for r in pack), pack[-1][4], sum(r[5] for r in pack)]))
        groups.append({"chartBarIndex":start//24, "bars": [fielded(r) for r in pack]})
    return chart, groups

def run_case(code, market, case, chart, groups):
    bps, slippage, warmup, magnify = case
    compiled = code.replace("commission_value=0.18, slippage=3)", f"commission_value={bps}, slippage={slippage}" + (", use_bar_magnifier=true)" if magnify else ")"))
    assert compiled != code or (bps, slippage, magnify) == ("0.18", 3, False)
    if warmup:
        compiled = compiled.replace("inRange := true", f"inRange := time >= {START}")
    opts = {
        "chart_symbol": "BINANCE:"+market,
        "chart_timeframe": "1D",
        "request_bars": {"$chart": {"priceScale": 10 if market=="BTCUSDT" else 100, "minMove": 1, "currency": "USDT", "pointValue": 1, "quantityStep": "0.001", "minContract": "0.001"}},
    }
    if magnify:
        opts["magnifier_bars"] = {"schemaVersion": 1, "chartBars": groups}
    rs = pine_compat.run_script(compiled, chart, **opts)
    report = rs["strategy"]
    assert not rs["diagnostics"], rs["diagnostics"]
    assert not report["diagnostics"], report["diagnostics"]
    plots = {p["title"]: p["values"] for p in rs["plots"] if p["title"].startswith("Diag")}
    realized = sum(o["profit"] for o in report["trades"])
    print(market, case, len(report["orders"]), len(report["trades"]), "realized", round(realized, 4), "endpos",report["position"][-1]["size"],flush=True)
    for t in report["trades"]:
        print(" ", dt(t["entryTime"]), dt(t["exitTime"]), t["qty"],t["entryPrice"],t["exitPrice"], round(t["profit"],2),flush=True)
    return {"market": market, "case": case, "source_hash": sha(compiled.encode()), "chart_bars": len(chart), "hour_bars": 24*len(groups), "result": report, "plots":plots}

if __name__ == "__main__":
    assert checksum(RUNTIME / "pine_compat/pine_compat.pyd") == RUNTIME_HASH
    script = source()
    model = {}
    for market in ("BTCUSDT","ETHUSDT"):
        chunks, manifest = data(market)
        runs = []
        for warmup in (0, PRE):
            chart, groups = market_inputs(chunks, warmup)
            for bps, slip, magni in (("0.18",3,False),("0.18",3,True),("0.01",0,True)):
                runs.append(run_case(script, market, (bps,slip,warmup,magni), chart, groups))
        model[market] = {"sources":manifest,"runs":runs}
        (ROOT / "fmz-2828-operator-model.json").write_text(json.dumps(model,separators=(",",":"))+"\n",encoding="utf8")
