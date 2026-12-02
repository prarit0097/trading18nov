"""Check #4547 depth representation using the pinned June candidate sizing callbacks."""

import argparse
from decimal import Decimal, ROUND_DOWN
import hashlib
import json
from pathlib import Path
import sys
from types import SimpleNamespace


ROUND100_SHA = "0dd9c33421e49d15829d969beaf664e2b49a77c8bba60938f797644ec97e6a79"
ROUND105_SHA = "1287d3e4892b89d8fff554fb732a5488235a77eba7321cb4db8d62e492f890ba"


def checked_json(path, expected_sha):
    raw = path.read_bytes()
    assert hashlib.sha256(raw).hexdigest() == expected_sha
    return json.loads(raw)


def numeric(value):
    return json.loads(format(Decimal(value).normalize(), "f"))


def ask_objects(levels, convert):
    return {"Asks": [{"Price": convert(price), "Amount": convert(size)} for price, size in levels]}


def asset(name, balance):
    return {
        "asset": name, "walletBalance": balance, "marginBalance": balance,
        "positionInitialMargin": "0", "openOrderInitialMargin": "0", "availableBalance": balance,
    }


def sample(prior, codes, defaults, price, book):
    modules, ext, state, exchanges = prior.runtime(codes, defaults)
    exchange = exchanges[0]
    state.update(defaults)
    exchange.GetDepth = lambda: book
    exchange.account = SimpleNamespace(Info=SimpleNamespace(assets=[asset("USDT", "1000"), asset("BUSD", "0")]))
    exchange.GetPosition = lambda: [SimpleNamespace(Info=SimpleNamespace(
        entryPrice=str(price), markPrice=str(price), leverage="1", liquidationPrice="0", marginType="cross",
        positionAmt="-0.020", symbol="FIXTUREUSDT", unRealizedProfit="0", positionSide="SHORT",
    ))]
    try:
        amount = modules[4548]["GetAmountByOrderValueService"](price)
    except (KeyError, TypeError, ValueError) as exc:
        return {"exception_class": type(exc).__name__, "exception_detail": str(exc)}
    position = ext.GetPositionsDao()[0]
    return {"quantity_places": state["num"], "price_places": state["num2"],
            "calculated_amount": str(amount), "minimum_order_size": str(modules[4548]["GetMinOrderCountService"]()),
            "illustrative_readback_mark": str(position.markPrice)}


