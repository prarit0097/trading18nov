"""Verify the archived Bybit ETH rules and causal Uniswap price witnesses."""
import argparse
import hashlib
import json
import re
from datetime import datetime, UTC
from decimal import Decimal as D
from html import unescape
from pathlib import Path
from urllib.parse import urlencode

REPORT = "bybit-sell-high-6163-r84-legacy-eth-evidence.json"
COMPANION = "nonpine-round84-bybit-sell-high-6163.json"
PREVIOUS_HASH = "baab7d73582cead39406d06c947b76b32c02b91799f6f902d7527c5dd86e73d8"
FAQ = "https://web.archive.org/web/20220119014616id_/https://help.bybit.com/hc/en-us/articles/4405766994073-Dual-Asset-Mining-FAQ"
HOME = "https://web.archive.org/web/20210923081606id_/https://www.bybit.com/en-US/earn/"
DISCUSSION = "https://www.reddit.com/r/Bybit/comments/pw6n83/anyone_else_get_screwed_by_the_byfi_center/"
RELEASE = "https://www.reddit.com/r/Bybit/comments/ph8jm7/release_notes_bybit_app_330_20210903/"
CURRENT_FAQ = "https://www.bybit.com/en/help-center/article/FAQ-Dual-Asset"
BLOCKSCOUT = "https://eth.blockscout.com"
DRPC = "https://eth.drpc.org"
TOPIC = "0xc42079f94a6350d7e6235f29174924f928cc2ac818eb64fed8004e115fbcca67"
FEE_POOLS = {
    500: "0x11b815efb8f581194ae79006d24e0d814b7697f6",
    3000: "0x4e68ccd3e89f51c3074ca5072bbac773960dfa36",
    10000: "0xc5af84701f98fa483ece78af83f11b6c38aca71d",
}


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read(root, name):
    return json.loads((root / name).read_text(encoding="utf-8"), parse_float=D)


def capture(root, name, url):
    return {"file": name, "url": url, "sha256": sha(root / name)}


def source_terms(root):
    faq = (root / "legacy-faq-20220119.html").read_text(encoding="utf-8")
    home = (root / "legacy-earn-20210923.html").read_text(encoding="utf-8")
    simplified = " ".join(unescape(re.sub(r"<[^>]+>", " ", faq)).split()).casefold()
    assert "2022-01-19t00:54:07z" in faq.casefold()
    assert "five minutes after your order is successfully processed" in simplified
    assert "last 30 minutes before settlement" in simplified
    assert "weighted average of spot price across several exchanges" in simplified
    assert "yield is calculated from the time you purchase" in simplified
    assert "dual asset mining returns will be credited to your byfi account" in simplified
    assert "if settlement price ≥ benchmark price" in simplified
    assert "18073.9726" not in faq
    match = re.search(r'<script id="__NEXT_DATA__" type="application/json">(.*?)</script>', home)
    assert match and json.loads(match[1])["page"] == "/"
    return {
        "september_support_and_participant_statement": {
            "source": DISCUSSION,
            "posting_date": "2021-09-27",
            "statement_about_oracle": "Bybit representative describes ETH/USDT spot from Uniswap at 10:00 UTC on expiry.",
            "participant_claim": "A participant reports receiving approximately 91 USDT after an ETH deposit cycle. They mention 0.03 ETH at the start of several cycles and later write 0.31 ETH. No statement, ticket, exact expiry date, confirmed principal, or APR verifies the reported transfer.",
            "literal_91_divided_by_later_written_0_31_eth_usdt_per_eth_before_unobserved_yield_normalization": str(D(91) / D("0.31")),
            "qualifies_as_verified_receipt": False,
            "limits": "The approximate transfer and written quantity do not establish an exact contract or settle date. No decimal correction or assumed date is used.",
        },
        "issuer_release_notes": {
            "source": RELEASE,
            "posted": "2021-09-03",
            "evidence": "App version 3.3.0 identifies the introduction of ByFi Center Dual Asset Mining.",
        },
        "issuer_earn_archive": {
            "source": capture(root, "legacy-earn-20210923.html", HOME),
            "evidence": "Archived September 23 ByFi landing shell has no admitted account ticket or term settlement data in its page payload.",
        },
        "issuer_january_faq": {
            "source": capture(root, "legacy-faq-20220119.html", FAQ),
            "page_update_clock": "2022-01-19T00:54:07Z",
            "historical_rule": "Bybit describes a multi-exchange weighted spot index averaged over the 30 minutes before settlement. The benchmark is set five minutes after order success. Yield starts at purchase, so lead time before plan start participates.",
            "eth_branch": "ETH principal and yield convert to USDT at benchmark when settlement is at or above benchmark. Otherwise ETH principal and yield remain in ETH.",
            "credit": "Returns were credited to the internal ByFi account.",
            "limits": "The January FAQ text is dated after the September support post. Its examples use expressly illustrative terms and contain inconsistent APY labels, so neither the January rule nor its examples identify the September contract.",
        },
        "issuer_current_faq": {
            "source": CURRENT_FAQ,
            "documented_oracle": "07:30–08:00 UTC average of Bybit spot on the settlement date.",
            "limits": "The modern rule is kept as a market-clock comparison here.",
        },
    }


