import argparse
import hashlib
import json
import re
from pathlib import Path

from bs4 import BeautifulSoup
from pypdf import PdfReader

ROOT = Path(__file__).resolve().parent
RECEIPT_NAMES = ("fmex-source-receipts.json", "fmex-sdk-receipts.json")
SDK_REF = "59b361522394e101ccd7555106c32f93e1c5e263"
EVIDENCE_KEYS = (
    "issuer-disclosure-capture", "issuer-march-recovery-republication",
    "issuer-march-linked", "issuer-march-linked-capture-index",
    "issuer-interview-2019-10-18", "legal-report", "court-disclosure-announcement",
    "sina-2021-04-24", "sina-pdf-2021-04-24", "sina-pdf-2020-09-05",
    "legacy-sdk-rest", "legacy-sdk-ws", "legacy-sdk-order-history-commit",
    "legacy-sdk-rest-clock-commit", "legacy-sdk-tree", "sse-2020-09-05",
    "sse-2020-09-26", "sse-2021-04-24", "sse-2021-07-22",
    "sse-2021-09-04", "court-case-db", "court-judgments-db", "court-insolvency-db",
)

def require(text, *markers):
    for marker in markers:
        if marker not in text:
            raise ValueError(f"Missing expected marker: {marker}")

def compressed(text):
    return re.sub(r"\s+", "", text)

def function_body(source, name):
    return re.search(r"(?ms)^func \([^\n]*\) " + name + r"\(.*?^\}", source).group()

def open_captures(captures):
    receipts = {}
    for filename in RECEIPT_NAMES:
        receipts.update(json.loads((captures / filename).read_text(encoding="utf-8-sig")))
    sources = {key: receipts[key] for key in EVIDENCE_KEYS}
    for key, receipt in sources.items():
        if "sha256" not in receipt:
            continue
        body = (captures / f"{key}.body").read_bytes()
        if len(body) != receipt["bytes"] or hashlib.sha256(body).hexdigest() != receipt["sha256"]:
            raise ValueError(f"Capture digest differs from recorded receipt for {key}")
    return sources

def verify_disclosure(captures):
    disclosure = BeautifulSoup((captures / "issuer-disclosure-capture.body").read_bytes(), "html.parser")
    contents = compressed(disclosure.select_one(".article-body").get_text())
    require(contents, "FMex平台全体用户账面总资产共计418万USDT",
            "经临委会提议，FMex重启后用户账户内原有资产可直接提现50%",
            "剩余50%原有资产提现额度仍将通过合约手续费贡献方式获得",
            "新充值资产的提现及交易不受任何影响",
            "FMex具体重启时间以临委会技术团队安全审计后及运营部署时间为准",
            "张健2020年3月6日")
    published = disclosure.select_one("article time") or disclosure.select_one("time")
    assert published["datetime"] == "2020-03-08T11:20:18Z"
    recovery = BeautifulSoup((captures / "issuer-march-recovery-republication.body").read_bytes(), "html.parser")
    direct = "https://fcoin.zendesk.com/hc/zh-cn/articles/360044351974"
    assert recovery.find("a", href=direct) is not None
    require(compressed(recovery.get_text()), "FMex合约资产按照停盘时间，账户总权益(不含未实现盈亏)，按3月1日市场均价，转为FUSD债务")
    lookup = json.loads((captures / "issuer-march-linked-capture-index.body").read_bytes())
    assert lookup["url"] == direct and lookup["timestamp"] == "20200312" and not lookup["archived_snapshots"]
    interview = BeautifulSoup((captures / "issuer-interview-2019-10-18.body").read_bytes(), "html.parser")
    require(compressed(interview.get_text()), "本次公投的FMex可持续挖矿机制", "产量可控，并且产量可依据市场灵活调整")

def verify_case(captures):
    filing = PdfReader(captures / "sina-pdf-2021-04-24.body")
    assert len(filing.pages) == 185
    pages = {n: compressed(filing.pages[n - 1].extract_text()) for n in (152, 153, 154, 158, 159)}
    require(pages[152], "5-1-151", "李克鹏北京博晨技术有限公司、用友网络等9家单位或个人民事纠纷610.902020年7月否案件尚在审理中")
    require(pages[153], "5-1-152", "2020年2月17日Fcoin关闭")
    require(pages[154], "5-1-153", "2020年7月向北京市朝阳法区人民法院提起诉讼")
    require(pages[158], "5-1-157", "李克鹏诉用友网络等9家单位或个人民事纠纷")
    require(pages[159], "5-1-158", "尚在审理过程中")
    assert all("FMex" not in page for page in pages.values())
    legal = BeautifulSoup((captures / "legal-report.body").read_bytes(), "html.parser")
    require(compressed(legal.get_text()), "宁波市北仑区人民法院", "移送北京市朝阳区人民法院审理")

