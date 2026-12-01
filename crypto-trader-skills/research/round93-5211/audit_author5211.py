import hashlib
import json
import math
from collections import Counter
from html.parser import HTMLParser
from itertools import accumulate
from pathlib import Path

ROOT = Path(__file__).resolve().parent


class ChartHTML(HTMLParser):
    def __init__(self):
        super().__init__()
        self.capture = False
        self.chart = None

    def handle_starttag(self, tag, attrs):
        self.capture = tag == "script" and dict(attrs).get("type") == "application/prs.init-data+json"

    def handle_endtag(self, tag):
        self.capture = False

    def handle_data(self, data):
        if self.capture and "ssrIdeaData" in data:
            block = json.loads(data)
            self.chart = next(value["ssrIdeaData"] for value in block.values()
                              if isinstance(value, dict) and "ssrIdeaData" in value)


def near(lhs, rhs, tolerance=0.5):
    assert abs(float(lhs) - float(rhs)) <= tolerance, (lhs, rhs, tolerance)


def audit(saved, filename):
    content = filename.read_bytes()
    assert hashlib.sha256(content).hexdigest() == saved["captured_html_sha256"]
    parser = ChartHTML()
    parser.feed(content.decode("utf-8"))
    assert parser.chart is not None
    flat = [x for pane in json.loads(parser.chart["content"])["panes"] for x in pane["sources"]]
    assert next(x["state"]["symbol"] for x in flat if x["type"] == "MainSeries") == saved["saved_chart_market"]
    node = next(x for x in flat if x.get("metaInfo", {}).get("description") == saved["saved_study"])
    report = node["data"]["reportData"]
    fills = report["filledOrders"]
    actions = Counter(row["id"] for row in fills if not row["e"])
    assert dict(actions) == saved["order_ids"]
    assert "TP1" not in actions
    assert len(fills) == saved["fill_count"]
    assert len(report["trades"]) == saved["trade_count"]
    all_trades = report["performance"]["all"]
    near(all_trades["commissionPaid"], saved["commission_reported_usd"], 1e-7)
    near(all_trades["netProfit"], saved["net_pnl_reported_usd"], 1e-7)
    near(all_trades["netProfit"] + all_trades["commissionPaid"],
         saved["before_fee_pnl_from_reported_usd_components"], 1e-7)
    pnl = [row["pf"] for row in report["trades"]]
    assert sum(x > 0 for x in pnl) == saved["winners"]
    near(math.fsum(pnl), saved["net_pnl_independent_saved_trade_sum_usd"], 1e-6)
    seed = float(saved["initial_account_value_usd"])
    equity = list(accumulate(pnl, initial=seed))
    peaks = list(accumulate(equity, max))
    near(max((peak - value) / peak for peak, value in zip(peaks, equity)),
         saved["closed_equity_dd_ratio_from_trade_series"], 1e-12)
    near(max(peak - value for peak, value in zip(peaks, equity)),
         saved["closed_equity_dd_usd_from_trade_series"], 1e-6)
    near(report["performance"]["maxStrategyDrawDownPercent"], saved["native_open_equity_max_drawdown_ratio"], 1e-12)
    print(saved["saved_chart_market"], "chart, orders, win counts, account currency fees and both drawdown measures match")


def main():
    report = json.loads((ROOT / "fmz-native-round93-5211-author-ledgers.json").read_text(encoding="utf-8"))
    assert report["results"] == [] and report["coverage"][0][1].startswith("Pending")
    for version, chart in enumerate(report["first_party_author_ledgers"], 1):
        audit(chart, ROOT / f"author5211-v{version}.html")
    print("FMZ Pending retained, no score derived from author snapshots")


if __name__ == "__main__":
    main()