def bybit_market_context(root, day, cutoff):
    lo, hi = (cutoff - 9_000) * 1_000, (cutoff + 60) * 1_000 - 1
    filename = f"bybit-spot-context-{day}.json"
    request = urlencode(dict(category="spot", symbol="ETHUSDT", interval=1, start=lo, end=hi, limit=200))
    payload = read(root, filename)
    result = payload["result"]
    assert payload["retCode"] == 0 and (result["category"], result["symbol"]) == ("spot", "ETHUSDT")
    rows = sorted(result["list"], key=lambda r: int(r[0]))
    assert [int(r[0]) for r in rows] == list(range(lo, hi+1, 60_000))
    lows, highs = [D(r[3]) for r in rows[:30]], [D(r[2]) for r in rows[:30]]
    assert len(lows) == len(highs) == 30
    return {
        "capture": capture(root, filename, "https://api.bybit.com/v5/market/kline?" + request),
        "earlier_07_30_to_08_00_utc_spot_low_high_usdt": [str(min(lows)), str(max(highs))],
        "pre_cutoff_09_59_spot_close_usdt": rows[-2][4],
        "limits": "Context only. Spot candles neither identify the product's oracle nor verify an account credit.",
    }


def event_order(r):
    return int(r["blockNumber"], 16), int(r["logIndex"], 16)


def pool_observation(root, day, tier, pool, cutoff, center):
    filename = f"blockscout-swaps-{day}-{tier}.json"
    params = urlencode(dict(module="logs", action="getLogs", fromBlock=center-240,
                            toBlock=center+2, address=pool, topic0=TOPIC))
    base = capture(root, filename, f"{BLOCKSCOUT}/api?{params}")
    rows = read(root, filename)["result"]
    assert isinstance(rows, list) and len(rows) < 1000
    assert len({event_order(r) for r in rows}) == len(rows)
    for r in rows:
        assert r["address"].lower() == pool and r["topics"][0].lower() == TOPIC
        assert center-240 <= int(r["blockNumber"], 16) <= center+2

    eligible = [r for r in rows if int(r["timeStamp"], 16) <= cutoff]
    if not eligible:
        assert (day, tier) == (27, 10000)
        return {"fee_tier_pips": tier, "pool_address": pool, "capture": base,
                "log_count": len(rows), "pre_cutoff_swap_count": 0,
                "price_usdt_per_weth": None, "limits": "No Swap event in this bounded 240-block lookback."}
    last = max(eligible, key=event_order)
    fields = last["data"].removeprefix("0x")
    assert len(fields) == 320
    sqrt_price = int(fields[128:192], 16)
    matched = read(root, f"drpc-witness-{day}-{tier}.json")["result"]
    witness = [r for r in matched if r["transactionHash"].lower() == last["transactionHash"].lower()
               and event_order(r) == event_order(last)]
    assert len(witness) == 1 and witness[0]["data"] == last["data"]
    assert witness[0]["address"].lower() == pool and witness[0]["topics"][0].lower() == TOPIC
    assert not witness[0].get("removed", False)
    price = D(sqrt_price)**2 * D(10**12) / D(2**192)
    assert D(2000) < price < D(4000)
    age = cutoff - int(last["timeStamp"], 16)
    return {
        "fee_tier_pips": tier,
        "pool_address": pool,
        "capture": base,
        "crosscheck": capture(root, f"drpc-witness-{day}-{tier}.json", DRPC),
        "crosscheck_scope": "eth_getLogs at this exact block for the matching pool address and Swap event signature.",
        "log_count": len(rows),
        "pre_cutoff_swap_count": len(eligible),
        "last_swap_block": event_order(last)[0],
        "last_swap_log_index": event_order(last)[1],
        "last_swap_tx_hash": last["transactionHash"],
        "last_swap_utc": datetime.fromtimestamp(cutoff-age, tz=UTC).isoformat(),
        "last_swap_seconds_before_cutoff": age,
        "sqrt_price_x96": str(sqrt_price),
        "price_usdt_per_weth": str(price),
    }


