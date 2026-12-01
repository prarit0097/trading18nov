"""Verify the exact public FMZ source limits for cases 4862, 5141 and 5767."""

import argparse
import builtins
import io
import json
import re
import sqlite3
from hashlib import sha256
from pathlib import Path
from types import SimpleNamespace

PUBLISHER = {4862: 146238, 5141: 178194, 5767: 207009}
DOC_SHA = {
    4862: "5e4f77d1f4286923489df08d2a693963e00f818f4ea2dffe35ae26c347f8ed83",
    5141: "7ad9ece11b07d423ba777d502ed1f5a029e4282a498784b33fe3b67b2ac7911b",
    5767: "d11c115ad0f3f73b210c2882bdd87c694d5f98456b924753a68ec1bd2903f8a1",
}


def digest(payload):
    return sha256(payload).hexdigest()


def extract(blob):
    return re.search(r"\x60{3} python\r?\n(.*?)\n\x60{3}", blob.decode(), re.DOTALL)[1]


def normalized(s):
    return "\n".join(x.rstrip() for x in s.splitlines()).strip()


def sources(directory, case):
    page_raw = (directory / f"fmz-{PUBLISHER[case]}.html").read_bytes()
    raw = (directory / f"{case}.md").read_bytes()
    assert digest(raw) == DOC_SHA[case]
    source = extract(raw)
    code = normalized(source)
    marker = "window.__reactRouterContext.streamController.enqueue("
    text, _ = json.JSONDecoder().raw_decode(page_raw.decode().split(marker, 1)[1])
    payload = json.loads(text)
    assert code == normalized(payload[payload.index("source") + 1])
    history = {}
    for path in sorted(directory.glob(f"github-{case}-*.md")):
        rev = path.stem.split("-")[-1]
        archived = path.read_bytes()
        assert code == normalized(extract(archived))
        history[rev] = digest(archived)
    assert len(history) == (3 if case == 5767 else 2)
    return source, {
        "publisher": f"https://www.fmz.com/strategy/{PUBLISHER[case]}",
        "publisher_html_sha256": digest(page_raw),
        "pinned_document_sha256": DOC_SHA[case],
        "normalized_source_sha256": digest(code.encode()),
        "independent_repository_versions": history,
    }


def syntax_error(source):
    try:
        compile(source, "pinned-original", "exec")
    except SyntaxError as error:
        return {
            "name": type(error).__name__,
            "message": error.msg,
            "line": error.lineno,
        }
    return None


def check_absent(source):
    blocks = re.findall(
        r"^def (\w+)\([^\n)]*\):\s*(?=^def |^if )", source, re.MULTILINE
    )
    assert len(blocks) == 16 and {
        "Buy",
        "Sell",
        "GetPrecision",
        "ordersend_shortperoid",
        "cancel",
    } <= set(blocks)
    assert syntax_error(source)["name"] == "IndentationError"
    return {
        "plain_compile": syntax_error(source),
        "space_only_compile": syntax_error(source.expandtabs(4)),
        "bodyless_definitions": blocks,
        "independent_histories_agree": True,
    }


def check_balance(source, duplicates):
    assert syntax_error(source)["name"] == "TabError"
    normalized_code = source.expandtabs(4)
    assert syntax_error(normalized_code) is None
    assert normalized_code.split() == source.split()
    db = sqlite3.connect(":memory:")
    db.executescript(
        "create table balance(id integer primary key, coin, balance, time); "
        "create table hedge(coin, hedge_amount, status, time);"
    )
    history = [("ETH", 5), ("BTC", 1)]
    if duplicates:
        history.append(("BTC", 1))
    db.executemany("insert into balance(coin,balance,time) values(?,?,'old')", history)
    calls, notices = [], []
    rows = [
        {"coin": {"unit": "BTC"}, "balance": 1, "frozenBalance": 0.25},
        {"coin": {"unit": "ETH"}, "balance": 4.5, "frozenBalance": 0},
    ]

    def handler(name):
        def log(asset, quantity):
            calls.append([name, asset, quantity])

        return log

    def post(*_args, **_kwargs):
        notices.append("offline_notification_sink")
        return SimpleNamespace(json=dict)

    def connect(path):
        assert path == "/root/bot/hedge.db"
        return SimpleNamespace(cursor=db.cursor, commit=db.commit, close=lambda: None)

    modules = {
        "api": SimpleNamespace(
            GetBalance=lambda: rows, requests=SimpleNamespace(post=post), json=json
        ),
        "Huobiapi": SimpleNamespace(Buy=handler("Buy"), Sell=handler("Sell")),
        "time": SimpleNamespace(
            strftime=lambda *_: "offline", localtime=lambda *_: 0, time=lambda: 0
        ),
        "sqlite3": SimpleNamespace(connect=connect),
    }
    env = {
        "__builtins__": dict(
            vars(builtins),
            __import__=lambda name, *_a, **_kw: modules[name],
            print=lambda *_: None,
        ),
        "__name__": "offline",
    }
    exec(compile(normalized_code, "pinned-whitespace-only", "exec"), env)  # noqa: S102 - pinned source with offline providers
    env["check"]()
    recorded = [
        list(x)
        for x in db.execute(
            "select coin,hedge_amount,status,time from hedge"
        ).fetchall()
    ]
    db.close()
    assert calls == (
        [["Sell", "BTC", 0.25]]
        if duplicates
        else [["Sell", "BTC", 0.25], ["Buy", "ETH", -0.5]]
    )
    assert [r[2] for r in recorded] == [0] * len(calls)
    assert len(notices) == 2 * len(calls)
    return {
        "ordering": history,
        "local_adapter_invocations": calls,
        "local_sqlite_rows": recorded,
    }


