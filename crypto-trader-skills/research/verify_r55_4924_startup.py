"""Reproduce the frozen FMZ balance strategy's startup and live-shaped fixture failures."""

import ast
import json
import re
import sys
from hashlib import sha256
from math import trunc
from pathlib import Path
from types import SimpleNamespace
from urllib.parse import unquote
from urllib.request import Request, urlopen
from zipfile import ZipFile

PUBLISHER = "https://www.fmz.com/strategy/322357"


def sha(data):
    return sha256(data).hexdigest()


def exact_document(catalogue, archive):
    (row,) = (
        r for r in json.loads(catalogue.read_bytes())["disposition"] if r["id"] == 4924
    )
    with ZipFile(archive) as source:
        raw = source.read("strategies-" + unquote(row["source"].split("/blob/", 1)[1]))
    assert sha(raw) == row["pinned_document_sha256"]
    text = raw.decode()
    (code,) = re.findall(
        r"(?ms)^> Source \(python\)\s*^\x60{3} python[^\n]*\n(.*?)^\x60{3}", text
    )
    assert PUBLISHER in text
    assert "|symbols|BTC,ETH,BCH,LTC|" in text
    return row, raw, code


def source_static(code):
    module = ast.parse(code)
    (main,) = (
        n for n in module.body if isinstance(n, ast.FunctionDef) and n.name == "main"
    )
    calls = {
        n.func.id
        for n in ast.walk(main)
        if isinstance(n, ast.Call) and isinstance(n.func, ast.Name)
    }
    assert "UpdateAccount" in calls and "Process" in calls and "init" not in calls
    (funding,) = (
        n
        for n in ast.walk(module)
        if isinstance(n, ast.Assign)
        and isinstance(n.value, ast.Subscript)
        and isinstance(n.value.value, ast.Name)
        and n.value.value.id == "account"
    )
    assert (
        isinstance(funding.value.slice, ast.Constant)
        and funding.value.slice.value == "Balance"
    )
    (initial,) = (
        n
        for n in module.body
        if isinstance(n, ast.Assign)
        and isinstance(n.targets[0], ast.Name)
        and n.targets[0].id == "account"
    )
    assert initial.value.value == 0
    return {
        "top_level_integer_account_line": initial.lineno,
        "incorrect_balance_subscript_line": funding.lineno,
        "main_line": main.lineno,
        "main_calls": sorted(calls),
    }


def probe(code, case, virtual, seeded):
    events = []
    calls = []

    def record(name, result):
        calls.append(name)
        return result

    def blocked(*args, **kwargs):
        raise AssertionError("Offline fixture cannot send requests or orders")

    assets = [
        {"asset": symbol, "free": free, "locked": "0"}
        for symbol, free in (
            ("USDT", "5000"),
            ("BTC", "0"),
            ("ETH", "1"),
            ("BCH", "1"),
            ("LTC", "1"),
        )
    ]
    ticker = [
        {
            "symbol": symbol + "USDT",
            "bidPrice": str(price - 1),
            "askPrice": str(price + 1),
        }
        for symbol, price in (("BTC", 10000), ("ETH", 400), ("BCH", 150), ("LTC", 50))
    ]
    exchange = SimpleNamespace(
        GetName=lambda: record("exchange.GetName", "Binance"),
        GetAccount=lambda: record(
            "exchange.GetAccount", {"Balance": 5000, "Info": {"balances": assets}}
        ),
        Go=blocked,
        Log=blocked,
    )

    def get(url):
        assert url == "https://api.binance.com/api/v3/ticker/bookTicker"
        return SimpleNamespace(json=lambda: record("fixture bookTicker", ticker))

    clock = SimpleNamespace(
        strptime=lambda value, pattern: (value, pattern),
        mktime=lambda value: 1_633_870_800,
    )
    local_imports = {
        "time": clock,
        "math": __import__("math"),
        "requests": SimpleNamespace(get=get),
    }

    def imports(name, *args, **kwargs):
        assert name in local_imports
        return local_imports[name]

    builtins = {
        "__import__": imports,
        "list": list,
        "float": float,
        "int": int,
        "len": len,
        "range": range,
        "str": str,
        "exit": lambda: (_ for _ in ()).throw(SystemExit()),
    }
    store = {"Funding": 5000} if seeded else {}

    def storage(key, *v):
        if v:
            store[key] = v[0]
        return store.get(key)

    g = {
        "__builtins__": builtins,
        "exchange": exchange,
        "symbols": "BTC,ETH,BCH,LTC",
        "Interval": 2,
        "LogInterval": 600,
        "IsVirtual": lambda: virtual,
        "_G": storage,
        "_D": lambda: "2021-10-10 13:00:00",
        "Log": lambda *v: events.append(list(v)),
        "_N": lambda x, n=4: trunc(float(x) * 10**n) / 10**n,
        "Sleep": blocked,
        "SetErrorFilter": lambda _: None,
    }
    try:
        exec(compile(code, "fmz-4924-pinned-source.py", "exec"), g)  # noqa: S102 - Pinned source in an offline fixture with restricted imports.
        g["main"]()
    except (SystemExit, TypeError, KeyError) as exc:
        return {
            "case": case,
            "error": type(exc).__name__,
            "message": str(exc),
            "logs": events,
            "adapter_reads": calls,
        }
    raise AssertionError("Expected archived startup to terminate")


