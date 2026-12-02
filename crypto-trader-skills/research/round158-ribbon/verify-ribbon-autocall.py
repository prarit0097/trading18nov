"""Reconcile the June-July 2023 Ribbon ETH Autocall Vault round-one settlement."""
import csv
from datetime import datetime, timezone
from decimal import Decimal as D, getcontext
import hashlib
import json
from pathlib import Path

getcontext().prec = 45
root = Path(__file__).resolve().parent
vault = "0x21cfcecacb455da44deff585cff04b6172bb48e6"
buyer = "0x5bb3a3a346227212a65a30d75d6f7bdc35c73896"
usdc = "0xa0b86991c6218b36c1d19d4a2e9eb0ce3606eb48"
weth = "0xc02aaa39b223fe8d0a0e5c4f27ead9083c756cc2"
commit = "2d2f0d272bba3e4bc393f4ac2885ef2b8a3af327"
transfer_topic = "0xddf252ad1be2c89b69c2b068fc378daa952ba7f163c4a11628f55a4df523b3ef"
approval_topic = "0x8c5be1e5ebec7d5bd14f71427d1e84f3dd0314c0f7b2291e5b200ac8c7c3b925"


def read(name):
    return json.loads((root / (name + ".json")).read_bytes())


def digest(name):
    return hashlib.sha256((root / name).read_bytes()).hexdigest()


def iso(timestamp):
    return datetime.fromtimestamp(timestamp, timezone.utc).isoformat()


def unix(text):
    return int(datetime.fromisoformat(text).timestamp())


def addr(topic):
    return "0x" + topic[-40:].lower()


def words(hex_payload):
    body = hex_payload.removeprefix("0x")
    assert len(body) % 64 == 0
    return [int(body[i:i+64], 16) for i in range(0, len(body), 64)]


index = read("receipts")
tenderly = read("tenderly-evidence")
public_node = read("oracle-and-chain-rpc-receipts")
all_names = (
    "preliminary-approve", "approve", "deposit", "mark-strike", "roll",
    "coupon-funding", "initiate", "maturity", "withdraw",
)
buyer_names = ("preliminary-approve", "approve", "deposit", "initiate", "withdraw")
market_names = {key: key + ("-ethusdc-window" if key == "approve" else "-ethusdc") for key in buyer_names}
source_names = all_names + tuple(market_names.values()) + (
    "proxy-deployment", "proxy-verification", "mark-strike-logs", "roll-logs",
    "maturity-logs", "buyer-scope-transactions", "deployer-script",
)
for key in source_names:
    entry = index[key]
    assert digest(entry["file"]) == entry["sha256"]

explorer = {key: read(key) for key in all_names}
chain = {key: tenderly[key + "-evm-receipt"]["response"]["result"] for key in all_names}
for key, tx in chain.items():
    shown = explorer[key]
    assert tx["status"] == "0x1" and shown["status"] == "ok"
    assert tx["transactionHash"] == shown["hash"]
    assert int(tx["blockNumber"], 16) == shown["block_number"]
    assert tx["from"].lower() == shown["from"]["hash"].lower()
    assert int(tx["gasUsed"], 16) == int(shown["gas_used"])
    assert int(tx["effectiveGasPrice"], 16) == int(shown["gas_price"])
    assert int(tx["gasUsed"], 16) * int(tx["effectiveGasPrice"], 16) == int(shown["fee"]["value"])

deployment = read("proxy-deployment")
proxy = read("proxy-verification")
assert deployment["address"].lower() == vault
assert proxy["is_verified"] and proxy["implementations"][0]["name"] == "RibbonAutocallVault"
assert proxy["implementations"][0]["address_hash"].lower() == deployment["args"][0].lower()


def matching_logs(tx, token, kind):
    return [
        (addr(log["topics"][1]), addr(log["topics"][2]), int(log["data"], 16))
        for log in chain[tx]["logs"]
        if log["address"].lower() == token and log["topics"][0] == kind
    ]


assert matching_logs("preliminary-approve", usdc, approval_topic) == [(buyer, vault, 5_000_000_000)]
assert matching_logs("approve", usdc, approval_topic) == [(buyer, vault, 10_000_000_000)]
assert matching_logs("deposit", usdc, transfer_topic) == [(buyer, vault, 10_000_000_000)]
assert matching_logs("withdraw", usdc, transfer_topic) == [(vault, buyer, 10_100_000_000)]
premium_payer = chain["coupon-funding"]["from"].lower()
assert matching_logs("coupon-funding", usdc, transfer_topic) == [(premium_payer, vault, 100_000_000)]
assert not matching_logs("initiate", usdc, transfer_topic)
assert all(chain[n]["from"].lower() == buyer for n in buyer_names)
assert all(chain[n]["from"].lower() != buyer for n in ("roll", "coupon-funding", "maturity"))

