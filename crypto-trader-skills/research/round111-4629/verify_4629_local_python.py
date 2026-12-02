"""Verify the dated FMZ local Python interface without importing the engine."""

import argparse
import ast
import hashlib
import inspect
import json
from pathlib import Path
from urllib.request import urlopen


REF = "2cee715cd7ffd31ab9ebf77ba88132e96cb7bfc1"
BASE = f"https://raw.githubusercontent.com/fmzquant/backtest_python/{REF}/"
PUBLIC_SOURCE = {
    "fmz.py": "142b87fee114576f84563637812cbcdfc7ac7b636dfb81518f2ebd413f08505f",
    "README.md": "81db984cb7e704808c77d93afd18cec38aa7e9562d5ddb7db9bbcc2e71515112",
}
STRATEGY_SOURCE = "68054f6cd423202ba1912c49a4c5626c734f2d9327eaab8e6841e66244e62bd6"
SOURCES = {
    "repository_revision": f"https://github.com/fmzquant/backtest_python/commit/{REF}",
    "current_user_guide": "https://www.fmz.com/user-guide/writing-strategies/built-in-libraries",
    "strategy": "https://www.fmz.com/strategy/322094",
}


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def fetch(root):
    for name in PUBLIC_SOURCE:
        with urlopen(BASE + name, timeout=15) as response:
            path = root / ("fmz.README.md" if name == "README.md" else name)
            path.write_bytes(response.read())


def verify_local_host(root):
    engine = (root / "fmz.py").read_bytes()
    readme = (root / "fmz.README.md").read_bytes()
    assert digest(engine) == PUBLIC_SOURCE["fmz.py"]
    assert digest(readme) == PUBLIC_SOURCE["README.md"]
    assert b"from fmz import *" in readme
    tree = ast.parse(engine.decode("utf-8"))
    imports = {x.asname or x.name for statement in tree.body if isinstance(statement, ast.Import) for x in statement.names}
    assert "json" in imports
    assert not any(isinstance(n, ast.Name) and isinstance(n.ctx, ast.Store) and n.id == "__all__" for n in ast.walk(tree))
    [method] = [n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef) and n.name == "IO"]
    [dispatcher] = [n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef) and n.name == "Go"]
    assert ast.unparse(dispatcher.body[0]) == "return AsyncRet(getattr(self, method)(*args))"
    args = method.args
    assert [p.arg for p in args.args] == ["self", "k", "v"]
    assert not any((args.posonlyargs, args.vararg, args.kwarg, args.kwonlyargs))
    assert len(args.defaults) == 1 and ast.literal_eval(args.defaults[0]) == 0
    signature = inspect.Signature([inspect.Parameter(
        arg.arg, inspect.Parameter.POSITIONAL_OR_KEYWORD,
        default=0 if arg.arg == "v" else inspect.Parameter.empty,
    ) for arg in args.args])
    signature.bind(object(), "currency", "ETH_USDT")
    try:
        signature.bind(object(), "api", "POST", "/fapi/v1/order", "historical-fixture")
    except TypeError as failure:
        return method.lineno, str(signature), str(failure)
    raise AssertionError("Local host unexpectedly accepts raw api overload")


def verify_strategy(path):
    raw = path.read_bytes()
    assert digest(raw) == STRATEGY_SOURCE
    fence = chr(96) * 3
    code = raw.decode("utf-8").split(f"{fence} python\n", 1)[1].split(f"\n{fence}", 1)[0]
    tree = ast.parse(code)
    [trade] = [n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == "Trade"]
    order_route = "/fapi/v1/order"
    assert any(
        isinstance(n, ast.Assign) and ast.unparse(n.targets[0]) == "url"
        and isinstance(n.value, ast.Constant) and n.value.value == order_route
        for n in ast.walk(trade)
    )
    calls = [
        n for n in ast.walk(trade) if isinstance(n, ast.Call)
        and isinstance(n.func, ast.Attribute) and n.func.attr == "Go"
        and len(n.args) == 5 and [getattr(x, "value", None) for x in n.args[:3]] == ["IO", "api", "POST"]
        and isinstance(n.args[3], ast.Name) and n.args[3].id == "url"
    ]
    assert len(calls) == 1
    return len(calls)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--scratch", type=Path, required=True)
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--fetch", action="store_true")
    args = parser.parse_args()
    args.scratch.mkdir(parents=True, exist_ok=True)
    if args.fetch:
        fetch(args.scratch)
    line, signature, failure = verify_local_host(args.scratch)
    calls = verify_strategy(args.source)
    report = {
        "id": 4629,
        "results": [],
        "coverage": [[4629, "Pending · Dated FMZ local Python host rejects the raw order signature",
                      "The October 2021 public FMZ Python backtest module exports json under its documented import style. Its Go dispatcher forwards four raw arguments to IO, which accepts only a key and one value. The local engine cannot reproduce that order call. The production timestamp handoff, original startup and order fills remain unverified."]],
        "source_urls": SOURCES,
        "local_host_commit_date": "2021-10-13T10:38:06Z",
        "source_digests": PUBLIC_SOURCE,
        "strategy_pinned_sha256": STRATEGY_SOURCE,
        "local_host_io_definition_line": line,
        "local_io_signature": signature,
        "raw_io_binding_failure": failure,
        "original_four_argument_io_calls_via_go": calls,
        "json_scope": "The public local module imports json and defines no __all__. Its own README's wildcard import makes that public name available. The contemporary deployed production runner was not inspected.",
        "scope": "Static source and Python signature validation only. The engine was not imported or run, and no exchange requests were sent.",
    }
    args.out.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")
    print("Verified dated FMZ local JSON exposure and raw IO signature incompatibility.")


if __name__ == "__main__":
    main()