def candidate_markets(root):
    checks = []
    expected_fee_ct = {25: 3, 26: 3, 27: 2}
    for day in (25, 26, 27):
        clock = datetime(2021, 9, day, 10, tzinfo=UTC)
        target = int(clock.timestamp())
        date_file = f"block-clock-202109{day}.json"
        closest = read(root, date_file)
        center = closest["height"]
        a, b = (f"blockscout-block-{n}.json" for n in (center-1, center))
        prior, next_block = read(root, a), read(root, b)
        assert prior["height"] == center - 1 and next_block["height"] == center
        assert next_block["parent_hash"].lower() == prior["hash"].lower()
        last_past = datetime.fromisoformat(prior["timestamp"])
        first_future = datetime.fromisoformat(next_block["timestamp"])
        assert last_past < clock < first_future
        assert int(first_future.timestamp()) == closest["timestamp"]
        obs = [pool_observation(root, day, fee, pool, target, center) for fee, pool in FEE_POOLS.items()]
        assert sum(o["price_usdt_per_weth"] is not None for o in obs) == expected_fee_ct[day]
        checks.append({
            "context_date": str(clock.date()),
            "oracle_clock_candidate_utc": clock.isoformat(),
            "clock_capture": capture(root, date_file, f"https://coins.llama.fi/block/ethereum/{target}"),
            "latest_past_block": {"number": center-1, "timestamp": prior["timestamp"],
                                  "capture": capture(root, a, f"{BLOCKSCOUT}/api/v2/blocks/{center-1}")},
            "first_future_block": {"number": center, "timestamp": next_block["timestamp"],
                                   "capture": capture(root, b, f"{BLOCKSCOUT}/api/v2/blocks/{center}")},
            "uniswap_v3_pool_observations": obs,
            "bybit_spot_market_context": bybit_market_context(root, day, target),
        })
    return checks


def report(root, previous_path):
    assert sha(previous_path) == PREVIOUS_HASH
    pdoc = read(previous_path.parent, previous_path.name)
    assert pdoc["strategy_id"] == 6163 and pdoc["status"] == "Pending"
    factory_sources = {
        "publicnode-uniswap-v3-factory-pools.json": "https://ethereum-rpc.publicnode.com/",
        "drpc-uniswap-v3-factory-pools.json": DRPC,
    }
    for name, _ in factory_sources.items():
        actual = {int(r["id"]): "0x" + r["result"][-40:] for r in read(root, name)}
        assert actual == FEE_POOLS
    return {
        "strategy_id": 6163,
        "strategy": "Bybit Dual Asset Sell High, early ETH ByFi predecessor",
        "status": "Pending",
        "previous_public_workbook_evidence": {"file": previous_path.name, "sha256": PREVIOUS_HASH},
        "historical_terms_evidence": source_terms(root),
        "market_context": candidate_markets(root),
        "market_sources": {
            "uniswap_math": "https://blog.uniswap.org/uniswap-v3-math-primer",
            "uniswap_eth_factory_documentation": "https://developers.uniswap.org/docs/sdks/v3/guides/managing-liquidity/position-minting",
            "uniswap_eth_factory_get_pool_responses": [capture(root, k, v) for k, v in factory_sources.items()],
            "amount_basis": "WETH has 18 decimals, USDT 6. The selected event's post-swap sqrtPriceX96 is squared and normalized to USDT per WETH.",
            "method": "Eight final observed pre-cutoff swaps independently corroborated. Where no event exists in a bounded lookback, leave that fee tier blank. This reproduces historical pool states, with no claim of an issuer-selected pool, exact observation or payoff.",
        },
        "original_ticket_verification": {
            "case_date_is_posting_date_only": True,
            "ticket_or_subscribed_quantity": None,
            "actual_benchmark": None,
            "actual_apy_and_duration": None,
            "actual_expiry_or_product_clock_version": None,
            "issuer_settlement_currency_and_price": None,
            "reported_currency": "USDT",
            "credited_amount_and_account_environment": None,
            "documented_ticket_fees": None,
            "net_pnl": None,
            "qualification": "A dated issuer order or other original admission record with exact deposited quantity, benchmark, APY, day count, and expiry is required. Its completed status and effective proceeds must be matched to the same record, and any fee or rounding treatment and production environment must be verifiable.",
        },
    }


def write(path, data, check):
    raw = (json.dumps(data, indent=2, ensure_ascii=False) + "\n").encode("utf-8")
    if check:
        assert raw == path.read_bytes(), path
    else:
        path.write_bytes(raw)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("captures", type=Path)
    parser.add_argument("prior_report", type=Path)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    detail = args.captures / REPORT
    write(detail, report(args.captures, args.prior_report), args.check)
    coverage = {
        "classification": "Pending · legacy ETH oracle and public payout claim distinguished from settled credit evidence",
        "coverage": [[6163, "Pending · legacy ETH payout claim lacks a matchable ticket",
                      "A September 2021 Bybit support statement describes Uniswap ETH/USDT at 10:00 UTC, and a participant reports roughly 91 USDT. Eight causal Uniswap pool prices were independently reproduced. The January 2022 archive specifies a distinct multi-exchange index rule. No exact dated original order, assignment to an oracle, verified credit or fees links either witness to this investor outcome."]],
        "results": [],
        "source_report": REPORT,
        "source_report_sha256": sha(detail),
        "verifier": Path(__file__).name,
    }
    write(args.captures / COMPANION, coverage, args.check)
    print("PASS 2 public factory sources, 3 cutoff boundaries, 8 cross-checked swap prints, dated rules and Pending coverage")
    for path in (detail, args.captures / COMPANION, Path(__file__)):
        print(sha(path), path.name)


if __name__ == "__main__":
    main()