buyer_scope = read("buyer-scope-transactions")["result"]
scope_vault = [
    tx["hash"] for tx in buyer_scope
    if tx["to"].lower() == vault or (tx["to"].lower() == usdc and tx["input"][10:74].endswith(vault[2:]))
]
assert scope_vault == [explorer[n]["hash"] for n in buyer_names]


def decoded(name, event):
    matches = [
        x["decoded"]["parameters"] for x in read(name)["items"]
        if (x.get("decoded") or {}).get("abi", {}).get("name") == event
    ]
    return [{v["name"]: v["value"] for v in values} for values in matches]


option, = decoded("mark-strike-logs", "OtokenCreated")
assert option["creator"].lower() == vault and option["underlying"].lower() == weth
assert option["strike"].lower() == option["collateral"].lower() == usdc
assert option["isPut"] == "true"
assert option["tokenAddress"] == decoded("roll-logs", "OpenShort")[0]["options"]
settled, = decoded("maturity-logs", "VaultSettled")
assert settled["oTokenAddress"] == option["tokenAddress"] and settled["accountOwner"].lower() == vault
assert settled["to"].lower() == vault and settled["payout"] == "8500000000"
management, = decoded("roll-logs", "CollectManagementFee")
assert management["managementFee"] == "0" and management["round"] == "1"


def historical(key):
    return words(tenderly[key]["response"]["result"])


initial, = historical("initialSpotPrice()")
observations, = historical("numTotalObs()")
interval, = historical("obsFreq()")
assert historical("managementFee()") == historical("performanceFee()") == [0]
coupon_type, pending_type, autocall, pending_autocall, barrier, pending_barrier = historical("couponState()")
assert (coupon_type, autocall, barrier, observations, interval) == (0, 10_000, 0, 2, 604_800)
source = (root / "deployer-script.ts").read_text(encoding="utf8")
assert all(field in source for field in ("_period: 14", "_managementFee: 0", "_performanceFee: 0"))
expiry = int(option["expiry"])
strike = int(option["strikePrice"])
assert strike * 100 == initial * 85
prices = []
for timestamp in (expiry - interval, expiry):
    fixed, final = words(public_node["fix-" + str(timestamp)]["response"]["result"])
    assert final
    prices.append(fixed)
assert prices[0] < initial < prices[1] and all(value > strike for value in prices)
assert historical("final-oracle-at-withdraw-request") == [prices[1], 1]