def verify_sdk(captures):
    tree = json.loads((captures / "legacy-sdk-tree.body").read_bytes())
    by_name = {row["name"]: row["sha"] for row in tree}
    rest_bytes = (captures / "legacy-sdk-rest.body").read_bytes()
    ws_bytes = (captures / "legacy-sdk-ws.body").read_bytes()
    for name, payload in (("fmex_swap.go", rest_bytes), ("fmex_ws.go", ws_bytes)):
        header = f"blob {len(payload)}\0".encode("ascii")
        assert hashlib.sha1(header + payload).hexdigest() == by_name[name]
    rest, ws = rest_bytes.decode(), ws_bytes.decode()
    depth = function_body(rest, "GetFutureDepth")
    trades = function_body(rest, "GetTrades")
    history = function_body(rest, "GetFutureOrderHistory")
    parse = function_body(rest, "parseOrder")
    require(depth, "/v2/market/depth/L20/%s", "/v2/market/depth/L150/%s",
            'datamap["ts"]', "time.Unix(0, ts*1000000)")
    require(trades, "since int64", '"/v2/market/trades/"', 'vv["ts"]', 'vv["id"]')
    assert trades.count("since") == 1
    require(history, 'doAuthenticatedRequest("GET", "/v3/contracts/orders/closed", param)',
            '"range"', '"symbol"', '"offsetId"', '"limit"')
    require(parse, 'order["id"]', 'order["quantity"]', 'order["unfilled_quantity"]',
            'order["price"]', 'order["fee"]', 'order["created_at"]', 'order["status"]')
    assert not any(field in parse for field in ('"filled_at"', '"avg_fill_price"', '"trade_id"', '"reward"'))
    require(ws, 'wss://api.testnet.fmex.com/v2/ws', 'time.Unix(stime/1000, 0)')
    assert not re.search(r'(?i)\b(sequence|prev_seq|checksum)\b', ws)
    assert not re.search(r'(?i)\b(reward|funding|settlement|mining)\b', rest + ws)
    for label, sha, utc in (
        ("order-history", "2dceae898362f8e7362352bee03f7ddab9766cd6", "2019-10-26T14:14:08Z"),
        ("rest-clock", "f16e932851edf1963b56eab2aa959ce6b6976053", "2019-11-18T02:56:20Z"),
    ):
        commit = json.loads((captures / f"legacy-sdk-{label}-commit.body").read_bytes())
        assert commit["sha"] == sha and commit["commit"]["author"]["date"] == utc
        assert any(file["filename"] == "fmex/fmex_swap.go" for file in commit["files"])