class Stop(Exception):
    """Controlled one-step fixture reached the source sleep."""


def check_kumex(src, position, spread):
    assert syntax_error(src) is None
    orders = []
    credential_fixture = {
        "api_key": "",
        "api_secret": "",
        "api_passphrase": "",
        "is_sandbox": True,
        "symbol_a": "fixture_perpetual",
        "symbol_b": "fixture_quarter",
        "spread_mean": 35,
        "leverage": 1,
        "size": 2,
        "num_param": 10,
    }

    def open_local(filename, op):
        assert filename == "config.json" and op == "r"
        return io.StringIO(json.dumps(credential_fixture))

    def order(symbol, side, leverage, size, price):
        orders.append([symbol, side, leverage, size, price])
        return {"orderId": str(len(orders))}

    def sleep(seconds):
        assert seconds == 60
        raise Stop

    market = SimpleNamespace(
        get_ticker=lambda sym: {
            "price": 1000 + spread if sym == "fixture_perpetual" else 1000
        }
    )
    trade = SimpleNamespace(
        create_limit_order=order,
        get_position_details=lambda sym: {
            "currentQty": position[0 if sym == "fixture_perpetual" else 1],
            "realLeverage": 1,
        },
    )
    modules = {
        "json": json,
        "time": SimpleNamespace(sleep=sleep),
        "kumex.client": SimpleNamespace(
            Market=lambda *_a, **_kw: market, Trade=lambda *_a, **_kw: trade
        ),
    }
    env = {
        "__builtins__": dict(
            vars(builtins),
            __import__=lambda name, *_a, **_kw: modules[name],
            print=lambda *_: None,
            open=open_local,
        ),
        "__name__": "__main__",
    }
    try:
        exec(compile(src, "pinned-kumex-offline", "exec"), env)  # noqa: S102 - pinned source with offline providers
    except Stop:
        return {"positions": position, "spread": spread, "requests": orders}
    raise AssertionError("Source unexpectedly returned")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("source_directory", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    bound = {case: sources(args.source_directory, case) for case in PUBLISHER}
    stub, hedge, ku = (bound[k][0] for k in PUBLISHER)
    outcomes = {
        "4862": check_absent(stub),
        "5141": {
            "original_problem": syntax_error(hedge),
            "tabs_only_patch": True,
            "inputs_are_synthetic": True,
            "unique_asset_history": check_balance(hedge, False),
            "duplicate_latest_asset": check_balance(hedge, True),
        },
        "5767": {
            "inputs_are_synthetic": True,
            "fixture_only_venue": True,
            "long_entry": check_kumex(ku, [0, 0], 20),
            "short_entry": check_kumex(ku, [0, 0], 50),
            "close_long": check_kumex(ku, [2, -2], 36),
            "close_short": check_kumex(ku, [-2, 2], 34),
        },
    }
    short = outcomes["5767"]["close_short"]["requests"]
    assert len(short) == 2 and short[0][3] == short[1][3] == -2
    assert outcomes["5767"]["close_long"]["requests"][0][3] == 2
    summary = [
        [
            4862,
            "Excluded · published market-making scaffold lacks execution bodies",
            (
                "Publisher source and two upstream exports identify 16 empty function bodies, including the order, price and precision functions. "
                "The unchanged snapshot fails before loading imports. Whitespace normalization leaves the same failure. No public algorithm exists in this edition to backtest."
            ),
        ],
        [
            5141,
            "Pending · original balance and Huobi adapter history required",
            (
                "Whitespacing repair permits a local fixture. Duplicate balance history stops discovery before ETH and the original script requests a negative ETH Buy size. "
                "The small exchange, original balance sequence and api/Huobiapi wrappers are absent."
            ),
        ],
        [
            5767,
            "Pending · original KuMEX settings and order lifecycle required",
            (
                "The exact source is unchanged in three archived exports. It requires external configuration and returns negative quantities from both close-short calls. "
                "No authored configuration or authenticated historical settlement was recovered."
            ),
        ],
    ]
    report = {
        "coverage": summary,
        "results": [],
        "source_evidence": {k: v[1] for k, v in bound.items()},
        "offline_controls": outcomes,
        "scope": "Every request in the executable controls is intercepted locally. These are source and interface tests with no market settlement, returns, win rate or drawdown.",
    }
    args.output.write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + "\n",
        encoding="utf8",
        newline="\n",
    )
    print(
        "Verified 16 empty definitions, SQLite history behavior, and original KuMEX order arguments."
    )


if __name__ == "__main__":
    main()