def probe(prior, codes, defaults, candidate):
    price = candidate["latest_open"]
    whole = int(price) + 1
    levels = [(f"{price:.2f}", "1.230"), (f"{whole}.00", "2.100")]
    third = (f"{whole + 1}.00", "0.001")
    data = {
        "native_raw_rest": {"asks": [list(level) for level in levels]},
        "raw_rows_with_uppercase_key_only": {"Asks": [list(level) for level in levels]},
        "wrapped_fixed_width_rest_strings": ask_objects(levels, str),
        "numeric_ascending_two_levels": ask_objects(levels, numeric),
        "numeric_descending_same_levels_control": ask_objects(reversed(levels), numeric),
        "numeric_ascending_with_deeper_fractional_amount": ask_objects([*levels, third], numeric),
    }
    output = {name: sample(prior, codes, defaults, price, book) for name, book in data.items()}
    assert output["native_raw_rest"] == {"exception_class": "KeyError", "exception_detail": "'Asks'"}
    assert output["raw_rows_with_uppercase_key_only"]["exception_class"] == "TypeError"
    string_case, ordered, reversed_case, deeper = list(output.values())[2:]
    assert string_case["quantity_places"] == deeper["quantity_places"] == 3
    assert ordered["quantity_places"] == reversed_case["quantity_places"] == 2
    assert ordered["calculated_amount"] == reversed_case["calculated_amount"]
    assert ordered["price_places"] == (1 if candidate["symbol"] == "BTC_USDT" else 2)
    assert reversed_case["price_places"] == 0
    assert Decimal(ordered["illustrative_readback_mark"]) == Decimal(str(price))
    assert Decimal(reversed_case["illustrative_readback_mark"]) == int(price)
    unrounded = Decimal("495") / Decimal(str(price))
    assert Decimal(ordered["calculated_amount"]) == unrounded.quantize(Decimal("0.01"), rounding=ROUND_DOWN)
    assert Decimal(deeper["calculated_amount"]) == unrounded.quantize(Decimal("0.001"), rounding=ROUND_DOWN)
    assert deeper["price_places"] == 0
    assert Decimal(ordered["minimum_order_size"]) == Decimal("0.01")
    assert Decimal(deeper["minimum_order_size"]) == Decimal("0.001")
    return {key: candidate[key] for key in ("symbol", "bar_open_utc", "latest_open")} | {
        "synthetic_rest_asks": [*levels, third], "exact_callback_results": output,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo", type=Path, required=True)
    parser.add_argument("--research-root", type=Path, default=Path(__file__).resolve().parents[2])
    args = parser.parse_args()
    sys.dont_write_bytecode = True
    sys.path.insert(0, str(args.repo / "research/round75-ghost4547"))
    import verify_ghost4547 as prior

    base = args.research_root / "round75/ghost4547/reproducibility"
    codes, defaults = prior.validate_source(base)
    earlier = checked_json(args.repo / "research/round98-4547/fmz-native-round100-4547-basket.json", ROUND100_SHA)
    boundary = checked_json(args.repo / "research/round105-spring4925/round105-4547-depth-boundary.json", ROUND105_SHA)
    assert len(earlier["candidates"]) == 4 and earlier["source_revision"] == boundary["source_revision"] == prior.REV
    results = [probe(prior, codes, defaults, candidate) for candidate in earlier["candidates"]]
    report = {
        "coverage": [[4547, "Pending · June adapter shape and precision bounded",
                      "FMZ documents numeric ascending asks. Exact source controls show raw depth shape fails, amount precision depends on available levels and price precision can change with tie order. The historical June depth and deployed adapter remain unresolved."]],
        "results": [],
        "source_revision": prior.REV,
        "source_hashes": prior.SOURCE_SHA,
        "candidate_report_sha256": ROUND100_SHA,
        "depth_boundary_report_sha256": ROUND105_SHA,
        "fixtures": results,
        "references": {
            "FMZ_API_depth_order": "https://www.fmz.com/bbs-topic/5447",
            "FMZ_Python_depth_wrapper": "https://www.fmz.com/syntax-guide/fun/market/exchange.getdepth",
            "FMZ_current_Binance_REST_depth": "https://www.fmz.com/syntax-guide/exchanges/cex/binance",
            "Binance_raw_REST_order_book": "https://developers.binance.com/docs/derivatives/usds-margined-futures/market-data/rest-api/Order-Book",
        },
        "scope": [
            "The four June 14 historical selector rows and pinned strategy templates are existing evidence. Depth levels and account fields here are deliberately synthetic. The position mark exercises numeric truncation independently and does not represent existing exposure.",
            "The documented public FMZ contract has ascending numeric asks with Price and Amount on each level. Binance documents lowercase asks with string-valued price and quantity tuples. The descending case and fixed-width strings are counterfactual controls.",
            "The amount precision is the maximum string fractional length across supplied asks. The price precision is the most common string fractional length, with the first tied value winning; price order can therefore affect position field truncation. Extra deep levels can change quantity precision.",
            "The current FMZ page documents REST depth, but gives neither the adapter revision used by the author nor its June REST limit, normalization behavior, exact call timing or response levels. No original order, fill, fee, or P&L can be attributed to these fixtures.",
        ],
    }
    target = Path(__file__).with_name("fmz-native-round106-4547-depth-shape-witness.json")
    payload = (json.dumps(report, ensure_ascii=False, sort_keys=True, indent=2) + "\n").encode()
    target.write_bytes(payload)
    print(hashlib.sha256(payload).hexdigest())
    for row in results:
        print(row["symbol"], row["bar_open_utc"], [(name, result.get("calculated_amount"), result.get("price_places")) for name, result in row["exact_callback_results"].items()])


if __name__ == "__main__":
    main()
