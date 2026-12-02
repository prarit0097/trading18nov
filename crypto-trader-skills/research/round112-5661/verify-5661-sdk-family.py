"""Examine every public KuMEX SDK release and its response boundary offline."""
from argparse import ArgumentParser
import ast
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
import tarfile
from types import SimpleNamespace
from urllib.request import urlopen
import zipfile

INDEX = "https://pypi.org/pypi/kumex-python/json"
OLD_DOCS = "https://raw.githubusercontent.com/Kucoin/kucoin-futures-api-docs/aaa0f168589f887f4496502ad4ad7546f9934f0c/source/localizable/index.en.html.md"
OLD_DOCS_SHA = "a449d12d2bda21a453824401861b87119f534628362a48efa8812776e5a59c25"
FILES = ("kumex/client.py", "kumex/trade/trade.py", "kumex/base_request/base_request.py")


def digest(data):
    return sha256(data).hexdigest()


def material(item, root):
    path = root / item["filename"]
    if not path.exists():
        with urlopen(item["url"], timeout=15) as response:
            path.write_bytes(response.read())
    data = path.read_bytes()
    assert len(data) == item["size"] and digest(data) == item["digests"]["sha256"]
    if item["packagetype"] == "sdist":
        with tarfile.open(fileobj=BytesIO(data)) as archive:
            return {name: archive.extractfile(next(member for member in archive.getmembers()
                         if member.name.endswith("/" + name))).read() for name in FILES}
    with zipfile.ZipFile(BytesIO(data)) as archive:
        return {name: archive.read(name) for name in FILES}


def selected_method(blob, function):
    tree = ast.parse(blob)
    node = next(fn for node in tree.body if isinstance(node, ast.ClassDef) for fn in node.body
                if isinstance(fn, ast.FunctionDef) and fn.name == function)
    return node


def inert_function(function):
    function.decorator_list = []
    scope = {"__builtins__": {"Exception": Exception, "ValueError": ValueError}}
    exec(compile(ast.Module(body=[function], type_ignores=[]), "verified archival method", "exec"), scope)
    return scope[function.name]


def verify(item, root):
    files = material(item, root)
    client_source = files["kumex/client.py"]
    client_ast = ast.parse(client_source)
    assert any(isinstance(n, ast.ImportFrom) and n.module == "kumex.trade.trade"
               and any(a.name == "TradeData" for a in n.names) for n in client_ast.body)
    trade_class = next(n for n in client_ast.body if isinstance(n, ast.ClassDef) and n.name == "Trade")
    assert [ast.unparse(n) for n in trade_class.bases] == ["TradeData"]
    trade = files["kumex/trade/trade.py"]
    transport = files["kumex/base_request/base_request.py"]
    method = selected_method(trade, "create_limit_order")
    assert "Must be a positive number" in ast.get_docstring(method)
    create_limit_order = inert_function(method)
    observations = []
    for size in (-1, 1):
        captured = None

        def record(method, path, **kwargs):
            nonlocal captured
            captured = (method, path, kwargs)
            return {"orderId": "inert"}
        client = SimpleNamespace(_request=record)
        assert create_limit_order(client, "ETHUSDTM", "buy", 3, size, 3187, "inert") == {"orderId": "inert"}
        assert captured[:2] == ("POST", "/api/v1/orders")
        params = captured[2]["params"]
        assert params["size"] == size and params["side"] == "buy"
        assert set(params).isdisjoint({"closeOrder", "reduceOnly", "timeInForce"})
        observations.append(params)
    method = selected_method(transport, "_request")
    assert any(isinstance(node, ast.Call) and ast.unparse(node) == "json.dumps(params)"
               for node in ast.walk(method))
    assert any(isinstance(node, ast.Call) and ast.unparse(node.func) == "requests.request"
               and any(kw.arg == "data" and ast.unparse(kw.value) == "data_json" for kw in node.keywords)
               for node in ast.walk(method))
    check_response = inert_function(selected_method(transport, "check_response_data"))
    # The stated error code is an example fixture. No live response or order is requested.
    for status in (200, 400):
        message = '{"code":"300000","msg":"synthetic illegal parameter fixture"}'
        response = SimpleNamespace(status_code=status, json=lambda: json.loads(message), text=message)
        try:
            check_response(response)
        except Exception as exc:
            assert "synthetic illegal parameter fixture" in str(exc)
        else:
            raise AssertionError("non-success response must stop before another branch")
    ok = SimpleNamespace(status_code=200, json=lambda: {
        "code": "200000", "data": {"orderId": "inert"}})
    assert check_response(ok) == {"orderId": "inert"}
    return {"filename":item["filename"],"published_utc":item["upload_time_iso_8601"],
            "url":item["url"],"distribution_sha256":item["digests"]["sha256"],
            "client_import_source_sha256":digest(client_source),"trade_source_sha256":digest(trade),"transport_source_sha256":digest(transport),
            "negative_size_serialization":json.loads(json.dumps(observations[0])),
            "positive_size_control":json.loads(json.dumps(observations[1])),
            "hypothetical_business_error_propagates":True,"actual_server_admission_verified":False}


def main():
    parser = ArgumentParser()
    parser.add_argument("root", type=Path)
    args = parser.parse_args()
    root = args.root
    with urlopen(INDEX, timeout=15) as response:
        index = response.read()
    (root / "kumex-python-pypi.json").write_bytes(index)
    with urlopen(OLD_DOCS, timeout=15) as response:
        order_docs = response.read()
    assert digest(order_docs) == OLD_DOCS_SHA
    assert b"Order size. Must be a positive number" in order_docs
    (root / "issuer-legacy-order-doc.md").write_bytes(order_docs)
    releases = json.loads(index)["releases"]
    assert set(releases) == {f"2.0.{n}" for n in range(6)}
    items = [item for version in sorted(releases) for item in releases[version]]
    assert len(items) == 7
    with ThreadPoolExecutor(4) as pool:
        checked = list(pool.map(lambda item: verify(item, root), items))
    report = {"id":5661,"source_has_bare_kumex_client_import":True,
              "author_declared_exact_version":None,
              "public_package_index":INDEX,"public_package_index_sha256":digest(index),
              "archival_issuer_positive_size_requirement": {"url":OLD_DOCS,"date_utc":"2023-06-09","sha256":OLD_DOCS_SHA},
              "coverage":[[5661,"Pending · all public KuMEX SDK releases forward negative short-close size",
                           "All six public SDK releases and seven distributions retain -1 through JSON encoding. The archived issuer rules require a positive limit size. The original installed version, server receipts, and an alternative completed position remain unverified."]],
              "candidate_artifacts":checked,
              "inference":"The shown public SDK family leaves -1 as a JSON number. The archive API requires positive integer size for limit orders. A documented parameter failure propagates out of the SDK, and the source has no handler around create_limit_order. Exact author-installed version, a possible private wrapper and historical server receipts are unknown.",
              "results":[]}
    path = root / "5661-complete-public-sdk-family.json"
    path.write_text(json.dumps(report,indent=2)+"\n",encoding="utf-8",newline="\n")
    print(path.name, digest(path.read_bytes()))
    print([(r["filename"], r["negative_size_serialization"]) for r in checked])


if __name__ == "__main__":
    main()

