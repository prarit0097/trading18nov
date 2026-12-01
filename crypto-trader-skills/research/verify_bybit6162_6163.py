from __future__ import annotations

import hashlib
import json
import sys
from collections import Counter
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path
from urllib.parse import urlparse

PROOF = Path("bybit-dual-asset-6162-6163-evidence.json")
REPORT = Path("nonpine-round61-bybit-dual-asset-6162-6163.json")
FAQ = "https://www.bybit.com/en/help-center/article/FAQ-Dual-Asset"
WS = "wss://stream.bybit.com/v5/public/fp"
SCREEN = Path("guide-b3eecf774da492fafcde72b8c081c123.jpg")
SCREEN_URL = "https://www.bybit.com/common-static/cht-static/help-center-svc/article/b3eecf774da492fafcde72b8c081c123.jpg"
SIDE = ("buyLowPrice", "sellHighPrice")


def read(name):
    return json.loads(Path(name).read_text(encoding="utf-8-sig"))


def write(path, data):
    path.write_text(
        json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def date(ms):
    return datetime.fromtimestamp(int(ms) / 1000, UTC).isoformat()


def rate_pct(v):
    return str(Decimal(v) / 10**6)


def audit_fixture(d):
    assert all(
        d[k]["authentication_required"] and d[k]["requires_earn_permission"]
        for k in ("position", "order", "create-order")
    )
    assert all(
        d[k]["testnet_request_host"] for k in ("position", "order", "create-order")
    )
    assert all(
        not d[k]["authentication_required"] for k in ("product-info", "product-quote")
    )
    assert (
        d["guide"]["completed_history_description"]
        and d["guide"]["testnet_image_count"] >= 1
    )
    assert all(
        urlparse(url).hostname == "testnet.bybit.com"
        for url in d["guide"]["testnet_images"]
    )
    [position] = d["position"]["fixture"][0]["result"]["list"]
    [order] = d["order"]["fixture"][0]["result"]["list"]
    assert order["orderId"] == position["orderId"]
    assert order["baseCoin"] == position["baseCoin"] == "ETH"
    assert order["amount"] == position["amount"] == "20"
    assert order["targetPrice"] == position["targetPrice"] == "2325"
    assert order["duration"] == position["duration"] == "3d"
    assert order["direction"] == position["direction"] == "BuyLow"
    assert order["status"] == "Success" and position["status"] == "Active"
    assert (
        order["settlementTime"] == "0"
        and order["settlementPrice"] == ""
        and order["settlementAmount"] == "0"
    )
    assert len({position["apyE8"], order["estimateApyE8"], order["selectApyE8"]}) == 3
    return {
        "environment": "Official API documentation response fixtures referencing Testnet",
        "direction": order["direction"],
        "position_state": position["status"],
        "order_state": order["status"],
        "amount_usdt": order["amount"],
        "strike_usdt_per_eth": order["targetPrice"],
        "term": order["duration"],
        "selected_annualized_rate_percent": rate_pct(order["selectApyE8"]),
        "estimated_annualized_rate_percent": rate_pct(order["estimateApyE8"]),
        "confirmed_active_position_annualized_rate_percent": rate_pct(
            position["apyE8"]
        ),
        "completed_settlement_price": None,
        "completed_settlement_amount": None,
    }


def audit_quotes(raw, ws):
    summary = []
    chosen = set()
    for c, key in (("BTC", "BTC"), ("ETH", "ETH")):
        meta = raw[c]["product_info"]
        assert (
            meta["http_status"] == 200
            and urlparse(meta["url"]).hostname == "api.bybit.com"
        )
        products = meta["server_result"]["result"]["list"]
        assert meta["server_result"]["result"]["category"] == "DualAssets"
        idx = {p["productId"]: p for p in products}
        for p in raw[key]["quote_batches"]:
            item = p["product"]
            ident = item["productId"]
            chosen.add(ident)
            assert (
                idx[ident] == item
                and item["baseCoin"] == c
                and item["quoteCoin"] == "USDT"
            )
            q = p["quotes"]
            assert (
                q["http_status"] == 200
                and urlparse(q["url"]).hostname == "api.bybit.com"
            )
            s = q["server_result"]
            [b] = s["result"]["list"]
            assert (
                s["retCode"] == 0
                and b["productId"] == ident
                and s["result"]["category"] == "DualAssets"
            )
            assert (
                int(item["subscribeStartAt"]) <= s["time"] < int(item["subscribeEndAt"])
            )
            assert (
                int(item["applyStartAt"])
                < int(item["settlementTime"])
                < int(item["expectReceiveAt"])
            )
            sums = {}
            for side, min_key in zip(
                SIDE, ("minPurchaseQuoteAmount", "minPurchaseBaseAmount"), strict=True
            ):
                rows = b[side]
                active = [r for r in rows if int(r["expiredAt"]) > s["time"]]
                assert active
                for option in active:
                    assert (
                        Decimal(option["selectPrice"]) > 0
                        and Decimal(option["apyE8"]) > 0
                    )
                eligible = [
                    r
                    for r in active
                    if Decimal(r["maxInvestmentAmount"]) >= Decimal(item[min_key])
                ]
                assert eligible
                q0 = eligible[0]
                sums[side] = {
                    "available_quote_count": len(active),
                    "at_least_minimum_size_quote_count": len(eligible),
                    "first_depth_eligible_strike": q0["selectPrice"],
                    "displayed_annualized_rate_percent": rate_pct(q0["apyE8"]),
                    "max_observed_subscribe_amount": q0["maxInvestmentAmount"],
                    "quote_expires_utc": date(q0["expiredAt"]),
                }
            summary.append(
                {
                    "base": c,
                    "quote": "USDT",
                    "product_id": ident,
                    "term": item["duration"],
                    "is_vip": item["isVipProduct"],
                    "accrual_starts_at_utc": date(item["applyStartAt"]),
                    "exchange_product_settlement_utc": date(item["settlementTime"]),
                    "market_quote_captured_at_utc": date(s["time"]),
                    "minimum_buy_low_usdt": item["minPurchaseQuoteAmount"],
                    "minimum_sell_high_base": item["minPurchaseBaseAmount"],
                    "sides": sums,
                }
            )
    assert len(summary) == 6 and len(chosen) == 6
    assert Counter((x["base"], x["term"]) for x in summary) == Counter(
        {(c, d): 1 for c in ("BTC", "ETH") for d in ("1d", "3d", "5d")}
    )
    assert ws["url"] == WS and ws["subscription"] == {
        "op": "subscribe",
        "args": ["earn.dualassets.offers"],
    }
    assert (
        ws["ack"]["success"]
        and ws["ack"]["op"] == "subscribe"
        and len(ws["witnesses"]) == 2
    )
    for response in ws["witnesses"]:
        assert response["publication_fields"]["topic"] == "earn.dualassets.offers"
        assert {str(r["p"]) for r in response["matched_proposals"]} == chosen
        for r in response["matched_proposals"]:
            assert r["b"] and r["s"]
    return summary


def check_history(p):
    arc = p["archived_help_order_history"]
    assert arc["guide_archive_timestamp"] == "20260411090834"
    assert (
        arc["illustration_source"] == SCREEN_URL
        and len(arc["illustration_sha256"]) == 64
    )
    first, second = arc["visually_transcribed_active_rows"]
    assert (
        first["direction"],
        first["displayed_apr_percent"],
        first["principal"],
        first["principal_currency"],
        first["target_price_usdt"],
    ) == ("BuyLow", "77.94", "15.0000", "USDT", "41500.0000")
    assert (
        second["direction"],
        second["displayed_apr_percent"],
        second["principal"],
        second["principal_currency"],
        second["target_price_usdt"],
    ) == ("SellHigh", "89.19", "0.00015000", "BTC", "42500.0000")
    for item in (first, second):
        assert item["status"] == "Active" and item["term"] == "3d"
        assert all(
            item[k] is None
            for k in (
                "order_id",
                "order_time",
                "settlement_time",
                "settlement_price",
                "proceeds",
            )
        )
    if SCREEN.is_file():
        assert sha(SCREEN) == arc["illustration_sha256"]


def build():
    app = read("mainnet-earn-ws-quotes.json")
    app["ack"].pop("conn_id", None)
    p = {
        "schema": "Bybit public offer observations and documented order evidence boundary",
        "sources": [
            FAQ,
            "https://www.bybit.com/en/help-center/article/Introduction-to-Dual-Asset",
            "https://www.bybit.com/en/help-center/article/How-to-Self-Export-Account-Data",
            "https://bybit-exchange.github.io/docs/v5/finance/advanced-earn/websocket/dual-asset-offer",
        ],
        "official_document_fixtures": read("public-doc-fixtures.json"),
        "mainnet_public_rest": {
            coin: read(f"mainnet-public-{coin}.json") for coin in ("BTC", "ETH")
        },
        "mainnet_public_websocket": app,
        "archive_index_checks": read("archive-index-search.json"),
        "archived_help_order_history": {
            "guide_archive_timestamp": "20260411090834",
            "guide_archive_source": read("archive-guide-observation.json")["source"],
            "illustration_source": SCREEN_URL,
            "illustration_sha256": sha(SCREEN),
            "visually_transcribed_active_rows": [
                {
                    "product_label": "BTC_USDT_3D",
                    "direction": side,
                    "displayed_apr_percent": apr,
                    "principal": amount,
                    "principal_currency": currency,
                    "target_price_usdt": target,
                    "term": "3d",
                    "status": "Active",
                    "order_id": None,
                    "order_time": None,
                    "settlement_time": None,
                    "settlement_price": None,
                    "proceeds": None,
                }
                for side, apr, amount, currency, target in (
                    ("BuyLow", "77.94", "15.0000", "USDT", "41500.0000"),
                    ("SellHigh", "89.19", "0.00015000", "BTC", "42500.0000"),
                )
            ],
            "provenance_scope": "Bybit public tutorial image. The image host alone does not establish the original order environment. Order IDs/dates are redacted and settlement prices/proceeds are blank.",
        },
    }
    p["public_offer_summary"] = audit_quotes(
        p["mainnet_public_rest"], p["mainnet_public_websocket"]
    )
    p["same_id_testnet_fixture_comparison"] = audit_fixture(
        p["official_document_fixtures"]
    )
    check_history(p)
    write(PROOF, p)
    rows = [
        [
            6162,
            "Pending · Bybit Buy Low archived active terms, no linked settlement",
            "An older official Bybit screenshot discloses a three-day BTC/USDT Buy Low row (15 USDT, 41,500 strike, 77.94% displayed APR), but it is Active and the dates/ID are redacted. Public new offers are expiring proposals. No attributable completed buy-low record with exact confirmed rate and actual settlement was found.",
        ],
        [
            6163,
            "Pending · Bybit Sell High archived active terms, no linked settlement",
            "The same archived Bybit guide discloses a three-day BTC/USDT Sell High row (0.00015000 BTC, 42,500 strike, 89.19% displayed APR). The row is Active with redacted dates/ID and absent settlement. No attributable completed sell-high record with exact confirmed rate and actual settlement was found.",
        ],
    ]
    write(
        REPORT,
        {
            "schema": "Verified public offer fields and documented settlement proof gap",
            "coverage": rows,
            "results": [],
            "methodology_source": FAQ,
            "public_observation": "Mainnet public product and quote REST captured six displayed BTC/USDT and ETH/USDT products at 1d, 3d and 5d, crossed against the same six product IDs in two anonymous live Earn WebSocket messages. No order or account endpoint was called. Quote timestamps and quote expiry are kept separate from product settlement.",
            "archival_observation": "The April 11, 2026 archived Bybit help page links its older order-history illustration with a pair of active BTC orders. Its host establishes the illustrated orders were published by Bybit. The image carries no independently verified order venue environment, receipt or completed payoff.",
            "subscription_terms": "Settle at 08:00 UTC according to Bybit’s documented first-party 30-minute spot-market average. Buy Low turns USDT into the base when reference is at or below the strike. Sell High turns the base into USDT when reference is at or above the strike. Interest is simple on a 365-day basis using the confirmed annualized rate, with fractional days where the product declares them.",
            "exact_missing_evidence": "For each direction a same-order record from the venue must bind accepted annualized yield at full precision, precise amount, target, order/accrual times, maturity and actual settlement reference, payout coin and credited quantity. The authenticated Earn order history identifies settled reference and cashflows. Its visible estimated and selected rate fields cannot substitute for the confirmed position rate.",
            "public_offer_summary": p["public_offer_summary"],
            "testnet_example": p["same_id_testnet_fixture_comparison"],
            "evidence": {
                "file": PROOF.name,
                "sha256": sha(PROOF),
                "verifier": "verify_bybit6162_6163.py",
            },
        },
    )


def verify():
    p, r = read(PROOF), read(REPORT)
    assert r["evidence"]["sha256"] == sha(PROOF) and r["results"] == []
    assert [a[0] for a in r["coverage"]] == [6162, 6163] and all(
        x[1].startswith("Pending") for x in r["coverage"]
    )
    summary = audit_quotes(p["mainnet_public_rest"], p["mainnet_public_websocket"])
    assert summary == p["public_offer_summary"] == r["public_offer_summary"]
    assert (
        audit_fixture(p["official_document_fixtures"])
        == p["same_id_testnet_fixture_comparison"]
        == r["testnet_example"]
    )
    check_history(p)
    print(
        "Verified six mainnet quote products across REST and WebSocket, two redacted historical active illustrations and linked Testnet rate fixtures. No settled mainnet order."
    )


if __name__ == "__main__":
    if "--build" in sys.argv:
        build()
    verify()
