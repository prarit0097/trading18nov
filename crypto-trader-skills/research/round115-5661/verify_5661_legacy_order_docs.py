"""Independently check the two contemporaneous KuCoin Futures order contracts."""

import ast
import json
import re
import sys
from hashlib import sha256
from itertools import takewhile
from pathlib import Path

from bs4 import BeautifulSoup


def section(page, ident):
    heading = page.find(id=ident)
    assert heading and heading.name == "h2"
    elements = (element for element in heading.next_siblings if getattr(element, "name", None))
    return list(takewhile(lambda element: element.name not in {"h1", "h2"}, elements))


def table_rows(table):
    return [[cell.get_text(" ", strip=True) for cell in row.find_all("td")]
            for row in table.find_all("tr") if row.find("td")]


def inspect_capture(root, stamp, receipt):
    raw = (root / (stamp + ".body")).read_bytes()
    assert len(raw) == receipt["bytes"] and sha256(raw).hexdigest() == receipt["sha256"]
    page = BeautifulSoup(raw, "html.parser")
    assert page.title.get_text(" ", strip=True) == "KuCoin Futures API Documentation"
    limit = dict((n, (t, desc)) for n, t, desc in table_rows(
        page.find(id="limit-order-parameters").find_next("table")))
    assert limit["size"][0] == "Integer" and "positive" in limit["size"][1].lower()
    assert "default is GTC" in limit["timeInForce"][1]
    place = section(page, "place-an-order")
    assert any("POST /api/v1/orders" in x.get_text(" ", strip=True) for x in place)
    general = dict((n, (t, desc)) for n, t, desc in table_rows(next(x for x in place if x.name=="table")))
    assert all(general[x][0]=="boolean" and "false by default" in general[x][1].lower()
               for x in ("reduceOnly","closeOrder"))
    texts = {ident: " ".join(x.get_text(" ", strip=True) for x in section(page, ident))
             for ident in ("get-position-details","get-fills","get-funding-history","get-k-line-data-of-contract")}
    position = texts["get-position-details"]
    assert "GET /api/v1/position" in position and re.search(r'"currentQty"\s*:\s*-20\b',position)
    assert re.search(r'"symbol"\s*:\s*"XBTUSDM"',position)
    candles = texts["get-k-line-data-of-contract"]
    assert "GET /api/v1/kline/query" in candles and re.search(r"from long.*?time \(mili",candles,re.I)
    fills = texts["get-fills"]
    assert "GET /api/v1/fills" in fills and all(f'"{k}"' in fills for k in ("orderId","tradeId","feeCurrency"))
    funding = texts["get-funding-history"]
    assert "GET /api/v1/funding-history" in funding and all(f'"{k}"' in funding for k in ("funding","settleCurrency","positionQty"))
    return {
        "capture_utc":stamp, "url":receipt["url"], "sha256":receipt["sha256"],
        "limit_requires_positive_integer":True, "default_time_in_force":"GTC",
        "signed_position_documentation_example":{"symbol":"XBTUSDM","currentQty":-20},
        "closeOrder_default":False, "reduceOnly_default":False,
        "kline_route":"/api/v1/kline/query", "kline_query_clock":"milliseconds",
        "fills_route":"/api/v1/fills", "funding_route":"/api/v1/funding-history",
    }


def main(root, source_path, prior, out):
    receipts = json.loads((root / "capture-receipts.json").read_bytes())
    archives = [inspect_capture(root, stamp, receipts[stamp]) for stamp in ("20200627203935","20200923154633")]
    original = source_path.read_text(encoding="utf-8")
    python = original.split("``` python\n",1)[1].split("\n```",1)[0]+"\n"
    verified = json.loads(prior.read_bytes())
    assert verified["id"]==5661 and len(verified["candidate_artifacts"])==7
    assert all(x["negative_size_serialization"]["size"]==-1 for x in verified["candidate_artifacts"])
    code = ast.parse(python)
    assert any(isinstance(n,ast.ImportFrom) and n.module=="kumex.client" and any(x.name=="Trade" for x in n.names)
               for n in code.body)
    call = [n for n in ast.walk(code) if isinstance(n,ast.Call) and ast.unparse(n.func)=="shock.trade.create_limit_order"
            and len(n.args)==5 and ast.unparse(n.args[1])=="'buy'" and ast.unparse(n.args[3])=="position_qty"]
    assert len(call)==1 and not call[0].keywords
    assert any(isinstance(n,ast.Assign) and ast.unparse(n)=="position_qty = int(position_details['currentQty'])"
               for n in ast.walk(code))
    assert "https://kitchen.kumex.com/kumex-kline/history" in python
    assert "if time_to != data['t'][-1]:" in python
    report = {
        "strategy_id":5661,
        "coverage":[[5661,"Pending · 2020 KuMEX documents confirm signed position and positive limit size",
            "June and September 2020 issuer captures show signed XBTUSDM position quantities and require positive integer limit size. The source forwards the negative short position unchanged through the public SDK family. The separate Kitchen timestamp gate, original configuration and complete fills remain unverified."]],
        "results":[],
        "issuer_captures":archives,
        "source_document_sha256":sha256(source_path.read_bytes()).hexdigest(),
        "source_code_sha256":sha256(python.encode()).hexdigest(),
        "prior_sdk_receipt_sha256":sha256(prior.read_bytes()).hexdigest(),
        "source_short_branch":"A signed currentQty value is converted to int and passed unchanged to a limit buy with no closeOrder or reduceOnly argument.",
        "inference":"A negative documented short position and positive-only limit contract directly conflict in the checked public path. The issuer documentation gives a position example. No rejection receipt or actual user position is asserted.",
        "remaining":"The separate Kitchen history uses seconds and a response timestamp equality gate. The public futures kline API in the dated docs takes milliseconds. Its rule cannot establish the original historical Kitchen gate or a complete authored replay.",
        "scope":"Public archived schema and offline analysis only. No authenticated requests or execution.",
    }
    out.write_text(json.dumps(report,ensure_ascii=False,indent=2)+"\n",encoding="utf-8",newline="\n")
    print(f"Verified {len(archives)} dated public contracts. Output {sha256(out.read_bytes()).hexdigest()}")


if __name__=="__main__":
    main(*map(Path,sys.argv[1:]))
