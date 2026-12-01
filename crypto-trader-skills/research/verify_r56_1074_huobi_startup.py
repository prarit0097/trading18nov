"""Independently reproduce the pinned Huobi preset's pre-order startup error."""

import ast
import hashlib
import json
import math
import sys
import time
from itertools import pairwise
from pathlib import Path
from types import SimpleNamespace

SOURCE_SHA = "8caf41985183415a917199dafc9059c1468970148cfb66311edfefa456c026fb"
BTC_DATA_SHA = "73f0f175e1856099fe21bca147b5c77231ffbe4f07d56dfb01aa6aecf574eedf"
ERROR = "name 'allCoinData' is not defined"


def digest(value):
    return hashlib.sha256(value).hexdigest()


def run(document, feed):
    source = document.decode("utf-8-sig")
    fence = "``` python\n"
    script = source.split(fence, 1)[1].split("\n```", 1)[0]
    line_offset = source[: source.index(fence)].count("\n") + 1
    parsed = ast.parse(script)
    assert not any(
        isinstance(n, ast.Name) and n.id == "talib" for n in ast.walk(parsed)
    )
    preset = next(
        line for line in script.splitlines() if line.startswith("exchanges: ")
    )
    exchanges = json.loads(preset.split(": ", 1)[1])
    assert [entry["currency"] for entry in exchanges] == [
        "BTC_USD",
        "ETH_USD",
        "EOS_USD",
    ]
    assert {entry["eid"] for entry in exchanges} == {"Futures_HuobiDM"}
    candles = json.loads(feed)["data"]
    assert digest(json.dumps(candles, separators=(",", ":")).encode()) == BTC_DATA_SHA
    assert len(candles) == 577
    assert all(y[0] - x[0] == 900000 for x, y in pairwise(candles))
    startup = 1616130000000
    window = [row for row in candles if startup - 200 * 900000 <= row[0] <= startup]
    assert len(window) == 201

    class Record(dict):
        def __getattr__(self, key):
            return self[key]

    records = []
    for timestamp, opened, high, low, closed, _volume in window:
        if timestamp == startup:
            high = low = closed = opened
        records.append(
            Record(Time=timestamp, High=high / 10, Low=low / 10, Close=closed / 10)
        )

    def blocked(*args):
        raise AssertionError(("Unexpected market or network call", args))

    class Exchange:
        def __init__(self, config):
            self.config = config

        def GetName(self):
            return self.config["eid"]

        def GetCurrency(self):
            return self.config["currency"]

        def GetAccount(self):
            calls.append([self.GetCurrency(), "GetAccount"])
            return SimpleNamespace(
                Balance=10000, FrozenBalance=0, Stocks=3, FrozenStocks=0
            )

        def GetRecords(self, period):
            assert period == 900 and self.GetCurrency() == "BTC_USD"
            calls.append([self.GetCurrency(), "GetRecords", period])
            return records

        def GetPosition(self):
            calls.append([self.GetCurrency(), "GetPosition"])
            return []

        Buy = Sell = IO = SetPrecision = SetMarginLevel = SetContractType = (
            staticmethod(blocked)
        )

    def permitted_import(name, *_args, **_kwargs):
        return modules[name]

    modules = {
        "json": json,
        "time": time,
        "math": math,
        "talib": SimpleNamespace(),
        "urllib.request": SimpleNamespace(request=SimpleNamespace(urlopen=blocked)),
    }
    calls, logs, storage = [], [], {}

    def persist(key, *values):
        if values:
            storage[key] = values[0]
        return storage.get(key)

    scope = {
        "__builtins__": {
            "__import__": permitted_import,
            "format": format,
            "len": len,
            "range": range,
            "str": str,
        },
        "exchanges": [Exchange(entry) for entry in exchanges],
        "_G": persist,
        "_C": lambda function, *args: function(*args),
        "_N": round,
        "Chart": lambda config: SimpleNamespace(
            reset=lambda: None, add=lambda *args: None
        ),
        "true": True,
        "GetCommand": lambda: None,
        "SetErrorFilter": lambda pattern: None,
        "period": 15,
        "WRperiod": 14,
        "baseAmount": 10,
        "autoMoveStocks": False,
        "Log": logs.append,
        "Sleep": lambda delay: None,
    }
    exec(compile(parsed, "archived_1074.py", "exec"), scope)  # noqa: S102 — pinned source and blocked host calls
    try:
        scope["main"]()
    except NameError as error:
        assert str(error) == ERROR
        assert error.__traceback__.tb_next.tb_lineno + line_offset == 392
    else:
        raise AssertionError("The archived source unexpectedly passed startup")
    assert "allCoinData" not in scope
    assert "暂不支持该交易所" in logs
    assert calls == [
        ["BTC_USD", "GetAccount"],
        ["BTC_USD", "GetRecords", 900],
        ["BTC_USD", "GetPosition"],
    ]
    return {"error": ERROR, "markdown_line": 392, "calls": calls, "logs": logs}


if __name__ == "__main__":
    document, feed = (Path(file).read_bytes() for file in sys.argv[1:])
    assert digest(document) == SOURCE_SHA
    evidence = run(document, feed)
    assert evidence == run(document, feed)
    print(json.dumps(evidence))