def main(root, catalogue, archive, output):
    row, raw, code = exact_document(catalogue, archive)
    saved = root / "publisher-4924.html"
    if not saved.exists():
        with urlopen(
            Request(PUBLISHER, headers={"User-Agent": "Mozilla/5.0"}), timeout=16
        ) as response:
            original = response.read(2_000_001)
            assert response.status == 200 and 0 < len(original) < 2_000_000
        saved.write_bytes(original)
    page = saved.read_bytes()
    assert all(
        v.encode() in page
        for v in ["不能进行回测", "account = 0", "account[", "BTC,ETH,BCH,LTC"]
    )
    metadata = source_static(code)
    cases = [
        probe(code, "Original FMZ virtual mode", True, False),
        probe(code, "Fresh live-shaped offline fixture", False, False),
        probe(code, "Live-shaped offline fixture with stored Funding", False, True),
    ]
    assert [x["error"] for x in cases] == [
        "SystemExit",
        "TypeError",
        "KeyError",
    ] and not cases[0]["adapter_reads"]
    assert cases[0]["logs"] == [["不能进行回测"]]
    assert cases[1]["message"] == "'int' object is not subscriptable" and cases[1][
        "adapter_reads"
    ] == ["exchange.GetName", "exchange.GetAccount"]
    assert (
        cases[2]["message"] == "'BTC'"
        and cases[2]["adapter_reads"][-1] == "fixture bookTicker"
    )
    report = {
        "schema": "Exact archived FMZ source startup failures",
        "coverage": [
            [
                4924,
                "Excluded · archived source declines offline runs and has startup errors",
                "Exact archived source exits immediately in FMZ virtual mode. An offline live-shaped probe fails on fresh Funding because it subscripts account=0. Stored Funding avoids that error but order preparation fails because main never initializes tradeInfo. No historical result is supported by the unchanged archived source.",
            ]
        ],
        "results": [],
        "source": {
            "archive_url": row["source"],
            "document_sha256": sha(raw),
            "executable_sha256": sha(code.encode()),
            "official_page": PUBLISHER,
            "publisher_page_sha256": sha(page),
            "public_default_symbols": ["BTC", "ETH", "BCH", "LTC"],
        },
        "audit": {
            "source_evidence": metadata,
            "unchanged_program_probes": cases,
            "scope": "Adapter fixtures contain values solely to reach startup paths. No exchange orders, credentials, external adapter requests or portfolio performance measurements.",
        },
        "verifier_sha256": sha(Path(__file__).read_bytes()),
    }
    output.write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
        newline="\n",
    )
    print(sha(output.read_bytes()), [(x["error"], x["message"]) for x in cases])


if __name__ == "__main__":
    main(*map(Path, sys.argv[1:]))
