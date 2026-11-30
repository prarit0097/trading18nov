import calendar
import gzip
import hashlib
import importlib.util
import json
import re
import sys
import time
import traceback
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import parse_qs, urlparse

ROOT = Path(__file__).resolve().parent
ENGINE = "504c312b9b4b410e84c9812298964becc7ae669f253fa0790480330661b212c0"
INPUT = "1acad0cd3837541c2cd45ff24353816e42f09daf6727b00544a787316e7b52e7"
TZ = timezone(timedelta(hours=8))


class Finished(BaseException):
    pass


class ShanghaiClock(datetime):
    @classmethod
    def fromtimestamp(cls, stamp, tz=None):
        if tz is not None:
            return datetime.fromtimestamp(stamp, tz=tz)
        return datetime.fromtimestamp(stamp, tz=TZ).replace(tzinfo=None)


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def compatibility(source):
    try:
        compile(source, "archive-original.py", "exec")
    except SyntaxError as e:
        assert e.lineno == 248
    else:
        raise AssertionError("Unexpected nonlegacy source")
    code, n = re.subn(r"except Exception,\s*ex:", r"except Exception as ex:", source)
    assert n == 3 and code.count("print ex") == 1
    pattern = "for so in self.workingStopOrderDict.values():"
    assert code.count(pattern) == 1
    return code.replace("print ex", "print(ex)").replace(
        pattern, "for so in list(self.workingStopOrderDict.values()):"
    )


