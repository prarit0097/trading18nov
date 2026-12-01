import argparse
import csv
import gzip
import hashlib
import io
import json
import re
from datetime import datetime, timezone
from decimal import Decimal as D
from pathlib import Path
from zipfile import ZipFile

ROOT = Path.cwd()
SOURCE_SHA = "39c29783036482360dccb096040c988c976e4c92ee83bc63d0a0bd413256fdda"
DATE = "2022-08-01"
FEES = D("0.0004")
TOLERANCE = D("1e-9")


def file_hash(p):
    with p.open("rb") as file:
        return hashlib.file_digest(file, "sha256").hexdigest()


def read(p):
    return json.loads(p.read_bytes(), parse_float=D)


def number(value):
    return D(str(value))


def approx(a, b):
    assert abs(number(a) - number(b)) < TOLERANCE, (a, b)


def rows(path):
    with ZipFile(path) as z, z.open(z.namelist()[0]) as file:
        for v in csv.reader(io.TextIOWrapper(file, encoding="utf-8")):
            if v[0].isdigit():
                yield v


def source_check(doc, archived_js):
    assert file_hash(doc) == SOURCE_SHA
    text = doc.read_bytes().decode("utf-8")
    found = re.search(r"^``` javascript\r?\n([\s\S]+?)^```", text, flags=re.M)[1]
    archived = archived_js.read_bytes().decode("utf-8")
    clean = lambda s: s.replace("\r\n", "\n").strip()
    assert clean(found) == clean(archived)
    assert found.count("uuid(16)") == 4 and not re.search(r"function\s+uuid\(", found)
    assert "|OpType|0|" in text and "|M|20|" in text and "|P|100|" in text
    return hashlib.sha256(found.encode()).hexdigest(), file_hash(archived_js)


def check_market(run, vendor, official, manifest):
    market = run["symbol"]
    trades = run["orders"]
    release = official / f"{market}-aggTrades-{DATE}.zip"
    expected = (official / (release.name + ".CHECKSUM")).read_text(encoding="ascii").split()[0]
    assert file_hash(release) == expected
    keys = {int(t["previous_print"][2]): t for t in trades}
    proof = {}
    for v in rows(release):
        official_t = int(v[5]) * 1000
        for key, order in keys.items():
            raw = order["previous_print"]
            if key not in proof and int(v[3]) <= key <= int(v[4]) and abs(official_t - raw[1]) <= 100000:
                assert D(v[1]) == raw[3] and D(v[2]) >= raw[4] and (v[6] == "false") == (raw[5] == 1)
                proof[key] = v
        if len(proof) == len(keys):
            break
    assert set(proof) == set(keys)

    quotes = vendor / f"{market}-quotes.csv.gz"
    assert file_hash(quotes) == manifest["feeds"][market]["quotes"]["sha256"]
    first = [None] * len(trades)
    with gzip.open(quotes, "rt", encoding="utf-8", newline="") as file:
        for row in csv.DictReader(file):
            t = int(row["local_timestamp"])
            for i, order in enumerate(trades):
                if first[i] is None and t >= order["intent_us"] + run["host_latency_us"]:
                    first[i] = [t, int(row["timestamp"]), D(row["bid_price"]), D(row["bid_amount"]),
                                D(row["ask_price"]), D(row["ask_amount"])]
            if all(v is not None for v in first):
                break
    assert len(trades) == len(first) and all(v is not None for v in first)
    out = []
    for order, quote in zip(trades, first, strict=True):
        assert quote == order["quote"]
        buy = order["direction"] == "buy"
        assert order["price"] == quote[4 if buy else 2] and order["depth"] == quote[5 if buy else 3]
        assert order["depth"] >= order["quantity"]
        assert order["quote"][0] >= order["intent_us"] + run["host_latency_us"] >= order["intent_us"]
        assert order["intent_us"] >= order["previous_print"][0] >= order["previous_print"][1]
        assert order["intent_us"] >= order["decision_mark"][0] >= order["decision_mark"][1]
        out.append({"agent_receipt_us": quote[0], "venue_quote_us": quote[1], "modeled_price": order["price"],
                    "available_quantity": order["depth"], "signed_signal_trade": proof[int(order["previous_print"][2])]})

    levels = vendor / f"{market}-book_snapshot_5.csv.gz"
    nearby = [None] * len(trades)
    with gzip.open(levels, "rt", encoding="utf-8", newline="") as file:
        for row in csv.DictReader(file):
            t = int(row["local_timestamp"])
            for i, order in enumerate(trades):
                if nearby[i] is not None or abs(t - order["quote"][0]) > 1000000:
                    continue
                side = "asks" if order["direction"] == "buy" else "bids"
                price, size = (D(row[f"{side}[0].{field}"]) for field in ("price", "amount"))
                if price == order["price"] and size >= order["quantity"]:
                    nearby[i] = {"receipt_us": t, "venue_us": int(row["timestamp"]), "price": price, "size": size}
            if all(nearby) or t > trades[-1]["quote"][0] + 1000000:
                break
    for i, snap in enumerate(nearby):
        out[i]["independent_L5_within_1s"] = snap
    assert all(x is not None for x in nearby), nearby
    return {"agg_trades_zip_sha256": expected, "quotes_sha256": file_hash(quotes),
            "L5_sha256": file_hash(levels), "order_quotes": out}


