"""Check sampled Alkimiya settlement cash flows and marked gas from public Ethereum receipts."""

import json
import sys
from decimal import Decimal
from pathlib import Path

TRANSFER = "0xddf252ad1be2c89b69c2b068fc378daa952ba7f163c4a11628f55a4df523b3ef"
SHARES = "0xc3d58168c5ae7397731d063d5bbf3d657854427343f4c083240f7aacaa2d0f62"
FEE_PAID = "0xd251a84f70b303473d1a800f3bee17030d3936ce3f7c39e96744648d74906411"
ZERO = "0x" + "0" * 40


def load(path):
    return json.loads(path.read_bytes())


def address(topic):
    return "0x" + topic[-40:]


def words(log):
    data = log["data"][2:]
    assert len(data) % 64 == 0
    return [int(data[i : i + 64], 16) for i in range(0, len(data), 64)]


def cash_flow(receipt, token, wallet):
    value = 0
    for log in receipt["logs"]:
        label, *topics = log["topics"]
        if log["address"] == token and label == TRANSFER:
            sender, recipient = map(address, topics)
            value += words(log)[0] * (int(recipient == wallet) - int(sender == wallet))
    return value


def share_events(logs, silica, wallet, share_id):
    for log in logs:
        if log["address"] == silica and log["topics"][0] == SHARES:
            _, _, source, target = log["topics"]
            num, amount = words(log)
            source, target = address(source), address(target)
            if num == share_id and wallet in (source, target):
                yield log["transactionHash"], source, target, amount


def verify(report_path, receipt_path, *scan_paths):
    report, receipts = map(load, (report_path, receipt_path))
    settings = report["settings"]
    silica, token = settings["silica_pools"].lower(), settings["payout_token"]
    assert len(receipts) == 6 and set(receipts) == set(report["sources"]["receipts"])
    assert len(scan_paths) == 2 and all(r["status"] == "0x1" for r in receipts.values())
    scans = [log for p in scan_paths for log in load(p)]
    total_gross = total_after_fee = total_mark = Decimal(0)
    total_wei = 0
    assert {row["side"] for row in report["ledger"]} == {"Long", "Short"}
    for row in report["ledger"]:
        entry_tx, exit_tx = row["entry_tx"], row["redeem_tx"]
        entry, redeem = receipts[entry_tx], receipts[exit_tx]
        wallet = entry["from"]
        assert wallet == redeem["from"]
        assert list(share_events(scans, silica, wallet, int(row["share_id"]))) == [
            (entry_tx, ZERO, wallet, row["raw_shares"]),
            (exit_tx, wallet, ZERO, row["raw_shares"]),
        ]
        assert row["raw_shares"] == 69_444
        assert list(row["balance_at_block"].values()) == [0, 69_444, 69_444, 0]
        (paid,) = [
            log
            for log in entry["logs"]
            if log["address"] == silica and log["topics"][0] == FEE_PAID
        ]
        assert (
            row["entry_order_hash"] in paid["topics"]
            and settings["pool_id"] in paid["topics"]
        )
        assert words(paid)[-1] == row["protocol_fee_atoms"]
        opened, closed = (cash_flow(tx, token, wallet) for tx in (entry, redeem))
        assert (opened, closed) == (
            row["wallet_entry_wbtc_atoms"],
            row["wallet_redeem_wbtc_atoms"],
        )
        after_fee = Decimal(opened + closed).scaleb(-8)
        gross = Decimal(opened + closed + row["protocol_fee_atoms"]).scaleb(-8)
        assert after_fee == Decimal(row["after_protocol_fee_atoms"]).scaleb(-8)
        assert gross == Decimal(row["gross_atoms"]).scaleb(-8)
        wei = 0
        mark = Decimal(0)
        for tx in (entry_tx, exit_tx):
            receipt = receipts[tx]
            gas = int(receipt["gasUsed"], 16) * int(receipt["effectiveGasPrice"], 16)
            oracle = report["oracle_rounds"][tx]
            assert (
                oracle["mark_block"] + 1
                == oracle["block"]
                == int(receipt["blockNumber"], 16)
            )
            assert oracle["gas_wei"] == gas
            prices = {
                k: Decimal(v["answer"]).scaleb(-v["decimals"])
                for k, v in oracle["chainlink"].items()
            }
            assert all(p > 0 for p in prices.values())
            fx = (
                Decimal(gas).scaleb(-18)
                * prices["ETH/USD"]
                / (prices["BTC/USD"] * prices["WBTC/BTC"])
            )
            assert abs(fx - Decimal(oracle["gas_wbtc_mark"])) < Decimal("1e-30")
            wei += gas
            mark += fx
        assert wei == row["exact_gas_wei"]
        assert abs(mark - Decimal(row["marked_gas_wbtc"])) < Decimal("1e-30")
        assert after_fee - mark < 0 and gross < 0
        total_gross += gross
        total_after_fee += after_fee
        total_mark += mark
        total_wei += wei
    (result,) = report["results"]
    threshold = Decimal("1e-18")
    for expected, name in (
        (total_gross, "gross"),
        (total_after_fee, "after_fees"),
        (total_gross - total_after_fee, "fees"),
        (total_after_fee - total_mark, "net"),
        (total_mark, "execution"),
        (total_mark - total_after_fee, "net_dd"),
    ):
        assert abs(expected - Decimal(str(result[name]))) < threshold, name
    assert (
        result["net_wins"] == result["fee_wins"] == result["gross_wins"] == 0
        and result["trades"] == 2
    )
    print(
        "Matched cash flows, share transfers, fees, and gas for both Alkimiya WBTC settlements.",
        total_wei,
    )


if __name__ == "__main__":
    verify(*map(Path, sys.argv[1:]))