def main(label):
    assert sha((ROOT / "depends/backtest_py_windows_64bit.so").read_bytes()) == ENGINE
    raw = (ROOT / "r51-4438-quarter-input.json.gz").read_bytes()
    assert sha(raw) == INPUT
    d = json.loads(gzip.decompress(raw))
    begin = d["begin"]
    end = d["end"]
    assert sha(d["source"].encode()) == d["raw_source_sha256"]
    code = compatibility(d["source"])
    sys.path.insert(0, str(ROOT / "research-libs"))
    import numpy as np
    import talib

    spec = importlib.util.spec_from_file_location(
        "fmz", ROOT / "official_fmz_python.py"
    )
    sdk = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(sdk)
    requests = []

    def fetch(url, body=None):
        u = urlparse(url)
        q = parse_qs(u.query)
        assert u.hostname == "q.fmz.com" and u.path == "/data/history" and body is None
        assert (
            q["symbol"] == ["BTC_USD.quarter"]
            and q["period"] == ["60000"]
            and q["eid"][0] in ("Futures_OKX", "Futures_OKCoin")
        ), q
        a, b = [int(q[k][0]) * 1000 for k in ("from", "to")]
        rows = [r for r in d["data"] if a <= r[0] <= b]
        assert rows
        requests.append([a, b, len(rows)])
        return json.dumps(
            {"schema": d["schema"], "detail": d["detail"], "data": rows},
            separators=(",", ":"),
        ).encode()

    sdk.httpGet = fetch
    cfg = """backtest
start: 2026-09-02 16:00:00
end: 2026-09-23 16:02:00
period: 1h
basePeriod: 1m
exchanges: [{"eid":"Futures_OKCoin","currency":"BTC_USD","balance":0,"stocks":0.1,"fee":[0.02,0.05]}]
"""
    g = {}
    old = time.mktime
    try:
        time.mktime = calendar.timegm
        ctx = sdk.VCtx(cfg, gApis=g)
    finally:
        time.mktime = old
    ex = g["exchange"]
    clock = lambda: g["UnixNano"]() // 1_000_000
    direction = None
    last = None
    order_attempts = []
    binding = []
    events = []
    errors = []
    instances = []
    trace = {"polls": 0, "ticks": 0}

    def set_side(value):
        nonlocal direction
        direction = value
        return set_direction(value)

    def ticker():
        nonlocal last
        last = real_ticker()
        trace["ticks"] += 1
        return last

    def read_currency():
        name = real_currency()
        assert name == "BTC_USD", name
        return "BTC"

    def contract(alias):
        bound = real_contract(alias)
        assert (
            bound["InstrumentID"] == "BTC-USD-260925"
            and bound["VolumeMultiple"] == 100
            and round(bound["LotTick"], 4) == 0.1
        ), bound
        binding.append(bound)
        return bound

    def order(method):
        def wrapped(p, q, *meta):
            stamp = clock()
            oid = method(p, q, *meta)
            order_attempts.append([stamp, direction, p, q, oid, last])
            return oid

        return wrapped

    def until(ms):
        assert ms == 1000
        trace["polls"] += 1
        if clock() + ms >= end:
            raise Finished()
        sleep(ms)

    def log(*a):
        if any("error in onCall" in str(b) or "trade Type error" in str(b) for b in a):
            errors.append([clock(), *[str(b) for b in a]])
            if len(errors) > 16:
                raise AssertionError("Repeated source onCall error")
        return real_log(*a)

    set_direction = ex.SetDirection
    real_ticker = ex.GetTicker
    real_currency = ex.GetCurrency
    real_contract = ex.SetContractType
    sleep = g["Sleep"]
    real_log = g["Log"]
    ex.SetDirection = set_side
    ex.GetTicker = ticker
    ex.GetCurrency = read_currency
    ex.SetContractType = contract
    ex.Buy = order(ex.Buy)
    ex.Sell = order(ex.Sell)
    g["Sleep"] = until
    g["Log"] = log
    g.update(ContractTypeIdx=2, MarginLevelIdx=0, LoopInterval=1, minute_use=12)
    # The pinned archived source runs in the offline AppContainer.
    exec(compile(code, "r51-4438-compatible.py", "exec"), g)  # noqa: S102
    g["datetime"] = ShanghaiClock
    cls = g["BollingerBreakerStrategy"]
    init = cls.__init__
    onbar = cls.onFiveBar

    def register(obj, *args):
        init(obj, *args)
        instances.append(obj)

    def observe(obj, bar):
        onbar(obj, bar)
        events.append(
            [
                clock(),
                bar.datetime.isoformat(),
                bar.open,
                bar.high,
                bar.low,
                bar.close,
                obj.bufferCount,
                obj.pos,
                obj.entryUp,
                obj.stopOrderCount,
            ]
        )

    cls.__init__ = register
    cls.onFiveBar = observe
    try:
        try:
            g["main"]()
        except Finished:
            pass
        else:
            raise AssertionError("Unexpected early return")
        stop = clock()
        assert begin < stop <= end and len(instances) == 1
        holdings = ex.GetPosition()
        final = ex.GetAccount()
        open_orders = ex.GetOrders()
        all_orders = [ex.GetOrder(a[4]) for a in order_attempts if a[4]]
        record = {
            "raw_input_sha256": INPUT,
            "compatible_sha": sha(code.encode()),
            "scope_cutoff": stop,
            "begin_ms": begin,
            "target_end_ms": end,
            "native_engine": ENGINE,
            "libraries": {"numpy": np.__version__, "talib": talib.__version__},
            "binding": binding,
            "requests": requests,
            "bars": events,
            "attempts": order_attempts,
            "orders": all_orders,
            "positions": holdings,
            "account": final,
            "resting": open_orders,
            "source_errors": errors,
            "counters": trace,
        }
        (ROOT / f"r51-4438-quarter-{label}.json").write_text(
            json.dumps(record, separators=(",", ":"), allow_nan=False), encoding="utf-8"
        )
    finally:
        ctx.Join()


if __name__ == "__main__":
    try:
        main(sys.argv[1])
    except BaseException:
        (ROOT / f"r51-4438-quarter-{sys.argv[1]}-error.txt").write_text(
            traceback.format_exc(), encoding="utf-8"
        )
        raise