def verify_funding(run, official, meta):
    market = run["symbol"]
    funding_zip = official / f"{market}-2022-08-funding.zip"
    assert file_hash(funding_zip) == meta["funding"][market]["source_sha256"]
    rates = {int(r[0]): D(r[2]) for r in rows(funding_zip)}
    api = official / f"{market}-funding-api.json"
    native = {int(r["fundingTime"]): D(r["fundingRate"]) for r in read(api)}
    assert all(rates[t] == v for t,v in native.items()) and len(native) == 4
    targets = [t for t in native if run["start_us"] < t * 1000 < run["last_us"]]
    receipt = run["funding"]
    assert len(targets) == len(receipt)
    minute_path = official / f"{market}-1m-{DATE}.zip"
    expected = (official / (minute_path.name + ".CHECKSUM")).read_text(encoding="ascii").split()[0]
    assert file_hash(minute_path) == expected
    all_minutes = {int(r[0]): r for r in rows(minute_path)}
    for t, mark in zip(targets,receipt,strict=True):
        assert t * 1000 == mark["time_us"] and native[t] == mark["rate"]
        assert mark["mark"][0] <= mark["time_us"] and mark["mark"][1] <= mark["mark"][0]
        holding = [r for r in run["orders"] if r["quote"][0] < mark["time_us"]][-1]
        assert holding["position_after"] == mark["quantity"]
        trade_minute = all_minutes[(t // 60000 - 1) * 60000]
        assert D(trade_minute[3]) <= mark["mark"][4] <= D(trade_minute[2])
        approx(mark["credit"], -mark["quantity"] * mark["rate"] * mark["mark"][4])
    return {"funding_history_sha256": file_hash(api), "monthly_sha256": file_hash(funding_zip),
            "model_mark_bound_daily_minute_sha256": expected,
            "mark_origin": "Last received archival derivative mark. Official historical funding API blank mark field."}


def score(run, source_hash, closed=True):
    assert run["executable_sha256"] == source_hash and run["markdown_sha256"] == SOURCE_SHA
    assert run["identifier"] in ("hex","base36") and run["parameters"]["OpType"] == 0
    assert run["collateral"] == 500 and run["fee_rate"] == FEES
    if closed:
        assert run["exitReason"] == "source-defined full flat" and not run["position"] and not run["hostError"] and not run["errors"]
    else:
        assert run["hostError"] is None and run["exitReason"] == "day boundary"
    assert not run["candleReads"] and len(run["orders"]) == run["generated_identifiers"]
    inventory, quote_in, quote_out = D(0), D(0), D(0)
    rates_fees, identifiers = D(0), set()
    close_count = 0
    for leg in run["orders"]:
        qty, price, q = leg["quantity"], leg["price"], leg["request"]
        assert q["symbol"] == run["symbol"] and q["positionSide"] == "LONG" and q["type"] == "MARKET"
        assert D(q["quantity"]) == qty and qty % D("0.001") == 0
        assert qty * price >= D(50)
        assert re.fullmatch(r"[.a-zA-Z0-9_:/-]{1,36}", q["newClientOrderId"])
        assert q["newClientOrderId"] not in identifiers and len(q["newClientOrderId"].split("_")[-1]) == 16
        identifiers.add(q["newClientOrderId"])
        assert leg["position_before"] == inventory
        fees = price * qty * FEES
        approx(leg["fee_usdt"], fees)
        rates_fees += fees
        if q["side"] == "BUY":
            assert leg["direction"] == "buy"
            quote_in+=price*qty
            inventory+=qty
        else:
            assert leg["direction"] == "closebuy"
            close_count += 1
            quote_out+=price*qty
            inventory-=qty
        assert inventory == leg["position_after"] and inventory>=0
    if not closed:
        return None
    assert close_count == 1 and inventory == 0
    last = run["orders"][-1]
    assert last["position_upnl_before"] > D("0.01") * last["previous_print"][3] * last["quantity"]
    assert last["position_upnl_before"] < D("0.92") * last["wave_max_upnl"]
    assert run["orders"][-1]["quote"][0] == run["last_us"]
    gross = quote_out - quote_in
    credit = sum((-x["quantity"] * x["rate"] * x["mark"][4] for x in run["funding"]), D(0))
    net = gross-rates_fees+credit
    approx(run["net"], net)
    approx(run["gross"], gross)
    approx(run["fees"], rates_fees)
    approx(run["wallet"], 500+net)
    approx(run["net_funding"], credit)
    return dict(id=5462, currency="USDT", market=f"Binance {run['symbol']} USD-M",
                group="FMZ JS / July Martingale grid", period="2022-08-01 UTC",
                exit="Source profit pullback closes full long", interval="60 ms loop",
                archive_interval="BBO + signed trades", order_family="Market orders",
                repairs="Offline order ID helper and ACK model, 4 bp taker per fill",
                trades=1, unsettled=0, gross_wins=int(gross>0), fee_wins=int(gross-rates_fees>0),
                net_wins=int(net>0), gross=gross, fees=rates_fees, after_fees=gross-rates_fees,
                execution=0, funding=credit, net=net, gross_dd=max(D(0),-gross),
                fee_dd=max(D(0),-(gross-rates_fees)), net_dd=max(D(0),-net),
                net_dd_pct=max(D(0),-net)/500, realized_gross=gross, realized_after_fees=gross-rates_fees, realized_net=net)


def stripped(run):
    value = dict(run)
    del value["identifier"]
    value["orders"] = [dict(o, request={k:v for k,v in o["request"].items() if k!="newClientOrderId"}) for o in run["orders"]]
    return value


def main(official, vendor, publisher):
    source_hash, native_hash = source_check(ROOT/"late.md", publisher)
    meta = read(ROOT/"inputs.json")
    peer_file = ROOT/"verify_peer5462.json"
    peer = {(r["symbol"],r["profile"]): r for r in read(peer_file)}
    values, controls = [], {}
    for name in ("btc","eth"):
        market = name.upper() + "USDT"
        reference = read(ROOT/f"{name}-hex-remote.json")
        alternative = read(ROOT/f"{name}-base36-remote.json")
        assert stripped(reference) == stripped(alternative)
        assert reference["orders"][0]["request"]["newClientOrderId"] != alternative["orders"][0]["request"]["newClientOrderId"]
        no_helper = read(ROOT/f"{name}-missing.json")
        assert no_helper["exitReason"] == "missing-helper control" and len(no_helper["errors"]) == 3
        assert all(error[2] == "uuid is not defined" for error in no_helper["errors"]) and not no_helper["orders"]
        assert not any(call[2] == "POST" for call in no_helper["io"])
        assert not reference["hostError"] and not reference["errors"]
        assert [call[3] for call in reference["io"] if call[2] == "POST"] == ["/fapi/v1/order"] * len(reference["orders"])
        market_refs = check_market(reference, vendor, official, meta)
        funding = verify_funding(reference, official, meta)
        base = score(reference, source_hash)
        values.append(base)
        checks = peer[(market,"hex-remote")]
        approx(base["net"], checks["cash"]["net"])
        observed_close = checks["decisions"][-1]
        assert observed_close["intent_us"] == reference["orders"][-1]["intent_us"]
        assert observed_close["order_side"] == "SELL"
        cache = read(ROOT/f"{name}-hex-cache.json")
        cache_score = score(cache, source_hash) if cache["exitReason"] == "source-defined full flat" else None
        controls[market] = {
            "remote_hex_sha256": file_hash(ROOT/f"{name}-hex-remote.json"),
            "remote_base36_sha256": file_hash(ROOT/f"{name}-base36-remote.json"),
            "missing_helper_sha256": file_hash(ROOT/f"{name}-missing.json"),
            "cache_sha256": file_hash(ROOT/f"{name}-hex-cache.json"),
            "cache_control": {"result": cache_score, "last_us": cache["last_us"], "state": cache["exitReason"],
                              "host_error": cache["hostError"], "remaining": cache["position"]},
            "model_start_us": reference["start_us"], "model_close_us": reference["last_us"],
            "marked_drawdown_usdt": reference["marked_drawdown"], "max_margin_usdt": reference["max_initial_margin"],
            "independent_decision_reconstruction": checks,
            "same_fill_net_at_7_5_bp_usdt": base["gross"] + base["funding"] - D("0.00075") *
                sum(x["price"] * x["quantity"] for x in reference["orders"]),
            "order_evidence": market_refs, "funding_witness": funding,
            "orders": reference["orders"], "funding": reference["funding"]
        }
    res = {
        "coverage": [[5462, "Tested · July backtest with offline order-ID helper",
                       "Executed the archived July logic unchanged in an offline mock host. Two compliant 16-character ID helpers produce identical BTC and ETH closed cycles. Independent raw quotes, signed trades and funding inputs verify the modeled scope. Original helper and actual hosted fills remain unavailable."]],
        "results": [{k:float(v) if isinstance(v,D) else v for k,v in row.items()} for row in values],
        "details": controls,
        "source_identity": {"archived_markdown_sha256":SOURCE_SHA, "source_sha256":source_hash,
                            "archived_fmz_executable_sha256":native_hash, "date":"2022-07-17",
                            "official_publication":"https://www.fmz.com/strategy/345080"},
        "quote_and_funding_inputs": meta,
        "independent_poll_receipt_sha256": file_hash(peer_file),
        "compatibility_model": {
            "scope": "The source text and all published parameters remain unchanged. A test-only helper supplies unique 16-character client ID suffixes in the isolated host. Missing-helper controls do not reach the mock exchange. The host accepts only long-side market requests and the documented read-only route responses.",
            "settings": "500 USDT synthetic starting equity, default 20x source leverage, 4 basis points per taker fill, 100 ms order latency, 100 ms ticker latency and 200 ms account or position latency.",
            "execution": "First archival received BBO after modeled order receipt, with sufficient displayed size. Separate L5 snapshots corroborate quotes. An ACK response and the wallet fills are simulated. The spread is already in the modeled execution prices. Additional market impact, exact live queue and native order/fee records remain unavailable.",
            "valuation": "One completed long cycle per market. Closed drawdown is zero for each single winning cycle. Marked drawdown in the supplemental fields uses archived derivative marks at each source polling or valuation event. The supplementary source-display 7.5 bp rate keeps the modeled fills fixed and only changes commission."
        },
        "primary_references": {
            "venue_client_id_and_ack": "https://developers.binance.com/docs/derivatives/usds-margined-futures/trade/rest-api/New-Order",
            "fmz_uuid_api": "https://www.fmz.com/syntax-guide/fun/global/uuid",
            "binance_public_archive": "https://github.com/binance/binance-public-data"
        }
    }
    out = ROOT/"fmz-round96-5462-july-order-id-replay.json"
    out.write_text(json.dumps(res,ensure_ascii=False,default=str,indent=2)+"\n",encoding="utf8",newline="\n")
    print("Verified",file_hash(out))
    for scored in values:
        print(scored["market"],scored["net"],scored["trades"])


if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("round86_inputs",type=Path)
    p.add_argument("round62_inputs",type=Path)
    p.add_argument("archived_fmz_script",type=Path)
    opts=p.parse_args()
    main(opts.round86_inputs, opts.round62_inputs, opts.archived_fmz_script)