def report(sources):
    return {
        "round": 127,
        "strategy_ids": [10, 11, 358, 359],
        "coverage": [
            [10, "Pending · issuer restart disclosure and archival order schema verified",
             "The signed March disclosure describes a proposed withdrawal split. The adapter documents a closed-order schema. Original short-unlock settings, the March 1 conversion rate, executable BTCUSD_P records and matched credits remain unavailable."],
            [11, "Pending · issuer restart disclosure and archival order schema verified",
             "The signed March disclosure describes a proposed withdrawal split. The adapter documents a closed-order schema. Original long-unlock settings, the March 1 conversion rate, executable BTCUSD_P records and matched credits remain unavailable."],
            [358, "Pending · dated order schema recovered; helper and reward unverified",
             "October 2019 adapter history documents closed-order status, quantity and fees at order level. The four-value helper, chronological executions and attributable mining credit remain unavailable."],
            [359, "Pending · dated depth schema recovered; timed cover and reward unverified",
             "The November 2019 REST adapter preserves millisecond depth timestamps, and its WebSocket adapter truncates depth timestamps to seconds. An executable book sequence, timed cover and attributable mining credit remain unavailable."],
        ],
        "source_facts": {
            "issuer_restart_disclosure": {
                "source": "issuer-disclosure-capture",
                "article_id": "360044154214",
                "signed_date": "2020-03-06",
                "zendesk_timestamp_utc": "2020-03-08T11:20:18Z",
                "archive_capture_utc": "2020-11-26T21:12:42Z",
                "previous_round_108_status": 429,
                "reported_fmex_aggregate_book_assets_usdt": 4180000,
                "proposed_direct_withdrawal_share_of_old_assets": 0.5,
                "proposed_remaining_share_via_contract_fee_contributions": 0.5,
                "new_deposits_unaffected_under_proposal": True,
                "limit": "The proposal states an aggregate book balance, a provisional withdrawal split and a conditional restart. Individual entitlements, actual posted balances and the BTCUSD_P matching-engine halt, funding and closure are unresolved."
            },
            "issuer_march_recovery_republication": {
                "source": "issuer-march-recovery-republication",
                "linked_original_article_id": "360044351974",
                "wayback_availability_timestamp_queried": "20200312",
                "wayback_result": "No snapshot in the availability response for that exact original URL.",
                "rule": "Halt-time FMex contract equity excluded unrealized P&L and was converted at the March 1 market average into FUSD.",
                "limit": "The republished notice supplies no numerical fixing, exact contract closure event or account-linked BTC credit. This corroborates the conversion basis recovered in round 112 under article 360046078873."
            },
            "issuer_october_interview": {
                "source": "issuer-interview-2019-10-18",
                "date": "2019-10-18",
                "rule_context": "The founder described adjustable mining production under the October proposal.",
                "limit": "The interview predates the indexed November 4 Sustainable Mining 2.0 notice and gives no executable reward schedule or postings."
            },
            "legal_filing": {
                "source": "sina-pdf-2021-04-24",
                "filing": "Yonyou Network (600588), April 2021 revised offering feedback response",
                "pages_1_based": [152, 153, 154, 158, 159],
                "observations": "The filing records a July 2020 civil damages claim connected to FCoin, reports the case as in progress, and names February 17 in the account of FCoin closure. A contemporaneous report describes the jurisdiction transfer from Ningbo Beilun to Beijing Chaoyang.",
                "limit": "A claim and referral supply neither a merits judgment nor a FMex BTCUSD_P settlement receipt. The public index responses yielded no scoped record linking these strategies to a closed position or credit."
            },
            "dated_legacy_goex_fmex_adapter": {
                "rest": "legacy-sdk-rest",
                "websocket": "legacy-sdk-ws",
                "pinned_commit": SDK_REF,
                "closed_order_feature_utc": "2019-10-26T14:14:08Z",
                "rest_book_clock_fix_utc": "2019-11-18T02:56:20Z",
                "public_depth": "REST L20/L150 reads exchange ts in milliseconds. The testnet-default WebSocket code converts depth ts to whole seconds and carries no verified sequence or checksum.",
                "public_trades": "The wrapper reads trade ID, side, amount, price and timestamp from the public response. Its declared since argument is unused, giving no SDK historical backfill mechanism.",
                "closed_orders": "Signed /v3/contracts/orders/closed has range, symbol, offsetId and limit filters. Parsed fields include order ID, quantity, cumulative executed quantity, limit price, fee, creation timestamp and status. It omits individual match time and execution price.",
                "limit": "A dated schema and provenance route can help identify an archived response. These files supply neither dated order/book messages nor settlement, funding and reward records. They do not establish FMZ bridge parity or recover the #358 helper."
            },
        },
        "source_receipts": sources,
        "next_evidence": "Locate an existing dated public native BTCUSD_P event and account-reconciliation archive joining market sequence, admitted order, fills, fees, funding, terminal position and attributable reward or FUSD debit/BTC credit. Recover original #10/#11 bands, the issuer's March 1 fixing and the pinned #358 four-slot helper before scoring the relevant variants.",
        "reproduction": "Run python verify_round127_fmex.py --captures <capture-folder> --output <report.json> with pypdf and beautifulsoup4 installed. The verifier checks captured bytes and relevant fields against local HTTP receipts. Capture commands are python collect_round127_fmex.py and python collect_round127_fmex_sdk.py.",
        "results": [],
        "exclusions": [],
    }

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--captures", type=Path, default=ROOT)
    parser.add_argument("--output", type=Path, default=ROOT / "round127-fmex-contract-and-credit-boundary.json")
    args = parser.parse_args()
    sources = open_captures(args.captures)
    verify_disclosure(args.captures)
    verify_case(args.captures)
    verify_sdk(args.captures)
    args.output.write_text(json.dumps(report(sources), ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"Verified {len(sources)} source receipts, 4 pending strategy rows and no replay results.")

if __name__ == "__main__":
    main()