amount = D(10_000)
credit = D(10_100)
gross = credit - amount
costs = []
timeline = [{"event": "before first approval", "carrying_value_usdc": str(amount)}]
expenses = D(0)
eth_total = D(0)
for key in buyer_names:
    row = explorer[key]
    at = unix(row["timestamp"])
    valid = [k for k in read(market_names[key]) if int(k[6]) < at * 1000 and k[8] > 0 and D(k[5]) > 0]
    market = max(valid, key=lambda k: k[0])
    price, gas_eth = D(market[4]), D(row["fee"]["value"]) / D(10**18)
    fee = price * gas_eth
    eth_total += gas_eth
    expenses += fee
    costs.append({
        "event": key, "time_utc": row["timestamp"], "tx_hash": row["hash"],
        "gas_used": row["gas_used"], "effective_gas_price_wei": row["gas_price"],
        "gas_paid_eth": str(gas_eth), "gas_paid_wei": row["fee"]["value"],
        "price_candle_open_utc": iso(market[0] // 1000),
        "price_candle_close_boundary_utc": iso((market[6] + 1) // 1000),
        "price_candle_trade_count": market[8], "ethusdc_candle_close": str(price),
        "converted_cost_usdc": str(fee),
    })
    timeline.append({
        "event": key, "time_utc": row["timestamp"],
        "carrying_value_usdc": str((credit if key == "withdraw" else amount) - expenses),
    })

net = gross - expenses
assert net == D("72.44134825825753680780")
carrying_dd = amount - min(D(x["carrying_value_usdc"]) for x in timeline)
assert carrying_dd == D("23.13750532232389542964")

report = {
    "round": 158, "strategy_id": 6166,
    "coverage": [[6166, "Tested · Ribbon ETH autocall alternate",
                  "One completed on-chain ETH Autocall Vault round returned 10,100 USDC on 10,000 USDC. "
                  "Both Opyn fixings and exact buyer gas were verified. "
                  "Net after causal ETH/USDC gas valuation was +72.44134826 USDC. "
                  "Drawdown uses carrying value. The original OKX lifecycle remains unresolved."]],
    "results": [{
        "id": 6166, "group": "Ribbon ETH Autocall Vault / alternate historical contract",
        "market": "Ethereum mainnet / WETH oracle, USDC collateral",
        "period": "2023-06-30 09:05:59–2023-07-16 15:07:35 UTC",
        "exit": "Actual maturity redemption to buyer",
        "interval": "Two weekly oracle observations",
        "archive_interval": "Ethereum receipts and Binance spot 1m",
        "order_family": "ETH Autocall fixed-coupon vault round",
        "currency": "USDC", "trades": 1, "unsettled": 0,
        "gross_wins": 1, "fee_wins": 1, "net_wins": 1,
        "gross": float(gross), "fees": float(expenses), "after_fees": float(net),
        "execution": 0, "net": float(net), "gross_dd": 0,
        "fee_dd": float(carrying_dd), "net_dd": float(carrying_dd), "net_dd_pct": float(carrying_dd / amount),
        "repairs": "Alternate venue. Actual USDC transfers and gas paid in ETH. Causal ETH/USDC marks for gas. "
                   "Principal carried at par through withdrawal."
    }],
    "contract": {
        "proxy": deployment["address"], "implementation": deployment["args"][0],
        "source": "https://github.com/ribbon-finance/ribbon-v2/tree/" + commit,
        "deployment_tx_hash": deployment["transactionHash"], "round": 1,
        "buyer_role": "EOA that approved USDC, deposited principal, and withdrew. Corporate identity unverified.",
        "opyn_otoken": option["tokenAddress"],
        "initial_fixing_block": explorer["mark-strike"]["block_number"],
        "initial_fixing_confirmed_by_archival_state_at_block": explorer["roll"]["block_number"],
        "initial_fixing_usd_per_eth": str(D(initial) / D(10**8)),
        "put_strike_usd_per_eth": str(D(strike) / D(10**8)),
        "knock_in_strike_fraction": "0.85", "autocall_trigger_fraction": "1.00",
        "observation_cadence_seconds": interval, "coupon_fraction_per_week": "0.005",
        "observation_prices": [
            {"fixing_utc": iso(ts), "opyn_oracle_usd_per_eth": str(D(price) / D(10**8)), "finalized": True}
            for ts, price in zip((expiry - interval, expiry), prices, strict=True)
        ],
        "branch": "Week one below call level. At maturity the final observation exceeds the initial reference and put strike. "
                  "Full collateral is unlocked and both fixed coupons are retained.",
        "execution_clock_utc": explorer["roll"]["timestamp"],
        "settlement_clock_utc": explorer["maturity"]["timestamp"],
        "receipt_clock_utc": explorer["withdraw"]["timestamp"],
        "events": {n: {"time_utc": explorer[n]["timestamp"], "tx_hash": explorer[n]["hash"]} for n in all_names},
    },
    "accounting": {
        "principal_actually_deposited_usdc": str(amount), "actual_withdrawal_usdc": str(credit),
        "actual_coupons_usdc": str(gross), "separate_vault_management_and_performance_fees_usdc": "0",
        "actual_buyer_gas_eth": str(eth_total), "buyer_gas_cost_converted_usdc": str(expenses),
        "net_cash_difference_after_gas_valuation_usdc": str(net), "net_percent_of_principal": str(net / amount * 100),
        "gas_inclusion": "Both same-day approvals specifically name this vault. The 5,000 USDC approval was superseded "
                         "by the 10,000 USDC approval. Primary net deducts both. Only buyer-sent transactions are charged.",
        "excluding_only_superseded_approval_net_usdc": str(net + D(costs[0]["converted_cost_usdc"])),
        "gas_asset_conversion": "Actual Ethereum gasUsed times effectiveGasPrice, marked using the latest fully elapsed "
                                "positive-volume Binance spot ETHUSDC one-minute close in the bounded captured window.",
        "costs": costs, "carrying_value_measure_usdc": timeline,
        "carrying_value_drawdown_usdc": str(carrying_dd),
        "drawdown_scope": "Principal-normalized USDC carrying value. Principal is carried at par until credited. "
                          "Book only causal converted buyer gas. Final credit and completion gas share one observation. "
                          "No observable share-market or continuous vault NAV series is asserted.",
    },
    "scope": "One real on-chain Ribbon ETH autocall vault round qualifying as an alternate product. The deployed code and "
             "transaction evidence establish the round, terms and payout. A participant publication reports a structurally "
             "matching Marex/MEV trade but names no address or hash. Buyer attribution by name and off-chain private charges "
             "are unverified. This replay does not assess the original OKX order.",
    "provenance": {
        "chain_explorer": "https://eth.blockscout.com/address/" + deployment["address"],
        "ribbon_audit": "https://raw.githubusercontent.com/chainsafe/audits/main/Ribbon%20Finance/ribbon-07-2023.pdf#page=3",
        "participant_publication": "https://www.mevcapital.com/blog-posts/settling-first-on-chain-eth-autocallable-with-marex-and-ribbon-finance",
        "spot_schema": "https://developers.binance.com/docs/binance-spot-api-docs/rest-api/market-data-endpoints",
        "raw_receipts": {key: index[key] for key in source_names},
        "ethereum_rpc_receipts": {name: digest(name) for name in (
            "tenderly-evidence.json", "oracle-and-chain-rpc-receipts.json",
        )},
    },
}
out = root / "round158-6166-ribbon-eth-autocall.json"
out.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
print(out, digest(out.name))
print("Gross", gross, "gas ETH", eth_total, "fees USDC", expenses, "net USDC", net, "carrying DD", carrying_dd)
